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
        loaded[name] = stats
    missing = [name for name in SHIP_CLASS_ORDER if name not in loaded]
    unexpected = sorted(set(loaded).difference(SHIP_CLASS_ORDER))
    if missing or unexpected:
        parts = []
        if missing:
            parts.append(f"missing ship files for: {', '.join(missing)}")
        if unexpected:
            parts.append(f"unlisted ship classes: {', '.join(unexpected)}")
        raise ValueError(f"Invalid ship catalogue in {directory}: {'; '.join(parts)}.")
    return {name: loaded[name] for name in SHIP_CLASS_ORDER}


SHIP_CLASSES = load_ship_classes()
SHIP_NAME_PREFIXES = tuple(WORLD_SHIP_NAME_PREFIXES)
SHIP_NAME_SUFFIXES = tuple(WORLD_SHIP_NAME_SUFFIXES)
SHIP_NAME_COMBINATIONS = tuple(dict.fromkeys(
    name
    for prefix, suffix in itertools.product(SHIP_NAME_PREFIXES, SHIP_NAME_SUFFIXES)
    if len(name := f"The {prefix} {suffix}") <= 24
))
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
    stats = SHIP_CLASSES.get(ship_type, SHIP_CLASSES[DEFAULT_SHIP_CLASS])
    minimum_crew, _ = ship_crew_limits(ship_type)
    minimum_rowers = max(0, int(stats.get("minimum_rowers", 0)))
    maximum_rowers = max(minimum_rowers, int(stats.get("maximum_rowers", minimum_rowers)))
    current_crew = normalise_ship_crew(ship_type, crew)
    return min(maximum_rowers, max(0, minimum_rowers + current_crew - minimum_crew))


def max_broadside_guns(ship_type):
    stats = SHIP_CLASSES.get(ship_type, SHIP_CLASSES[DEFAULT_SHIP_CLASS])
    return max(1, int(stats["max_cannons"]) // 2)


def ship_upgrade_limit(ship_type, upgrade):
    stats = SHIP_CLASSES.get(ship_type, SHIP_CLASSES[DEFAULT_SHIP_CLASS])
    return max(0, int(stats.get("upgrade_limits", {}).get(upgrade, 0)))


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
