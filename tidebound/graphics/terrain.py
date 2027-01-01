import math
import time

import pygame

from .paint_crew import PaintCrew, workers_available
from .surf import Surf
from .terrain_painter import LEVELS, TILE, TerrainPainter
from .textures import SurfaceCache

PAINTING_SECONDS = 0.001
HURRIED_PAINTING_SECONDS = 0.009
WORKING_FRAME_SECONDS = 0.013
STAND_IN_STEP = 4
SECONDS_AHEAD = (0.8, 1.7, 2.8)
WHOLE_SCREENS_AHEAD = 2.5
BLURRED_BY_SPEED = 1.4
NEIGHBOURHOOD = 9000.0
TILES_KEPT = 900


class TerrainRenderer:
    """Draws islands, shoals and towns from tiles that are painted once and then reused.

    Worker processes do the painting when there are any, starting with what is on screen and then what the ship is
    heading for. Without them it is done here, a little each frame. Until a tile is ready a coarser one stands in.
    """

    def __init__(self, textures, waters, water_plan, tints):
        self.painter = TerrainPainter(textures, waters, tints)
        self.texture_folder = textures.folder
        self.water_plan = water_plan
        self.tints = tints
        self.crew = None
        self.surveyed = None
        self.tiles = SurfaceCache(TILES_KEPT)
        self.coarse = {}
        self.open_sea = set()
        self.world_painted = False
        self.painting_seconds = 0.0
        self.settled = False
        self.stale = set()
        self.jobs = {}
        self.fitted = SurfaceCache(260)
        self.serial = 0
        self.surf = Surf()
        self.camera = None
        self.drift = (0.0, 0.0)

    def survey(self, survey):
        """Repaint whatever has changed since the last survey, showing the old tiles until the new are ready."""
        if self.surveyed is not None and survey.keys() == self.surveyed.keys():
            return
        self.surveyed = survey
        self.world_painted = False
        changed = self.painter.survey(survey)
        if self.crew:
            self.crew.take_survey(survey)
        self.surf.forget()
        self.open_sea.clear()
        for key in [*self.tiles.entries, *self.coarse, *self.jobs]:
            if any(thing.touches(*self.painter.tile_bounds(*key)) for thing in changed):
                self.jobs.pop(key, None)
                self.stale.add(key)

    def trace_coasts(self):
        """Work out where the surf runs before setting out, rather than at the first sight of each island."""
        for island in self.painter.islands.values():
            island.sheltered

    def shore_of(self, polygon):
        """Where the sand of an island begins, which is some way inside the outline that stops a ship."""
        island = self.painter.islands.get(id(polygon))
        return island.coast.shore if island else polygon

    def close(self):
        if self.crew:
            self.crew.close()

    def call_the_crew(self):
        if self.crew is None:
            self.crew = PaintCrew(self.texture_folder, self.water_plan, self.tints, workers_available())
            self.crew.take_survey(self.surveyed)
        for finished in self.crew.collect():
            if finished.edition == self.crew.edition or finished.key not in self.stale:
                self.shelve(finished.key, finished.surface)
        return self.crew.at_work

    def draw(self, screen, camera_x, camera_y, zoom, seconds, last_frame_seconds=0.0):
        """last_frame_seconds is how long the previous frame took to work out, painting included."""
        width, height = screen.get_size()
        helped = self.call_the_crew()
        self.watch_camera(camera_x, camera_y, seconds)
        scale = self.level_for(zoom, math.hypot(width, height))
        span = TILE / scale * zoom
        left, top = camera_x - width / (2 * zoom), camera_y - height / (2 * zoom)
        view = (left, top, left + width / zoom, top + height / zoom)
        corner_x, corner_y = round(left * zoom), round(top * zoom)
        if not helped:
            self.work([key for tile in self.tiles_covering(view, LEVELS[0]) if (key := (LEVELS[0], *tile)) not in self.coarse], math.inf)
        missing, blits = [], []
        for tile_x, tile_y in self.tiles_covering(view, scale):
            key = (scale, tile_x, tile_y)
            x, y = round(tile_x * span), round(tile_y * span)
            size = (round((tile_x + 1) * span) - x, round((tile_y + 1) * span) - y)
            if not self.is_painted(key):
                missing.append(key)
            picture = self.fitted_tile(key, size)
            if picture is not None:
                blits.append((picture, (x - corner_x, y - corner_y)))
        screen.fblits(blits)
        if zoom >= 0.42:
            self.surf.draw(screen, self.painter.islands.values(), self.painter.shoals.values(), view, zoom, seconds)
        self.settled = not missing
        order = self.painting_order(missing, view, scale, camera_x, camera_y)
        if helped:
            self.painting_seconds = 0.0
            self.crew.request(order)
            return
        budget = PAINTING_SECONDS
        if missing:
            budget = max(budget, min(HURRIED_PAINTING_SECONDS, WORKING_FRAME_SECONDS - (last_frame_seconds - self.painting_seconds)))
        started = time.perf_counter()
        self.work(order, started + budget)
        self.painting_seconds = time.perf_counter() - started

    def level_for(self, zoom, diagonal):
        """The level of detail for this zoom, or the next one down when the view is moving too fast to make it out."""
        index = next((index for index, level in enumerate(LEVELS) if level >= zoom * 0.8), len(LEVELS) - 1)
        hurrying = math.hypot(*self.drift) * zoom > diagonal * BLURRED_BY_SPEED
        return LEVELS[index - 1 if hurrying and index > 1 else index]

    def watch_camera(self, x, y, seconds):
        """Keep a smoothed record of how fast the view is moving, ignoring jumps."""
        if self.camera is not None and seconds > self.camera[2]:
            old_x, old_y, before = self.camera
            elapsed = min(0.25, seconds - before)
            speed = ((x - old_x) / elapsed, (y - old_y) / elapsed)
            if math.hypot(*speed) > 12000.0:
                speed = (0.0, 0.0)
            ease = min(1.0, elapsed * 4.0)
            self.drift = tuple(old + (new - old) * ease for old, new in zip(self.drift, speed))
        self.camera = (x, y, seconds)

    def painting_order(self, missing, view, scale, camera_x, camera_y):
        """Stand-ins for what is on screen, then the things themselves, then what the ship is heading for, then the rest."""
        span = TILE / scale
        missing.sort(key=lambda key: math.hypot((key[1] + 0.5) * span - camera_x, (key[2] + 0.5) * span - camera_y))
        order = [*self.stand_ins(missing), *missing]
        width, height = view[2] - view[0], view[3] - view[1]
        for ahead in SECONDS_AHEAD:
            step = [max(-side * WHOLE_SCREENS_AHEAD, min(side * WHOLE_SCREENS_AHEAD, pace * ahead)) for pace, side in zip(self.drift, (width, height))]
            if math.hypot(*step) < span * 0.5:
                break
            coming = self.unpainted((view[0] + step[0], view[1] + step[1], view[2] + step[0], view[3] + step[1]), scale)
            order += [*self.stand_ins(coming), *coming]
        order += self.unpainted(view, scale, 1)
        order += self.stale
        if not self.world_painted and len(order) < 24:
            distant = self.unpainted_world(camera_x, camera_y)
            self.world_painted = not distant
            order += distant
        return list(dict.fromkeys(order))

    def unpainted(self, view, scale, margin=0):
        return [key for tile in self.tiles_covering(view, scale, margin) if not self.is_painted(key := (scale, *tile))]

    def stand_ins(self, keys):
        """Coarser tiles worth painting first, because one of them covers many of the finer ones."""
        coarser = {}
        for level, tile_x, tile_y in keys:
            stand_in = next((other for other in reversed(LEVELS) if other <= level / STAND_IN_STEP), LEVELS[0])
            ratio = round(level / stand_in)
            between = [(other, tile_x // round(level / other), tile_y // round(level / other)) for other in LEVELS if stand_in < other < level]
            key = (stand_in, tile_x // ratio, tile_y // ratio)
            if ratio > 1 and not self.is_painted(key) and not any(self.is_painted(other) for other in between):
                coarser[key] = None
        return list(coarser)

    def unpainted_world(self, camera_x, camera_y):
        """The coarsest level everywhere, and the next one for the waters round about, nearest first."""
        things = [*self.painter.islands.values(), *self.painter.shoals.values()]
        missing = {(LEVELS[0], *tile) for thing in things for tile in self.tiles_covering(thing.bounds, LEVELS[0])} - self.coarse.keys()
        around = (camera_x - NEIGHBOURHOOD, camera_y - NEIGHBOURHOOD, camera_x + NEIGHBOURHOOD, camera_y + NEIGHBOURHOOD)
        missing |= {key for thing in things if thing.touches(*around) for tile in self.tiles_covering(thing.bounds, LEVELS[1])
                    if not self.is_painted(key := (LEVELS[1], *tile))}

        def distance(key):
            span = TILE / key[0]
            return math.hypot((key[1] + 0.5) * span - camera_x, (key[2] + 0.5) * span - camera_y) * (0.5 if key[0] == LEVELS[0] else 1.0)
        return sorted((key for key in missing if distance(key) < NEIGHBOURHOOD * 1.4 or key[0] == LEVELS[0]), key=distance)[:40]

    @staticmethod
    def tiles_covering(view, scale, margin=0):
        span = TILE / scale
        return [
            (tile_x, tile_y)
            for tile_x in range(math.floor(view[0] / span) - margin, math.floor(view[2] / span) + margin + 1)
            for tile_y in range(math.floor(view[1] / span) - margin, math.floor(view[3] / span) + margin + 1)
        ]

    def shelf(self, key):
        return self.coarse if key[0] == LEVELS[0] else self.tiles.entries

    def is_painted(self, key):
        """Open sea needs no painting."""
        if key in self.stale:
            return False
        if key in self.open_sea or key in self.shelf(key):
            return True
        if self.painter.is_open_sea(key):
            self.open_sea.add(key)
            return True
        return False

    def fitted_tile(self, key, size):
        """The tile at the size it takes up on screen, or an enlarged piece of a coarser one, or None for open sea."""
        if key in self.open_sea:
            return None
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
            if level != LEVELS[0] and coarser != LEVELS[0]:
                shelf.move_to_end(source)
            if ratio == 1 and size == (TILE, TILE):
                return painted

            def fit():
                piece = TILE // ratio
                corner = (tile_x % ratio * piece, tile_y % ratio * piece)
                return pygame.transform.smoothscale(painted.subsurface((*corner, piece, piece)), size)
            return self.fitted.get((key, serial, size), fit)
        return None

    def work(self, keys, deadline):
        """Paint the tiles in order here, stopping between brush strokes once time runs out."""
        for key in keys:
            job = self.jobs.get(key)
            if job is None:
                job = self.jobs[key] = self.painter.paint_tile(*key)
            while True:
                if time.perf_counter() > deadline:
                    if len(self.jobs) > 24:
                        self.jobs = {key: self.jobs[key] for key in keys if key in self.jobs}
                    return
                try:
                    next(job)
                except StopIteration as finished:
                    painted = finished.value
                    if painted is not None and pygame.transform.average_color(painted)[3] == 255:
                        painted = painted.convert()
                    self.shelve(key, painted)
                    break

    def shelve(self, key, painted):
        self.jobs.pop(key, None)
        self.stale.discard(key)
        self.serial += 1
        if key[0] == LEVELS[0]:
            self.coarse[key] = (painted, self.serial)
        else:
            self.tiles.put(key, (painted, self.serial))
