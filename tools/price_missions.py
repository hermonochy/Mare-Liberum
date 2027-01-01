"""List what every mission in a world pays, next to the going rate, and how long it allows.

Run from the project root:  python tools/price_missions.py [world_id] [--odd]

--odd shows only the ones that pay much more or less than the going rate, or that leave little time to spare.
"""
import argparse
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
SCRATCH = tempfile.mkdtemp(prefix="mare-prices-")
os.environ["XDG_DATA_HOME"] = SCRATCH
os.environ["XDG_CONFIG_HOME"] = SCRATCH

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tidebound import Game, world_data  # noqa: E402

UNPAID_CATEGORIES = {"intro", "ambient", "event"}
ODD_PAY = (0.6, 1.7)
LITTLE_TIME = 1.6


def open_world(world_id):
    game = Game()
    record = next(item for item in world_data.discover_worlds() if item["id"] == world_id)
    game.world_selection_action = "new"
    game.select_world_for_menu(record)
    if game._startup_error:
        raise game._startup_error
    return game


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("world", nargs="?", default="caribbean")
    parser.add_argument("--odd", action="store_true")
    arguments = parser.parse_args()
    game = open_world(arguments.world)
    from tidebound.contracts import fair_price, sailing_days
    print(f"{'mission':44} {'pays':>6} {'rate':>6} {'leagues':>7} {'danger':>6} {'days':>5} {'sailing':>7}")
    for mission in game.missions:
        if mission.category in UNPAID_CATEGORIES or mission.ambient:
            continue
        terms = game.mission_terms(mission)
        pays, rate = game.mission_price(mission), fair_price(terms)
        days, sailing = game.mission_days_allowed(mission), sailing_days(terms.leagues)
        odd_pay = pays and not ODD_PAY[0] <= pays / rate <= ODD_PAY[1]
        if arguments.odd and not odd_pay and not (days and days < sailing * LITTLE_TIME):
            continue
        print(f"{mission.title[:44]:44} {pays:>6,} {rate:>6,} {terms.leagues:>7.0f} {terms.danger:>6.1f} {days or '-':>5} {sailing:>7.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
