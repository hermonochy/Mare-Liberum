import math

import pygame

from .textures import tile_across

TILE_WORLD_SIZE = 1024.0
SMALLEST_TILE = 720.0
TILE_STEP = 16
STRIPS = 5
CROSS_SWELL_ALPHA = 118


class SeaTile:
    """One repeating square of sea, blended from its layers a strip at a time."""

    def __init__(self, size, world_size, swell, spare=None):
        self.surface = spare if spare is not None and spare.get_width() == size else pygame.Surface((size, size))
        self.size = size
        self.world_size = world_size
        self.swell = swell
        self.layers = []
        self.strips = 0

    def paint_strip(self):
        height = -(-self.size // STRIPS)
        self.surface.set_clip((0, self.strips * height, self.size, height))
        for layer, offset_x, offset_y in self.layers:
            tile_across(self.surface, layer, offset_x, offset_y)
        self.surface.set_clip(None)
        self.strips += 1

    @property
    def finished(self):
        return self.strips == STRIPS


class OceanRenderer:
    """Two crossing layers of waves, with sunlight glinting off the chop.

    The layers are blended into a single repeating tile, a little each frame, so that the whole sea
    costs one opaque blit. While the zoom is changing the last tile is stretched to fit.
    """

    def __init__(self, textures, sea_colour):
        self.textures = textures
        self.sea_colour = tuple(sea_colour)
        self.roughness = None
        self.swell = [0.0, 0.0]
        self.cross_swell = [0.0, 0.0]
        self.shown = self.painting = self.spare = None
        self.zoom = None
        self.stretched = None
        self.pending = []

    def advance(self, elapsed, wind_angle, roughness):
        if self.roughness is None:
            self.roughness = roughness
        self.roughness += (roughness - self.roughness) * min(1.0, elapsed * 0.4)
        wind = math.radians(wind_angle)
        pace = (9.0 + self.roughness * 26.0) * elapsed
        self.swell[0] += math.cos(wind) * pace
        self.swell[1] += math.sin(wind) * pace
        self.cross_swell[0] -= math.sin(wind) * pace * 0.62
        self.cross_swell[1] += math.cos(wind) * pace * 0.62

    def draw(self, screen, camera_x, camera_y, zoom):
        zooming, self.zoom = self.zoom not in (None, zoom), zoom
        world_size = TILE_WORLD_SIZE * 2.0 ** math.ceil(math.log2(SMALLEST_TILE / (TILE_WORLD_SIZE * zoom)))
        size = round(world_size * zoom / TILE_STEP) * TILE_STEP
        if self.shown is None:
            self.begin_tile(size, world_size)
            while not self.painting.finished:
                self.paint()
        elif not zooming:
            if self.painting is None or self.painting.size != size:
                self.begin_tile(size, world_size)
            self.paint()
        if self.painting is not None and self.painting.finished:
            self.spare = self.shown.surface if self.shown else None
            self.shown, self.painting, self.stretched = self.painting, None, None

        tile, pixels = self.shown, self.shown.size
        surface = tile.surface
        if abs(tile.world_size * zoom - tile.size) > TILE_STEP:
            pixels = round(tile.world_size * zoom)
            if self.stretched is None or self.stretched.get_width() != pixels:
                self.stretched = pygame.transform.scale(tile.surface, (pixels, pixels))
            surface = self.stretched
        scale = pixels / tile.world_size
        drift = [now - then for now, then in zip(self.swell, tile.swell)]
        tile_across(screen, surface, (camera_x - drift[0]) * scale - screen.get_width() / 2,
                    (camera_y - drift[1]) * scale - screen.get_height() / 2)

    def begin_tile(self, size, world_size):
        scale, tint = size / world_size, self.water_tint(self.roughness)
        swell, cross_swell = tuple(self.swell), tuple(self.cross_swell)
        self.painting = SeaTile(size, world_size, swell, self.spare)
        self.spare = None
        self.pending = [
            (lambda: self.water(size // 2, tint, False), swell),
            (lambda: self.water(size, tint, True), cross_swell),
            (lambda: self.textures.scaled("glints", size // 2), (swell[0] * 1.7, swell[1] * 1.2)),
        ]
        self.pending = [(layer, -drift_x * scale, -drift_y * scale) for layer, (drift_x, drift_y) in self.pending]
        if self.shown is not None and self.shown.size == size:
            while self.pending:
                self.prepare_layer()

    def prepare_layer(self):
        layer, offset_x, offset_y = self.pending.pop(0)
        self.painting.layers.append((layer(), offset_x, offset_y))

    def paint(self):
        if self.pending:
            self.prepare_layer()
        else:
            self.painting.paint_strip()

    def water_tint(self, roughness):
        step = round(max(0.0, min(1.0, roughness)) * 12) / 12
        storm = (34, 74, 86)
        return tuple(round(sea + (grey - sea) * step * 0.7) for sea, grey in zip(self.sea_colour, storm))

    def water(self, size, tint, crossing):
        def build():
            tile = self.textures.scaled("water", size).copy()
            tile.fill(tuple(min(255, round(value * 2.3)) for value in tint), special_flags=pygame.BLEND_RGB_MULT)
            if crossing:
                tile = pygame.transform.flip(tile, True, False).convert_alpha()
                tile.fill((255, 255, 255, CROSS_SWELL_ALPHA), special_flags=pygame.BLEND_RGBA_MULT)
            return tile
        return self.textures.variants.get(("water", size, tint, crossing), build)
