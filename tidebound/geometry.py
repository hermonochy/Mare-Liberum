import math
from functools import lru_cache


_POLYGON_BOUNDS_CACHE = {}


def polygon_bounds(polygon):
    key = id(polygon)
    cached = _POLYGON_BOUNDS_CACHE.get(key)
    if cached is not None and cached[0] is polygon and cached[1] == len(polygon):
        return cached[2]
    if not polygon:
        bounds = (0.0, 0.0, 0.0, 0.0)
    else:
        xs = [point[0] for point in polygon]
        ys = [point[1] for point in polygon]
        bounds = (min(xs), min(ys), max(xs), max(ys))
    if len(_POLYGON_BOUNDS_CACHE) > 4096:
        _POLYGON_BOUNDS_CACHE.clear()
    _POLYGON_BOUNDS_CACHE[key] = (polygon, len(polygon), bounds)
    return bounds


def clamp(value, low, high):
    return max(low, min(high, value))


def angle_difference(target, current):
    return (target - current + 180.0) % 360.0 - 180.0


def point_in_polygon(point, polygon, bounds=None):
    x, y = point
    min_x, min_y, max_x, max_y = bounds if bounds is not None else polygon_bounds(polygon)
    if x < min_x or x > max_x or y < min_y or y > max_y:
        return False
    inside = False
    count = len(polygon)
    for index in range(count):
        x1, y1 = polygon[index]
        x2, y2 = polygon[(index + 1) % count]
        if (y1 > y) != (y2 > y):
            crossing = (x2 - x1) * (y - y1) / ((y2 - y1) or 0.000001) + x1
            if x < crossing:
                inside = not inside
    return inside


def segment_point_distance_squared(x1, y1, x2, y2, px, py):
    dx = x2 - x1
    dy = y2 - y1
    length_squared = dx * dx + dy * dy
    if length_squared <= 1e-12:
        return (px - x1) ** 2 + (py - y1) ** 2
    amount = clamp(((px - x1) * dx + (py - y1) * dy) / length_squared, 0.0, 1.0)
    nearest_x = x1 + dx * amount
    nearest_y = y1 + dy * amount
    return (px - nearest_x) ** 2 + (py - nearest_y) ** 2


def _orientation(ax, ay, bx, by, cx, cy):
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def _on_segment(ax, ay, bx, by, px, py):
    return (min(ax, bx) - 1e-9 <= px <= max(ax, bx) + 1e-9
            and min(ay, by) - 1e-9 <= py <= max(ay, by) + 1e-9)


def _segments_intersect(ax, ay, bx, by, cx, cy, dx, dy):
    if (max(ax, bx) < min(cx, dx) or max(cx, dx) < min(ax, bx)
            or max(ay, by) < min(cy, dy) or max(cy, dy) < min(ay, by)):
        return False
    first = _orientation(ax, ay, bx, by, cx, cy)
    second = _orientation(ax, ay, bx, by, dx, dy)
    third = _orientation(cx, cy, dx, dy, ax, ay)
    fourth = _orientation(cx, cy, dx, dy, bx, by)
    if abs(first) <= 1e-9 and _on_segment(ax, ay, bx, by, cx, cy):
        return True
    if abs(second) <= 1e-9 and _on_segment(ax, ay, bx, by, dx, dy):
        return True
    if abs(third) <= 1e-9 and _on_segment(cx, cy, dx, dy, ax, ay):
        return True
    if abs(fourth) <= 1e-9 and _on_segment(cx, cy, dx, dy, bx, by):
        return True
    return (first > 0.0) != (second > 0.0) and (third > 0.0) != (fourth > 0.0)


def segment_intersects_polygon(start, end, polygon):
    x1, y1 = start
    x2, y2 = end
    min_x, min_y, max_x, max_y = polygon_bounds(polygon)
    if (max(x1, x2) < min_x or min(x1, x2) > max_x
            or max(y1, y2) < min_y or min(y1, y2) > max_y):
        return False
    if point_in_polygon(start, polygon) or point_in_polygon(end, polygon):
        return True
    count = len(polygon)
    for index in range(count):
        ax, ay = polygon[index]
        bx, by = polygon[(index + 1) % count]
        if _segments_intersect(x1, y1, x2, y2, ax, ay, bx, by):
            return True
    return False


def segment_intersects_polygon_with_radius(start, end, polygon, radius=0.0):
    radius = max(0.0, float(radius))
    if segment_intersects_polygon(start, end, polygon):
        return True
    if radius <= 0.0 or len(polygon) < 3:
        return False
    radius_squared = radius * radius
    x1, y1 = start
    x2, y2 = end
    min_x, min_y, max_x, max_y = polygon_bounds(polygon)
    if (max(x1, x2) < min_x - radius or min(x1, x2) > max_x + radius
            or max(y1, y2) < min_y - radius or min(y1, y2) > max_y + radius):
        return False
    for index in range(len(polygon)):
        ax, ay = polygon[index]
        bx, by = polygon[(index + 1) % len(polygon)]
        distances = (
            segment_point_distance_squared(x1, y1, x2, y2, ax, ay),
            segment_point_distance_squared(x1, y1, x2, y2, bx, by),
            segment_point_distance_squared(ax, ay, bx, by, x1, y1),
            segment_point_distance_squared(ax, ay, bx, by, x2, y2),
        )
        if min(distances) <= radius_squared:
            return True
    return False


