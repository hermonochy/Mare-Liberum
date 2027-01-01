"""Looking a world over for anything that would trip up the game or puzzle a player."""
import math
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass

from ..geometry import point_in_polygon
from . import catalogue, outlines
from .document import PROJECT_ROOT, WORLDS_FOLDER
from .renaming import missions_that_mention

WAY_OUT = 420.0
BERTHS_APART = 150.0
OFF_THE_COAST = 60.0


@dataclass
class Problem:
    """where is the id of a place on the chart, or a path into the world's data."""

    text: str
    serious: bool = False
    where: tuple = ()
    on_chart: bool = False


def look_over(chart):
    found = [*wrong_names(chart), *wrong_references(chart), *wrong_harbours(chart), *wrong_coasts(chart), *wrong_odds_and_ends(chart)]
    return sorted(found, key=lambda problem: not problem.serious)


def wrong_names(chart):
    for kind, word in (("harbour", "harbours"), ("island", "islands"), ("treasure", "treasure isles"), ("wreck", "wrecks")):
        for name, count in Counter(place.name for place in chart.of_kind(kind)).items():
            place = next(place for place in chart.of_kind(kind) if place.name == name)
            if name == "Unnamed island":
                yield Problem(f"{count} {'island has' if count == 1 else 'islands have'} no name.", False, place.id, True)
            elif count > 1:
                yield Problem(f"{count} {word} are all called {name}.", kind == "harbour", place.id, True)


def wrong_references(chart):
    objects, allowed = chart.objects, {}
    for path, name, source in catalogue.references(objects):
        if source not in allowed:
            allowed[source] = catalogue.choices(objects, source)
        if name and name not in allowed[source]:
            if source == "picture place" and missions_that_mention(chart.document.missions_folder, name):
                continue  # a harbour that a mission makes
            kind = {"ship": "ship class", "built ship": "ship class", "yard": "shipyard", "good": "kind of goods", "role": "kind of traffic"}.get(source, source)
            words = f"{catalogue.title_of(path[:1])} mentions {name}, but there is no such {kind}."
            yield Problem(words, source in {"yard", "ship", "built ship"}, path)


def wrong_harbours(chart):
    harbours, land = chart.of_kind("harbour"), chart.of_kind("island")
    for index, place in enumerate(harbours):
        harbour = place.record
        if place.name not in chart.objects["PORT_SERVICE_DATA"]:
            yield Problem(f"{place.name} has nothing under What each harbour has.", False, place.id, True)
        _, shore = chart.nearest_shore(*harbour.shore) or (None, (math.inf, math.inf))
        if math.dist(shore, harbour.shore) > OFF_THE_COAST:
            yield Problem(f"{place.name} is not on any coast.", True, place.id, True)
            continue
        angle = math.radians(harbour.heading)
        ahead = [(shore[0] + math.cos(angle) * reach, shore[1] + math.sin(angle) * reach) for reach in range(40, int(WAY_OUT), 20)]
        if any(point_in_polygon(point, island.outline) for island in land for point in ahead):
            yield Problem(f"{place.name} faces land. Ships may not be able to get in.", True, place.id, True)
        for other in harbours[index + 1:]:
            if math.hypot(other.x - place.x, other.y - place.y) < BERTHS_APART:
                yield Problem(f"{place.name} and {other.name} are on top of each other.", False, place.id, True)


def wrong_coasts(chart):
    shapes = chart.of_kind("island", "treasure")
    boxes = [outlines.bounds(place.outline) for place in shapes]
    width, height = chart.size
    for index, place in enumerate(shapes):
        left, top, right, bottom = boxes[index]
        if not outlines.is_simple(place.outline):
            yield Problem(f"The coast of {place.name} crosses itself.", True, place.id, True)
        if left < 0 or top < 0 or right > width or bottom > height:
            yield Problem(f"{place.name} goes off the edge of the chart.", True, place.id, True)
        for other, box in zip(shapes[index + 1:], boxes[index + 1:]):
            if left < box[2] and right > box[0] and top < box[3] and bottom > box[1] and overlap(place.outline, other.outline):
                yield Problem(f"{place.name} and {other.name} overlap.", False, other.id, True)


def overlap(one, other):
    if any(point_in_polygon(point, other) for point in one) or any(point_in_polygon(point, one) for point in other):
        return True
    sides, others = (list(zip(outline, [*outline[1:], outline[0]])) for outline in (one, other))
    return any(outlines.sides_cross(*side, *another) for side in sides for another in others)


def wrong_odds_and_ends(chart):
    objects, width, height = chart.objects, *chart.size
    for place in chart.of_kind("island"):
        if not objects.get("ISLAND_PROPERTIES", {}).get(place.name, {}).get("discoverable", True) and any(harbour.name == objects["STARTING_PORT_NAME"] for harbour in chart.harbours_on(place)):
            yield Problem(f"The voyage begins on {place.name}, so it will be there even though it isn't discoverable.", False, place.id, True)
    if not str(objects["WORLD_SETTINGS"].get("WORLD_NAME", "")).strip():
        yield Problem("The world has no name.", False, ("WORLD_SETTINGS",))
    for place in chart.of_kind("harbour", "wreck"):
        if not (0 < place.x < width and 0 < place.y < height):
            yield Problem(f"{place.name} is off the edge of the chart.", True, place.id, True)
    for place in chart.of_kind("wreck"):
        if any(point_in_polygon((place.x, place.y), island.outline) for island in chart.of_kind("island")):
            yield Problem(f"{place.name} lies on dry land.", False, place.id, True)
    for place in chart.of_kind("treasure"):
        row = objects["STARTING_TREASURE_DATA"][place.key[0]]
        if not point_in_polygon((row[3], row[4]), place.outline):
            yield Problem(f"The chest on {place.name} is in the sea.", False, place.id, True)
        if not 0 <= int(row[11]) < len(row[10]):
            yield Problem(f"None of the places to dig on {place.name} is the right one.", True, place.id, True)
    if not 0 <= int(objects["STARTING_SHIP_LIVERY"]) < len(objects["SHIP_LIVERIES"]):
        yield Problem("The first ship has a livery that isn't in the list.", True, ("STARTING_SHIP_LIVERY",))


def ask_the_game(document):
    """Have the game read the world and all its missions. Only works for a saved world that is among the game's own."""
    if document.folder is None or document.folder.parent != WORLDS_FOLDER:
        return "The game can only read worlds that are in its own world folder."
    done = subprocess.run([sys.executable, str(PROJECT_ROOT / "tools" / "check_missions.py"), document.world_id], cwd=PROJECT_ROOT, capture_output=True, text=True)
    return (done.stdout.strip() or done.stderr.strip()[-1500:]) if done.stdout.strip() else "The game could not read this world.\n" + done.stderr.strip()[-1500:]
