import pygame

from .atmosphere import Atmosphere
from .ocean import OceanRenderer
from .terrain import TerrainRenderer
from .textures import SurfaceCache
from .waters import Waters
from .wakes import WakeRenderer


class Scene:
    """The renderers and painted surfaces for one world. Rebuilt whenever a world is opened."""

    def __init__(self, textures, sea_colour, world_size, land, tints):
        self.textures = textures
        water_plan = (sea_colour, *world_size, land)
        waters = Waters(textures, *water_plan)
        self.ocean = OceanRenderer(textures, waters)
        self.terrain = TerrainRenderer(textures, waters, water_plan, tints)
        self.atmosphere = Atmosphere(textures)
        self.wakes = WakeRenderer(textures)
        self.pictures = SurfaceCache(260, megabytes=50)
        self.smoke = SurfaceCache(160)
        self.towns = {}
        self.backdrop = self.backdrop_key = None
        self.mini_map, self.mini_map_key = None, None
        self.chart = self.chart_key = None
        self.labels = []

    def close(self):
        self.terrain.close()

    def chart_surface(self, view_key, paint):
        """The painted chart for this view. Only the latest is worth keeping."""
        if self.chart_key != view_key:
            self.chart, self.chart_key = paint(), view_key
        return self.chart

    def smoke_puff(self, variant, size, strength):
        def build():
            puff = pygame.transform.smoothscale(self.textures.image(f"smoke_{variant}"), (size, size))
            puff.fill((255, 255, 255, round(235 * strength / 8)), special_flags=pygame.BLEND_RGBA_MULT)
            return puff
        return self.smoke.get((variant, size, strength), build)
