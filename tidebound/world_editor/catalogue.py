"""What everything in a world.mare file is called, what it is for, and which values it may have.

The editor can show and change any part of a world without being told about it here. An entry in these tables only makes
that part easier to work with. A path is written with slashes, and * stands for any entry in a list or a table.
"""
from dataclasses import dataclass
from functools import lru_cache

from ..archipelago import Archipelago
from ..world_format import HARBOUR_KINDS, SHIP_ATTRIBUTES, USUAL_CONTRACT_RATES
from .document import PROJECT_ROOT, parse_json

GROUPS = (
    "The voyage begins", "The world", "Harbours", "Factions", "Trade and work", "Ships", "Traffic at sea", "Stories and scenes",
    "The chart, as numbers", "Fine tuning",
)


@dataclass(frozen=True)
class Section:
    title: str
    group: str
    help: str = ""


@dataclass(frozen=True)
class Field:
    """kind is one of the editors in forms.py. source says where the allowed values come from."""

    kind: str
    source: str = ""
    label: str = ""
    help: str = ""
    low: float = None
    high: float = None


START, WORLD, HARBOURS, FACTIONS, TRADE, SHIPS, TRAFFIC, STORIES, CHART, TUNING = GROUPS
SECTIONS = {
    "STARTING_PORT_NAME": Section("First harbour", START, "Where the voyage begins."),
    "DEFAULT_STARTING_PORT": Section("Harbour to fall back on", START, "Used when a saved game can't say where it was."),
    "STARTING_SHIP_CLASS": Section("First ship", START, "The class of ship that the player starts with."),
    "STARTING_SHIP_NAME": Section("Her name", START),
    "DEFAULT_PLAYER_SHIP_NAME": Section("Name to fall back on", START, "Used for a ship that has lost her name."),
    "STARTING_SHIP_LIVERY": Section("Her colours", START, "A row of the liveries, counting from 0."),
    "STARTING_SHIP_UPGRADES": Section("Her improvements", START, "How far each part of her has been improved already."),
    "STARTING_SHIP_POSITION": Section("Where she lies", START, "East and south of the top left corner of the chart. Choosing the first harbour on the chart sets this too."),
    "STARTING_SHIP_HEADING": Section("Which way she points", START, "In degrees. 0 is east and 90 is south."),
    "STARTING_GOLD": Section("Gold to begin with", START),
    "STARTING_JOURNAL": Section("First pages of the journal", START, "One entry on each line."),
    "STARTING_TUTORIAL_JOURNAL": Section("Journal entry for the first lesson", START),
    "STARTING_TOAST": Section("Opening words", START, "Shown on the screen as the voyage begins."),
    "STARTING_FLEET_ORDER": Section("Standing order to the fleet", START),
    "STARTING_WIND": Section("First wind", START, "Which way it blows, in degrees, and how hard. 1 is an ordinary breeze."),
    "STARTING_SAIL_SETTING": Section("Sail set at the start", START, "0 is furled and 1 is everything she has."),
    "STARTING_CAMERA_ZOOM": Section("Zoom at the start", START),
    "STARTING_RANDOM_SEED": Section("Seed for everything random", START, "The same seed gives the same traffic, prices and weather at the start."),

    "WORLD_SETTINGS": Section("Name, size and sea", WORLD, "The chart is measured in units. 300 of them to the sea league."),
    "VOYAGE_CALENDAR": Section("Calendar", WORLD, "When the story begins, and how fast the days go by."),
    "DEFAULT_WORLD_REGION": Section("Usual region", WORLD, "The region of anywhere that doesn't say."),
    "REGION_MAP_LABEL_DATA": Section("Regions on the map", WORLD, "The names written across the sea. They can be dragged about on the chart."),
    "REGION_MAP_LABELS": Section("Other names for regions", WORLD, "What is shown for each name that a mission or a harbour might use."),
    "LAND_TINTS": Section("Colours of the land", WORLD, "What the sand, the grass, the woods and the rock are dyed with. White leaves them as they are."),
    "ISLAND_PROPERTIES": Section("Islands worth knowing about", WORLD, "What islands are like, by name: whether they are hidden, whether they can be discovered yet, and how they are described."),

    "PORT_SERVICE_DATA": Section("What each harbour has", HARBOURS, "Faction, prosperity, guns, services and yards. Choosing a harbour on the chart shows the same things."),
    "PORT_GREETING_TEXT": Section("Greetings", HARBOURS, "What is read on arriving. Harbours that aren't here get the usual words."),
    "PORT_NEWS_TEXT": Section("News", HARBOURS, "Harbour news, by harbour."),
    "PORT_TEXT_TEMPLATES": Section("The usual words", HARBOURS, "For harbours with no greeting or news of their own. {port} and {faction} are filled in."),
    "PORT_VISTAS": Section("Pictures", HARBOURS, "The picture shown in each harbour. It can be given by harbour or by faction, and default is for the rest."),
    "PORT_CURIOSITIES": Section("People with something to offer", HARBOURS, "Who is about in each harbour, and what they sell or know. The default one turns up wherever people still live, and so not in a derelict place."),
    "SHIPYARD_DEFINITIONS": Section("Shipyards", HARBOURS, "The sorts of yard there are, and which ships each one builds."),
    "PORT_SERVICE_CONFIG": Section("Services", HARBOURS, "What a service is called, and how prosperous a harbour has to be to have it."),
    "PORT_CATALOGUE_DATA": Section("Headings in the shipyard", HARBOURS, "How ships are sorted when they are for sale."),
    "SETTLEMENT_PROFILES": Section("Towns, by faction", HARBOURS, "How the towns of each faction are laid out and coloured."),
    "PORT_SETTLEMENT_PROFILES": Section("Towns, by harbour", HARBOURS, "For harbours that should not look like the others of their faction."),

    "FACTION_NAMES": Section("Names of the factions", FACTIONS, "Add, rename and remove them on the Factions page, which keeps the rest of the world in step."),
    "FACTION_SETTINGS": Section("Relations and roles", FACTIONS, "Who keeps a navy, who trades, and how everybody feels about the player to begin with."),
    "FACTION_COLOURS": Section("Colours on the map", FACTIONS),
    "FACTION_VISUALS": Section("Flags, paint and timber", FACTIONS, "What ships fly and how they are painted, by faction or by the work they do."),

    "TRADE_GOODS": Section("Goods", TRADE, "Everything that can be bought and sold."),
    "FACTION_PRODUCES": Section("What each faction makes", TRADE, "These goods are cheap in its harbours."),
    "FACTION_WANTS": Section("What each faction wants", TRADE, "These goods sell dear in its harbours."),
    "TRADE_GOODS_RULES": Section("Goods made in particular places", TRADE, "Harbours whose name or region has one of these words in it make these goods as well."),
    "ECONOMY_SETTINGS": Section("Markets and job boards", TRADE),
    "CONTRACT_RATES": Section("What jobs pay", TRADE, "What jobs are worth, and how long jobs and missions allow. The world only keeps what differs from the usual."),
    "MISSION_SUPPORT_CONFIG": Section("Ships that turn up in missions", TRADE, "Chosen by how much the mission pays when it doesn't name them."),

    "SHIP_CLASS_ORDER": Section("Ships in this world", SHIPS, "In the order they are listed. Each one is described by a file in the ships folder."),
    "DEFAULT_SHIP_CLASS": Section("Ship to fall back on", SHIPS),
    "SHIP_CLASS_GROUPS": Section("Groups of ships", SHIPS),
    "SHIP_SPAWN_POOLS": Section("Ships sent after the player", SHIPS, "Which classes are used for pirates, bounties and enemies in missions."),
    "SHIP_ATTRIBUTES": Section("What ships are like", SHIPS, "For each kind of traffic, the ways a ship may behave. The larger the weight, the more often."),
    "SHIP_QUALITY_CONFIG": Section("How good ships are", SHIPS, "How far apart two ships of one class may be, and which guns they carry."),
    "SHIP_LIVERIES": Section("Liveries", SHIPS, "Colours that the player can choose for a ship."),
    "SHIP_NAME_PREFIXES": Section("First words of ships' names", SHIPS),
    "SHIP_NAME_SUFFIXES": Section("Second words of ships' names", SHIPS),
    "SHIP_NAME_FALLBACK_PREFIX": Section("First word, when they run out", SHIPS),
    "BOARDING_CONFIG": Section("Boarding and crews", SHIPS, "How a fight on deck goes, and what it costs to be short of hands."),

    "TRAFFIC_ROLES": Section("Kinds of ship about", TRAFFIC, "Which classes each kind uses, and how much of their sail they usually carry."),
    "TRAFFIC_FACTION_WEIGHTS": Section("Who they sail for", TRAFFIC),
    "TRAFFIC_ROLE_SELECTION": Section("How many, and of which kind", TRAFFIC, "The weights go in the order that the kinds of ship are listed in."),
    "INITIAL_TRAFFIC_COUNT": Section("Ships about at the start", TRAFFIC),
    "INITIAL_TRAFFIC_SPAWN_INTERVAL": Section("Seconds to the next ship", TRAFFIC),
    "INITIAL_PIRATE_DATA": Section("Pirates waiting at the start", TRAFFIC, "Pirates that are always there when a new voyage begins."),
    "ADMIRAL_NAMES": Section("Names of commanders", TRAFFIC),

    "SHIPWRECK_DATA": Section("Shipwrecks", STORIES, "They can be added and moved on the chart."),
    "STARTING_TREASURE_DATA": Section("Treasure charts", STORIES, "They can be added, moved and reshaped on the chart."),
    "LANDFALLS": Section("Going ashore", STORIES, "Little scenes for the first landing on a beach."),

    "BASE_LAND_POLYGONS": Section("Coasts drawn by hand", CHART, "Easier to change on the chart."),
    "ISLAND_NAMES": Section("Names of those coasts", CHART, "By their place in the list, counting from 0."),
    "STARTING_PORT_DATA": Section("Harbours put exactly in place", CHART, "Easier to change on the chart."),
    "REGIONAL_PORT_DATA": Section("Harbours with an island of their own", CHART, "Easier to change on the chart."),
    "REGIONAL_PORT_FACTIONS": Section("Factions of those harbours", CHART),
    "FACTION_PORT_DATA": Section("Harbours that find their own place", CHART, "The game looks for clear water near here, unless a coast has been drawn."),
    "MULTI_PORT_ISLAND_GROUPS": Section("Large islands", CHART, "Islands with several harbours."),
    "SINGLE_PORT_LAYOUT": Section("Islands of single harbours", CHART, "Where the coast and the harbour have been settled by hand."),
    "SCATTERED_CAY_ANCHORS": Section("Cays", CHART, "Where the small empty islands are."),
    "SCATTERED_CAY_NAMES": Section("Names of cays", CHART, "By their place in the list, counting from 0."),
    "SCATTERED_CAY_OUTLINES": Section("Coasts of cays", CHART, "Easier to change on the chart."),
    "REEF_ANCHORS": Section("Reefs", CHART),
    "REEF_NAMES": Section("Names of reefs", CHART, "One on each line, in the same order."),
    "REEF_OUTLINES": Section("Shapes of reefs", CHART, "Easier to change on the chart."),
    "REEF_TARGET_COUNT": Section("How many reefs", CHART, "If there are fewer than this, the game adds more wherever there is room."),
    "REEF_SIZE_PROFILES": Section("Sizes for reefs that the game adds", CHART),

    "WORLD_GENERATION": Section("Coasts that the game grows", TUNING, "Only used for islands whose coast has not been drawn."),
    "ISLAND_FEATURE_GENERATION": Section("Woods, hills and beaches", TUNING),
    "SETTLEMENT_GENERATION": Section("Streets and houses", TUNING),
    "REEF_GENERATION": Section("Reefs that the game adds", TUNING),
    "HARBOUR_GEOMETRY": Section("Harbour works", TUNING),
    "WORLD_LAYOUT_TRANSFORM": Section("How the chart was stretched", TUNING, "A record of what was once done to this world. Nothing uses it."),
}

