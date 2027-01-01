import math
import random
from dataclasses import dataclass, field
from functools import cached_property

import pygame

from ..geometry import nearest_polygon_edge, point_in_polygon
from .coastline import Coastline, Contour, fractal_loop
from .textures import tile_across
from .volcano import Volcano

TILE = 256
LEVELS = (0.0625, 0.25, 0.5, 1.0, 2.0, 4.0)
SHALLOWS_REACH = 330.0
TREE_SPACING = 27.0
TREE_CELL = 96
COVER_CELL = 12.0
SAND, MEADOW, FOREST = 1, 2, 3
HILL_TILE_WORLD_SIZE = 2600.0
GLADE_TILE_WORLD_SIZE = 4300.0
CRAG_TILE_WORLD_SIZE = 7400.0
SHELTER = 26.0

WET_SAND = (150, 126, 84)
CORAL_SAND = (206, 178, 136)
CORAL = ((150, 74, 58), (176, 104, 72), (122, 84, 74), (196, 138, 88), (112, 104, 70))


@dataclass
class Survey:
    """Everything there is to paint, by key. Known things may be left out when it is sent to somebody who has them."""

    islands: dict = field(default_factory=dict)
    reefs: dict = field(default_factory=dict)
    towns: dict = field(default_factory=dict)
    harbours: list = field(default_factory=list)
    volcanoes: list = field(default_factory=list)

    def keys(self):
        return tuple(self.islands), tuple(self.reefs), tuple(self.towns)

    def news_since(self, earlier):
        """The same survey, with None for anything already in the earlier one."""
        if earlier is None:
            return self
        fresh = [{key: None if key in old else value for key, value in new.items()}
                 for new, old in ((self.islands, earlier.islands), (self.reefs, earlier.reefs), (self.towns, earlier.towns))]
        return Survey(*fresh, self.harbours, self.volcanoes)


class PaintedIsland:
    """An island as it is drawn. The curves are only worked out once something has to be painted."""

    def __init__(self, polygon, seed, harbours, towns, waters, volcanoes=()):
        xs, ys = [x for x, _ in polygon], [y for _, y in polygon]
        self.polygon = polygon
        self.seed = seed
        self.harbours = harbours
        self.waters = waters
        self.extent = (min(xs), min(ys), max(xs), max(ys))
        self.bounds = (self.extent[0] - SHALLOWS_REACH, self.extent[1] - SHALLOWS_REACH, self.extent[2] + SHALLOWS_REACH, self.extent[3] + SHALLOWS_REACH)
        self.towns = [town for town in towns if town.touches(*self.extent)]
        self.volcanoes = [volcano for volcano in volcanoes if point_in_polygon((volcano.x, volcano.y), polygon)]
        self.clearings = [clearing for town in self.towns for clearing in town.clearings] + [(volcano.x, volcano.y, volcano.radius * 0.86) for volcano in self.volcanoes]

    def touches(self, left, top, right, bottom):
        min_x, min_y, max_x, max_y = self.bounds
        return max_x >= left and min_x <= right and max_y >= top and min_y <= bottom

    @cached_property
    def coast(self):
        return Coastline(self.polygon, self.seed, self.harbours)

    @cached_property
    def shallows(self):
        return self.waters.shallows_beside(*self.polygon[0])

    @property
    def bright_shallow(self):
        return self.shallows[1]

    @cached_property
    def beach(self):
        return min(58.0, self.coast.breadth * 0.10)

    @cached_property
    def outline(self):
        return Contour(self.coast.outline)

    @cached_property
    def shore(self):
        return Contour(self.coast.shore)

    @cached_property
    def sandbar(self):
        return Contour(self.coast.contour(-26.0, 22.0, self.seed + 5))

    @cached_property
    def dry_sand(self):
        return Contour(self.coast.contour(self.beach * 0.28, self.beach * 0.12, self.seed + 1))

    @cached_property
    def meadow(self):
        return Contour(self.coast.contour(self.beach, self.beach * 0.75, self.seed + 2))

    @cached_property
    def forest(self):
        return Contour(self.coast.contour(self.beach * 1.9 + 14, self.beach * 1.25, self.seed + 3))

    @cached_property
    def highland(self):
        breadth = self.coast.breadth
        return Contour(self.coast.contour(breadth * 0.27, breadth * 0.07, self.seed + 4)) if breadth > 1500 else None

    @cached_property
    def sheltered(self):
        """The points of the shore that have a quay or a mole built over them, where no surf runs."""
        works = [wall for town in self.towns for wall in town.harbour.collision_polygons]
        boxes = [(wall, min(x for x, _ in wall) - SHELTER, min(y for _, y in wall) - SHELTER, max(x for x, _ in wall) + SHELTER, max(y for _, y in wall) + SHELTER) for wall in works]
        return frozenset(
            index for index, (x, y) in enumerate(self.coast.shore)
            if any(left < x < right and top < y < bottom and (point_in_polygon((x, y), wall) or nearest_polygon_edge(x, y, wall)[1] < SHELTER)
                   for wall, left, top, right, bottom in boxes)
        )

    @cached_property
    def cover(self):
        """A small map of what grows where, so that neighbouring tiles agree about every tree."""
        left, top, right, bottom = self.extent
        chart = pygame.Surface((math.ceil((right - left) / COVER_CELL) + 1, math.ceil((bottom - top) / COVER_CELL) + 1), depth=8)
        chart.set_palette([(level, level, level) for level in range(256)])
        for contour, kind in ((self.shore, SAND), (self.meadow, MEADOW), (self.forest, FOREST)):
            pygame.draw.polygon(chart, kind, [((x - left) / COVER_CELL, (y - top) / COVER_CELL) for x, y in contour.points])
        return chart

    def cover_at(self, x, y):
        column, row = int((x - self.extent[0]) / COVER_CELL), int((y - self.extent[1]) / COVER_CELL)
        width, height = self.cover.get_size()
        return self.cover.get_at_mapped((column, row)) if 0 <= column < width and 0 <= row < height else 0


