import math
import random

import pygame

from .coastline import Contour, fractal_loop

ASH = (70, 62, 60)
CINDER = (42, 36, 38)
BASALT = (30, 26, 29)
RIM = (150, 134, 122)
EMBERS = (226, 96, 36)
SUNLIGHT, SHADE = (255, 228, 190), (14, 10, 18)
GULLIES = 34
LAVA_TONGUES = 5
PLUME_PUFFS = 16
PLUME_SECONDS = 26.0


class Volcano:
    """A cone of ash with a crater in it, painted over whatever the island would have had there."""

    def __init__(self, x, y, radius):
        self.x, self.y, self.radius = x, y, radius
        chance = random.Random(round(x * 3 + y * 7))
        self.slopes, self.shoulder, self.rim, self.crater, self.fire = (
            self.ring(chance, radius * share, wander) for share, wander in ((0.94, 0.34), (0.60, 0.26), (0.25, 0.16), (0.20, 0.18), (0.085, 0.3)))
        self.gullies = [self.run(chance, math.tau * (index + chance.uniform(-0.3, 0.3)) / GULLIES, 0.26, chance.uniform(0.62, 0.92), 0.025) for index in range(GULLIES)]
        self.tongues = [(self.run(chance, math.tau * (index + chance.uniform(-0.3, 0.3)) / LAVA_TONGUES, 0.22, chance.uniform(0.9, 1.25), 0.08), radius * chance.uniform(0.035, 0.07)) for index in range(LAVA_TONGUES)]

    def ring(self, chance, radius, wander):
        ragged = fractal_loop(chance, 9, 3)
        return Contour([(self.x + math.cos(angle) * radius * reach, self.y + math.sin(angle) * radius * reach)
                        for angle, reach in ((math.tau * step / 72, 1.0 + wander * (ragged(step / 72) - 0.5)) for step in range(72))])

    def run(self, chance, angle, start, end, wander):
        """A line downhill, which wanders from side to side as it goes."""
        line = []
        for step in range(12):
            reach = self.radius * (start + (end - start) * step / 11)
            angle += chance.uniform(-wander, wander)
            line.append((self.x + math.cos(angle) * reach, self.y + math.sin(angle) * reach))
        return line

    def touches(self, left, top, right, bottom):
        reach = self.radius * 1.4
        return self.x + reach >= left and self.x - reach <= right and self.y + reach >= top and self.y - reach <= bottom

    def paint(self, painter, surface, ground, left, top, scale):
        """Ground is the mask of the land it stands on, so that no lava runs over the sea."""
        def lay(contour, colour, strength, blur, shift=0.0, less=None):
            mask = painter.mask(contour, left + shift, top + shift, scale, blur)
            if less is not None:
                mask.blit(painter.mask(contour, left + less, top + less, scale, blur), (0, 0), special_flags=pygame.BLEND_RGBA_SUB)
            mask.blit(ground, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            painter.wash(surface, mask, colour, strength)

        radius = self.radius
        slopes = painter.mask(self.slopes, left, top, scale, radius * 0.07)
        slopes.blit(ground, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        painter.texture_layer(surface, "rock", slopes, left, top, scale)
        painter.wash(surface, slopes, ASH, 0.52)
        yield
        self.streak(surface, ground, [(line, radius * 0.016) for line in self.gullies], SHADE, 0.34, left, top, scale)
        self.streak(surface, ground, self.tongues, BASALT, 0.80, left, top, scale)
        yield
        lay(self.shoulder, CINDER, 0.55, radius * 0.08)
        for contour, tilt in ((self.slopes, 0.16), (self.shoulder, 0.13)):
            lay(contour, SUNLIGHT, 0.30, radius * 0.09, radius * tilt, -radius * tilt)
            lay(contour, SHADE, 0.55, radius * 0.09, -radius * tilt, radius * tilt)
        yield
        lay(self.rim, RIM, 0.55, radius * 0.012)
        lay(self.crater, SHADE, 0.93, radius * 0.01)
        lay(self.crater, RIM, 0.32, radius * 0.012, -radius * 0.03, radius * 0.03)
        lay(self.fire, EMBERS, 0.45, radius * 0.045)
        lay(self.fire, EMBERS, 0.85, radius * 0.012)
        for _ in range(2):
            painter.texture_layer(surface, "caustics", painter.mask(self.fire, left, top, scale, radius * 0.012), left, top, scale)

    @staticmethod
    def streak(surface, ground, lines, colour, strength, left, top, scale):
        layer = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        layer.fill((*colour, 0))
        for line, width in lines:
            points = [((x - left) * scale, (y - top) * scale) for x, y in line]
            for step, (start, end) in enumerate(zip(points, points[1:])):
                thickness = max(1, round(width * scale * (1.4 - 0.8 * step / len(line))))
                pygame.draw.line(layer, (*colour, 255), start, end, thickness)
                if thickness > 3:
                    pygame.draw.circle(layer, (*colour, 255), end, thickness / 2)
        layer = pygame.transform.box_blur(layer, max(1, min(24, round(7 * scale))))
        layer.blit(ground, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        layer.fill((*colour, round(255 * strength)), special_flags=pygame.BLEND_RGBA_MIN)
        surface.blit(layer, (0, 0))

    def plume(self, seconds, wind):
        """(x, y, size, how thick it is) for each puff of smoke, going downwind from the crater."""
        for index in range(PLUME_PUFFS):
            age = (seconds / PLUME_SECONDS + index / PLUME_PUFFS) % 1.0
            drift = self.radius * 1.9 * age ** 0.8
            sway = math.sin(index * 2.4 + age * 5.0) * self.radius * 0.10 * age
            yield (self.x + wind[0] * drift - wind[1] * sway, self.y + wind[1] * drift + wind[0] * sway,
                   self.radius * (0.16 + 0.62 * age), math.sin(math.pi * min(1.0, age * 1.12 + 0.06)) ** 0.8)