TEXT, LONG, FLAG, COLOUR, COLOURS, LINES, NUMBERS, ROWS = (Field(kind) for kind in ("text", "long", "flag", "colour", "colours", "lines", "numbers", "rows"))
ONE_LINE = {"text", "number", "flag", "choice", "colour", "picks"}
MOST_ROWS = 60
HARBOUR, FACTION, SHIP, GOOD, ROLE, REGION = (Field("choice", source) for source in ("harbour", "faction", "ship", "good", "role", "region"))
SOME_SHIPS, SOME_GOODS, SOME_FACTIONS = (Field("picks", source) for source in ("ship", "good", "faction"))
EAST, SOUTH = Field("number", label="East"), Field("number", label="South")

FIELDS = {
    "STARTING_PORT_NAME": HARBOUR, "DEFAULT_STARTING_PORT": HARBOUR, "STARTING_SHIP_CLASS": SHIP, "DEFAULT_SHIP_CLASS": SHIP,
    "STARTING_FLEET_ORDER": Field("choice", "order"), "STARTING_JOURNAL": LINES, "STARTING_TUTORIAL_JOURNAL": LONG, "STARTING_TOAST": LONG,
    "STARTING_SAIL_SETTING": Field("number", low=0, high=1),

    "WORLD_SETTINGS/WORLD_NAME": Field("text", label="Name of the world"),
    "WORLD_SETTINGS/MAP_DESIGN_WIDTH": Field("number", label="Width of the chart", low=2000),
    "WORLD_SETTINGS/MAP_DESIGN_HEIGHT": Field("number", label="Height of the chart", low=2000),
    "WORLD_SETTINGS/WORLD_SCALE": Field("number", label="Size in the game", help="How much larger the world is sailed than it is drawn. 3.2 is usual.", low=0.5),
    "WORLD_SETTINGS/SEA_COLOUR": Field("colour", label="Colour of the sea"),
    "WORLD_SETTINGS/IS_DEFAULT_WORLD": Field("flag", label="Offer this world first"),
    "VOYAGE_CALENDAR/EPOCH": Field("numbers", label="First day", help="Year, month, day, hour and minute."),
    "VOYAGE_CALENDAR/MONTH_ABBREVIATIONS": LINES,
    "DEFAULT_WORLD_REGION": REGION,
    "REGION_MAP_LABELS/*": TEXT,
    "REGION_MAP_LABEL_DATA/*/region": REGION,
    "REGION_MAP_LABEL_DATA/*/label": Field("text", label="Words on the map"),
    "REGION_MAP_LABEL_DATA/*/fallback": Field("numbers", label="Place, if it has no harbours", help="East and south."),
    "REGION_MAP_LABEL_DATA/*/offset": Field("numbers", label="Moved by", help="East and south of the middle of its harbours."),
    "ISLAND_PROPERTIES/*/hidden": Field("flag", help="Not on the map, and not pointed out, until somebody finds it."),
    "ISLAND_PROPERTIES/*/discoverable": Field("flag", help="If not, the island and its harbours aren't there at all, even for a ship right on top of them, until a mission makes it discoverable."),
    "ISLAND_PROPERTIES/*/description": LONG,
    "ISLAND_PROPERTIES/*/region": REGION,
    "ISLAND_PROPERTIES/*/terrain": Field("choice", "terrain"),
    "ISLAND_PROPERTIES/*/volcano": Field("number", label="Volcano", help="How far it reaches from the middle of the island. 0 for none.", low=0),
    "LAND_TINTS/*": COLOUR,

    "PORT_SERVICE_DATA/*/faction": FACTION,
    "PORT_SERVICE_DATA/*/prosperity": Field("number", help="0 is destitute and 100 is as rich as a harbour gets.", low=0, high=100),
    "PORT_SERVICE_DATA/*/cannon_count": Field("number", label="Guns", help="Six or more, and there is a fort.", low=0, high=40),
    "PORT_SERVICE_DATA/*/outfitter_categories": Field("picks", "fittings", "The outfitter sells"),
    "PORT_SERVICE_DATA/*/shipyards": Field("picks", "yard"),
    "PORT_SERVICE_DATA/*/harbour": Field("choice", "harbour kind", "Shape of the harbour", "Left empty, it follows from the faction and the prosperity."),
    "PORT_GREETING_TEXT/*": LONG, "PORT_NEWS_TEXT/*": LONG, "PORT_TEXT_TEMPLATES/*": LONG,
    "PORT_VISTAS/*": Field("choice", "picture"),
    "PORT_CURIOSITIES/*/intro": LONG,
    "PORT_CURIOSITIES/*/offers/*/text": LONG,
    "PORT_CURIOSITIES/*/offers/*/command": Field("choice", "offer", help="What happens when this is chosen."),
    "PORT_CURIOSITIES/*/offers/*/payload": Field("long", help="For things on sale: name | price | description. For something to learn: harbour | what is said."),
    "SHIPYARD_DEFINITIONS/*/description": LONG, "SHIPYARD_DEFINITIONS/*/ship_classes": SOME_SHIPS,
    "PORT_SERVICE_CONFIG/PORT_SERVICE_KEYS": LINES,
    "PORT_SERVICE_CONFIG/PORT_FACILITY_KEYS": Field("picks", "service"),
    "PORT_SERVICE_CONFIG/SHIPYARD_STOCK_TIERS/*/1": SOME_SHIPS,
    "PORT_SERVICE_CONFIG/SHIPYARD_FACTION_RESTRICTIONS/*": SOME_SHIPS,
    "PORT_SERVICE_CONFIG/SHIPYARD_TIER_5_FACTIONS": SOME_FACTIONS, "PORT_SERVICE_CONFIG/OUTFITTER_FLAGS_FACTIONS": SOME_FACTIONS,
    "PORT_SERVICE_CONFIG/OUTFITTER_OPPORTUNITIES/*/favoured": SOME_FACTIONS,
    "PORT_CATALOGUE_DATA/SHIPYARD_CATEGORIES/*/1": Field("picks", "ship", help="None chosen means every ship."),

    "FACTION_NAMES": LINES, "FACTION_COLOURS/*": COLOUR,
    "FACTION_SETTINGS/DEFAULT_FACTION": Field("choice", "faction", help="The faction of anywhere that doesn't say."),
    "FACTION_SETTINGS/PIRATE_FACTION": FACTION,
    "FACTION_SETTINGS/DERELICT_FACTION": Field("choice", "faction", help="Harbours of this one are in ruins."),
    "FACTION_SETTINGS/NAVAL_FACTIONS": SOME_FACTIONS, "FACTION_SETTINGS/TRADE_FACTIONS": SOME_FACTIONS,
    "FACTION_SETTINGS/CIVILIAN_FACTIONS": SOME_FACTIONS,
    "FACTION_SETTINGS/CONTRABAND_RESTRICTED_FACTIONS": Field("picks", "faction", "Factions that search for contraband"),
    "FACTION_SETTINGS/NPC_ROLE_FACTIONS/*": FACTION, "FACTION_SETTINGS/FACTION_ALIASES/*": FACTION,
    "FACTION_SETTINGS/PIRATE_SINK_RELATION_GAINS/*/0": FACTION,
    "FACTION_VISUALS/HARBOUR_WOOD/*": Field("row"), "FACTION_VISUALS/SHIP_PALETTES/*": Field("row"), "FACTION_VISUALS/FLAG_PALETTES/*": Field("row"),
    "FACTION_VISUALS/HARBOUR_WOOD/*/*": COLOUR, "FACTION_VISUALS/SHIP_PALETTES/*/*": COLOUR,
    "FACTION_VISUALS/FLAG_PALETTES/*/0": COLOUR, "FACTION_VISUALS/FLAG_PALETTES/*/1": COLOUR,
    "FACTION_VISUALS/FLAG_PALETTES/*/2": Field("choice", "emblem"),

    "TRADE_GOODS/*/id": Field("text", label="Short name", help="What missions call it. It has to be one word."),
    "TRADE_GOODS/*/base": Field("number", label="Usual price", low=0),
    "TRADE_GOODS/*/space": Field("number", label="Room in the hold", low=0),
    "TRADE_GOODS/*/description": LONG,
    "FACTION_PRODUCES/*": SOME_GOODS, "FACTION_WANTS/*": SOME_GOODS,
    "TRADE_GOODS_RULES/port_name_region_production/*/tokens": Field("lines", label="Words in the harbour's name"),
    "TRADE_GOODS_RULES/port_name_region_production/*/regions": Field("lines", label="Words in the region's name"),
    "TRADE_GOODS_RULES/port_name_region_production/*/goods": SOME_GOODS,
    "MISSION_SUPPORT_CONFIG/event_default_ship_types": SOME_SHIPS, "MISSION_SUPPORT_CONFIG/event_fallback_ship_types": SOME_SHIPS,
    "MISSION_SUPPORT_CONFIG/main_campaign_reward_tiers/*/ship_types": SOME_SHIPS,

    "SHIP_CLASS_ORDER": Field("picks", "built ship"), "SHIP_CLASS_GROUPS/*": SOME_SHIPS, "SHIP_SPAWN_POOLS/*": SOME_SHIPS,
    "SHIP_ATTRIBUTES/*/*/1": Field("picks", "attribute"),
    "SHIP_QUALITY_CONFIG/QUALITY_FACTION_GROUPS/*": LINES,
    "SHIP_LIVERIES/*/1": COLOUR, "SHIP_LIVERIES/*/2": COLOUR, "SHIP_LIVERIES/*/3": COLOUR,
    "SHIP_NAME_PREFIXES": LINES, "SHIP_NAME_SUFFIXES": LINES, "ADMIRAL_NAMES/*": LINES, "REEF_NAMES": LINES,

    "TRAFFIC_ROLES/*/types": Field("picks", "ship", "Classes"),
    "TRAFFIC_ROLES/*/hull": Field("number", label="Hull", low=1),
    "TRAFFIC_ROLES/*/sail": Field("number", label="Sail carried", help="1 is every sail she has.", low=0.05, high=1),
    "TRAFFIC_FACTION_WEIGHTS/*/*/0": FACTION,

    "SHIPWRECK_DATA/*/7": LONG, "SHIPWRECK_DATA/*/8": LONG,
    "STARTING_TREASURE_DATA/*/8": LONG, "STARTING_TREASURE_DATA/*/9": LONG, "STARTING_TREASURE_DATA/*/10": LINES,
    "LANDFALLS/*/text": LINES, "LANDFALLS/*/do": Field("lines", label="What happens", help="Commands, as missions write them."),
    "LANDFALLS/*/options/*/text": LONG, "LANDFALLS/*/options/*/reply": LINES, "LANDFALLS/*/options/*/do": Field("lines", label="What happens", help="Commands, as missions write them."),

    "STARTING_PORT_DATA/*/6": LONG, "STARTING_PORT_DATA/*/7": REGION, "STARTING_PORT_DATA/*/8": FACTION,
    "REGIONAL_PORT_DATA/*/3": REGION, "REGIONAL_PORT_DATA/*/4": LONG, "REGIONAL_PORT_FACTIONS/*": FACTION,
    "FACTION_PORT_DATA/*/3": REGION, "FACTION_PORT_DATA/*/4": LONG, "FACTION_PORT_DATA/*/5": FACTION,
    "MULTI_PORT_ISLAND_GROUPS/*/ports/*/0": HARBOUR,
    "ISLAND_NAMES/*": TEXT, "SCATTERED_CAY_NAMES/*": TEXT,
    "ISLAND_FEATURE_GENERATION/styles": LINES, "WORLD_GENERATION/faction_ports/skip_grouped_ports": Field("picks", "harbour"),
}
TOWN = {
    "layout": Field("choice", "town plan"), "special": Field("choice", "landmark", "Landmark"), "facades": Field("colours", label="Walls of houses"),
    "roofs": COLOURS, "buildings": Field("numbers", label="Houses", help="The fewest and the most."), "scale": Field("number", label="Size", low=0.2),
    "walled": Field("flag", label="Has a wall round it"),
}
FIELDS.update({f"{table}/*/{key}": field for table in ("SETTLEMENT_PROFILES", "PORT_SETTLEMENT_PROFILES") for key, field in TOWN.items()})

