import importlib
import json
import sys
from pathlib import Path


WORLD_ROOT = Path(__file__).resolve().parent.parent / "world"
EXPECTED_FORMAT = "MARE_ARCHIPELAGO"
REQUIRED_OBJECTS = {
    "REGIONAL_PORT_DATA", "REGIONAL_PORT_FACTIONS", "MULTI_PORT_ISLAND_GROUPS",
    "FACTION_PORT_DATA", "SCATTERED_CAY_ANCHORS", "BASE_LAND_POLYGONS",
    "STARTING_PORT_DATA", "STARTING_TREASURE_DATA", "REEF_ANCHORS",
    "SHIPWRECK_DATA", "REEF_TARGET_COUNT", "REEF_SIZE_PROFILES", "REEF_NAMES",
    "SHIP_CLASS_ORDER", "SHIP_NAME_PREFIXES", "SHIP_NAME_SUFFIXES", "WORLD_SETTINGS",
    "FACTION_COLOURS", "SHIP_LIVERIES", "INITIAL_PIRATE_DATA", "STARTING_SHIP_POSITION",
    "STARTING_SHIP_HEADING", "STARTING_PORT_NAME", "STARTING_SHIP_CLASS", "STARTING_SHIP_NAME",
    "STARTING_SHIP_LIVERY", "STARTING_SHIP_UPGRADES", "STARTING_FLEET_ORDER", "STARTING_RANDOM_SEED",
    "INITIAL_TRAFFIC_COUNT", "INITIAL_TRAFFIC_SPAWN_INTERVAL", "STARTING_CAMERA_ZOOM",
    "STARTING_SAIL_SETTING", "STARTING_WIND", "STARTING_GOLD", "STARTING_JOURNAL",
    "PORT_GREETING_TEXT", "PORT_NEWS_TEXT", "PORT_TEXT_TEMPLATES", "FACTION_NAMES", "TRADE_GOODS",
    "FACTION_PRODUCES", "FACTION_WANTS", "TRAFFIC_ROLES", "ADMIRAL_NAMES",
    "PORT_SERVICE_CONFIG", "PORT_SERVICE_DATA", "SHIPYARD_DEFINITIONS", "SETTLEMENT_PROFILES",
    "PORT_CATALOGUE_DATA", "VOYAGE_CALENDAR", "HARBOUR_GEOMETRY", "WORLD_GENERATION",
    "ISLAND_FEATURE_GENERATION", "REGION_MAP_LABELS", "STARTING_TOAST", "DEFAULT_STARTING_PORT",
    "DEFAULT_PLAYER_SHIP_NAME", "DEFAULT_WORLD_REGION", "REGION_MAP_LABEL_DATA",
    "STARTING_TUTORIAL_JOURNAL", "ECONOMY_SETTINGS", "DEFAULT_SHIP_CLASS",
    "SHIP_NAME_FALLBACK_PREFIX", "SHIP_CLASS_GROUPS", "SHIP_SPAWN_POOLS", "MISSION_SUPPORT_CONFIG",
    "FACTION_SETTINGS", "TRAFFIC_FACTION_WEIGHTS", "FACTION_VISUALS", "SHIP_QUALITY_CONFIG",
    "TRADE_GOODS_RULES", "TRAFFIC_ROLE_SELECTION", "SETTLEMENT_GENERATION", "REEF_GENERATION",
    "WORLD_LAYOUT_TRANSFORM", "SINGLE_PORT_LAYOUT",
}
OPTIONAL_WORLD_OBJECTS = ("ISLAND_NAMES", "ISLAND_PROPERTIES", "SCATTERED_CAY_NAMES", "SCATTERED_CAY_OUTLINES", "REEF_OUTLINES", "PORT_SETTLEMENT_PROFILES", "BOARDING_CONFIG", "PORT_CURIOSITIES", "PORT_VISTAS", "SHIP_ATTRIBUTES", "LANDFALLS", "CONTRACT_RATES")
for _optional_key in OPTIONAL_WORLD_OBJECTS:
    globals()[_optional_key] = {}
WORLD_BINDINGS = tuple(sorted(REQUIRED_OBJECTS))


def load_world_data(path=None):
    source = Path(path) if path is not None else WORLD_DATA_FILE
    try:
        document = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Unable to load world data from {source}: {error}") from error
    if document.get("format") != EXPECTED_FORMAT or document.get("version") != 1:
        raise ValueError(f"Unsupported world data format in {source}.")
    objects = document.get("objects")
    if not isinstance(objects, dict):
        raise ValueError(f"World data in {source} has no objects section.")
    missing = sorted(REQUIRED_OBJECTS.difference(objects))
    if missing:
        raise ValueError(f"World data is missing: {', '.join(missing)}")
    return objects


