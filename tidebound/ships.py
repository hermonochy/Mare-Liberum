import itertools
import json
import math
from pathlib import Path

from .world_data import (
    DEFAULT_SHIP_CLASS, SHIP_CLASS_ORDER, SHIP_NAME_FALLBACK_PREFIX,
    SHIP_NAME_PREFIXES as WORLD_SHIP_NAME_PREFIXES, SHIP_NAME_SUFFIXES as WORLD_SHIP_NAME_SUFFIXES,
)


SHIP_DATA_DIRECTORY = Path(__file__).resolve().parent.parent / "ships"


def load_ship_classes(directory=SHIP_DATA_DIRECTORY):
    loaded = {}
    for path in Path(directory).glob("*.mare"):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise RuntimeError(f"Unable to load ship data from {path}: {error}") from error
        if document.get("format") != "MARE_SHIP_CLASS" or document.get("version") != 1:
            raise ValueError(f"Unsupported ship data format in {path}.")
        name = str(document.get("name", "")).strip()
        stats = document.get("stats")
        if not name or not isinstance(stats, dict):
            raise ValueError(f"Ship data in {path} is incomplete.")
        if name in loaded:
            raise ValueError(f"Duplicate ship class {name!r} in {directory}.")
        for key in ("hull_profile", "masts", "outfitting"):
            if key in stats:
                stats[key] = tuple(stats[key])
        try:
            capacity = float(stats["outfit_capacity"])
            standard_space = float(stats["standard_outfit_space"])
            running_cost = float(stats.get("costs", 0.0))
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            raise ValueError(f"Ship class {name!r} in {path} must define valid outfit capacity and running-cost values.") from error
        if not all(math.isfinite(value) for value in (capacity, standard_space, running_cost)) or capacity <= 0:
            raise ValueError(f"Ship class {name!r} in {path} has invalid numeric capacity or running-cost values.")
        stats["costs"] = running_cost
        loaded[name] = stats
    boats = sorted((name for name in loaded if name not in SHIP_CLASS_ORDER and "stowed_space" in loaded[name]), key=lambda name: loaded[name]["cost"])
    missing = [name for name in SHIP_CLASS_ORDER if name not in loaded]
    unexpected = sorted(set(loaded).difference(SHIP_CLASS_ORDER, boats))
    if missing or unexpected:
        parts = []
        if missing:
            parts.append(f"missing ship files for: {', '.join(missing)}")
        if unexpected:
            parts.append(f"unlisted ship classes: {', '.join(unexpected)}")
        raise ValueError(f"Invalid ship catalogue in {directory}: {'; '.join(parts)}.")
    return {name: loaded[name] for name in (*SHIP_CLASS_ORDER, *boats)}


SHIP_CLASSES = load_ship_classes()
SHIP_NAME_PREFIXES = tuple(WORLD_SHIP_NAME_PREFIXES)
SHIP_NAME_SUFFIXES = tuple(WORLD_SHIP_NAME_SUFFIXES)
SHIP_NAME_COMBINATIONS = tuple(dict.fromkeys(
    name
    for prefix, suffix in itertools.product(SHIP_NAME_PREFIXES, SHIP_NAME_SUFFIXES)
    if len(name := f"The {prefix} {suffix}") <= 24
))
FITS_ABOARD = 0.62


def is_ships_boat(ship_type):
    """Whether this class is carried by other ships. stowed_space is the outfit room one takes up on deck."""
    return "stowed_space" in SHIP_CLASSES.get(ship_type, {})


def can_carry_boat(ship_type, boat):
    return not is_ships_boat(ship_type) and SHIP_CLASSES[boat]["length"] <= SHIP_CLASSES[ship_type]["length"] * FITS_ABOARD


def pulls_oars(ship_type, rowers):
    """Whether there is anybody at the oars. One pair of hands moves her, though not far or fast."""
    return rowers >= 1 and float(SHIP_CLASSES.get(ship_type, SHIP_CLASSES[DEFAULT_SHIP_CLASS]).get("oar_power", 0.0)) > 0.0


def ship_crew_limits(ship_type):
    stats = SHIP_CLASSES.get(ship_type, SHIP_CLASSES[DEFAULT_SHIP_CLASS])
    minimum = max(1, int(stats.get("min_crew", 1)))
    maximum = max(minimum, int(stats.get("max_crew", minimum)))
    return minimum, maximum


def normalise_ship_crew(ship_type, crew=None):
    minimum, maximum = ship_crew_limits(ship_type)
    if crew is None:
        return minimum
    try:
        value = int(crew)
    except (TypeError, ValueError, OverflowError):
        value = minimum
    return max(0, min(maximum, value))


def ship_rower_count(ship_type, crew):
    """Hands that can be spared for the oars. Short of her minimum crew, a ship has fewer rowers in the same proportion."""
    stats = SHIP_CLASSES.get(ship_type, SHIP_CLASSES[DEFAULT_SHIP_CLASS])
    minimum_crew, _ = ship_crew_limits(ship_type)
    minimum_rowers = max(0, int(stats.get("minimum_rowers", 0)))
    maximum_rowers = max(minimum_rowers, int(stats.get("maximum_rowers", minimum_rowers)))
    current_crew = normalise_ship_crew(ship_type, crew)
    if current_crew < minimum_crew:
        return min(current_crew, math.ceil(minimum_rowers * current_crew / minimum_crew))
    return min(maximum_rowers, minimum_rowers + current_crew - minimum_crew)