COLUMNS = {
    "STARTING_WIND": ("Direction", "Strength"), "STARTING_SHIP_POSITION": ("East", "South"),
    "VOYAGE_CALENDAR/EPOCH": ("Year", "Month", "Day", "Hour", "Minute"),
    "REGION_MAP_LABEL_DATA/*/fallback": ("East", "South"), "REGION_MAP_LABEL_DATA/*/offset": ("East", "South"),
    "SETTLEMENT_PROFILES/*/buildings": ("Fewest", "Most"), "PORT_SETTLEMENT_PROFILES/*/buildings": ("Fewest", "Most"),
    "SHIP_QUALITY_CONFIG/QUALITY_LIMITS/*": ("Worst", "Best"),
    "SHIP_QUALITY_CONFIG/QUALITY_CANNON_LOADOUTS/*/*": ("Guns", "Weight"),
    "SHIP_LIVERIES/*": ("Name", "Hull", "Trim", "Sails"),
    "SHIP_ATTRIBUTES/*/*": ("Weight", "What she is like"),
    "TRAFFIC_FACTION_WEIGHTS/*/*": ("Faction", "Weight"),
    "FACTION_SETTINGS/PIRATE_SINK_RELATION_GAINS/*": ("Faction", "Goodwill for each pirate sunk"),
    "FACTION_VISUALS/FLAG_PALETTES/*": ("Cloth", "Emblem's colour", "Emblem"), "FACTION_VISUALS/SHIP_PALETTES/*": ("Hull", "Trim", "Sails"),
    "FACTION_VISUALS/HARBOUR_WOOD/*": ("Dark", "Middling", "Pale"),
    "PORT_SERVICE_CONFIG/SHIPYARD_STOCK_TIERS/*": ("Tier", "Ships"),
    "PORT_CATALOGUE_DATA/SHIPYARD_CATEGORIES/*": ("Heading", "Ships"),
    "SHIPWRECK_DATA/*": ("Short name", "Name", "East", "South", "Turned to", "What she was", "What is known", "What is there", "The danger", "How dangerous",
                         "Least gold", "Most gold", "The prize", "Chance of the prize"),
    "STARTING_TREASURE_DATA/*": ("Short name", "Island", "Coast", "Chest, east", "Chest, south", "Label, east", "Label, south", "Title of the chart", "How to get there",
                                 "The riddle", "Places to dig", "Right place, counting from 0", "Gold", "The prize"),
    "STARTING_PORT_DATA/*": ("Name", "Berth, east", "Berth, south", "Shore, east", "Shore, south", "Faces", "Description", "Region", "Faction"),
    "REGIONAL_PORT_DATA/*": ("Name", "East", "South", "Region", "Description"),
    "FACTION_PORT_DATA/*": ("Name", "East", "South", "Region", "Description", "Faction"),
    "MULTI_PORT_ISLAND_GROUPS/*/ports/*": ("Harbour", "Faces"),
    "MULTI_PORT_ISLAND_GROUPS/*/center": ("East", "South"), "MULTI_PORT_ISLAND_GROUPS/*/radius": ("Across", "Down"),
    "SCATTERED_CAY_ANCHORS/*": ("East", "South"), "REEF_ANCHORS/*": ("East", "South"),
    "REEF_SIZE_PROFILES/*": ("Shortest", "Longest", "Narrowest", "Widest"),
    "INITIAL_PIRATE_DATA/*": ("Who and where", "Anything else"), "INITIAL_PIRATE_DATA/*/0": ("Name", "East", "South", "Heading"),
}

