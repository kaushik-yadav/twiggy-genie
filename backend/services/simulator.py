from datetime import datetime, timedelta

# Seconds after ordering when each stage starts. A full delivery takes five minutes.
STAGE_STARTS = {
    "PLACED": 0,
    "ACCEPTED": 30,
    "PREPARING": 90,
    "OUT_FOR_DELIVERY": 180,
    "DELIVERED": 300,
}

TRACKING_NOTE = "Tracking uses a sped-up demo clock: every order is delivered in 5 minutes."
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


def stage_times(placed_at: datetime) -> dict[str, datetime]:
    return {stage: placed_at + timedelta(seconds=start) for stage, start in STAGE_STARTS.items()}
