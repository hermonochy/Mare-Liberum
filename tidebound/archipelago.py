"""The land, harbours and reefs that a world's data describes, in chart coordinates.

The game and the world editor both build from here, so that what is drawn in one is what is sailed past in the other.
Anything with an outline of its own is taken exactly as drawn. The rest is grown from seeds, and finds itself a clear place.
"""
import math
import random
from dataclasses import dataclass, field

from .geometry import is_near_polygon_edge, nearest_polygon_edge, point_in_polygon

GOLDEN_ANGLE = 137.508


@dataclass
class Landmass:
    """A piece of land. key finds it again in the world's data: an index, or the name of the harbour it was made for."""

    kind: str
    key: object
    name: str
    outline: list
    centre: tuple
    drawn: bool = True


@dataclass
class Harbour:
    """kind says which list of ports it came from: starting, grouped, regional or faction."""

    kind: str
    key: object
    name: str
    x: float
    y: float
    shore: tuple
    heading: float
    description: str
    region: str
    faction: str
    land: Landmass = None


@dataclass
class Shoal:
    key: object
    name: str
    outline: list
    centre: tuple
    radius: tuple
    drawn: bool = True


@dataclass
class TreasureIsle:
    key: int
    name: str
    outline: list = field(default_factory=list)


def grown_island(settings, cx, cy, index, size_profile=None, size_scale=1.0):
    """The coast of an island with one harbour, from its place in the list."""
    rng = random.Random(int(settings["seed"]) + index * int(settings["seed_stride"]))
    count = rng.randint(*settings["vertex_count"])
    rotation = rng.uniform(*settings["rotation"])
    profile = size_profile or settings["size_classes"][index % len(settings["size_classes"])]
    rx = rng.uniform(profile[0], profile[1]) * float(size_scale)
    ry = rng.uniform(profile[2], profile[3]) * float(size_scale)
    points = []
    for step in range(count):
        angle = rotation + math.tau * step / count
        broad_coast = 1.0 + settings["broad_coast_amplitude"] * math.sin(angle * settings["broad_coast_frequency"] + rng.uniform(*settings["rotation_jitter"]))
        small_bays = 1.0 + rng.uniform(*settings["small_bays_range"])
        spur = settings["spur_amplitude"] * math.sin(angle * settings["spur_frequency"] + index * settings["spur_index_phase"])
        cove_angle = rotation + math.tau * ((index * settings["cove_index_stride"]) % count) / count
        from_cove = abs((angle - cove_angle + math.pi) % math.tau - math.pi)
        cove = settings["cove_notch_amplitude"] * math.exp(-0.5 * (from_cove / settings["cove_notch_width"]) ** 2)
        reach = max(settings["minimum_variation"], broad_coast * small_bays + spur - cove)
        points.append((cx + math.cos(angle) * rx * reach, cy + math.sin(angle) * ry * reach))
    return points


def grown_mainland(cx, cy, rx, ry, index):
    """The coast of an island with several harbours."""
    rng = random.Random(8419 + index * 187)
    count = rng.randint(22, 30)
    rotation = rng.uniform(-0.12, 0.12)
    points = []
    for step in range(count):
        angle = rotation + math.tau * step / count
        broad_coast = 1.0 + 0.10 * math.sin(angle * 2.0 + index * 0.7)
        bays = 1.0 + rng.uniform(-0.09, 0.09)
        long_inlets = 0.06 * math.sin(angle * 5.0 + index)
        cove_angle = rotation + math.tau * ((index * 11) % count) / count
        from_cove = abs((angle - cove_angle + math.pi) % math.tau - math.pi)
        cove = 0.25 * math.exp(-0.5 * (from_cove / 0.19) ** 2)
        reach = max(0.70, broad_coast * bays + long_inlets - cove)
        points.append((cx + math.cos(angle) * rx * reach, cy + math.sin(angle) * ry * reach))
    return points