# Tables whose entries can be added, renamed and removed, and what their keys are the names of. "" is for names that nothing else uses.
TABLES = {
    "ISLAND_PROPERTIES": "island", "REGION_MAP_LABELS": "", "ISLAND_NAMES": "", "SCATTERED_CAY_NAMES": "", "SCATTERED_CAY_OUTLINES": "", "REEF_OUTLINES": "",
    "PORT_SERVICE_DATA": "harbour", "PORT_GREETING_TEXT": "harbour", "PORT_NEWS_TEXT": "harbour", "PORT_CURIOSITIES": "curiosity place",
    "PORT_SETTLEMENT_PROFILES": "harbour", "SINGLE_PORT_LAYOUT": "harbour", "REGIONAL_PORT_FACTIONS": "harbour", "PORT_VISTAS": "picture place",
    "SHIPYARD_DEFINITIONS": "yard", "PORT_SERVICE_CONFIG/PORT_SERVICE_LABELS": "service", "PORT_SERVICE_CONFIG/PORT_SERVICE_PROSPERITY_MINIMUMS": "service",
    "PORT_SERVICE_CONFIG/OUTFITTER_CATEGORY_PROSPERITY": "fittings", "PORT_SERVICE_CONFIG/OUTFITTER_OPPORTUNITIES": "fittings",
    "PORT_SERVICE_CONFIG/SHIPYARD_FACTION_RESTRICTIONS": "faction", "PORT_SERVICE_DATA/*/services": "service",
    "SETTLEMENT_PROFILES": "faction", "FACTION_COLOURS": "faction", "FACTION_PRODUCES": "faction", "FACTION_WANTS": "faction",
    "FACTION_SETTINGS/INITIAL_RELATIONS": "faction", "FACTION_SETTINGS/FACTION_ALIASES": "", "FACTION_SETTINGS/NPC_ROLE_FACTIONS": "role",
    "FACTION_SETTINGS/NPC_ROLE_DISPLAY_NAMES": "", "FACTION_VISUALS/HARBOUR_WOOD": "faction", "FACTION_VISUALS/FLAG_PALETTES": "", "FACTION_VISUALS/SHIP_PALETTES": "",
    "TRAFFIC_ROLES": "role", "TRAFFIC_FACTION_WEIGHTS": "role", "SHIP_ATTRIBUTES": "", "ADMIRAL_NAMES": "", "SHIP_CLASS_GROUPS": "", "SHIP_SPAWN_POOLS": "",
    "SHIP_QUALITY_CONFIG/QUALITY_CANNON_LOADOUTS": "", "SHIP_QUALITY_CONFIG/QUALITY_FACTION_GROUPS": "",
}

