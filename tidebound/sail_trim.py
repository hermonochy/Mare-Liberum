"""How a ship sets her canvas to the wind."""
import math
from typing import NamedTuple

SHARPEST_BRACE = 52.0
WIDEST_BOOM = 78.0
CLOSEST_BOOM = 7.0
BRACING_SPEED = 55.0
GYBING_SPEED = 95.0
DEAD_AFT = 14.0


class SailTrim(NamedTuple):
    """Angles in degrees from the ship's centreline, positive to starboard."""

    brace: float = 12.0
    boom: float = 34.0
    fill: float = 1.0
    flag: float = 24.0


BROADSIDE_TRIM = SailTrim()


def turn_between(first, second):
    """The shortest turn from one bearing to another."""
    return (second - first + 180.0) % 360.0 - 180.0


def ideal_trim(heading, wind_angle, leeward=1):
    """The trim for a heading. wind_angle is where the wind is blowing to; leeward keeps the boom's side when running."""
    off_bow = turn_between(heading, wind_angle)
    side = leeward if abs(off_bow) < DEAD_AFT else math.copysign(1.0, off_bow)
    brace = max(-SHARPEST_BRACE, min(SHARPEST_BRACE, off_bow * 0.5))
    boom = side * max(CLOSEST_BOOM, min(WIDEST_BOOM, (180.0 - abs(off_bow)) * 0.5))
    fill = max(0.12, math.cos(math.radians(off_bow - brace)) ** 0.6 if abs(off_bow - brace) < 90.0 else 0.0)
    return SailTrim(brace, boom, fill, off_bow)


class Rigging:
    """One ship's sails as they are at this moment, hauled round towards the ideal trim."""

    def __init__(self, heading, wind_angle):
        self.trim = ideal_trim(heading, wind_angle)

    def haul(self, heading, wind_angle, seconds):
        wanted = ideal_trim(heading, wind_angle, math.copysign(1.0, self.trim.boom))

        def ease(now, target, speed):
            return now + max(-speed * seconds, min(speed * seconds, target - now))
        self.trim = SailTrim(
            ease(self.trim.brace, wanted.brace, BRACING_SPEED), ease(self.trim.boom, wanted.boom, GYBING_SPEED),
            ease(self.trim.fill, wanted.fill, 1.4), wanted.flag,
        )
        return self.trim
