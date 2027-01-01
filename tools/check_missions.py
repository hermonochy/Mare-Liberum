"""Check every world's missions for mistakes that would strand a player.

Run from the project root:  python tools/check_missions.py [world_id ...]
"""
import ast
import re
import shlex
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tidebound import world_data  # noqa: E402
from tidebound.mission_events import load_mission_events  # noqa: E402
from tidebound.script_actions import PARSERS  # noqa: E402

ANY_PORT = {"", "any port", "any harbour", "any harbor", "*"}
FLAGS_SET_BY_ENGINE = {"tutorial_oars_practised", "tutorial_combat_practised", "tutorial_sails_practised"}
FLAGS_ABOUT_PLACES = ("landed_on:", "visited_port:", "port_visits:", "island_discovered:")
FLAG_READERS = re.compile(r"\b(?:has_flag|flag)\(\s*(['\"])(.+?)\1\s*\)")
EMITTERS = re.compile(r"\bemit_event\s+\"?([a-z_]+)")
PORT_MAKERS = re.compile(r"\bcreate_entity\s+port\s+\"([^\"]+)\"")
SCENE_PLAYERS = re.compile(r"\bplay_scene\s+\"?(\w+)")
MISSION_READERS = re.compile(r"\b(?:has_mission|since_mission|mission)\(\s*(?:'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\")\s*\)")
FLAG_WRITERS = {"set", "set_flag", "add_flag", "increment_flag"}
NUMBERED_SCENE = re.compile(r"(waypoint|objective)_\d+|when(\|\d+)?")


