from __future__ import annotations

import copy
import json
import math
import os
import re
import shutil
import tempfile
from pathlib import Path


FORMAT = "MARE_ARCHIPELAGO"
VERSION = 1


class WorldDocumentError(Exception):
    pass


class WorldDocument:
    def __init__(self, data, source_file=None, world_id=None):
        self.data = copy.deepcopy(data)
        self.source_file = Path(source_file).resolve() if source_file else None
        self.world_id = world_id or (self.source_file.parent.name if self.source_file else "new_world")
        self.undo_stack = []
        self.redo_stack = []
        self.transaction_snapshot = None
        self.dirty = False
        self.validate_structure()

    @classmethod
    def load(cls, path):
        source = Path(path).expanduser()
        if source.is_dir():
            source = source / "world.mare"
        if not source.is_file():
            raise WorldDocumentError(f"World file not found: {source}")
        try:
            data = json.loads(source.read_text(encoding="utf-8"), parse_constant=_reject_constant)
        except (OSError, json.JSONDecodeError) as error:
            raise WorldDocumentError(f"Unable to read {source}: {error}") from error
        return cls(data, source_file=source, world_id=source.parent.name)

    @classmethod
    def from_template(cls, template, world_id, world_name):
        identifier = re.sub(r"[^a-z0-9_-]+", "_", world_id.casefold()).strip("_-") or "new_world"
        data = copy.deepcopy(template.data)
        data.setdefault("objects", {}).setdefault("WORLD_SETTINGS", {})
        settings = data["objects"]["WORLD_SETTINGS"]
        settings["WORLD_NAME"] = str(world_name).strip() or identifier.replace("_", " ").title()
        settings["IS_DEFAULT_WORLD"] = False
        return cls(data, world_id=identifier)

    def validate_structure(self):
        if not isinstance(self.data, dict):
            raise WorldDocumentError("The world document must be a JSON object.")
        if self.data.get("format") != FORMAT:
            raise WorldDocumentError(f"Unsupported world format: {self.data.get('format')!r}")
        if self.data.get("version") != VERSION:
            raise WorldDocumentError(f"Unsupported world format version: {self.data.get('version')!r}")
        if not isinstance(self.data.get("objects"), dict):
            raise WorldDocumentError("The world document must contain an objects object.")
        _validate_finite_numbers(self.data)
        from .schema import validate_world_objects
        try:
            validate_world_objects(self.data["objects"])
        except ValueError as error:
            raise WorldDocumentError(str(error)) from error

    @property
    def objects(self):
        return self.data["objects"]

    @property
    def world_name(self):
        return str(self.objects.get("WORLD_SETTINGS", {}).get("WORLD_NAME", self.world_id))

    @property
    def directory(self):
        return self.source_file.parent if self.source_file else None

    @property
    def missions_directory(self):
        return self.directory / "missions" if self.directory else None

    def get(self, path):
        value = self.data
        for part in path:
            value = value[part]
        return value

    def set(self, path, value):
        if not path:
            self.data = value
            self.validate_structure()
            return
        parent = self.get(path[:-1])
        parent[path[-1]] = value

    def delete(self, path):
        if not path:
            raise WorldDocumentError("The document root cannot be deleted.")
        parent = self.get(path[:-1])
        key = path[-1]
        if isinstance(parent, dict):
            del parent[key]
        elif isinstance(parent, list):
            del parent[int(key)]
        else:
            raise WorldDocumentError("The selected value has no removable children.")

    def insert_child(self, path, value, key=None):
        target = self.get(path)
        if isinstance(target, list):
            target.append(value)
            return len(target) - 1
        if isinstance(target, dict):
            name = str(key or "new_property")
            if name in target:
                raise WorldDocumentError(f"A property named {name!r} already exists.")
            target[name] = value
            return name
        raise WorldDocumentError("Children can only be added to an object or array.")

    def rename_key(self, path, new_key):
        if not path or not isinstance(path[-1], str):
            raise WorldDocumentError("Only object property names can be renamed.")
        parent = self.get(path[:-1])
        old_key = path[-1]
        if not isinstance(parent, dict):
            raise WorldDocumentError("The selected node is not an object property.")
        new_key = str(new_key)
        if not new_key:
            raise WorldDocumentError("Property names cannot be empty.")
        if new_key != old_key and new_key in parent:
            raise WorldDocumentError(f"A property named {new_key!r} already exists.")
        items = list(parent.items())
        parent.clear()
        for key, value in items:
            parent[new_key if key == old_key else key] = value

    def move_child(self, path, direction):
        if not path:
            return
        parent = self.get(path[:-1])
        index = int(path[-1])
        if not isinstance(parent, list):
            return
        target = index + int(direction)
        if target < 0 or target >= len(parent):
            return
        parent[index], parent[target] = parent[target], parent[index]

    def begin_transaction(self):
        if self.transaction_snapshot is None:
            self.transaction_snapshot = copy.deepcopy(self.data)

    def end_transaction(self):
        if self.transaction_snapshot is None:
            return False
        before = self.transaction_snapshot
        self.transaction_snapshot = None
        if before == self.data:
            return False
        self.undo_stack.append(before)
        if len(self.undo_stack) > 100:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self.dirty = True
        return True

    def cancel_transaction(self):
        if self.transaction_snapshot is not None:
            self.data = self.transaction_snapshot
            self.transaction_snapshot = None

    def mutate(self, callback):
        before = copy.deepcopy(self.data)
        try:
            callback()
            self.validate_structure()
        except BaseException:
            self.data = before
            raise
        if before != self.data:
            self.undo_stack.append(before)
            if len(self.undo_stack) > 100:
                self.undo_stack.pop(0)
            self.redo_stack.clear()
            self.dirty = True
            return True
        return False

    def undo(self):
        if not self.undo_stack:
            return False
        self.redo_stack.append(copy.deepcopy(self.data))
        self.data = self.undo_stack.pop()
        self.dirty = True
        return True

    def redo(self):
        if not self.redo_stack:
            return False
        self.undo_stack.append(copy.deepcopy(self.data))
        self.data = self.redo_stack.pop()
        self.dirty = True
        return True

    def save(self, path=None):
        destination = Path(path).expanduser().resolve() if path else self.source_file
        if destination is None:
            raise WorldDocumentError("Choose a destination for this new world before saving.")
        self.validate_structure()
        destination.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        temporary = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=destination.parent,
                                             prefix=f".{destination.name}.", suffix=".tmp", delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, destination)
        except (OSError, TypeError, ValueError) as error:
            if temporary and temporary.exists():
                temporary.unlink(missing_ok=True)
            raise WorldDocumentError(f"Unable to save {destination}: {error}") from error
        self.source_file = destination
        self.world_id = destination.parent.name
        self.dirty = False
        return destination

    def copy_missions_to(self, destination):
        target = Path(destination)
        source = self.missions_directory
        target.mkdir(parents=True, exist_ok=True)
        if source is None or not source.is_dir() or source.resolve() == target.resolve():
            return target
        source_resolved = source.resolve()
        target_resolved = target.resolve()
        if source_resolved in target_resolved.parents:
            raise WorldDocumentError("The destination missions folder cannot be inside the source missions folder.")
        for source_path in source.rglob("*"):
            relative = source_path.relative_to(source)
            target_path = target / relative
            if source_path.is_dir():
                target_path.mkdir(parents=True, exist_ok=True)
                continue
            target_path.parent.mkdir(parents=True, exist_ok=True)
            if target_path.exists():
                if not target_path.is_file() or source_path.read_bytes() != target_path.read_bytes():
                    raise WorldDocumentError(f"Mission file conflict while copying {relative}: destination already contains different content.")
                continue
            shutil.copy2(source_path, target_path)
        return target

    def export(self, parent_directory, world_id=None):
        self.validate_structure()
        identifier = re.sub(r"[^a-z0-9_-]+", "_", (world_id or self.world_id).casefold()).strip("_-")
        if not identifier:
            raise WorldDocumentError("World folder name cannot be empty.")
        destination = Path(parent_directory).expanduser().resolve() / identifier
        if destination.exists() and any(destination.iterdir()):
            raise WorldDocumentError(f"The export directory already exists and is not empty: {destination}")
        destination.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        target = destination / "world.mare"
        target.write_text(payload, encoding="utf-8")
        self.copy_missions_to(destination / "missions")
        return destination

    def serialized(self):
        return json.dumps(self.data, ensure_ascii=False, indent=2, allow_nan=False)


def format_json(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)


def _reject_constant(value):
    raise ValueError(f"Non-finite JSON number {value!r} is not supported.")


def _validate_finite_numbers(value, path="document"):
    if isinstance(value, float) and not math.isfinite(value):
        raise WorldDocumentError(f"Non-finite number at {path} is not supported.")
    if isinstance(value, dict):
        for key, child in value.items():
            _validate_finite_numbers(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _validate_finite_numbers(child, f"{path}[{index}]")


def parse_json(text):
    try:
        return json.loads(text, parse_constant=_reject_constant)
    except (json.JSONDecodeError, ValueError) as error:
        if isinstance(error, json.JSONDecodeError):
            detail = f"line {error.lineno}, column {error.colno}: {error.msg}"
        else:
            detail = str(error)
        raise WorldDocumentError(f"Invalid JSON: {detail}") from error