def discover_worlds():
    records = []
    if not WORLD_ROOT.is_dir():
        return records
    for directory in sorted((item for item in WORLD_ROOT.iterdir() if item.is_dir()), key=lambda item: item.name.casefold()):
        world_file = directory / "world.mare"
        missions_directory = directory / "missions"
        if not world_file.is_file() or not missions_directory.is_dir():
            continue
        objects = load_world_data(world_file)
        settings = objects.get("WORLD_SETTINGS", {})
        records.append({
            "id": directory.name,
            "name": str(settings.get("WORLD_NAME", directory.name.replace("_", " ").replace("-", " ").title())),
            "directory": directory,
            "world_file": world_file,
            "missions_directory": missions_directory,
            "is_default": bool(settings.get("IS_DEFAULT_WORLD", False)),
        })
    return records


def _world_record(world_id):
    identifier = str(world_id or "").strip()
    for record in discover_worlds():
        if record["id"] == identifier:
            return record
    raise ValueError(f"World '{identifier}' was not found or is missing world.mare and missions/.")


def _bind_world(record):
    global ACTIVE_WORLD_ID, ACTIVE_WORLD_NAME, ACTIVE_WORLD_DIRECTORY
    global ACTIVE_WORLD_MISSIONS_DIRECTORY, ACTIVE_WORLD_IS_DEFAULT, WORLD_DATA_FILE
    global MISSION_DIR, WORLD_OBJECTS, WORLD_SETTINGS, MAP_DESIGN_WIDTH, MAP_DESIGN_HEIGHT
    global WORLD_SCALE, SEA_COLOUR, FACTION_COLOURS, SHIP_LIVERIES, STARTING_SHIP_POSITION
    global STARTING_WIND, STARTING_JOURNAL, FACTION_NAMES, FACTION_PRODUCES, FACTION_WANTS
    global INITIAL_PIRATE_DATA, SETTLEMENT_PROFILES, PORT_SETTLEMENT_PROFILES, SHIPYARD_DEFINITIONS

    objects = load_world_data(record["world_file"])
    ACTIVE_WORLD_ID = record["id"]
    ACTIVE_WORLD_NAME = record["name"]
    ACTIVE_WORLD_DIRECTORY = record["directory"]
    ACTIVE_WORLD_MISSIONS_DIRECTORY = record["missions_directory"]
    ACTIVE_WORLD_IS_DEFAULT = bool(record["is_default"])
    WORLD_DATA_FILE = record["world_file"]
    MISSION_DIR = record["missions_directory"]
    WORLD_OBJECTS = objects

    for key in WORLD_BINDINGS:
        globals()[key] = objects[key]
    for key in OPTIONAL_WORLD_OBJECTS:
        globals()[key] = objects.get(key, {})

    for port_name, profile in PORT_SERVICE_DATA.items():
        if not isinstance(profile, dict):
            raise ValueError(f"Port service profile for {port_name!r} must be an object.")
        if "shipyards" in profile:
            yard_ids = profile["shipyards"]
            if not isinstance(yard_ids, list):
                raise ValueError(f"Shipyards for port {port_name!r} must be a list.")
            unknown_yards = sorted(set(yard_ids).difference(SHIPYARD_DEFINITIONS))
            if unknown_yards:
                raise ValueError(f"Port {port_name!r} references unknown shipyards: {', '.join(unknown_yards)}")

    for yard_id, yard in SHIPYARD_DEFINITIONS.items():
        if not isinstance(yard, dict) or not isinstance(yard.get("ship_classes"), list):
            raise ValueError(f"Shipyard definition {yard_id!r} must define a ship_classes list.")
        unknown_classes = sorted(set(yard["ship_classes"]).difference(SHIP_CLASS_ORDER))
        if unknown_classes:
            raise ValueError(f"Shipyard definition {yard_id!r} references unknown ship classes: {', '.join(unknown_classes)}")

    WORLD_SETTINGS = WORLD_OBJECTS["WORLD_SETTINGS"]
    MAP_DESIGN_WIDTH = int(WORLD_SETTINGS["MAP_DESIGN_WIDTH"])
    MAP_DESIGN_HEIGHT = int(WORLD_SETTINGS["MAP_DESIGN_HEIGHT"])
    WORLD_SCALE = float(WORLD_SETTINGS["WORLD_SCALE"])
    SEA_COLOUR = tuple(WORLD_SETTINGS["SEA_COLOUR"])
    FACTION_COLOURS = {name: tuple(colour) for name, colour in WORLD_OBJECTS["FACTION_COLOURS"].items()}
    SHIP_LIVERIES = [
        (name, tuple(hull), tuple(trim), tuple(sail))
        for name, hull, trim, sail in WORLD_OBJECTS["SHIP_LIVERIES"]
    ]
    STARTING_SHIP_POSITION = tuple(WORLD_OBJECTS["STARTING_SHIP_POSITION"])
    STARTING_WIND = tuple(WORLD_OBJECTS["STARTING_WIND"])
    STARTING_JOURNAL = tuple(WORLD_OBJECTS["STARTING_JOURNAL"])
    FACTION_NAMES = list(WORLD_OBJECTS["FACTION_NAMES"])
    FACTION_PRODUCES = {faction: set(goods) for faction, goods in WORLD_OBJECTS["FACTION_PRODUCES"].items()}
    FACTION_WANTS = {faction: set(goods) for faction, goods in WORLD_OBJECTS["FACTION_WANTS"].items()}
    INITIAL_PIRATE_DATA = [(tuple(args), kwargs) for args, kwargs in WORLD_OBJECTS["INITIAL_PIRATE_DATA"]]
    def normalise_settlement_profile(profile):
        return {
            **profile,
            "buildings": tuple(profile["buildings"]),
            "facades": [tuple(colour) for colour in profile["facades"]],
            "roofs": [tuple(colour) for colour in profile["roofs"]],
        }

    SETTLEMENT_PROFILES = {
        faction: normalise_settlement_profile(profile)
        for faction, profile in WORLD_OBJECTS["SETTLEMENT_PROFILES"].items()
    }
    PORT_SETTLEMENT_PROFILES = {
        port_name: normalise_settlement_profile(profile)
        for port_name, profile in WORLD_OBJECTS.get("PORT_SETTLEMENT_PROFILES", {}).items()
    }
    SHIPYARD_DEFINITIONS = WORLD_OBJECTS["SHIPYARD_DEFINITIONS"]


