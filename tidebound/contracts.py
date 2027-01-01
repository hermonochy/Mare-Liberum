"""What work is worth, and how long it ought to take. Missions and the job board both use these sums."""
import math
from dataclasses import dataclass

from . import world_data
from .ships import SHIP_CLASSES
from .voyage_calendar import SIMULATION_SECONDS_PER_GAME_DAY

UNITS_PER_LEAGUE = 300.0
RATES = {
    "call_out": 40.0,
    "per_league": 2.1,
    "per_ton": 2.0, "per_ton_league": 0.022,
    "per_passenger": 9.0, "per_passenger_league": 0.10,
    "danger": 170.0,
    "risk": 260.0,
    "most_urgent": 0.65, "unhurried_slack": 2.4, "no_slack": 1.1,
    "average_speed": 86.0, "speed_made_good": 0.43,
    "slack": 3.0, "spare_days": 7.0, "days_per_fight": 4.0, "days_per_task": 3.0,
    "express_slack": 1.45, "express_spare_days": 1.0,
    "job_share": 0.85,
}
ATTRIBUTE_DANGER = {"veteran": 1.35, "aggressive": 1.15, "stubborn": 1.1, "fleeing": 0.7, "yielding": 0.5}
SUPPORT_WORTH = 0.35
LEAST_DANGER_SHARE = 0.45


@dataclass
class Terms:
    """A piece of work, as somebody haggling over it would describe it."""

    leagues: float = 0.0
    passengers: int = 0
    tons: float = 0.0
    danger: float = 0.0
    risk: float = 0.0
    fights: int = 0
    tasks: int = 0
    days: float = 0.0
    express: bool = False


def rate(name):
    return float(world_data.CONTRACT_RATES.get(name, RATES[name]))


def sailing_days(leagues, top_speed=None):
    """How long the distance takes in a ship of this speed, or in an ordinary one, with ordinary luck."""
    speed = rate("average_speed") if top_speed is None else max(40.0, top_speed * rate("speed_made_good"))
    return leagues * UNITS_PER_LEAGUE / speed / SIMULATION_SECONDS_PER_GAME_DAY


def days_allowed(terms, top_speed=None):
    """A deadline. Express work leaves no time for anything else. Everything else allows for weather, delays and detours."""
    voyage = max(sailing_days(terms.leagues), sailing_days(terms.leagues, top_speed))
    if terms.express:
        return math.ceil(voyage * rate("express_slack") + rate("express_spare_days"))
    return math.ceil(voyage * rate("slack") + rate("spare_days") + terms.fights * rate("days_per_fight") + terms.tasks * rate("days_per_task"))


def urgency(terms):
    """1 for work that can wait, rising as the time allowed closes on the time it takes."""
    days = terms.days or (days_allowed(terms) if terms.express else 0.0)
    if days <= 0.0 or terms.leagues <= 0.0:
        return 1.0
    slack = days / max(0.5, sailing_days(terms.leagues))
    hurry = (rate("unhurried_slack") - slack) / (rate("unhurried_slack") - rate("no_slack"))
    return 1.0 + rate("most_urgent") * max(0.0, min(1.0, hurry))


def fair_price(terms, factor=1.0):
    """The going rate, to the nearest five gold."""
    carriage = (
        rate("call_out") + terms.leagues * rate("per_league")
        + terms.tons * (rate("per_ton") + terms.leagues * rate("per_ton_league"))
        + terms.passengers * (rate("per_passenger") + terms.leagues * rate("per_passenger_league"))
    )
    peril = terms.danger * rate("danger") + terms.risk * rate("risk")
    return max(5, int(round((carriage * urgency(terms) + peril) * factor / 5.0)) * 5)


def fighting_strength(ship_class, attributes=()):
    """About 1 for a brig, 2 for a frigate."""
    stats = SHIP_CLASSES[ship_class]
    strength = math.sqrt(max(1.0, stats["hull"]) / 100.0) * 0.58 + math.sqrt(max(1.0, stats["guns"]) / 3.0) * 0.42
    for attribute in attributes:
        strength *= ATTRIBUTE_DANGER.get(attribute, 1.0)
    return strength


def danger_of(enemies, support=()):
    """How dangerous a fight is. enemies and support are (ship class, attributes) pairs, and help makes it less so."""
    threat = sum(fighting_strength(*enemy) for enemy in enemies)
    help_at_hand = sum(fighting_strength(*ship) for ship in support) * SUPPORT_WORTH
    return max(threat * LEAST_DANGER_SHARE, threat - help_at_hand)
