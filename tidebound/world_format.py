"""What a world.mare file may hold, for the game, the world editor and the checking tools alike."""

EXPECTED_FORMAT, EXPECTED_VERSION = "MARE_ARCHIPELAGO", 1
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
OPTIONAL_WORLD_OBJECTS = (
    "ISLAND_NAMES", "ISLAND_PROPERTIES", "SCATTERED_CAY_NAMES", "SCATTERED_CAY_OUTLINES", "REEF_OUTLINES",
    "PORT_SETTLEMENT_PROFILES", "BOARDING_CONFIG", "PORT_CURIOSITIES", "PORT_VISTAS", "SHIP_ATTRIBUTES",
    "LANDFALLS", "CONTRACT_RATES", "LAND_TINTS",
)
HARBOUR_KINDS = {
    "basin": "A walled basin between two curved moles",
    "crescent": "An anchorage in the lee of one long mole",
    "haven": "A pair of straight moles, narrowing to the entrance",
    "waterfront": "A long stone quay with ships lying alongside",
    "piers": "A row of timber piers",
    "jetty": "A single jetty",
    "cove": "Crooked landing stages and a moored hulk",
    "ruins": "What is left of a quay, with moorings off it",
}
SHIP_ATTRIBUTES = {
    "aggressive": "Goes looking for enemies",
    "fighting": "Fights whatever comes near",
    "fleeing": "Runs from danger",
    "hunting": "Is after you in particular",
    "guarding": "Keeps watch over these waters",
    "escort": "Protects the ship she sails with",
    "stubborn": "Never breaks off a fight",
    "yielding": "Will strike her colours if boarded",
    "veteran": "A practised crew",
    "laden": "Her hold is full",
    "bounty": "There is a price on her",
    "urgent": "Pressing on with all the sail she'll carry",
    "leisurely": "In no hurry to be anywhere",
}
USUAL_CONTRACT_RATES = {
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
