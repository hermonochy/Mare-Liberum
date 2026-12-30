import math
import random

from .geometry import is_near_polygon_edge, nearest_polygon_edge, point_in_polygon


from .world_data import SETTLEMENT_PROFILES as FACTION_SETTLEMENT_PROFILES, PORT_SETTLEMENT_PROFILES, FACTION_SETTINGS, SETTLEMENT_GENERATION


GENERATION = SETTLEMENT_GENERATION
PORT_GENERATION = GENERATION["ports"]


def _polygon_centroid(polygon):
    area_twice = 0.0
    cx = 0.0
    cy = 0.0
    for index, (x1, y1) in enumerate(polygon):
        x2, y2 = polygon[(index + 1) % len(polygon)]
        cross = x1 * y2 - x2 * y1
        area_twice += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    if abs(area_twice) < GENERATION["polygon_area_epsilon"]:
        return sum(p[0] for p in polygon) / len(polygon), sum(p[1] for p in polygon) / len(polygon)
    return cx / (3.0 * area_twice), cy / (3.0 * area_twice)


def _rotated_rectangle(cx, cy, along, across, length, width):
    half_length = length * 0.5
    half_width = width * 0.5
    return [
        (cx + along[0] * a + across[0] * b, cy + along[1] * a + across[1] * b)
        for a, b in ((-half_length, -half_width), (half_length, -half_width),
                     (half_length, half_width), (-half_length, half_width))
    ]


def _ellipse_polygon(cx, cy, along, across, radius_a, radius_b, count, rng, irregularity=None):
    points = []
    irregularity = GENERATION["ellipse"]["default_irregularity"] if irregularity is None else irregularity
    ellipse_settings = GENERATION["ellipse"]
    phase = rng.uniform(0.0, math.tau)
    for index in range(count):
        angle = math.tau * index / count
        wobble = 1.0 + math.sin(angle * ellipse_settings["wave_frequency"] + phase) * irregularity + rng.uniform(-irregularity * ellipse_settings["random_jitter_scale"], irregularity * ellipse_settings["random_jitter_scale"])
        a = math.cos(angle) * radius_a * wobble
        b = math.sin(angle) * radius_b * wobble
        points.append((cx + along[0] * a + across[0] * b,
                       cy + along[1] * a + across[1] * b))
    return points


def _footprint_is_buildable(points, polygon, coastal_setback):
    for point in points:
        if not point_in_polygon(point, polygon):
            return False
        if is_near_polygon_edge(point[0], point[1], polygon, coastal_setback):
            return False
    return True


def _road_curve(start, end, across, rng, polygon, width_factor=1.0):
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    distance = max(1.0, math.hypot(dx, dy))
    settings = GENERATION["road_curve"]
    base_bend = min(settings["bend_cap"], distance * settings["bend_distance_ratio"]) * width_factor
    for reduction in settings["reductions"]:
        bend = base_bend * reduction
        candidate = [
            start,
            (start[0] + dx * settings["control_points"][0] + across[0] * bend * rng.uniform(-settings["random_bend_scale"], settings["random_bend_scale"]),
             start[1] + dy * settings["control_points"][0] + across[1] * bend * rng.uniform(-settings["random_bend_scale"], settings["random_bend_scale"])),
            (start[0] + dx * settings["control_points"][1] - across[0] * bend * rng.uniform(-settings["random_bend_scale"], settings["random_bend_scale"]),
             start[1] + dy * settings["control_points"][1] - across[1] * bend * rng.uniform(-settings["random_bend_scale"], settings["random_bend_scale"])),
            end,
        ]
        if all(point_in_polygon(point, polygon) for point in candidate):
            return candidate
    return [start, end]


def _town_building_kind(profile, rng, index, target_count):
    if index == target_count // 2:
        return profile["special"]
    roll = rng.random()
    chances = GENERATION["building_kind_chances"]
    if profile["layout"] == "warehouse" and roll < chances["warehouse_layout_warehouse"]:
        return "warehouse"
    if roll < chances["shop"]:
        return "shop"
    if roll < chances["tavern"]:
        return "tavern"
    return "house"