def max_broadside_guns(ship_type):
    stats = SHIP_CLASSES.get(ship_type, SHIP_CLASSES[DEFAULT_SHIP_CLASS])
    return max(0 if is_ships_boat(ship_type) else 1, int(stats["max_cannons"]) // 2)


def ship_outfit_capacity(ship_type):
    stats = SHIP_CLASSES.get(ship_type, SHIP_CLASSES[DEFAULT_SHIP_CLASS])
    return max(0.0, float(stats.get("outfit_capacity", 0.0)))


def ship_outfit_usage(ship_type, upgrades=None, customisation=None, cannon_loadout=None):
    from .outfit_catalogue import OUTFIT_UPGRADES, outfit_option

    stats = SHIP_CLASSES.get(ship_type, SHIP_CLASSES[DEFAULT_SHIP_CLASS])
    values = upgrades if isinstance(upgrades, dict) else {}
    selected = customisation if isinstance(customisation, dict) else {}
    usage = float(stats.get("standard_outfit_space", 0.0))
    for key, definition in OUTFIT_UPGRADES.items():
        usage += max(0, int(values.get(key, 0))) * float(definition.get("space", 0.0))
    for category, option in selected.items():
        if category == "cannon_type":
            continue
        usage += float(outfit_option(category, option).get("space", 0.0))
    if isinstance(cannon_loadout, dict):
        for cannon_type, count in cannon_loadout.items():
            usage += max(0, int(count)) * float(outfit_option("cannon_type", cannon_type).get("space", 0.0))
    return usage


def ship_weekly_running_cost(ship_type, upgrades=None, customisation=None, cannon_loadout=None):
    from .outfit_catalogue import OUTFIT_UPGRADES, outfit_option

    stats = SHIP_CLASSES.get(ship_type, SHIP_CLASSES[DEFAULT_SHIP_CLASS])
    total = float(stats.get("costs", 0.0))
    levels = upgrades if isinstance(upgrades, dict) else {}
    selected = customisation if isinstance(customisation, dict) else {}
    for key, definition in OUTFIT_UPGRADES.items():
        total += max(0, int(levels.get(key, 0))) * float(definition.get("costs", 0.0))
    for category, option in selected.items():
        if category == "cannon_type":
            continue
        total += float(outfit_option(category, option).get("costs", 0.0))
    if isinstance(cannon_loadout, dict):
        for cannon_type, count in cannon_loadout.items():
            total += max(0, int(count)) * float(outfit_option("cannon_type", cannon_type).get("costs", 0.0))
    return total


def ship_outfit_space_remaining(ship_type, upgrades=None, customisation=None, cannon_loadout=None):
    return ship_outfit_capacity(ship_type) - ship_outfit_usage(ship_type, upgrades, customisation, cannon_loadout)


def ship_outfit_max_additional_upgrade_count(ship_type, upgrades, customisation=None,
                                             cannon_loadout=None, upgrade_key="", requested=None):
    from .outfit_catalogue import outfit_upgrade
    from .ship_armament import normalise_cannon_loadout

    key = str(upgrade_key)
    definition = outfit_upgrade(key)
    if not definition:
        return 0
    space = float(definition.get("space", 0.0))
    levels = dict(upgrades) if isinstance(upgrades, dict) else {}
    current_level = max(0, int(levels.get(key, 0)))
    maximum_requested = max(0, int(requested)) if requested is not None else None
    install_limit = definition.get("install_limit")
    if install_limit is not None:
        maximum_by_limit = max(0, int(install_limit) - current_level)
        maximum_requested = maximum_by_limit if maximum_requested is None else min(maximum_requested, maximum_by_limit)
    if maximum_requested == 0:
        return 0
    if space <= 0:
        return maximum_requested if maximum_requested is not None else 0
    selected = dict(customisation) if isinstance(customisation, dict) else {}
    selected_type = selected.get("cannon_type", "Standard Culverins")
    loadout = normalise_cannon_loadout(cannon_loadout, ship_type, selected_type, levels.get("cannons", 0))
    stats = SHIP_CLASSES.get(ship_type, SHIP_CLASSES[DEFAULT_SHIP_CLASS])
    fitted = 0
    while maximum_requested is None or fitted < maximum_requested:
        if key == "cannons" and current_level >= max(0, max_broadside_guns(ship_type) - int(stats.get("guns", 1))):
            break
        candidate_levels = dict(levels)
        candidate_levels[key] = current_level + 1
        candidate_loadout = loadout
        if key == "cannons":
            candidate_loadout = normalise_cannon_loadout(
                loadout, ship_type, selected_type, candidate_levels["cannons"]
            )
        projected = ship_outfit_usage(ship_type, candidate_levels, selected,
                                      candidate_loadout)
        if projected > ship_outfit_capacity(ship_type) + 0.0001:
            break
        fitted += 1
        levels = candidate_levels
        current_level += 1
        loadout = candidate_loadout
    return fitted


def generate_ship_name(rng, used_names=None):
    used = used_names if used_names is not None else set()
    combinations = SHIP_NAME_COMBINATIONS
    available_count = len(combinations) - len(used.intersection(combinations))
    if available_count <= 0:
        serial = len(used) + 1
        while True:
            candidate = f"{SHIP_NAME_FALLBACK_PREFIX} {serial}"
            if candidate not in used:
                used.add(candidate)
                return candidate
            serial += 1
    start = rng.randrange(len(combinations))
    stride = rng.randrange(1, len(combinations))
    while math.gcd(stride, len(combinations)) != 1:
        stride = rng.randrange(1, len(combinations))
    index = start
    for _ in range(len(combinations)):
        candidate = combinations[index]
        if candidate not in used:
            used.add(candidate)
            return candidate
        index = (index + stride) % len(combinations)
    serial = len(used) + 1
    candidate = f"{SHIP_NAME_FALLBACK_PREFIX} {serial}"
    while candidate in used:
        serial += 1
        candidate = f"{SHIP_NAME_FALLBACK_PREFIX} {serial}"
    used.add(candidate)
    return candidate
