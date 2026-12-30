import math
import json
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path

from .ship_attributes import DEFAULT_CONDUCT, SHIP_ATTRIBUTES, parse_attributes
from .world_data import FACTION_NAMES, FACTION_SETTINGS, MISSION_SUPPORT_CONFIG, SHIP_CLASS_ORDER, TRAFFIC_ROLES, VOYAGE_CALENDAR


@dataclass
class TextNode:
    text: str


@dataclass
class GotoNode:
    label: str


@dataclass
class BranchNode:
    label: str
    expression: str


@dataclass
class CommandNode:
    command: str
    value: str = ""


@dataclass
class LabelNode:
    name: str
    children: list = field(default_factory=list)


@dataclass
class OptionNode:
    text: str
    actions: list = field(default_factory=list)


@dataclass
class ChoiceNode:
    options: list = field(default_factory=list)


@dataclass
class MissionWaypoint:
    port: str
    objective: str


@dataclass
class Mission:
    mission_id: str
    title: str
    name: str
    description: str
    source: str
    destination: str
    reward: int
    requires_done: list
    objective_type: str
    objective_count: int
    battlefield: str
    battlefield_x: float
    battlefield_y: float
    enemy_names: list
    speaker: str
    section_speakers: dict
    sections: dict
    path: Path
    category: str = "main"
    lead: str = ""
    waypoints: list = field(default_factory=list)
    event_expression: str = ""
    event_config: dict = field(default_factory=dict)
    offer_expression: str = ""
    fail_expression: str = ""
    start_expression: str = ""
    start_events: list = field(default_factory=list)
    complete_expression: str = ""
    show_expression: str = ""
    display_expression: str = ""
    accept_expression: str = ""
    offer_at: str = "port"
    ambient: bool = False
    repeatable: bool = False
    cooldown_seconds: float = 0.0
    max_triggers: int = 0
    deadline_seconds: float = 0.0
    priority: int = 0
    mission_kind: str = "voyage"
    directives: dict = field(default_factory=dict)
    objective_target: str = ""
    script_reward_mode: bool = False
    enemy_faction: str = FACTION_SETTINGS["PIRATE_FACTION"]
    enemy_classes: dict = field(default_factory=dict)
    ship_attributes: dict = field(default_factory=dict)
    illustration: str = ""