# Values that a record may have but usually leaves out.
EXTRAS = {
    "ISLAND_PROPERTIES/*": {"hidden": False, "discoverable": True, "description": "", "region": "", "terrain": "", "volcano": 0},
    "LAND_TINTS": {name: [255, 255, 255] for name in ("sand", "grass", "jungle", "rock")},
    "PORT_SERVICE_DATA/*": {"harbour": ""},
    "SINGLE_PORT_LAYOUT/*": {"island": "", "abandoned": False, "size_scale": 1.0},
    "CONTRACT_RATES": USUAL_CONTRACT_RATES,
    "LANDFALLS/*": {"options": [], "do": []},
    "LANDFALLS/*/options/*": {"reply": [], "do": []},
    "TRADE_GOODS_RULES/port_name_region_production/*": {"regions": []},
}

# What a new entry looks like when there is none to copy.
BLANKS = {
    "PORT_GREETING_TEXT/*": "", "PORT_NEWS_TEXT/*": "", "PORT_VISTAS/*": "harbour_day",
    "ISLAND_PROPERTIES/*": {"hidden": False, "discoverable": True, "description": ""},
    "TRADE_GOODS/*": {"id": "new_goods", "name": "New Goods", "base": 10, "space": 1.0, "description": "Nobody has described these yet."},
    "SHIPYARD_DEFINITIONS/*": {"name": "New Yard", "description": "Nobody has described this yard yet.", "ship_classes": []},
    "PORT_CURIOSITIES/*": {"speaker": "Somebody", "intro": "Somebody has something to show you.", "offers": []},
    "PORT_CURIOSITIES/*/offers/*": {"text": "Buy a keepsake (100 gold).", "command": "purchase_unique", "payload": "Keepsake|100|It is rather nice."},
    "LANDFALLS/*": {"text": ["You run the boat up the sand."], "options": []},
    "LANDFALLS/*/options/*": {"text": "Look round.", "reply": ["There is nothing much to see."], "do": []},
    "INITIAL_PIRATE_DATA/*": [["Black Pennant", 1000.0, 1000.0, 90.0], {}],
    "SHIP_LIVERIES/*": ["New Livery", [90, 60, 40], [200, 170, 110], [230, 225, 205]],
    "TRADE_GOODS_RULES/port_name_region_production/*": {"tokens": ["word"], "goods": []},
    "SINGLE_PORT_LAYOUT/*": {"bearing": 90.0},
    "TRAFFIC_FACTION_WEIGHTS/*": [["", 10]], "TRAFFIC_FACTION_WEIGHTS/*/*": ["", 10],
    "FACTION_SETTINGS/PIRATE_SINK_RELATION_GAINS/*": ["", 1],
    "SHIP_QUALITY_CONFIG/QUALITY_CANNON_LOADOUTS/*/*": ["Standard Culverins", 10],
    "SHIP_ATTRIBUTES/*": [[1, ["fighting"]]], "SHIP_ATTRIBUTES/*/*": [1, ["fighting"]],
    "REGION_MAP_LABEL_DATA/*": {"label": "NEW REGION", "region": "New Region", "fallback": [3000.0, 3000.0], "offset": [0, 0]},
    "FACTION_SETTINGS/FACTION_ALIASES/*": "", "FACTION_SETTINGS/NPC_ROLE_FACTIONS/*": "", "REGION_MAP_LABELS/*": "",
    "TRAFFIC_ROLES/*": {"types": [], "hull": 5, "sail": 0.6},
    "ADMIRAL_NAMES/*": [], "SHIP_CLASS_GROUPS/*": [], "SHIP_SPAWN_POOLS/*": [], "SHIP_QUALITY_CONFIG/QUALITY_FACTION_GROUPS/*": [],
    "SCATTERED_CAY_ANCHORS/*": [2000.0, 2000.0], "REEF_ANCHORS/*": [2000.0, 2000.0], "REEF_SIZE_PROFILES/*": [60.0, 90.0, 30.0, 50.0],
}

