from __future__ import annotations

import math
import random


def _path(*parts):
    return ("objects",) + tuple(parts)


def _xy(value):
    try:
        return float(value[0]), float(value[1])
    except (TypeError, ValueError, IndexError):
        return 0.0, 0.0


def _polygon_center(points):
    if not points:
        return 0.0, 0.0
    return sum(float(point[0]) for point in points) / len(points), sum(float(point[1]) for point in points) / len(points)


def regional_polygon(objects, cx, cy, index, size_profile=None, size_scale=1.0):
    settings = objects.get("WORLD_GENERATION", {}).get("regional_island", {})
    if not settings:
        return []
    rng = random.Random(int(settings["seed"]) + index * int(settings["seed_stride"]))
    vertex_count = rng.randint(*settings["vertex_count"])
    rotation = rng.uniform(*settings["rotation"])
    profile = size_profile or settings["size_classes"][index % len(settings["size_classes"])]
    rx = rng.uniform(profile[0], profile[1]) * float(size_scale)
    ry = rng.uniform(profile[2], profile[3]) * float(size_scale)
    points = []
    for point_index in range(vertex_count):
        angle = rotation + math.tau * point_index / vertex_count
        broad_coast = 1.0 + settings["broad_coast_amplitude"] * math.sin(
            angle * settings["broad_coast_frequency"] + rng.uniform(*settings["rotation_jitter"])
        )
        small_bays = 1.0 + rng.uniform(*settings["small_bays_range"])
        spur = settings["spur_amplitude"] * math.sin(
            angle * settings["spur_frequency"] + index * settings["spur_index_phase"]
        )
        cove_angle = rotation + math.tau * ((index * settings["cove_index_stride"]) % vertex_count) / vertex_count
        angle_delta = abs((angle - cove_angle + math.pi) % math.tau - math.pi)
        cove_notch = settings["cove_notch_amplitude"] * math.exp(
            -0.5 * (angle_delta / settings["cove_notch_width"]) ** 2
        )
        variation = max(settings["minimum_variation"], broad_coast * small_bays + spur - cove_notch)
        points.append((cx + math.cos(angle) * rx * variation, cy + math.sin(angle) * ry * variation))
    return points


def multi_port_polygon(cx, cy, rx, ry, index):
    rng = random.Random(8419 + index * 187)
    vertex_count = rng.randint(22, 30)
    rotation = rng.uniform(-0.12, 0.12)
    points = []
    for point_index in range(vertex_count):
        angle = rotation + math.tau * point_index / vertex_count
        broad_coast = 1.0 + 0.10 * math.sin(angle * 2.0 + index * 0.7)
        bays = 1.0 + rng.uniform(-0.09, 0.09)
        long_inlets = 0.06 * math.sin(angle * 5.0 + index)
        cove_angle = rotation + math.tau * ((index * 11) % vertex_count) / vertex_count
        angle_delta = abs((angle - cove_angle + math.pi) % math.tau - math.pi)
        cove_notch = 0.25 * math.exp(-0.5 * (angle_delta / 0.19) ** 2)
        factor = max(0.70, broad_coast * bays + long_inlets - cove_notch)
        points.append((cx + math.cos(angle) * rx * factor, cy + math.sin(angle) * ry * factor))
    return points


def scattered_cay_polygon(cx, cy, index):
    rng = random.Random(42137 + index * 613)
    vertex_count = rng.randint(7, 11)
    rotation = rng.uniform(0.0, math.tau)
    rx = rng.uniform(62.0, 118.0)
    ry = rng.uniform(48.0, 91.0)
    points = []
    for point_index in range(vertex_count):
        angle = rotation + math.tau * point_index / vertex_count
        variation = rng.uniform(0.76, 1.22) + 0.08 * math.sin(angle * 3.0 + index)
        points.append((cx + math.cos(angle) * rx * variation, cy + math.sin(angle) * ry * variation))
    return points



def _point_in_polygon(point, polygon):
    x, y = point
    inside = False
    if len(polygon) < 3:
        return False
    previous = polygon[-1]
    for current in polygon:
        x1, y1 = previous
        x2, y2 = current
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1:
            inside = not inside
        previous = current
    return inside


def _nearest_polygon_edge_distance(x, y, polygon):
    best = float("inf")
    for index, first in enumerate(polygon):
        second = polygon[(index + 1) % len(polygon)]
        dx = float(second[0]) - float(first[0])
        dy = float(second[1]) - float(first[1])
        length_squared = dx * dx + dy * dy
        amount = 0.0 if length_squared <= 1e-12 else max(0.0, min(1.0, ((x - first[0]) * dx + (y - first[1]) * dy) / length_squared))
        px = float(first[0]) + dx * amount
        py = float(first[1]) + dy * amount
        best = min(best, math.hypot(x - px, y - py))
    return best


def _polygon_bounds(polygon):
    if not polygon:
        return None
    xs = [float(point[0]) for point in polygon]
    ys = [float(point[1]) for point in polygon]
    return min(xs), min(ys), max(xs), max(ys)


def _inside_expanded_bounds(x, y, bounds, margin):
    if bounds is None:
        return False
    return (bounds[0] - margin <= x <= bounds[2] + margin
            and bounds[1] - margin <= y <= bounds[3] + margin)


def reef_polygon(objects, cx, cy, rx, ry, rotation, seed):
    config = objects.get("REEF_GENERATION", {})
    rng = random.Random(seed)
    count = int(config.get("polygon_vertex_count", 14))
    base = float(config.get("polygon_base_irregularity", 0.1))
    frequency = float(config.get("polygon_wave_frequency", 3.0))
    phase = float(config.get("polygon_seed_phase_scale", 0.017))
    random_range = float(config.get("polygon_random_irregularity", 0.055))
    points = []
    for index in range(count):
        angle = rotation + math.tau * index / count
        irregularity = 1.0 + base * math.sin(angle * frequency + seed * phase) + rng.uniform(-random_range, random_range)
        points.append((cx + math.cos(angle) * rx * irregularity,
                       cy + math.sin(angle) * ry * irregularity))
    return points



def create_shoal_anchor(objects, position, name):
    anchors = objects.setdefault("REEF_ANCHORS", [])
    target = max(len(anchors), int(objects.get("REEF_TARGET_COUNT", len(anchors))))
    insert_at = len(anchors)
    anchors.insert(insert_at, [float(position[0]), float(position[1])])
    names = objects.setdefault("REEF_NAMES", [])
    names.insert(min(insert_at, len(names)), str(name))
    objects["REEF_TARGET_COUNT"] = target + 1
    if not objects.get("REEF_SIZE_PROFILES"):
        objects["REEF_SIZE_PROFILES"] = [[90.0, 140.0, 50.0, 80.0]]
    return _path("REEF_ANCHORS", insert_at)

