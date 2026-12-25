from __future__ import annotations

import ast
from pathlib import Path


FALLBACK_REQUIRED_OBJECTS = {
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


def parser_required_objects(project_root=None):
    root = Path(project_root) if project_root else Path(__file__).resolve().parents[2]
    parser_path = root / "tidebound" / "world_data.py"
    if not parser_path.is_file():
        return set(FALLBACK_REQUIRED_OBJECTS)
    try:
        tree = ast.parse(parser_path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "REQUIRED_OBJECTS" for target in node.targets
            ):
                value = ast.literal_eval(node.value)
                return set(value)
    except (OSError, SyntaxError, ValueError, TypeError):
        pass
    return set(FALLBACK_REQUIRED_OBJECTS)


def validate_world_objects(objects, project_root=None):
    if not isinstance(objects, dict):
        raise ValueError("The world objects section must be a JSON object.")
    required = parser_required_objects(project_root)
    missing = sorted(required.difference(objects))
    if missing:
        raise ValueError("The game parser requires these world properties: " + ", ".join(missing))
    service_data = objects.get("PORT_SERVICE_DATA")
    yard_definitions = objects.get("SHIPYARD_DEFINITIONS")
    ship_classes = objects.get("SHIP_CLASS_ORDER")
    if not isinstance(service_data, dict):
        raise ValueError("PORT_SERVICE_DATA must be an object keyed by port name.")
    if not isinstance(yard_definitions, dict):
        raise ValueError("SHIPYARD_DEFINITIONS must be an object keyed by shipyard ID.")
    if not isinstance(ship_classes, list):
        raise ValueError("SHIP_CLASS_ORDER must be an array.")
    for port_name, profile in service_data.items():
        if not isinstance(profile, dict):
            raise ValueError(f"PORT_SERVICE_DATA[{port_name!r}] must be an object.")
        if "shipyards" in profile:
            if not isinstance(profile["shipyards"], list):
                raise ValueError(f"Shipyards for {port_name!r} must be an array.")
            unknown = sorted(set(profile["shipyards"]).difference(yard_definitions))
            if unknown:
                raise ValueError(f"Port {port_name!r} references undefined shipyards: {', '.join(unknown)}")
    for yard_id, definition in yard_definitions.items():
        if not isinstance(definition, dict) or not isinstance(definition.get("ship_classes"), list):
            raise ValueError(f"Shipyard {yard_id!r} must define a ship_classes array.")
        unknown = sorted(set(definition["ship_classes"]).difference(ship_classes))
        if unknown:
            raise ValueError(f"Shipyard {yard_id!r} references unknown ship classes: {', '.join(unknown)}")
    settings = objects.get("WORLD_SETTINGS")
    if not isinstance(settings, dict):
        raise ValueError("WORLD_SETTINGS must be an object.")
    for key in ("MAP_DESIGN_WIDTH", "MAP_DESIGN_HEIGHT", "WORLD_SCALE"):
        if key not in settings:
            raise ValueError(f"WORLD_SETTINGS is missing {key}.")
    regional_ports = objects.get("REGIONAL_PORT_DATA")
    if not isinstance(regional_ports, list):
        raise ValueError("REGIONAL_PORT_DATA must be an array.")
    for index, row in enumerate(regional_ports):
        if not isinstance(row, list) or len(row) < 5:
            raise ValueError(f"REGIONAL_PORT_DATA[{index}] must contain a name, coordinates, region and description.")
    for key in ("BASE_LAND_POLYGONS", "STARTING_TREASURE_DATA", "SHIPWRECK_DATA", "MULTI_PORT_ISLAND_GROUPS"):
        if not isinstance(objects.get(key), list):
            raise ValueError(f"{key} must be an array.")
    return True
