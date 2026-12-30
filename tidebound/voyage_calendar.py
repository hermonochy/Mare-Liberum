from datetime import datetime, timedelta
import math

from .world_data import VOYAGE_CALENDAR


VOYAGE_EPOCH = datetime(*VOYAGE_CALENDAR["EPOCH"])
SIMULATION_SECONDS_PER_GAME_DAY = float(VOYAGE_CALENDAR["SIMULATION_SECONDS_PER_GAME_DAY"])


def voyage_datetime(world_time):
    try:
        elapsed = float(world_time)
    except (TypeError, ValueError, OverflowError):
        elapsed = 0.0
    if not math.isfinite(elapsed):
        elapsed = 0.0
    elapsed = max(0.0, elapsed)
    return VOYAGE_EPOCH + timedelta(days=elapsed / SIMULATION_SECONDS_PER_GAME_DAY)


WATCHES = ("middle watch", "morning watch", "forenoon watch", "afternoon watch", "dog watch", "first watch")


def format_voyage_day(world_time):
    """The date written out in full, such as 1 January 1715."""
    return f"{voyage_datetime(world_time):%d %B %Y}".lstrip("0")


def format_watch(hour):
    """The hour to the nearest ten minutes, and the watch that is on deck."""
    tens = int(hour % 24.0 * 6)
    return f"{tens // 6}:{tens % 6}0, {WATCHES[tens // 24]}"
