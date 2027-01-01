"""Calling something by another name everywhere it is mentioned, in the world and in its missions."""
import re

LONGEST_NAME = 60


def acceptable_name(name, taken=()):
    """The name tidied up. Raises ValueError, in words for the person who typed it, if it can't be used."""
    name = " ".join(str(name).split())
    if not name:
        raise ValueError("It needs a name.")
    if '"' in name or "`" in name or "\\" in name:
        raise ValueError('A name can\'t have ", ` or \\ in it, because the missions use them.')
    if len(name) > LONGEST_NAME:
        raise ValueError(f"That is too long. {LONGEST_NAME} letters is the most.")
    if name in taken:
        raise ValueError(f"There is already something called {name}.")
    return name


def whole_name(name):
    return re.compile(rf"(?<!\w){re.escape(name)}(?!\w)")


def renamed(value, pattern, new):
    """The same data with one name changed to another, in keys, in lists and in the middle of sentences."""
    if isinstance(value, str):
        return pattern.sub(lambda _: new, value)
    if isinstance(value, list):
        return [renamed(item, pattern, new) for item in value]
    if isinstance(value, dict):
        return {renamed(key, pattern, new): renamed(item, pattern, new) for key, item in value.items()}
    return value


def rename_everywhere(document, old, new):
    if old == new:
        return
    pattern = whole_name(old)
    for section in document.objects:
        document.objects[section] = renamed(document.objects[section], pattern, new)
    document.renames.append([old, new])


def mission_files(folder):
    return sorted(folder.rglob("*.mission")) if folder is not None and folder.is_dir() else []


def missions_that_mention(folder, name):
    pattern = whole_name(name)
    return sum(bool(pattern.search(path.read_text(encoding="utf-8"))) for path in mission_files(folder))


def rename_in_missions(folder, renames):
    changed = 0
    for path in mission_files(folder) if renames else ():
        text = before = path.read_text(encoding="utf-8")
        for old, new in renames:
            text = whole_name(old).sub(lambda _, new=new: new, text)
        if text != before:
            path.write_text(text, encoding="utf-8")
            changed += 1
    return changed
