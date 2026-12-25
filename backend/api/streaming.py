import json

NO_BUFFERING = {"Cache-Control": "no-store", "X-Accel-Buffering": "no"}


def format_event(body: dict) -> str:
    """One server-sent event."""
    return f"data: {json.dumps(body, ensure_ascii=False)}\n\n"
