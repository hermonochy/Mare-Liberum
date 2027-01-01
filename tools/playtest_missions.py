"""Play every reachable mission in a world without a window, making random choices.

Travel and combat are skipped; dialogue, rewards and world changes are real. Up to --at-once missions are in hand together.

Run from the project root:  python tools/playtest_missions.py [world_id] [--seed N] [--at-once N] [--transcript FILE]
"""
import argparse
import os
import random
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
SCRATCH = tempfile.mkdtemp(prefix="mare-playtest-")
os.environ["XDG_DATA_HOME"] = SCRATCH
os.environ["XDG_CONFIG_HOME"] = SCRATCH

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tidebound import Game, world_data  # noqa: E402

STEP_LIMIT = 4000
REFUSALS = {"defer", "decline", "close"}
PRACTICE_FLAGS = ("tutorial_oars_practised", "tutorial_combat_practised", "tutorial_sails_practised")


class Playtest:
    def __init__(self, world_id, seed, at_once):
        self.random = random.Random(seed)
        self.at_once = at_once
        self.most_at_once = 0
        self.transcript = []
        self.game = Game()
        record = next(item for item in world_data.discover_worlds() if item["id"] == world_id)
        self.game.world_selection_action = "new"
        self.game.select_world_for_menu(record)
        if self.game._startup_error:
            raise self.game._startup_error

    def run(self):
        game = self.game
        self.talk(prefer_accept=True)
        self.finish_lessons()
        stalled = 0
        while stalled < 8:
            progressed = self.play_next()
            stalled = 0 if progressed else stalled + 1
            game.world_time += 600.0
            game.completed_day_jobs += 5
        return [mission for mission in game.missions
                if mission.category in {"main", "side"}
                and game.mission_state(mission) == "available"
                and game.ambient_mission_states.get(mission.mission_id, {}).get("status") != "completed"]

    def finish_lessons(self):
        game = self.game
        for _ in range(60):
            if game.intro_mission_completed():
                return
            if game.active_missions():
                self.sail_on()
            elif game.docked_port:
                self.wait()
                if not game.active_missions():
                    game.undock()
                    self.talk()
                    self.wait()
            else:
                self.visit(game.last_docked_port)
            self.wait()
        raise RuntimeError("The opening lessons did not finish")

    def play_next(self):
        """Collect a few missions from different harbours, and then see to all of them."""
        game = self.game
        for port_name in self.ports_worth_visiting():
            if len(game.active_missions()) >= self.random.randint(1, self.at_once):
                break
            self.visit(port_name)
            self.start_mission_here()
        if not game.active_missions():
            game.docked_port = None
            game.ship_vx = 30.0
            self.wait()
        self.most_at_once = max(self.most_at_once, len(game.active_missions()))
        if not game.active_missions():
            return False
        self.sail_on()
        return True

    def ports_worth_visiting(self):
        game = self.game
        sources = [mission.source for mission in game.missions
                   if mission.category in {"main", "side"} and mission.source in game.ports_by_name
                   and game.mission_state(mission) == "available" and game.prerequisites_met(mission)]
        return list(dict.fromkeys(sources)) or list(game.ports_by_name)

    def start_mission_here(self):
        game = self.game
        before = len(game.active_missions())
        for _ in range(5):
            if len(game.active_missions()) == before:
                self.wait()
        if len(game.active_missions()) == before:
            offers = game.available_missions_at_port()
            if offers:
                game.start_conversation(offers[0], "offer")
                self.talk(prefer_accept=True)
        taken = len(game.active_missions()) - before
        if taken > 1:
            raise RuntimeError(f"{taken} missions began in one visit to {game.docked_port}")

    def sail_on(self):
        """Carry on until nothing is in hand."""
        game = self.game
        for _ in range(16 * self.at_once):
            missions = game.active_missions()
            if not missions:
                return
            if game.docked_port:
                game.undock()
                self.talk()
            for flag in PRACTICE_FLAGS if game.lesson_in_hand() else ():
                game.set_world_flag(flag, True)
            mission = self.random.choice(missions)
            progress = game.mission_progress(mission)
            if progress is None:
                continue
            self.do_tasks(mission, progress)
            if game.mission_progress(mission) is None:
                continue
            stops = [stop.port for stop in mission.waypoints[progress.waypoint_index:]] + [mission.destination]
            if stops[0]:
                self.visit(stops[0])
            else:
                self.wait()
        raise RuntimeError(f"Could not finish {', '.join(mission.title for mission in game.active_missions())}")

    def do_tasks(self, mission, progress):
        """Beat whoever has to be beaten, and take everything else as done."""
        game = self.game
        for pirate in [ship for ship in game.pirates if ship.objective_target and ship.mission_id == mission.mission_id and not ship.dead]:
            pirate.hull, pirate.dead = 0, True
            game.register_pirate_beaten(pirate, by_player=True)
        if progress.waypoint_index >= len(mission.waypoints):
            for index, objective in enumerate(mission.objectives):
                if not progress.done[index] and objective.kind != "race":
                    game.finish_objective(mission, progress, index)
            game.check_objectives(mission)
        self.talk()

    def visit(self, port_name):
        game = self.game
        port = game.ports_by_name[port_name]
        game.docked_port = None
        game.ship_x, game.ship_y = port.x, port.y
        if not game.dock(port):
            raise RuntimeError(f"Could not dock at {port_name}")
        self.talk()

    def wait(self):
        game = self.game
        game.mission_result_open = False
        game.update_ambient_missions(60.0)
        self.talk(prefer_accept=True)
        game.process_pending_mission_triggers()
        game.update_mission_script_conditions(0.0)
        self.talk(prefer_accept=True)

    def talk(self, prefer_accept=False):
        game = self.game
        for _ in range(STEP_LIMIT):
            if game.conversation is None:
                game.mission_result_open = game.day_job_result_open = False
                game.play_next_scene()
            conversation = game.conversation
            if conversation is None:
                return
            if hasattr(conversation.current, "prompt"):
                conversation.type_text("Tess Marlow")
                conversation.give_answer()
            elif hasattr(conversation.current, "options"):
                conversation.selected = self.pick(conversation, prefer_accept)
                self.transcript.append(f"    > {conversation.current.options[conversation.selected].text}")
                conversation.choose()
            else:
                if hasattr(conversation.current, "text"):
                    title = conversation.mission.title if conversation.mission else game.dialogue_speaker
                    self.transcript.append(f"[{title} / {conversation.section_name}] {conversation.current.text}")
                conversation.advance()
        raise RuntimeError("A conversation did not end")

    def pick(self, conversation, prefer_accept):
        indexes = list(range(len(conversation.current.options)))
        if prefer_accept and conversation.section_name == "offer":
            willing = [index for index in indexes if not self.refuses(conversation, index)]
            indexes = willing or indexes
        return self.random.choice(indexes)

    @staticmethod
    def refuses(conversation, index):
        position = conversation.labels[conversation.current.options[index].actions[0].label]
        node = conversation.nodes[position]
        return getattr(node, "command", "") in REFUSALS


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("world", nargs="?", default="caribbean")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--at-once", type=int, default=3)
    parser.add_argument("--transcript", type=Path)
    arguments = parser.parse_args()
    playtest = Playtest(arguments.world, arguments.seed, max(1, arguments.at_once))
    unplayed = playtest.run()
    done = [mission for mission in playtest.game.missions if playtest.game.mission_state(mission) == "done"]
    print(f"{arguments.world}, seed {arguments.seed}: {len(done)} missions completed, {len(unplayed)} never became available, up to {playtest.most_at_once} in hand together")
    for mission in unplayed:
        print(f"  {mission.category}: {mission.title}")
    if arguments.transcript:
        arguments.transcript.write_text("\n".join(playtest.transcript), encoding="utf-8")
    return 1 if any(mission.category == "main" for mission in unplayed) else 0


if __name__ == "__main__":
    sys.exit(main())
