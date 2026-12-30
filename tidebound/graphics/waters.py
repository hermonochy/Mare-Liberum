import math

import pygame

CELL = 128.0
COARSENESS = 4
BORDER = 40
CONTINENTAL_BREADTH = 5200.0

ABYSS = (4, 17, 34)
WEED_GREEN = (20, 66, 62)
CLEAR_BANK = (30, 122, 130)
SILT = (72, 92, 72)
DEEP_SHALLOW = (34, 132, 142)
BRIGHT_SHALLOW = (92, 196, 184)


def blend(first, second, amount):
    return tuple(round(low + (high - low) * amount) for low, high in zip(first, second))


class Waters:
    """The colour of the sea everywhere: dark over deep water, and green, clear or silty nearer the land."""

    def __init__(self, textures, sea_colour, world_width, world_height, land):
        self.textures = textures
        self.step = CELL * COARSENESS
        self.size = tuple(math.ceil(side / self.step) + BORDER * 2 // COARSENESS for side in (world_width, world_height))
        self.origin = -BORDER * CELL
        mainland = [polygon for polygon in land if self.breadth(polygon) > CONTINENTAL_BREADTH]

        chart = pygame.Surface(self.size)
        chart.fill(blend(sea_colour, ABYSS, 0.56))
        self.lay(chart, blend(sea_colour, ABYSS, 0.30), 0.9, self.patches(0.13, 26000.0))
        self.lay(chart, WEED_GREEN, 0.62, self.patches(0.57, 17000.0))
        self.lay(chart, blend(sea_colour, ABYSS, 0.12), 0.95, self.nearness(land, 1500.0, 2600.0))
        self.lay(chart, WEED_GREEN, 0.7, self.nearness(land, 900.0, 2000.0), self.patches(0.31, 11000.0))
        self.lay(chart, CLEAR_BANK, 0.75, self.nearness(land, 900.0, 1500.0), self.patches(0.83, 13000.0))
        self.lay(chart, SILT, 0.62, self.nearness(mainland, 700.0, 1700.0), self.patches(0.05, 9000.0))
        self.chart = pygame.transform.smoothscale(chart, [side * COARSENESS for side in self.size])

    @staticmethod
    def breadth(polygon):
        xs, ys = [x for x, _ in polygon], [y for _, y in polygon]
        return min(max(xs) - min(xs), max(ys) - min(ys))

    def nearness(self, land, reach, softness):
        """White, with alpha rising towards the land."""
        mask = pygame.Surface(self.size, pygame.SRCALPHA)
        mask.fill((255, 255, 255, 0))
        for polygon in land:
            points = [((x - self.origin) / self.step, (y - self.origin) / self.step) for x, y in polygon]
            pygame.draw.polygon(mask, (255, 255, 255, 255), points)
            pygame.draw.lines(mask, (255, 255, 255, 255), True, points, max(1, round(reach * 2 / self.step)))
        return pygame.transform.gaussian_blur(mask, max(1, round(softness / self.step)))

    def patches(self, phase, world_size):
        """White, with alpha in drifting shapes about a third of world_size across."""
        width, height = (side * self.step for side in self.size)
        return self.textures.crop("currents", phase * world_size, phase * world_size * 1.7, width, height, world_size, self.size)

    @staticmethod
    def lay(chart, colour, strength, mask, limit=None):
        layer = mask.copy()
        if limit is not None:
            layer.blit(limit, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        layer.fill((*colour, round(255 * strength)), special_flags=pygame.BLEND_RGBA_MULT)
        chart.blit(layer, (0, 0))

    def shallows_beside(self, x, y):
        """The colours of the sea over a sandy bottom here, a little way out and close to the beach."""
        place = [max(0, min(limit - 1, round((side - self.origin) / CELL))) for side, limit in zip((x, y), self.chart.get_size())]
        local = self.chart.get_at(place)[:3]
        return (blend(DEEP_SHALLOW, [min(255, side * 1.25) for side in local], 0.75),
                blend(BRIGHT_SHALLOW, [min(255, side * 1.85) for side in local], 0.75))

    def region(self, x, y, width, height, grid):
        """The chart for this part of the world, enlarged to the size of grid."""
        spans, sizes, offsets = [], [], []
        for start, extent, pixels, limit in zip((x, y), (width, height), grid, self.chart.get_size()):
            cells = math.ceil(extent / CELL) + 2
            place = max(0.0, min(limit - cells, (start - self.origin) / CELL))
            texel = pixels / (extent / CELL)
            spans.append((int(place), cells))
            sizes.append(max(pixels, round(cells * texel)))
            offsets.append(min(sizes[-1] - pixels, round((place - int(place)) * texel)))
        area = self.chart.subsurface((spans[0][0], spans[1][0], spans[0][1], spans[1][1]))
        return pygame.transform.smoothscale(area, sizes).subsurface((*offsets, *grid)).copy()