def generated_reef_features(objects, features):
    config = objects.get("REEF_GENERATION", {})
    anchors = objects.get("REEF_ANCHORS", [])
    profiles = objects.get("REEF_SIZE_PROFILES", [])
    names = objects.get("REEF_NAMES", [])
    target_count = max(0, int(objects.get("REEF_TARGET_COUNT", len(anchors))))
    if target_count <= 0 or not profiles:
        return
    land = [feature["geometry"] for feature in features
            if feature.get("geometry") and feature["kind"] in {
                "land_polygon", "island_group", "regional_island", "scattered_cay", "treasure_site"
            }]
    land_records = [(polygon, _polygon_bounds(polygon)) for polygon in land]
    port_positions = []
    for feature in features:
        if feature.get("layer") == "ports" and feature.get("position"):
            position = feature.get("meta", {}).get("harbour_position", feature["position"])
            port_positions.append((float(position[0]), float(position[1])))
    rng = random.Random(int(config.get("random_seed", 1)))
    accepted = []
    width, height = map_bounds(objects)

    def dimensions(index):
        profile = profiles[index % len(profiles)]
        return rng.uniform(float(profile[0]), float(profile[1])), rng.uniform(float(profile[2]), float(profile[3]))

    def clear_candidate(cx, cy, rx, ry):
        clearance = max(rx, ry) + float(config.get("coast_clearance_margin", 58.0))
        for polygon, bounds in land_records:
            if not _inside_expanded_bounds(cx, cy, bounds, clearance):
                continue
            if _point_in_polygon((cx, cy), polygon) or _nearest_polygon_edge_distance(cx, cy, polygon) < clearance:
                return False
        for px, py in port_positions:
            if math.hypot(cx - px, cy - py) < max(rx, ry) + float(config.get("port_clearance_margin", 330.0)):
                return False
        for other in accepted:
            if math.hypot(cx - other["center"][0], cy - other["center"][1]) < rx + other["rx"] + float(config.get("reef_separation_margin", 100.0)):
                return False
        return True

    def outline_clear(polygon):
        clearance = float(config.get("shoreline_outline_clearance", 36.0))
        for index, point in enumerate(polygon):
            following = polygon[(index + 1) % len(polygon)]
            for sample in (point, ((point[0] + following[0]) * 0.5, (point[1] + following[1]) * 0.5)):
                for shore, bounds in land_records:
                    if not _inside_expanded_bounds(sample[0], sample[1], bounds, clearance):
                        continue
                    if (_point_in_polygon(sample, shore)
                            or _nearest_polygon_edge_distance(sample[0], sample[1], shore) < clearance):
                        return False
        return True

    def append_shoal(name, center, rx, ry, polygon, path, generated):
        accepted.append({"center": center, "rx": rx, "ry": ry})
        index = len(accepted) - 1
        move = {"type": "pair", "path": path} if path else {"type": "generated_shoal"}
        _append(features, "shoal", name, path, center, polygon, "shoals", move,
                meta={"generated": generated, "profile_index": index % len(profiles), "name_index": index, "anchor_index": (int(path[-1]) if path else None), "radius": [rx, ry]})

    for anchor_index, anchor in enumerate(anchors):
        if len(accepted) >= target_count:
            break
        if not isinstance(anchor, (list, tuple)) or len(anchor) < 2:
            continue
        anchor_x, anchor_y = float(anchor[0]), float(anchor[1])
        chosen = None
        for attempt in range(int(config.get("anchor_attempt_limit", 260))):
            if attempt == 0:
                cx, cy = anchor_x, anchor_y
            else:
                angle = rng.uniform(0.0, math.tau)
                spread = float(config.get("anchor_spread_base", 90.0)) + float(config.get("anchor_spread_attempt_scale", 4.0)) * attempt
                cx = anchor_x + math.cos(angle) * rng.uniform(0.0, spread)
                cy = anchor_y + math.sin(angle) * rng.uniform(0.0, spread * float(config.get("anchor_y_spread_scale", 0.72)))
            edge = float(config.get("anchor_world_edge_margin", 260.0))
            if not (edge < cx < width - edge and edge < cy < height - edge):
                continue
            rx, ry = dimensions(len(accepted))
            rotation_range = float(config.get("anchor_rotation_range", 0.42))
            rotation = rng.uniform(-rotation_range, rotation_range)
            seed = int(config.get("anchor_polygon_seed_base", 1800)) + anchor_index * int(config.get("anchor_polygon_seed_stride", 91)) + attempt
            polygon = objects.get("REEF_OUTLINES", {}).get(str(anchor_index)) or reef_polygon(objects, cx, cy, rx, ry, rotation, seed)
            if not clear_candidate(cx, cy, rx, ry) or not outline_clear(polygon):
                continue
            port_clearance = float(config.get("anchor_port_outline_clearance", 260.0))
            if any(_point_in_polygon((px, py), polygon)
                   or _nearest_polygon_edge_distance(px, py, polygon) < port_clearance
                   for px, py in port_positions):
                continue
            chosen = (cx, cy, rx, ry, polygon)
            break
        if chosen is not None:
            cx, cy, rx, ry, polygon = chosen
            name = str(names[len(accepted)]) if len(accepted) < len(names) else f"Shoal {len(accepted) + 1}"
            append_shoal(name, (cx, cy), rx, ry, polygon, _path("REEF_ANCHORS", anchor_index), False)

    filler_attempt = 0
    filler_limit = int(config.get("filler_attempt_limit", 2400))
    while len(accepted) < target_count and filler_attempt < filler_limit:
        filler_attempt += 1
        edge = float(config.get("filler_world_edge_margin", 700.0))
        cx = rng.uniform(edge, width - edge)
        cy = rng.uniform(edge, height - edge)
        rx, ry = dimensions(len(accepted))
        rotation_range = float(config.get("filler_rotation_range", 0.5))
        rotation = rng.uniform(-rotation_range, rotation_range)
        seed = int(config.get("filler_polygon_seed_base", 90000)) + filler_attempt
        polygon = reef_polygon(objects, cx, cy, rx, ry, rotation, seed)
        if not clear_candidate(cx, cy, rx, ry):
            continue
        clearance = float(config.get("shoreline_outline_clearance", 36.0))
        shoreline_collision = False
        for point in polygon:
            for shore, bounds in land_records:
                if not _inside_expanded_bounds(point[0], point[1], bounds, clearance):
                    continue
                if (_point_in_polygon(point, shore)
                        or _nearest_polygon_edge_distance(point[0], point[1], shore) < clearance):
                    shoreline_collision = True
                    break
            if shoreline_collision:
                break
        if shoreline_collision:
            continue
        port_clearance = float(config.get("filler_port_clearance_margin", 330.0))
        if any(math.hypot(px - cx, py - cy) < max(rx, ry) + port_clearance for px, py in port_positions):
            continue
        name = str(names[len(accepted) % len(names)]) if names else f"Shoal {len(accepted) + 1}"
        append_shoal(name, (cx, cy), rx, ry, polygon, None, True)

def port_coast_point(polygon, cx, cy, bearing_degrees):
    angle = math.radians(float(bearing_degrees))
    dx, dy = math.cos(angle), math.sin(angle)
    nearest_distance = None
    shoreline = None
    for index, (edge_x, edge_y) in enumerate(polygon):
        next_x, next_y = polygon[(index + 1) % len(polygon)]
        edge_dx = next_x - edge_x
        edge_dy = next_y - edge_y
        denominator = dx * edge_dy - dy * edge_dx
        if abs(denominator) < 1e-9:
            continue
        offset_x = edge_x - cx
        offset_y = edge_y - cy
        distance = (offset_x * edge_dy - offset_y * edge_dx) / denominator
        edge_amount = (offset_x * dy - offset_y * dx) / denominator
        if distance < 0.0 or edge_amount < -1e-8 or edge_amount > 1.0 + 1e-8:
            continue
        if nearest_distance is None or distance < nearest_distance:
            nearest_distance = distance
            shoreline = (cx + dx * distance, cy + dy * distance)
    if shoreline is None:
        shoreline = max(polygon, key=lambda point: (point[0] - cx) * dx + (point[1] - cy) * dy)
    return shoreline[0], shoreline[1], dx, dy


def _append(features, kind, label, path, position=None, geometry=None, layer=None, move=None, color=None, meta=None):
    features.append({
        "id": f"{kind}:{len(features)}:{label}",
        "kind": kind,
        "label": str(label),
        "path": tuple(path) if path else None,
        "position": tuple(position) if position else None,
        "geometry": [tuple(point) for point in geometry] if geometry else None,
        "layer": layer or kind,
        "move": move or {},
        "color": color,
        "meta": meta or {},
    })


