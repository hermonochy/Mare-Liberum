"""Commands that missions, events and beaches can give, beyond the ones in MissionParser. Each has a parser here, and is
carried out by the method of the same name in mixins/script_actions.py."""
from .ship_attributes import DEFAULT_CONDUCT, SHIP_ATTRIBUTES, parse_attributes
from .world_data import SHIP_CLASS_ORDER

ORDERS = ("sail_to", "follow", "attack", "repair", "flee", "scatter", "hold", "resume")
PACES = ("urgent", "steady", "leisurely")
ATTITUDES = ("hostile", "neutral", "friendly")
WEATHERS = ("Clear", "Cloudy", "Rain", "Squall", "Storm", "Fog")


def need(args, count, command, usage):
    if len(args) < count:
        raise ValueError(f"{command} needs {usage}")


def number(text, command):
    try:
        value = float(text)
    except ValueError as error:
        raise ValueError(f"{command} needs a number, not {text!r}") from error
    return int(value) if value.is_integer() else value


def ship_class(name):
    if name not in SHIP_CLASS_ORDER:
        raise ValueError(f"unknown ship class {name!r}")
    return name


def read_stops(words, command):
    """Ports by name, or pairs of numbers for places at sea."""
    stops, numbers = [], []
    for word in words:
        try:
            numbers.append(float(word))
        except ValueError:
            stops.append({"port": word})
            continue
        if len(numbers) == 2:
            stops.append({"x": numbers[0], "y": numbers[1]})
            numbers = []
    if numbers or not stops:
        raise ValueError(f"{command} needs ports, or an x and a y")
    return stops


def parse_order(args):
    need(args, 2, "order", 'a ship and an order, such as: order "The Gull" sail_to "Havana" urgent')
    who, kind, rest = args[0], args[1].lower(), list(args[2:])
    if kind not in ORDERS:
        raise ValueError(f"order does not understand {kind!r} (known: {', '.join(ORDERS)})")
    action = {"who": who, "order": kind, "pace": rest.pop() if rest and rest[-1] in PACES else ""}
    if kind == "sail_to":
        action["stops"] = read_stops(rest, "order sail_to")
    elif kind in {"follow", "attack", "repair"}:
        need(rest, 1, f"order {kind}", "another ship")
        action["ship"] = rest[0]
    elif kind == "flee":
        action["ship"] = rest[0] if rest else ""
    return action


def parse_pace(args):
    need(args, 2, "set_pace", "a ship and a pace")
    if args[1] not in PACES:
        raise ValueError(f"set_pace needs one of {', '.join(PACES)}")
    return {"who": args[0], "pace": args[1]}


def parse_spawn_ship(args):
    need(args, 2, "spawn_ship", "a name and a class")
    words, stops = list(args[2:]), []
    if "to" in words:
        split = words.index("to")
        stops, words = read_stops(words[split + 1:], "spawn_ship"), words[:split]
    action = {"name": args[0], "ship_class": ship_class(args[1]), "stops": stops, "attitude": "neutral", "near": "", "faction": "", "attributes": []}
    for word in words:
        key, _, value = word.partition("=")
        if value:
            if key not in {"near", "faction", "at"}:
                raise ValueError(f"spawn_ship does not understand {key}=")
            action[key] = value
        elif word in ATTITUDES:
            action["attitude"] = word
        elif word in SHIP_ATTRIBUTES:
            action["attributes"].append(word)
        else:
            raise ValueError(f"spawn_ship does not understand {word!r}")
    action["attributes"] = parse_attributes(action["attributes"], (DEFAULT_CONDUCT,))
    if "at" in action:
        action["at"] = [float(value) for value in str(action["at"]).split(",")]
    return action


def named(key, usage):
    """A command whose one argument may be left out when it is about the mission that gives it."""
    def parse(args):
        if usage:
            need(args, 1, key, usage)
        return {key: " ".join(args)}
    return parse


def counted(command):
    def parse(args):
        need(args, 1, command, "a number")
        return {"amount": number(args[0], command)}
    return parse


def parse_give_ship(args):
    need(args, 2, "give_ship", "a name and a class")
    return {"name": args[0], "ship_class": ship_class(args[1])}


def parse_rename_ship(args):
    need(args, 2, "rename_ship", "the old name and the new one")
    return {"ship": args[0], "name": args[1]}


def parse_attitude(args):
    need(args, 2, "set_attitude", "a ship and an attitude")
    if args[1] not in ATTITUDES:
        raise ValueError(f"set_attitude needs one of {', '.join(ATTITUDES)}")
    return {"who": args[0], "attitude": args[1]}


def parse_move_flagship(args):
    need(args, 2, "move_flagship", "an x and a y")
    return {"x": float(args[0]), "y": float(args[1])}


def parse_weather(args):
    need(args, 1, "set_weather", "the weather, and how many seconds it lasts")
    if args[0] not in WEATHERS:
        raise ValueError(f"set_weather needs one of {', '.join(WEATHERS)}")
    return {"weather": args[0], "seconds": number(args[1], "set_weather") if len(args) > 1 else 120.0}


PARSERS = {
    "order": parse_order,
    "set_pace": parse_pace,
    "set_attitude": parse_attitude,
    "spawn_ship": parse_spawn_ship,
    "disable_ship": named("ship", "a ship"),
    "sink_ship": named("ship", "a ship"),
    "restore_ship": named("ship", "a ship"),
    "give_ship": parse_give_ship,
    "take_ship": named("ship", "a ship"),
    "rename_ship": parse_rename_ship,
    "fit_outfit": named("outfit", "the name of a fitting"),
    "start_mission": named("mission", "a mission"),
    "complete_mission": named("mission", ""),
    "fail_mission": named("mission", ""),
    "complete_objective": counted("complete_objective"),
    "set_deadline": counted("set_deadline"),
    "extend_deadline": counted("extend_deadline"),
    "hide_island": named("island", "an island"),
    "discover_island": named("island", "an island"),
    "pass_days": counted("pass_days"),
    "damage_ship": counted("damage_ship"),
    "move_flagship": parse_move_flagship,
    "set_weather": parse_weather,
    "set_player_name": named("name", "a name"),
    "play_scene": named("scene", "the name of one of the mission's scenes"),
}
BARE_COMMANDS = {"complete_mission", "fail_mission"}


def parse_script_action(kind, args):
    return {"type": kind, **PARSERS[kind](args)}