def _refresh_world_modules():
    ordered_modules = (
        "tidebound.ships",
        "tidebound.config",
        "tidebound.port_catalogue",
        "tidebound.port_services",
        "tidebound.harbour_geometry",
        "tidebound.settlements",
        "tidebound.island_features",
        "tidebound.voyage_calendar",
        "tidebound.contracts",
        "tidebound.ship_quality",
        "tidebound.dialogue_tokens",
        "tidebound.objectives",
        "tidebound.script_actions",
        "tidebound.mission_system",
        "tidebound.dialogue",
        "tidebound.mission_events",
        "tidebound.ship_rendering",
        "tidebound.audio",
    )
    for module_name in ordered_modules:
        module = sys.modules.get(module_name)
        if module is not None:
            importlib.reload(module)

    common = sys.modules.get("tidebound.common")
    if common is not None:
        importlib.reload(common)

    mixin_names = sorted(
        name for name in sys.modules
        if name.startswith("tidebound.mixins.")
    )
    for module_name in mixin_names:
        importlib.reload(sys.modules[module_name])
    mixins_package = sys.modules.get("tidebound.mixins")
    if mixins_package is not None:
        importlib.reload(mixins_package)

    game_module = sys.modules.get("tidebound.game")
    if game_module is not None:
        importlib.reload(game_module)


def activate_world(world_id, refresh_modules=True):
    record = _world_record(world_id)
    _bind_world(record)
    if refresh_modules:
        _refresh_world_modules()
    return dict(record)


def default_world_record():
    records = discover_worlds()
    if not records:
        raise RuntimeError(f"No playable worlds were found in {WORLD_ROOT}.")
    defaults = [record for record in records if record["is_default"]]
    return defaults[0] if defaults else records[0]


WORLD_DATA_FILE = None
MISSION_DIR = None
WORLD_OBJECTS = {}
ACTIVE_WORLD_ID = ""
ACTIVE_WORLD_NAME = ""
ACTIVE_WORLD_DIRECTORY = WORLD_ROOT
ACTIVE_WORLD_MISSIONS_DIRECTORY = WORLD_ROOT
ACTIVE_WORLD_IS_DEFAULT = False
DEFAULT_WORLD_ID = ""
_INITIAL_RECORD = default_world_record()
DEFAULT_WORLD_ID = _INITIAL_RECORD["id"]
_bind_world(_INITIAL_RECORD)


__all__ = [
    "WORLD_ROOT", "WORLD_DATA_FILE", "MISSION_DIR", "EXPECTED_FORMAT", "WORLD_OBJECTS",
    "ACTIVE_WORLD_ID", "ACTIVE_WORLD_NAME", "ACTIVE_WORLD_DIRECTORY", "ACTIVE_WORLD_MISSIONS_DIRECTORY",
    "ACTIVE_WORLD_IS_DEFAULT", "DEFAULT_WORLD_ID", "load_world_data", "discover_worlds",
    "activate_world", "default_world_record",
] + list(WORLD_BINDINGS) + [
    "MAP_DESIGN_WIDTH", "MAP_DESIGN_HEIGHT", "WORLD_SCALE", "SEA_COLOUR", "FACTION_COLOURS",
    "SHIP_LIVERIES", "STARTING_SHIP_POSITION", "STARTING_WIND", "STARTING_JOURNAL",
    "FACTION_NAMES", "FACTION_PRODUCES", "FACTION_WANTS", "INITIAL_PIRATE_DATA", "SETTLEMENT_PROFILES",
    *OPTIONAL_WORLD_OBJECTS,
]
