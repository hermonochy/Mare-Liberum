import json
from pathlib import Path


WORLD_DATA_FILE = Path(__file__).resolve().parent.parent / "world.archipelago"
EXPECTED_FORMAT = "MARE_ARCHIPELAGO"


def load_world_data(path=WORLD_DATA_FILE):
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Unable to load archipelago data from {path}: {error}") from error
    if document.get("format") != EXPECTED_FORMAT or document.get("version") != 1:
        raise ValueError(f"Unsupported archipelago data format in {path}.")
    objects = document.get("objects")
    if not isinstance(objects, dict):
        raise ValueError(f"Archipelago data in {path} has no objects section.")
    required = {
        "REGIONAL_PORT_DATA", "REGIONAL_PORT_FACTIONS", "MULTI_PORT_ISLAND_GROUPS",
        "FACTION_PORT_DATA", "SCATTERED_CAY_ANCHORS", "BASE_LAND_POLYGONS",
        "STARTING_PORT_DATA", "STARTING_TREASURE_DATA", "REEF_ANCHORS",
        "SHIPWRECK_DATA", "REEF_TARGET_COUNT", "REEF_SIZE_PROFILES", "REEF_NAMES",
    }
    missing = sorted(required.difference(objects))
    if missing:
        raise ValueError(f"Archipelago data is missing: {', '.join(missing)}")
    return objects


WORLD_OBJECTS = load_world_data()

REGIONAL_PORT_DATA = WORLD_OBJECTS["REGIONAL_PORT_DATA"]
REGIONAL_PORT_FACTIONS = WORLD_OBJECTS["REGIONAL_PORT_FACTIONS"]
MULTI_PORT_ISLAND_GROUPS = WORLD_OBJECTS["MULTI_PORT_ISLAND_GROUPS"]
FACTION_PORT_DATA = WORLD_OBJECTS["FACTION_PORT_DATA"]
SCATTERED_CAY_ANCHORS = WORLD_OBJECTS["SCATTERED_CAY_ANCHORS"]
BASE_LAND_POLYGONS = WORLD_OBJECTS["BASE_LAND_POLYGONS"]
STARTING_PORT_DATA = WORLD_OBJECTS["STARTING_PORT_DATA"]
STARTING_TREASURE_DATA = WORLD_OBJECTS["STARTING_TREASURE_DATA"]
REEF_ANCHORS = WORLD_OBJECTS["REEF_ANCHORS"]
SHIPWRECK_DATA = WORLD_OBJECTS["SHIPWRECK_DATA"]
REEF_TARGET_COUNT = WORLD_OBJECTS["REEF_TARGET_COUNT"]
REEF_SIZE_PROFILES = WORLD_OBJECTS["REEF_SIZE_PROFILES"]
REEF_NAMES = WORLD_OBJECTS["REEF_NAMES"]
