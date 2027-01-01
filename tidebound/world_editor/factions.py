"""A faction is spread over a dozen sections of the world. These keep all of them in step."""
import colorsys
import copy
import random

SETTINGS, VISUALS = "FACTION_SETTINGS", "FACTION_VISUALS"
KEYED_BY_FACTION = (
    ("FACTION_COLOURS",), ("FACTION_PRODUCES",), ("FACTION_WANTS",), ("SETTLEMENT_PROFILES",), (SETTINGS, "INITIAL_RELATIONS"),
    (VISUALS, "HARBOUR_WOOD"), (VISUALS, "FLAG_PALETTES"), (VISUALS, "SHIP_PALETTES"),
)
MEMBERSHIPS = (
    ("NAVAL_FACTIONS", "Keeps a navy"), ("TRADE_FACTIONS", "Trades by sea"), ("CIVILIAN_FACTIONS", "Civilian"),
    ("CONTRABAND_RESTRICTED_FACTIONS", "Searches for contraband"),
)
OPEN_TO_EVERYBODY = {"trade", "job_board", "outfitter", "repairs", "harbour_news", "fleet", "diplomacy"}


def table_at(objects, path):
    for key in path:
        objects = objects.setdefault(key, {})
    return objects


def new_harbour_profile(objects, faction):
    keys = objects["PORT_SERVICE_CONFIG"]["PORT_SERVICE_KEYS"]
    categories = list(objects["PORT_SERVICE_CONFIG"]["OUTFITTER_CATEGORY_PROSPERITY"])
    return {"faction": faction, "prosperity": 50, "cannon_count": 4, "services": {key: key in OPEN_TO_EVERYBODY for key in keys},
            "outfitter_categories": categories[:3], "shipyards": []}


def set_harbour_faction(objects, name, faction):
    for row in objects["STARTING_PORT_DATA"]:
        if row[0] == name:
            row[7:] = [*row[7:8], *([""] if len(row) < 8 else []), faction, *row[9:]]
    for row in objects["FACTION_PORT_DATA"]:
        if row[0] == name:
            row[5] = faction
    if any(row[0] == name for row in objects["REGIONAL_PORT_DATA"]):
        objects["REGIONAL_PORT_FACTIONS"][name] = faction
    objects["PORT_SERVICE_DATA"].setdefault(name, new_harbour_profile(objects, faction))["faction"] = faction


def add_faction(objects, name, like):
    """A new faction that starts out as a copy of another one, under a colour of its own."""
    objects["FACTION_NAMES"].append(name)
    for path in KEYED_BY_FACTION:
        table = table_at(objects, path)
        if like in table:
            table[name] = copy.deepcopy(table[like])
    red, green, blue = colorsys.hsv_to_rgb(random.Random(name).random(), 0.55, 0.62)
    objects["FACTION_COLOURS"][name] = [round(part * 255) for part in (red, green, blue)]
    for key, _ in MEMBERSHIPS:
        members = objects[SETTINGS].get(key, [])
        if like in members:
            members.append(name)


def replaced(value, old, new):
    """The same data with one value changed for another, and no entry left in a list twice because of it."""
    if value == old:
        return new
    if isinstance(value, dict):
        return {key: replaced(item, old, new) for key, item in value.items()}
    if isinstance(value, list):
        items = [replaced(item, old, new) for item in value]
        return list(dict.fromkeys(items)) if old in value and all(isinstance(item, str) for item in items) else items
    return value


def delete_faction(objects, name, heir):
    """Take a faction out of the world. Whatever it had goes to another."""
    settings = objects[SETTINGS]
    if name in {settings["DEFAULT_FACTION"], settings["PIRATE_FACTION"]}:
        raise ValueError("The world needs this one. Say in Faction settings that another is the default or the pirates, and then it can go.")
    for path in KEYED_BY_FACTION:
        table_at(objects, path).pop(name, None)
    for role, weights in objects["TRAFFIC_FACTION_WEIGHTS"].items():
        kept = [entry for entry in weights if entry[0] != name]
        objects["TRAFFIC_FACTION_WEIGHTS"][role] = kept or [[heir, 100]]
    for table in (objects["PORT_SERVICE_CONFIG"]["SHIPYARD_FACTION_RESTRICTIONS"], objects.get("PORT_VISTAS", {})):
        table.pop(name, None)
    settings["PIRATE_SINK_RELATION_GAINS"] = [entry for entry in settings.get("PIRATE_SINK_RELATION_GAINS", []) if entry[0] != name]
    objects["FACTION_NAMES"].remove(name)
    for section in objects:
        objects[section] = replaced(objects[section], name, heir)
