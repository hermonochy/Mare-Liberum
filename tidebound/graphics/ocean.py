import math

import pygame

from .textures import DriftingVeil, tile_across

TILE_WORLD_SIZE = 1024.0
SMALLEST_TILE = 720.0
BRIGHTNESS = 1.42
STORM_GREY = (44, 62, 68)
ZOOM_STEP = 2.0 ** (1 / 3)
BAND = 64


def brighten(surface):
    """The waves average half brightness, so they and the colour that multiplies them are both lifted by this much."""
    gain = round(255 * (BRIGHTNESS - 1.0))
    extra = surface.copy()
    extra.fill((gain, gain, gain), special_flags=pygame.BLEND_RGB_MULT)
    surface.blit(extra, (0, 0), special_flags=pygame.BLEND_RGB_ADD)
    return surface


class WaveSheets:
    """The wave textures scaled to one zoom level."""

    LAYERS = ("swell", "crests")

    def __init__(self, textures, zoom):
        self.textures = textures
        self.zoom = zoom
        self.world_size = TILE_WORLD_SIZE * 2.0 ** math.ceil(math.log2(SMALLEST_TILE / (TILE_WORLD_SIZE * zoom)))
        self.size = round(self.world_size * zoom)
        self.scale = self.size / self.world_size
        self.surfaces = {}

    @property
    def ready(self):
        return len(self.surfaces) == len(self.LAYERS)

    def prepare_layer(self):
        layer = self.LAYERS[len(self.surfaces)]
        self.surfaces[layer] = self.textures.variants.get((layer, self.size), getattr(self, layer))

    def swell(self):
        return brighten(pygame.transform.smoothscale(self.textures.image("water"), (self.size, self.size)))

    def crests(self):
        return pygame.transform.smoothscale(self.textures.image("crests"), (self.size, self.size))


class OceanRenderer:
    """A swell in the colour of the water below, crossed by smaller waves that catch the light.

    Each layer slides on its own every frame. While the zoom is changing they are drawn at the nearest of a few
    fixed zooms and stretched to fit, and a set for the exact zoom is prepared once it settles.
    """

    def __init__(self, textures, waters):
        self.textures = textures
        self.waters = waters
        self.roughness = None
        self.drifts = {layer: [0.0, 0.0] for layer in WaveSheets.LAYERS}
        self.sheets = self.preparing = None
        self.zoom = None
        self.canvas = self.reach = None
        self.colour = DriftingVeil(16, margin_cells=10)
        self.storminess = 0

    def advance(self, elapsed, wind_angle, roughness):
        if self.roughness is None:
            self.roughness = roughness
        self.roughness += (roughness - self.roughness) * min(1.0, elapsed * 0.4)
        wind = math.radians(wind_angle)
        pace = (9.0 + self.roughness * 26.0) * elapsed
        along, across = math.cos(wind) * pace, math.sin(wind) * pace
        for layer, east, south in (("swell", along, across), ("crests", along * 0.4 - across * 0.62, across * 0.4 + along * 0.62)):
            drift = self.drifts[layer]
            drift[0] += east
            drift[1] += south

    def draw(self, screen, camera_x, camera_y, zoom):
        zooming, self.zoom = self.zoom not in (None, zoom), zoom
        self.choose_sheets(zoom, zooming)
        stretch = zoom / self.sheets.zoom
        target = screen if stretch == 1.0 else self.stretching_canvas(screen, stretch)
        width, height = target.get_size()
        scale = self.sheets.scale
        (swell_x, swell_y), (crests_x, crests_y) = (
            ((camera_x - east) * scale - width / 2, (camera_y - south) * scale - height / 2) for east, south in self.drifts.values()
        )
        colour, (colour_x, colour_y) = self.colour_of_the_deep(screen, camera_x, camera_y)
        colour_x, colour_y = colour_x + (width - self.reach[0]) // 2, colour_y + (height - self.reach[1]) // 2
        for top in range(0, height, BAND):
            band = target.subsurface((0, top, width, min(BAND, height - top)))
            tile_across(band, self.sheets.surfaces["swell"], swell_x, swell_y + top)
            band.blit(colour, (colour_x, colour_y - top), special_flags=pygame.BLEND_RGB_MULT)
            tile_across(band, self.sheets.surfaces["crests"], crests_x, crests_y + top)
        if target is not screen:
            pygame.transform.scale(target, screen.get_size(), screen)

    def choose_sheets(self, zoom, zooming):
        if self.sheets is None:
            self.sheets = self.finished_sheets(zoom)
        elif self.sheets.zoom == zoom:
            self.preparing = None
        elif zooming:
            self.preparing = None
            step = ZOOM_STEP ** round(math.log(zoom, ZOOM_STEP))
            if self.sheets.zoom != step:
                self.sheets = self.finished_sheets(step)
        else:
            if self.preparing is None or self.preparing.zoom != zoom:
                self.preparing = WaveSheets(self.textures, zoom)
            self.preparing.prepare_layer()
            if self.preparing.ready:
                self.sheets, self.preparing = self.preparing, None

    def finished_sheets(self, zoom):
        sheets = WaveSheets(self.textures, zoom)
        while not sheets.ready:
            sheets.prepare_layer()
        return sheets

    def stretching_canvas(self, screen, stretch):
        size = [math.ceil(side / stretch) for side in screen.get_size()]
        if self.canvas is None or any(side < needed for side, needed in zip(self.canvas.get_size(), size)):
            self.canvas = pygame.Surface([round(side * ZOOM_STEP) for side in size]).convert()
        return self.canvas.subsurface((0, 0, *size))

    def colour_of_the_deep(self, screen, camera_x, camera_y):
        """The water's colour, painted wide enough to stay useful while the zoom moves from one step to the next."""
        storm = max(0.0, min(1.0, self.roughness)) ** 1.5 * 0.55
        if round(storm * 60) != self.storminess:
            self.storminess = round(storm * 60)
            self.colour.spoil()

        def paint(x, y, width, height, grid):
            veil = pygame.Surface(grid)
            veil.fill(STORM_GREY)
            colour = self.waters.region(x, y, width, height, grid)
            colour.set_alpha(round(255 * (1.0 - storm)))
            veil.blit(colour, (0, 0))
            return brighten(veil)
        self.reach = [math.ceil(side * ZOOM_STEP ** 0.5) + 2 for side in screen.get_size()]
        return self.colour.prepare(self.reach, camera_x, camera_y, self.sheets.zoom, 0.0, paint)