def build_features(objects):
    features = []
    faction_colours = objects.get("FACTION_COLOURS", {})
    grouped_ports = {}
    groups = objects.get("MULTI_PORT_ISLAND_GROUPS", [])
    regional = objects.get("REGIONAL_PORT_DATA", [])
    regional_by_name = {row[0]: row for row in regional if isinstance(row, list) and len(row) >= 5}
    faction_rows = objects.get("FACTION_PORT_DATA", [])
    faction_by_name = {row[0]: row for row in faction_rows if isinstance(row, list) and len(row) >= 6}

    for index, polygon in enumerate(objects.get("BASE_LAND_POLYGONS", [])):
        _append(features, "land_polygon", str(objects.get("ISLAND_NAMES", {}).get(str(index), f"Island {index + 1}")), _path("BASE_LAND_POLYGONS", index),
                position=_polygon_center(polygon), geometry=polygon, layer="land",
                move={"type": "polygon", "path": _path("BASE_LAND_POLYGONS", index)})

    for group_index, group in enumerate(groups):
        if not isinstance(group, dict) or len(group.get("center", [])) < 2 or len(group.get("radius", [])) < 2:
            continue
        cx, cy = _xy(group["center"])
        rx, ry = _xy(group["radius"])
        polygon = group.get("outline") or multi_port_polygon(cx, cy, rx, ry, group_index)
        group_path = _path("MULTI_PORT_ISLAND_GROUPS", group_index)
        _append(features, "island_group", group.get("name", f"Island group {group_index + 1}"), group_path,
                position=(cx, cy), geometry=polygon, layer="land",
                move={"type": "group", "path": group_path})
        for port_index, port_ref in enumerate(group.get("ports", [])):
            if not isinstance(port_ref, list) or len(port_ref) < 2:
                continue
            name, bearing = port_ref[0], float(port_ref[1])
            grouped_ports.setdefault(str(name), []).append((group_index, port_index))
            if not polygon:
                continue
            sx, sy, dx, dy = port_coast_point(polygon, cx, cy, bearing)
            faction = objects.get("REGIONAL_PORT_FACTIONS", {}).get(name)
            region = regional_by_name.get(name, [None, None, None, ""])[3]
            if name in faction_by_name:
                faction = faction_by_name[name][5]
                region = faction_by_name[name][3]
            color = faction_colours.get(faction)
            port_path = _path("MULTI_PORT_ISLAND_GROUPS", group_index, "ports", port_index)
            harbour_length = float(objects.get("WORLD_GENERATION", {}).get("regional_port_harbour_length", 190.0))
            harbour_position = (sx + dx * harbour_length, sy + dy * harbour_length)
            _append(features, "group_port", name, port_path, (sx + dx * 45.0, sy + dy * 45.0),
                    layer="ports", color=color,
                    move={"type": "group_port", "group_index": group_index, "port_index": port_index,
                          "center": (cx, cy)}, meta={"faction": faction, "bearing": bearing, "region": region,
                                                        "harbour_position": harbour_position})

    regional_island_index = 0
    for index, row in enumerate(regional):
        if not isinstance(row, list) or len(row) < 5:
            continue
        name, cx, cy, region, description = row[:5]
        if name in grouped_ports:
            continue
        layout = objects.get("SINGLE_PORT_LAYOUT", {}).get(name, {})
        size_profile = objects.get("WORLD_GENERATION", {}).get("abandoned_islands", {}).get("size_profile") if layout.get("abandoned") else None
        polygon = layout.get("outline") or regional_polygon(objects, float(cx), float(cy), index,
                                   size_profile=size_profile, size_scale=layout.get("size_scale", 1.0))
        regional_island_index += 1
        faction = objects.get("REGIONAL_PORT_FACTIONS", {}).get(name, "")
        color = faction_colours.get(faction)
        port_path = _path("REGIONAL_PORT_DATA", index)
        _append(features, "regional_island", name, port_path, (float(cx), float(cy)), polygon, "land",
                {"type": "regional_center", "path": port_path}, color,
                {"faction": faction, "region": region})
        bearing = float(layout.get("bearing", (index * 137.508) % 360.0))
        if polygon:
            sx, sy, dx, dy = port_coast_point(polygon, float(cx), float(cy), bearing)
            marker = (sx + dx * 45.0, sy + dy * 45.0)
            harbour_length = float(objects.get("WORLD_GENERATION", {}).get("regional_port_harbour_length", 190.0))
            harbour_position = (sx + dx * harbour_length, sy + dy * harbour_length)
        else:
            marker = (float(cx), float(cy))
            harbour_position = marker
        _append(features, "regional_port", name, port_path, marker, layer="ports",
                move={"type": "regional_center", "path": port_path}, color=color,
                meta={"faction": faction, "region": region, "bearing": bearing,
                      "harbour_position": harbour_position})

    for index, row in enumerate(faction_rows):
        if not isinstance(row, list) or len(row) < 6:
            continue
        name, x, y, region, description, faction = row[:6]
        if str(name) in grouped_ports:
            continue
        path = _path("FACTION_PORT_DATA", index)
        color = faction_colours.get(faction)
        _append(features, "faction_port", name, path, (float(x), float(y)), layer="ports",
                move={"type": "faction_port", "path": path}, color=color,
                meta={"faction": faction, "region": region, "harbour_position": (float(x), float(y))})

    for index, row in enumerate(objects.get("STARTING_PORT_DATA", [])):
        if not isinstance(row, list) or len(row) < 6:
            continue
        path = _path("STARTING_PORT_DATA", index)
        faction = row[8] if len(row) > 8 else ""
        _append(features, "starting_port", row[0], path, (float(row[1]), float(row[2])), layer="ports",
                move={"type": "starting_port", "path": path}, color=faction_colours.get(faction),
                meta={"faction": faction, "region": row[7] if len(row) > 7 else ""})

    for index, anchor in enumerate(objects.get("SCATTERED_CAY_ANCHORS", [])):
        if not isinstance(anchor, list) or len(anchor) < 2:
            continue
        x, y = _xy(anchor)
        polygon = objects.get("SCATTERED_CAY_OUTLINES", {}).get(str(index)) or scattered_cay_polygon(x, y, index)
        path = _path("SCATTERED_CAY_ANCHORS", index)
        _append(features, "scattered_cay", str(objects.get("SCATTERED_CAY_NAMES", {}).get(str(index), f"Island {index + 1}")), path, (x, y), polygon, "land",
                {"type": "pair", "path": path})

    for index, row in enumerate(objects.get("STARTING_TREASURE_DATA", [])):
        if not isinstance(row, list) or len(row) < 7:
            continue
        path = _path("STARTING_TREASURE_DATA", index)
        polygon = row[2] if isinstance(row[2], list) else None
        position = (float(row[3]), float(row[4]))
        _append(features, "treasure_site", row[1], path, position, polygon, "treasure",
                {"type": "treasure", "path": path})

    generated_reef_features(objects, features)

    for index, row in enumerate(objects.get("SHIPWRECK_DATA", [])):
        if not isinstance(row, list) or len(row) < 4:
            continue
        path = _path("SHIPWRECK_DATA", index)
        _append(features, "shipwreck", row[1], path, (float(row[2]), float(row[3])), layer="wrecks",
                move={"type": "wreck", "path": path})

    region_rows = objects.get("REGION_MAP_LABEL_DATA", [])
    port_centres = {}
    for feature in features:
        if feature.get("layer") != "ports":
            continue
        region = feature.get("meta", {}).get("region")
        if not region:
            continue
        position = feature.get("meta", {}).get("harbour_position", feature.get("position"))
        if position:
            port_centres.setdefault(region, []).append((float(position[0]), float(position[1])))
    for index, row in enumerate(region_rows):
        if not isinstance(row, dict):
            continue
        region = row.get("region", row.get("label", f"Region {index + 1}"))
        fallback = row.get("fallback")
        points = port_centres.get(region, [])
        if points:
            position = _polygon_center(points)
        elif fallback is not None:
            position = _xy(fallback)
        else:
            position = None
        if position is not None:
            offset = row.get("offset", [0, 0])
            if isinstance(offset, (list, tuple)) and len(offset) >= 2:
                position = (position[0] + float(offset[0]), position[1] + float(offset[1]))
        path = _path("REGION_MAP_LABEL_DATA", index)
        _append(features, "region_label", row.get("label", region), path, position, layer="regions",
                move={"type": "region_label", "path": path}, meta={"derived_from_ports": bool(points)})

    start_position = objects.get("STARTING_SHIP_POSITION")
    if isinstance(start_position, list) and len(start_position) >= 2:
        path = _path("STARTING_SHIP_POSITION")
        _append(features, "starting_position", "Starting ship position", path, _xy(start_position),
                layer="starting", move={"type": "pair", "path": path})

    return features


