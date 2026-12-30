import math
import random

import pygame

from .canvas import shade, smooth_loop

LIGHT = (-0.62, -0.78)
ROAD_EDGE = (124, 100, 66)
ROAD = (188, 160, 112)
STONE = (150, 142, 124)
STONE_DARK = (96, 89, 76)
PAVING = (158, 140, 110)
SHADOW = (14, 20, 18, 96)
DETAIL = 2


def midpoint(first, second, amount=0.5):
    return first[0] + (second[0] - first[0]) * amount, first[1] + (second[1] - first[1]) * amount


class Town:
    """A port's streets, houses and harbour works, painted onto the terrain tiles."""

    def __init__(self, settlement, harbour, timber):
        self.settlement = settlement or {}
        self.harbour = harbour or {}
        self.timber = timber
        self.buildings = self.settlement.get("buildings", [])
        self.jetties = [*self.harbour.get("walls", ()), *filter(None, [self.harbour.get("quay")]), *self.harbour.get("docks", ())]
        points = [
            point
            for shape in (*self.jetties, *self.settlement.get("roads", ()), self.settlement.get("town_wall", ()),
                          *(building["footprint"] for building in self.buildings))
            for point in shape
        ]
        xs, ys = [x for x, _ in points] or [0], [y for _, y in points] or [0]
        self.bounds = (min(xs) - 40, min(ys) - 40, max(xs) + 40, max(ys) + 40)
        self.clearings = self.find_clearings()

    def find_clearings(self):
        if not self.settlement:
            return []
        clearings = [(*self.settlement["center"], 120.0), (*self.settlement["shore"], 150.0)]
        clearings += [(*building["center"], building["radius"] + 64.0) for building in self.buildings]
        for road in self.settlement["roads"]:
            for start, end in zip(road, road[1:]):
                steps = max(1, round(math.dist(start, end) / 70))
                clearings += [(*midpoint(start, end, step / steps), 58.0) for step in range(steps + 1)]
        return clearings

    def touches(self, left, top, right, bottom):
        return self.bounds[2] >= left and self.bounds[0] <= right and self.bounds[3] >= top and self.bounds[1] <= bottom

    def paint(self, tile, left, top, scale):
        size = tile.get_width() * DETAIL
        sheet = pygame.Surface((size, size), pygame.SRCALPHA)
        brush = TownBrush(sheet, left, top, scale * DETAIL)
        self.paint_streets(brush)
        yield
        self.paint_harbour(brush)
        yield
        span = tile.get_width() / scale
        for index, building in enumerate(self.buildings):
            (x, y), reach = building["center"], building["radius"] + 40.0
            if left - reach < x < left + span + reach and top - reach < y < top + span + reach:
                brush.building(building)
                if index % 5 == 0:
                    yield
        tile.blit(pygame.transform.smoothscale(sheet, tile.get_size()), (0, 0))

    def paint_streets(self, brush):
        width = self.settlement.get("town_scale", 1.0)
        for road in self.settlement.get("roads", ()):
            brush.path(ROAD_EDGE, road, 19 * width)
        plaza = self.settlement.get("plaza")
        if plaza:
            plaza = smooth_loop(plaza, 4)
            brush.polygon(ROAD_EDGE, plaza)
        for road in self.settlement.get("roads", ()):
            brush.path(ROAD, road, 14 * width)
        if plaza:
            middle = self.settlement["center"]
            brush.polygon(shade(ROAD, 1.06), [midpoint(middle, point, 0.9) for point in plaza])
            brush.circle(STONE_DARK, middle, 7)
            brush.circle(STONE, middle, 5.6)
            brush.circle((78, 132, 140), middle, 3.8)
        wall = self.settlement.get("town_wall")
        if wall:
            brush.path(SHADOW, [(x + 3, y + 4) for x, y in wall], 7, closed=True)
            brush.path(STONE_DARK, wall, 7, closed=True)
            brush.path(STONE, wall, 4.6, closed=True)
            for x, y in wall:
                brush.circle(STONE_DARK, (x, y), 7.5)
                brush.circle(shade(STONE, 1.1), (x, y), 5.6)

    def paint_harbour(self, brush):
        if not self.harbour:
            return
        base, deck, highlight = self.timber
        apron = self.harbour["apron"]
        if brush.sees(apron):
            self.paint_paving(brush, apron)
        for jetty in self.jetties:
            brush.polygon((8, 34, 44, 110), [(x + 6, y + 8) for x, y in jetty])
        for jetty in filter(brush.sees, self.jetties):
            brush.planked(jetty, base, deck, highlight)
        axis_x, axis_y = self.harbour["axis"]
        for x, y in self.harbour["berths"]:
            for along in (-61.0, 61.0):
                post = (x + axis_x * along, y + axis_y * along)
                brush.circle(shade(base, 0.7), post, 4)
                brush.circle(highlight, (post[0] - 0.8, post[1] - 0.8), 2)
        self.paint_cargo(brush)
        for x, y in self.harbour["heads"]:
            brush.circle((8, 34, 44, 120), (x + 5, y + 7), 15)
            brush.circle(STONE_DARK, (x, y), 14)
            brush.circle(STONE, (x, y), 11.5)
            brush.circle(shade(STONE, 1.25), (x, y), 7)
            brush.circle((255, 214, 124), (x, y), 3.4)

    @staticmethod
    def paint_paving(brush, apron):
        brush.path(shade(PAVING, 0.55), apron, 5, closed=True)
        brush.polygon(shade(PAVING, 0.80), apron)
        chance = random.Random(round(apron[0][0]))
        courses = max(4, round(math.dist(apron[0], apron[3]) / 9))
        slabs = max(4, round(math.dist(apron[0], apron[1]) / 14))
        for course in range(courses):
            near, far = (course + 0.06) / courses, (course + 0.94) / courses
            for slab in range(-1, slabs):
                left = max(0.0, (slab + 0.04 + (course % 2) * 0.5) / slabs)
                right = min(1.0, (slab + 0.96 + (course % 2) * 0.5) / slabs)
                if right <= left:
                    continue
                corners = [
                    midpoint(midpoint(apron[0], apron[1], across), midpoint(apron[3], apron[2], across), inland)
                    for across, inland in ((left, near), (right, near), (right, far), (left, far))
                ]
                brush.polygon(shade(PAVING, chance.uniform(0.92, 1.08)), corners)

    def paint_cargo(self, brush):
        """Barrels, crates and rope left about the quay."""
        chance = random.Random(round(sum(self.harbour["heads"][0])))
        apron = self.harbour["apron"]
        for _ in range(16):
            across, inland = chance.uniform(0.08, 0.92), chance.uniform(0.08, 0.46)
            spot = midpoint(midpoint(apron[0], apron[1], across), midpoint(apron[3], apron[2], across), inland)
            brush.circle(SHADOW, (spot[0] + 1.6, spot[1] + 2.2), 4.2)
            if chance.random() < 0.6:
                brush.circle((74, 48, 30), spot, 3.8)
                brush.circle((150, 104, 62), spot, 2.8)
                brush.circle((104, 70, 42), spot, 1.2)
            else:
                size = chance.uniform(3.4, 5.2)
                corners = [(spot[0] + dx * size, spot[1] + dy * size) for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                brush.polygon((82, 56, 34), corners)
                brush.polygon((168, 126, 78), [midpoint(spot, corner, 0.76) for corner in corners])
                brush.line((104, 72, 44), corners[0], corners[2], 1.0)


class TownBrush:
    def __init__(self, surface, left, top, scale):
        self.surface = surface
        self.left, self.top, self.scale = left, top, scale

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
            if len(colour) == 3:
                for point in placed:
                    pygame.draw.circle(self.surface, colour, point, max(1, width * self.scale / 2))

    def planked(self, shape, base, deck, highlight):
        self.polygon(base, shape)
        start, end, far_end, far_start = shape
        length, breadth = math.dist(start, end), math.dist(end, far_end)
        shrink = max(0.5, 1 - 3.4 / max(4.0, breadth))
        side_a = [midpoint(midpoint(start, far_start), start, shrink), midpoint(midpoint(end, far_end), end, shrink)]
        side_b = [midpoint(midpoint(start, far_start), far_start, shrink), midpoint(midpoint(end, far_end), far_end, shrink)]
        inner = [side_a[0], side_a[1], side_b[1], side_b[0]]
        self.polygon(deck, inner)
        planks = max(2, min(90, round(length / 7.5)))
        if self.scale >= 0.8:
            for plank in range(1, planks):
                amount = plank / planks
                tone = shade(deck, 0.74 if plank % 3 else 0.60)
                self.line(tone, midpoint(inner[0], inner[1], amount), midpoint(inner[3], inner[2], amount), 0.9)
        self.line(highlight, inner[0], inner[1], 1.3)
        self.line(shade(base, 0.9), inner[3], inner[2], 1.3)

    def building(self, building):
        corners = building["footprint"]
        if math.dist(corners[0], corners[1]) < math.dist(corners[1], corners[2]):
            corners = corners[1:] + corners[:1]
        kind = building["kind"]
        height = {"church": 13, "fort": 12, "warehouse": 9}.get(kind, 7)
        shifted = [(x + height * 0.62, y + height * 0.78) for x, y in corners]
        for index in range(4):
            following = (index + 1) % 4
            self.polygon(SHADOW, [corners[index], corners[following], shifted[following], shifted[index]])
        middle = midpoint(corners[0], corners[2])
        eaves = [midpoint(middle, corner, 1.09) for corner in corners]
        self.polygon(shade(building["facade"], 0.62), corners)
        if kind == "fort":
            self.fort(eaves, middle)
            return
        self.roof(eaves, building["roof"], hipped=kind not in {"warehouse", "church"})
        self.trimmings(kind, eaves, middle, building)

    def roof(self, eaves, colour, hipped):
        a, b, c, d = eaves
        near_ridge, far_ridge = midpoint(a, d), midpoint(b, c)
        inset = 0.24 if hipped else 0.0
        ridge = midpoint(near_ridge, far_ridge, inset), midpoint(near_ridge, far_ridge, 1 - inset)
        middle = midpoint(a, c)
        for facet in ((a, b, ridge[1], ridge[0]), (d, c, ridge[1], ridge[0]), (a, d, ridge[0]), (b, c, ridge[1])):
            edge = midpoint(facet[0], facet[1])
            reach = max(0.01, math.dist(edge, middle))
            facing = ((edge[0] - middle[0]) * LIGHT[0] + (edge[1] - middle[1]) * LIGHT[1]) / reach
            self.polygon(shade(colour, 0.96 + 0.30 * facing), facet)
        if self.scale >= 1.0:
            courses = max(3, round(math.dist(a, b) / 4.5))
            for course in range(1, courses):
                along = course / courses
                ridge_point = midpoint(ridge[0], ridge[1], max(0.0, min(1.0, (along - inset) / max(0.01, 1 - 2 * inset))))
                self.line(shade(colour, 0.80), midpoint(a, b, along), ridge_point, 0.5)
                self.line(shade(colour, 0.66), midpoint(d, c, along), ridge_point, 0.5)
        self.line(shade(colour, 1.35), ridge[0], ridge[1], 1.1)
        self.path(shade(colour, 0.50), eaves, 0.8, closed=True)

    def fort(self, eaves, middle):
        self.polygon(STONE_DARK, eaves)
        self.polygon(shade(STONE, 1.10), [midpoint(middle, corner, 0.90) for corner in eaves])
        self.polygon(shade(STONE, 0.70), [midpoint(middle, corner, 0.62) for corner in eaves])
        self.polygon(shade(ROAD, 0.92), [midpoint(middle, corner, 0.55) for corner in eaves])
        for corner in eaves:
            self.circle(STONE_DARK, corner, 5.4)
            self.circle(shade(STONE, 1.2), corner, 4.0)

    def trimmings(self, kind, eaves, middle, building):
        a, b, _, d = eaves
        if kind == "church":
            tower = midpoint(midpoint(a, d), middle, 0.12)
            length = max(0.01, math.dist(a, b))
            along = ((b[0] - a[0]) / length * 4.6, (b[1] - a[1]) / length * 4.6)
            across = (-along[1], along[0])
            corners = [
                (tower[0] + along[0] * i + across[0] * j, tower[1] + along[1] * i + across[1] * j)
                for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))
            ]
            self.polygon((92, 82, 68), corners)
            self.polygon((226, 214, 184), [midpoint(tower, corner, 0.76) for corner in corners])
            self.line((120, 88, 44), (tower[0], tower[1] - 3), (tower[0], tower[1] + 3), 1.2)
            self.line((120, 88, 44), (tower[0] - 2.2, tower[1] - 0.8), (tower[0] + 2.2, tower[1] - 0.8), 1.2)
            return
        chimney = midpoint(middle, a if kind != "tavern" else b, 0.42)
        self.circle(shade(STONE_DARK, 0.7), (chimney[0] + 0.7, chimney[1] + 0.9), 1.9)
        self.circle(shade(STONE, 1.05), chimney, 1.7)
        if kind in {"tavern", "shop"}:
            door = midpoint(eaves[3], eaves[2])
            self.circle((70, 44, 26), door, 2.4)
            self.circle((240, 194, 98) if kind == "tavern" else (190, 92, 62), door, 1.8)
