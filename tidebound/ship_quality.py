from .world_data import SHIP_CLASS_GROUPS, SHIP_QUALITY_CONFIG, FACTION_SETTINGS
from .ships import SHIP_CLASSES
from .outfit_catalogue import outfit_option


NPC_TO_PLAYER_DAMAGE_SCALE = float(SHIP_QUALITY_CONFIG["NPC_TO_PLAYER_DAMAGE_SCALE"])
QUALITY_LIMITS = {key: tuple(bounds) for key, bounds in SHIP_QUALITY_CONFIG["QUALITY_LIMITS"].items()}


def default_ship_quality():
    return {key: 1.0 for key in QUALITY_LIMITS}


def normalise_ship_quality(value=None):
    source = value if isinstance(value, dict) else {}
    result = {}
    for key, (low, high) in QUALITY_LIMITS.items():
        try:
            number = float(source.get(key, 1.0))
        except (TypeError, ValueError):
            number = 1.0
        if not math_is_finite(number):
            number = 1.0
        result[key] = min(high, max(low, number))
    return result


def roll_ship_quality(rng):
    quality = {}
    spreads = SHIP_QUALITY_CONFIG["QUALITY_SPREADS"]
    for key, (low, high) in QUALITY_LIMITS.items():
        quality[key] = min(high, max(low, rng.gauss(1.0, spreads[key])))
    return quality


def veteran_ship_quality(quality):
    """The guns, powder and drill of a crew that has done this before. Her timbers are no younger for it."""
    values = normalise_ship_quality(quality)
    return {key: value if key == "hull" else max(value, high) for (key, value), (_, high) in zip(values.items(), QUALITY_LIMITS.values())}


def math_is_finite(value):
    return value == value and value not in (float("inf"), float("-inf"))


def ship_damage_quality(quality):
    values = normalise_ship_quality(quality)
    low, high = SHIP_QUALITY_CONFIG["DAMAGE_QUALITY_MULTIPLIER_LIMITS"]
    return min(high, max(low, values["weapons"] * values["powder"]))


def ship_reload_quality(quality):
    values = normalise_ship_quality(quality)
    low, high = SHIP_QUALITY_CONFIG["RELOAD_QUALITY_MULTIPLIER_LIMITS"]
    return min(high, max(low, 1.0 / (values["crew"] * values["maintenance"])))


def ship_aim_quality(quality):
    values = normalise_ship_quality(quality)
    low, high = SHIP_QUALITY_CONFIG["AIM_QUALITY_MULTIPLIER_LIMITS"]
    return min(high, max(low, values["aim"]))


def ship_hull_quality(quality):
    return normalise_ship_quality(quality)["hull"]


def roll_npc_cannon_type(rng, ship_type, faction=None):
    faction = FACTION_SETTINGS["PIRATE_FACTION"] if faction is None else faction
    small_hulls = set(SHIP_CLASS_GROUPS["small_hulls"])
    groups = SHIP_QUALITY_CONFIG["QUALITY_FACTION_GROUPS"]
    loadouts = SHIP_QUALITY_CONFIG["QUALITY_CANNON_LOADOUTS"]
    if faction in groups["naval"]:
        choices = loadouts["naval"]
    elif faction in groups["merchant"]:
        choices = loadouts["merchant"]
    elif ship_type in small_hulls:
        choices = loadouts["small_hull"]
    else:
        choices = loadouts["large_hull"]
    stats = SHIP_CLASSES.get(ship_type)
    if stats is not None:
        available_space = max(0.0, float(stats.get("outfit_capacity", 0.0))
                              - float(stats.get("standard_outfit_space", 0.0)))
        gun_pairs = max(1, int(stats.get("guns", 1)))
        choices = [
            (name, weight) for name, weight in choices
            if gun_pairs * float(outfit_option("cannon_type", name).get("space", 0.0))
            <= available_space + 0.0001
        ]
    if not choices:
        return "Standard Culverins"
    return rng.choices([name for name, _ in choices], weights=[weight for _, weight in choices], k=1)[0]


def ship_quality_description(quality):
    values = normalise_ship_quality(quality)
    mean = sum(values.values()) / len(values)
    if mean >= 1.075:
        return "Exceptional"
    if mean >= 1.025:
        return "Well-kept"
    if mean >= 0.975:
        return "Serviceable"
    if mean >= 0.925:
        return "Worn"
    return "Poorly maintained"
