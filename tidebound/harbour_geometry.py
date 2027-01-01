"""The shapes harbours are built in.

Every kind of harbour is laid out in its own frame: along runs out to sea from the shore point, across runs beside
the shore. All of them keep the water on that axis open, so that a ship can always be brought straight in.
"""
import math
import random
import zlib
from dataclasses import dataclass, field

from .geometry import nearest_polygon_edge, point_in_polygon
from .port_services import DERELICT_FACTION
from .world_data import FACTION_SETTINGS, HARBOUR_GEOMETRY
from .world_format import HARBOUR_KINDS

HARBOUR_BERTH_ANCHOR_DISTANCE = HARBOUR_GEOMETRY["HARBOUR_BERTH_ANCHOR_DISTANCE"]
SHIP_ROOM = 34.0
BERTH_CLEARANCE = 27.0
COLUMN = 20.0
QUAY_DEPTH = 52.0
MOLE_WIDTH = 20.0
PIER_WIDTH = 15.0
DEFAULT_REACH = 205.0
GUN_SPACING = 23.0
BATTERY_DEPTH = 40.0
BATTERY_GUNS = 8


@dataclass
class HarbourLayout:
    kind: str
    axis: tuple
    perpendicular: tuple
    front: float
    anchor: tuple
    reach: float
    end_distance: float
    half_width: float
    berths: list = field(default_factory=list)
    quay: list = field(default_factory=list)
    moles: list = field(default_factory=list)
    piers: list = field(default_factory=list)
    hulks: list = field(default_factory=list)
    heads: list = field(default_factory=list)
    buoys: list = field(default_factory=list)
    boats: list = field(default_factory=list)
    cranes: list = field(default_factory=list)
    guns: list = field(default_factory=list)
    batteries: list = field(default_factory=list)
    slipway: tuple = ()

    @property
    def quay_outline(self):
        return [front for front, _ in self.quay] + [back for _, back in reversed(self.quay)]

    @property
    def collision_polygons(self):
        quay = [self.quay_outline] if len(self.quay) > 1 else []
        return [*quay, *self.moles, *self.piers, *self.hulks]


class HarbourFrame:
    """Places things by distance out to sea and along the shore."""

    def __init__(self, port, land=None):
        dx, dy = float(port.x) - float(port.shore_x), float(port.y) - float(port.shore_y)
        length = max(1.0, math.hypot(dx, dy))
        self.origin = (float(port.shore_x), float(port.shore_y))
        self.axis = (dx / length, dy / length)
        self.perpendicular = (-self.axis[1], self.axis[0])
        self.heading = math.degrees(math.atan2(self.axis[1], self.axis[0])) % 360.0
        self.land = land

    def place(self, along, across):
        return (self.origin[0] + self.axis[0] * along + self.perpendicular[0] * across,
                self.origin[1] + self.axis[1] * along + self.perpendicular[1] * across)

    def local(self, x, y):
        dx, dy = x - self.origin[0], y - self.origin[1]
        return dx * self.axis[0] + dy * self.axis[1], dx * self.perpendicular[0] + dy * self.perpendicular[1]

    def shore_at(self, across):
        """How far out the shore runs at this distance along it, or None where there is no shore to build on."""
        if not self.land:
            return 0.0
        crossings = []
        points = [self.local(x, y) for x, y in self.land]
        for (start_along, start_across), (end_along, end_across) in zip(points, points[1:] + points[:1]):
            if (start_across > across) != (end_across > across):
                amount = (across - start_across) / (end_across - start_across)
                crossings.append(start_along + (end_along - start_along) * amount)
        crossings.sort(reverse=True)
        return min((along for along in crossings[::2] if abs(along) < 420.0), key=abs, default=None)

    def band(self, route, width):
        """Quads following a line of (along, across) points."""
        return [band_between(self.place(*start), self.place(*end), width) for start, end in zip(route, route[1:])]


def band_between(start, end, width):
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = max(1.0, math.hypot(dx, dy))
    px, py = -dy / length * width * 0.5, dx / length * width * 0.5
    return [(start[0] + px, start[1] + py), (end[0] + px, end[1] + py), (end[0] - px, end[1] - py), (start[0] - px, start[1] - py)]