def move_feature(objects, feature, dx, dy, target=None):
    move = feature.get("move", {})
    kind = move.get("type")
    path = move.get("path")
    if kind == "generated_shoal":
        position = feature.get("position") or (0.0, 0.0)
        name = str(feature.get("label", "Shoal"))
        path = create_shoal_anchor(objects, position, name)
        feature["path"] = path
        feature["move"] = {"type": "pair", "path": path}
        feature.setdefault("meta", {})["generated"] = False
        kind = "pair"
    if kind == "regional_center":
        row = _get(objects, path)
        row[1] = float(row[1]) + dx
        row[2] = float(row[2]) + dy
    elif kind == "group":
        group = _get(objects, path)
        group["center"][0] = float(group["center"][0]) + dx
        group["center"][1] = float(group["center"][1]) + dy
    elif kind == "group_port":
        group = objects["MULTI_PORT_ISLAND_GROUPS"][move["group_index"]]
        port = group["ports"][move["port_index"]]
        cx, cy = _xy(group["center"])
        target_position = target.get("target_position") if isinstance(target, dict) else target
        tx, ty = target_position if target_position else (feature["position"][0] + dx, feature["position"][1] + dy)
        port[1] = math.degrees(math.atan2(ty - cy, tx - cx))
    elif kind == "faction_port":
        row = _get(objects, path)
        row[1] = float(row[1]) + dx
        row[2] = float(row[2]) + dy
    elif kind == "starting_port":
        row = _get(objects, path)
        for x_index, y_index in ((1, 2), (3, 4)):
            if len(row) > max(x_index, y_index):
                row[x_index] = float(row[x_index]) + dx
                row[y_index] = float(row[y_index]) + dy
    elif kind == "pair":
        point = _get(objects, path)
        point[0] = float(point[0]) + dx
        point[1] = float(point[1]) + dy
    elif kind == "wreck":
        row = _get(objects, path)
        row[2] = float(row[2]) + dx
        row[3] = float(row[3]) + dy
    elif kind == "treasure":
        row = _get(objects, path)
        if isinstance(target, dict) and target.get("vertex_index") is not None:
            index = int(target["vertex_index"])
            row[2][index][0] = float(row[2][index][0]) + dx
            row[2][index][1] = float(row[2][index][1]) + dy
        else:
            row[2] = [[float(point[0]) + dx, float(point[1]) + dy] for point in row[2]]
            for x_index, y_index in ((3, 4), (5, 6)):
                if len(row) > max(x_index, y_index):
                    row[x_index] = float(row[x_index]) + dx
                    row[y_index] = float(row[y_index]) + dy
    elif kind == "polygon":
        polygon = _get(objects, path)
        if target and target.get("vertex_index") is not None:
            index = int(target["vertex_index"])
            polygon[index][0] = float(polygon[index][0]) + dx
            polygon[index][1] = float(polygon[index][1]) + dy
        else:
            for point in polygon:
                point[0] = float(point[0]) + dx
                point[1] = float(point[1]) + dy
    elif kind == "region_label":
        row = _get(objects, path)
        if feature.get("meta", {}).get("derived_from_ports"):
            row.setdefault("offset", [0.0, 0.0])
            row["offset"][0] = float(row["offset"][0]) + dx
            row["offset"][1] = float(row["offset"][1]) + dy
        elif row.get("fallback") is None:
            row["fallback"] = [float(feature["position"][0]) + dx, float(feature["position"][1]) + dy]
        else:
            row["fallback"][0] = float(row["fallback"][0]) + dx
            row["fallback"][1] = float(row["fallback"][1]) + dy


def _get(objects, path):
    value = objects
    for part in path:
        if part == "objects":
            continue
        value = value[part]
    return value


def polygon_path_for_feature(feature):
    kind = feature["kind"]
    path = feature.get("path")
    if kind == "land_polygon":
        return path
    if kind == "treasure_site":
        return tuple(path) + (2,)
    if kind == "island_group":
        return tuple(path) + ("outline",)
    if kind == "regional_island":
        return ("objects", "SINGLE_PORT_LAYOUT", feature["label"], "outline")
    if kind == "scattered_cay":
        return ("objects", "SCATTERED_CAY_OUTLINES", str(path[-1]))
    if kind == "shoal":
        index = feature.get("meta", {}).get("anchor_index")
        if index is not None:
            return ("objects", "REEF_OUTLINES", str(index))
    return None


def _ensure_outline_path(objects, feature, path):
    try:
        return _get(objects, path)
    except (KeyError, IndexError, TypeError):
        parent = objects
        for part in path[1:-1]:
            parent = parent.setdefault(part, {}) if isinstance(parent, dict) else parent[int(part)]
        geometry = feature.get("geometry") or []
        polygon = [[float(point[0]), float(point[1])] for point in geometry]
        parent[path[-1]] = polygon
        return polygon


def promote_generated_shoal(objects, feature):
    if feature.get("kind") != "shoal" or not feature.get("meta", {}).get("generated") or feature.get("path"):
        return feature.get("meta", {}).get("anchor_index")
    anchors = objects.setdefault("REEF_ANCHORS", [])
    names = objects.setdefault("REEF_NAMES", [])
    anchor_index = len(anchors)
    position = feature.get("position") or (0.0, 0.0)
    anchors.append([float(position[0]), float(position[1])])
    names.append(str(feature.get("label", f"Shoal {anchor_index + 1}")))
    objects.setdefault("REEF_OUTLINES", {})[str(anchor_index)] = [
        [float(vertex[0]), float(vertex[1])] for vertex in feature.get("geometry", [])
    ]
    feature["path"] = _path("REEF_ANCHORS", anchor_index)
    feature["move"] = {"type": "pair", "path": feature["path"]}
    feature.setdefault("meta", {})["generated"] = False
    feature["meta"]["anchor_index"] = anchor_index
    return anchor_index


def insert_outline_point(objects, feature, point):
    promote_generated_shoal(objects, feature)
    path = polygon_path_for_feature(feature)
    if path is None:
        raise ValueError("The selected feature does not have an editable outline.")
    polygon = _ensure_outline_path(objects, feature, path)
    if len(polygon) < 2:
        polygon.append([float(point[0]), float(point[1])])
        return len(polygon) - 1
    px, py = float(point[0]), float(point[1])
    nearest_index = 0
    nearest_distance = float("inf")
    nearest_point = (px, py)
    for index, first in enumerate(polygon):
        second = polygon[(index + 1) % len(polygon)]
        ax, ay = float(first[0]), float(first[1])
        bx, by = float(second[0]), float(second[1])
        dx, dy = bx - ax, by - ay
        length_squared = dx * dx + dy * dy
        amount = 0.0 if length_squared <= 1e-12 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_squared))
        candidate = (ax + dx * amount, ay + dy * amount)
        distance = math.hypot(px - candidate[0], py - candidate[1])
        if distance < nearest_distance:
            nearest_distance = distance
            nearest_index = index
            nearest_point = candidate
    polygon.insert(nearest_index + 1, [nearest_point[0], nearest_point[1]])
    return nearest_index + 1


def remove_outline_point(objects, feature, vertex_index):
    path = polygon_path_for_feature(feature)
    if path is None:
        raise ValueError("The selected feature does not have an editable outline.")
    polygon = _ensure_outline_path(objects, feature, path)
    if len(polygon) <= 3:
        raise ValueError("A coastline or island outline must retain at least three points.")
    index = int(vertex_index)
    if index < 0 or index >= len(polygon):
        raise ValueError("Select an outline point to delete.")
    del polygon[index]


