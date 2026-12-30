import bisect
import math
import random

from ..geometry import point_in_polygon

SAMPLE_SPACING = 26.0
PORT_CLEAR_RADIUS = 380.0
PORT_TAPER = 520.0


def signed_area(polygon):
    return 0.5 * sum(
        ax * by - bx * ay for (ax, ay), (bx, by) in zip(polygon, polygon[1:] + polygon[:1])
    )


def periodic_noise(rng, cells):
    """Smooth random values in 0..1 around a loop of the given number of cells."""
    values = [rng.random() for _ in range(max(2, cells))]

    def sample(fraction):
        position = (fraction % 1.0) * len(values)
        index = int(position)
        blend = position - index
        blend = blend * blend * (3 - 2 * blend)
        return values[index % len(values)] * (1 - blend) + values[(index + 1) % len(values)] * blend

    return sample


def fractal_loop(rng, cells, octaves=4):
    layers = [(0.55 ** octave, periodic_noise(rng, cells * 2 ** octave)) for octave in range(octaves)]
    total = sum(weight for weight, _ in layers)
    return lambda fraction: sum(weight * layer(fraction) for weight, layer in layers) / total


def unfolded(points, reference):
    """Drop (x, y, offset) points that crossed to the far side of a tight bend.

    Such points end up closer to the reference line than the offset they were given.
    """
    cell = max(40.0, max(point[2] for point in points))
    nearby = {}
    for x, y in reference:
        nearby.setdefault((int(x // cell), int(y // cell)), []).append((x, y))
    kept = []
    for point in points:
        x, y, offset = point[:3]
        column, row = int(x // cell), int(y // cell)
        limit = (offset * 0.8) ** 2
        if not any(
            (x - rx) ** 2 + (y - ry) ** 2 < limit
            for i in (-1, 0, 1) for j in (-1, 0, 1) for rx, ry in nearby.get((column + i, row + j), ())
        ):
            kept.append(point)
    return kept if len(kept) > 2 else points


class Contour:
    """A closed curve that can say quickly whether it passes anywhere near a box."""

    CELL = 160.0

    def __init__(self, points):
        self.points = points
        self.cells = set()
        for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]):
            steps = max(1, math.ceil(math.dist((ax, ay), (bx, by)) / (self.CELL * 0.5)))
            for step in range(steps):
                x, y = ax + (bx - ax) * step / steps, ay + (by - ay) * step / steps
                self.cells.add((int(x // self.CELL), int(y // self.CELL)))

    def passes_near(self, left, top, right, bottom):
        first_x, last_x = int(left // self.CELL) - 1, int(right // self.CELL) + 1
        first_y, last_y = int(top // self.CELL) - 1, int(bottom // self.CELL) + 1
        if (last_x - first_x) * (last_y - first_y) > len(self.cells):
            return any(first_x <= x <= last_x and first_y <= y <= last_y for x, y in self.cells)
        return any((x, y) in self.cells for x in range(first_x, last_x + 1) for y in range(first_y, last_y + 1))

    def encloses(self, point):
        return point_in_polygon(point, self.points)


class Coastline:
    """A natural shore drawn inside an island's collision outline.

    Every point is displaced inland, so a ship is stopped by the shallows and
    never by open water. The displacement fades out beside harbours, which are
    built against the true outline.
    """

    def __init__(self, polygon, seed, harbours):
        self.outline = [(float(x), float(y)) for x, y in polygon]
        if signed_area(self.outline) < 0:
            self.outline.reverse()
        xs = [x for x, _ in self.outline]
        ys = [y for _, y in self.outline]
        self.bounds = (min(xs), min(ys), max(xs), max(ys))
        self.breadth = min(self.bounds[2] - self.bounds[0], self.bounds[3] - self.bounds[1])
        self.rng = random.Random(seed)
        self.harbours = [
            (x, y) for x, y in harbours
            if self.bounds[0] - 600 < x < self.bounds[2] + 600 and self.bounds[1] - 600 < y < self.bounds[3] + 600
        ]
        self.shore, self.fractions = self.trace_shore()
        self.normals = self.inland_normals()

    def trace_shore(self):
        edges = list(zip(self.outline, self.outline[1:] + self.outline[:1]))
        lengths = [math.dist(start, end) for start, end in edges]
        perimeter = max(1.0, sum(lengths))
        depth = min(120.0, self.breadth * 0.11)
        noise = fractal_loop(self.rng, max(5, round(perimeter / 620)))
        starts = [0.0]
        for length in lengths:
            starts.append(starts[-1] + length)
        points, reference = [], []
        travelled = 0.0
        while travelled < perimeter:
            index = min(len(edges) - 1, bisect.bisect_right(starts, travelled) - 1)
            (ax, ay), (bx, by) = edges[index]
            length = max(1e-6, lengths[index])
            along = travelled - starts[index]
            inward = (-(by - ay) / length, (bx - ax) / length)
            x = ax + (bx - ax) * along / length
            y = ay + (by - ay) * along / length
            corner = min(along, length - along)
            rounding = 0.55 * math.exp(-(corner / max(30.0, depth * 0.9)) ** 2)
            offset = depth * (noise(travelled / perimeter) + rounding) * self.wildness(x, y)
            reference.append((x, y))
            points.append((x + inward[0] * offset, y + inward[1] * offset, offset, travelled / perimeter))
            travelled += SAMPLE_SPACING
        kept = unfolded(points, reference)
        return self.soften([(x, y) for x, y, _, _ in kept]), [fraction for *_, fraction in kept]

    @staticmethod
    def soften(points):
        previous = points[-1:] + points[:-1]
        following = points[1:] + points[:1]
        return [
            ((ax + 2 * bx + cx) / 4, (ay + 2 * by + cy) / 4)
            for (ax, ay), (bx, by), (cx, cy) in zip(previous, points, following)
        ]

    def wildness(self, x, y):
        if not self.harbours:
            return 1.0
        nearest = min(math.hypot(x - hx, y - hy) for hx, hy in self.harbours)
        return max(0.0, min(1.0, (nearest - PORT_CLEAR_RADIUS) / PORT_TAPER))

    def inland_normals(self):
        count = len(self.shore)
        reach = max(1, min(5, count // 8))
        normals = []
        for index in range(count):
            ax, ay = self.shore[index - reach]
            bx, by = self.shore[(index + reach) % count]
            length = max(1e-6, math.hypot(bx - ax, by - ay))
            normals.append((-(by - ay) / length, (bx - ax) / length))
        return normals

    def contour(self, distance, variation=0.0, seed=0):
        """The shore moved inland (positive) or seaward (negative) by a varying distance."""
        limit = self.breadth * 0.36
        noise = fractal_loop(random.Random(seed), max(4, len(self.shore) // 14), 3) if variation else None
        points = []
        for (x, y), (nx, ny), fraction in zip(self.shore, self.normals, self.fractions):
            offset = distance + (variation * (noise(fraction) - 0.5) * 2 if noise else 0.0)
            offset = min(limit, offset)
            points.append((x + nx * offset, y + ny * offset, offset))
        kept = unfolded(points, self.shore) if distance > 0 else points
        return [(x, y) for x, y, _ in kept]