def curve(points, steps=4):
    """A smooth line through (along, across) points."""
    padded = [points[0], *points, points[-1]]
    line = []
    for a, b, c, d in zip(padded, padded[1:], padded[2:], padded[3:]):
        for step in range(steps):
            t = step / steps
            line.append(tuple(
                0.5 * (2 * q + (r - p) * t + (2 * p - 5 * q + 4 * r - s) * t * t + (3 * q - p - 3 * r + s) * t ** 3)
                for p, q, r, s in zip(a, b, c, d)
            ))
    return [*line, points[-1]]


def harbour_kind_for(port):
    """The sort of harbour that a place like this would have built."""
    if port.harbour in HARBOUR_KINDS:
        return port.harbour
    settings = FACTION_SETTINGS
    wealth = float(port.local_prosperity)
    leaning = zlib.crc32(port.name.encode("utf-8")) % 2
    if port.faction == DERELICT_FACTION:
        return "ruins"
    if port.faction == settings["PIRATE_FACTION"]:
        return "cove"
    if wealth < 42.0:
        return "jetty"
    if port.faction in settings["NAVAL_FACTIONS"]:
        if wealth >= 74.0:
            return "basin"
        return ("haven", "crescent", "basin", "waterfront")[zlib.crc32(port.name.encode("utf-8")) % (4 if wealth >= 52.0 else 2)]
    if port.faction in settings["TRADE_FACTIONS"]:
        return "waterfront" if wealth >= 58.0 or leaning else "piers"
    if wealth >= 80.0:
        return "crescent"
    return "piers" if wealth >= 60.0 else ("jetty", "piers")[leaning]


def nearest_land(port, land_polygons):
    if not land_polygons:
        return None
    return min(land_polygons, key=lambda polygon: nearest_polygon_edge(port.shore_x, port.shore_y, polygon)[1])


