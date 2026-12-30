from pathlib import Path

from .ships import SHIP_CLASSES
from .world_data import *

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MISSION_DIR = ACTIVE_WORLD_MISSIONS_DIRECTORY
WORLD_WIDTH = int(MAP_DESIGN_WIDTH * WORLD_SCALE)
WORLD_HEIGHT = int(MAP_DESIGN_HEIGHT * WORLD_SCALE)
PORT_BERTH_COUNT = int(HARBOUR_GEOMETRY["PORT_BERTH_COUNT"])
PORT_BERTH_CENTER_SLOT = PORT_BERTH_COUNT // 2
PORT_BERTH_SPACING = float(HARBOUR_GEOMETRY["PORT_BERTH_SPACING"])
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
GAME_WINDOW_SIZE = (1280, 800)
GAME_TARGET_FPS = 60
LOADING_SCREEN_FPS = 20
GAME_FRAME_TIME_LIMIT = 0.04
SAVE_FILE_EXTENSION = ".mare"
SAVE_FORMAT_IDENTIFIER = "MARE_LIBERUM"
SETTINGS_FILE_NAME = "settings.json"
DEFAULT_TEXT_SCALE = 1.0
MIN_TEXT_SCALE = 0.75
MAX_TEXT_SCALE = 1.5
TEXT_SCALE_STEP = 0.05
FONT_DIRECTORY = PROJECT_ROOT / "assets" / "fonts"
FONT_FACES = {
    "font": ("Alegreya-Bold.ttf", 28),
    "small_font": ("Alegreya-Medium.ttf", 24),
    "tiny_font": ("Alegreya-Medium.ttf", 20),
    "italic_font": ("Alegreya-MediumItalic.ttf", 20),
    "heading_font": ("IMFellEnglishSC-Regular.ttf", 28),
    "label_font": ("IMFellEnglishSC-Regular.ttf", 21),
    "title_font": ("PirataOne-Regular.ttf", 44),
    "big_font": ("PirataOne-Regular.ttf", 62),
    "map_font": ("Alegreya-Medium.ttf", 17),
    "map_heading_font": ("IMFellEnglishSC-Regular.ttf", 19),
    "dialogue_font": ("IMFellEnglish-Regular.ttf", 25),
    "dialogue_italic_font": ("IMFellEnglish-Italic.ttf", 25),
}
MINIMUM_FONT_SIZE = 10
READING_FONTS = {"font", "small_font", "dialogue_font", "dialogue_italic_font"}
# Every other font labels something in a frame of fixed size, so it follows the text size only this far.
MAX_LABEL_SCALE = 1.15
DAYLIGHT_PERIOD_SECONDS = 540.0
DAYLIGHT_START_HOUR = 8.0
DEFAULT_EFFECTS_VOLUME = 1.0
DEFAULT_AMBIENCE_VOLUME = 1.0
DEFAULT_SHOW_HELP = True
DEFAULT_DAYLIGHT_CYCLE = True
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
DAY_JOB_BOARD_MIN_SIZE = int(ECONOMY_SETTINGS["DAY_JOB_BOARD_MIN_SIZE"])
DAY_JOB_BOARD_MAX_SIZE = int(ECONOMY_SETTINGS["DAY_JOB_BOARD_MAX_SIZE"])
CARGO_CAPACITY_BY_SHIP = {name: stats["cargo"] for name, stats in SHIP_CLASSES.items()}
TRADE_QUANTITY_OPTIONS = tuple(ECONOMY_SETTINGS["TRADE_QUANTITY_OPTIONS"])
MARKET_TICK_SECONDS = float(ECONOMY_SETTINGS["MARKET_TICK_SECONDS"])
SHIP_COLLISION_RADII = {name: stats["collision_radius"] * SHIP_COLLISION_SCALE for name, stats in SHIP_CLASSES.items()}
TRADE_GOODS_BY_ID = {good["id"]: good for good in TRADE_GOODS}
AUTOSAVE_SLOT_NAME = "Autosave"
CANNON_MUZZLE_OFFSET = 14.0
CANNON_SMOKE_LIFE_RANGE = (0.62, 0.88)
CANNON_SMOKE_RADIUS_RANGE = (7.0, 10.0)
CANNON_SMOKE_GROWTH_RANGE = (4.0, 6.5)
CANNON_SMOKE_DRIFT_RANGE = (8.0, 15.0)
ESCORT_HULL_UPGRADE_AMOUNT = 20
ESCORT_RIGGING_SPEED_PER_LEVEL = 0.07
ESCORT_RUDDER_TURN_PER_LEVEL = 0.14
ESCORT_CANNON_RELOAD_PER_LEVEL = 0.07
