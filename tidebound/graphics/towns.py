import math
import random

import pygame

from .canvas import blend, shade, smooth_loop, smooth_path

LIGHT = (-0.62, -0.78)
ROAD_EDGE = (132, 108, 72)
ROAD = (184, 158, 112)
STONE = (156, 149, 132)
STONE_DARK = (92, 86, 74)
PAVING = (168, 154, 126)
ROCKS = ((118, 112, 98), (138, 131, 114), (98, 94, 84), (152, 144, 124))
CROPS = (((104, 126, 54), (138, 156, 74)), ((146, 132, 66), (184, 166, 92)), ((84, 108, 52), (116, 140, 70)), ((122, 96, 62), (104, 128, 62)))
AWNINGS = ((170, 62, 48), (206, 176, 104), (72, 104, 120), (96, 122, 78))
SHADOW = (14, 20, 18, 104)
WATER_SHADOW = (6, 30, 40, 118)
TIMBER_GREY = (96, 88, 76)
DETAIL = 2
TALLNESS = {"church": 12, "fort": 9, "warehouse": 9, "townhouse": 9, "market": 7, "office": 9, "cottage": 4, "ropewalk": 5}


def midpoint(first, second, amount=0.5):
    return first[0] + (second[0] - first[0]) * amount, first[1] + (second[1] - first[1]) * amount


def centre_of(shape):
    return sum(x for x, _ in shape) / len(shape), sum(y for _, y in shape) / len(shape)


def scaled(shape, amount):
    middle = centre_of(shape)
    return [midpoint(middle, corner, amount) for corner in shape]


def turned(centre, angle, points):
    cosine, sine = math.cos(angle), math.sin(angle)
    return [(centre[0] + x * cosine - y * sine, centre[1] + x * sine + y * cosine) for x, y in points]