# Where the name of something is written down. To change one of these is to change it everywhere.
NAMES = {
    "STARTING_PORT_DATA/*/0", "REGIONAL_PORT_DATA/*/0", "FACTION_PORT_DATA/*/0", "SHIPWRECK_DATA/*/1", "STARTING_TREASURE_DATA/*/1",
    "MULTI_PORT_ISLAND_GROUPS/*/name", "SINGLE_PORT_LAYOUT/*/island", "ISLAND_NAMES/*", "SCATTERED_CAY_NAMES/*", "STARTING_SHIP_NAME",
}
MENTIONED_IN_PROSE = {"harbour", "faction", "region", "island", "curiosity place", "picture place"}
SHORT_NAMES = {"TRADE_GOODS/*/id": "good"}

FIXED_CHOICES = {
    "order": {"follow": "Follow me", "gather": "Stay close", "hold_fire": "Hold fire", "fight": "Fight"},
    "emblem": {name: name.capitalize() for name in ("stripe", "cross", "diamond", "star", "anchor", "skull", "crossbones")},
    "town plan": {"organic": "Grown up anyhow", "cove": "Huddled round a cove", "quarter": "Old quarters", "plaza": "Round a square", "terraced": "In terraces",
                  "company_quarter": "Laid out by a company", "warehouse": "Full of warehouses"},
    "landmark": {name: name.capitalize() for name in ("market", "church", "tavern", "warehouse", "fort")},
    "offer": {"purchase_unique": "Sells a keepsake", "learn_secret": "Tells you something", "inspect_scam": "Shows you something worthless"},
    "harbour kind": HARBOUR_KINDS,
    "attribute": SHIP_ATTRIBUTES,
}
SMALL_WORDS = {"npc": "Other ships'"}
LABELS = {
    "PORT_SERVICE_KEYS": "Services, by their short names", "PORT_SERVICE_LABELS": "What they are called", "PORT_SERVICE_PROSPERITY_MINIMUMS": "Prosperity that each one needs",
    "SHIPYARD_STOCK_TIERS": "Ships by tier, from the simplest", "SHIPYARD_TIER_PROSPERITY": "Prosperity that each tier needs", "SHIPYARD_TIER_CHANCES": "Chance of each tier",
    "SHIPYARD_FACTION_RESTRICTIONS": "Ships that a faction won't sell", "SHIPYARD_TIER_5_FACTIONS": "Factions that sell the last tier",
    "OUTFITTER_CATEGORY_PROSPERITY": "Prosperity that each kind of fitting needs", "OUTFITTER_OPPORTUNITIES": "How likely each kind of fitting is",
    "OUTFITTER_FLAGS_FACTIONS": "Factions whose flags are sold", "PORT_FACILITY_KEYS": "Services marked on the map",
    "INITIAL_RELATIONS": "Feelings towards the player", "FACTION_ALIASES": "Other names for factions", "NPC_ROLE_FACTIONS": "Who each kind of ship sails for",
    "NPC_ROLE_DISPLAY_NAMES": "What each kind of ship is called", "PIRATE_SINK_RELATION_GAINS": "Goodwill for sinking pirates",
    "SMUGGLING_INSPECTION_CHANCES": "Chance of being searched", "HARBOUR_WOOD": "Timber of the quays", "FLAG_PALETTES": "Flags", "SHIP_PALETTES": "Paint",
}