def nearest_polygon_edge(x, y, polygon):
    best_point = None
    best_distance = float("inf")
    hypot = math.hypot
    ax, ay = polygon[0] if polygon else (0.0, 0.0)
    for bx, by in (*polygon[1:], *polygon[:1]):
        dx, dy = bx - ax, by - ay
        length_sq = dx * dx + dy * dy
        amount = ((x - ax) * dx + (y - ay) * dy) / length_sq if length_sq else 0.0
        amount = 0.0 if amount < 0.0 else 1.0 if amount > 1.0 else amount
        near_x, near_y = ax + dx * amount, ay + dy * amount
        distance = hypot(x - near_x, y - near_y)
        if distance < best_distance:
            best_point = near_x, near_y
            best_distance = distance
        ax, ay = bx, by
    return best_point, best_distance


def is_near_polygon_edge(x, y, polygon, reach):
    """The same answer as nearest_polygon_edge(...)[1] < reach, without measuring edges that are plainly too far away."""
    left, right, top, bottom = x - reach, x + reach, y - reach, y + reach
    ax, ay = polygon[-1]
    for bx, by in polygon:
        if not ((ax < left and bx < left) or (ax > right and bx > right) or (ay < top and by < top) or (ay > bottom and by > bottom)):
            dx, dy = bx - ax, by - ay
            length_sq = dx * dx + dy * dy
            amount = ((x - ax) * dx + (y - ay) * dy) / length_sq if length_sq else 0.0
            amount = 0.0 if amount < 0.0 else 1.0 if amount > 1.0 else amount
            if math.hypot(x - (ax + dx * amount), y - (ay + dy * amount)) < reach:
                return True
        ax, ay = bx, by
    return False


def resolve_land_collision(x, y, vx, vy, radius, polygons):
    collided = False
    for entry in polygons:
        if (isinstance(entry, tuple) and len(entry) == 2
                and isinstance(entry[1], tuple) and len(entry[1]) == 4):
            polygon, bounds = entry
        else:
            polygon = entry
            bounds = polygon_bounds(polygon)
        min_x, min_y, max_x, max_y = bounds
        if (x < min_x - radius or x > max_x + radius
                or y < min_y - radius or y > max_y + radius):
            continue
        inside = point_in_polygon((x, y), polygon, bounds)
        nearest, distance = nearest_polygon_edge(x, y, polygon)
        if not inside and distance >= radius:
            continue
        collided = True
        nx = nearest[0] - x if inside else x - nearest[0]
        ny = nearest[1] - y if inside else y - nearest[1]
        length = math.hypot(nx, ny)
        if length < 0.001:
            nx, ny, length = 0.0, -1.0, 1.0
        nx /= length
        ny /= length
        x = nearest[0] + nx * (radius + 2.0)
        y = nearest[1] + ny * (radius + 2.0)
        normal_speed = vx * nx + vy * ny
        if normal_speed < 0:
            vx -= 1.48 * normal_speed * nx
            vy -= 1.48 * normal_speed * ny
        vx *= 0.84
        vy *= 0.84
    return x, y, vx, vy, collided


def wrap_text(font, value, width):
    return list(_wrapped_text(font, value, width))


@lru_cache(maxsize=2000)
def _wrapped_text(font, value, width):
    words = value.split()
    lines = []
    current = ""
    for word in words:
        candidate = word if not current else current + " " + word
        if font.size(candidate)[0] <= width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return tuple(lines)


def calculate_propulsion(heading_degrees, wind_degrees, sail_setting, wind_strength, rigging_level, oars_deployed, oar_power, time_seconds):
    heading = math.radians(heading_degrees)
    wind_power = max(0.075, 0.5 + 0.5 * math.cos(heading - math.radians(wind_degrees)))
    sail_thrust = 51.0 * sail_setting * wind_power * wind_strength * (1.0 + rigging_level * 0.10)
    oar_thrust = 0.0
    if oars_deployed:
        stroke_power = 0.90 + 0.10 * (0.5 + 0.5 * math.sin(time_seconds * 8.0))
        oar_thrust = oar_power * 0.30 * stroke_power
    return sail_thrust + oar_thrust, wind_power, sail_thrust, oar_thrust


CARDINALS = ("east", "south-east", "south", "south-west", "west", "north-west", "north", "north-east")


def cardinal(bearing):
    """The point of the compass nearest to a bearing."""
    return CARDINALS[int((bearing % 360.0 + 22.5) // 45.0) % 8]
