import math

import pygame


class Canvas:
    """A surface addressed in design units but drawn several times larger, so curves stay smooth."""

    def __init__(self, width, height, scale, margin=0):
        self.scale = scale
        self.margin = margin
        self.surface = pygame.Surface(
            (round((width + margin * 2) * scale), round((height + margin * 2) * scale)), pygame.SRCALPHA
        )

    def point(self, point):
        return (point[0] + self.margin) * self.scale, (point[1] + self.margin) * self.scale

    def thickness(self, width):
        return max(1, round(width * self.scale))

    def polygon(self, colour, points, target=None):
        pygame.draw.polygon(target or self.surface, colour, [self.point(point) for point in points])

    def outline(self, colour, points, width=1.0, closed=True, target=None):
        placed = [self.point(point) for point in points]
        thickness = self.thickness(width)
        pygame.draw.lines(target or self.surface, colour, closed, placed, thickness)
        if thickness > 3:
            for point in placed:
                pygame.draw.circle(target or self.surface, colour, point, thickness // 2)

    def line(self, colour, start, end, width=1.0, target=None):
        pygame.draw.line(target or self.surface, colour, self.point(start), self.point(end), self.thickness(width))

    def circle(self, colour, centre, radius, width=0.0, target=None):
        pygame.draw.circle(target or self.surface, colour, self.point(centre), max(1, radius * self.scale),
                           self.thickness(width) if width else 0)

    def rect(self, colour, rect, corner=0.0, width=0.0, target=None):
        x, y = self.point(rect[:2])
        placed = pygame.Rect(round(x), round(y), max(1, round(rect[2] * self.scale)), max(1, round(rect[3] * self.scale)))
        pygame.draw.rect(target or self.surface, colour, placed, self.thickness(width) if width else 0,
                         border_radius=round(corner * self.scale))

    def ellipse(self, colour, centre, radii, target=None):
        x, y = self.point(centre)
        width, height = radii[0] * self.scale, radii[1] * self.scale
        pygame.draw.ellipse(target or self.surface, colour, (x - width, y - height, max(1, width * 2), max(1, height * 2)))

    def layer(self):
        return pygame.Surface(self.surface.get_size(), pygame.SRCALPHA)

    def composite(self, layer):
        self.surface.blit(layer, (0, 0))


def blend(first, second, amount):
    amount = max(0.0, min(1.0, amount))
    return tuple(round(a + (b - a) * amount) for a, b in zip(first, second))


def shade(colour, factor):
    return tuple(max(0, min(255, round(channel * factor))) for channel in colour)


def catmull_rom(before, start, end, after, t):
    return tuple(
        0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3)
        for a, b, c, d in zip(before, start, end, after)
    )


def smooth_loop(points, steps=5):
    """A closed curve through the points."""
    count = len(points)
    return [
        catmull_rom(*(points[(index + offset) % count] for offset in (-1, 0, 1, 2)), step / steps)
        for index in range(count) for step in range(steps)
    ]


def smooth_path(points, steps=5):
    """An open curve through the points."""
    padded = [points[0], *points, points[-1]]
    curve = [
        catmull_rom(*padded[index:index + 4], step / steps)
        for index in range(len(points) - 1) for step in range(steps)
    ]
    return [*curve, points[-1]]


def bow_curve(start, end, sag, steps=12):
    """Points along an arc from start to end that sags by the given (x, y) offset at its middle."""
    return [
        (start[0] + (end[0] - start[0]) * t + sag[0] * math.sin(math.pi * t),
         start[1] + (end[1] - start[1]) * t + sag[1] * math.sin(math.pi * t))
        for t in (step / steps for step in range(steps + 1))
    ]
