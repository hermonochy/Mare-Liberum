import math
import random

from .geometry import point_in_polygon, nearest_polygon_edge


def _bounds(polygon):
    return (min(x for x, _ in polygon), min(y for _, y in polygon),
            max(x for x, _ in polygon), max(y for _, y in polygon))


def _boundary_point(polygon, rng):
    index = rng.randrange(len(polygon))
    a = polygon[index]
    b = polygon[(index + 1) % len(polygon)]
    t = rng.uniform(0.08, 0.92)
    return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t


def _inside_point(polygon, rng, bounds, setback=38.0):
    min_x, min_y, max_x, max_y = bounds
    for _ in range(240):
        point = (rng.uniform(min_x, max_x), rng.uniform(min_y, max_y))
        if point_in_polygon(point, polygon) and nearest_polygon_edge(*point, polygon)[1] > setback:
            return point
    return (sum(x for x, _ in polygon) / len(polygon),
            sum(y for _, y in polygon) / len(polygon))


def build_island_features(polygons, seed=47291):
    features = []
    styles = ("forest", "grassland", "sand", "dirt", "highlands", "rock", "cove", "mixed")
    for index, polygon in enumerate(polygons):
        rng = random.Random(seed + index * 1877)
        bounds = _bounds(polygon)
        width = bounds[2] - bounds[0]
        height = bounds[3] - bounds[1]
        area_scale = math.sqrt(max(1.0, width * height))
        is_small = area_scale < 420.0
        style = styles[(index * 5 + rng.randrange(len(styles))) % len(styles)]
        if is_small and style in {"cove", "highlands"}:
            style = rng.choice(("sand", "rock", "grassland", "forest"))
        if not is_small and style == "rock":
            style = "highlands"
        if is_small and style == "rock":
            base = "rock"
        elif style == "mixed":
            base = rng.choice(("grassland", "dirt", "sand"))
        elif style == "highlands":
            base = "dirt"
        elif style == "cove":
            base = rng.choice(("grassland", "sand"))
        else:
            base = style
        center = (sum(x for x, _ in polygon) / len(polygon), sum(y for _, y in polygon) / len(polygon))
        record = {
            "style": style, "base": base, "center": center, "island_index": index,
            "biome_patches": [], "forest_patches": [], "trees": [], "ridges": [],
            "caves": [], "beaches": [], "cliffs": [],
        }
        if style in {"forest", "mixed", "cove"}:
            record["biome_patches"].append(("forest", center[0], center[1], width * 0.38, height * 0.34, rng.uniform(-0.6, 0.6)))
        patch_types = {
            "forest": ("forest", "grassland", "dirt"),
            "grassland": ("grassland", "forest", "dirt"),
            "sand": ("sand", "grassland", "dirt"),
            "dirt": ("dirt", "grassland", "rock"),
            "rock": ("rock", "dirt", "grassland"),
            "highlands": ("dirt", "rock", "grassland", "sand"),
            "cove": ("grassland", "forest", "sand"),
            "mixed": ("forest", "grassland", "sand", "dirt", "rock"),
        }[style]
        patch_count = 4 if is_small else rng.randint(7, 13)
        for _ in range(patch_count):
            px, py = _inside_point(polygon, rng, bounds, 28.0)
            kind = rng.choices(patch_types, weights=[4 if item == base else 2 for item in patch_types], k=1)[0]
            rx = rng.uniform(55.0, 115.0) if is_small else rng.uniform(100.0, 250.0)
            ry = rx * rng.uniform(0.48, 0.9)
            record["biome_patches"].append((kind, px, py, rx, ry, rng.uniform(-0.8, 0.8)))
            if kind == "forest":
                record["forest_patches"].append((px, py, rx, ry, 0.0))
                for _ in range(rng.randint(9, 18) if is_small else rng.randint(16, 32)):
                    angle = rng.uniform(0.0, math.tau)
                    radius = math.sqrt(rng.random())
                    tree = (px + math.cos(angle) * rx * radius, py + math.sin(angle) * ry * radius)
                    if point_in_polygon(tree, polygon):
                        record["trees"].append((tree[0], tree[1], rng.uniform(0.75, 1.3)))
        if style in {"highlands", "mixed", "rock"}:
            for _ in range(2 if is_small else rng.randint(3, 6)):
                start = _inside_point(polygon, rng, bounds)
                end = _inside_point(polygon, rng, bounds)
                dx, dy = end[0] - start[0], end[1] - start[1]
                length = math.hypot(dx, dy)
                if length < 100.0:
                    continue
                normal = (-dy / length, dx / length)
                bend = rng.uniform(-0.17, 0.17) * length
                ridge = []
                for step in range(9):
                    t = step / 8.0
                    point = (start[0] + dx*t + normal[0]*math.sin(t*math.pi)*bend,
                             start[1] + dy*t + normal[1]*math.sin(t*math.pi)*bend)
                    if point_in_polygon(point, polygon):
                        ridge.append(point)
                if len(ridge) >= 4:
                    record["ridges"].append((ridge, rng.uniform(0.75, 1.25)))
        if style in {"highlands", "mixed", "rock"}:
            for _ in range(2 if is_small else rng.randint(3, 6)):
                point = _boundary_point(polygon, rng)
                record["cliffs"].append((point[0], point[1], rng.uniform(24.0, 58.0)))
                if rng.random() < 0.55:
                    record["caves"].append((point[0], point[1]))
        for _ in range(2 if is_small else rng.randint(3, 7)):
            point = _boundary_point(polygon, rng)
            record["beaches"].append((point[0], point[1], rng.uniform(28.0, 76.0)))
        features.append(record)
    return features
