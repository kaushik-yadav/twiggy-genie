import argparse
import asyncio
import json
import os
import socket
import statistics
import subprocess
import threading
import time
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import httpx
import uvicorn
from dotenv import load_dotenv

from evals.scoring import (
    DATA_FOLDER,
    Score,
    Turn,
    kind_of,
    read_rows,
    score,
    score_conversation,
)

EVAL_FOLDER = Path(__file__).parent
EXTRA_INTENTS = EVAL_FOLDER / "extra_intents.json"
CONVERSATIONS = EVAL_FOLDER / "conversations.json"
MAX_MESSAGES = 5


def use_test_database() -> None:
    """Evals place orders, so a local run must never touch the live database."""
    load_dotenv()
    url = os.environ["TEST_DATABASE_URL"]
    if not url.split("?")[0].endswith("_test"):
        raise SystemExit("TEST_DATABASE_URL must point to a database whose name ends in _test")
    os.environ["DATABASE_URL"] = url


@contextmanager
def local_server():
    from backend.main import app
    from backend.seed import seed

    seed()
    with socket.socket() as free_socket:
        free_socket.bind(("127.0.0.1", 0))
        port = free_socket.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


def next_message(intent: dict, turn: Turn) -> str | None:
    """A simple user: says yes to previews and takes the first dish offered."""
    if turn.has_order or intent["expect"].get("asks_clarifying_question"):
        return None
    if turn.card("preview"):
        return "yes"
    if turn.card("offer"):
        is_office_order = intent["expect"].get("asks_again_above_2000")
        return "the first one, 10 portions" if is_office_order else "the first one"
    return None


def build_context(profile: dict) -> dict:
    """The same facts the live endpoint gives the model about a new user."""
    from backend.api.chat import describe_user
    from backend.database import SessionLocal
    from backend.models import Address, User

    user = User(
        id="eval",
        diet=profile["diet"],
        allergens=profile["allergens"],
        budget=profile.get("budget"),
        address=Address(city=profile["city"]),
    )
    with SessionLocal() as db:
        return describe_user(db, user)


async def read_final_state(site: str, token: str) -> tuple[dict, dict | None]:
    from backend.agent.tools import connect_tools

    async with connect_tools(f"{site}/mcp", token) as tools:
        cart = await tools.call("view_cart", {})
        order = await tools.call("track_order", {})
    return cart.body, order.body if order.ok else None


async def send(site: str, token: str, chat, intent: dict, message: str, is_call: bool) -> Turn:
    from backend.agent.loop import GenieTurn
    from backend.agent.tools import connect_tools

    async def ignore(event: dict) -> None:
        pass

    context = await asyncio.to_thread(build_context, intent["profile"])
    started = time.perf_counter()
    async with connect_tools(f"{site}/mcp", token) as tools:
        turn = GenieTurn(chat, context, tools, ignore, is_call=is_call)
        await turn.run(message)
        seconds = time.perf_counter() - started
        has_order = (await tools.call("track_order", {})).ok
    return Turn(
        user=message,
        text=turn.text,
        cards=turn.cards,
        steps=turn.steps,
        seconds=round(seconds, 2),
        cost_microdollars=turn.usage.cost_microdollars,
        has_order=has_order,
        models=turn.usage.providers,
    )


async def run_intent(site: str, http: httpx.AsyncClient, intent: dict, is_call: bool) -> dict:
    from backend.models import Chat

    response = await http.post(f"{site}/api/eval/token", json=intent["profile"])
    token = response.raise_for_status().json()["token"]
    chat = Chat(id="eval", user_id="eval", messages=[], pending=None, asked_last_turn=False)
    if "messages" in intent:
        turns = [
            await send(site, token, chat, intent, text, is_call) for text in intent["messages"]
        ]
        cart, order = await read_final_state(site, token)
        return describe(intent, turns, score_conversation(intent, turns, cart, order))
    turns = []
    message = intent["text"]
    while message and len(turns) < MAX_MESSAGES:
        turns.append(await send(site, token, chat, intent, message, is_call))
        message = next_message(intent, turns[-1])
    return describe(intent, turns, score(intent, turns))


def describe_run() -> dict:
    """Which code and model these numbers belong to."""
    from backend.config import get_settings

    command = ["git", "rev-parse", "--short", "HEAD"]
    commit = subprocess.run(command, capture_output=True, text=True).stdout.strip()
    status = ["git", "status", "--porcelain", "--", "backend", "evals/*.py", "evals/con*.json"]
    changes = subprocess.run(status, capture_output=True, text=True).stdout.strip()
    return {
        "date": date.today().isoformat(),
        "commit": commit,
        "has_uncommitted_changes": bool(changes),
        "model": get_settings().openai_model,
    }