class Shoal:
    """A reef just under the surface."""

    def __init__(self, polygon, seed, waters):
        chance = random.Random(seed)
        _, self.bright_shallow = waters.shallows_beside(*polygon[0])
        outline = [tuple(point) for point in polygon]
        self.outline = Contour(outline)
        self.seed = seed
        xs, ys = [x for x, _ in outline], [y for _, y in outline]
        self.bounds = (min(xs) - 90, min(ys) - 90, max(xs) + 90, max(ys) + 90)
        centre = (sum(xs) / len(xs), sum(ys) / len(ys))
        ragged = fractal_loop(chance, 14, 3)
        steps = 90
        crest = []
        for step in range(steps):
            position = step / steps * len(outline)
            index = int(position)
            (ax, ay), (bx, by) = outline[index], outline[(index + 1) % len(outline)]
            x, y = ax + (bx - ax) * (position - index), ay + (by - ay) * (position - index)
            reach = 0.66 + 0.34 * ragged(step / steps)
            crest.append((centre[0] + (x - centre[0]) * reach, centre[1] + (y - centre[1]) * reach))
        self.crest = Contour(crest)
        breadth = min(self.bounds[2] - self.bounds[0], self.bounds[3] - self.bounds[1]) - 180
        self.heads = []
        for _ in range(max(9, round(breadth / 11))):
            rim = chance.choice(crest)
            inward = math.sqrt(chance.random()) * 0.88
            x, y = centre[0] + (rim[0] - centre[0]) * inward, centre[1] + (rim[1] - centre[1]) * inward
            spread = chance.uniform(6.0, 20.0)
            for _ in range(round(spread * 1.6)):
                self.heads.append((chance.gauss(x, spread), chance.gauss(y, spread * 0.8), chance.uniform(1.8, 5.6), chance.choice(CORAL)))

    def touches(self, left, top, right, bottom):
        return self.bounds[2] >= left and self.bounds[0] <= right and self.bounds[3] >= top and self.bounds[1] <= bottom


