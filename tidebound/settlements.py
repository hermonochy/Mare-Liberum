"""Town planning: streets, squares, houses, forts and fields laid out behind a harbour."""
import math
import random
import zlib

from .geometry import nearest_polygon_edge, point_in_polygon
from .port_services import DERELICT_FACTION
from .world_data import FACTION_SETTINGS, PORT_SETTLEMENT_PROFILES, SETTLEMENT_GENERATION, SETTLEMENT_PROFILES

PLAN = SETTLEMENT_GENERATION
ORDERLY_LAYOUTS = {"company_quarter", "warehouse"}
STREET_STEP = 24.0


def rectangle(centre, angle, length, width):
    """Corners of a rectangle, starting with one of its long sides."""
    cosine, sine = math.cos(angle), math.sin(angle)
    return [
        (centre[0] + cosine * a - sine * b, centre[1] + sine * a + cosine * b)
        for a, b in ((-length / 2, -width / 2), (length / 2, -width / 2), (length / 2, width / 2), (-length / 2, width / 2))
    ]


def rectangles_overlap(first, second):
    """Separating axis test for two rectangles."""
    for shape in (first, second):
        for (ax, ay), (bx, by) in zip(shape[:2], shape[1:3]):
            nx, ny = ay - by, bx - ax
            near = [x * nx + y * ny for x, y in first]
            far = [x * nx + y * ny for x, y in second]
            if max(near) < min(far) or max(far) < min(near):
                return False
    return True


def settlement_profile(port):
    default = SETTLEMENT_PROFILES[FACTION_SETTINGS["DEFAULT_FACTION"]]
    return PORT_SETTLEMENT_PROFILES.get(port.name, SETTLEMENT_PROFILES.get(port.faction, default))


