from pathlib import Path

from .ships import SHIP_CLASSES
from .world_data import (
    REGIONAL_PORT_DATA, REGIONAL_PORT_FACTIONS, MULTI_PORT_ISLAND_GROUPS,
    FACTION_PORT_DATA, SCATTERED_CAY_ANCHORS, BASE_LAND_POLYGONS,
    STARTING_PORT_DATA, STARTING_TREASURE_DATA, REEF_ANCHORS, SHIPWRECK_DATA,
    REEF_TARGET_COUNT, REEF_SIZE_PROFILES, REEF_NAMES,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MISSION_DIR = PROJECT_ROOT / "missions"
MAP_DESIGN_WIDTH = 19000
MAP_DESIGN_HEIGHT = 11000
WORLD_SCALE = 3.2
WORLD_WIDTH = int(MAP_DESIGN_WIDTH * WORLD_SCALE)
WORLD_HEIGHT = int(MAP_DESIGN_HEIGHT * WORLD_SCALE)
SEA_COLOUR = (22, 86, 112)
PORT_BERTH_COUNT = 9
PORT_BERTH_CENTER_SLOT = PORT_BERTH_COUNT // 2
PORT_BERTH_SPACING = 78.0
PLAYER_RADIUS = 18
SHIP_COLLISION_SCALE = 0.5
WORLD_SHIP_RENDER_SCALE = 0.5
NPC_SINK_DURATION = 8.0
PLAYER_SINK_DURATION = 9.0
SINK_DEBRIS_DELAY = 2.1
CAMERA_ZOOM_MIN = 0.30
CAMERA_ZOOM_MAX = 4.8
MAX_PLAYER_SPEED = 205.0
PLAYER_HULL = 100
SHIP_LIVERIES = [
    ("Weathered Pirate", (98, 47, 31), (205, 155, 89), (227, 215, 177)),
    ("Royal Blue", (38, 66, 91), (190, 163, 104), (222, 225, 211)),
    ("Emerald Corsair", (39, 83, 59), (197, 157, 81), (227, 219, 180)),
    ("Blood Red", (104, 35, 34), (204, 155, 90), (231, 210, 184)),
    ("Ivory & Gold", (130, 105, 69), (221, 190, 116), (246, 235, 207)),
]






FACTION_COLOURS = {
    "British Crown": (62, 104, 160),
    "Spanish Crown": (183, 61, 48),
    "French Crown": (72, 118, 177),
    "Merchant League": (205, 169, 77),
    "Pirate Brotherhood": (37, 35, 34),
    "Independent": (65, 139, 111),
}


GAME_WINDOW_SIZE = (1280, 800)
GAME_TARGET_FPS = 60
GAME_FRAME_TIME_LIMIT = 0.04
SAVE_FILE_EXTENSION = ".mare"
SAVE_FORMAT_IDENTIFIER = "MARE_LIBERUM"
SETTINGS_FILE_NAME = "settings.json"

DEFAULT_TEXT_SCALE = 1.0
MIN_TEXT_SCALE = 0.75
MAX_TEXT_SCALE = 1.5
TEXT_SCALE_STEP = 0.05
FONT_FAMILY = "georgia"
FONT_BASE_SIZES = {
    "normal": 30, "small": 25, "tiny": 21,
    "title": 42, "big": 52, "map": 16, "map_heading": 18,
}
FONT_MIN_SIZES = {
    "normal": 12, "small": 11, "tiny": 10,
    "title": 16, "big": 20, "map": 9, "map_heading": 10,
}
DEFAULT_EFFECTS_VOLUME = 1.0
DEFAULT_AMBIENCE_VOLUME = 1.0
VOLUME_STEP = 0.05

AUDIO_MIXER_OPTIONS = {"frequency": 22050, "size": -16, "channels": 2, "buffer": 512}
AUDIO_CHANNEL_COUNT = 24
AUDIO_LOOP_CHANNELS = ("wind_at_sea", "rolling_waves", "harbour_ambience")
AUDIO_SOUND_NAMES = (
    "wind_at_sea", "rolling_waves", "sails_flapping",
    "cannon_fire", "cannon_impact", "harbour_ambience",
)
AUDIO_INITIAL_SAIL_INTERVAL = (4.0, 8.0)
AUDIO_SAIL_INTERVAL = (5.0, 12.0)
AUDIO_WIND_VOLUME_BASE = 0.13
AUDIO_WIND_VOLUME_RANGE = 0.12
AUDIO_DOCKED_WIND_VOLUME = 0.085
AUDIO_WAVES_UNDERWAY_VOLUME = 0.20
AUDIO_WAVES_DOCKED_VOLUME = 0.13
AUDIO_HARBOUR_AUDIBLE_DISTANCE = 1800.0
AUDIO_HARBOUR_MAX_VOLUME = 0.31
AUDIO_SAIL_SPEED_THRESHOLD = 8.0
AUDIO_SAIL_WIND_THRESHOLD = 0.45

INITIAL_PIRATE_DATA = [(('The Drowned Crown', 2760 * WORLD_SCALE, 1510 * WORLD_SCALE, -130), {'side_choice': 1, 'wander': 4.1})]
STARTING_SHIP_POSITION = (540.0, 825.0)
STARTING_SHIP_HEADING = 90.0
STARTING_PORT_NAME = "Port Royal"
STARTING_SHIP_CLASS = "Sloop"
STARTING_SHIP_NAME = "The Wayward Gull"
STARTING_SHIP_LIVERY = 0
STARTING_SHIP_UPGRADES = {"cannons": 0, "hull": 0, "rigging": 0, "rudder": 0, "cargo": 0, "rowers": 0}
STARTING_FLEET_ORDER = "follow"
STARTING_RANDOM_SEED = 41
INITIAL_TRAFFIC_COUNT = 17
INITIAL_TRAFFIC_SPAWN_INTERVAL = 13.0
SHIPYARD_TABS = ("Buy Ships", "Refits", "Fleet", "Escort Refits", "Repairs", "Name & Colours")
STARTING_CAMERA_ZOOM = 1.0
STARTING_SAIL_SETTING = 0.72
STARTING_WIND = (24.0, 1.0)
STARTING_GOLD = 175
STARTING_JOURNAL = (
    "Bought the Wayward Gull at the Port Royal harbour auction. Her last captain never returned from the eastern cays.",
    "Hobb the shipwright found the hull sound, but patched a sail and repaired the worst of the rigging before she could leave harbour. The repairs left 175 gold in your purse.",
    "The Gull is ready for her first passage under your command. You are still looking for somewhere to go.",
)
PORT_GREETING_TEXT = {
    "Port Royal": "The harbourmaster's office is a low, timber building wedged between a rum store and a sailmaker. A brass bell rings as you step inside. A clerk looks up from a ledger while two shipmasters wait beside a chart of the harbour.",
    "Tortuga": "A tavern keeper wipes a pewter mug and watches you over its rim. Outside, men argue over dice while a schooner is careened on the beach.",
    "Havana": "A uniformed harbour officer waits beneath a portrait of the governor. Beyond the open shutters, bells ring over the crowded anchorage.",
}
PORT_NEWS_TEXT = {
    "Port Royal": "A fisherman says black-sailed vessels have been seen beyond the eastern reefs. The customs men claim it is none of their concern.",
    "Tortuga": "The taverns whisper of Captain Vane, a ruthless privateer who has taken to flying the black flag. His ships are gathering in the cays.",
    "Havana": "The merchants complain that no convoy dares leave harbour. The governor promises safety, but the harbour guns have been loaded for days.",
}

DAY_JOB_BOARD_MIN_SIZE = 2
DAY_JOB_BOARD_MAX_SIZE = 9

FACTION_NAMES = (
        "British Crown",
        "Spanish Crown",
        "French Crown",
        "Merchant League",
        "Pirate Brotherhood",
        "Independent",
    )



TRADE_GOODS = [
        {"id": "sugar", "name": "Raw Sugar", "base": 11, "space": 1.0, "description": "Cane sugar for refineries, taverns and the kitchens of the islands."},
        {"id": "rum", "name": "Rum", "base": 24, "space": 1.0, "description": "Casks of island rum. Popular with sailors, taverns and privateers."},
        {"id": "tobacco", "name": "Tobacco", "base": 19, "space": 1.0, "description": "Bales of cured leaf, prized by merchants and colonial factors."},
        {"id": "coffee", "name": "Coffee", "base": 31, "space": 1.0, "description": "Green coffee beans from the warmer upland plantations."},
        {"id": "cocoa", "name": "Cocoa", "base": 28, "space": 1.0, "description": "Cocoa beans and cakes for the growing chocolate trade."},
        {"id": "spices", "name": "Spices", "base": 43, "space": 0.7, "description": "Pepper, nutmeg and other costly aromatics in sealed bales."},
        {"id": "fish", "name": "Salt Fish", "base": 9, "space": 1.0, "description": "Preserved fish, a staple for ships and settlements far from fresh water."},
        {"id": "salt", "name": "Salt", "base": 10, "space": 1.0, "description": "Salt for curing food, preserving hides and provisioning fleets."},
        {"id": "timber", "name": "Ship Timber", "base": 18, "space": 1.5, "description": "Hardwood beams and planking for yards, wharves and repairs."},
        {"id": "rope", "name": "Rope & Hemp", "base": 21, "space": 1.0, "description": "Cordage for rigging, anchors, blocks and dockside work."},
        {"id": "canvas", "name": "Sailcloth", "base": 32, "space": 1.0, "description": "Heavy canvas and sailcloth for merchantmen and warships."},
        {"id": "tools", "name": "Iron Tools", "base": 45, "space": 0.9, "description": "Tools and fittings needed by shipwrights, smiths and builders."},
        {"id": "gunpowder", "name": "Gunpowder", "base": 58, "space": 0.8, "description": "Sealed powder kegs. Valuable, regulated and dangerous cargo."},
        {"id": "silver", "name": "Silver Ingots", "base": 138, "space": 0.35, "description": "Small, heavy ingots from the Spanish silver routes."},
        {"id": "contraband", "name": "Contraband", "base": 82, "space": 0.65, "description": "Unregistered luxury goods. Profitable, but not welcome in every customs house."},
    ]

CARGO_CAPACITY_BY_SHIP = {name: stats["cargo"] for name, stats in SHIP_CLASSES.items()}

TRADE_QUANTITY_OPTIONS = (1, 5, "MAX")

MARKET_TICK_SECONDS = 75.0

FACTION_PRODUCES = {
        "British Crown": {"canvas", "tools", "gunpowder", "rum"},
        "Spanish Crown": {"silver", "sugar", "cocoa", "tobacco"},
        "French Crown": {"coffee", "spices", "canvas", "rum"},
        "Merchant League": {"fish", "salt", "rope", "timber", "sugar"},
        "Pirate Brotherhood": {"contraband", "rum", "gunpowder", "tobacco"},
        "Independent": {"fish", "salt", "timber", "rope"},
    }

FACTION_WANTS = {
        "British Crown": {"sugar", "coffee", "cocoa", "spices", "fish"},
        "Spanish Crown": {"tools", "canvas", "gunpowder", "rope", "coffee"},
        "French Crown": {"sugar", "tobacco", "silver", "fish", "tools"},
        "Merchant League": {"silver", "spices", "coffee", "cocoa", "canvas", "gunpowder"},
        "Pirate Brotherhood": {"rum", "gunpowder", "tools", "silver", "canvas", "fish"},
        "Independent": {"tools", "canvas", "salt", "rum", "cocoa"},
    }

TRAFFIC_ROLES = {
        "merchant": {
            "types": ["Schooner", "Brigantine", "Brig", "Barque", "Corvette", "Merchantman", "Frigate", "East Indiaman"],
            "hull": 7,
            "speed": 58.0,
        },
        "fishing": {
            "types": ["Launch", "Cutter", "Sloop", "Yawl"],
            "hull": 4,
            "speed": 66.0,
        },
        "naval patrol": {
            "types": ["Brig", "Corvette", "Frigate", "Ship of the Line"],
            "hull": 9,
            "speed": 61.0,
        },
        "mail packet": {
            "types": ["Cutter", "Sloop", "Schooner", "Xebec"],
            "hull": 5,
            "speed": 78.0,
        },
        "whaler": {
            "types": ["Brigantine", "Brig", "Barque", "Merchantman", "Carrack"],
            "hull": 8,
            "speed": 48.0,
        },
    }

SHIP_COLLISION_RADII = {name: stats["collision_radius"] * SHIP_COLLISION_SCALE for name, stats in SHIP_CLASSES.items()}

ADMIRAL_NAMES = {
        "naval patrol": ["Admiral Horatio Vale", "Commodore Anne Wycliffe", "Captain-General Mateo Ruiz"],
        "merchant": ["Commodore Elias Harcourt", "Master Mariner Beatrice Shaw", "Captain Tomas Bell"],
        "pirate": ["Black Jack Rourke", "Madame Sabine Voss", "Calico Ned Mercer", "Red Tom Kersey"],
    }

TRADE_GOODS_BY_ID = {good["id"]: good for good in TRADE_GOODS}


AUTOSAVE_SLOT_NAME = "Autosave"
CANNON_MUZZLE_OFFSET = 14.0
CANNON_SMOKE_LIFE_RANGE = (0.62, 0.88)
CANNON_SMOKE_RADIUS_RANGE = (7.0, 10.0)
CANNON_SMOKE_GROWTH_RANGE = (4.0, 6.5)
CANNON_SMOKE_DRIFT_RANGE = (8.0, 15.0)

ESCORT_UPGRADE_BASE_COSTS = {"hull": 240, "cannons": 360, "rigging": 290, "rudder": 250}
ESCORT_UPGRADE_COST_STEP = 220
ESCORT_HULL_UPGRADE_AMOUNT = 20
ESCORT_RIGGING_SPEED_PER_LEVEL = 0.07
ESCORT_RUDDER_TURN_PER_LEVEL = 0.14
ESCORT_CANNON_RELOAD_PER_LEVEL = 0.07
