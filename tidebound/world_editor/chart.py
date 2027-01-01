"""What can be pointed at on the chart, and every way of changing it. There are no windows in here."""
import math
import random
from dataclasses import dataclass, field

from ..archipelago import Archipelago
from ..geometry import point_in_polygon
from . import outlines
from .factions import new_harbour_profile
from .renaming import acceptable_name, rename_everywhere

BERTH_REACH = 190.0
WEST_AND_NORTH_MARGIN = 60.0
EAST_AND_SOUTH_MARGIN = 900.0
ISLAND_SIZE = (430.0, 300.0)
TREASURE_ISLE_SIZE = (120.0, 90.0)
REEF_SIZE = (150.0, 90.0)
FIRST_WORDS = ("Anvil", "Barnacle", "Bell", "Candle", "Cooper's", "Driftwood", "Egret", "Fiddler's", "Gannet", "Hermit", "Kettle", "Limpet", "Mango", "Needle", "Osprey", "Parson's",
               "Quill", "Rope", "Salt", "Tamarind", "Tinker's", "Whistle")
SECOND_WORDS = ("Cay", "Island", "Key", "Rock", "Spit")


@dataclass
class Place:
    """Anything with a position. record is what the archipelago, or the row in the data, knows about it."""

    kind: str
    key: tuple
    name: str
    x: float
    y: float
    record: object = None
    outline: list = field(default_factory=list)

    @property
    def id(self):
        return self.kind, self.key


def drop_index(mapping, index):
    """Close the gap in a table keyed by number, after the row with that number has gone."""
    kept = {int(key): value for key, value in mapping.items() if int(key) != index}
    mapping.clear()
    mapping.update({str(key - (key > index)): value for key, value in sorted(kept.items())})