def _authored_spatial_points(objects):
    points = []

    def add_point(value):
        if isinstance(value, (list, tuple)) and len(value) >= 2:
            try:
                x, y = float(value[0]), float(value[1])
            except (TypeError, ValueError):
                return
            if math.isfinite(x) and math.isfinite(y):
                points.append((x, y))

    def add_polygon(value):
        if isinstance(value, (list, tuple)):
            for point in value:
                add_point(point)

    for key in ("REGIONAL_PORT_DATA", "FACTION_PORT_DATA"):
        for row in objects.get(key, []):
            if isinstance(row, (list, tuple)) and len(row) >= 3:
                add_point(row[1:3])

    for row in objects.get("STARTING_PORT_DATA", []):
        if isinstance(row, (list, tuple)):
            add_point(row[1:3])
            add_point(row[3:5])

    settings = objects.get("WORLD_GENERATION", {})
    for index, row in enumerate(objects.get("REGIONAL_PORT_DATA", [])):
        if not isinstance(row, (list, tuple)) or len(row) < 3:
            continue
        try:
            cx, cy = float(row[1]), float(row[2])
            layout = objects.get("SINGLE_PORT_LAYOUT", {}).get(row[0], {})
            size_profile = settings.get("abandoned_islands", {}).get("size_profile") if layout.get("abandoned") else None
            polygon = regional_polygon(objects, cx, cy, index, size_profile=size_profile,
                                        size_scale=layout.get("size_scale", 1.0))
            add_polygon(polygon)
            add_point((cx, cy))
        except (TypeError, ValueError, KeyError, IndexError):
            pass

    for index, group in enumerate(objects.get("MULTI_PORT_ISLAND_GROUPS", [])):
        if not isinstance(group, dict):
            continue
        center = group.get("center", [])
        radius = group.get("radius", [])
        add_point(center)
        if len(center) >= 2 and len(radius) >= 2:
            try:
                add_polygon(multi_port_polygon(float(center[0]), float(center[1]),
                                               float(radius[0]), float(radius[1]), index))
            except (TypeError, ValueError):
                pass

    for polygon in objects.get("BASE_LAND_POLYGONS", []):
        add_polygon(polygon)
    for layout in objects.get("SINGLE_PORT_LAYOUT", {}).values():
        if isinstance(layout, dict) and layout.get("outline"):
            add_polygon(layout["outline"])
    for group in objects.get("MULTI_PORT_ISLAND_GROUPS", []):
        if isinstance(group, dict) and group.get("outline"):
            add_polygon(group["outline"])
    for polygon in objects.get("SCATTERED_CAY_OUTLINES", {}).values():
        add_polygon(polygon)
    for polygon in objects.get("REEF_OUTLINES", {}).values():
        add_polygon(polygon)
    for index, anchor in enumerate(objects.get("SCATTERED_CAY_ANCHORS", [])):
        add_point(anchor)
        try:
            x, y = _xy(anchor)
            add_polygon(scattered_cay_polygon(x, y, index))
        except (TypeError, ValueError):
            pass
    for anchor in objects.get("REEF_ANCHORS", []):
        add_point(anchor)
    for row in objects.get("STARTING_TREASURE_DATA", []):
        if isinstance(row, (list, tuple)):
            if len(row) > 2:
                add_polygon(row[2])
            for x_index, y_index in ((3, 4), (5, 6)):
                if len(row) > max(x_index, y_index):
                    add_point(row[x_index:y_index + 1])
    for row in objects.get("SHIPWRECK_DATA", []):
        if isinstance(row, (list, tuple)) and len(row) >= 4:
            add_point(row[2:4])
    region_points = {}
    port_regions = {}
    for key in ("REGIONAL_PORT_DATA", "FACTION_PORT_DATA"):
        for row in objects.get(key, []):
            if isinstance(row, (list, tuple)) and len(row) >= 4:
                name = str(row[0])
                region = str(row[3])
                port_regions[name] = region
                if region:
                    region_points.setdefault(region, []).append(_xy(row[1:3]))
    for group in objects.get("MULTI_PORT_ISLAND_GROUPS", []):
        if not isinstance(group, dict):
            continue
        center = _xy(group.get("center", [0.0, 0.0]))
        for port in group.get("ports", []):
            if isinstance(port, (list, tuple)) and port:
                region = port_regions.get(str(port[0]))
                if region:
                    region_points.setdefault(region, []).append(center)
    for row in objects.get("STARTING_PORT_DATA", []):
        if isinstance(row, (list, tuple)) and len(row) >= 8 and row[7]:
            region_points.setdefault(str(row[7]), []).append(_xy(row[1:3]))
    for row in objects.get("REGION_MAP_LABEL_DATA", []):
        if not isinstance(row, dict):
            continue
        region = str(row.get("region", row.get("label", "")))
        candidates = region_points.get(region, [])
        if candidates:
            x = sum(point[0] for point in candidates) / len(candidates)
            y = sum(point[1] for point in candidates) / len(candidates)
        else:
            fallback = row.get("fallback")
            if fallback is None:
                continue
            x, y = _xy(fallback)
        offset = row.get("offset", [0.0, 0.0])
        if isinstance(offset, (list, tuple)) and len(offset) >= 2:
            x += float(offset[0])
            y += float(offset[1])
        add_point((x, y))
    add_point(objects.get("STARTING_SHIP_POSITION"))
    return points


def _translate_world_coordinates(objects, dx, dy):
    def shift_point(point):
        if isinstance(point, list) and len(point) >= 2:
            point[0] = float(point[0]) + dx
            point[1] = float(point[1]) + dy

    def shift_polygon(polygon):
        if isinstance(polygon, list):
            for point in polygon:
                shift_point(point)

    for key in ("REGIONAL_PORT_DATA", "FACTION_PORT_DATA"):
        for row in objects.get(key, []):
            if isinstance(row, list) and len(row) >= 3:
                row[1] = float(row[1]) + dx
                row[2] = float(row[2]) + dy

    for row in objects.get("STARTING_PORT_DATA", []):
        if isinstance(row, list):
            for start in (1, 3):
                if len(row) > start + 1:
                    row[start] = float(row[start]) + dx
                    row[start + 1] = float(row[start + 1]) + dy

    for group in objects.get("MULTI_PORT_ISLAND_GROUPS", []):
        if isinstance(group, dict):
            shift_point(group.get("center"))
    for polygon in objects.get("BASE_LAND_POLYGONS", []):
        shift_polygon(polygon)
    for anchors_key in ("SCATTERED_CAY_ANCHORS", "REEF_ANCHORS"):
        for point in objects.get(anchors_key, []):
            shift_point(point)
    for row in objects.get("STARTING_TREASURE_DATA", []):
        if isinstance(row, list):
            if len(row) > 2:
                shift_polygon(row[2])
            for x_index, y_index in ((3, 4), (5, 6)):
                if len(row) > max(x_index, y_index):
                    row[x_index] = float(row[x_index]) + dx
                    row[y_index] = float(row[y_index]) + dy
    for row in objects.get("SHIPWRECK_DATA", []):
        if isinstance(row, list) and len(row) >= 4:
            row[2] = float(row[2]) + dx
            row[3] = float(row[3]) + dy
    for row in objects.get("REGION_MAP_LABEL_DATA", []):
        if isinstance(row, dict) and row.get("fallback") is not None:
            shift_point(row["fallback"])
    start = objects.get("STARTING_SHIP_POSITION")
    if isinstance(start, list):
        shift_point(start)


def ensure_map_bounds(objects, padding=900.0, shrink=False):
    settings = objects.setdefault("WORLD_SETTINGS", {})
    width = max(1000.0, float(settings.get("MAP_DESIGN_WIDTH", 18000)))
    height = max(1000.0, float(settings.get("MAP_DESIGN_HEIGHT", 12000)))
    points = _authored_spatial_points(objects)
    if not points:
        return 0.0, 0.0, False
    min_x = min(point[0] for point in points)
    min_y = min(point[1] for point in points)
    max_x = max(point[0] for point in points)
    max_y = max(point[1] for point in points)
    shift_x = max(0.0, float(padding) - min_x) if min_x < 0.0 else 0.0
    shift_y = max(0.0, float(padding) - min_y) if min_y < 0.0 else 0.0
    if shift_x or shift_y:
        _translate_world_coordinates(objects, shift_x, shift_y)
        max_x += shift_x
        max_y += shift_y
        width += shift_x
        height += shift_y
    required_width = max(1000.0, max_x + float(padding))
    required_height = max(1000.0, max_y + float(padding))
    new_width = int(math.ceil((required_width if shrink else max(width, required_width)) / 100.0) * 100)
    new_height = int(math.ceil((required_height if shrink else max(height, required_height)) / 100.0) * 100)
    changed = bool(shift_x or shift_y or new_width != int(settings.get("MAP_DESIGN_WIDTH", 18000))
                   or new_height != int(settings.get("MAP_DESIGN_HEIGHT", 12000)))
    settings["MAP_DESIGN_WIDTH"] = new_width
    settings["MAP_DESIGN_HEIGHT"] = new_height
    return shift_x, shift_y, changed


