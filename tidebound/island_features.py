import math
import random

from .geometry import point_in_polygon, nearest_polygon_edge
from .world_data import ISLAND_FEATURE_GENERATION


FEATURE_CONFIG = ISLAND_FEATURE_GENERATION


def _bounds(polygon):
    return (min(x for x, _ in polygon), min(y for _, y in polygon),
            max(x for x, _ in polygon), max(y for _, y in polygon))


def _boundary_point(polygon, rng):
    index = rng.randrange(len(polygon))
    a = polygon[index]
    b = polygon[(index + 1) % len(polygon)]
    t = rng.uniform(*FEATURE_CONFIG["boundary_fraction"])
    return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t


def _inside_point(polygon, rng, bounds, setback=None):
    min_x, min_y, max_x, max_y = bounds
    for _ in range(int(FEATURE_CONFIG["inside_attempts"])):
        point = (rng.uniform(min_x, max_x), rng.uniform(min_y, max_y))
        required_setback = FEATURE_CONFIG["inside_default_setback"] if setback is None else setback
        if point_in_polygon(point, polygon) and nearest_polygon_edge(*point, polygon)[1] > required_setback:
            return point
    return (sum(x for x, _ in polygon) / len(polygon),
            sum(y for _, y in polygon) / len(polygon))


def build_island_features(polygons, seed=None):
    config = FEATURE_CONFIG
    seed = int(config["seed"] if seed is None else seed)
    features = []
    styles = tuple(config["styles"])
    for index, polygon in enumerate(polygons):
        rng = random.Random(seed + index * int(config["seed_stride"]))
        bounds = _bounds(polygon)
        width = bounds[2] - bounds[0]
        height = bounds[3] - bounds[1]
        area_scale = math.sqrt(max(1.0, width * height))
        is_small = area_scale < float(config["small_island_threshold"])
        style = styles[(index * int(config["style_index_multiplier"]) + rng.randrange(len(styles))) % len(styles)]
        if is_small and style in set(config["small_style_restricted"]):
            style = rng.choice(config["small_style_replacements"])
        if not is_small and style == "rock":
            style = config["style_non_small_rock_replacement"]
        if is_small and style == "rock":
            base = config["small_rock_base"]
        elif style == "mixed":
            base = rng.choice(config["mixed_base_options"])
        elif style == "highlands":
            base = config["highlands_base"]
        elif style == "cove":
            base = rng.choice(config["cove_base_options"])
        else:
            base = style
        center = (sum(x for x, _ in polygon) / len(polygon), sum(y for _, y in polygon) / len(polygon))
        record = {
            "style": style, "base": base, "center": center, "island_index": index,
            "biome_patches": [], "forest_patches": [], "trees": [], "ridges": [],
            "caves": [], "beaches": [], "cliffs": [],
        }
        if style in set(config["forest_styles"]):
            scale_x, scale_y = config["forest_center_scale"]
            angle = rng.uniform(*config["forest_center_angle"])
            record["biome_patches"].append(("forest", center[0], center[1], width * scale_x, height * scale_y, angle))
        patch_types = config["patch_types"][style]
        patch_count = int(config["small_patch_count"]) if is_small else rng.randint(*config["large_patch_count"])
        for _ in range(patch_count):
            px, py = _inside_point(polygon, rng, bounds, FEATURE_CONFIG["patch_inside_setback"])
            kind = rng.choices(
                patch_types,
                weights=[int(config["base_patch_weight"]) if item == base else int(config["other_patch_weight"]) for item in patch_types],
                k=1,
            )[0]
            rx = rng.uniform(*(config["small_patch_radius"] if is_small else config["large_patch_radius"]))
            ry = rx * rng.uniform(*config["patch_y_radius_ratio"])
            rotation = rng.uniform(*config["patch_rotation"])
            record["biome_patches"].append((kind, px, py, rx, ry, rotation))
            if kind == "forest":
                record["forest_patches"].append((px, py, rx, ry, 0.0))
                tree_range = config["small_forest_tree_count"] if is_small else config["large_forest_tree_count"]
                for _ in range(rng.randint(*tree_range)):
                    angle = rng.uniform(0.0, math.tau)
                    radius = math.sqrt(rng.random())
                    tree = (px + math.cos(angle) * rx * radius, py + math.sin(angle) * ry * radius)
                    if point_in_polygon(tree, polygon):
                        record["trees"].append((tree[0], tree[1], rng.uniform(*config["tree_scale"])))
        if style in set(config["ridge_styles"]):
            ridge_count = int(config["small_ridge_count"]) if is_small else rng.randint(*config["large_ridge_count"])
            for _ in range(ridge_count):
                start = _inside_point(polygon, rng, bounds)
                end = _inside_point(polygon, rng, bounds)
                dx, dy = end[0] - start[0], end[1] - start[1]
                length = math.hypot(dx, dy)
                if length < float(config["ridge_min_length"]):
                    continue
                normal = (-dy / length, dx / length)
                bend = rng.uniform(*config["ridge_bend"]) * length
                ridge = []
                steps = int(config["ridge_steps"])
                for step in range(steps):
                    t = step / (steps - 1)
                    point = (start[0] + dx*t + normal[0]*math.sin(t*math.pi)*bend,
                             start[1] + dy*t + normal[1]*math.sin(t*math.pi)*bend)
                    if point_in_polygon(point, polygon):
                        ridge.append(point)
                if len(ridge) >= 4:
                    record["ridges"].append((ridge, rng.uniform(*config["ridge_scale"])))
        if style in set(config["ridge_styles"]):
            cliff_count = int(config["small_cliff_count"]) if is_small else rng.randint(*config["large_cliff_count"])
            for _ in range(cliff_count):
                point = _boundary_point(polygon, rng)
                record["cliffs"].append((point[0], point[1], rng.uniform(*config["cliff_height"])))
                if rng.random() < float(config["cave_chance"]):
                    record["caves"].append((point[0], point[1]))
        beach_count = int(config["small_beach_count"]) if is_small else rng.randint(*config["large_beach_count"])
        for _ in range(beach_count):
            point = _boundary_point(polygon, rng)
            record["beaches"].append((point[0], point[1], rng.uniform(*config["beach_width"])))
        features.append(record)
    return features