class HarbourBuilder:
    """Draws up one harbour. Each kind is a method that adds quays, moles, piers and berths."""

    def __init__(self, port, land_polygons=None):
        self.port = port
        self.land = nearest_land(port, land_polygons)
        self.frame = HarbourFrame(port, self.land)
        self.chance = random.Random(zlib.crc32(f"harbour:{port.name}".encode("utf-8")))
        self.size = 0.86 + 0.28 * max(0.0, min(1.0, float(port.local_prosperity) / 100.0))
        near = [along for across in range(-120, 121, 20) if (along := self.frame.shore_at(across)) is not None]
        self.front = max(4.0, min(110.0, max(near, default=0.0) + 10.0))
        self.berths = []
        self.parts = {name: [] for name in ("quay", "moles", "piers", "hulks", "heads", "buoys", "boats", "cranes", "guns", "batteries")}
        self.slipway = ()
        self.wall_lines, self.pier_lines = [], []
        self.quay_reach = {-1: 0.0, 1: 0.0}

    def build(self):
        kind = harbour_kind_for(self.port)
        anchor_along, end, half_width = getattr(self, f"build_{kind}")()
        self.furnish(kind)
        layout = HarbourLayout(
            kind, self.frame.axis, self.frame.perpendicular, self.front, self.frame.place(anchor_along, 0.0),
            DEFAULT_REACH, end, half_width, slipway=self.slipway, **self.parts,
        )
        walls = layout.collision_polygons
        layout.berths = [berth for berth in self.berths if self.is_open_water(berth, walls)] or [(*layout.anchor, self.frame.heading)]
        return layout

    def is_open_water(self, berth, walls):
        x, y, _ = berth
        if self.land and (point_in_polygon((x, y), self.land) or nearest_polygon_edge(x, y, self.land)[1] < BERTH_CLEARANCE):
            return False
        return not any(point_in_polygon((x, y), wall) or nearest_polygon_edge(x, y, wall)[1] < BERTH_CLEARANCE - 4.0 for wall in walls)

    def build_basin(self):
        reach = 300.0 * self.size
        self.lay_quay(225.0 * self.size)
        for side in (-1, 1):
            self.lay_mole([(None, side * 322.0), (self.front + reach * 0.55, side * 362.0), (self.front + reach * 0.98, side * 292.0),
                           (self.front + reach * 1.12, side * 158.0)])
        for across in (-148.0, 0.0, 148.0):
            self.lay_pier(across * self.size, 112.0)
        for side in (-1, 1):
            self.moor(self.front + 128.0, side * 300.0)
        return self.front + 112.0 + 92.0, self.front + reach * 1.12 + 14.0, 340.0

    def build_crescent(self):
        side = self.chance.choice((-1, 1))
        reach = 318.0 * self.size
        self.lay_quay(205.0 * self.size)
        self.lay_mole([(None, side * 300.0), (self.front + reach * 0.5, side * 352.0), (self.front + reach * 0.92, side * 282.0),
                       (self.front + reach * 1.1, side * 128.0)])
        self.lay_mole([(None, -side * 268.0), (self.front + 74.0, -side * 292.0), (self.front + 138.0, -side * 284.0)])
        for across, length in ((-132.0, 96.0), (0.0, 132.0), (132.0, 108.0)):
            self.lay_pier(across * self.size, length)
        self.moor(self.front + 150.0, side * 262.0)
        self.moor(self.front + 232.0, side * 232.0)
        return self.front + 132.0 + 92.0, self.front + reach * 1.1, 300.0

    def build_haven(self):
        reach = 296.0 * self.size
        self.lay_quay(196.0 * self.size)
        for side in (-1, 1):
            self.lay_mole([(None, side * 278.0), (self.front + reach, side * 186.0)])
        for side in (-1, 1):
            self.lay_pier(side * 92.0 * self.size, 118.0)
        self.moor(self.front + 200.0, -168.0)
        self.moor(self.front + 200.0, 168.0)
        self.moor(self.front + 64.0, 0.0)
        return self.front + 118.0 + 88.0, self.front + reach + 12.0, 262.0

    def build_waterfront(self):
        half = self.lay_quay(330.0 * self.size)
        for side, edge in zip((-1, 1), half):
            if self.lay_pier(side * max(150.0, edge - 12.0), 92.0, berths=False):
                self.parts["heads"].append(self.frame.place(self.front + 86.0, side * max(150.0, edge - 12.0)))
        room = [edge - 62.0 for edge in half]
        count = max(3, int((room[0] + room[1]) // 88.0) + 1)
        for index in range(count):
            across = -room[0] + (room[0] + room[1]) * index / (count - 1)
            self.moor(self.front + SHIP_ROOM, across, 90.0 if index % 2 else 270.0)
        return self.front + 168.0, self.front + 210.0, max(half)

    def build_piers(self):
        self.lay_quay(216.0 * self.size, depth=40.0)
        built = {}
        for index, across in enumerate((-222.0, -74.0, 74.0, 222.0)):
            length = (150.0 + 54.0 * self.chance.random() + (26.0 if index in (1, 2) else 0.0)) * self.size
            if self.lay_pier(across * self.size, length):
                built[across * self.size] = length
        longest = max(built.values(), default=0.0)
        self.parts["heads"] = [self.frame.place(self.front + built[across] - 6.0, across) for across in {min(built), max(built)}] if built else []
        return self.front + longest + 84.0, self.front + longest + 100.0, 260.0

    def build_jetty(self):
        self.lay_quay(84.0, depth=34.0)
        length = 214.0 * self.size
        self.lay_pier(0.0, length, berths=False)
        self.parts["piers"].append(band_between(self.frame.place(self.front + length - 4.0, 0.0), self.frame.place(self.front + length + 34.0, 0.0), 33.0))
        self.parts["heads"].append(self.frame.place(self.front + length + 24.0, 0.0))
        for side in (-1, 1):
            self.moor(self.front + length - 24.0, side * 41.0)
            self.moor(self.front + length - 108.0, side * 41.0)
            self.moor(self.front + length - 20.0, side * 128.0, buoy=True)
        return self.front + length + 118.0, self.front + length + 130.0, 170.0

    def build_cove(self):
        longest = 0.0
        for index, across in enumerate((-182.0, -24.0, 148.0)):
            base = self.frame.shore_at(across)
            if base is None or base > self.front + 90.0:
                continue
            lean = self.chance.uniform(-30.0, 30.0)
            first, second = self.chance.uniform(62.0, 92.0), self.chance.uniform(62.0, 104.0)
            route = [(base - 26.0, across), (base + first, across + lean * 0.3), (base + first + second, across + lean)]
            self.parts["piers"].extend(self.frame.band(route, 12.0))
            tip = base + first + second
            longest = max(longest, tip)
            for side in (-1, 1):
                self.moor(tip - 32.0, across + lean * 0.8 + side * 36.0, self.chance.uniform(-7.0, 7.0))
            self.parts["heads"].append(self.frame.place(tip, across + lean))
        side = self.chance.choice((-1, 1))
        hulk = (max(longest, self.front + 130.0) - 18.0, side * 262.0)
        self.parts["hulks"].append(self.hull_outline(*hulk, self.chance.uniform(-30.0, 30.0), 47.0))
        self.moor(hulk[0], side * 196.0, buoy=True)
        return max(longest, self.front + 130.0) + 96.0, max(longest, self.front + 130.0) + 108.0, 250.0

    def build_ruins(self):
        across = self.chance.uniform(-70.0, -36.0)
        base = self.frame.shore_at(across) or 0.0
        for start, stop in ((-22.0, 46.0), (58.0, 84.0), (104.0, 118.0)):
            self.parts["piers"].append(band_between(self.frame.place(base + start, across), self.frame.place(base + stop, across + stop * 0.05), 13.0))
        other = self.frame.shore_at(118.0)
        if other is not None and other < self.front + 70.0:
            self.parts["piers"].append(band_between(self.frame.place(other - 20.0, 118.0), self.frame.place(other + 34.0, 122.0), 12.0))
        for index in range(5):
            self.moor(self.front + 168.0 + (18.0 if index % 2 else 0.0), (index - 2) * 82.0, buoy=True)
        return self.front + 190.0, self.front + 200.0, 210.0

    def lay_quay(self, half, depth=QUAY_DEPTH):
        """Build out a straight stone front from the shore. Returns how far it runs to either side."""
        reaches = []
        columns = {0.0: self.frame.shore_at(0.0) or 0.0}
        for side in (-1, 1):
            edge = 0.0
            while edge + COLUMN <= half:
                shore = self.frame.shore_at(side * (edge + COLUMN))
                if shore is None or not self.front - 170.0 <= shore <= self.front + 34.0:
                    break
                edge += COLUMN
                columns[side * edge] = shore
            reaches.append(edge)
            self.quay_reach[side] = edge
        self.parts["quay"] = [
            (self.frame.place(self.front, across), self.frame.place(min(self.front - 20.0, columns[across] - depth), across))
            for across in sorted(columns)
        ]
        return reaches

    def lay_mole(self, route):
        """A stone arm built out from the shore. An along of None means wherever the shore is."""
        across = route[0][1]
        shore = self.frame.shore_at(across)
        while shore is None and abs(across) > 150.0:
            across *= 0.92
            shore = self.frame.shore_at(across)
        if shore is None or shore > self.front + 150.0:
            return
        line = curve([(shore - 16.0, across), *route[1:]])
        self.parts["moles"].extend(self.frame.band(line, MOLE_WIDTH))
        self.wall_lines.append(line)
        self.parts["heads"].append(self.frame.place(*line[-1]))

    def lay_pier(self, across, length, berths=True):
        shore = self.frame.shore_at(across)
        if shore is None or shore > self.front + 50.0:
            return False
        end = self.front + length
        self.pier_lines.append(across)
        quayside = -self.quay_reach[-1] <= across <= self.quay_reach[1]
        self.parts["piers"].append(band_between(self.frame.place((self.front if quayside else min(self.front, shore)) - 7.0, across), self.frame.place(end, across), PIER_WIDTH))
        if berths:
            for side in (-1, 1):
                self.moor(max(self.front + 46.0, end - 50.0), across + side * SHIP_ROOM)
                if length > 185.0:
                    self.moor(end - 134.0, across + side * SHIP_ROOM)
        return True

    def moor(self, along, across, turn=0.0, buoy=False):
        self.berths.append((*self.frame.place(along, across), (self.frame.heading + turn) % 360.0))
        if buoy:
            self.parts["buoys"].append(self.frame.place(along + 44.0, across))

    def hull_outline(self, along, across, turn, length):
        angle = math.radians(self.frame.heading + turn)
        centre = self.frame.place(along, across)
        shape = ((-1.0, -0.20), (-0.5, -0.27), (0.35, -0.25), (1.0, 0.0), (0.35, 0.25), (-0.5, 0.27), (-1.0, 0.20))
        return [(centre[0] + (x * math.cos(angle) - y * math.sin(angle)) * length, centre[1] + (x * math.sin(angle) + y * math.cos(angle)) * length)
                for x, y in shape]

    def furnish(self, kind):
        """Cranes, guns, boats and a slipway, according to what the port can offer."""
        services, quay = self.port.services or {}, self.parts["quay"]
        if len(quay) > 4 and services.get("trade"):
            step = max(3, len(quay) // 3)
            self.parts["cranes"] = [(*front, self.frame.heading) for front, _ in quay[step // 2::step]]
        if services.get("shipyard") and len(quay) > 6:
            side = -1 if kind == "crescent" else 1
            across = side * (self.quay_reach[side] + 62.0)
            shore = self.frame.shore_at(across)
            if shore is not None and abs(shore - self.front) < 130.0:
                self.slipway = (*self.frame.place(shore - 44.0, across), self.frame.heading)
        self.mount_guns()
        for _ in range(3 if kind == "ruins" else 7):
            across = self.chance.uniform(-250.0, 250.0)
            shore = self.frame.shore_at(across)
            if shore is not None and shore < self.front + 60.0:
                along = max(shore, self.front if abs(across) < len(quay) * COLUMN * 0.5 else shore) + self.chance.uniform(12.0, 30.0)
                self.parts["boats"].append((*self.frame.place(along, across), self.frame.heading + self.chance.uniform(-70.0, 70.0), self.chance.randrange(3)))


    def mount_guns(self):
        """Every gun that the port has, where a captain can see it: on the walls, along the quay, or in a battery on the shore."""
        count = int(self.port.cannon_count)
        posts = self.posts_on_walls() or self.posts_on_quay()
        chosen = posts if len(posts) <= count else [posts[int((index + 0.5) * len(posts) / count)] for index in range(count)]
        self.parts["guns"] = [(*self.frame.place(along, across), (self.frame.heading + turn) % 360.0) for along, across, turn in chosen]
        self.build_batteries(count - len(chosen))

    def posts_on_walls(self):
        """(along, across, turn) on top of the moles, looking outwards, from behind the light back towards the shore."""
        posts = []
        for line in self.wall_lines:
            travelled, wanted = 0.0, 24.0
            for (far, far_across), (near, near_across) in zip(line[::-1], line[-2::-1]):
                step = math.dist((far, far_across), (near, near_across))
                while step and travelled + step >= wanted and near > self.front - 20.0:
                    share = (wanted - travelled) / step
                    along, across = far + (near - far) * share, far_across + (near_across - far_across) * share
                    outward = (far_across - near_across, near - far) if (far_across - near_across) * (along - self.front - 90.0) + (near - far) * across > 0 else (near_across - far_across, far - near)
                    turn = math.atan2(outward[1] / step, outward[0] / step + 0.45)
                    posts.append((along + outward[0] / step * 3.0, across + outward[1] / step * 3.0, math.degrees(turn)))
                    wanted += GUN_SPACING
                travelled += step
        return posts

    def posts_on_quay(self):
        left, right = 8.0 - self.quay_reach[-1], self.quay_reach[1] - 8.0
        cranes = [self.frame.local(x, y)[1] for x, y, _ in self.parts["cranes"]]
        count = max(0, int((right - left) // GUN_SPACING))
        posts = [left + (right - left) * index / count for index in range(count + 1)] if count > 1 else []
        return [(self.front - 9.0, across, 0.0) for across in posts
                if all(abs(across - pier) > PIER_WIDTH for pier in self.pier_lines) and all(abs(across - crane) > 15.0 for crane in cranes)]

    def build_batteries(self, guns):
        """Earthworks on the shore, as near to the harbour as there is room for them."""
        places = [(manned, side * (self.quay_reach[side] + off)) for manned in (BATTERY_GUNS, 5, 3, 1) for off in range(40, 280, 20) for side in (-1, 1)]
        busy = [(self.frame.local(*self.slipway[:2])[1], 40.0)] if self.slipway else []
        busy += [(across, 14.0) for across in self.pier_lines]
        while guns > 0 and places:
            manned, across = places.pop(0)
            manned = min(guns, manned)
            half = manned * GUN_SPACING * 0.4 + 8.0
            shores = [self.frame.shore_at(across + step * half) for step in (-1.0, -0.5, 0.0, 0.5, 1.0)]
            if None in shores or max(shores) - min(shores) > half * 1.5 or any(abs(across - middle) < half + room for middle, room in busy):
                continue
            slope = math.atan2(shores[-1] - shores[0], 2.0 * half)
            self.add_battery(max(shores) + 3.0, across, half, slope, manned)
            busy.append((across, half))
            guns -= manned
        self.line_the_shore(guns)

    def line_the_shore(self, guns):
        """Islands too small or ragged for a battery have guns standing along the beach on either side."""
        if guns <= 0 or not self.land:
            return
        built = [point for shape in (*self.parts["piers"], *self.parts["moles"], *self.parts["batteries"]) for point in shape]
        built += [point for pair in self.parts["quay"] for point in pair] + ([self.slipway[:2]] if self.slipway else [])
        beach = []
        for start, end in zip(self.land, [*self.land[1:], self.land[0]]):
            length = math.dist(start, end)
            outward = ((end[1] - start[1]) / max(1.0, length), (start[0] - end[0]) / max(1.0, length))
            if point_in_polygon(((start[0] + end[0]) / 2 + outward[0] * 4.0, (start[1] + end[1]) / 2 + outward[1] * 4.0), self.land):
                outward = (-outward[0], -outward[1])
            for index in range(int(length // GUN_SPACING)):
                share = (index + 0.5) * GUN_SPACING / length
                x, y = start[0] + (end[0] - start[0]) * share - outward[0] * 14.0, start[1] + (end[1] - start[1]) * share - outward[1] * 14.0
                if all(math.dist((x, y), point) > 34.0 for point in built):
                    beach.append((x, y, math.degrees(math.atan2(outward[1], outward[0])) % 360.0))
        beach.sort(key=lambda post: math.dist(post[:2], self.frame.origin))
        self.parts["guns"] += beach[:guns]

    def add_battery(self, along, across, half, slope, guns):
        def place(out, beside):
            return self.frame.place(along + out * math.cos(slope) + beside * math.sin(slope), across + beside * math.cos(slope) - out * math.sin(slope))
        front = [(6.0 * math.cos(step * math.pi / 2.0) - 6.0, step * half) for step in (-1.0, -0.6, -0.2, 0.2, 0.6, 1.0)]
        self.parts["batteries"].append([place(*point) for point in (*front, (-BATTERY_DEPTH, half * 0.8), (-BATTERY_DEPTH, -half * 0.8))])
        for index in range(guns):
            step = (index + 0.5) / guns * 2.0 - 1.0
            self.parts["guns"].append((*place(-12.0, step * (half - 7.0)), (self.frame.heading - math.degrees(slope) + step * 22.0) % 360.0))


def harbour_layout(port, land_polygons=None):
    return HarbourBuilder(port, land_polygons).build()


def position_port_anchor(port, distance=HARBOUR_BERTH_ANCHOR_DISTANCE):
    """Put the port's own position straight out from its shore, before its harbour has been laid out."""
    port.x, port.y = HarbourFrame(port).place(float(distance), 0.0)
    return port.x, port.y