class TerrainPainter:
    """Paints islands, shoals and towns onto tiles. It knows nothing about the screen, so it can work in another process."""

    def __init__(self, textures, waters, tints):
        self.textures = textures
        self.waters = waters
        self.tints = {name: tuple(tint) for name, tint in tints.items()}
        self.wet_sand = tuple(side * tint // 255 for side, tint in zip(WET_SAND, self.tints.get("sand", (255, 255, 255))))
        self.volcanoes = []
        self.islands = {}
        self.shoals = {}
        self.towns = {}
        self.tree_sprites = {}

    def survey(self, survey):
        """Bring everything up to date. Returns whatever has come, gone or changed."""
        self.volcanoes = [Volcano(*place) for place in survey.volcanoes]
        changed_towns = self.replace(self.towns, survey.towns, lambda town: town)
        towns = list(self.towns.values())
        for key, island in list(self.islands.items()):
            if any(town.touches(*island.bounds) for town in changed_towns) and survey.islands.get(key, island.polygon) is None:
                survey.islands[key] = island.polygon
            if any(town.touches(*island.bounds) for town in changed_towns):
                del self.islands[key]
        return changed_towns + self.replace(self.islands, survey.islands, lambda polygon: PaintedIsland(
            polygon, int(abs(polygon[0][0] * 7 + polygon[0][1] * 13)), survey.harbours, towns, self.waters, self.volcanoes,
        )) + self.replace(self.shoals, survey.reefs, lambda reef: Shoal(reef, int(abs(reef[0][0] * 5 + reef[0][1] * 11)), self.waters))

    @staticmethod
    def replace(standing, wanted, build):
        changed = [standing.pop(key) for key in list(standing) if key not in wanted]
        for key, plan in wanted.items():
            if key not in standing:
                standing[key] = build(plan)
                changed.append(standing[key])
        return changed

    @staticmethod
    def tile_bounds(scale, tile_x, tile_y):
        span = TILE / scale
        return tile_x * span, tile_y * span, (tile_x + 1) * span, (tile_y + 1) * span

    def is_open_sea(self, key):
        view = self.tile_bounds(*key)
        return not any(thing.touches(*view) for group in (self.islands, self.shoals, self.towns) for thing in group.values())

    def paint_tile(self, scale, tile_x, tile_y):
        """A generator that pauses between steps and finally returns the tile, or None for open sea."""
        view = self.tile_bounds(scale, tile_x, tile_y)
        left, top = view[:2]
        islands = [island for island in self.islands.values() if island.touches(*view)]
        shoals = [shoal for shoal in self.shoals.values() if shoal.touches(*view)]
        towns = [town for town in self.towns.values() if town.touches(*view)]
        if not (islands or shoals or towns):
            return None
        surface = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        shores = {}
        for island in islands:
            shores[island] = self.shore_mask(island, left, top, scale)
            yield
        dry = {island for island, mask in shores.items() if pygame.transform.average_color(mask)[3] == 255}
        yield
        for island in islands:
            if island not in dry:
                yield from self.paint_shallows(surface, island, left, top, scale)
        for shoal in shoals:
            self.paint_shoal(surface, shoal, left, top, scale)
            yield
        for island in islands:
            if not self.is_blank(shores[island]):
                yield from self.paint_land(surface, island, shores[island], left, top, scale)
        for town in towns:
            yield from town.paint(surface, left, top, scale)
        return surface

    def shore_mask(self, island, left, top, scale):
        shore = self.mask(island.shore, left, top, scale, 0.8 / scale)
        shore.blit(self.mask(island.outline, left, top, scale), (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        return shore

    @staticmethod
    def mask(contour, left, top, scale, blur=0.0, swell=0.0):
        """White, with alpha inside the contour. Painted small and enlarged when it is blurry."""
        span, reach = TILE / scale, blur * 2 + swell + 4 / scale
        if not contour.passes_near(left - reach, top - reach, left + span + reach, top + span + reach):
            plain = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
            plain.fill((255, 255, 255, 255 if contour.encloses((left + span / 2, top + span / 2)) else 0))
            return plain
        softness = blur * scale
        reduction = 8 if softness > 16 else 4 if softness > 6 else 2 if softness > 2.4 else 1
        size = TILE // reduction
        fine = scale / reduction
        radius = max(0, round(blur * fine))
        pad = radius * 2 + 2
        sheet = pygame.Surface((size + pad * 2, size + pad * 2), pygame.SRCALPHA)
        sheet.fill((255, 255, 255, 0))
        contour_points = contour.points if scale > LEVELS[0] else contour.points[::2]
        points = [((x - left) * fine + pad, (y - top) * fine + pad) for x, y in contour_points]
        pygame.draw.polygon(sheet, (255, 255, 255, 255), points)
        if swell:
            pygame.draw.lines(sheet, (255, 255, 255, 255), True, points, max(1, round(swell * 2 * fine)))
        if radius:
            sheet = pygame.transform.box_blur(sheet, radius)
        if radius > 1:
            sheet = pygame.transform.box_blur(sheet, radius // 2)
        cropped = sheet.subsurface((pad, pad, size, size))
        return pygame.transform.smoothscale(cropped, (TILE, TILE)) if reduction > 1 else cropped

    @staticmethod
    def is_blank(mask):
        return pygame.transform.average_color(mask)[3] == 0 and not mask.get_bounding_rect().width

    @staticmethod
    def wash(surface, mask, colour, strength):
        layer = mask.copy()
        layer.fill((*colour, round(255 * strength)), special_flags=pygame.BLEND_RGBA_MULT)
        surface.blit(layer, (0, 0))

    def paint_shallows(self, surface, island, left, top, scale):
        coast = island.shore
        self.wash(surface, self.mask(coast, left, top, scale, 120.0, 110.0), island.shallows[0], 0.62)
        yield
        bright = self.mask(coast, left, top, scale, 46.0, 52.0)
        self.wash(surface, bright, island.bright_shallow, 0.66)
        yield
        if scale == LEVELS[0]:
            return
        self.texture_layer(surface, "caustics", bright, left, top, scale)
        yield
        self.wash(surface, self.mask(island.sandbar, left, top, scale, 11.0), (188, 206, 158), 0.55)
        self.texture_layer(surface, "foam", self.mask(coast, left, top, scale, 6.0, 9.0), left, top, scale)

    def paint_shoal(self, surface, shoal, left, top, scale):
        self.wash(surface, self.mask(shoal.outline, left, top, scale, 26.0, 8.0), shoal.bright_shallow, 0.60)
        self.wash(surface, self.mask(shoal.crest, left, top, scale, 12.0), CORAL_SAND, 0.46)
        heads = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        for x, y, radius, colour in shoal.heads:
            pygame.draw.circle(heads, colour, ((x - left) * scale, (y - top) * scale), max(1, radius * scale))
        softened = pygame.transform.box_blur(heads, max(1, round(1.4 * scale)))
        softened.fill((255, 255, 255, 225), special_flags=pygame.BLEND_RGBA_MULT)
        surface.blit(softened, (0, 0))

    def paint_land(self, surface, island, shore, left, top, scale):
        self.texture_layer(surface, "sand", shore, left, top, scale)
        yield
        if scale > LEVELS[0]:
            wet = shore.copy()
            wet.blit(self.mask(island.dry_sand, left, top, scale, 5.0), (0, 0), special_flags=pygame.BLEND_RGBA_SUB)
            self.wash(surface, wet, self.wet_sand, 0.62)
            yield
        meadow = self.mask(island.meadow, left, top, scale, 5.0)
        meadow.blit(shore, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        self.texture_layer(surface, "grass", meadow, left, top, scale)
        yield
        forest = self.mask(island.forest, left, top, scale, 9.0)
        forest.blit(meadow, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        yield
        self.scatter_cover(forest, "glades", GLADE_TILE_WORLD_SIZE, left, top, scale)
        self.clear_ground(forest, island, left, top, scale)
        yield
        self.texture_layer(surface, "jungle", forest, left, top, scale)
        yield
        if island.highland and scale > LEVELS[0]:
            highland = self.mask(island.highland, left, top, scale, 60.0)
            highland.blit(meadow, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            self.scatter_cover(highland, "crags", CRAG_TILE_WORLD_SIZE, left, top, scale)
            self.clear_ground(highland, island, left, top, scale)
            self.texture_layer(surface, "rock", highland, left, top, scale)
            yield
        self.paint_relief(surface, meadow, left, top, scale)
        yield
        for volcano in island.volcanoes:
            if volcano.touches(left, top, left + TILE / scale, top + TILE / scale):
                yield from volcano.paint(self, surface, meadow, left, top, scale)
        if scale >= 0.5:
            yield from self.plant_trees(surface, island, left, top, scale)

    def texture_layer(self, surface, name, mask, left, top, scale):
        if self.is_blank(mask):
            return
        size = max(64, round(512 * scale))
        layer = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        tile_across(layer, self.textures.scaled(name, min(size, 1024), self.tints.get(name)), left * scale, top * scale)
        layer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        surface.blit(layer, (0, 0))

    def scatter_cover(self, mask, texture, world_size, left, top, scale):
        """Break a wood or a range of hills into natural patches."""
        span = TILE / scale
        patches = self.textures.crop(texture, left, top, span, span, world_size, (TILE, TILE))
        mask.blit(patches, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)

    @staticmethod
    def clear_ground(mask, island, left, top, scale):
        """Thin the forest where a town stands."""
        span = TILE / scale
        near = [
            (x, y, radius) for x, y, radius in island.clearings
            if left - radius < x < left + span + radius and top - radius < y < top + span + radius
        ]
        if not near:
            return
        veil = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        for x, y, radius in near:
            pygame.draw.circle(veil, (0, 0, 0, 255), ((x - left) * scale, (y - top) * scale), radius * scale)
        veil = pygame.transform.box_blur(veil, max(1, min(60, round(22 * scale))))
        mask.blit(veil, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)

    def paint_relief(self, surface, mask, left, top, scale):
        span = TILE / scale
        light = self.textures.crop("hills", left, top, span, span, HILL_TILE_WORLD_SIZE, (TILE, TILE)).convert_alpha()
        inverse = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        inverse.fill((255, 255, 255, 255))
        light.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        inverse.blit(light, (0, 0))
        surface.blit(inverse, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)

    def plant_trees(self, surface, island, left, top, scale):
        """Trees stand on a jittered grid that belongs to the world, not to the tile."""
        overlap = 26.0
        span = TILE / scale
        first_x, last_x = math.floor((left - overlap) / TREE_SPACING), math.floor((left + span + overlap) / TREE_SPACING)
        first_y, last_y = math.floor((top - overlap) / TREE_SPACING), math.floor((top + span + overlap) / TREE_SPACING)
        clearings = [
            (x, y, radius) for x, y, radius in island.clearings
            if left - overlap - radius < x < left + span + overlap + radius and top - overlap - radius < y < top + span + overlap + radius
        ]
        glades = self.textures.image("glades")
        glade_size, per_unit = glades.get_width(), glades.get_width() / GLADE_TILE_WORLD_SIZE
        shadows, trees = [], []
        for cell_y in range(first_y, last_y + 1):
            if cell_y % 6 == 0:
                yield
            for cell_x in range(first_x, last_x + 1):
                roll = self.rolls((cell_x * 73856093) ^ (cell_y * 19349663) ^ island.seed)
                x, y = (cell_x + next(roll)) * TREE_SPACING, (cell_y + next(roll)) * TREE_SPACING
                ground = island.cover_at(x, y)
                if not ground:
                    continue
                if ground == FOREST and glades.get_at((int(x * per_unit) % glade_size, int(y * per_unit) % glade_size))[3] > 150:
                    row, likelihood = 1, 0.34
                elif ground >= MEADOW:
                    row, likelihood = (0, 0.42) if next(roll) < 0.6 else (1, 0.5)
                else:
                    row, likelihood = 0, 0.10
                if next(roll) > likelihood or any((x - cx) ** 2 + (y - cy) ** 2 < radius * radius for cx, cy, radius in clearings):
                    continue
                pixels = max(4, round((30.0 if row == 0 else 34.0) * (0.72 + next(roll) * 0.6) * scale))
                sprite, shadow = self.tree_sprite(row, int(next(roll) * 8), pixels)
                corner = ((x - left) * scale - pixels / 2, (y - top) * scale - pixels / 2)
                drop = pixels * 0.16
                shadows.append((shadow, (corner[0] + drop, corner[1] + drop)))
                trees.append((sprite, corner))
        surface.fblits(shadows)
        surface.fblits(trees)

    @staticmethod
    def rolls(seed):
        """A cheap run of random numbers. Seeding random.Random for every tree took longer than drawing them."""
        value = (seed * 2654435761 + 1013904223) & 0xFFFFFFFF
        while True:
            value = (value * 1664525 + 1013904223) & 0xFFFFFFFF
            yield ((value ^ (value >> 15)) & 0xFFFFFF) / 0x1000000

    def tree_sprite(self, row, column, pixels):
        pixels = pixels if pixels < 24 else pixels // 3 * 3
        key = (row, column, pixels)
        if key not in self.tree_sprites:
            sheet = self.textures.image("trees")
            source = sheet.subsurface((column * TREE_CELL, row * TREE_CELL, TREE_CELL, TREE_CELL))
            sprite = pygame.transform.smoothscale(source, (pixels, pixels))
            shadow = sprite.copy()
            shadow.fill((8, 18, 14, 110), special_flags=pygame.BLEND_RGBA_MULT)
            self.tree_sprites[key] = sprite, shadow
        return self.tree_sprites[key]
