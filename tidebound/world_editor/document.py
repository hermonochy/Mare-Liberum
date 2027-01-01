"""A world.mare file: reading it, writing it safely, and undoing what was done to it."""
import json
import math
import os
import re
import shutil
import tempfile
import zlib
from pathlib import Path

from ..world_format import EXPECTED_FORMAT, EXPECTED_VERSION, REQUIRED_OBJECTS
from .renaming import rename_in_missions

PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORLDS_FOLDER = PROJECT_ROOT / "world"
UNDO_LIMIT = 200


class WorldDocumentError(Exception):
    pass


def folder_name(text):
    return re.sub(r"[^a-z0-9_-]+", "_", str(text).casefold()).strip("_-")


def refuse_constant(value):
    raise ValueError(f"{value} is not a number that a world can contain")


def parse_json(text):
    try:
        return json.loads(text, parse_constant=refuse_constant)
    except json.JSONDecodeError as error:
        raise WorldDocumentError(f"Line {error.lineno}, column {error.colno}: {error.msg}") from error
    except ValueError as error:
        raise WorldDocumentError(str(error)) from error


def format_json(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)


def unusable_number(value, path="objects"):
    """Where the first infinite or missing number is, if there is one."""
    if isinstance(value, float) and not math.isfinite(value):
        return path
    children = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
    return next(filter(None, (unusable_number(child, f"{path} / {key}") for key, child in children)), "")


class WorldDocument:
    def __init__(self, data, source_file=None, world_id=""):
        self.source_file = Path(source_file).resolve() if source_file else None
        self.world_id = world_id or (self.source_file.parent.name if self.source_file else "new_world")
        self.renames = []
        self.renames_in_missions = []
        self.undo_stack, self.redo_stack = [], []
        self.data = data
        self.require_sound_structure()
        self.dirty, self.saved = False, self.snapshot()

    @classmethod
    def load(cls, path):
        source = Path(path).expanduser()
        source = source / "world.mare" if source.is_dir() else source
        try:
            return cls(parse_json(source.read_text(encoding="utf-8")), source)
        except OSError as error:
            raise WorldDocumentError(f"{source} could not be read: {error}") from error

    @property
    def objects(self):
        return self.data["objects"]

    @property
    def world_name(self):
        return str(self.objects.get("WORLD_SETTINGS", {}).get("WORLD_NAME", self.world_id))

    @property
    def folder(self):
        return self.source_file.parent if self.source_file else None

    @property
    def missions_folder(self):
        return self.folder / "missions" if self.folder else None

    def require_sound_structure(self):
        if not isinstance(self.data, dict) or self.data.get("format") != EXPECTED_FORMAT or self.data.get("version") != EXPECTED_VERSION:
            raise WorldDocumentError("This is not a Mare Liberum world.")
        if not isinstance(self.data.get("objects"), dict):
            raise WorldDocumentError("The world has no objects section.")
        missing = sorted(REQUIRED_OBJECTS.difference(self.objects))
        if missing:
            raise WorldDocumentError("The game needs these sections, and they are missing: " + ", ".join(missing))
        place = unusable_number(self.objects)
        if place:
            raise WorldDocumentError(f"There is a number the game cannot use at {place}.")

    def get(self, path):
        value = self.objects
        for part in path:
            value = value[part]
        return value

    def set(self, path, value):
        self.get(path[:-1])[path[-1]] = value

    def snapshot(self):
        return zlib.compress(json.dumps([self.data, self.renames]).encode("utf-8"), 1)

    def restore(self, snapshot):
        self.data, self.renames = json.loads(zlib.decompress(snapshot))

    def change(self, callback):
        """Do something to the world that can be undone. If it goes wrong, the world is left as it was."""
        before = self.snapshot()
        try:
            result = callback()
            self.require_sound_structure()
        except BaseException:
            self.restore(before)
            raise
        after = self.snapshot()
        if after != before:
            self.undo_stack.append(before)
            del self.undo_stack[:-UNDO_LIMIT]
            self.redo_stack.clear()
            self.dirty = after != self.saved
        return result

    def step_back(self, source, destination):
        if not source:
            return False
        destination.append(self.snapshot())
        snapshot = source.pop()
        self.restore(snapshot)
        self.dirty = snapshot != self.saved
        return True

    def undo(self):
        return self.step_back(self.undo_stack, self.redo_stack)

    def redo(self):
        return self.step_back(self.redo_stack, self.undo_stack)

    def save(self, path=None):
        """Write the world, and carry any change of name into its missions. Returns how many mission files were changed."""
        destination = Path(path).expanduser().resolve() if path else self.source_file
        if destination is None:
            raise WorldDocumentError("This world has nowhere to be saved yet.")
        self.require_sound_structure()
        temporary = None
        try:
            (destination.parent / "missions").mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=destination.parent, prefix=".world.", suffix=".tmp", delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(format_json(self.data) + "\n")
            os.replace(temporary, destination)
            self.source_file, self.world_id = destination, destination.parent.name
            changed = rename_in_missions(self.missions_folder, self.renames_to_carry_over())
        except OSError as error:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
            raise WorldDocumentError(f"The world could not be saved: {error}") from error
        self.renames_in_missions = list(self.renames)
        self.dirty, self.saved = False, self.snapshot()
        return changed

    def renames_to_carry_over(self):
        """What the missions still have to be told. A change of name that was saved and then undone is turned back."""
        done, wanted = self.renames_in_missions, self.renames
        shared = next((index for index, (one, other) in enumerate(zip(done, wanted)) if one != other), min(len(done), len(wanted)))
        return [[new, old] for old, new in reversed(done[shared:])] + wanted[shared:]

    def save_copy(self, parent, world_id, world_name):
        """Save under another name, missions and all, and carry on working on the copy."""
        folder = Path(parent) / folder_name(world_id)
        if not folder_name(world_id) or folder.exists():
            raise WorldDocumentError(f"There is already a world called {folder.name}." if folder_name(world_id) else "The folder needs a name.")
        if self.missions_folder and self.missions_folder.is_dir():
            shutil.copytree(self.missions_folder, folder / "missions")
        self.objects["WORLD_SETTINGS"].update(WORLD_NAME=world_name, IS_DEFAULT_WORLD=False)
        return self.save(folder / "world.mare")
