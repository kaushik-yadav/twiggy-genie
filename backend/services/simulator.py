import math
from datetime import datetime, timedelta

# Seconds after ordering when each stage starts. A full delivery takes five minutes.
STAGE_STARTS = {
    "PLACED": 0,
    "ACCEPTED": 30,
    "PREPARING": 90,
    "OUT_FOR_DELIVERY": 180,
    "DELIVERED": 300,
}

CANCELLABLE_STAGES = ("PLACED", "ACCEPTED")


def stage_at(placed_at: datetime, cancelled_at: datetime | None, now: datetime) -> str:
    """Work out the stage from the clock, so no background worker is needed."""
    if cancelled_at is not None:
        return "CANCELLED"
    seconds = (now - placed_at).total_seconds()
    current = "PLACED"
    for stage, start in STAGE_STARTS.items():
        if seconds >= start:
            current = stage
    return current


def seconds_to_next_stage(placed_at: datetime, now: datetime) -> float | None:
    """None when the order is delivered."""
    seconds = (now - placed_at).total_seconds()
    waits = [start - seconds for start in STAGE_STARTS.values() if start > seconds]
    return min(waits) if waits else None


def describe_arrival(placed_at: datetime, cancelled_at: datetime | None, now: datetime) -> str:
    """The time that is left, because 'in 5 minutes' is wrong for an order on its way."""
    if cancelled_at is not None:
        return "This order was cancelled and will not arrive."
    seconds_left = STAGE_STARTS["DELIVERED"] - (now - placed_at).total_seconds()
    if seconds_left <= 0:
        return "This order was delivered."
    minutes = math.ceil(seconds_left / 60)
    unit = "minute" if minutes == 1 else "minutes"
    return f"Arrives in about {minutes} {unit}. Tracking uses a sped-up demo clock."


def stage_times(placed_at: datetime) -> dict[str, datetime]:
    return {stage: placed_at + timedelta(seconds=start) for stage, start in STAGE_STARTS.items()}
