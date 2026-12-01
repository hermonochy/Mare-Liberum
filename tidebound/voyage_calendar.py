from datetime import datetime, timedelta
import math

from .world_data import VOYAGE_CALENDAR


VOYAGE_EPOCH = datetime(*VOYAGE_CALENDAR["EPOCH"])
SIMULATION_SECONDS_PER_GAME_DAY = float(VOYAGE_CALENDAR["SIMULATION_SECONDS_PER_GAME_DAY"])
MONTH_ABBREVIATIONS = tuple(VOYAGE_CALENDAR["MONTH_ABBREVIATIONS"])


def voyage_datetime(world_time):
    try:
        elapsed = float(world_time)
    except (TypeError, ValueError, OverflowError):
        elapsed = 0.0
    if not math.isfinite(elapsed):
        elapsed = 0.0
    elapsed = max(0.0, elapsed)
    return VOYAGE_EPOCH + timedelta(days=elapsed / SIMULATION_SECONDS_PER_GAME_DAY)


def format_voyage_datetime(world_time):
    current = voyage_datetime(world_time)
    month = MONTH_ABBREVIATIONS[current.month - 1]
    return f"{current.day:02d} {month} {current.year:04d}  ·  {current.hour:02d}:{current.minute:02d}"