class MissionChecker:
    def __init__(self, world_id):
        world_data.activate_world(world_id)
        from tidebound import game, mission_system, mission_triggers
        self.nodes = mission_system
        self.occasions = {*mission_triggers.EVENTS, *mission_triggers.STAGES}
        self.asked_about = self.names_for_conditions(game.Game)
        self.world_id = world_id
        self.problems = []
        self.missions = mission_system.load_missions(world_data.ACTIVE_WORLD_MISSIONS_DIRECTORY)
        self.ports = {
            row[0]
            for table in (world_data.STARTING_PORT_DATA, world_data.REGIONAL_PORT_DATA, world_data.FACTION_PORT_DATA)
            for row in table
        } | {name for mission in self.missions for name in PORT_MAKERS.findall(mission.path.read_text(encoding="utf-8"))}
        self.mission_names = {name for mission in self.missions for name in (mission.mission_id, mission.title, mission.name)}
        self.flags_written = set(FLAGS_SET_BY_ENGINE)
        self.flags_read = []
        self.events_emitted = {word for mission in self.missions for word in EMITTERS.findall(mission.path.read_text(encoding="utf-8"))}
        self.scenes_played = {mission.path: set(SCENE_PLAYERS.findall(mission.path.read_text(encoding="utf-8"))) for mission in self.missions}

    @staticmethod
    def names_for_conditions(game_class):
        """Every variable and function that an expression may use."""
        from tidebound.mixins import script_expressions as expressions
        variables = {*expressions.VARIABLES, *expressions.ABOUT_THE_PORT, *expressions.ABOUT_THE_MISSION, *expressions.ABOUT_THE_EVENT,
                     "event_name", "event_combat_rating", "event_previous_combat_rating", "true", "false"}
        functions = {name.removeprefix("ask_") for name in dir(game_class) if name.startswith("ask_")}
        return variables | functions | {"var", "faction_standing"}

    def report(self, mission, message):
        self.problems.append(f"{mission.path.relative_to(PROJECT_ROOT)}: {message}")

    def run(self):
        load_mission_events(world_data.MISSION_DIR)
        for mission in self.missions:
            self.check_route(mission)
            self.check_expressions(mission)
            self.check_objectives(mission)
            self.check_ships(mission)
            for section, nodes in mission.sections.items():
                self.check_section(mission, section, nodes)
        for mission, flag in self.flags_read:
            if flag not in self.flags_written and not flag.startswith(FLAGS_ABOUT_PLACES):
                self.report(mission, f"reads flag '{flag}', which nothing sets")
        self.check_titles()
        self.check_ship_attributes()
        self.check_landfalls()
        return self.problems

    def check_ship_attributes(self):
        from tidebound.ship_attributes import parse_attributes
        for role, choices in world_data.SHIP_ATTRIBUTES.items():
            for _, words in choices:
                try:
                    parse_attributes(words)
                except ValueError as error:
                    self.problems.append(f"{self.world_id}/world.mare: SHIP_ATTRIBUTES for '{role}': {error}")

    def check_landfalls(self):
        for scene in world_data.LANDFALLS:
            commands = [*scene.get("do", ()), *(command for option in scene.get("options", ()) for command in option.get("do", ()))]
            for command in commands:
                try:
                    self.nodes.MissionParser.parse_event_action(command)
                except ValueError as error:
                    self.problems.append(f"{self.world_id}/world.mare: beach '{scene['text'][0][:40]}...': {error}")

    def check_titles(self):
        seen = {}
        for mission in self.missions:
            if mission.title in seen:
                self.report(mission, f"title '{mission.title}' is also used by {seen[mission.title].path.name}")
            seen[mission.title] = mission

    def check_route(self, mission):
        stops = [("source", mission.source), ("destination", mission.destination)]
        stops.extend(("waypoint", stop.port) for stop in mission.waypoints)
        for role, port in stops:
            if port.lower() not in ANY_PORT and port not in self.ports:
                self.report(mission, f"{role} '{port}' is not a port in this world")
        for index in range(len(mission.waypoints)):
            if f"waypoint_{index + 1}" not in mission.sections and not {"waypoint", "stopover"} & set(mission.sections):
                self.report(mission, f"waypoint {index + 1} has no dialogue")
        if mission.illustration and not self.illustration_path(mission.illustration).is_file():
            self.report(mission, f"illustration '{mission.illustration}' does not exist")

    @staticmethod
    def illustration_path(name):
        folder = PROJECT_ROOT / "assets" / "dialogue" / "illustrations"
        return next((path for path in folder.glob(f"{name}.*")), folder / name)

    def check_objectives(self, mission):
        kills = mission.objective("kills")
        if kills and len(mission.enemies) != kills.count:
            self.report(mission, f"asks for {kills.count:.0f} kills but names {len(mission.enemies)} ships")
        if kills and mission.battlefield_x is None:
            self.report(mission, "is a battle without a battlefield and its coordinates")
        known = {ship.name for ship in mission.ships} | self.ships_made_by(mission)
        for objective in mission.objectives:
            if objective.kind == "when":
                self.read_expression(mission, objective.target)
            if objective.kind == "visit_port" and objective.target not in self.ports:
                self.report(mission, f"has an objective at '{objective.target}', which is not a port in this world")
            if objective.kind == "arrive":
                for name in objective.names:
                    if name not in known:
                        self.report(mission, f"waits for '{name}' to arrive, but has no such ship")
        if mission.objective("race") and not mission.side("racer"):
            self.report(mission, "is a race with nobody in it")

    def ships_made_by(self, mission):
        made = set()

        def look(nodes):
            for node in nodes:
                if isinstance(node, self.nodes.CommandNode) and node.command in {"spawn_ship", "give_ship"}:
                    made.add(shlex.split(node.value)[0])
                look(getattr(node, "children", ()))
                for option in getattr(node, "options", ()):
                    look(option.actions)
        for nodes in mission.sections.values():
            look(nodes)
        return made

    def check_ships(self, mission):
        for ship in mission.ships:
            for stop in ship.stops:
                if "port" in stop and stop["port"] not in self.ports:
                    self.report(mission, f"sends {ship.name} to '{stop['port']}', which is not a port in this world")

    def check_expressions(self, mission):
        for name in ("offer", "fail", "start", "complete", "show", "display", "accept", "event"):
            self.read_expression(mission, getattr(mission, f"{name}_expression", ""))
        for requirement in mission.requires_done:
            title = requirement.removesuffix(": done").strip()
            if title not in self.mission_names:
                self.report(mission, f"requires unknown mission '{title}'")
        config = mission.event_config
        if config.get("complete_flag"):
            self.flags_written.add(config["complete_flag"])
        for action in [*config["actions"], *config["on_complete"], *config["on_repelled"]]:
            if action["type"] == "set_flag":
                self.flags_written.add(action["key"])

    def read_expression(self, mission, expression):
        for name in self.words_in(expression):
            if name not in self.asked_about:
                self.report(mission, f"asks about '{name}', which is neither a variable nor a function")
        self.flags_read.extend((mission, match[1]) for match in FLAG_READERS.findall(expression))
        for single, double in MISSION_READERS.findall(expression):
            title = (single or double).replace("\\'", "'")
            if title not in self.mission_names:
                self.report(mission, f"refers to unknown mission '{title}'")

    @staticmethod
    def words_in(expression):
        if not str(expression).strip():
            return set()
        return {node.id.lower() for node in ast.walk(ast.parse(expression, mode="eval")) if isinstance(node, ast.Name)}

    def check_section(self, mission, section, nodes):
        occasion = section.partition("|")[0]
        if occasion not in self.occasions | self.events_emitted | self.scenes_played[mission.path] and not NUMBERED_SCENE.fullmatch(section):
            self.report(mission, f"'on {occasion}' will never play, because nothing by that name happens")
        labels, targets = set(), []
        self.walk(mission, nodes, labels, targets)
        for target in targets:
            if target not in labels:
                self.report(mission, f"'on {section}' jumps to missing label '{target}'")

    def walk(self, mission, nodes, labels, targets):
        kinds = self.nodes
        for node, following in zip(nodes, [*nodes[1:], None]):
            if isinstance(node, kinds.LabelNode):
                if node.name in labels:
                    self.report(mission, f"label '{node.name}' is defined twice in one section")
                labels.add(node.name)
                self.walk(mission, node.children, labels, targets)
            elif isinstance(node, kinds.GotoNode):
                targets.append(node.label)
            elif isinstance(node, kinds.BranchNode):
                targets.append(node.label)
                self.read_expression(mission, node.expression)
                if isinstance(following, kinds.LabelNode) and following.name == node.label:
                    self.report(mission, f"branch '{node.label}' falls straight into its own label, so it always runs")
            elif isinstance(node, kinds.ChoiceNode):
                for option in node.options:
                    self.walk(mission, option.actions, labels, targets)
            elif isinstance(node, kinds.CommandNode):
                self.check_command(mission, node.command, node.value)


    def check_command(self, mission, command, value):
        if command in FLAG_WRITERS:
            self.flags_written.add(shlex.split(value)[0])
        elif command in PARSERS:
            action = self.nodes.MissionParser.parse_event_action(f"{command} {value}".strip())
            for stop in action.get("stops", ()):
                if "port" in stop and "<" not in stop["port"] and stop["port"] not in self.ports:
                    self.report(mission, f"{command} names '{stop['port']}', which is not a port in this world")
            if action.get("mission") and action["mission"] not in self.mission_names:
                self.report(mission, f"{command} names unknown mission '{action['mission']}'")
            if command == "play_scene" and action["scene"] not in mission.sections:
                self.report(mission, f"play_scene asks for '{action['scene']}', and there is no such scene")


def main():
    requested = sys.argv[1:] or [record["id"] for record in world_data.discover_worlds()]
    failed = False
    for world_id in requested:
        checker = MissionChecker(world_id)
        problems = checker.run()
        failed = failed or bool(problems)
        print(f"{world_id}: {len(checker.missions)} missions, {len(problems)} problems")
        for problem in problems:
            print(f"  {problem}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
