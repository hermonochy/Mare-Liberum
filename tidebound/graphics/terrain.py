import math
import random
import time

import pygame

from .coastline import Coastline, Contour, fractal_loop
from .surf import Surf
from .textures import SurfaceCache, tile_across

TILE = 256
LEVELS = (0.0625, 0.25, 0.5, 1.0, 2.0, 4.0)
SHALLOWS_REACH = 330.0
PAINTING_SECONDS = 0.001
HURRIED_PAINTING_SECONDS = 0.009
WORKING_FRAME_SECONDS = 0.013
TREE_SPACING = 27.0
TREE_CELL = 96
HILL_TILE_WORLD_SIZE = 2600.0
GLADE_TILE_WORLD_SIZE = 4300.0
CRAG_TILE_WORLD_SIZE = 7400.0

WET_SAND = (150, 126, 84)
CORAL_SAND = (206, 178, 136)
CORAL = ((150, 74, 58), (176, 104, 72), (122, 84, 74), (196, 138, 88), (112, 104, 70))


class Island:
    def __init__(self, polygon, seed, harbours, clearings, waters):
        self.coast = Coastline(polygon, seed, harbours)
        self.seed = seed
        self.deep_shallow, self.bright_shallow = waters.shallows_beside(*polygon[0])
        breadth = self.coast.breadth
        self.beach = min(58.0, breadth * 0.10)
        self.outline = Contour(self.coast.outline)
        self.shore = Contour(self.coast.shore)
        self.sandbar = Contour(self.coast.contour(-26.0, 22.0, seed + 5))
        self.dry_sand = Contour(self.coast.contour(self.beach * 0.28, self.beach * 0.12, seed + 1))
        self.meadow = Contour(self.coast.contour(self.beach, self.beach * 0.75, seed + 2))
        self.forest = Contour(self.coast.contour(self.beach * 1.9 + 14, self.beach * 1.25, seed + 3))
        self.highland = Contour(self.coast.contour(breadth * 0.27, breadth * 0.07, seed + 4)) if breadth > 1500 else None
        min_x, min_y, max_x, max_y = self.coast.bounds
        self.bounds = (min_x - SHALLOWS_REACH, min_y - SHALLOWS_REACH, max_x + SHALLOWS_REACH, max_y + SHALLOWS_REACH)
        self.clearings = [
            (x, y, radius) for x, y, radius in clearings
            if min_x < x < max_x and min_y < y < max_y
        ]

    def touches(self, left, top, right, bottom):
        min_x, min_y, max_x, max_y = self.bounds
        return max_x >= left and min_x <= right and max_y >= top and min_y <= bottom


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


