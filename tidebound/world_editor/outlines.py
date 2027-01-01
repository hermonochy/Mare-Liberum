"""Shaping coastlines. An outline is a list of points, and every function gives back a new one."""
import math
import random

from ..geometry import nearest_polygon_edge, point_in_polygon

FEWEST_POINTS = 3
MOST_POINTS = 160


def rounded(outline):
    return [[round(float(x), 1), round(float(y), 1)] for x, y in outline]


def bounds(outline):
    xs, ys = [point[0] for point in outline], [point[1] for point in outline]
    return min(xs), min(ys), max(xs), max(ys)


def middle(outline):
    """A point well inside the outline, however crooked it is."""
    left, top, right, bottom = bounds(outline)
    average = (sum(x for x, _ in outline) / len(outline), sum(y for _, y in outline) / len(outline))
    spots = [average] + [(left + (right - left) * column / 12, top + (bottom - top) * row / 12) for column in range(1, 12) for row in range(1, 12)]
    inside = [spot for spot in spots if point_in_polygon(spot, outline)]
    if inside[:1] == [average] and nearest_polygon_edge(*average, outline)[1] > min(right - left, bottom - top) * 0.15:
        return average
    return max(inside, key=lambda spot: nearest_polygon_edge(*spot, outline)[1], default=average)


def moved(outline, dx, dy):
    return [(x + dx, y + dy) for x, y in outline]


def stretched(outline, across, down, centre=None):
    cx, cy = centre or middle(outline)
    return [(cx + (x - cx) * across, cy + (y - cy) * down) for x, y in outline]


def scaled(outline, factor, centre=None):
    return stretched(outline, factor, factor, centre)


def pulled(outline, index, dx, dy, neighbours=0):
    """One point moved, with so many of the points on either side of it drawn along, less and less."""
    count = len(outline)
    points = list(outline)
    for step in range(-neighbours, neighbours + 1):
        place = (index + step) % count
        share = 0.5 + 0.5 * math.cos(math.pi * abs(step) / (neighbours + 1))
        points[place] = outline[place][0] + dx * share, outline[place][1] + dy * share
    return points


def redrawn(outline, path):
    """The stretch of coast between the two ends of a path changed for the path itself, whichever way round changes the island least."""
    if len(path) < 2:
        return None
    first, start, _ = side_nearest(outline, *path[0])
    last, end, _ = side_nearest(outline, *path[-1])
    left, top, right, bottom = bounds(outline)
    drawn = [start, *simplified(path[1:-1], max(right - left, bottom - top) * 0.008), end]
    count = len(outline)
    onwards = [outline[(last + 1 + step) % count] for step in range((first - last) % count)]
    backwards = [outline[(last - step) % count] for step in range((last - first) % count)]
    if first == last:
        ahead = math.dist(outline[first], end) > math.dist(outline[first], start)
        everything = [outline[(first + 1 + step) % count] for step in range(count)]
        onwards, backwards = (everything, []) if ahead else ([], everything[::-1])
    made = [drawn + rest for rest in (onwards, backwards) if len(drawn) + len(rest) >= FEWEST_POINTS]
    made = [coast for coast in made if is_simple(coast)]
    return min(made, key=lambda coast: abs(area(coast) - area(outline)), default=None)


def area(outline):
    return abs(sum(ax * by - bx * ay for (ax, ay), (bx, by) in zip(outline, [*outline[1:], outline[0]]))) / 2


def rotated(outline, degrees, centre=None):
    cx, cy = centre or middle(outline)
    cosine, sine = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return [(cx + (x - cx) * cosine - (y - cy) * sine, cy + (x - cx) * sine + (y - cy) * cosine) for x, y in outline]


def smoothed(outline):
    """Every point drawn halfway towards its neighbours."""
    count = len(outline)
    return [((outline[index - 1][0] + 2 * x + outline[(index + 1) % count][0]) / 4, (outline[index - 1][1] + 2 * y + outline[(index + 1) % count][1]) / 4)
            for index, (x, y) in enumerate(outline)]


def roughened(outline, seed=0, amount=0.16):
    """A point added in the middle of every long side, pushed in or out to make bays and headlands."""
    rng = random.Random(seed)
    if len(outline) * 2 > MOST_POINTS:
        return list(outline)
    points = []
    for index, (ax, ay) in enumerate(outline):
        bx, by = outline[(index + 1) % len(outline)]
        push = rng.uniform(-amount, amount)
        points += [(ax, ay), ((ax + bx) / 2 - (by - ay) * push, (ay + by) / 2 + (bx - ax) * push)]
    return points if is_simple(points) else list(outline)