def pattern_matches(pattern, path):
    return len(pattern) == len(path) and all(wanted in ("*", str(part)) for wanted, part in zip(pattern, path))


@lru_cache(maxsize=None)
def split(table):
    """The patterns of one of the tables above, with the most particular ones first."""
    tables = {"fields": FIELDS, "columns": COLUMNS, "tables": TABLES, "extras": EXTRAS, "blanks": BLANKS, "names": dict.fromkeys(NAMES, True), "short names": SHORT_NAMES}
    entries = [(tuple(pattern.split("/")), value) for pattern, value in tables[table].items()]
    return sorted(entries, key=lambda entry: entry[0].count("*"))


def look_up(table, path):
    return next((value for pattern, value in split(table) if pattern_matches(pattern, path)), None)


def readable(key):
    """SOME_KEY or some_key, as words."""
    if key in LABELS:
        return LABELS[key]
    words = str(key).replace("_", " ").strip()
    words = words.lower() if words.isupper() or "_" in str(key) else words
    first, _, rest = words.partition(" ")
    first = SMALL_WORDS.get(first, first[:1].upper() + first[1:])
    return f"{first} {rest}".strip()


def title_of(path):
    if len(path) == 1:
        return SECTIONS[path[0]].title if path[0] in SECTIONS else readable(path[0])
    columns = look_up("columns", path[:-1])
    if columns and isinstance(path[-1], int) and path[-1] < len(columns):
        return columns[path[-1]]
    field = look_up("fields", path)
    if field and field.label:
        return field.label
    return readable(path[-1]) if look_up("tables", path[:-1]) is None else str(path[-1])


def is_colour(value):
    return isinstance(value, list) and len(value) == 3 and all(isinstance(part, int) and not isinstance(part, bool) and 0 <= part <= 255 for part in value)


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def field_for(path, value):
    """How to edit a value in one line of a form, or None if it needs a page to itself."""
    field = look_up("fields", path)
    if field:
        fits = {"picks": value is None or isinstance(value, list), "lines": isinstance(value, list) and all(isinstance(line, str) for line in value),
                "numbers": isinstance(value, list) and all(map(is_number, value)), "colour": is_colour(value),
                "colours": isinstance(value, list) and all(map(is_colour, value)), "row": isinstance(value, list), "flag": isinstance(value, bool), "number": is_number(value)}
        if fits.get(field.kind, isinstance(value, str)):
            return field
    if isinstance(value, bool):
        return FLAG
    if is_number(value):
        return Field("number")
    if isinstance(value, str):
        return LONG if len(value) > 70 or "\n" in value else TEXT
    if isinstance(value, list) and value:
        if all(map(is_colour, value)):
            return COLOURS
        if len(value) <= 6 and all(map(is_number, value)):
            return NUMBERS
        if all(isinstance(line, str) for line in value):
            return LINES
    return ROWS if isinstance(value, list) and is_short_table(path, value) else None


def is_short_table(path, rows):
    """Whether a list of rows is small enough, and its rows simple enough, to be changed all in one place."""
    if len(rows) > MOST_ROWS or not all(isinstance(row, list) and 0 < len(row) <= 5 and len(row) == len(rows[0]) for row in rows):
        return False
    if not rows:
        return isinstance(look_up("blanks", (*path, 0)), list)
    fields = [field_for((*path, 0, column), part) for column, part in enumerate(rows[0])]
    return all(field is not None and field.kind in ONE_LINE for field in fields)


def blank_entry(objects, path):
    """Something to put in an empty table, with the first thing that will do wherever there is a choice to be made."""
    def filled(path, value):
        field = look_up("fields", path)
        if value == "" and field and field.kind == "choice":
            return next(iter(choices(objects, field.source)), "")
        if isinstance(value, dict):
            return {key: filled((*path, key), item) for key, item in value.items()}
        if isinstance(value, list):
            return [filled((*path, index), item) for index, item in enumerate(value)]
        return value
    return filled(path, look_up("blanks", path))