class MissionParser:
    def __init__(self, path):
        self.path = Path(path)
        self.lines = []
        for raw in self.path.read_text(encoding="utf-8").splitlines():
            if raw.strip():
                indent = len(raw) - len(raw.lstrip(" "))
                self.lines.append((indent, raw.strip()))
        self.index = 0
        self.node_lines = []
        self.node_index = 0

    @staticmethod
    def quoted(text):
        match = re.search(r'"(.*)"', text)
        if match:
            return match.group(1)
        return text.split(None, 1)[-1] if " " in text else ""

    def parse(self):
        if not self.lines or not self.lines[0][1].startswith("mission "):
            raise ValueError(f"Missing mission declaration in {self.path.name}")
        title = self.quoted(self.lines[0][1])
        mission_id = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")
        name = title
        description = ""
        source = ""
        destination = ""
        reward = 0
        requirements = []
        objective_type = "port"
        objective_count = 0
        objective_target = ""
        battlefield = ""
        battlefield_x = None
        battlefield_y = None
        enemy_names = []
        enemy_classes = {}
        ship_attributes = {}
        illustration = ""
        enemy_faction = FACTION_SETTINGS["PIRATE_FACTION"]
        speaker = "Harbourmaster"
        category = "main"
        lead = ""
        waypoints = []
        event_expression = ""
        offer_expression = ""
        fail_expression = ""
        start_expression = ""
        start_events = []
        complete_expression = ""
        show_expression = ""
        display_expression = ""
        accept_expression = ""
        offer_at = "port"
        ambient = False
        repeatable = False
        cooldown_seconds = 0.0
        max_triggers = 0
        deadline_seconds = 0.0
        priority = 0
        mission_kind = "voyage"
        directives = {}
        event_config = {
            "ship_types": [],
            "ship_names": [],
            "actions": [],
            "on_complete": [],
            "on_repelled": [],
            "faction": FACTION_SETTINGS["PIRATE_FACTION"],
            "attitude": "hostile",
        }
        section_speakers = {}
        sections = {}
        self.index = 1
        while self.index < len(self.lines):
            indent, text = self.lines[self.index]
            if indent != 4:
                self.index += 1
                continue
            self.index += 1
            if text.startswith("event "):
                event_expression = text[len("event "):].strip()
                if not event_expression:
                    raise ValueError(f"Event requires a trigger expression in {self.path.name}")
            elif text.startswith("event_delay "):
                values = text.split()[1:]
                if len(values) != 2:
                    raise ValueError(f"event_delay requires minimum and maximum in {self.path.name}")
                event_config["delay"] = {"minimum": float(values[0]), "maximum": float(values[1])}
            elif text.startswith("event_cancel_if "):
                event_config["cancel_if_expression"] = text[len("event_cancel_if "):].strip()
            elif text.startswith("event_action "):
                event_config["actions"].append(self.parse_event_action(text[len("event_action "):]))
            elif text.startswith("event_on_complete "):
                event_config["on_complete"].append(self.parse_event_action(text[len("event_on_complete "):]))
            elif text.startswith("event_on_repelled "):
                event_config["on_repelled"].append(self.parse_event_action(text[len("event_on_repelled "):]))
            elif text.startswith("event_pause_while_docked "):
                event_config["pause_while_docked"] = text.split(None, 1)[1].lower() in {"true", "yes", "1"}
            elif text.startswith("event_repeatable "):
                event_config["repeatable"] = text.split(None, 1)[1].lower() in {"true", "yes", "1"}
            elif text.startswith("event_max_triggers "):
                event_config["max_triggers"] = int(text.split(None, 1)[1])
            elif text.startswith("event_cooldown "):
                event_config["cooldown_seconds"] = float(text.split(None, 1)[1])
            elif text.startswith("event_spawn_fleet "):
                quoted_matches = list(re.finditer(r'"([^"\n]*)"', text))
                quoted = [match.group(1) for match in quoted_matches]
                trailing_text = text[quoted_matches[1].end():].strip() if len(quoted_matches) >= 2 else ""
                trailing = shlex.split(trailing_text)
                if len(quoted) < 2 or len(trailing) < 5:
                    raise ValueError(f"event_spawn_fleet requires name, commander, min, max, hard max, strength ratio and spawn distance in {self.path.name}")
                parsed_action = self.parse_event_action(
                    shlex.join(["spawn_fleet", quoted[0], quoted[1], *trailing])
                )
                event_config["spawn_fleet"] = parsed_action
            elif text.startswith("event_faction "):
                event_config["faction"] = self.quoted(text)
            elif text.startswith("event_attitude "):
                event_config["attitude"] = self.quoted(text).lower()
            elif text.startswith("event_ship_types "):
                event_config["ship_types"] = re.findall(r'"([^"\n]*)"', text)
            elif text.startswith("event_ship_name "):
                event_config["ship_names"].append(self.quoted(text))
            elif text.startswith("event_announcement "):
                event_config["announcement"] = self.quoted(text)
                trailing = text.rsplit('"', 1)[-1].split()
                if trailing:
                    event_config["announcement_seconds"] = float(trailing[0])
            elif text.startswith("event_journal_entry "):
                event_config["journal_entry"] = self.quoted(text)
            elif text.startswith("event_complete_flag "):
                event_config["complete_flag"] = self.quoted(text)
            elif text.startswith("event_complete_text "):
                event_config["complete_text"] = self.quoted(text)
            elif text.startswith("event_repelled_text "):
                event_config["repelled_text"] = self.quoted(text)
            elif text.startswith("offer_expression "):
                offer_expression = self.quoted(text)
            elif text.startswith("fail_expression "):
                fail_expression = self.quoted(text)
            elif text.startswith("start_expression "):
                start_expression = self.quoted(text)
            elif text.startswith(("start_on ", "start_event ")):
                values = shlex.split(text.partition(" ")[2])
                start_events.extend(
                    self.normalise_event_name(value)
                    for token in values for value in token.split(",") if value.strip()
                )
            elif text.startswith("complete_expression "):
                complete_expression = self.quoted(text)
            elif text.startswith("show_expression "):
                show_expression = self.quoted(text)
            elif text.startswith("display_expression "):
                display_expression = self.quoted(text)
            elif text.startswith("accept_expression "):
                accept_expression = self.quoted(text)
            elif text.startswith("offer_at "):
                offer_at = self.quoted(text).lower()
            elif text.startswith("ambient "):
                ambient = text.split(None, 1)[1].lower() in {"true", "yes", "1"}
            elif text == "repeat":
                repeatable = True
            elif text.startswith(("repeatable ", "repeat ")):
                repeatable = text.split(None, 1)[1].lower() in {"true", "yes", "1"}
            elif text.startswith("cooldown "):
                cooldown_seconds = max(0.0, float(text.split(None, 1)[1]))
            elif text.startswith("max_triggers "):
                max_triggers = max(0, int(text.split(None, 1)[1]))
            elif text.startswith("deadline_days "):
                deadline_seconds = max(0.0, float(text.split(None, 1)[1]) * float(VOYAGE_CALENDAR["SIMULATION_SECONDS_PER_GAME_DAY"]))
            elif text.startswith("deadline_hours "):
                deadline_seconds = max(0.0, float(text.split(None, 1)[1]) * 3600.0)
            elif text.startswith("deadline_minutes "):
                deadline_seconds = max(0.0, float(text.split(None, 1)[1]) * 60.0)
            elif text.startswith("deadline "):
                deadline_seconds = max(0.0, float(text.split(None, 1)[1]))
            elif text.startswith("priority "):
                priority = int(text.split(None, 1)[1])
            elif text.startswith("kind "):
                mission_kind = self.quoted(text).lower()
            elif text.startswith("name "):
                name = self.quoted(text)
            elif text.startswith("description "):
                description = self.quoted(text)
            elif text.startswith("source "):
                source = self.quoted(text)
            elif text.startswith("destination "):
                destination = self.quoted(text)
            elif text.startswith("reward "):
                reward = int(text.split(None, 1)[1])
            elif text.startswith("category "):
                category = self.quoted(text).lower()
            elif text.startswith("lead "):
                lead = self.quoted(text)
            elif text.startswith("waypoint "):
                values = re.findall(r'"([^"\n]*)"', text)
                if len(values) < 2:
                    raise ValueError(f"Waypoint must contain a port and objective in {self.path.name}: {text}")
                waypoints.append(MissionWaypoint(values[0], values[1]))
            elif text.startswith("stopover "):
                waypoints.append(MissionWaypoint(self.quoted(text), "Make the required stopover"))
            elif text == "landing":
                directives["landing_required"] = True
            elif text in {"minor", "invisible", "non-blocking", "job"}:
                directives[text.replace("-", "_")] = True
            elif text.startswith("passengers "):
                directives["passengers"] = max(0, int(text.split(None, 1)[1]))
            elif text.startswith("support_ship "):
                values = self.quoted_values(text)
                if len(values) < 2:
                    raise ValueError(f"support_ship requires a ship name and class in {self.path.name}")
                self.require_ship_class(values[1])
                directives.setdefault("support_roster", []).append((values[0], values[1]))
                self.read_ship_attributes(text, values[0], ship_attributes)
            elif text.startswith("speaker "):
                parts = text.split(None, 2)
                if len(parts) == 3 and (parts[1] in {"offer", "accept", "visit", "complete", "fail"} or parts[1].startswith("waypoint_")):
                    section_speakers[parts[1]] = self.quoted(text)
                else:
                    speaker = self.quoted(text)
            elif text.startswith("objective "):
                parts = shlex.split(text)
                objective_type = parts[1].lower() if len(parts) > 1 else "port"
                if len(parts) > 2:
                    try:
                        objective_count = int(parts[2])
                    except ValueError:
                        objective_target = parts[2]
            elif text.startswith("battlefield "):
                quoted_values = re.findall(r'"([^"]*)"', text)
                battlefield = quoted_values[0] if quoted_values else ""
                coordinate_text = text.rsplit('"', 1)[-1].strip()
                coordinates = coordinate_text.split()
                if len(coordinates) >= 2:
                    battlefield_x = float(coordinates[0])
                    battlefield_y = float(coordinates[1])
            elif text.startswith("enemy_faction "):
                enemy_faction = self.quoted(text)
            elif text.startswith("enemy "):
                values = self.quoted_values(text)
                if not values:
                    raise ValueError(f"enemy requires a ship name in {self.path.name}")
                enemy_names.append(values[0])
                if len(values) > 1:
                    self.require_ship_class(values[1])
                    enemy_classes[values[0]] = values[1]
                self.read_ship_attributes(text, values[0], ship_attributes)
            elif text.startswith("illustration "):
                illustration = self.quoted(text)
            elif text in {"to offer", "to fail", "to start", "to complete", "to show", "to display", "to accept"}:
                condition_lines = []
                while self.index < len(self.lines) and self.lines[self.index][0] > 4:
                    condition_lines.append(self.lines[self.index])
                    self.index += 1
                from .mission_expression import legacy_condition_to_expression
                converted = legacy_condition_to_expression(condition_lines)
                target = {"to offer": "offer_expression", "to fail": "fail_expression", "to start": "start_expression", "to complete": "complete_expression", "to show": "show_expression", "to display": "display_expression", "to accept": "accept_expression"}[text]
                existing = {
                    "offer_expression": offer_expression,
                    "fail_expression": fail_expression,
                    "start_expression": start_expression,
                    "complete_expression": complete_expression,
                    "show_expression": show_expression,
                    "display_expression": display_expression,
                    "accept_expression": accept_expression,
                }[target]
                locals_value = f"({existing}) and ({converted})" if existing and converted else existing or converted
                if target == "offer_expression":
                    offer_expression = locals_value
                    if not any(condition.strip().lower() == "or" for _, condition in condition_lines):
                        for _, condition in condition_lines:
                            if condition.startswith("has ") and self.quoted(condition).lower().endswith(": done"):
                                requirements.append(self.quoted(condition))
                elif target == "fail_expression":
                    fail_expression = locals_value
                elif target == "start_expression":
                    start_expression = locals_value
                elif target == "show_expression":
                    show_expression = locals_value
                elif target == "display_expression":
                    display_expression = locals_value
                elif target == "accept_expression":
                    accept_expression = locals_value
                else:
                    complete_expression = locals_value
            elif text.startswith("on "):
                event = self.normalise_event_name(text[3:])
                body = []
                while self.index < len(self.lines) and self.lines[self.index][0] > 4:
                    body.append(self.lines[self.index])
                    self.index += 1
                sections[event] = self.parse_nodes(body)
        if offer_expression and not sections.get("offer"):
            raise ValueError(f"Mission offer condition has no on offer dialogue in {self.path.name}")
        if start_expression and not start_events and not sections.get("accept"):
            raise ValueError(f"Mission start condition has no on accept dialogue in {self.path.name}")
        from .mission_expression import MissionExpression
        script_reward_mode = any(self.nodes_contain_reward(nodes) for nodes in sections.values())
        for condition_expression in (offer_expression, fail_expression, start_expression, complete_expression, show_expression, display_expression, accept_expression):
            if condition_expression:
                try:
                    MissionExpression(condition_expression)
                except ValueError as error:
                    raise ValueError(f"Invalid mission condition in {self.path.name}: {error}") from error
        return Mission(
            mission_id=mission_id,
            title=title,
            name=name,
            description=description,
            source=source,
            destination=destination,
            reward=reward,
            requires_done=requirements,
            objective_type=objective_type,
            objective_count=objective_count,
            battlefield=battlefield,
            battlefield_x=battlefield_x,
            battlefield_y=battlefield_y,
            enemy_names=enemy_names,
            speaker=speaker,
            section_speakers=section_speakers,
            sections=sections,
            path=self.path,
            category="event" if event_expression else category,
            lead=lead,
            waypoints=waypoints,
            event_expression=event_expression,
            event_config=event_config,
            offer_expression=offer_expression,
            fail_expression=fail_expression,
            start_expression=start_expression,
            start_events=list(dict.fromkeys(start_events)),
            complete_expression=complete_expression,
            show_expression=show_expression,
            display_expression=display_expression,
            accept_expression=accept_expression,
            offer_at=offer_at,
            ambient=ambient or category == "ambient" or mission_kind == "ambient",
            repeatable=repeatable,
            cooldown_seconds=cooldown_seconds,
            max_triggers=max_triggers,
            deadline_seconds=deadline_seconds,
            priority=priority,
            mission_kind=mission_kind,
            directives=directives,
            objective_target=objective_target,
            script_reward_mode=script_reward_mode,
            enemy_faction=enemy_faction,
            enemy_classes=enemy_classes,
            ship_attributes=ship_attributes,
            illustration=illustration,
        )

    @staticmethod
    def quoted_values(text):
        return re.findall(r'"([^"\n]*)"', text)

    def read_ship_attributes(self, text, ship_name, ship_attributes):
        """Any words after the quoted name and class say what the ship is like."""
        words = text.rpartition('"')[2].split()
        if not words:
            return
        try:
            ship_attributes[ship_name] = parse_attributes(words, (DEFAULT_CONDUCT,))
        except ValueError as error:
            raise ValueError(f"{ship_name}: {error} in {self.path.name}") from error

    def require_ship_class(self, ship_class):
        if ship_class not in SHIP_CLASS_ORDER:
            raise ValueError(f"Unknown ship class {ship_class!r} in {self.path.name}")

    @staticmethod
    def nodes_contain_reward(nodes):
        for node in nodes:
            if isinstance(node, CommandNode) and node.command == "reward":
                return True
            if isinstance(node, LabelNode) and MissionParser.nodes_contain_reward(node.children):
                return True
            if isinstance(node, ChoiceNode):
                if any(MissionParser.nodes_contain_reward(option.actions) for option in node.options):
                    return True
        return False

    @staticmethod
    def normalise_event_name(value):
        name = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
        while name.startswith("on_"):
            name = name[3:]
        aliases = {
            "port_landing": "landing", "landed": "landing", "port_entered": "landing",
            "player_disabled": "disabled", "ship_disabled": "disabled", "vessel_disabled": "disabled",
            "boarding_start": "boarding", "board_ship": "boarding",
            "ship_destroyed": "destroyed", "vessel_destroyed": "destroyed",
            "ship_sunk": "destroyed", "vessel_sunk": "destroyed", "destroying_ship": "destroyed",
            "combat_rating": "combat_rating_changed", "rating_changed": "combat_rating_changed",
            "ship_captured": "boarding_captured", "captured_ship": "boarding_captured",
        }
        return aliases.get(name, name)

    @staticmethod
    def parse_event_action(text):
        parts = shlex.split(text)
        if not parts:
            raise ValueError("Event action cannot be empty")
        kind = parts[0].lower()
        args = parts[1:]

        def amount(index):
            try:
                value = float(args[index])
            except (IndexError, ValueError):
                raise ValueError(f"Event action '{kind}' requires a numeric amount")
            return int(value) if value.is_integer() else value

        def required(index):
            if index >= len(args):
                raise ValueError(f"Event action '{kind}' is missing an argument")
            return args[index]

        if kind == "spawn_fleet":
            if len(args) < 7:
                raise ValueError("spawn_fleet requires name, commander, minimum, maximum, hard maximum, strength ratio and spawn distance")
            options = {}
            ship_types = []
            attributes = []
            for value in args[7:]:
                if "=" in value:
                    key, option_value = value.split("=", 1)
                    options[key.strip().lower()] = option_value.strip()
                elif value in SHIP_ATTRIBUTES:
                    attributes.append(value)
                elif value:
                    ship_types.append(value)
            action = {
                "type": kind,
                "name": required(0),
                "commander": required(1),
                "minimum_ships": int(args[2]),
                "maximum_ships": int(args[3]),
                "hard_maximum_ships": int(args[4]),
                "strength_ratio": float(args[5]),
                "spawn_distance": float(args[6]),
                "ship_types": ship_types or list(MISSION_SUPPORT_CONFIG["event_default_ship_types"]),
            }
            action["attitude"] = options.get("attitude", "").lower()
            action["attributes"] = parse_attributes(attributes, (DEFAULT_CONDUCT,)) if attributes else []
            action["target"] = options.get("target", "")
            action["bounty"] = float(options.get("bounty", 0))
            action["temporary"] = float(options.get("temporary", options.get("escort", 0)))
            action["faction"] = options.get("faction", "")
            numeric_values = (
                action["minimum_ships"], action["maximum_ships"], action["hard_maximum_ships"],
                action["strength_ratio"], action["spawn_distance"], action["bounty"], action["temporary"],
            )
            if not all(math.isfinite(float(value)) for value in numeric_values):
                raise ValueError("spawn_fleet values must be finite numbers")
            if action["attitude"] and action["attitude"] not in {"hostile", "friendly", "neutral"}:
                raise ValueError("spawn_fleet attitude must be hostile, friendly or neutral")
            unknown = set(options).difference({"attitude", "target", "bounty", "temporary", "escort", "faction"})
            if unknown:
                raise ValueError(f"spawn_fleet does not understand {', '.join(sorted(unknown))}")
            return action
        if kind in {"toast", "journal"}:
            action = {"type": kind, "text": required(0)}
            if kind == "toast" and len(args) > 1:
                action["seconds"] = float(args[1])
            return action
        if kind in {"give_gold", "set_gold", "crew_morale", "add_crew"}:
            return {"type": kind, "amount": amount(0)}
        if kind == "set_flag":
            value = required(1) if len(args) > 1 else "true"
            lowered = value.lower()
            if lowered in {"true", "false"}:
                parsed = lowered == "true"
            else:
                try:
                    parsed_number = float(value)
                    parsed = int(parsed_number) if parsed_number.is_integer() else parsed_number
                except ValueError:
                    parsed = value
            return {"type": kind, "key": required(0), "value": parsed}
        if kind == "add_flag":
            return {"type": kind, "key": required(0), "amount": amount(1)}
        if kind in {"remove_flag", "clear_flag"}:
            return {"type": "remove_flag", "key": required(0)}
        if kind == "adjust_relation":
            action = {"type": kind, "faction": required(0), "amount": amount(1)}
            if len(args) > 2:
                action["reason"] = " ".join(args[2:])
            return action
        if kind == "set_mission_state":
            return {"type": kind, "mission": required(0), "state": required(1)}
        if kind == "schedule_event":
            action = {"type": kind, "event": required(0)}
            if len(args) == 2:
                action["delay"] = {"minimum": float(args[1]), "maximum": float(args[1])}
            elif len(args) >= 3:
                action["delay"] = {"minimum": float(args[1]), "maximum": float(args[2])}
            if len(args) >= 4:
                action["force"] = args[3].lower() in {"true", "yes", "1"}
            return action
        if kind in {"enable_event", "disable_event", "retreat_fleet"}:
            return {"type": kind, "event": required(0)}
        if kind in {"add_cargo", "remove_cargo"}:
            return {"type": kind, "good": required(0), "amount": amount(1)}
        if kind == "repair_ship":
            return {"type": kind, "amount": amount(0)}
        if kind == "grant_item":
            return {"type": kind, "item": required(0), "description": " ".join(args[1:])}
        if kind == "grant_upgrade":
            upgrade = required(0)
            if upgrade not in {"cannons", "hull", "rigging", "rudder"}:
                raise ValueError(f"Unknown ship upgrade '{upgrade}'")
            return {"type": kind, "upgrade": upgrade, "amount": amount(1) if len(args) > 1 else 1}
        if kind == "set_bounty":
            return {"type": kind, "amount": amount(0)}
        if kind in {"create_entity", "spawn_entity"}:
            entity_kind = required(0).lower()
            entity_id = required(1)
            try:
                properties = json.loads(required(2))
            except (json.JSONDecodeError, IndexError) as error:
                raise ValueError(f"{kind} requires a JSON properties object") from error
            if not isinstance(properties, dict):
                raise ValueError(f"{kind} properties must be a JSON object")
            return {"type": "create_entity", "entity_kind": entity_kind, "entity_id": entity_id, "properties": properties}
        if kind in {"modify_entity", "set_entity_property"}:
            entity_kind = required(0).lower()
            entity_id = required(1)
            property_name = required(2)
            try:
                value = json.loads(required(3))
            except json.JSONDecodeError:
                value = required(3)
            return {"type": "modify_entity", "entity_kind": entity_kind, "entity_id": entity_id, "property": property_name, "value": value}
        if kind in {"delete_entity", "remove_entity"}:
            return {"type": "delete_entity", "entity_kind": required(0).lower(), "entity_id": required(1)}
        if kind == "move_entity":
            return {"type": kind, "entity_kind": required(0).lower(), "entity_id": required(1), "x": float(required(2)), "y": float(required(3))}
        if kind in {"add_port_service", "remove_port_service"}:
            return {"type": kind, "port": required(0), "service": required(1)}
        if kind in {"add_shipyard_ship", "remove_shipyard_ship"}:
            return {"type": kind, "shipyard": required(0), "ship_class": required(1)}
        if kind == "traffic_share":
            role, faction, weight = required(0), required(1), amount(2)
            if role not in TRAFFIC_ROLES or faction not in FACTION_NAMES or weight < 0:
                raise ValueError(f"traffic_share needs a traffic role, a faction and a weight of zero or more, not {text!r}")
            return {"type": kind, "role": role, "faction": faction, "weight": weight}
        if kind in {"set_variable", "add_variable", "remove_variable"}:
            scope = "world"
            scoped_form = args and args[0].lower() in {"world", "mission", "faction", "port"}
            if scoped_form and (kind == "remove_variable" and len(args) >= 2 or kind != "remove_variable" and len(args) >= 3):
                scope = required(0).lower()
                key = required(1)
                raw_value = required(2) if kind != "remove_variable" else None
            else:
                key = required(0)
                raw_value = required(1) if kind != "remove_variable" else None
            if kind == "remove_variable":
                value = None
            else:
                try:
                    value = json.loads(raw_value)
                except (json.JSONDecodeError, TypeError):
                    value = raw_value
            return {"type": kind, "scope": scope, "key": key, "value": value}
        if kind == "schedule_action":
            if len(args) < 3:
                raise ValueError("schedule_action requires a delay, command and command arguments")
            return {"type": kind, "delay": float(args[0]), "command": args[1], "payload": shlex.join(args[2:])}
        if kind == "emit_event":
            return {"type": kind, "event": required(0), "payload": json.loads(required(1)) if len(args) > 1 else {}}
        if kind == "reveal_island":
            return {"type": kind, "name": required(0)}
        if kind == "reveal_wreck":
            return {"type": kind, "name": required(0)}
        if kind == "spawn_island":
            return {
                "type": kind,
                "name": required(0),
                "offset_x": float(args[1]) if len(args) > 1 else 1800.0,
                "offset_y": float(args[2]) if len(args) > 2 else 900.0,
                "radius": float(args[3]) if len(args) > 3 else 360.0,
            }
        if kind == "set_port_faction":
            return {"type": kind, "port": required(0), "faction": required(1)}
        if kind == "set_wind":
            if len(args) < 2:
                raise ValueError("Event action 'set_wind' requires angle and strength")
            return {
                "type": kind,
                "angle": float(args[0]),
                "strength": float(args[1]),
                "duration": float(args[2]) if len(args) > 2 else 240.0,
            }
        if kind == "set_sea_state":
            return {"type": kind, "state": required(0), "duration": float(args[1]) if len(args) > 1 else 240.0}
        raise ValueError(f"Unknown event action '{kind}'")

    def parse_nodes(self, lines):
        self.node_lines = lines
        self.node_index = 0
        if not lines:
            return []
        base_indent = min(indent for indent, _ in lines)
        return self.parse_sequence(base_indent)

    def parse_sequence(self, base_indent):
        nodes = []
        while self.node_index < len(self.node_lines):
            indent, text = self.node_lines[self.node_index]
            if indent < base_indent:
                break
            if indent > base_indent:
                self.node_index += 1
                continue
            self.node_index += 1
            if text == "conversation":
                nodes.extend(self.parse_sequence(indent + 4))
            elif text == "choice":
                nodes.append(self.parse_choice(indent))
            elif text.startswith("label "):
                label_name = text.split(None, 1)[1].strip()
                nodes.append(LabelNode(label_name, self.parse_sequence(indent + 4)))
            elif text.startswith("goto "):
                nodes.append(GotoNode(text.split(None, 1)[1].strip()))
            elif text.startswith("branch "):
                label = text.split(None, 1)[1].strip()
                condition_lines = []
                while self.node_index < len(self.node_lines) and self.node_lines[self.node_index][0] > indent:
                    condition_lines.append(self.node_lines[self.node_index])
                    self.node_index += 1
                from .mission_expression import MissionExpression, legacy_condition_to_expression
                expression = legacy_condition_to_expression(condition_lines)
                if not expression:
                    raise ValueError(f"Branch '{label}' requires a condition")
                MissionExpression(expression)
                nodes.append(BranchNode(label, expression))
            elif text == "action":
                nodes.extend(self.parse_sequence(indent + 4))
            elif text.startswith("`") and text.endswith("`"):
                nodes.append(TextNode(text[1:-1]))
            elif text in {
                "accept", "decline", "defer", "close", "launch", "depart", "flee",
                "day_jobs", "shipyard", "curiosities",
            }:
                nodes.append(CommandNode(text))
            elif text.startswith("mission_offer "):
                nodes.append(CommandNode("mission_offer", self.quoted(text)))
            elif text.startswith("log "):
                nodes.append(self.parse_log(text))
            elif text.startswith("reward "):
                payload = text.partition(" ")[2].strip()
                try:
                    amount = int(payload)
                except ValueError as error:
                    raise ValueError(f"Mission reward must be a whole number: {text}") from error
                if amount < 0:
                    raise ValueError(f"Mission reward cannot be negative: {text}")
                nodes.append(CommandNode("reward", str(amount)))
            elif text.startswith(("purchase_unique ", "inspect_scam ", "learn_secret ")):
                command, _, payload = text.partition(" ")
                nodes.append(CommandNode(command, self.quoted(payload)))
            elif text.startswith("set "):
                payload = text.partition(" ")[2].strip()
                values = shlex.split(payload)
                if len(values) == 2 and values[1] in {"++", "--"}:
                    nodes.append(CommandNode("increment_flag", f"{values[0]} {1 if values[1] == '++' else -1}"))
                else:
                    nodes.append(CommandNode("set_flag", payload))
            elif text.startswith("clear "):
                nodes.append(CommandNode("clear_flag", text.partition(" ")[2].strip()))
            elif text.startswith(("set_salary ", "adjust_salary ")):
                command, _, payload = text.partition(" ")
                nodes.append(CommandNode(command, payload.strip()))
            elif text.startswith((
                "set_flag ", "clear_flag ", "give_gold ", "set_gold ", "add_flag ",
                "remove_flag ", "adjust_relation ", "schedule_event ", "set_mission_state ",
                "enable_event ", "disable_event ", "retreat_fleet ", "reveal_island ",
                "reveal_wreck ", "spawn_island ", "set_port_faction ", "set_wind ",
                "set_sea_state ", "spawn_fleet ", "add_cargo ", "remove_cargo ",
                "repair_ship ", "grant_item ", "grant_upgrade ", "set_bounty ",
                "create_entity ", "spawn_entity ", "modify_entity ", "set_entity_property ",
                "delete_entity ", "remove_entity ", "move_entity ", "add_port_service ",
                "remove_port_service ", "add_shipyard_ship ", "remove_shipyard_ship ",
                "set_variable ", "add_variable ", "remove_variable ", "schedule_action ",
                "emit_event ", "traffic_share ", "crew_morale ", "add_crew ",
            )):
                command, _, payload = text.partition(" ")
                payload = payload.strip()
                self.parse_event_action(f"{command} {payload}".strip())
                nodes.append(CommandNode(command, payload))
            else:
                raise ValueError(f"Unknown dialogue instruction in {self.path.name}: {text[:80]}")
        return nodes

    def parse_log(self, text):
        person = re.match(r'log "People" "([^"]+)" (".*")$', text)
        if person:
            return CommandNode("log_person", f"{person.group(1)}\n{self.quoted(person.group(2))}")
        return CommandNode("log", self.quoted(text))

    def parse_choice(self, choice_indent):
        options = []
        option_indent = choice_indent + 4
        while self.node_index < len(self.node_lines):
            indent, text = self.node_lines[self.node_index]
            if indent <= choice_indent:
                break
            if indent != option_indent:
                self.node_index += 1
                continue
            if not (text.startswith("`") and text.endswith("`")):
                self.node_index += 1
                continue
            self.node_index += 1
            actions = self.parse_sequence(option_indent + 4)
            options.append(OptionNode(text[1:-1], actions))
        return ChoiceNode(options)


def load_missions(directory):
    missions = [MissionParser(path).parse() for path in sorted(Path(directory).rglob("*.mission"))]
    used_ids = set()
    for mission in missions:
        base_id = mission.mission_id
        if base_id in used_ids:
            prefix = mission.path.stem.split("_", 1)[0]
            suffix = prefix if prefix.isdigit() else mission.path.stem
            candidate = f"{base_id}_{suffix}"
            serial = 2
            while candidate in used_ids:
                candidate = f"{base_id}_{suffix}_{serial}"
                serial += 1
            mission.mission_id = candidate
        used_ids.add(mission.mission_id)
    return missions