class Town:
    """A port's streets, houses, fields and harbour works, painted onto the terrain tiles."""

    def __init__(self, settlement, harbour, timber):
        self.settlement = settlement
        self.harbour = harbour
        self.timber = timber
        self.chance = random.Random(round(sum(settlement["shore"]) if settlement else sum(harbour.anchor)))
        self.buildings = settlement["buildings"] if settlement else []
        self.roads = [smooth_path(road, 3) for road in settlement["roads"]] if settlement else []
        self.lanes = [smooth_path(lane, 3) for lane in settlement["lanes"]] if settlement else []
        self.boulders = [boulder for mole in harbour.moles for boulder in self.rocks_along(mole)]
        self.cargo = self.stack_cargo()
        shapes = [*harbour.collision_polygons, *harbour.batteries, *self.roads, *self.lanes, *(building["footprint"] for building in self.buildings)]
        if settlement:
            shapes += [settlement["town_wall"], *(plot for plot, _ in settlement["fields"])]
        points = [point for shape in shapes for point in shape] + [harbour.anchor]
        xs, ys = [x for x, _ in points], [y for _, y in points]
        self.bounds = (min(xs) - 60, min(ys) - 60, max(xs) + 60, max(ys) + 60)
        self.clearings = self.find_clearings()

    def rocks_along(self, mole):
        """Boulders tipped along both sides of a mole."""
        start, end, far_end, far_start = mole
        count = max(1, round(math.dist(start, end) / 5.5))
        for first, last in ((start, end), (far_start, far_end)):
            for index in range(count):
                x, y = midpoint(first, last, (index + self.chance.random()) / count)
                yield x + self.chance.gauss(0, 2.4), y + self.chance.gauss(0, 2.4), self.chance.uniform(2.6, 5.8), self.chance.choice(ROCKS)

    def stack_cargo(self):
        """Barrels, crates and sacks left about the quay, in heaps rather than evenly."""
        quay = self.harbour.quay
        if len(quay) < 3 or self.settlement and self.settlement["derelict"]:
            return []
        goods = []
        for _ in range(max(2, len(quay) // 3)):
            front, back = self.chance.choice(quay[1:-1])
            middle = midpoint(front, back, self.chance.uniform(0.3, 0.72))
            for _ in range(self.chance.randint(3, 7)):
                spot = (middle[0] + self.chance.gauss(0, 6.5), middle[1] + self.chance.gauss(0, 6.5))
                goods.append((spot, self.chance.choice(("barrel", "barrel", "crate", "sack")), self.chance.uniform(0.0, math.pi)))
        return goods

    def find_clearings(self):
        if not self.settlement:
            return []
        clearings = [(*self.settlement["center"], 90.0), (*self.settlement["shore"], 120.0)]
        clearings += [(*building["center"], building["radius"] + 26.0) for building in self.buildings]
        clearings += [(*centre_of(plot), math.dist(centre_of(plot), plot[0]) + 8.0) for plot, _ in self.settlement["fields"]]
        for road in (*self.roads, *self.lanes):
            clearings += [(*point, 34.0) for point in road[::3]]
        return clearings

    def touches(self, left, top, right, bottom):
        return self.bounds[2] >= left and self.bounds[0] <= right and self.bounds[3] >= top and self.bounds[1] <= bottom

    def paint(self, tile, left, top, scale):
        size = tile.get_width() * DETAIL
        brush = TownBrush(pygame.Surface((size, size), pygame.SRCALPHA), left, top, scale * DETAIL)
        self.paint_shade_on_water(brush)
        if self.settlement:
            self.paint_ground(brush)
            yield
        self.paint_harbour(brush)
        yield
        standing = [building for building in self.buildings if brush.sees(building["footprint"])]
        if standing:
            brush.cast_shadows(standing)
            yield
        for index, building in enumerate(standing):
            brush.building(building)
            if index % 6 == 5:
                yield
        if self.settlement:
            self.paint_market(brush)
        tile.blit(pygame.transform.smoothscale(brush.surface, tile.get_size()), (0, 0))

    def paint_shade_on_water(self, brush):
        layer = brush.layer()
        for shape in filter(layer.sees, self.harbour.collision_polygons):
            layer.polygon(WATER_SHADOW, [(x + 6, y + 8) for x, y in shape])
        for x, y, angle, _ in self.harbour.boats:
            layer.polygon(WATER_SHADOW, turned((x + 2.5, y + 3.5), math.radians(angle), ((-7, -2.6), (4, -2.6), (8, 0), (4, 2.6), (-7, 2.6))))
        brush.lay(layer, blur=2)

    def paint_ground(self, brush):
        town = self.settlement
        for plot, crop in town["fields"]:
            if brush.sees(plot):
                brush.field(plot, CROPS[crop])
        road, edge = (blend(ROAD, (112, 118, 74), 0.45), blend(ROAD_EDGE, (88, 100, 58), 0.6)) if town["derelict"] else (ROAD, ROAD_EDGE)
        brush.worn_ground([(building["center"], building["radius"] + 11.0) for building in self.buildings if not building["ruined"]])
        for building in self.buildings:
            if building.get("yard") and brush.sees(building["yard"]):
                brush.yard(building["yard"])
        for lines, width in ((self.lanes, 7.0), (self.roads, 11.0)):
            for line in filter(brush.sees, lines):
                brush.path(edge, line, width + 3.4)
        plaza = smooth_loop(town["plaza"], 3) if town["plaza"] else []
        if plaza:
            brush.polygon(edge, scaled(plaza, 1.07))
        for lines, width in ((self.lanes, 7.0), (self.roads, 11.0)):
            for line in filter(brush.sees, lines):
                brush.path(road, line, width)
        if plaza and brush.sees(plaza):
            brush.square(plaza, town["center"], town["derelict"])
        if town["town_wall"]:
            brush.rampart(town["town_wall"])

    def paint_market(self, brush):
        for stall, colour in self.settlement["stalls"]:
            if brush.sees(stall):
                brush.awning(stall, AWNINGS[colour])

    def paint_harbour(self, brush):
        harbour = self.harbour
        base, deck, highlight = self.timber
        derelict = harbour.kind == "ruins"
        if harbour.slipway:
            brush.slipway(*harbour.slipway, deck)
        if len(harbour.quay) > 1 and brush.sees(harbour.quay_outline):
            brush.quay(harbour.quay, self.chance_for("quay"))
        for x, y, radius, colour in self.boulders:
            brush.boulder((x, y), radius, colour)
        for mole in filter(brush.sees, harbour.moles):
            brush.polygon(STONE_DARK, scaled(mole, 1.02))
        for mole in filter(brush.sees, harbour.moles):
            brush.causeway(mole)
        for pier in filter(brush.sees, harbour.piers):
            brush.planked(pier, *((shade(TIMBER_GREY, 0.55), TIMBER_GREY, shade(TIMBER_GREY, 1.3)) if derelict else (base, deck, highlight)))
        for hulk in filter(brush.sees, harbour.hulks):
            brush.hulk(hulk, deck)
        for x, y, angle, kind in harbour.boats:
            brush.small_boat((x, y), math.radians(angle), kind)
        for spot, kind, angle in self.cargo:
            brush.goods(spot, kind, angle)
        for x, y, heading in harbour.cranes:
            brush.crane((x - harbour.axis[0] * 13, y - harbour.axis[1] * 13), math.radians(heading), deck)
        for battery in filter(brush.sees, harbour.batteries):
            brush.earthwork(battery)
        for x, y, heading in harbour.guns:
            brush.cannon((x, y), math.radians(heading))
        for spot in harbour.heads:
            brush.beacon(spot, stone=bool(harbour.moles))
        for spot in harbour.buoys:
            brush.circle((70, 44, 30), spot, 4.2)
            brush.circle((186, 82, 56), (spot[0] - 0.6, spot[1] - 0.8), 3.0)

    def chance_for(self, purpose):
        """The same random numbers for every tile that shows the same thing."""
        return random.Random(f"{purpose}:{self.harbour.anchor[0]:.0f}:{self.harbour.anchor[1]:.0f}")


class TownBrush:
    def __init__(self, surface, left, top, scale):
        self.surface = surface
        self.left, self.top, self.scale = left, top, scale

    def layer(self):
        return TownBrush(pygame.Surface(self.surface.get_size(), pygame.SRCALPHA), self.left, self.top, self.scale)

    def lay(self, layer, blur=0):
        radius = round(blur * self.scale * 0.5)
        self.surface.blit(pygame.transform.box_blur(layer.surface, radius) if radius else layer.surface, (0, 0))

    def point(self, point):
        return (point[0] - self.left) * self.scale, (point[1] - self.top) * self.scale

    def sees(self, shape):
        """Whether any part of a shape's box falls on the surface."""
        margin = 40 * self.scale
        xs, ys = zip(*map(self.point, shape))
        return (max(xs) > -margin and min(xs) < self.surface.get_width() + margin
                and max(ys) > -margin and min(ys) < self.surface.get_height() + margin)

    def width(self, width):
        return max(1, round(width * self.scale))

    def polygon(self, colour, points):
        pygame.draw.polygon(self.surface, colour, [self.point(point) for point in points])

    def line(self, colour, start, end, width):
        pygame.draw.line(self.surface, colour, self.point(start), self.point(end), self.width(width))

    def circle(self, colour, centre, radius):
        pygame.draw.circle(self.surface, colour, self.point(centre), max(1, radius * self.scale))

    def path(self, colour, points, width, closed=False):
        placed = [self.point(point) for point in points]
        if len(placed) > 1:
            pygame.draw.lines(self.surface, colour, closed, placed, self.width(width))
            if width * self.scale > 3:
                for point in placed:
                    pygame.draw.circle(self.surface, colour, point, width * self.scale / 2)

    def worn_ground(self, patches):
        """Bare earth where people walk about between the houses."""
        layer = self.layer()
        for centre, radius in patches:
            if layer.sees([(centre[0] - radius, centre[1] - radius), (centre[0] + radius, centre[1] + radius)]):
                layer.circle((150, 130, 88, 118), centre, radius)
        self.lay(layer, blur=9)

    def field(self, plot, crop):
        """Ploughed rows behind a hedge."""
        soil, green = crop
        self.polygon((74, 92, 46), scaled(plot, 1.05))
        self.polygon(soil, plot)
        rows = max(4, round(math.dist(plot[1], plot[2]) / 5.0))
        if self.scale >= 0.6:
            for row in range(rows):
                start, end = midpoint(plot[0], plot[3], (row + 0.5) / rows), midpoint(plot[1], plot[2], (row + 0.5) / rows)
                self.line(green if row % 2 else shade(soil, 0.9), midpoint(start, end, 0.02), midpoint(start, end, 0.98), 2.3)

    def yard(self, yard):
        self.polygon((92, 82, 52), yard)
        self.polygon((116, 128, 70), scaled(yard, 0.88))
        if self.scale >= 1.0:
            for amount in (0.25, 0.5, 0.75):
                self.line((84, 104, 52), midpoint(yard[0], yard[1], amount), midpoint(yard[3], yard[2], amount), 1.6)

    def square(self, plaza, middle, derelict):
        ground = blend(ROAD, (118, 122, 82), 0.4) if derelict else shade(PAVING, 1.03)
        self.polygon(ground, plaza)
        if self.scale >= 0.9:
            for ring in (0.84, 0.66, 0.48):
                self.path(shade(ground, 0.88), [midpoint(middle, point, ring) for point in plaza], 0.9, closed=True)
            for point in plaza[::3]:
                self.line(shade(ground, 0.90), midpoint(middle, point, 0.3), point, 0.8)
        self.circle(STONE_DARK, middle, 7.4)
        self.circle(shade(STONE, 1.12), middle, 6.0)
        self.circle((88, 86, 76) if derelict else (70, 130, 142), middle, 4.2)
        if not derelict:
            self.circle((168, 206, 206), (middle[0] - 1.2, middle[1] - 1.2), 1.5)

    def rampart(self, wall):
        self.path((56, 52, 44), [(x + 2.5, y + 3.5) for x, y in wall], 7.5)
        self.path(STONE_DARK, wall, 7.5)
        self.path(shade(STONE, 1.04), wall, 4.8)
        for index, (x, y) in enumerate(wall):
            if index % 3 == 0 or index == len(wall) - 1:
                self.circle(STONE_DARK, (x, y), 8.0)
                self.circle(shade(STONE, 1.14), (x, y), 6.2)
                self.circle(shade(STONE, 0.84), (x, y), 3.6)

    def quay(self, columns, chance):
        """Flagstones, with a kerb of dressed stone along the water."""
        outline = [front for front, _ in columns] + [back for _, back in reversed(columns)]
        self.polygon(shade(PAVING, 0.66), outline)
        for (front, back), (next_front, next_back) in zip(columns, columns[1:]):
            depth = max(2, round(math.dist(front, back) / 10.0))
            for slab in range(depth):
                near, far = (slab + 0.05) / depth, (slab + 0.95) / depth
                split = 0.5 if slab % 2 else 0.0
                for left, right in ((0.02, 0.48 + split), (0.52 + split, 0.98)):
                    if right - left < 0.1:
                        continue
                    corners = [midpoint(midpoint(front, back, amount), midpoint(next_front, next_back, amount), across)
                               for across, amount in ((left, near), (right, near), (right, far), (left, far))]
                    self.polygon(shade(PAVING, chance.uniform(0.9, 1.07)), corners)
        kerb = [front for front, _ in columns]
        ends = [midpoint(*columns[0], 0.9), *kerb, midpoint(*columns[-1], 0.9)]
        self.path(STONE_DARK, ends, 6.0)
        self.path(shade(STONE, 1.22), ends, 3.6)
        for front, back in columns[1:-1:2]:
            bollard = midpoint(front, back, 5.5 / max(6.0, math.dist(front, back)))
            self.circle((40, 36, 32), bollard, 2.5)
            self.circle((104, 98, 88), (bollard[0] - 0.5, bollard[1] - 0.6), 1.4)

    def boulder(self, centre, radius, colour):
        self.circle(shade(colour, 0.55), (centre[0] + 0.8, centre[1] + 1.0), radius)
        self.circle(colour, centre, radius * 0.9)
        self.circle(shade(colour, 1.18), (centre[0] - radius * 0.24, centre[1] - radius * 0.28), radius * 0.45)

    def causeway(self, mole):
        """The dressed top of a mole, with a parapet to seaward."""
        start, end, far_end, far_start = mole
        inner = [midpoint(start, far_start, 0.17), midpoint(end, far_end, 0.17), midpoint(end, far_end, 0.83), midpoint(start, far_start, 0.83)]
        self.polygon(shade(STONE, 1.02), inner)
        if self.scale >= 0.8:
            stones = max(1, round(math.dist(start, end) / 9.0))
            for stone in range(stones):
                amount = (stone + 0.5) / stones
                self.line(shade(STONE, 0.82), midpoint(inner[0], inner[1], amount), midpoint(inner[3], inner[2], amount), 0.8)
        self.line(shade(STONE, 1.26), inner[0], inner[1], 2.0)
        self.line(shade(STONE, 0.70), inner[3], inner[2], 2.0)

    def planked(self, shape, base, deck, highlight):
        start, end, far_end, far_start = shape
        length, breadth = math.dist(start, end), math.dist(end, far_end)
        posts = max(1, round(length / 26.0))
        for post in range(posts + 1):
            for side in ((start, end), (far_start, far_end)):
                self.circle(shade(base, 0.62), midpoint(*side, post / posts), 2.9)
        self.polygon(shade(base, 0.9), shape)
        inset = min(0.3, 1.5 / breadth)
        inner = [midpoint(start, far_start, inset), midpoint(end, far_end, inset), midpoint(end, far_end, 1 - inset), midpoint(start, far_start, 1 - inset)]
        self.polygon(deck, inner)
        if self.scale >= 0.8:
            planks = max(2, min(120, round(length / 4.4)))
            for plank in range(1, planks):
                amount = plank / planks
                self.line(shade(deck, 0.72 if plank % 3 else 0.86), midpoint(inner[0], inner[1], amount), midpoint(inner[3], inner[2], amount), 0.7)
        self.line(highlight, inner[0], inner[1], 1.3)
        for post in range(posts + 1):
            for side in ((start, end), (far_start, far_end)):
                self.circle(shade(highlight, 0.92), midpoint(*side, post / posts), 1.5)

    def hulk(self, outline, deck):
        """A ship past sailing, with her masts out."""
        stern, bow = midpoint(outline[0], outline[-1]), outline[3]
        self.polygon((36, 28, 22), outline)
        self.polygon(shade(deck, 0.82), scaled(outline, 0.84))
        for amount in (0.2, 0.32, 0.44, 0.56, 0.68, 0.8):
            spot = midpoint(stern, bow, amount)
            across = (outline[2][1] - outline[4][1], outline[4][0] - outline[2][0])
            length = max(0.01, math.hypot(*across))
            lean = (-(bow[1] - stern[1]), bow[0] - stern[0])
            reach = 9.0 / max(0.01, math.hypot(*lean))
            self.line(shade(deck, 0.6), (spot[0] - lean[0] * reach, spot[1] - lean[1] * reach), (spot[0] + lean[0] * reach, spot[1] + lean[1] * reach), min(1.0, length))
        for amount in (0.28, 0.58):
            self.circle((44, 32, 24), midpoint(stern, bow, amount), 3.2)
        house = [midpoint(outline[0], outline[1], 0.1), midpoint(outline[0], outline[1], 0.7), midpoint(outline[6], outline[5], 0.7), midpoint(outline[6], outline[5], 0.1)]
        self.polygon((98, 64, 44), scaled(house, 0.86))

    def small_boat(self, centre, angle, kind):
        hull = ((92, 62, 40), (128, 84, 52), (74, 92, 96))[kind]
        outline = ((-7.5, -2.7), (-1, -3.1), (4.5, -2.3), (8.6, 0), (4.5, 2.3), (-1, 3.1), (-7.5, 2.7))
        self.polygon(shade(hull, 0.6), turned(centre, angle, outline))
        self.polygon(shade(hull, 1.35), turned(centre, angle, [(x * 0.84, y * 0.66) for x, y in outline]))
        for bench in (-3.6, 0.4, 4.0):
            first, second = turned(centre, angle, ((bench, -2.2), (bench, 2.2)))
            self.line(shade(hull, 0.8), first, second, 1.1)

    def goods(self, spot, kind, angle):
        self.circle((60, 50, 38), (spot[0] + 1.2, spot[1] + 1.6), 3.4)
        if kind == "barrel":
            self.circle((74, 48, 30), spot, 3.1)
            self.circle((156, 108, 64), spot, 2.3)
            self.circle((104, 70, 42), spot, 1.0)
        elif kind == "sack":
            self.polygon((150, 132, 96), turned(spot, angle, ((-3.4, -2), (3.4, -1.6), (3.6, 1.8), (-3.2, 2))))
            self.polygon((192, 174, 130), turned((spot[0] - 0.4, spot[1] - 0.5), angle, ((-2.6, -1.2), (2.6, -1), (2.6, 1), (-2.4, 1.2))))
        else:
            box = turned(spot, angle, ((-3.4, -3.4), (3.4, -3.4), (3.4, 3.4), (-3.4, 3.4)))
            self.polygon((82, 56, 34), box)
            self.polygon((178, 134, 84), scaled(box, 0.76))
            self.line((112, 78, 46), box[0], box[2], 0.8)

    def crane(self, centre, angle, timber):
        """A wooden treadwheel crane, its arm out over the water."""
        house = turned(centre, angle, ((-9, -7), (6, -7), (6, 7), (-9, 7)))
        self.polygon((52, 46, 38), [(x + 2, y + 3) for x, y in house])
        self.polygon(shade(timber, 0.55), house)
        self.polygon(shade(timber, 1.12), scaled(house, 0.8))
        tip = turned(centre, angle, ((31, 0),))[0]
        for side in (-3.4, 3.4):
            self.line(shade(timber, 0.62), turned(centre, angle, ((2, side),))[0], tip, 2.2)
        self.line(shade(timber, 1.3), centre, tip, 1.2)
        self.circle((36, 30, 26), tip, 2.0)

    def earthwork(self, outline):
        """A platform of packed earth and planks, with a parapet round the seaward side."""
        self.polygon((96, 88, 62), scaled(outline, 1.10))
        self.polygon(shade(STONE, 0.82), outline)
        self.polygon((158, 130, 88), scaled(outline, 0.84))
        front = outline[:6]
        for start, end in zip(front, front[1:]):
            self.line(shade(STONE, 1.16), start, end, 5.0)
            self.line(STONE_DARK, midpoint(start, end, 0.38), midpoint(start, end, 0.62), 5.4)

    def cannon(self, spot, heading):
        """A long gun on a truck carriage, seen from above."""
        def place(points):
            return turned(spot, heading, points)
        self.polygon((24, 22, 20), place(((-8.0, -5.4), (4.6, -4.4), (4.6, 4.4), (-8.0, 5.4))))
        self.polygon((138, 62, 40), place(((-7.0, -4.2), (3.8, -3.3), (3.8, 3.3), (-7.0, 4.2))))
        self.polygon((20, 20, 24), place(((-8.5, -2.4), (11.5, -1.7), (11.5, 1.7), (-8.5, 2.4))))
        self.line((104, 106, 112), *place(((-6.5, -0.7), (10.5, -0.5))), 0.9)
        self.circle((20, 20, 24), place(((-9.6, 0.0),))[0], 1.6)
        self.circle((52, 52, 58), place(((11.5, 0.0),))[0], 2.1)

    def beacon(self, spot, stone):
        if stone:
            self.circle(STONE_DARK, spot, 8.0)
            self.circle(shade(STONE, 1.2), spot, 6.4)
        else:
            self.circle((48, 34, 24), spot, 3.6)
        self.circle((255, 220, 132), spot, 2.6)

    def slipway(self, x, y, heading, timber):
        """Ground ways running into the water, with a hull in frame on them."""
        angle = math.radians(heading)

        def place(points):
            return turned((x, y), angle, points)
        self.polygon((126, 108, 76), place(((-58, -27), (52, -24), (52, 24), (-58, 27))))
        for side in (-10, 10):
            self.line(shade(timber, 0.75), *place(((-54, side), (74, side))), 3.2)
        for step in range(-50, 72, 10):
            self.line(shade(timber, 0.58), *place(((step, -14), (step, 14))), 1.8)
        for step in range(-9, 10):
            amount = step / 10
            half = 12.5 * math.sqrt(max(0.05, 1 - amount * amount * (1.0 if step < 0 else 0.8)))
            self.line((206, 168, 112), *place(((step * 4.0, -half), (step * 4.0, half))), 1.7)
        self.line((164, 120, 74), *place(((-42, 0), (44, 0))), 2.4)
        for spot in ((-52, 33), (-34, 35), (-44, 39)):
            log = place(((spot[0], spot[1] - 2), (spot[0] + 22, spot[1] - 2), (spot[0] + 22, spot[1] + 2), (spot[0], spot[1] + 2)))
            self.polygon(shade(timber, 1.15), log)
            self.line(shade(timber, 0.7), log[3], log[2], 0.8)

    def cast_shadows(self, buildings):
        layer = self.layer()
        for building in buildings:
            height = TALLNESS.get(building["kind"], 7) * (0.4 if building["ruined"] else 1.0)
            for corners in filter(None, (building["footprint"], building.get("wing"))):
                fallen = [(x + height * 0.66, y + height * 0.84) for x, y in corners]
                layer.polygon(SHADOW, fallen)
                for index in range(4):
                    layer.polygon(SHADOW, [corners[index], corners[index - 1], fallen[index - 1], fallen[index]])
        self.lay(layer, blur=1)

    def building(self, building):
        corners = building["footprint"]
        if math.dist(corners[0], corners[1]) < math.dist(corners[1], corners[2]):
            corners = corners[1:] + corners[:1]
        kind = building["kind"]
        tint = 0.94 + (round(corners[0][0] * 7 + corners[0][1] * 3) % 13) / 100
        roof = shade(building["roof"], tint * 1.06)
        if building["ruined"]:
            self.ruin(corners, building["facade"])
        elif kind == "fort":
            self.fort(corners)
        elif kind == "church":
            self.church(corners, roof, building["facade"])
        else:
            if building.get("wing"):
                self.roofed(building["wing"], shade(roof, 0.96), building["facade"], True)
            self.roofed(corners, roof, building["facade"], kind not in {"warehouse", "ropewalk", "market"})
            self.trimmings(kind, corners, roof)

    def roofed(self, corners, colour, facade, hipped):
        self.polygon(shade(facade, 0.58), corners)
        self.roof(scaled(corners, 1.07), colour, hipped)

    def roof(self, eaves, colour, hipped):
        a, b, c, d = eaves
        near_ridge, far_ridge = midpoint(a, d), midpoint(b, c)
        inset = min(0.34, 0.42 * math.dist(a, d) / max(0.01, math.dist(a, b))) if hipped else 0.0
        ridge = midpoint(near_ridge, far_ridge, inset), midpoint(near_ridge, far_ridge, 1 - inset)
        middle = midpoint(a, c)
        facets = ((a, b, ridge[1], ridge[0]), (d, c, ridge[1], ridge[0]), (a, d, ridge[0]), (b, c, ridge[1]))
        for facet in facets[:4 if hipped else 2]:
            edge = midpoint(facet[0], facet[1])
            reach = max(0.01, math.dist(edge, middle))
            facing = ((edge[0] - middle[0]) * LIGHT[0] + (edge[1] - middle[1]) * LIGHT[1]) / reach
            self.polygon(shade(colour, 0.98 + 0.30 * facing), facet)
        if self.scale >= 1.0:
            for side, tone in (((a, b), 0.86), ((d, c), 0.74)):
                for course in (0.26, 0.52, 0.78):
                    self.line(shade(colour, tone), midpoint(side[0], ridge[0], course), midpoint(side[1], ridge[1], course), 0.55)
        if hipped:
            for corner, end in ((a, 0), (d, 0), (b, 1), (c, 1)):
                self.line(shade(colour, 1.18), corner, ridge[end], 0.7)
        self.line(shade(colour, 1.42), *ridge, 1.2)
        self.path(shade(colour, 0.50), eaves, 0.8, closed=True)

    def church(self, corners, roof, facade):
        """A nave and transepts, with a tower at the west end."""
        a, b, c, d = corners
        crossing = midpoint(midpoint(a, b, 0.66), midpoint(d, c, 0.66))
        length, breadth = math.dist(a, b), math.dist(b, c)
        along = math.atan2(b[1] - a[1], b[0] - a[0])
        transept = turned(crossing, along, ((-breadth * 0.34, -breadth * 0.86), (breadth * 0.34, -breadth * 0.86), (breadth * 0.34, breadth * 0.86), (-breadth * 0.34, breadth * 0.86)))
        self.roofed(transept[1:] + transept[:1], shade(roof, 0.97), facade, False)
        self.roofed(corners, roof, facade, False)
        tower = midpoint(midpoint(a, d), midpoint(b, c), 0.09)
        reach = breadth * 0.34
        walls = turned(tower, along, ((-reach, -reach), (reach, -reach), (reach, reach), (-reach, reach)))
        self.polygon((84, 76, 64), scaled(walls, 1.12))
        for index, tone in enumerate((1.05, 0.82, 0.66, 0.92)):
            self.polygon(shade((214, 202, 176), tone), (walls[index], walls[(index + 1) % 4], tower))
        cross = min(4.0, length * 0.07)
        self.line((246, 220, 140), (tower[0], tower[1] - cross), (tower[0], tower[1] + cross), 1.3)
        self.line((246, 220, 140), (tower[0] - cross * 0.7, tower[1] - cross * 0.3), (tower[0] + cross * 0.7, tower[1] - cross * 0.3), 1.3)

    def fort(self, corners):
        """Four bastions, a parade ground, barracks and a flagstaff."""
        middle = centre_of(corners)
        side = math.dist(corners[0], corners[1])
        star = []
        for index, corner in enumerate(corners):
            before, after = corners[index - 1], corners[(index + 1) % 4]
            tip = midpoint(middle, corner, 1.16)
            star += [midpoint(midpoint(corner, before, 0.27), middle, 0.10), midpoint(corner, before, 0.13), tip, midpoint(corner, after, 0.13), midpoint(midpoint(corner, after, 0.27), middle, 0.10)]
        self.polygon((104, 104, 70), scaled(star, 1.10))
        self.polygon(STONE_DARK, star)
        self.polygon(shade(STONE, 1.10), scaled(star, 0.94))
        self.polygon(shade(STONE, 0.66), scaled(corners, 0.66))
        self.polygon(shade(ROAD, 0.96), scaled(corners, 0.60))
        for first, second in ((0, 1), (2, 3)):
            outer = midpoint(corners[first], middle, 0.50), midpoint(corners[second], middle, 0.50)
            inner = midpoint(corners[second], middle, 0.72), midpoint(corners[first], middle, 0.72)
            self.roof([outer[0], outer[1], inner[0], inner[1]], (122, 74, 56), True)
        for corner in corners:
            for turn in (-0.5, 0.5):
                angle = math.atan2(corner[1] - middle[1], corner[0] - middle[0]) + turn
                spot = midpoint(middle, corner, 0.98)
                self.line((30, 30, 32), spot, (spot[0] + math.cos(angle) * side * 0.12, spot[1] + math.sin(angle) * side * 0.12), 2.2)
        self.circle((60, 46, 34), middle, 2.4)

    def ruin(self, corners, facade):
        """Roofless walls, with grass and fallen beams inside them."""
        self.polygon((98, 102, 66), scaled(corners, 1.04))
        self.polygon((84, 92, 56), scaled(corners, 0.84))
        gap = round(corners[0][0]) % 4
        for index in range(4):
            first, second = corners[index], corners[(index + 1) % 4]
            stop = 0.55 if index == gap else 1.0
            self.line(shade(facade, 0.62), first, midpoint(first, second, stop), 3.2)
            self.line(shade(facade, 0.92), first, midpoint(first, second, stop), 1.6)
        self.line((70, 54, 40), midpoint(corners[0], corners[2], 0.2), midpoint(corners[1], corners[2], 0.6), 1.8)
        self.line((88, 68, 48), midpoint(corners[3], corners[1], 0.25), midpoint(corners[0], corners[1], 0.75), 1.5)

    def awning(self, stall, colour):
        self.polygon((58, 46, 34), [(x + 1.4, y + 2.0) for x, y in stall])
        self.polygon(colour, stall)
        for start, end in ((0.2, 0.4), (0.6, 0.8)):
            self.polygon((236, 224, 192), [midpoint(stall[0], stall[1], start), midpoint(stall[0], stall[1], end),
                                           midpoint(stall[3], stall[2], end), midpoint(stall[3], stall[2], start)])

    def trimmings(self, kind, corners, roof):
        a, b, c, d = corners
        middle = midpoint(a, c)
        if kind == "warehouse":
            for amount in (0.25, 0.5, 0.75):
                vent = midpoint(midpoint(a, d), midpoint(b, c), amount)
                self.circle(shade(roof, 0.55), vent, 2.0)
                self.circle(shade(roof, 1.3), (vent[0] - 0.4, vent[1] - 0.5), 1.1)
            self.line((60, 42, 28), midpoint(d, c, 0.42), midpoint(d, c, 0.58), 2.6)
        elif kind == "market":
            for amount in (0.12, 0.31, 0.5, 0.69, 0.88):
                for side in ((a, b), (d, c)):
                    self.circle((222, 210, 180), midpoint(*side, amount), 1.5)
        elif kind == "office":
            self.circle(shade(roof, 0.6), middle, 4.4)
            self.circle((226, 214, 184), middle, 3.4)
            self.circle((92, 120, 110), middle, 2.0)
        elif kind != "ropewalk":
            for amount in ((0.3, 0.72) if kind in {"townhouse", "tavern"} else (0.3,)):
                stack = midpoint(midpoint(a, d, 0.42), midpoint(b, c, 0.42), amount)
                self.polygon((64, 50, 42), [(stack[0] + x, stack[1] + y) for x, y in ((-1.9, -1.6), (1.9, -1.6), (2.6, 2.4), (-1.2, 2.4))])
                self.circle((150, 110, 88), stack, 1.5)
                self.circle((40, 34, 30), stack, 0.8)
        if kind in {"tavern", "shop"}:
            door = midpoint(d, c)
            board = midpoint(door, middle, -0.14)
            self.awning([midpoint(d, c, 0.3), midpoint(d, c, 0.7), midpoint(midpoint(d, c, 0.7), midpoint(a, b, 0.7), -0.22), midpoint(midpoint(d, c, 0.3), midpoint(a, b, 0.3), -0.22)],
                        AWNINGS[0] if kind == "tavern" else AWNINGS[2])
            self.circle((240, 194, 98), board, 1.4)
