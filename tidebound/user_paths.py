import json
import os
import platform
import re
import shutil
from pathlib import Path


APP_DIRECTORY_NAME = "Mare Liberum"
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _absolute_environment_path(value, fallback):
    if value:
        candidate = Path(value).expanduser()
        if candidate.is_absolute():
            return candidate
    return Path(fallback).expanduser()


def platform_user_directories(system=None, environ=None, home=None):
    system = system or platform.system()
    environ = os.environ if environ is None else environ
    home = Path(home or Path.home()).expanduser()

    if system == "Windows":
        local_root = _absolute_environment_path(
            environ.get("LOCALAPPDATA"), home / "AppData" / "Local"
        )
        roaming_root = _absolute_environment_path(
            environ.get("APPDATA"), home / "AppData" / "Roaming"
        )
        return local_root / APP_DIRECTORY_NAME, roaming_root / APP_DIRECTORY_NAME

    if system == "Darwin":
        support_root = home / "Library" / "Application Support" / APP_DIRECTORY_NAME
        return support_root, support_root

    data_root = _absolute_environment_path(
        environ.get("XDG_DATA_HOME"), home / ".local" / "share"
    )
    config_root = _absolute_environment_path(
        environ.get("XDG_CONFIG_HOME"), home / ".config"
    )
    return data_root / "mare-liberum", config_root / "mare-liberum"


def _secure_directory(path):
    path = Path(path)
    try:
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
    except OSError:
        return path
    if os.name != "nt":
        try:
            path.chmod(0o700)
        except OSError:
            pass
    return path


def _secure_file(path):
    if os.name != "nt":
        try:
            Path(path).chmod(0o600)
        except OSError:
            pass


def _unused_destination(path):
    path = Path(path)
    if not path.exists():
        return path
    serial = 1
    while True:
        candidate = path.with_name(f"{path.stem} - migrated {serial}{path.suffix}")
        if not candidate.exists():
            return candidate
        serial += 1


def _move_file(source, destination):
    source = Path(source)
    destination = _unused_destination(destination)
    _secure_directory(destination.parent)
    try:
        shutil.move(str(source), str(destination))
        _secure_file(destination)
        return True
    except OSError:
        return False


def _merge_legacy_directory(source, destination):
    source = Path(source)
    destination = _secure_directory(destination)
    try:
        children = list(source.iterdir())
    except OSError:
        return

    for child in children:
        target = destination / child.name
        if child.is_dir() and not child.is_symlink():
            _merge_legacy_directory(child, target)
            try:
                child.rmdir()
            except OSError:
                pass
        elif child.is_file() or child.is_symlink():
            _move_file(child, target)

    try:
        source.rmdir()
    except OSError:
        pass


def _save_world_id(path, default_world_id):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        value = str(data.get("world_id") or default_world_id) if isinstance(data, dict) else default_world_id
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        value = str(default_world_id)
    value = value.strip()
    if not value or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        return str(default_world_id)
    return value


def migrate_legacy_saves(destination_root, default_world_id):
    source_root = PROJECT_ROOT / "saves"
    destination_root = _secure_directory(destination_root)
    if not source_root.is_dir() or source_root.resolve() == destination_root.resolve():
        return destination_root

    try:
        children = list(source_root.iterdir())
    except OSError:
        return destination_root

    for child in children:
        if child.is_dir() and not child.is_symlink():
            _merge_legacy_directory(child, destination_root / child.name)
        elif child.is_file() and child.suffix.lower() == ".mare":
            world_id = _save_world_id(child, default_world_id)
            _move_file(child, destination_root / world_id / child.name)
        elif child.is_file() or child.is_symlink():
            _move_file(child, destination_root / child.name)

    try:
        source_root.rmdir()
    except OSError:
        pass
    return destination_root


def user_data_root():
    data_root, _ = platform_user_directories()
    return _secure_directory(data_root)


def user_config_root():
    _, config_root = platform_user_directories()
    return _secure_directory(config_root)


def user_saves_root(default_world_id="caribbean"):
    return migrate_legacy_saves(user_data_root() / "saves", default_world_id)


def legacy_settings_path():
    return PROJECT_ROOT / "settings.json"


def user_settings_path():
    destination = user_config_root() / "settings.json"
    legacy = legacy_settings_path()
    if not legacy.is_file() or legacy.resolve() == destination.resolve():
        return destination
    if not destination.exists():
        _move_file(legacy, destination)
        return destination

    try:
        destination_data = json.loads(destination.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        destination_data = None
    try:
        legacy_data = json.loads(legacy.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        legacy_data = None

    if isinstance(destination_data, dict) and isinstance(legacy_data, dict):
        try:
            destination_is_newer = destination.stat().st_mtime >= legacy.stat().st_mtime
        except OSError:
            destination_is_newer = True
        merged = dict(legacy_data if destination_is_newer else destination_data)
        merged.update(destination_data if destination_is_newer else legacy_data)
    elif isinstance(destination_data, dict):
        merged = destination_data
    elif isinstance(legacy_data, dict):
        merged = legacy_data
    else:
        return destination

    temporary = destination.with_suffix(destination.suffix + ".tmp")
    try:
        temporary.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        _secure_file(temporary)
        temporary.replace(destination)
    except OSError:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        return destination

    backup = legacy.with_name(f"{legacy.stem} - migrated{legacy.suffix}")
    _move_file(legacy, backup)
    return destination


def legacy_save_files_for_world(world_id, default_world_id="caribbean"):
    source_root = PROJECT_ROOT / "saves"
    if not source_root.is_dir():
        return []

    world_id = str(world_id)
    files = []
    world_directory = source_root / world_id
    if world_directory.is_dir():
        files.extend(world_directory.glob("*.mare"))

    for path in source_root.glob("*.mare"):
        if _save_world_id(path, default_world_id) == world_id:
            files.append(path)

    unique = {path.resolve(): path for path in files}
    return sorted(unique.values(), key=lambda path: path.stat().st_mtime, reverse=True)
