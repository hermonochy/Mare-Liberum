from __future__ import annotations

import argparse
from pathlib import Path

from tidebound.world_editor.app import run_editor


parser = argparse.ArgumentParser(prog="Mare Liberum World Editor")
parser.add_argument("world", nargs="?", help="Path to a world directory or world.mare file")
arguments = parser.parse_args()
run_editor(Path(arguments.world) if arguments.world else None)