class TownPlanner:
    """Plans one town in its own frame: depth runs inland from the back of the quay, and across runs beside the shore."""

    def __init__(self, port, harbour, land, neighbours=()):
        self.port, self.harbour, self.land = port, harbour, land
        self.profile = settlement_profile(port)
        self.chance = random.Random(zlib.crc32(f"town:{port.name}".encode("utf-8")))
        self.derelict = port.faction == DERELICT_FACTION
        self.orderly = self.profile["layout"] in ORDERLY_LAYOUTS
        self.wealth = max(0.0, min(1.0, float(port.local_prosperity) / 100.0))
        self.wander = PLAN["street_wander"]["orderly" if self.orderly else "cove" if self.profile["layout"] == "cove" else "organic"]
        self.phases = [self.chance.uniform(0.0, math.tau) for _ in range(4)]
        self.neighbours = [(town["center"], town["radius"]) for town in neighbours]
        fronts = [front for front, _ in harbour.quay] or [(port.shore_x, port.shore_y)]
        backs = [back for _, back in harbour.quay] or [(port.shore_x - harbour.axis[0] * 40.0, port.shore_y - harbour.axis[1] * 40.0)]
        middle = len(backs) // 2
        self.origin = backs[middle]
        self.quay_half = max(60.0, math.dist(fronts[0], fronts[-1]) / 2)
        self.quay_outline = harbour.quay_outline
        self.streets, self.lanes, self.buildings, self.fields, self.stalls, self.plaza = [], [], [], [], [], []
        self.taken = []
        for battery in harbour.batteries:
            corners = [battery[0], battery[-3], battery[-2], battery[-1]]
            middle = sum(x for x, _ in corners) / 4, sum(y for _, y in corners) / 4
            self.taken.append((middle, math.dist(middle, corners[0]), corners))
        target = self.chance.randint(*self.profile["buildings"])
        self.target = max(5, round(target * (PLAN["sparsest"] + (PLAN["densest"] - PLAN["sparsest"]) * self.wealth)))

    def at(self, depth, across, warped=True):
        if warped:
            first, second, third, fourth = self.phases
            shift = math.sin(across / 150.0 + first) + 0.6 * math.sin(depth / 90.0 + second)
            slide = math.sin(depth / 130.0 + third) + 0.5 * math.sin(across / 110.0 + fourth)
            depth, across = depth + shift * self.wander, across + slide * self.wander
        inland, beside = self.harbour.axis, self.harbour.perpendicular
        return (self.origin[0] - inland[0] * depth + beside[0] * across, self.origin[1] - inland[1] * depth + beside[1] * across)

    def is_buildable(self, points, setback):
        for x, y in points:
            if not point_in_polygon((x, y), self.land) or nearest_polygon_edge(x, y, self.land)[1] < setback:
                return False
            if any(math.hypot(x - centre[0], y - centre[1]) < radius for centre, radius in self.neighbours):
                return False
        return True

    def plan(self):
        self.lay_streets()
        centre = self.place_square()
        if int(self.port.cannon_count) >= PLAN["guns_for_a_fort"] or self.profile["special"] == "fort":
            self.place_fort()
        self.place_landmarks(centre)
        self.place_warehouses()
        self.fill_lots(centre)
        self.trim_streets()
        reach = max((math.dist(centre, building["center"]) for building in self.buildings), default=120.0)
        if not self.derelict:
            self.lay_fields(centre, reach)
        wall = self.wall_round(reach) if self.profile["walled"] and not self.derelict else []
        self.buildings.sort(key=lambda building: building["center"][1])
        return {
            "port": self.port.name, "style": self.profile["style"], "layout": self.profile["layout"],
            "derelict": self.derelict, "center": centre, "radius": reach + 30.0, "shore": (self.port.shore_x, self.port.shore_y),
            "roads": self.streets, "lanes": self.lanes, "plaza": self.plaza, "stalls": self.stalls, "town_wall": wall,
            "fields": self.fields, "buildings": self.buildings, "island_polygon": self.land,
        }

    def lay_streets(self):
        spacing, half = PLAN["block_depth"], self.quay_half * 0.9 + PLAN["street_length"] * (0.4 + 0.6 * self.wealth)
        rows = max(2, min(5, round(self.target / PLAN["buildings_per_row"])))
        self.square_depth = PLAN["front_street_depth"] + spacing * (1.0 if rows < 4 else 1.5)
        self.add_street([(depth, 0.0) for depth in self.steps(-16.0, PLAN["front_street_depth"] + spacing * (rows - 0.4))])
        for row in range(rows):
            depth = PLAN["front_street_depth"] + spacing * row
            reach = half * (1.0 - 0.17 * row) * self.chance.uniform(0.86, 1.1)
            for side in (-1, 1):
                self.add_street([(depth, side * across) for across in self.steps(0.0, reach * self.chance.uniform(0.84, 1.0))])
        for side in (-1, 1):
            across = PLAN["lane_spacing"]
            while across < half * 0.86:
                first = self.chance.randrange(max(1, rows - 1))
                last = self.chance.randint(first + 1, rows - 1) if rows > 1 else first
                begin, end = (PLAN["front_street_depth"] + spacing * row for row in (first, last))
                self.add_street([(depth, side * across) for depth in self.steps(begin, end)], lane=True)
                across += PLAN["lane_spacing"] * self.chance.uniform(0.84, 1.25)
        depth = PLAN["front_street_depth"] + spacing * (rows - 0.4)
        self.add_street([(depth + step * STREET_STEP, self.wander * 1.4 * step) for step in range(13)], lane=True)

    @staticmethod
    def steps(start, stop):
        count = max(1, round(abs(stop - start) / STREET_STEP))
        return [start + (stop - start) * step / count for step in range(count + 1)]

    def add_street(self, route, lane=False):
        """Lay as much of a street as stands on dry ground."""
        line = []
        for depth, across in route:
            point = self.at(depth, across)
            if depth > 0.0 and not self.is_buildable([point], PLAN["street_setback"]):
                break
            line.append(point)
        if len(line) > 1:
            (self.lanes if lane else self.streets).append(line)

    def place_square(self):
        """The market square, on the main street if there is room there."""
        for depth in (self.square_depth, PLAN["front_street_depth"], 30.0):
            centre = self.at(depth, 0.0)
            if self.is_buildable([centre], 40.0):
                break
        size = PLAN["square_size"] * (0.72 + 0.5 * self.wealth)
        self.plaza = [] if self.target < 12 or not self.is_buildable([centre], size) else [
            (centre[0] + math.cos(angle) * size * stretch, centre[1] + math.sin(angle) * size * stretch)
            for index in range(12) for angle in [math.tau * index / 12]
            for stretch in [1.0 if self.orderly else self.chance.uniform(0.88, 1.1)]
        ]
        self.square_size = size if self.plaza else 12.0
        if self.plaza and not self.derelict:
            for index in range(round(3 + 6 * self.wealth)):
                angle = math.tau * index / 9 + self.chance.uniform(-0.16, 0.16)
                spot = (centre[0] + math.cos(angle) * size * 0.6, centre[1] + math.sin(angle) * size * 0.6)
                self.stalls.append((rectangle(spot, angle + math.pi / 2, 12.0, 8.0), self.chance.randrange(4)))
        return centre

    def heading_inland(self):
        return math.atan2(-self.harbour.axis[1], -self.harbour.axis[0])

    def place_fort(self):
        size = PLAN["fort_size"] * (0.8 + 0.3 * min(1.0, self.port.cannon_count / 12.0))
        sides = [1, -1]
        self.chance.shuffle(sides)
        for side in sides:
            for across in (self.quay_half + 96.0, self.quay_half + 40.0, self.quay_half + 160.0):
                for depth in (28.0, 64.0, 110.0):
                    footprint = rectangle(self.at(depth, side * across, False), self.heading_inland(), size, size)
                    if self.add_building(footprint, "fort", setback=30.0):
                        return

    def place_landmarks(self, centre):
        special = self.profile["special"]
        landmarks = ["church"] if self.target >= 14 and self.profile["layout"] != "cove" else []
        landmarks += [special] if special not in {"fort", "warehouse", "church"} else []
        landmarks += ["office"] if self.target >= 12 else []
        landmarks += ["ropewalk"] if (self.port.services or {}).get("outfitter") and self.wealth > 0.5 else []
        for kind in landmarks:
            length, width = (self.chance.uniform(*bounds) for bounds in PLAN["building_sizes"][kind])
            self.place_near(centre, kind, length, width)

    def place_near(self, centre, kind, length, width):
        inland = self.heading_inland()
        for ring in range(7):
            for turn in range(8):
                facing = inland + math.pi / 4 * turn + (self.chance.uniform(-0.1, 0.1) if not self.orderly else 0.0)
                reach = self.square_size + 10.0 + width / 2 + ring * 26.0
                spot = (centre[0] + math.cos(facing) * reach, centre[1] + math.sin(facing) * reach)
                if self.add_building(rectangle(spot, facing + math.pi / 2, length, width), kind):
                    return True
        return False

    def place_warehouses(self):
        """Stores along the back of the quay, gable end to the water or broadside on."""
        if self.derelict or not self.harbour.quay:
            count = 2
        else:
            count = round((6 if self.profile["layout"] == "warehouse" else 3.5) * (0.5 + self.wealth) * self.quay_half / 200.0)
        room = max(1, int(self.quay_half * 2 // PLAN["warehouse_spacing"]))
        places = [(-self.quay_half + (index + 0.5) * self.quay_half * 2 / room) for index in range(room)]
        places = sorted((across for across in places if abs(across) > 30.0), key=abs)[:count]
        beside = math.atan2(self.harbour.perpendicular[1], self.harbour.perpendicular[0])
        for across in places:
            length, width = (self.chance.uniform(*bounds) for bounds in PLAN["building_sizes"]["warehouse"])
            self.add_building(rectangle(self.at(width / 2 + 6.0, across, False), beside, length, width), "warehouse", setback=2.0)

    def fill_lots(self, centre):
        lots = []
        for street, half_width in [(line, PLAN["street_width"] / 2) for line in self.streets] + [(line, PLAN["lane_width"] / 2) for line in self.lanes]:
            for side in (-1, 1):
                lots.extend(self.lots_along(street, half_width, side))
        lots.sort(key=lambda lot: math.dist(lot[0], centre) + self.chance.uniform(0.0, PLAN["sprawl"]))
        kinds = PLAN["building_kinds"]["warehouse" if self.profile["layout"] == "warehouse" else "default"]
        names, weights = list(kinds), list(kinds.values())
        for spot, angle, side, half_width in lots:
            if len(self.buildings) >= self.target:
                break
            kind = self.chance.choices(names, weights)[0]
            length, width = (self.chance.uniform(*bounds) for bounds in PLAN["building_sizes"][kind])
            back = half_width + PLAN["front_garden"] + width / 2
            middle = (spot[0] - math.sin(angle) * back * side, spot[1] + math.cos(angle) * back * side)
            lean = 0.0 if self.orderly else self.chance.gauss(0.0, PLAN["crookedness"])
            if self.add_building(rectangle(middle, angle + lean, length, width), kind):
                self.add_wing_and_yard(self.buildings[-1], angle + lean, side, length, width)

    def trim_streets(self):
        """Take up the ends of any street that nobody came to live on."""
        for group in (self.streets, self.lanes):
            kept = []
            for street in group:
                lived_in = [index for index, point in enumerate(street)
                            if any(math.dist(point, building["center"]) < building["radius"] + 26.0 for building in self.buildings)]
                if lived_in:
                    kept.append(street[:min(len(street), lived_in[-1] + 2)])
            group[:] = [street for street in kept if len(street) > 1]

    def lots_along(self, street, half_width, side):
        travelled = self.chance.uniform(6.0, 22.0)
        passed = 0.0
        for start, end in zip(street, street[1:]):
            span = math.dist(start, end)
            angle = math.atan2(end[1] - start[1], end[0] - start[0])
            while travelled <= passed + span:
                amount = (travelled - passed) / max(span, 0.01)
                yield (start[0] + (end[0] - start[0]) * amount, start[1] + (end[1] - start[1]) * amount), angle, side, half_width
                travelled += self.chance.uniform(*PLAN["lot_frontage"])
            passed += span

    def add_wing_and_yard(self, building, angle, side, length, width):
        behind = (-math.sin(angle) * side, math.cos(angle) * side)
        along = (math.cos(angle), math.sin(angle))
        x, y = building["center"]
        if building["kind"] in {"house", "townhouse", "tavern"} and self.chance.random() < PLAN["wing_chance"]:
            end = self.chance.choice((-1, 1)) * (length / 2 - width * 0.38)
            reach = width * 0.72
            building["wing"] = rectangle((x + along[0] * end + behind[0] * reach, y + along[1] * end + behind[1] * reach), angle + math.pi / 2, width * 0.95, width * 0.72)
        if building["kind"] in {"house", "cottage", "townhouse"} and self.chance.random() < PLAN["yard_chance"]:
            reach = width / 2 + 11.0
            yard = rectangle((x + behind[0] * reach, y + behind[1] * reach), angle, length * 0.94, 18.0)
            if self.is_buildable(yard, 20.0) and not self.is_taken(yard, 2.0, apart_from=building):
                building["yard"] = yard

    def add_building(self, footprint, kind, setback=None):
        setback = PLAN["coastal_setback"] if setback is None else setback
        if not self.is_buildable(footprint, setback) or self.is_taken(footprint, PLAN["building_gap"]) or self.blocks_street(footprint, kind):
            return False
        centre = (sum(x for x, _ in footprint) / 4, sum(y for _, y in footprint) / 4)
        radius = math.dist(centre, footprint[0])
        self.buildings.append({
            "center": centre, "footprint": footprint, "kind": kind, "radius": radius,
            "facade": self.chance.choice(self.profile["facades"]), "roof": self.chance.choice(self.profile["roofs"]),
            "ruined": self.derelict and self.chance.random() < PLAN["ruined_chance"],
        })
        self.taken.append((centre, radius, footprint))
        return True

    def is_taken(self, footprint, gap, apart_from=None):
        centre = (sum(x for x, _ in footprint) / 4, sum(y for _, y in footprint) / 4)
        radius = math.dist(centre, footprint[0]) + gap
        grown = [(centre[0] + (x - centre[0]) * (1 + gap / radius), centre[1] + (y - centre[1]) * (1 + gap / radius)) for x, y in footprint]
        if any(point_in_polygon(point, self.quay_outline) for point in grown if len(self.quay_outline) > 2):
            return True
        if self.plaza_blocks(centre, radius):
            return True
        return any(
            math.dist(centre, other) < radius + reach and rectangles_overlap(grown, shape)
            for other, reach, shape in self.taken if apart_from is None or shape is not apart_from["footprint"]
        )

    def plaza_blocks(self, centre, radius):
        if not self.plaza:
            return False
        middle = (sum(x for x, _ in self.plaza) / len(self.plaza), sum(y for _, y in self.plaza) / len(self.plaza))
        return math.dist(middle, centre) < self.square_size + radius * 0.62

    def blocks_street(self, footprint, kind):
        centre = (sum(x for x, _ in footprint) / 4, sum(y for _, y in footprint) / 4)
        reach = math.dist(centre, footprint[0])
        for lines, width in ((self.streets, PLAN["street_width"]), (self.lanes, PLAN["lane_width"])):
            for line in lines:
                for start, end in zip(line, line[1:]):
                    for step in range(3):
                        x, y = start[0] + (end[0] - start[0]) * step / 3, start[1] + (end[1] - start[1]) * step / 3
                        if math.hypot(x - centre[0], y - centre[1]) < reach + width and (
                                point_in_polygon((x, y), footprint) or nearest_polygon_edge(x, y, footprint)[1] < width / 2):
                            return True
        return False

    def lay_fields(self, centre, reach):
        wanted = round(PLAN["fields"] * (0.4 + self.wealth) * (0.3 if self.profile["layout"] == "cove" else 1.0))
        for _ in range(wanted * 14):
            if len(self.fields) >= wanted:
                return
            facing = self.heading_inland() + self.chance.gauss(0.0, 0.95)
            distance = reach * self.chance.uniform(0.92, 1.55) + 30.0
            spot = (centre[0] + math.cos(facing) * distance, centre[1] + math.sin(facing) * distance)
            length, width = (self.chance.uniform(*bounds) for bounds in PLAN["field_size"])
            plot = rectangle(spot, facing + self.chance.choice((0.0, math.pi / 2)) + self.chance.uniform(-0.12, 0.12), length, width)
            if self.is_buildable(plot, 34.0) and not self.is_taken(plot, 7.0) and not self.blocks_street(plot, "field"):
                self.fields.append((plot, self.chance.randrange(4)))
                middle = (sum(x for x, _ in plot) / 4, sum(y for _, y in plot) / 4)
                self.taken.append((middle, math.dist(middle, plot[0]), plot))

    def wall_round(self, reach):
        """A landward wall from shore to shore, with the main street passing through it."""
        depth, half = 0.0, 0.0
        inland, beside = self.harbour.axis, self.harbour.perpendicular
        for building in self.buildings:
            for x, y in building["footprint"]:
                dx, dy = x - self.origin[0], y - self.origin[1]
                depth = max(depth, -(dx * inland[0] + dy * inland[1]))
                half = max(half, abs(dx * beside[0] + dy * beside[1]))
        depth, half = depth + 26.0, half + 26.0
        line = []
        for index in range(19):
            angle = math.pi * index / 18
            across, inward = -math.cos(angle), math.sin(angle)
            point = self.at(math.copysign(abs(inward) ** 0.55, inward) * depth, math.copysign(abs(across) ** 0.55, across) * half, False)
            if self.is_buildable([point], 10.0):
                line.append(point)
        return line if len(line) >= 15 else []


def build_port_settlement(port, harbour, land, neighbours=()):
    if land is None:
        shore = (port.shore_x, port.shore_y)
        return {"port": port.name, "derelict": False, "center": shore, "radius": 0.0, "shore": shore, "roads": [], "lanes": [], "plaza": [], "stalls": [],
                "town_wall": [], "fields": [], "buildings": [], "island_polygon": None}
    return TownPlanner(port, harbour, land, neighbours).plan()