def map_bounds(objects):
    settings = objects.get("WORLD_SETTINGS", {})
    width = max(1000.0, float(settings.get("MAP_DESIGN_WIDTH", 18000)))
    height = max(1000.0, float(settings.get("MAP_DESIGN_HEIGHT", 12000)))
    points = _authored_spatial_points(objects)
    if points:
        width = max(width, max(point[0] for point in points) + 900.0)
        height = max(height, max(point[1] for point in points) + 900.0)
    return width, height


def create_entity(objects, entity_type, position, serial=1, group_index=None):
    x, y = float(position[0]), float(position[1])
    name = f"New {entity_type.replace('_', ' ').title()} {serial}"
    factions = objects.get("FACTION_NAMES", [])
    faction = objects.get("FACTION_SETTINGS", {}).get("DEFAULT_FACTION", factions[0] if factions else "Independent")
    region = objects.get("DEFAULT_WORLD_REGION", "New Region")
    if entity_type == "group_port":
        selected_group = objects.get("MULTI_PORT_ISLAND_GROUPS", [])
        if not selected_group:
            raise ValueError("Create an island group first, then add a port to that group.")
        group_index = max(0, min(len(selected_group) - 1, int(group_index or 0)))
        row = [name, x, y, region, "A newly charted harbour."]
        objects.setdefault("REGIONAL_PORT_DATA", []).append(row)
        objects.setdefault("REGIONAL_PORT_FACTIONS", {})[name] = faction
        objects.setdefault("PORT_SERVICE_DATA", {})[name] = {
            "faction": faction, "prosperity": 50, "cannon_count": 0,
            "services": {key: False for key in objects.get("PORT_SERVICE_CONFIG", {}).get("PORT_SERVICE_KEYS", [])},
            "shipyards": [], "outfitter_categories": [],
        }
        group = objects.setdefault("MULTI_PORT_ISLAND_GROUPS", [])[group_index]
        center_x, center_y = _xy(group.get("center", [0.0, 0.0]))
        bearing = math.degrees(math.atan2(y - center_y, x - center_x))
        group.setdefault("ports", []).append([name, bearing])
        return _path("MULTI_PORT_ISLAND_GROUPS", group_index, "ports", len(group["ports"]) - 1)
    if entity_type == "regional_port":
        row = [name, x, y, region, "A newly charted harbour."]
        objects.setdefault("REGIONAL_PORT_DATA", []).append(row)
        objects.setdefault("REGIONAL_PORT_FACTIONS", {})[name] = faction
        objects.setdefault("PORT_SERVICE_DATA", {})[name] = {
            "faction": faction, "prosperity": 50, "cannon_count": 0,
            "services": {key: False for key in objects.get("PORT_SERVICE_CONFIG", {}).get("PORT_SERVICE_KEYS", [])},
            "shipyards": [], "outfitter_categories": [],
        }
        objects.setdefault("SINGLE_PORT_LAYOUT", {})[name] = {"bearing": 0.0}
        if not any(item.get("region") == region for item in objects.get("REGION_MAP_LABEL_DATA", []) if isinstance(item, dict)):
            objects.setdefault("REGION_MAP_LABEL_DATA", []).append({"label": region.upper(), "region": region, "fallback": [x, y], "offset": [0, 0]})
        return _path("REGIONAL_PORT_DATA", len(objects["REGIONAL_PORT_DATA"]) - 1)
    if entity_type == "faction_port":
        objects.setdefault("FACTION_PORT_DATA", []).append([name, x, y, region, "A newly charted faction harbour.", faction])
        return _path("FACTION_PORT_DATA", len(objects["FACTION_PORT_DATA"]) - 1)
    if entity_type == "land_polygon":
        rx, ry = 430.0, 290.0
        polygon = [[x + math.cos(index * math.tau / 16) * rx, y + math.sin(index * math.tau / 16) * ry] for index in range(16)]
        objects.setdefault("BASE_LAND_POLYGONS", []).append(polygon)
        return _path("BASE_LAND_POLYGONS", len(objects["BASE_LAND_POLYGONS"]) - 1)
    if entity_type == "island_group":
        objects.setdefault("MULTI_PORT_ISLAND_GROUPS", []).append({"name": name, "center": [x, y], "radius": [720.0, 520.0], "ports": [], "outline": multi_port_polygon(x, y, 720.0, 520.0, len(objects.get("MULTI_PORT_ISLAND_GROUPS", [])))})
        return _path("MULTI_PORT_ISLAND_GROUPS", len(objects["MULTI_PORT_ISLAND_GROUPS"]) - 1)
    if entity_type == "scattered_cay":
        objects.setdefault("SCATTERED_CAY_ANCHORS", []).append([x, y])
        return _path("SCATTERED_CAY_ANCHORS", len(objects["SCATTERED_CAY_ANCHORS"]) - 1)
    if entity_type == "shoal":
        return create_shoal_anchor(objects, (x, y), name)
    if entity_type == "treasure_site":
        polygon = [[x + math.cos(index * math.tau / 10) * 120, y + math.sin(index * math.tau / 10) * 90] for index in range(10)]
        row = [f"new_treasure_{serial}", name, polygon, x, y, x - 100, y - 100,
               "A New Chart", "A newly charted island holds an undiscovered secret.",
               "Three marks on the chart point to the hidden chest.", ["The northern beach", "The old palm", "The reef pool"], 0, 100, "A silver compass"]
        objects.setdefault("STARTING_TREASURE_DATA", []).append(row)
        return _path("STARTING_TREASURE_DATA", len(objects["STARTING_TREASURE_DATA"]) - 1)
    if entity_type == "shipwreck":
        row = [f"new_wreck_{serial}", name, x, y, 0, "merchant vessel", "A vessel lost at sea",
               "The wreck rests beneath the water, its cargo still partly intact.",
               "The timbers are unstable and must be approached with care.", 1, 50, 100, "A recovered ship's seal", 0.1]
        objects.setdefault("SHIPWRECK_DATA", []).append(row)
        return _path("SHIPWRECK_DATA", len(objects["SHIPWRECK_DATA"]) - 1)
    if entity_type == "region_label":
        objects.setdefault("REGION_MAP_LABEL_DATA", []).append({"label": region.upper(), "region": region, "fallback": [x, y], "offset": [0, 0]})
        return _path("REGION_MAP_LABEL_DATA", len(objects["REGION_MAP_LABEL_DATA"]) - 1)
    if entity_type == "starting_port":
        row = [name, x, y, x, y - 120, 90.0, "A newly charted starting harbour.", region, faction]
        objects.setdefault("STARTING_PORT_DATA", []).append(row)
        return _path("STARTING_PORT_DATA", len(objects["STARTING_PORT_DATA"]) - 1)
    return None