class Chart:

    def __init__(self, document):
        self.document = document
        self.refresh()

    @property
    def objects(self):
        return self.document.objects

    def refresh(self):
        objects = self.objects
        self.archipelago = Archipelago(objects)
        self.size = self.archipelago.width, self.archipelago.height
        self.places = []
        add = self.places.append
        for mass in self.archipelago.land:
            harbour = next((harbour.name for harbour in self.archipelago.harbours if harbour.land is mass), "")
            add(Place("island", (mass.kind, mass.key), mass.name or harbour or "Unnamed island", *mass.centre, mass, mass.outline))
        for isle in self.archipelago.treasure_isles:
            add(Place("treasure", (isle.key,), isle.name, *outlines.middle(isle.outline), isle, isle.outline))
        for index, shoal in enumerate(self.archipelago.shoals):
            add(Place("reef", (index,), shoal.name, *shoal.centre, shoal, shoal.outline))
        for harbour in self.archipelago.harbours:
            add(Place("harbour", (harbour.name,), harbour.name, harbour.x, harbour.y, harbour))
        for index, row in enumerate(objects["SHIPWRECK_DATA"]):
            add(Place("wreck", (index,), row[1], float(row[2]), float(row[3]), row))
        for index, row in enumerate(objects["REGION_MAP_LABEL_DATA"]):
            add(Place("region", (index,), str(row.get("region") or row.get("label", "")), *self.label_position(row), row))

    def label_position(self, row):
        harbours = [harbour for harbour in self.archipelago.harbours if harbour.region == row.get("region")]
        x, y = row.get("fallback") or (self.size[0] / 2, self.size[1] / 2)
        if harbours:
            x, y = (sum(getattr(harbour, axis) for harbour in harbours) / len(harbours) for axis in "xy")
        dx, dy = row.get("offset") or (0, 0)
        return float(x + dx), float(y + dy)

    def find(self, place_id):
        return next((place for place in self.places if place.id == place_id), None)

    def of_kind(self, *kinds):
        return [place for place in self.places if place.kind in kinds]

    def harbours_on(self, island):
        return [place for place in self.of_kind("harbour") if place.record.land is island.record]

    def change(self, action, *arguments):
        """Run one of the changes below as a single step that can be undone. Returns the place it was about, looked up afresh."""
        def run():
            self.settle_everything()
            fresh = [self.same_place(argument) if isinstance(argument, Place) else argument for argument in arguments]
            return action(*fresh)
        try:
            place_id = self.document.change(run)
        finally:
            self.refresh()
        return self.find(place_id)

    def same_place(self, place):
        """A place after everything has settled. It is where it was, though it may not have the same number."""
        return min(self.of_kind(place.kind), key=lambda other: (round(math.hypot(other.x - place.x, other.y - place.y)), other.id != place.id))

    def after_undoing(self, place):
        """A place that may have moved, been renumbered or gone."""
        others = self.of_kind(place.kind)
        return next((other for other in others if other.id == place.id and other.name == place.name), None) or next((other for other in others if other.name == place.name), None)

    def settle_everything(self):
        """Write down where everything that was grown from a seed has come to rest, so that moving one thing never disturbs another."""
        objects, layout = self.objects, self.objects["SINGLE_PORT_LAYOUT"]
        if not any(not mass.drawn for mass in self.archipelago.land) and not any(not shoal.drawn for shoal in self.archipelago.shoals):
            return
        for mass in self.archipelago.land:
            if not mass.drawn:
                self.write_outline(mass, mass.outline)
        for harbour in self.archipelago.harbours:
            if harbour.kind != "starting":
                layout.setdefault(harbour.name, {}).update(shore=[round(value, 1) for value in harbour.shore], bearing=round(harbour.heading, 1))
        placed = {mass.key for mass in self.archipelago.land if mass.kind == "cay"}
        for index in reversed(range(len(objects["SCATTERED_CAY_ANCHORS"]))):
            if index not in placed:
                self.remove_cay(index)
        self.write_shoals([(shoal.name, shoal.outline) for shoal in self.archipelago.shoals])
        self.refresh()

    def write_shoals(self, shoals):
        self.objects["REEF_ANCHORS"] = [[round(value, 1) for value in outlines.middle(outline)] for _, outline in shoals]
        self.objects["REEF_OUTLINES"] = {str(index): outlines.rounded(outline) for index, (_, outline) in enumerate(shoals)}
        self.objects["REEF_NAMES"] = [name for name, _ in shoals]
        self.objects["REEF_TARGET_COUNT"] = len(shoals)

    def shoals(self):
        return [(shoal.name, shoal.outline) for shoal in self.archipelago.shoals]

    def write_outline(self, mass, outline):
        """Each kind of island keeps its coast somewhere different. This is the only place that has to know where."""
        objects, points = self.objects, outlines.rounded(outline)
        centre = [round(value, 1) for value in outlines.middle(outline)]
        if mass.kind == "coast":
            objects["BASE_LAND_POLYGONS"][mass.key] = points
        elif mass.kind == "mainland":
            objects["MULTI_PORT_ISLAND_GROUPS"][mass.key].update(outline=points, center=centre)
        elif mass.kind == "cay":
            objects.setdefault("SCATTERED_CAY_OUTLINES", {})[str(mass.key)] = points
            objects["SCATTERED_CAY_ANCHORS"][mass.key] = centre
        else:
            objects["SINGLE_PORT_LAYOUT"].setdefault(mass.key, {})["outline"] = points
            self.harbour_row(mass.key)[1:3] = centre

    def name_home(self, mass):
        objects = self.objects
        if mass.kind == "mainland":
            return objects["MULTI_PORT_ISLAND_GROUPS"][mass.key], "name"
        if mass.kind in {"island", "faction island"}:
            return objects["SINGLE_PORT_LAYOUT"].setdefault(mass.key, {}), "island"
        return objects.setdefault("ISLAND_NAMES" if mass.kind == "coast" else "SCATTERED_CAY_NAMES", {}), str(mass.key)

    def harbour_row(self, name):
        """The row that describes a harbour: its name, two numbers for where it is, and then its particulars."""
        tables = ("STARTING_PORT_DATA", "REGIONAL_PORT_DATA", "FACTION_PORT_DATA")
        return next(row for table in tables for row in self.objects[table] if row[0] == name)

    def describe_harbour(self, place, description=None, region=None):
        row, starting = self.harbour_row(place.name), place.record.kind == "starting"
        row.extend([""] * ((9 if starting else 5) - len(row)))
        if description is not None:
            row[6 if starting else 4] = description
        if region is not None:
            row[7 if starting else 3] = region
        return place.id

    def made_up_name(self, rng):
        taken = self.all_names()
        names = [f"{first} {second}" for first in FIRST_WORDS for second in SECOND_WORDS]
        return next((name for name in rng.sample(names, len(names)) if name not in taken), "Uncharted Island")

    def all_names(self):
        return {place.name for place in self.places}

    def unused_name(self, wanted):
        taken = self.all_names()
        return next(name for name in (wanted, *(f"{wanted} {number}" for number in range(2, 10000))) if name not in taken)

    # Changes. Each one returns the id of the place to select afterwards.

    def rename(self, place, name):
        if name.strip() == place.name:
            return place.id
        name = acceptable_name(name, self.all_names())
        harbours = {harbour.name for harbour in self.of_kind("harbour")}
        if place.kind != "island":
            rename_everywhere(self.document, place.name, name)
        elif place.record.name and place.name not in harbours:
            rename_everywhere(self.document, place.name, name)
        else:
            home, key = self.name_home(place.record)
            home[key] = name
        if place.kind == "region":
            self.objects["REGION_MAP_LABEL_DATA"][place.key[0]].update(region=name, label=name.upper())
        return ("harbour", (name,)) if place.kind == "harbour" else place.id

    def reshape(self, place, outline):
        """Give a place another coast. Its harbours stay on the shore, as near as they can to where they were."""
        if len(outline) < outlines.FEWEST_POINTS:
            raise ValueError("A coast needs at least three points.")
        if not outlines.is_simple(outline):
            raise ValueError("The coast would cross itself there.")
        outline = self.kept_on_chart(outline)
        if place.kind == "reef":
            shoals = self.shoals()
            shoals[place.key[0]] = place.name, outline
            self.write_shoals(shoals)
        elif place.kind == "treasure":
            row = self.objects["STARTING_TREASURE_DATA"][place.key[0]]
            row[2] = outlines.rounded(outline)
            if not point_in_polygon((row[3], row[4]), outline):
                row[3:5] = [round(value, 1) for value in outlines.middle(outline)]
        else:
            self.write_outline(place.record, outline)
            for harbour in self.harbours_on(place):
                side, shore, off = outlines.side_nearest(outline, *harbour.record.shore)
                self.write_harbour(harbour.record, shore, harbour.record.heading if off < 2.0 else outlines.seaward(outline, *shore))
        return place.id

    def kept_on_chart(self, outline):
        left, top, _, _ = outlines.bounds(outline)
        outline = outlines.moved(outline, max(0.0, WEST_AND_NORTH_MARGIN - left), max(0.0, WEST_AND_NORTH_MARGIN - top))
        _, _, right, bottom = outlines.bounds(outline)
        self.make_room_for(right, bottom)
        return outline

    def make_room_for(self, x, y):
        """The chart grows to the east and the south by itself. Growing it the other way would shift everything on it."""
        settings = self.objects["WORLD_SETTINGS"]
        for key, edge in (("MAP_DESIGN_WIDTH", x), ("MAP_DESIGN_HEIGHT", y)):
            if edge + EAST_AND_SOUTH_MARGIN > settings[key]:
                settings[key] = math.ceil((edge + EAST_AND_SOUTH_MARGIN) / 100.0) * 100

    def on_chart(self, x, y):
        x, y = max(WEST_AND_NORTH_MARGIN, x), max(WEST_AND_NORTH_MARGIN, y)
        self.make_room_for(x, y)
        return round(x, 1), round(y, 1)

    def move(self, place, dx, dy):
        x, y = self.on_chart(place.x + dx, place.y + dy)
        if place.kind == "harbour":
            return self.move_harbour(place, x, y)
        if place.kind == "wreck":
            self.objects["SHIPWRECK_DATA"][place.key[0]][2:4] = [x, y]
        elif place.kind == "region":
            row = self.objects["REGION_MAP_LABEL_DATA"][place.key[0]]
            offset = row.get("offset") or [0, 0]
            row["offset"] = [round(offset[0] + x - place.x, 1), round(offset[1] + y - place.y, 1)]
        else:
            outline = self.kept_on_chart(outlines.moved(place.outline, dx, dy))
            dx, dy = outline[0][0] - place.outline[0][0], outline[0][1] - place.outline[0][1]
            if place.kind == "island":
                self.write_outline(place.record, outline)
                for harbour in self.harbours_on(place):
                    shore = harbour.record.shore
                    self.write_harbour(harbour.record, (shore[0] + dx, shore[1] + dy), harbour.record.heading)
            elif place.kind == "treasure":
                row = self.objects["STARTING_TREASURE_DATA"][place.key[0]]
                row[2] = outlines.rounded(outline)
                row[3:7] = [round(value + shift, 1) for value, shift in zip(row[3:7], (dx, dy, dx, dy))]
            else:
                shoals = self.shoals()
                shoals[place.key[0]] = place.name, outline
                self.write_shoals(shoals)
        return place.id

    def nearest_shore(self, x, y):
        """(island, point on its shore) for the land nearest to a place, or None if there is no land."""
        found = [(outlines.side_nearest(place.outline, x, y), index, place) for index, place in enumerate(self.of_kind("island"))]
        nearest = min(found, key=lambda entry: entry[0][2], default=None)
        return (nearest[2], nearest[0][1]) if nearest else None

    def write_harbour(self, harbour, shore, heading):
        objects, angle = self.objects, math.radians(heading)
        shore = [round(value, 1) for value in shore]
        berth = [round(shore[0] + math.cos(angle) * BERTH_REACH, 1), round(shore[1] + math.sin(angle) * BERTH_REACH, 1)]
        if harbour.kind == "starting":
            objects["STARTING_PORT_DATA"][harbour.key][1:6] = [*berth, *shore, round(heading, 1)]
        else:
            objects["SINGLE_PORT_LAYOUT"].setdefault(harbour.name, {}).update(shore=shore, bearing=round(heading, 1))
            if harbour.kind == "grouped":
                group, position = harbour.key
                objects["MULTI_PORT_ISLAND_GROUPS"][group]["ports"][position][1] = round(heading, 1)
        if harbour.name == objects["STARTING_PORT_NAME"]:
            objects["STARTING_SHIP_POSITION"] = berth

    def move_harbour(self, place, x, y):
        island, shore = self.nearest_shore(x, y)
        harbour = place.record
        if island.record is not harbour.land and harbour.kind != "starting":
            harbour = self.free_harbour(place)
        self.write_harbour(harbour, shore, outlines.seaward(island.outline, *shore))
        return place.id

    def turn_harbour(self, place, heading):
        self.write_harbour(place.record, place.record.shore, float(heading) % 360.0)
        return place.id

    def free_harbour(self, place):
        """Take a harbour off the island it was made with, which stays where it is, so that it can go anywhere."""
        objects, harbour = self.objects, place.record
        row = [harbour.name, harbour.x, harbour.y, *harbour.shore, harbour.heading, harbour.description, harbour.region, harbour.faction]
        self.remove_harbour_rows(place)
        objects["STARTING_PORT_DATA"].append(row)
        self.refresh()
        return self.find(place.id).record

    def remove_harbour_rows(self, place):
        objects, harbour, mass = self.objects, place.record, place.record.land
        if harbour.kind in {"regional", "faction"} and mass is not None:
            self.append_coast(mass.outline, mass.name)
        for table in ("STARTING_PORT_DATA", "REGIONAL_PORT_DATA", "FACTION_PORT_DATA"):
            objects[table] = [row for row in objects[table] if row[0] != harbour.name]
        for group in objects["MULTI_PORT_ISLAND_GROUPS"]:
            group["ports"] = [entry for entry in group["ports"] if entry[0] != harbour.name]
        objects["REGIONAL_PORT_FACTIONS"].pop(harbour.name, None)
        layout = objects["SINGLE_PORT_LAYOUT"].get(harbour.name, {})
        for key in ("outline", "shore", "bearing", "island"):
            layout.pop(key, None)
        if not layout:
            objects["SINGLE_PORT_LAYOUT"].pop(harbour.name, None)

    def append_coast(self, outline, name):
        coasts = self.objects["BASE_LAND_POLYGONS"]
        coasts.append(outlines.rounded(outline))
        if name:
            self.objects.setdefault("ISLAND_NAMES", {})[str(len(coasts) - 1)] = name
        return "island", ("coast", len(coasts) - 1)

    def add_island(self, outline, name="New Island"):
        return self.append_coast(self.kept_on_chart(outline), self.unused_name(name))

    def add_island_at(self, x, y):
        return self.add_island(outlines.random_coast(x, y, *ISLAND_SIZE))

    def add_harbour(self, x, y, name="New Harbour"):
        found = self.nearest_shore(x, y)
        if found is None:
            raise ValueError("A harbour needs an island to stand on. Draw one first.")
        island, shore = found
        objects, name = self.objects, self.unused_name(name)
        neighbour = min(self.of_kind("harbour"), key=lambda place: math.hypot(place.x - x, place.y - y), default=None)
        faction = neighbour.record.faction if neighbour else objects["FACTION_SETTINGS"]["DEFAULT_FACTION"]
        region = neighbour.record.region if neighbour else objects["DEFAULT_WORLD_REGION"]
        heading = outlines.seaward(island.outline, *shore)
        objects["STARTING_PORT_DATA"].append([name, 0.0, 0.0, *shore, heading, "A new harbour that nobody has described yet.", region, faction])
        objects["PORT_SERVICE_DATA"][name] = new_harbour_profile(objects, faction)
        self.refresh()
        self.write_harbour(self.find(("harbour", (name,))).record, shore, heading)
        if not neighbour:
            self.start_voyage_at(name)
        return "harbour", (name,)

    def add_harbour_on(self, island, name="New Harbour"):
        """A harbour on whichever part of an island's coast has the most sea in front of it, away from any harbours it has."""
        others = [place.outline for place in self.of_kind("island") if place.id != island.id]
        harbours = [place.record.shore for place in self.harbours_on(island)]
        best = None
        for (ax, ay), (bx, by) in zip(island.outline, [*island.outline[1:], island.outline[0]]):
            shore = (ax + bx) / 2, (ay + by) / 2
            angle = math.radians(outlines.seaward(island.outline, *shore))
            ahead = shore[0] + math.cos(angle) * 500.0, shore[1] + math.sin(angle) * 500.0
            room = min([1500.0, *(outlines.side_nearest(outline, *ahead)[2] for outline in others), *(math.dist(shore, harbour) for harbour in harbours)])
            if best is None or room > best[0]:
                best = room, shore
        return self.add_harbour(*best[1], name)

    def add_reef(self, x, y, outline=None):
        shoals = self.shoals()
        outline = self.kept_on_chart(outline or outlines.random_coast(x, y, *REEF_SIZE, seed=len(shoals), points=12))
        self.write_shoals([*shoals, (self.unused_name("New Shoal"), outline)])
        return "reef", (len(shoals),)

    def add_wreck(self, x, y):
        rows, name = self.objects["SHIPWRECK_DATA"], self.unused_name("New Wreck")
        rows.append([self.unused_key(rows, "wreck"), name, *self.on_chart(x, y), 0, "merchant brig", "A vessel lost at sea", "She lies in the shallows with her cargo still partly in her.",
                     "Her timbers are loose, and have to be approached with care.", 1, 50, 100, "a ship's bell", 0.1])
        return "wreck", (len(rows) - 1,)

    def add_treasure(self, x, y, outline=None):
        rows, name = self.objects["STARTING_TREASURE_DATA"], self.unused_name("New Treasure Isle")
        outline = self.kept_on_chart(outline or outlines.random_coast(x, y, *TREASURE_ISLE_SIZE, seed=len(rows), points=10))
        x, y = outlines.middle(outline)
        left, top, _, _ = outlines.bounds(outline)
        rows.append([self.unused_key(rows, "treasure"), name, outlines.rounded(outline), round(x, 1), round(y, 1), round(max(20.0, left - 90.0), 1), round(max(20.0, top - 90.0), 1),
                     "A New Chart", "It shows a small island a long way from anywhere.", "Three places are marked. Only one of them is right.",
                     ["Under the old palm", "Behind the north beach", "By the pool"], 0, 400, "a silver compass"])
        return "treasure", (len(rows) - 1,)

    def add_region(self, x, y):
        rows, name = self.objects["REGION_MAP_LABEL_DATA"], self.unused_name("New Region")
        x, y = self.on_chart(x, y)
        rows.append({"label": name.upper(), "region": name, "fallback": [x, y], "offset": [0, 0]})
        self.objects["REGION_MAP_LABELS"][name] = name
        return "region", (len(rows) - 1,)

    @staticmethod
    def unused_key(rows, stem):
        taken = {row[0] for row in rows}
        return next(key for key in (f"{stem}_{number}" for number in range(1, 10000)) if key not in taken)

    def start_voyage_at(self, name):
        harbour = self.find(("harbour", (name,))).record
        self.objects.update(STARTING_PORT_NAME=name, DEFAULT_STARTING_PORT=name, STARTING_SHIP_POSITION=[round(harbour.x, 1), round(harbour.y, 1)])
        return "harbour", (name,)

    def delete(self, place):
        objects = self.objects
        if place.kind == "harbour":
            self.delete_harbours([place])
        elif place.kind == "island":
            self.delete_island(place)
        elif place.kind == "reef":
            self.write_shoals([shoal for index, shoal in enumerate(self.shoals()) if index != place.key[0]])
        else:
            table = {"wreck": "SHIPWRECK_DATA", "treasure": "STARTING_TREASURE_DATA", "region": "REGION_MAP_LABEL_DATA"}[place.kind]
            del objects[table][place.key[0]]
        objects.get("ISLAND_PROPERTIES", {}).pop(place.name, None)

    def delete_harbours(self, places):
        objects, names = self.objects, {place.name for place in places}
        left = [place.name for place in self.of_kind("harbour") if place.name not in names]
        if not left:
            raise ValueError("A voyage has to begin somewhere, so the last harbour can't go. Make another one first.")
        for place in places:
            self.remove_harbour_rows(place)
            for table in ("PORT_SERVICE_DATA", "SINGLE_PORT_LAYOUT", "PORT_GREETING_TEXT", "PORT_NEWS_TEXT", "PORT_SETTLEMENT_PROFILES", "PORT_VISTAS", "PORT_CURIOSITIES"):
                objects.get(table, {}).pop(place.name, None)
        if objects["STARTING_PORT_NAME"] in names:
            self.refresh()
            self.start_voyage_at(left[0])

    def delete_island(self, place):
        objects, mass = self.objects, place.record
        outline = outlines.rounded(mass.outline)
        harbours = self.harbours_on(place)
        if harbours:
            self.delete_harbours(harbours)
        if mass.kind == "mainland":
            del objects["MULTI_PORT_ISLAND_GROUPS"][mass.key]
        elif mass.kind == "cay":
            self.remove_cay(mass.key)
        else:
            index = mass.key if mass.kind == "coast" else max(index for index, coast in enumerate(objects["BASE_LAND_POLYGONS"]) if coast == outline)
            del objects["BASE_LAND_POLYGONS"][index]
            drop_index(objects.setdefault("ISLAND_NAMES", {}), index)

    def remove_cay(self, index):
        del self.objects["SCATTERED_CAY_ANCHORS"][index]
        for table in ("SCATTERED_CAY_NAMES", "SCATTERED_CAY_OUTLINES"):
            drop_index(self.objects.setdefault(table, {}), index)

    def duplicate(self, place, shift=260.0):
        if place.outline:
            left, _, right, _ = outlines.bounds(place.outline)
            outline = outlines.moved(place.outline, right - left + shift, 0.0)
        if place.kind == "island":
            return self.add_island(outline, place.name)
        if place.kind == "reef":
            kind, key = self.add_reef(place.x, place.y, outline)
            self.objects["REEF_NAMES"][key[0]] = self.unused_name(place.name)
            return kind, key
        if place.kind == "harbour":
            return self.duplicate_harbour(place)
        table = {"wreck": "SHIPWRECK_DATA", "treasure": "STARTING_TREASURE_DATA", "region": "REGION_MAP_LABEL_DATA"}[place.kind]
        rows = self.objects[table]
        if place.kind == "region":
            return self.add_region(place.x + shift, place.y + shift)
        kind, key = (self.add_wreck if place.kind == "wreck" else self.add_treasure)(place.x + shift, place.y + shift)
        fresh, original = rows[-1], rows[place.key[0]]
        rows[-1] = [fresh[0], self.unused_name(original[1]), *fresh[2:4], *original[4:]] if place.kind == "wreck" else [fresh[0], self.unused_name(original[1]), *fresh[2:7], *original[7:]]
        return kind, key

    def duplicate_harbour(self, place):
        """Another harbour with the same flag and trades, further along the same shore."""
        harbour = place.record
        angle = math.radians(harbour.heading + 90.0)
        _, (name,) = self.add_harbour(harbour.shore[0] + math.cos(angle) * 700.0, harbour.shore[1] + math.sin(angle) * 700.0, place.name)
        profile = self.objects["PORT_SERVICE_DATA"].get(place.name)
        if profile:
            self.objects["PORT_SERVICE_DATA"][name] = {key: (dict(value) if isinstance(value, dict) else list(value) if isinstance(value, list) else value) for key, value in profile.items()}
        return "harbour", (name,)

    def scatter_islands(self, count, seed=None):
        """Put down a number of small islands in open water, each with a coast of its own. Returns the last of them."""
        rng, last = random.Random(seed), None
        width, height = self.size
        for _ in range(count * 60):
            if count <= 0:
                break
            x, y = rng.uniform(700.0, width - 700.0), rng.uniform(700.0, height - 700.0)
            size = rng.choice((170.0, 260.0, 380.0, 560.0))
            if any(math.hypot(place.x - x, place.y - y) < size + 620.0 or place.outline and outlines.side_nearest(place.outline, x, y)[2] < size + 420.0 for place in self.places):
                continue
            last = self.add_island(outlines.random_coast(x, y, size, size * rng.uniform(0.6, 1.0), rng.random(), rng.randint(12, 20)), self.made_up_name(rng))
            self.refresh()
            count -= 1
        return last
