from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.errors import TwiggyError
from backend.models import User
from backend.services.accounts import DEMO_EMAILS
from backend.services.rate_limit import (
    Limit,
    count_attempt,
    count_together,
    current_window,
    reject_if_limit_reached,
    seconds_left,
)

MINUTE = 60
HOUR = 3600
DAY = 86_400
WINDOW_NAMES = {MINUTE: "a minute", HOUR: "an hour", DAY: "a day"}

PER_PERSON = {MINUTE: 10, HOUR: 40, DAY: 60}
PER_IP = {MINUTE: 20, HOUR: 60, DAY: 120}
# The demo passwords are public, so these accounts share a smaller pool.
DEMO_MESSAGES_PER_DAY = 300
JUDGE_MESSAGES_PER_DAY = 300
SITE_MESSAGES_PER_DAY = 1000
SITE_MICRODOLLARS_PER_DAY = 2_000_000
# Voice has its own money, so it can never use up what typed messages need.
VOICE_MICRODOLLARS_PER_DAY = 2_000_000
VOICE_MICRODOLLARS_PER_IP = 600_000
JUDGE_VOICE_PER_DAY = 600
VOICE_SPEND_KEY = "voice-spend"
SPEND_KEY = "genie-spend"


def is_judge(user: User) -> bool:
    """Strangers can use up the shared messages and money, but must not lock the judges out."""
    return user.email == get_settings().judge_email.lower()


def personal_limits(user: User, ip: str, use: str = "genie") -> list[Limit]:
    """Keys come from the login and from Vercel, so nothing the browser sends can change them."""
    # Visitors on a shared account are told apart by IP, so one cannot block the others.
    person = f"demo:{ip}" if user.email in DEMO_EMAILS else user.id
    if is_judge(user):
        person = f"judge:{ip}"
    limits = [Limit(f"{use}-user:{person}", count, window) for window, count in PER_PERSON.items()]
    limits += [Limit(f"{use}-ip:{ip}", count, window) for window, count in PER_IP.items()]
    return limits


def shared_limits(user: User) -> list[Limit]:
    if is_judge(user):
        # Its own pool, so a leaked password cannot run up the bill either.
        return [Limit("genie-judge", JUDGE_MESSAGES_PER_DAY, DAY)]
    limits = [Limit("genie-site", SITE_MESSAGES_PER_DAY, DAY)]
    if user.email in DEMO_EMAILS:
        limits.append(Limit("genie-demo", DEMO_MESSAGES_PER_DAY, DAY))
    return limits


def describe_wait(seconds: int) -> str:
    if seconds < 90:
        return f"{seconds} seconds"
    if seconds < 90 * MINUTE:
        return f"{round(seconds / MINUTE)} minutes"
    return f"{round(seconds / HOUR)} hours"


def refuse(limit: Limit, message: str) -> None:
    wait = seconds_left(limit)
    message = f"{message} Please try again in {describe_wait(wait)}."
    raise TwiggyError("RATE_LIMITED", message, 429, {"retry_after_seconds": wait})


def count_message(db: Session, user: User, ip: str) -> None:
    """Count a message before any model runs, and refuse it when a limit is passed."""
    check_spending(db, user)
    count_use(db, personal_limits(user, ip), shared_limits(user))


def count_voice(db: Session, user: User, ip: str, use: str) -> None:
    """Listening and speaking are counted apart from messages, with the same personal limits."""
    shared = [Limit("voice-judge", JUDGE_VOICE_PER_DAY, DAY)] if is_judge(user) else []
    count_use(db, personal_limits(user, ip, use), shared)


def voice_budgets(user: User, ip: str) -> list[Limit]:
    budgets = [Limit(f"{VOICE_SPEND_KEY}:{ip}", VOICE_MICRODOLLARS_PER_IP, DAY)]
    if not is_judge(user):
        budgets.append(Limit(VOICE_SPEND_KEY, VOICE_MICRODOLLARS_PER_DAY, DAY))
    return budgets


@dataclass(frozen=True)
class VoiceCharge:
    """Money taken for one use of voice, and the day it was taken from."""

    keys: list[str]
    microdollars: int
    day: datetime


def reserve_voice_money(db: Session, user: User, ip: str, microdollars: int) -> VoiceCharge:
    """Taken before the paid call, so requests sent at the same moment cannot all slip through."""
    budgets = voice_budgets(user, ip)
    charge = VoiceCharge([budget.key for budget in budgets], microdollars, current_window(DAY))
    totals = [count_attempt(db, budget.key, DAY, amount=microdollars) for budget in budgets]
    passed = [budget for budget, total in zip(budgets, totals, strict=True) if total > budget.count]
    if passed:
        settle_voice_money(db, charge, 0)
        refuse(passed[0], "Voice is used up for today. You can still type to Genie.")
    return charge


def settle_voice_money(db: Session, charge: VoiceCharge, cost: int) -> None:
    """Give back what was not used, or add what was missing."""
    difference = cost - charge.microdollars
    is_next_day = charge.day != current_window(DAY)
    if difference == 0 or (is_next_day and difference < 0):
        # Money from yesterday must not make today's limit higher.
        return
    for key in charge.keys:
        count_attempt(db, key, DAY, amount=difference)


def check_spending(db: Session, user: User) -> None:
    if is_judge(user):
        return
    try:
        reject_if_limit_reached(db, SPEND_KEY, SITE_MICRODOLLARS_PER_DAY, DAY)
    except TwiggyError:
        spending = Limit(SPEND_KEY, SITE_MICRODOLLARS_PER_DAY, DAY)
        refuse(spending, "Genie has answered all the messages it can today.")


def count_use(db: Session, personal: list[Limit], shared: list[Limit]) -> None:
    passed = count_together(db, personal, shared)
    if not passed:
        return
    passed_personal = [limit for limit in passed if limit in personal]
    if not passed_personal:
        refuse(passed[0], "Genie has answered all the messages it can today.")
    longest = max(passed_personal, key=lambda limit: limit.window_seconds)
    window = WINDOW_NAMES[longest.window_seconds]
    refuse(longest, f"You have reached the limit of {longest.count} messages {window}.")


def record_spend(db: Session, microdollars: int) -> None:
    if microdollars > 0:
        count_attempt(db, SPEND_KEY, DAY, amount=microdollars)