def add_port_to_island(objects, feature, name, position, serial=1):
    if not feature or feature.get("kind") not in {"regional_island", "island_group", "land_polygon", "scattered_cay", "treasure_site"}:
        raise ValueError("Select an island before adding a port.")
    x, y = float(position[0]), float(position[1])
    island_kind = feature["kind"]
    island_polygon = feature.get("geometry") or []
    if island_kind == "island_group":
        group_index = int(feature["path"][-1])
        group = objects["MULTI_PORT_ISLAND_GROUPS"][group_index]
        cx, cy = _xy(group["center"])
        rx, ry = _xy(group["radius"])
    else:
        cx, cy = _polygon_center(island_polygon) if island_polygon else (x, y)
        bounds = _polygon_bounds(island_polygon) if island_polygon else None
        rx = max(180.0, (bounds[2] - bounds[0]) * 0.5) if bounds else 720.0
        ry = max(140.0, (bounds[3] - bounds[1]) * 0.5) if bounds else 520.0
        group = {"name": feature["label"], "center": [cx, cy], "radius": [rx, ry], "ports": [], "outline": [[float(px), float(py)] for px, py in island_polygon]}
        groups = objects.setdefault("MULTI_PORT_ISLAND_GROUPS", [])
        groups.append(group)
        group_index = len(groups) - 1
        if island_kind == "land_polygon":
            polygon_index = int(feature["path"][-1])
            del objects["BASE_LAND_POLYGONS"][polygon_index]
            names = objects.get("ISLAND_NAMES", {})
            if isinstance(names, dict):
                names.pop(str(polygon_index), None)
        elif island_kind == "scattered_cay":
            cay_index = int(feature["path"][-1])
            del objects["SCATTERED_CAY_ANCHORS"][cay_index]
        elif island_kind == "regional_island":
            port_name = feature["label"]
            layout = objects.setdefault("SINGLE_PORT_LAYOUT", {}).setdefault(port_name, {})
            layout["outline"] = [[float(px), float(py)] for px, py in island_polygon]
            group["ports"].append([port_name, float(layout.get("bearing", 0.0))])
    faction_names = objects.get("FACTION_NAMES", [])
    faction = objects.get("FACTION_SETTINGS", {}).get("DEFAULT_FACTION", faction_names[0] if faction_names else "Independent")
    region = feature.get("meta", {}).get("region") or objects.get("DEFAULT_WORLD_REGION", "New Region")
    row = [name, x, y, region, "A newly charted harbour."]
    objects.setdefault("REGIONAL_PORT_DATA", []).append(row)
    objects.setdefault("REGIONAL_PORT_FACTIONS", {})[name] = faction
    objects.setdefault("PORT_SERVICE_DATA", {})[name] = {
        "faction": faction, "prosperity": 50, "cannon_count": 0,
        "services": {key: False for key in objects.get("PORT_SERVICE_CONFIG", {}).get("PORT_SERVICE_KEYS", [])},
        "shipyards": [], "outfitter_categories": [],
    }
    bearing = math.degrees(math.atan2(y - cy, x - cx))
    group.setdefault("ports", []).append([name, bearing])
    return _path("MULTI_PORT_ISLAND_GROUPS", group_index, "ports", len(group["ports"]) - 1)


def delete_feature(objects, feature):
    kind = feature["kind"]
    path = feature.get("path")
    if kind == "starting_position":
        return
    if kind == "shoal" and feature.get("meta", {}).get("generated") and not path:
        objects["REEF_TARGET_COUNT"] = max(0, int(objects.get("REEF_TARGET_COUNT", 0)) - 1)
        return
    if not path:
        return
    if kind in {"regional_port", "regional_island", "group_port", "faction_port", "starting_port"}:
        name = feature["label"]
        _remove_named_port(objects, name)
        return
    if kind == "shoal":
        index = int(path[-1])
        del objects["REEF_ANCHORS"][index]
        outlines = objects.get("REEF_OUTLINES", {})
        if isinstance(outlines, dict):
            outlines.pop(str(index), None)
            objects["REEF_OUTLINES"] = {str(int(key) - 1 if int(key) > index else int(key)): value
                                         for key, value in outlines.items() if str(key).lstrip("-").isdigit()}
        objects["REEF_TARGET_COUNT"] = max(0, int(objects.get("REEF_TARGET_COUNT", 0)) - 1)
        name_index = int(path[-1])
        names = objects.get("REEF_NAMES", [])
        if 0 <= name_index < len(names):
            del names[name_index]
        return
    if kind == "land_polygon":
        objects.get("ISLAND_NAMES", {}).pop(str(path[-1]), None)
    if kind == "scattered_cay":
        index = int(path[-1])
        for mapping_key in ("SCATTERED_CAY_NAMES", "SCATTERED_CAY_OUTLINES"):
            mapping = objects.get(mapping_key, {})
            if isinstance(mapping, dict):
                mapping.pop(str(index), None)
                objects[mapping_key] = {str(int(key) - 1 if int(key) > index else int(key)): value
                                        for key, value in mapping.items() if str(key).lstrip("-").isdigit()}
    parent = _get(objects, path[:-1])
    key = path[-1]
    if isinstance(parent, list):
        del parent[int(key)]
    elif isinstance(parent, dict):
        del parent[key]


def _remove_named_port(objects, name):
    for key in ("REGIONAL_PORT_DATA", "FACTION_PORT_DATA", "STARTING_PORT_DATA"):
        objects[key] = [row for row in objects.get(key, []) if not row or row[0] != name]
    objects.get("REGIONAL_PORT_FACTIONS", {}).pop(name, None)
    objects.get("PORT_SERVICE_DATA", {}).pop(name, None)
    objects.get("SINGLE_PORT_LAYOUT", {}).pop(name, None)
    objects.get("PORT_GREETING_TEXT", {}).pop(name, None)
    objects.get("PORT_NEWS_TEXT", {}).pop(name, None)
    for group in objects.get("MULTI_PORT_ISLAND_GROUPS", []):
        if isinstance(group, dict):
            group["ports"] = [entry for entry in group.get("ports", []) if not entry or entry[0] != name]
    if objects.get("DEFAULT_STARTING_PORT") == name or objects.get("STARTING_PORT_NAME") == name:
        alternatives = objects.get("REGIONAL_PORT_DATA", [])
        replacement = alternatives[0][0] if alternatives else ""
        objects["DEFAULT_STARTING_PORT"] = replacement
        objects["STARTING_PORT_NAME"] = replacement