def simplified(path, tolerance):
    """The fewest points that keep to a path drawn by hand."""
    if len(path) < 3:
        return list(path)
    (ax, ay), (bx, by) = path[0], path[-1]
    length = math.hypot(bx - ax, by - ay)

    def off_the_line(point):
        if length < 1e-9:
            return math.hypot(point[0] - ax, point[1] - ay)
        return abs((bx - ax) * (ay - point[1]) - (ax - point[0]) * (by - ay)) / length
    furthest = max(range(1, len(path) - 1), key=lambda index: off_the_line(path[index]))
    if off_the_line(path[furthest]) <= tolerance:
        return [path[0], path[-1]]
    return simplified(path[:furthest + 1], tolerance)[:-1] + simplified(path[furthest:], tolerance)


def drawn_by_hand(path):
    """A closed coast from wherever the mouse went, or None if it went nowhere."""
    if len(path) < FEWEST_POINTS:
        return None
    left, top, right, bottom = bounds(path)
    size = max(right - left, bottom - top)
    if size < 30.0:
        return None
    half = len(path) // 2
    tolerance = size * 0.012
    outline = simplified(path[:half + 1], tolerance)[:-1] + simplified(path[half:], tolerance)
    if math.dist(outline[0], outline[-1]) < size * 0.04:
        outline.pop()
    return outline if len(outline) >= FEWEST_POINTS and is_simple(outline) else None


def random_coast(cx, cy, rx, ry, seed=None, points=18):
    rng = random.Random(seed)
    waves = [(frequency, rng.uniform(0.0, math.tau), rng.uniform(0.3, 1.0) * strength) for frequency, strength in ((2, 0.16), (3, 0.13), (5, 0.08), (7, 0.05))]
    outline = []
    for step in range(points):
        angle = math.tau * step / points
        reach = 1.0 + sum(strength * math.sin(angle * frequency + phase) for frequency, phase, strength in waves) + rng.uniform(-0.05, 0.05)
        outline.append((cx + math.cos(angle) * rx * reach, cy + math.sin(angle) * ry * reach))
    return outline


def side_nearest(outline, x, y):
    """(index of the side, the nearest point on it, how far away that is). Side 0 runs from point 0 to point 1."""
    best = None
    for index, (ax, ay) in enumerate(outline):
        bx, by = outline[(index + 1) % len(outline)]
        length = (bx - ax) ** 2 + (by - ay) ** 2
        along = max(0.0, min(1.0, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / length)) if length else 0.0
        point = (ax + (bx - ax) * along, ay + (by - ay) * along)
        distance = math.dist(point, (x, y))
        if best is None or distance < best[2]:
            best = index, point, distance
    return best


def seaward(outline, x, y):
    """The bearing straight out to sea from a place on the shore, going by the lie of the coast on both sides of it."""
    reach = max(40.0, 0.08 * max(bounds(outline)[2] - bounds(outline)[0], bounds(outline)[3] - bounds(outline)[1]))
    clockwise = sum(ax * by - bx * ay for (ax, ay), (bx, by) in zip(outline, [*outline[1:], outline[0]])) > 0
    out_x = out_y = 0.0
    for (ax, ay), (bx, by) in zip(outline, [*outline[1:], outline[0]]):
        length = math.hypot(bx - ax, by - ay)
        away = nearest_polygon_edge(x, y, [(ax, ay), (bx, by)])[1]
        if length and away < reach:
            weight = min(length, reach) * (1.0 - away / reach) ** 2 / length
            out_x += (by - ay) * weight
            out_y -= (bx - ax) * weight
    return math.degrees(math.atan2(out_y, out_x) if clockwise else math.atan2(-out_y, -out_x)) % 360.0


def sides_cross(a, b, c, d):
    def turn(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return turn(a, b, c) * turn(a, b, d) < 0 and turn(c, d, a) * turn(c, d, b) < 0


def is_simple(outline):
    """Whether the coast never crosses itself."""
    sides = list(zip(outline, [*outline[1:], outline[0]]))
    return not any(sides_cross(*sides[first], *sides[second]) for first in range(len(sides)) for second in range(first + 2, len(sides)))