def grown_cay(cx, cy, index):
    rng = random.Random(42137 + index * 613)
    count = rng.randint(7, 11)
    rotation = rng.uniform(0.0, math.tau)
    rx = rng.uniform(62.0, 118.0)
    ry = rng.uniform(48.0, 91.0)
    points = []
    for step in range(count):
        angle = rotation + math.tau * step / count
        reach = rng.uniform(0.76, 1.22)
        reach += 0.08 * math.sin(angle * 3.0 + index)
        points.append((cx + math.cos(angle) * rx * reach, cy + math.sin(angle) * ry * reach))
    return points


def grown_reef(config, cx, cy, rx, ry, rotation, seed):
    rng = random.Random(seed)
    count = config["polygon_vertex_count"]
    points = []
    for step in range(count):
        angle = rotation + math.tau * step / count
        wave = math.sin(angle * config["polygon_wave_frequency"] + seed * config["polygon_seed_phase_scale"])
        reach = 1.0 + config["polygon_base_irregularity"] * wave + rng.uniform(-config["polygon_random_irregularity"], config["polygon_random_irregularity"])
        points.append((cx + math.cos(angle) * rx * reach, cy + math.sin(angle) * ry * reach))
    return points


def shore_towards(outline, cx, cy, bearing):
    """Where a line drawn from the middle of an island on this bearing comes to the sea."""
    angle = math.radians(bearing)
    dx, dy = math.cos(angle), math.sin(angle)
    nearest = shore = None
    for index, (ax, ay) in enumerate(outline):
        bx, by = outline[(index + 1) % len(outline)]
        edge_x, edge_y = bx - ax, by - ay
        denominator = dx * edge_y - dy * edge_x
        if abs(denominator) < 1e-9:
            continue
        distance = ((ax - cx) * edge_y - (ay - cy) * edge_x) / denominator
        along = ((ax - cx) * dy - (ay - cy) * dx) / denominator
        if distance < 0.0 or along < -1e-8 or along > 1.0 + 1e-8:
            continue
        if nearest is None or distance < nearest:
            nearest, shore = distance, (cx + dx * distance, cy + dy * distance)
    return shore or max(outline, key=lambda point: (point[0] - cx) * dx + (point[1] - cy) * dy)


def middle_of(outline):
    return sum(x for x, _ in outline) / len(outline), sum(y for _, y in outline) / len(outline)


def near_or_inside(x, y, outline, clearance):
    return point_in_polygon((x, y), outline) or is_near_polygon_edge(x, y, outline, clearance)


def as_points(outline):
    return [(float(x), float(y)) for x, y in outline]


