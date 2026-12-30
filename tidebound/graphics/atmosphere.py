import math
import random

import pygame

from .textures import DriftingVeil, SurfaceCache, tile_across

DEPTH_TILE_WORLD_SIZE = 8200.0
CLOUD_TILE_WORLD_SIZE = 5200.0
MIST_TILE_WORLD_SIZE = 3600.0
NIGHTFALL_SECONDS = 5.0
AFTERGLOW = (30, 6, 20)

SKY_LIGHT = (
    (0.0, (120, 138, 194)),
    (4.6, (122, 138, 192)),
    (6.0, (236, 184, 170)),
    (7.6, (255, 244, 226)),
    (12.0, (255, 255, 252)),
    (16.4, (255, 246, 226)),
    (18.4, (250, 180, 158)),
    (19.8, (158, 132, 180)),
    (21.0, (124, 140, 196)),
    (24.0, (120, 138, 194)),
)
WEATHER_LIGHT = {"Clear": 1.0, "Cloudy": 0.95, "Rain": 0.86, "Squall": 0.80, "Storm": 0.72, "Fog": 0.92}
CLOUD_COVER = {"Clear": 0.35, "Cloudy": 0.9, "Rain": 1.0, "Squall": 1.0, "Storm": 1.0, "Fog": 0.3}


def light_at(hour):
    hour %= 24.0
    for (start, low), (end, high) in zip(SKY_LIGHT, SKY_LIGHT[1:]):
        if hour <= end:
            blend = (hour - start) / (end - start)
            return tuple(a + (b - a) * blend for a, b in zip(low, high))
    return SKY_LIGHT[-1][1]


class Atmosphere:
    """Daylight, cloud shadow and lamps, laid over the finished scene."""

    def __init__(self, textures):
        self.textures = textures
        self.light = None
        self.cloudiness = 0.4
        self.glows = SurfaceCache(40)
        self.shade = DriftingVeil(10, 0.25)
        self.mist = DriftingVeil(8, 0.12)
        self.lamps = []

    @property
    def darkness(self):
        """0 in full daylight, 1 at night."""
        if self.light is None:
            return 0.0
        return max(0.0, min(1.0, (214 - sum(self.light) / 3) / 62))

    def advance(self, hour, weather, real_seconds, daylight_cycle=True):
        """Ease towards the light for this hour, so fast sailing does not strobe."""
        target = light_at(hour if daylight_cycle else 12.0)
        dimming = WEATHER_LIGHT.get(weather, 1.0)
        target = tuple(channel * dimming for channel in target)
        if self.light is None:
            self.light = target
            return
        ease = 1.0 - math.exp(-real_seconds / NIGHTFALL_SECONDS)
        self.cloudiness += (CLOUD_COVER.get(weather, 0.5) - self.cloudiness) * ease
        self.light = tuple(now + (then - now) * ease for now, then in zip(self.light, target))

    def add_lamp(self, position, radius, colour=(255, 186, 92)):
        self.lamps.append((position, radius, colour))

    def apply(self, screen, camera_x, camera_y, zoom, seconds):
        self.shade.draw(screen, camera_x, camera_y, zoom, seconds, lambda *region: self.paint_shade(seconds, *region),
                        pygame.BLEND_RGB_MULT)
        self.draw_afterglow(screen)
        self.light_lamps(screen, seconds)

    def paint_shade(self, seconds, x, y, width, height, grid):
        shade = self.textures.crop("depths", x, y, width, height, DEPTH_TILE_WORLD_SIZE, grid)
        shade.fill(tuple(max(0, min(255, round(channel))) for channel in self.light), special_flags=pygame.BLEND_RGB_MULT)
        clouds = self.textures.crop("cloud_shadows", x + seconds * 34, y + seconds * 17, width, height, CLOUD_TILE_WORLD_SIZE, grid)
        clouds.set_alpha(round(255 * self.cloudiness))
        shade.blit(clouds, (0, 0))
        return shade

    def draw_afterglow(self, screen):
        """Multiplying a blue sea by a red sky gives mud, so the low sun is also added on top."""
        warmth = max(0.0, min(1.0, (self.light[0] - self.light[2] - 30) / 70))
        if warmth > 0.0:
            screen.fill(tuple(round(channel * warmth) for channel in AFTERGLOW), special_flags=pygame.BLEND_RGB_ADD)

    def light_lamps(self, screen, seconds):
        darkness = self.darkness
        if darkness > 0.12:
            for index, ((x, y), radius, colour) in enumerate(self.lamps):
                flicker = 0.9 + 0.1 * math.sin(seconds * 7 + index * 2.4)
                glow = self.glow(round(radius), colour, round(darkness * flicker * 8))
                screen.blit(glow, (x - glow.get_width() // 2, y - glow.get_height() // 2), special_flags=pygame.BLEND_RGB_ADD)
        self.lamps.clear()

    def glow(self, radius, colour, strength):
        radius = max(2, min(220, radius))

        def build():
            small = pygame.Surface((64, 64))
            for ring in range(31, 0, -1):
                fade = (1 - ring / 32) ** 2.4 * strength / 8
                pygame.draw.circle(small, tuple(round(channel * fade) for channel in colour), (32, 32), ring)
            return pygame.transform.smoothscale(small, (radius * 2, radius * 2))
        return self.glows.get((radius, colour, strength), build)

    def draw_mist(self, screen, camera_x, camera_y, zoom, seconds, thickness):
        def paint(x, y, width, height, grid):
            veil = self.textures.crop("mist", x + seconds * 20, y - seconds * 9, width, height, MIST_TILE_WORLD_SIZE, grid)
            veil.fill((255, 255, 255, round(255 * thickness)), special_flags=pygame.BLEND_RGBA_MULT)
            return veil
        self.mist.draw(screen, camera_x, camera_y, zoom, seconds, paint)

    def draw_rain(self, screen, seconds, strength, wind_angle):
        slant = round(-6 * math.cos(math.radians(wind_angle)))
        for layer, (speed, alpha) in enumerate(((900, 120), (640, 70))):
            tile = self.glows.get(("rain", slant, layer, round(strength * 10)), lambda: self.build_rain(slant, layer, alpha, strength))
            fall = seconds * speed
            tile_across(screen, tile, -fall * slant / 34 + layer * 90, -fall)

    @staticmethod
    def build_rain(slant, layer, alpha, strength):
        """A tile of streaks. Streaks that leave one edge re-enter at the other."""
        size = 320
        tile = pygame.Surface((size, size), pygame.SRCALPHA)
        chance = random.Random(layer)
        for _ in range(round(70 * strength)):
            x, y = chance.randrange(size), chance.randrange(size)
            length = chance.uniform(0.6, 1.0)
            for wrap_x in (-size, 0, size):
                for wrap_y in (-size, 0, size):
                    start = (x + wrap_x, y + wrap_y)
                    end = (start[0] + slant * length, start[1] + 34 * length)
                    pygame.draw.line(tile, (196, 214, 222, alpha), start, end)
        return tile