def duplicate_feature(objects, feature, offset=250.0):
    kind = feature["kind"]
    path = feature.get("path")
    if kind == "starting_position":
        return None
    if kind == "shoal" and not path:
        position = feature.get("position") or (0.0, 0.0)
        name = _unique_name(objects, str(feature.get("label", "Shoal")) + " Copy")
        return create_shoal_anchor(objects, (position[0] + offset, position[1] + offset), name)
    if not path:
        return None
    value = _get(objects, path)
    cloned = __import__("copy").deepcopy(value)
    if kind in {"regional_port", "regional_island"}:
        cloned[0] = _unique_name(objects, str(cloned[0]) + " Copy")
        cloned[1] = float(cloned[1]) + offset
        cloned[2] = float(cloned[2]) + offset
        objects["REGIONAL_PORT_DATA"].append(cloned)
        objects.setdefault("REGIONAL_PORT_FACTIONS", {})[cloned[0]] = objects.get("REGIONAL_PORT_FACTIONS", {}).get(value[0], "")
        if value[0] in objects.get("PORT_SERVICE_DATA", {}):
            objects["PORT_SERVICE_DATA"][cloned[0]] = __import__("copy").deepcopy(objects["PORT_SERVICE_DATA"][value[0]])
        for key in ("SINGLE_PORT_LAYOUT", "PORT_GREETING_TEXT", "PORT_NEWS_TEXT"):
            if value[0] in objects.get(key, {}):
                objects[key][cloned[0]] = __import__("copy").deepcopy(objects[key][value[0]])
        return _path("REGIONAL_PORT_DATA", len(objects["REGIONAL_PORT_DATA"]) - 1)
    if kind == "group_port":
        group_index = int(feature["move"]["group_index"])
        port_index = int(feature["move"]["port_index"])
        name = _unique_name(objects, str(cloned[0]) + " Copy")
        cloned[0] = name
        objects["MULTI_PORT_ISLAND_GROUPS"][group_index]["ports"].append(cloned)
        source = next((row for row in objects.get("REGIONAL_PORT_DATA", []) if row and row[0] == feature["label"]), None)
        faction_source = next((row for row in objects.get("FACTION_PORT_DATA", []) if row and row[0] == feature["label"]), None)
        if source:
            new_row = __import__("copy").deepcopy(source)
            new_row[0] = name
            objects["REGIONAL_PORT_DATA"].append(new_row)
            faction = objects.get("REGIONAL_PORT_FACTIONS", {}).get(feature["label"], "")
            objects.setdefault("REGIONAL_PORT_FACTIONS", {})[name] = faction
        elif faction_source:
            new_row = __import__("copy").deepcopy(faction_source)
            new_row[0] = name
            objects.setdefault("FACTION_PORT_DATA", []).append(new_row)
        for key in ("PORT_SERVICE_DATA", "PORT_GREETING_TEXT", "PORT_NEWS_TEXT"):
            if feature["label"] in objects.get(key, {}):
                objects[key][name] = __import__("copy").deepcopy(objects[key][feature["label"]])
        return _path("MULTI_PORT_ISLAND_GROUPS", group_index, "ports", len(objects["MULTI_PORT_ISLAND_GROUPS"][group_index]["ports"]) - 1)
    if kind == "faction_port":
        cloned[0] = _unique_name(objects, str(cloned[0]) + " Copy")
        cloned[1] = float(cloned[1]) + offset
        cloned[2] = float(cloned[2]) + offset
        objects["FACTION_PORT_DATA"].append(cloned)
        for key in ("PORT_SERVICE_DATA", "PORT_GREETING_TEXT", "PORT_NEWS_TEXT"):
            if value[0] in objects.get(key, {}):
                objects[key][cloned[0]] = __import__("copy").deepcopy(objects[key][value[0]])
        return _path("FACTION_PORT_DATA", len(objects["FACTION_PORT_DATA"]) - 1)
    if kind == "land_polygon":
        cloned = [[float(point[0]) + offset, float(point[1]) + offset] for point in cloned]
        objects["BASE_LAND_POLYGONS"].append(cloned)
        return _path("BASE_LAND_POLYGONS", len(objects["BASE_LAND_POLYGONS"]) - 1)
    if kind == "island_group":
        cloned["name"] = _unique_name(objects, str(cloned.get("name", "Island")) + " Copy")
        cloned["center"] = [float(cloned["center"][0]) + offset, float(cloned["center"][1]) + offset]
        cloned["ports"] = []
        objects["MULTI_PORT_ISLAND_GROUPS"].append(cloned)
        return _path("MULTI_PORT_ISLAND_GROUPS", len(objects["MULTI_PORT_ISLAND_GROUPS"]) - 1)
    parent = _get(objects, path[:-1])
    if isinstance(parent, list):
        if kind == "scattered_cay":
            cloned[0] += offset
            cloned[1] += offset
        elif kind == "starting_port":
            cloned[0] = _unique_name(objects, str(cloned[0]) + " Copy")
            for x_index, y_index in ((1, 2), (3, 4)):
                cloned[x_index] = float(cloned[x_index]) + offset
                cloned[y_index] = float(cloned[y_index]) + offset
            objects.setdefault("STARTING_PORT_DATA", []).append(cloned)
            return _path("STARTING_PORT_DATA", len(objects["STARTING_PORT_DATA"]) - 1)
        elif kind == "shoal":
            return create_shoal_anchor(objects, (float(cloned[0]) + offset, float(cloned[1]) + offset),
                                       _unique_name(objects, str(feature["label"]) + " Copy"))
        elif kind == "shipwreck":
            cloned[0] = _unique_name(objects, str(cloned[0]) + "_copy")
            cloned[1] = str(cloned[1]) + " Copy"
            cloned[2] += offset
            cloned[3] += offset
        elif kind == "treasure_site":
            cloned[0] = _unique_name(objects, str(cloned[0]) + "_copy")
            cloned[1] = str(cloned[1]) + " Copy"
            cloned[2] = [[p[0] + offset, p[1] + offset] for p in cloned[2]]
            for i in (3, 5):
                cloned[i] += offset
            for i in (4, 6):
                cloned[i] += offset
        elif kind == "region_label":
            cloned["label"] = str(cloned.get("label", "Region")) + " Copy"
            if cloned.get("fallback"):
                cloned["fallback"] = [cloned["fallback"][0] + offset, cloned["fallback"][1] + offset]
        parent.append(cloned)
        return path[:-1] + (len(parent) - 1,)
    return None


def rename_port(objects, old_name, new_name):
    new_name = str(new_name).strip()
    if not new_name:
        raise ValueError("Port names cannot be empty.")
    if old_name == new_name:
        return
    other_names = set()
    for key in ("REGIONAL_PORT_DATA", "FACTION_PORT_DATA", "STARTING_PORT_DATA"):
        other_names.update(str(row[0]) for row in objects.get(key, []) if isinstance(row, list) and row and row[0] != old_name)
    if new_name in other_names:
        raise ValueError(f"A port named {new_name!r} already exists.")
    for key in ("REGIONAL_PORT_DATA", "FACTION_PORT_DATA", "STARTING_PORT_DATA"):
        for row in objects.get(key, []):
            if isinstance(row, list) and row and row[0] == old_name:
                row[0] = new_name
    for key in ("REGIONAL_PORT_FACTIONS", "PORT_SERVICE_DATA", "SINGLE_PORT_LAYOUT", "PORT_GREETING_TEXT", "PORT_NEWS_TEXT"):
        mapping = objects.get(key, {})
        if old_name in mapping:
            mapping[new_name] = mapping.pop(old_name)
    for group in objects.get("MULTI_PORT_ISLAND_GROUPS", []):
        if isinstance(group, dict):
            for entry in group.get("ports", []):
                if isinstance(entry, list) and entry and entry[0] == old_name:
                    entry[0] = new_name
    for key in ("STARTING_PORT_NAME", "DEFAULT_STARTING_PORT"):
        if objects.get(key) == old_name:
            objects[key] = new_name


def _unique_name(objects, candidate):
    known = set()
    for key in ("REGIONAL_PORT_DATA", "FACTION_PORT_DATA", "STARTING_PORT_DATA"):
        known.update(str(row[0]) for row in objects.get(key, []) if isinstance(row, list) and row)
    base = candidate
    suffix = 2
    while candidate in known:
        candidate = f"{base} {suffix}"
        suffix += 1
    return candidate


def port_property_bundle(objects, name):
    regional = next((row for row in objects.get("REGIONAL_PORT_DATA", []) if row and row[0] == name), None)
    faction = next((row for row in objects.get("FACTION_PORT_DATA", []) if row and row[0] == name), None)
    starting = next((row for row in objects.get("STARTING_PORT_DATA", []) if row and row[0] == name), None)
    return {
        "regional_port_record": regional,
        "faction_port_record": faction,
        "starting_port_record": starting,
        "faction_assignment": objects.get("REGIONAL_PORT_FACTIONS", {}).get(name),
        "service_profile": objects.get("PORT_SERVICE_DATA", {}).get(name),
        "single_port_layout": objects.get("SINGLE_PORT_LAYOUT", {}).get(name),
    }


def apply_port_property_bundle(objects, name, bundle):
    for bundle_key, object_key in (("regional_port_record", "REGIONAL_PORT_DATA"),
                                   ("faction_port_record", "FACTION_PORT_DATA"),
                                   ("starting_port_record", "STARTING_PORT_DATA")):
        row = bundle.get(bundle_key)
        rows = objects.setdefault(object_key, [])
        index = next((i for i, existing in enumerate(rows) if existing and existing[0] == name), None)
        if row is None:
            if index is not None:
                del rows[index]
        elif index is None:
            rows.append(row)
        else:
            rows[index] = row
    assignment = bundle.get("faction_assignment")
    if assignment is None:
        objects.setdefault("REGIONAL_PORT_FACTIONS", {}).pop(name, None)
    else:
        objects.setdefault("REGIONAL_PORT_FACTIONS", {})[name] = assignment
    for bundle_key, object_key in (("service_profile", "PORT_SERVICE_DATA"), ("single_port_layout", "SINGLE_PORT_LAYOUT")):
        value = bundle.get(bundle_key)
        if value is None:
            objects.setdefault(object_key, {}).pop(name, None)
        else:
            objects.setdefault(object_key, {})[name] = value