def _distance_to_segment(point, start, end):
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    length_sq = dx * dx + dy * dy
    if length_sq <= 0.001:
        return math.hypot(point[0] - start[0], point[1] - start[1])
    t = max(0.0, min(1.0, ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / length_sq))
    return math.hypot(point[0] - (start[0] + dx * t), point[1] - (start[1] + dy * t))


def _road_candidate(roads, rng, polygon, scale=1.0):
    segments = [(road[index], road[index + 1]) for road in roads for index in range(len(road) - 1)]
    if not segments:
        return None
    start, end = rng.choice(segments)
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = max(1.0, math.hypot(dx, dy))
    settings = GENERATION["road_candidate"]
    t = rng.uniform(*settings["along_range"])
    side = rng.choice(settings["side_options"])
    offset = rng.uniform(*settings["offset_range"]) * scale
    point = (start[0] + dx * t - dy / length * offset * side,
             start[1] + dy * t + dx / length * offset * side)
    if not point_in_polygon(point, polygon):
        return None
    return point, math.atan2(dy, dx)




def _town_center_candidates(center, along, across, polygon, coastal_setback, occupied_towns, radius):
    offsets = [(0, 0)]
    settings = GENERATION["town_center_search"]
    step_size = max(settings["minimum_step"], radius * settings["radius_step"])
    for ring in range(1, settings["maximum_rings"] + 1):
        ring_offsets = []
        for along_steps in range(-ring, ring + 1):
            for across_steps in range(-ring, ring + 1):
                if max(abs(along_steps), abs(across_steps)) != ring:
                    continue
                distance_sq = along_steps * along_steps + across_steps * across_steps
                ring_offsets.append((distance_sq, along_steps, across_steps))
        ring_offsets.sort()
        for _, along_steps, across_steps in ring_offsets:
            offsets.append((along_steps * step_size, across_steps * step_size))
    for along_offset, across_offset in offsets:
        candidate = (
            center[0] + along[0] * along_offset + across[0] * across_offset,
            center[1] + along[1] * along_offset + across[1] * across_offset,
        )
        if not point_in_polygon(candidate, polygon):
            continue
        if is_near_polygon_edge(candidate[0], candidate[1], polygon, coastal_setback):
            continue
        if any(math.hypot(candidate[0] - town[0], candidate[1] - town[1]) < radius + town[2] + settings["spacing_margin"]
               for town in occupied_towns):
            continue
        return candidate
    return center

