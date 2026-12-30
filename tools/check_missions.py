"""Check every world's missions for mistakes that would strand a player.

Run from the project root:  python tools/check_missions.py [world_id ...]
"""
import re
import shlex
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tidebound import world_data  # noqa: E402

ANY_PORT = {"", "any port", "any harbour", "any harbor", "*"}
FLAGS_SET_BY_ENGINE = {"tutorial_oars_practised", "tutorial_combat_practised", "tutorial_sails_practised"}
FLAG_READERS = re.compile(r"\b(?:has_flag|flag)\(\s*(['\"])(.+?)\1\s*\)")
MISSION_READERS = re.compile(r"\b(?:has_mission|since_mission|mission)\(\s*(?:'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\")\s*\)")
FLAG_WRITERS = {"set", "set_flag", "add_flag", "increment_flag"}


class MissionChecker:
    def __init__(self, world_id):
        world_data.activate_world(world_id)
        from tidebound import mission_system
        self.nodes = mission_system
        self.world_id = world_id
        self.problems = []
        self.missions = mission_system.load_missions(world_data.ACTIVE_WORLD_MISSIONS_DIRECTORY)
        self.ports = {
            row[0]
            for table in (world_data.STARTING_PORT_DATA, world_data.REGIONAL_PORT_DATA, world_data.FACTION_PORT_DATA)
            for row in table
        }
        self.mission_names = {name for mission in self.missions for name in (mission.mission_id, mission.title, mission.name)}
        self.flags_written = set(FLAGS_SET_BY_ENGINE)
        self.flags_read = []

    def report(self, mission, message):
        self.problems.append(f"{mission.path.relative_to(PROJECT_ROOT)}: {message}")

    def run(self):
        for mission in self.missions:
            self.check_route(mission)
            self.check_expressions(mission)
            self.check_objective(mission)
            for section, nodes in mission.sections.items():
                self.check_section(mission, section, nodes)
        for mission, flag in self.flags_read:
            if flag not in self.flags_written:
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

    def check_objective(self, mission):
        if mission.objective_type == "kills" and len(mission.enemy_names) != mission.objective_count:
            self.report(mission, f"asks for {mission.objective_count} kills but names {len(mission.enemy_names)} ships")
        if mission.objective_type == "kills" and mission.battlefield_x is None:
            self.report(mission, "is a battle without a battlefield and its coordinates")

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
        self.flags_read.extend((mission, match[1]) for match in FLAG_READERS.findall(expression))
        for single, double in MISSION_READERS.findall(expression):
            title = (single or double).replace("\\'", "'")
            if title not in self.mission_names:
                self.report(mission, f"refers to unknown mission '{title}'")

    def check_section(self, mission, section, nodes):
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
            elif isinstance(node, kinds.CommandNode) and node.command in FLAG_WRITERS:
                self.flags_written.add(shlex.split(node.value)[0])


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