def when_missing(path):
    """What to show for a part of the world that isn't there yet."""
    return (look_up("extras", path[:-1]) or {}).get(path[-1], [] if path == ("LANDFALLS",) else {})


def harbour_names(objects):
    return [row[0] for table in ("STARTING_PORT_DATA", "REGIONAL_PORT_DATA", "FACTION_PORT_DATA") for row in objects[table]]


def region_names(objects):
    rows = [(row[7] if len(row) > 7 else "") for row in objects["STARTING_PORT_DATA"]] + [row[3] for table in ("REGIONAL_PORT_DATA", "FACTION_PORT_DATA") for row in objects[table]]
    labelled = [row.get("region") for row in objects["REGION_MAP_LABEL_DATA"]]
    return sorted({name for name in (*labelled, *rows, objects["DEFAULT_WORLD_REGION"]) if name})


def island_names(objects):
    archipelago = Archipelago(objects)
    settled = {id(harbour.land): harbour.name for harbour in reversed(archipelago.harbours)}
    names = [mass.name or settled.get(id(mass), "") for mass in archipelago.land] + [isle.name for isle in archipelago.treasure_isles]
    return sorted(filter(None, names))


@lru_cache(maxsize=None)
def built_ships():
    return tuple(sorted(parse_json(path.read_text(encoding="utf-8"))["name"] for path in (PROJECT_ROOT / "ships").glob("*.mare")))


@lru_cache(maxsize=None)
def pictures():
    return tuple(sorted(path.stem for path in (PROJECT_ROOT / "assets" / "dialogue" / "illustrations").glob("*.png")))


def choices(objects, source):
    """{value: what to call it} for everything that a field with this source may be set to."""
    if source in FIXED_CHOICES:
        return FIXED_CHOICES[source]
    if source == "good":
        return {goods["id"]: goods["name"] for goods in objects["TRADE_GOODS"]}
    if source == "yard":
        return {key: yard["name"] for key, yard in objects["SHIPYARD_DEFINITIONS"].items()}
    config = objects["PORT_SERVICE_CONFIG"]
    if source == "service":
        return {key: config["PORT_SERVICE_LABELS"].get(key, readable(key)) for key in config["PORT_SERVICE_KEYS"]}
    if source in {"picture place", "curiosity place"}:
        names = [*(objects["FACTION_NAMES"] if source == "picture place" else ()), *sorted(harbour_names(objects))]
        return {"default": "Everywhere else", **{name: name for name in names}}
    if source == "picture":
        return {name: readable(name) for name in pictures()}
    names = {
        "harbour": lambda: sorted(harbour_names(objects)),
        "faction": lambda: objects["FACTION_NAMES"],
        "island": lambda: island_names(objects),
        "region": lambda: region_names(objects),
        "ship": lambda: objects["SHIP_CLASS_ORDER"],
        "built ship": built_ships,
        "role": lambda: objects["TRAFFIC_ROLES"],
        "fittings": lambda: config["OUTFITTER_CATEGORY_PROSPERITY"],
        "terrain": lambda: objects["ISLAND_FEATURE_GENERATION"].get("styles", []),
    }
    return {name: name for name in names[source]()} if source in names else {}


def references(objects, source=None):
    """(path, value, source) for everything in the world that points at something else by its name."""
    def walk(path, value):
        if isinstance(value, dict):
            keys_are = look_up("tables", path)
            for key, item in value.items():
                if keys_are and source in (None, keys_are):
                    yield (*path, key), key, keys_are
                yield from walk((*path, key), item)
            return
        field = look_up("fields", path)
        if field and field.source and source in (None, field.source):
            for name in value if isinstance(value, list) else [value]:
                if isinstance(name, str):
                    yield path, name, field.source
        if isinstance(value, list) and not (field and field.kind in {"picks", "lines"}):
            for index, item in enumerate(value):
                yield from walk((*path, index), item)
    for section, value in objects.items():
        yield from walk((section,), value)


def rename_references(objects, source, old, new):
    """Call something by another name wherever it is pointed at, and nowhere else."""
    found = [path for path, name, _ in references(objects, source) if name == old]
    for path in found:
        *parents, last = path
        holder = objects
        for part in parents:
            holder = holder[part]
        if look_up("tables", tuple(parents)) == source and last == old:
            entries = [(new if key == old else key, value) for key, value in holder.items()]
            holder.clear()
            holder.update(entries)
        elif isinstance(holder[last], list):
            holder[last] = [new if name == old else name for name in holder[last]]
        else:
            holder[last] = new


def summary_of(value):
    """A few words for a part of the world that has a page of its own."""
    if isinstance(value, dict):
        for key in ("name", "label", "title", "speaker", "text"):
            if isinstance(value.get(key), (str, list)) and value.get(key):
                return summary_of(value[key])
        return f"{len(value)} entr{'y' if len(value) == 1 else 'ies'}"
    if isinstance(value, list):
        words = next((item for item in value if isinstance(item, str) and " " in item), next((item for item in value if isinstance(item, str)), ""))
        return summary_of(words) if words else f"{len(value)} entr{'y' if len(value) == 1 else 'ies'}"
    text = " ".join(str(value).split())
    return text if len(text) <= 60 else text[:57].rstrip() + "..."


def name_of_entry(path, value, position):
    """What to call an entry in a list of them."""
    if isinstance(value, list) and len(value) > 1 and look_up("columns", path) and isinstance(value[1], str) and look_up("columns", path)[0] == "Short name":
        return value[1]
    if isinstance(value, list) and all(map(is_number, value)):
        return f"{position + 1}.  " + ", ".join(f"{number:g}" for number in value[:4])
    words = summary_of(value)
    return f"{position + 1}.  {words}" if words.endswith(("entry", "entries")) else words