def build_port_settlements(ports, land_polygons, seed=None):
    settlements = {}
    seed = PORT_GENERATION["default_seed"] if seed is None else seed
    if not land_polygons:
        return settlements

    ports_by_island = {}
    port_islands = {}
    for port_index, port in enumerate(ports):
        island_index = min(
            range(len(land_polygons)),
            key=lambda index: nearest_polygon_edge(port.shore_x, port.shore_y, land_polygons[index])[1],
        )
        port_islands[port.name] = island_index
        ports_by_island.setdefault(island_index, []).append(port)

    occupied_by_island = {}
    occupied_towns = []
    for port_index, port in enumerate(ports):
        island_index = port_islands[port.name]
        polygon = land_polygons[island_index]
        profile = PORT_SETTLEMENT_PROFILES.get(port.name, FACTION_SETTLEMENT_PROFILES.get(port.faction, FACTION_SETTLEMENT_PROFILES[FACTION_SETTINGS["DEFAULT_FACTION"]]))
        rng = random.Random(seed + port_index * PORT_GENERATION["port_seed_stride"] + island_index * PORT_GENERATION["island_seed_stride"])
        centroid = _polygon_centroid(polygon)
        inward_x = centroid[0] - port.shore_x
        inward_y = centroid[1] - port.shore_y
        inward_length = max(1.0, math.hypot(inward_x, inward_y))
        along = (inward_x / inward_length, inward_y / inward_length)
        across = (-along[1], along[0])
        extent_x = max(x for x, _ in polygon) - min(x for x, _ in polygon)
        extent_y = max(y for _, y in polygon) - min(y for _, y in polygon)
        island_scale = max(1.0, min(extent_x, extent_y) * 0.5)
        sibling_ports = ports_by_island[island_index]
        island_share = min(1.0, PORT_GENERATION["island_share_base"] / max(1.0, math.sqrt(len(sibling_ports))))
        variation = rng.uniform(*PORT_GENERATION["variation_range"])
        town_scale = max(PORT_GENERATION["town_scale_limits"][0], min(PORT_GENERATION["town_scale_limits"][1], profile["scale"] * variation * island_share * PORT_GENERATION["town_scale_factor"]))
        span = max(PORT_GENERATION["span_limits"][0], min(PORT_GENERATION["span_limits"][1], island_scale * PORT_GENERATION["span_scale"])) * town_scale
        town_depth = max(PORT_GENERATION["depth_limits"][0], min(PORT_GENERATION["depth_limits"][1], island_scale * PORT_GENERATION["depth_scale"])) * town_scale
        inset = min(inward_length * PORT_GENERATION["inset_max_fraction"], max(PORT_GENERATION["inset_minimum"], town_depth * PORT_GENERATION["inset_depth_fraction"]))
        center = (port.shore_x + along[0] * inset, port.shore_y + along[1] * inset)
        if not point_in_polygon(center, polygon):
            center = centroid
        coastal_setback = max(PORT_GENERATION["coastal_setback_limits"][0], min(PORT_GENERATION["coastal_setback_limits"][1], island_scale * PORT_GENERATION["coastal_setback_scale"]))
        town_radius = max(span, town_depth) * PORT_GENERATION["town_radius_scale"]
        center = _town_center_candidates(center, along, across, polygon, coastal_setback,
                                         occupied_towns, town_radius)
        occupied_towns.append((center[0], center[1], town_radius))

        road_start = (port.shore_x + along[0] * PORT_GENERATION["road_shore_offset"], port.shore_y + along[1] * PORT_GENERATION["road_shore_offset"])
        main_road = _road_curve(road_start, center, across, rng, polygon, PORT_GENERATION["road_width_factor"])
        roads = [main_road]

        plaza_radius_a = min(PORT_GENERATION["plaza_radius_limits"][0], town_depth * PORT_GENERATION["plaza_scale_factors"][0]) * town_scale
        plaza_radius_b = min(PORT_GENERATION["plaza_radius_limits"][1], span * PORT_GENERATION["plaza_scale_factors"][1]) * town_scale
        plaza = _ellipse_polygon(center[0], center[1], along, across,
                                 plaza_radius_a, plaza_radius_b, PORT_GENERATION["plaza_vertex_count"], rng, PORT_GENERATION["plaza_irregularity"])
        if not _footprint_is_buildable(plaza, polygon, coastal_setback * 0.5):
            plaza = []

        target_count = max(1, round(rng.randint(*profile["buildings"]) * PORT_GENERATION["building_count_multiplier"]))
        buildings = []
        occupied_buildings = occupied_by_island.setdefault(island_index, [])
        attempts = 0
        maximum_attempts = target_count * PORT_GENERATION["attempts_per_building"]
        while len(buildings) < target_count and attempts < maximum_attempts:
            attempts += 1
            candidate = _road_candidate(roads, rng, polygon, town_scale)
            if candidate is None:
                continue
            (bx, by), road_angle = candidate
            if is_near_polygon_edge(bx, by, polygon, coastal_setback):
                continue
            delta_x, delta_y = bx - center[0], by - center[1]
            local_a = delta_x * along[0] + delta_y * along[1]
            local_b = delta_x * across[0] + delta_y * across[1]
            if ((local_a / max(1.0, plaza_radius_a + PORT_GENERATION["plaza_exclusion_margin"])) ** 2
                    + (local_b / max(1.0, plaza_radius_b + PORT_GENERATION["plaza_exclusion_margin"])) ** 2) < 1.0:
                continue
            kind = _town_building_kind(profile, rng, len(buildings), target_count)
            if kind in PORT_GENERATION["large_building_kinds"]:
                length = rng.uniform(*PORT_GENERATION["large_building_length"]) * town_scale
                width = rng.uniform(*PORT_GENERATION["large_building_width"]) * town_scale
            elif kind in PORT_GENERATION["public_building_kinds"]:
                length = rng.uniform(*PORT_GENERATION["public_building_length"]) * town_scale
                width = rng.uniform(*PORT_GENERATION["public_building_width"]) * town_scale
            else:
                size_roll = rng.random()
                if size_roll < PORT_GENERATION["small_building_chance"]:
                    length = rng.uniform(*PORT_GENERATION["small_building_length"]) * town_scale
                    width = rng.uniform(*PORT_GENERATION["small_building_width"]) * town_scale
                elif size_roll > PORT_GENERATION["very_large_building_chance"]:
                    length = rng.uniform(*PORT_GENERATION["very_large_building_length"]) * town_scale
                    width = rng.uniform(*PORT_GENERATION["very_large_building_width"]) * town_scale
                else:
                    length = rng.uniform(*PORT_GENERATION["medium_building_length"]) * town_scale
                    width = rng.uniform(*PORT_GENERATION["medium_building_width"]) * town_scale
            rotation = road_angle + rng.uniform(-PORT_GENERATION["building_rotation_variance"], PORT_GENERATION["building_rotation_variance"])
            rotated_along = (math.cos(rotation), math.sin(rotation))
            rotated_across = (-rotated_along[1], rotated_along[0])
            radius = math.hypot(length, width) * 0.55
            if any(math.hypot(bx - item[0], by - item[1]) < radius + item[2] + PORT_GENERATION["building_separation_margin"]
                   for item in occupied_buildings):
                continue
            if any(math.hypot(bx - item["center"][0], by - item["center"][1]) < radius + item["radius"] + PORT_GENERATION["building_separation_margin"]
                   for item in buildings):
                continue
            footprint = _rotated_rectangle(bx, by, rotated_along, rotated_across, length, width)
            if not _footprint_is_buildable(footprint, polygon, coastal_setback):
                continue
            buildings.append({
                "center": (bx, by),
                "footprint": footprint,
                "facade": rng.choice(profile["facades"]),
                "roof": rng.choice(profile["roofs"]),
                "kind": kind,
                "rotation": rotation,
                "radius": radius,
                "size_class": "large" if length > PORT_GENERATION["large_size_class_threshold"] else ("small" if length < PORT_GENERATION["small_size_class_threshold"] else "medium"),
            })
            occupied_buildings.append((bx, by, radius))

        town_wall = []
        if profile["walled"]:
            town_wall = _ellipse_polygon(center[0], center[1], along, across,
                                         town_depth * PORT_GENERATION["town_wall_radius_scale"], span * PORT_GENERATION["town_wall_radius_scale"],
                                         PORT_GENERATION["town_wall_vertex_count"], rng, PORT_GENERATION["town_wall_irregularity"])
            if not all(point_in_polygon(point, polygon) for point in town_wall):
                town_wall = []

        buildings.sort(key=lambda building: building["center"][1])
        settlements[port.name] = {
            "port": port.name,
            "island_index": island_index,
            "faction": port.faction,
            "style": profile["style"],
            "layout": profile["layout"],
            "special": profile["special"],
            "walled": bool(town_wall),
            "center": center,
            "along": along,
            "across": across,
            "town_wall": town_wall,
            "shore": (port.shore_x, port.shore_y),
            "roads": roads,
            "plaza": plaza,
            "buildings": buildings,
            "town_scale": town_scale,
            "span": span,
            "depth": town_depth,
            "coastal_setback": coastal_setback,
            "island_polygon": polygon,
        }
    return settlements