def describe(intent: dict, turns: list[Turn], result: Score) -> dict:
    return {
        "id": intent["id"],
        "text": intent.get("text") or " / ".join(intent["messages"]),
        "profile": intent["profile"],
        "kind": "conversation" if "messages" in intent else kind_of(intent),
        "succeeded": result.succeeded,
        "failures": result.failures,
        "violations": result.violations,
        "tool_calls": sum(len(turn.steps) for turn in turns),
        "seconds": [turn.seconds for turn in turns if turn.models],
        "seconds_without_model": [turn.seconds for turn in turns if not turn.models],
        "models": sorted({model for turn in turns for model in turn.models}),
        "cost_microdollars": sum(turn.cost_microdollars for turn in turns),
        "conversation": [
            {
                "user": turn.user,
                "genie": turn.text,
                "tools": [step["label"] for step in turn.steps],
                "cards": [summarise_card(card) for card in turn.cards],
            }
            for turn in turns
        ],
    }


def summarise_card(card: dict) -> str:
    from backend.agent.cards import describe_card

    return describe_card(card)


def summarise(rows: list[dict]) -> dict:
    seconds = sorted(value for row in rows for value in row["seconds"])
    without_model = [value for row in rows for value in row["seconds_without_model"]] or [0]
    kinds = sorted({row["kind"] for row in rows})
    by_kind = {kind: [row["succeeded"] for row in rows if row["kind"] == kind] for kind in kinds}
    cost = sum(row["cost_microdollars"] for row in rows) / 1_000_000
    return {
        "intents": len(rows),
        "succeeded": sum(row["succeeded"] for row in rows),
        "succeeded_by_kind": {
            kind: f"{sum(results)} of {len(results)}" for kind, results in by_kind.items()
        },
        "constraint_violations": sum(len(row["violations"]) for row in rows),
        "answered_with_backup_model": sum("gemini" in row["models"] for row in rows),
        "average_tool_calls": round(statistics.mean(row["tool_calls"] for row in rows), 1),
        "median_seconds_per_model_answer": round(statistics.median(seconds), 1),
        "median_seconds_for_a_yes_or_no": round(statistics.median(without_model), 1),
        "slowest_5_percent_seconds": round(seconds[int(len(seconds) * 0.95)], 1),
        "cost_per_intent_dollars": round(cost / len(rows), 5),
        "total_cost_dollars": round(cost, 4),
    }


async def run_all(site: str, intents: list[dict], at_once: int, is_call: bool) -> list[dict]:
    limit = asyncio.Semaphore(at_once)

    async def run_one(intent: dict) -> dict:
        async with limit:
            row = await run_intent(site, http, intent, is_call)
        problems = "; ".join(row["failures"] + row["violations"])
        print(f"{row['id']:>3} {'pass' if row['succeeded'] else 'FAIL'}  {row['text']}  {problems}")
        return row

    async with httpx.AsyncClient(timeout=60) as http:
        return await asyncio.gather(*(run_one(intent) for intent in intents))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the sample intents against Genie")
    parser.add_argument("--site", help="Use a running site instead of a local server")
    parser.add_argument("--ids", type=int, nargs="*", help="Only these intents")
    parser.add_argument("--at-once", type=int, default=10)
    parser.add_argument("--call", action="store_true", help="Answer as in a voice call")
    parser.add_argument("--output", type=Path, default=EVAL_FOLDER / "results.json")
    options = parser.parse_args()
    use_test_database()
    samples = read_rows(DATA_FOLDER / "intents.json")
    extras = read_rows(EXTRA_INTENTS)
    conversations = read_rows(CONVERSATIONS)
    everything = samples + extras + conversations
    intents = [row for row in everything if not options.ids or row["id"] in options.ids]
    if options.site:
        rows = asyncio.run(run_all(options.site, intents, options.at_once, options.call))
    else:
        with local_server() as site:
            rows = asyncio.run(run_all(site, intents, options.at_once, options.call))
    groups = {"sample": samples, "extra_injection": extras, "conversations": conversations}
    summary = {}
    for name, members in groups.items():
        ids = {member["id"] for member in members}
        group = [row for row in rows if row["id"] in ids]
        if group:
            summary[name] = summarise(group)
    print(json.dumps(summary, indent=2))
    if not options.ids:
        report = {"run": describe_run(), "summary": summary, "intents": rows}
        text = json.dumps(report, indent=1, ensure_ascii=False)
        options.output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