class Archipelago:
    """Everything that stands still on the chart, in the order the game keeps it."""

    def __init__(self, objects):
        self.objects = objects
        self.layout = objects.get("SINGLE_PORT_LAYOUT", {})
        self.generation = objects["WORLD_GENERATION"]
        self.width = float(objects["WORLD_SETTINGS"]["MAP_DESIGN_WIDTH"])
        self.height = float(objects["WORLD_SETTINGS"]["MAP_DESIGN_HEIGHT"])
        self.land, self.harbours, self.shoals = [], [], []
        self.treasure_isles = [TreasureIsle(index, row[1], as_points(row[2])) for index, row in enumerate(objects["STARTING_TREASURE_DATA"])]
        self.add_coasts()
        self.add_mainlands()
        self.add_harbour_islands()
        self.add_cays()
        self.add_faction_harbours()
        self.add_shoals()
        for harbour in self.harbours:
            harbour.land = harbour.land or min(self.land, key=lambda mass: nearest_polygon_edge(*harbour.shore, mass.outline)[1], default=None)

    def add_land(self, kind, key, name, outline, centre, drawn):
        mass = Landmass(kind, key, str(name), outline, (float(centre[0]), float(centre[1])), drawn)
        self.land.append(mass)
        return mass

    def add_coasts(self):
        names = self.objects.get("ISLAND_NAMES", {})
        for index, outline in enumerate(self.objects["BASE_LAND_POLYGONS"]):
            points = as_points(outline)
            self.add_land("coast", index, names.get(str(index), ""), points, middle_of(points), True)
        for index, row in enumerate(self.objects["STARTING_PORT_DATA"]):
            name, x, y, shore_x, shore_y, heading, description = row[:7]
            region, faction = (*row[7:9], "", "")[:2]
            self.harbours.append(Harbour("starting", index, name, float(x), float(y), (float(shore_x), float(shore_y)), float(heading), description, region, faction))

    def add_harbour(self, kind, key, name, mass, bearing, reach, description, region, faction):
        """A harbour goes where its layout puts it on the shore, or else where its bearing from the middle of the island meets the sea."""
        authored = self.layout.get(name, {}).get("shore")
        shore = tuple(authored) if authored else shore_towards(mass.outline, *mass.centre, bearing)
        angle = math.radians(bearing)
        self.harbours.append(Harbour(kind, key, name, shore[0] + math.cos(angle) * reach, shore[1] + math.sin(angle) * reach, shore,
                                     bearing % 360.0, description, region, faction, mass))

    def add_mainlands(self):
        regional = {row[0]: (row[3], row[4], None) for row in self.objects["REGIONAL_PORT_DATA"]}
        of_factions = {row[0]: (row[3], row[4], row[5]) for row in self.objects["FACTION_PORT_DATA"]}
        default = self.objects["FACTION_SETTINGS"]["DEFAULT_FACTION"]
        self.grouped = set()
        for index, group in enumerate(self.objects["MULTI_PORT_ISLAND_GROUPS"]):
            cx, cy = group["center"]
            outline = as_points(group["outline"]) if group.get("outline") else grown_mainland(cx, cy, *group["radius"], index)
            mass = self.add_land("mainland", index, group.get("name", ""), outline, (cx, cy), bool(group.get("outline")))
            for position, (name, bearing) in enumerate(group["ports"]):
                if name not in regional and name not in of_factions:
                    continue
                region, description, faction = regional.get(name) or of_factions[name]
                faction = faction or self.objects["REGIONAL_PORT_FACTIONS"].get(name, default)
                self.add_harbour("grouped", (index, position), name, mass, float(bearing), float(self.generation["regional_port_harbour_length"]), description, region, faction)
                self.grouped.add(name)

    def add_harbour_islands(self):
        default = self.objects["FACTION_SETTINGS"]["DEFAULT_FACTION"]
        for index, (name, cx, cy, region, description) in enumerate(self.objects["REGIONAL_PORT_DATA"]):
            if name in self.grouped:
                continue
            layout = self.layout.get(name, {})
            drawn = layout.get("outline")
            profile = self.generation["abandoned_islands"]["size_profile"] if layout.get("abandoned") else None
            outline = as_points(drawn) if drawn else grown_island(self.generation["regional_island"], cx, cy, index, profile, layout.get("size_scale", 1.0))
            mass = self.add_land("island", name, layout.get("island", ""), outline, (cx, cy), bool(drawn))
            self.add_harbour("regional", index, name, mass, float(layout.get("bearing", (index * GOLDEN_ANGLE) % 360.0)),
                             float(self.generation["regional_port_harbour_length"]), description, region, self.objects["REGIONAL_PORT_FACTIONS"].get(name, default))

    def add_cays(self):
        rng = random.Random(86420)
        names, outlines = self.objects.get("SCATTERED_CAY_NAMES", {}), self.objects.get("SCATTERED_CAY_OUTLINES", {})
        for index, anchor in enumerate(self.objects["SCATTERED_CAY_ANCHORS"]):
            drawn = outlines.get(str(index))
            outline = as_points(drawn) if drawn else self.room_for_cay(*anchor, index, rng)
            if outline:
                self.add_land("cay", index, names.get(str(index), ""), outline, middle_of(outline), bool(drawn))

    def room_for_cay(self, anchor_x, anchor_y, index, rng):
        for _ in range(80):
            cx, cy = anchor_x + rng.uniform(-340.0, 340.0), anchor_y + rng.uniform(-300.0, 300.0)
            if any(near_or_inside(cx, cy, mass.outline, 360.0) for mass in self.land):
                continue
            if any(math.hypot(cx - port.x, cy - port.y) < 720.0 for port in self.harbours):
                continue
            if any(near_or_inside(cx, cy, isle.outline, 340.0) for isle in self.treasure_isles):
                continue
            return grown_cay(cx, cy, index)
        return None

    def add_faction_harbours(self):
        generation = self.generation["faction_ports"]
        skipped = set(generation.get("skip_grouped_ports", [])) | {str(ref[0]) for group in self.objects["MULTI_PORT_ISLAND_GROUPS"] for ref in group.get("ports", []) if ref}
        for index, (name, x, y, region, description, faction) in enumerate(self.objects["FACTION_PORT_DATA"]):
            if name in skipped:
                continue
            layout = self.layout.get(name, {})
            bearing = float(layout.get("bearing", ((100 + index) * GOLDEN_ANGLE) % 360.0))
            drawn = layout.get("outline")
            place = (as_points(drawn), x, y) if drawn else self.room_for_faction_harbour(x, y, bearing, index)
            if place is None:
                continue
            outline, cx, cy = place
            mass = self.add_land("faction island", name, layout.get("island", ""), outline, (cx, cy), bool(drawn))
            self.add_harbour("faction", index, name, mass, bearing, float(generation["harbour_length"]), description, region, faction)

    def room_for_faction_harbour(self, anchor_x, anchor_y, bearing, index):
        rng = random.Random(9900 + index * 137)
        berth = float(self.objects["HARBOUR_GEOMETRY"]["HARBOUR_BERTH_ANCHOR_DISTANCE"]) / float(self.objects["WORLD_SETTINGS"]["WORLD_SCALE"])
        angle = math.radians(bearing)
        for _ in range(900):
            cx, cy = anchor_x + rng.uniform(-650.0, 650.0), anchor_y + rng.uniform(-500.0, 500.0)
            if not (350.0 < cx < self.width - 350.0 and 350.0 < cy < self.height - 350.0):
                continue
            outline = grown_island(self.generation["regional_island"], cx, cy, 100 + index)
            if any(near_or_inside(cx, cy, mass.outline, 520.0) for mass in self.land):
                continue
            if any(math.hypot(cx - port.x, cy - port.y) < 900.0 for port in self.harbours):
                continue
            if any(near_or_inside(cx, cy, isle.outline, 420.0) for isle in self.treasure_isles):
                continue
            if any(near_or_inside(*self.anchorage(port, berth), outline, 35.0) for port in self.harbours):
                continue
            shore = shore_towards(outline, cx, cy, bearing)
            anchorage = (shore[0] + math.cos(angle) * berth, shore[1] + math.sin(angle) * berth)
            if any(near_or_inside(*anchorage, coast, 35.0) for coast in (*(mass.outline for mass in self.land), outline)):
                continue
            return outline, cx, cy
        return None

    @staticmethod
    def anchorage(port, berth):
        dx, dy = port.x - port.shore[0], port.y - port.shore[1]
        length = max(1.0, math.hypot(dx, dy))
        return port.shore[0] + dx / length * berth, port.shore[1] + dy / length * berth

    def add_shoals(self):
        config, names = self.objects["REEF_GENERATION"], self.objects["REEF_NAMES"]
        target = int(self.objects["REEF_TARGET_COUNT"])
        rng = random.Random(config["random_seed"])
        self.coasts = [mass.outline for mass in self.land] + [isle.outline for isle in self.treasure_isles]
        for index, anchor in enumerate(self.objects["REEF_ANCHORS"]):
            if len(self.shoals) >= target:
                return
            drawn = self.objects.get("REEF_OUTLINES", {}).get(str(index))
            shoal = self.drawn_shoal(as_points(drawn), index) if drawn else self.room_for_shoal(anchor, index, config, rng)
            if shoal is not None:
                shoal.name = names[len(self.shoals)] if len(self.shoals) < len(names) else f"Shoal {len(self.shoals) + 1}"
                self.shoals.append(shoal)
        if self.objects["REEF_SIZE_PROFILES"]:
            self.fill_with_shoals(target, config, names, rng)

    @staticmethod
    def drawn_shoal(outline, index):
        xs, ys = [x for x, _ in outline], [y for _, y in outline]
        centre = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        return Shoal(index, "", outline, centre, ((max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2))

    def shoal_size(self, rng):
        profiles = self.objects["REEF_SIZE_PROFILES"]
        profile = profiles[len(self.shoals) % len(profiles)]
        return rng.uniform(profile[0], profile[1]), rng.uniform(profile[2], profile[3])

    def clear_of_everything(self, cx, cy, rx, ry, config):
        size = max(rx, ry)
        if any(near_or_inside(cx, cy, coast, size + config["coast_clearance_margin"]) for coast in self.coasts):
            return False
        if any(math.hypot(cx - port.x, cy - port.y) < size + config["port_clearance_margin"] for port in self.harbours):
            return False
        return all(math.hypot(cx - other.centre[0], cy - other.centre[1]) >= rx + other.radius[0] + config["reef_separation_margin"] for other in self.shoals)

    def room_for_shoal(self, anchor, index, config, rng):
        edge, shore_clearance = config["anchor_world_edge_margin"], config["shoreline_outline_clearance"]
        for attempt in range(config["anchor_attempt_limit"]):
            cx, cy = float(anchor[0]), float(anchor[1])
            if attempt:
                angle = rng.uniform(0.0, math.tau)
                spread = config["anchor_spread_base"] + config["anchor_spread_attempt_scale"] * attempt
                cx = anchor[0] + math.cos(angle) * rng.uniform(0.0, spread)
                cy = anchor[1] + math.sin(angle) * rng.uniform(0.0, spread * config["anchor_y_spread_scale"])
            if not (edge < cx < self.width - edge and edge < cy < self.height - edge):
                continue
            rx, ry = self.shoal_size(rng)
            rotation = rng.uniform(-config["anchor_rotation_range"], config["anchor_rotation_range"])
            seed = config["anchor_polygon_seed_base"] + index * config["anchor_polygon_seed_stride"] + attempt
            outline = grown_reef(config, cx, cy, rx, ry, rotation, seed)
            if not self.clear_of_everything(cx, cy, rx, ry, config):
                continue
            halfway = [((ax + bx) * 0.5, (ay + by) * 0.5) for (ax, ay), (bx, by) in zip(outline, outline[1:] + outline[:1])]
            if any(near_or_inside(x, y, coast, shore_clearance) for x, y in (*outline, *halfway) for coast in self.coasts):
                continue
            if any(near_or_inside(port.x, port.y, outline, config["anchor_port_outline_clearance"]) for port in self.harbours):
                continue
            return Shoal(index, "", outline, (cx, cy), (rx, ry), False)
        return None

    def fill_with_shoals(self, target, config, names, rng):
        """Scatter more reefs over the open sea until there are as many as the world asks for."""
        edge, attempt = config["filler_world_edge_margin"], 0
        while len(self.shoals) < target and attempt < config["filler_attempt_limit"]:
            attempt += 1
            cx, cy = rng.uniform(edge, self.width - edge), rng.uniform(edge, self.height - edge)
            rx, ry = self.shoal_size(rng)
            rotation = rng.uniform(-config["filler_rotation_range"], config["filler_rotation_range"])
            outline = grown_reef(config, cx, cy, rx, ry, rotation, config["filler_polygon_seed_base"] + attempt)
            if not self.clear_of_everything(cx, cy, rx, ry, config):
                continue
            if any(near_or_inside(x, y, coast, config["shoreline_outline_clearance"]) for coast in self.coasts for x, y in outline):
                continue
            if any(math.hypot(port.x - cx, port.y - cy) < max(rx, ry) + config["filler_port_clearance_margin"] for port in self.harbours):
                continue
            name = names[len(self.shoals) % len(names)] if names else f"Shoal {len(self.shoals) + 1}"
            self.shoals.append(Shoal(None, name, outline, (cx, cy), (rx, ry), False))