class TerrainRenderer:
    """Draws islands, shoals and towns from tiles that are painted a little at a time and then reused.

    The coarsest level stands in for finer tiles until they are ready, and is itself painted ahead of the
    camera whenever there is nothing better to do.
    """

    def __init__(self, textures, waters):
        self.textures = textures
        self.waters = waters
        self.surveyed = None
        self.islands = {}
        self.shoals = {}
        self.towns = {}
        self.tiles = SurfaceCache(420)
        self.coarse = {}
        self.world_painted = False
        self.painting_seconds = 0.0
        self.settled = False
        self.stale = set()
        self.jobs = {}
        self.fitted = SurfaceCache(260)
        self.serial = 0
        self.tree_sprites = {}
        self.surf = Surf()

    def survey(self, polygons, reefs, harbours, towns):
        """Repaint whatever has changed since the last survey, showing the old tiles until the new are ready."""
        surveyed = (tuple(map(id, polygons)), tuple(map(id, reefs)), tuple(map(id, towns)))
        if surveyed == self.surveyed:
            return
        self.surveyed = surveyed
        self.world_painted = False
        changed_towns = self.replace(self.towns, {id(town): (lambda town=town: town) for town in towns})
        clearings = [clearing for town in self.towns.values() for clearing in town.clearings]
        for key, island in list(self.islands.items()):
            if any(town.touches(*island.bounds) for town in changed_towns):
                del self.islands[key]
        changed = changed_towns + self.replace(self.islands, {
            id(polygon): lambda polygon=polygon: Island(polygon, int(abs(polygon[0][0] * 7 + polygon[0][1] * 13)), harbours, clearings, self.waters)
            for polygon in polygons
        }) + self.replace(self.shoals, {
            id(reef): lambda reef=reef: Shoal(reef, int(abs(reef[0][0] * 5 + reef[0][1] * 11)), self.waters) for reef in reefs
        })
        self.surf.forget()
        for key in [*self.tiles.entries, *self.coarse, *self.jobs]:
            if any(thing.touches(*self.tile_bounds(*key)) for thing in changed):
                self.jobs.pop(key, None)
                self.stale.add(key)

    @staticmethod
    def replace(standing, wanted):
        """Bring a dictionary of painted things up to date. Returns everything that came or went."""
        changed = [standing.pop(key) for key in list(standing) if key not in wanted]
        for key, build in wanted.items():
            if key not in standing:
                standing[key] = build()
                changed.append(standing[key])
        return changed

    def unpainted_world(self, camera_x, camera_y):
        """The nearest tile of the coarsest level that is still to be painted."""
        span = TILE / LEVELS[0]
        missing = {
            (LEVELS[0], *tile)
            for thing in (*self.islands.values(), *self.shoals.values())
            for tile in self.tiles_covering(thing.bounds, LEVELS[0])
        } - self.coarse.keys()
        return sorted(missing, key=lambda key: math.hypot((key[1] + 0.5) * span - camera_x, (key[2] + 0.5) * span - camera_y))

    def draw(self, screen, camera_x, camera_y, zoom, seconds, last_frame_seconds=0.0):
        """last_frame_seconds is how long the previous frame took to work out, painting included."""
        width, height = screen.get_size()
        scale = next((level for level in LEVELS if level >= zoom * 0.8), LEVELS[-1])
        span = TILE / scale * zoom
        left, top = camera_x - width / (2 * zoom), camera_y - height / (2 * zoom)
        view = (left, top, left + width / zoom, top + height / zoom)
        corner_x, corner_y = round(left * zoom), round(top * zoom)
        self.work([key for tile in self.tiles_covering(view, LEVELS[0]) if (key := (LEVELS[0], *tile)) not in self.coarse], math.inf)
        missing, blits = [], []
        for tile_x, tile_y in self.tiles_covering(view, scale):
            key = (scale, tile_x, tile_y)
            x, y = round(tile_x * span), round(tile_y * span)
            size = (round((tile_x + 1) * span) - x, round((tile_y + 1) * span) - y)
            if not self.is_painted(key):
                missing.append((math.hypot((tile_x + 0.5) * span - camera_x * zoom, (tile_y + 0.5) * span - camera_y * zoom), key))
            picture = self.fitted_tile(key, size)
            if picture is not None:
                blits.append((picture, (x - corner_x, y - corner_y)))
        screen.fblits(blits)
        if zoom >= 0.42:
            self.surf.draw(screen, self.islands.values(), self.shoals.values(), view, zoom, seconds)
        budget = PAINTING_SECONDS
        self.settled = not missing
        if missing:
            spare = WORKING_FRAME_SECONDS - (last_frame_seconds - self.painting_seconds)
            budget = max(budget, min(HURRIED_PAINTING_SECONDS, spare))
        started = time.perf_counter()
        self.work(self.painting_order(missing, view, scale, camera_x, camera_y), started + budget)
        self.painting_seconds = time.perf_counter() - started

    def painting_order(self, missing, view, scale, camera_x, camera_y):
        """What is on screen first, nearest the middle, then what is about to be."""
        nearby = [(scale, *tile) for tile in self.tiles_covering(view, scale, 1)]
        order = [*(key for _, key in sorted(missing)), *(key for key in nearby if not self.is_painted(key)), *self.stale]
        if not order and not self.world_painted:
            order = self.unpainted_world(camera_x, camera_y)[:1]
            self.world_painted = not order
        return order

    @staticmethod
    def tiles_covering(view, scale, margin=0):
        span = TILE / scale
        return [
            (tile_x, tile_y)
            for tile_x in range(math.floor(view[0] / span) - margin, math.floor(view[2] / span) + margin + 1)
            for tile_y in range(math.floor(view[1] / span) - margin, math.floor(view[3] / span) + margin + 1)
        ]

    @staticmethod
    def tile_bounds(scale, tile_x, tile_y):
        span = TILE / scale
        return tile_x * span, tile_y * span, (tile_x + 1) * span, (tile_y + 1) * span

    def shelf(self, key):
        return self.coarse if key[0] == LEVELS[0] else self.tiles.entries

    def is_painted(self, key):
        return key not in self.stale and key in self.shelf(key)

    def fitted_tile(self, key, size):
        """The tile at the size it takes up on screen, or an enlarged piece of a coarser one, or None for open sea."""
        level, tile_x, tile_y = key
        for coarser in reversed(LEVELS[:LEVELS.index(level) + 1]):
            ratio = round(level / coarser)
            source = (coarser, tile_x // ratio, tile_y // ratio)
            shelf = self.shelf(source)
            if source not in shelf:
                continue
            painted, serial = shelf[source]
            if painted is None:
                return None
            if ratio == 1:
                if level != LEVELS[0]:
                    shelf.move_to_end(source)
                if size == (TILE, TILE):
                    return painted

            def fit():
                piece = TILE // ratio
                corner = (tile_x % ratio * piece, tile_y % ratio * piece)
                return pygame.transform.smoothscale(painted.subsurface((*corner, piece, piece)), size)
            return self.fitted.get((key, serial, size), fit)
        return None

    def work(self, keys, deadline):
        """Paint the tiles in order, stopping between brush strokes once time runs out."""
        for key in keys:
            job = self.jobs.get(key)
            if job is None:
                job = self.jobs[key] = self.paint_tile(*key)
            while True:
                if time.perf_counter() > deadline:
                    if len(self.jobs) > 24:
                        self.jobs = {key: self.jobs[key] for key in keys if key in self.jobs}
                    return
                try:
                    next(job)
                except StopIteration as finished:
                    self.shelve(key, finished.value)
                    break

    def shelve(self, key, painted):
        del self.jobs[key]
        self.stale.discard(key)
        if painted is not None and pygame.transform.average_color(painted)[3] == 255:
            painted = painted.convert()
        self.serial += 1
        if key[0] == LEVELS[0]:
            self.coarse[key] = (painted, self.serial)
        else:
            self.tiles.put(key, (painted, self.serial))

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
        self.wash(surface, self.mask(coast, left, top, scale, 120.0, 110.0), island.deep_shallow, 0.62)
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
            self.wash(surface, wet, WET_SAND, 0.62)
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
        if scale >= 0.5:
            yield from self.plant_trees(surface, island, meadow, forest, shore, left, top, scale)

    def texture_layer(self, surface, name, mask, left, top, scale):
        if self.is_blank(mask):
            return
        size = max(64, round(512 * scale))
        layer = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        tile_across(layer, self.textures.scaled(name, min(size, 1024)), left * scale, top * scale)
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

    def plant_trees(self, surface, island, meadow, forest, shore, left, top, scale):
        overlap = 26.0
        span = TILE / scale
        first_x, last_x = math.floor((left - overlap) / TREE_SPACING), math.floor((left + span + overlap) / TREE_SPACING)
        first_y, last_y = math.floor((top - overlap) / TREE_SPACING), math.floor((top + span + overlap) / TREE_SPACING)
        clearings = [
            (x, y, radius) for x, y, radius in island.clearings
            if left - radius < x < left + span + radius and top - radius < y < top + span + radius
        ]
        shadows, trees = [], []
        for cell_y in range(first_y, last_y + 1):
            if cell_y % 6 == 0:
                yield
            for cell_x in range(first_x, last_x + 1):
                chance = random.Random((cell_x * 73856093) ^ (cell_y * 19349663) ^ island.seed)
                x = (cell_x + chance.random()) * TREE_SPACING
                y = (cell_y + chance.random()) * TREE_SPACING
                px, py = (x - left) * scale, (y - top) * scale
                sample = (min(TILE - 1, max(0, int(px))), min(TILE - 1, max(0, int(py))))
                settled = any(math.hypot(x - cx, y - cy) < radius for cx, cy, radius in clearings)
                wooded = forest.get_at(sample)[3]
                if wooded > 150:
                    row, likelihood = 1, 0.34
                elif meadow.get_at(sample)[3] > 90:
                    row, likelihood = (0, 0.42) if chance.random() < 0.6 else (1, 0.5)
                elif shore.get_at(sample)[3] > 250:
                    row, likelihood = 0, 0.10
                else:
                    continue
                if chance.random() > likelihood * (0.22 if settled else 1.0):
                    continue
                breadth = (30.0 if row == 0 else 34.0) * (0.72 + chance.random() * 0.6)
                pixels = max(4, round(breadth * scale))
                sprite, shadow = self.tree_sprite(row, chance.randrange(8), pixels)
                corner = (px - pixels / 2, py - pixels / 2)
                drop = pixels * 0.16
                shadows.append((shadow, (corner[0] + drop, corner[1] + drop)))
                trees.append((sprite, corner))
        surface.fblits(shadows)
        surface.fblits(trees)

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
