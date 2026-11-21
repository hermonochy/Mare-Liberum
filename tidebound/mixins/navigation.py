import heapq
import math

from ..common import *


class NavigationMixin:
    def navigation_obstacles(self):
        land = getattr(self, "land", [])
        reefs = getattr(self, "reefs", [])
        walls = getattr(self, "harbour_wall_polygons", [])
        sites = [site.polygon for site in getattr(self, "treasure_sites", []) if getattr(site, "revealed", False)]
        key = (
            id(land), len(land),
            tuple(id(polygon) for polygon in sites),
            tuple(id(reef.polygon) for reef in reefs),
            id(walls), len(walls),
        )
        if getattr(self, "_navigation_obstacle_key", None) == key:
            return self._navigation_obstacle_cache
        obstacles = []
        for polygon in land + sites + list(walls):
            obstacles.append((polygon, polygon_bounds(polygon), "land"))
        for reef in reefs:
            obstacles.append((reef.polygon, reef.bounds, "reef"))
        grid_size = 720.0
        obstacle_grid = {}
        for obstacle in obstacles:
            bounds = obstacle[1]
            min_cell_x = math.floor(bounds[0] / grid_size)
            max_cell_x = math.floor(bounds[2] / grid_size)
            min_cell_y = math.floor(bounds[1] / grid_size)
            max_cell_y = math.floor(bounds[3] / grid_size)
            for cell_x in range(min_cell_x, max_cell_x + 1):
                for cell_y in range(min_cell_y, max_cell_y + 1):
                    obstacle_grid.setdefault((cell_x, cell_y), []).append(obstacle)
        self._navigation_obstacle_key = key
        self._navigation_obstacle_cache = obstacles
        self._navigation_obstacle_grid = obstacle_grid
        self._navigation_obstacle_grid_size = grid_size
        return obstacles

    def _navigation_obstacle_candidates(self, x, y, clearance, obstacles):
        if obstacles is not getattr(self, "_navigation_obstacle_cache", None):
            return obstacles
        grid = getattr(self, "_navigation_obstacle_grid", None)
        if not grid:
            return obstacles
        cell_size = self._navigation_obstacle_grid_size
        min_x = math.floor((x - clearance) / cell_size)
        max_x = math.floor((x + clearance) / cell_size)
        min_y = math.floor((y - clearance) / cell_size)
        max_y = math.floor((y + clearance) / cell_size)
        candidates = []
        seen = set()
        for cell_x in range(min_x, max_x + 1):
            for cell_y in range(min_y, max_y + 1):
                for obstacle in grid.get((cell_x, cell_y), ()):
                    identity = id(obstacle[0])
                    if identity not in seen:
                        seen.add(identity)
                        candidates.append(obstacle)
        return candidates

    def _navigation_point_clear(self, x, y, clearance, obstacles):
        for polygon, bounds, _ in self._navigation_obstacle_candidates(x, y, clearance, obstacles):
            if (x < bounds[0] - clearance or x > bounds[2] + clearance
                    or y < bounds[1] - clearance or y > bounds[3] + clearance):
                continue
            if point_in_polygon((x, y), polygon):
                return False
            _, distance = nearest_polygon_edge(x, y, polygon)
            if distance < clearance:
                return False
        return True

    def _navigation_segment_clear(self, start, end, clearance, obstacles):
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        length = math.hypot(dx, dy)
        steps = max(1, int(math.ceil(length / max(32.0, clearance * 0.72))))
        for index in range(1, steps + 1):
            amount = index / steps
            if not self._navigation_point_clear(start[0] + dx * amount, start[1] + dy * amount, clearance, obstacles):
                return False
        return True

    def _navigation_nearest_clear_cell(self, target, origin_x, origin_y, cell, width, height, clearance, obstacles, max_ring=8):
        tx = int(round((target[0] - origin_x) / cell))
        ty = int(round((target[1] - origin_y) / cell))
        candidates = []
        for ring in range(max_ring + 1):
            for dx in range(-ring, ring + 1):
                for dy in range(-ring, ring + 1):
                    if max(abs(dx), abs(dy)) != ring:
                        continue
                    gx, gy = tx + dx, ty + dy
                    if gx < 0 or gy < 0 or gx >= width or gy >= height:
                        continue
                    x = origin_x + gx * cell
                    y = origin_y + gy * cell
                    distance = math.hypot(x - target[0], y - target[1])
                    if distance <= cell * (max_ring + 0.8) and self._navigation_point_clear(x, y, clearance, obstacles):
                        candidates.append((distance, gx, gy))
            if candidates:
                _, gx, gy = min(candidates)
                return gx, gy
        return None

    def _navigation_plan(self, start, target, clearance, horizon=2700.0, expanded=False):
        obstacles = self.navigation_obstacles()
        dx = target[0] - start[0]
        dy = target[1] - start[1]
        distance = math.hypot(dx, dy)
        if distance < 1.0:
            return []
        direction_x = dx / distance
        direction_y = dy / distance
        local_distance = min(distance, horizon)
        local_goal = (start[0] + direction_x * local_distance, start[1] + direction_y * local_distance)
        if distance <= horizon:
            local_goal = target
        if not self._navigation_point_clear(local_goal[0], local_goal[1], clearance, obstacles):
            found = None
            upper = min(distance, local_distance + 3000.0)
            for along in range(int(local_distance + 160.0), int(upper) + 1, 160):
                candidate = (start[0] + direction_x * along, start[1] + direction_y * along)
                if self._navigation_point_clear(candidate[0], candidate[1], clearance, obstacles):
                    found = candidate
                    break
            if found is None:
                alternatives = []
                for offset in (-105, -75, -50, 50, 75, 105, 145, -145, 180):
                    angle = math.atan2(direction_y, direction_x) + math.radians(offset)
                    candidate = (start[0] + math.cos(angle) * local_distance,
                                 start[1] + math.sin(angle) * local_distance)
                    if self._navigation_point_clear(candidate[0], candidate[1], clearance, obstacles):
                        progress = math.hypot(target[0] - candidate[0], target[1] - candidate[1])
                        alternatives.append((progress + abs(offset) * 2.4, candidate))
                if alternatives:
                    found = min(alternatives, key=lambda item: item[0])[1]
            if found is not None:
                local_goal = found

        margin = 1450.0 if expanded else 1050.0
        cell = 72.0 if distance < 900.0 else (96.0 if distance < 1850.0 else 126.0)
        min_x = min(start[0], local_goal[0]) - margin
        min_y = min(start[1], local_goal[1]) - margin
        max_x = max(start[0], local_goal[0]) + margin
        max_y = max(start[1], local_goal[1]) + margin
        width = int(math.ceil((max_x - min_x) / cell)) + 1
        height = int(math.ceil((max_y - min_y) / cell)) + 1
        if width * height > 10500:
            cell *= math.sqrt((width * height) / 10500.0)
            width = int(math.ceil((max_x - min_x) / cell)) + 1
            height = int(math.ceil((max_y - min_y) / cell)) + 1
        start_cell = (int(round((start[0] - min_x) / cell)), int(round((start[1] - min_y) / cell)))
        goal_cell = self._navigation_nearest_clear_cell(
            local_goal, min_x, min_y, cell, width, height, clearance, obstacles, max_ring=9
        )
        if goal_cell is None:
            return None

        clear_cache = {}

        def clear(gx, gy):
            if gx < 0 or gy < 0 or gx >= width or gy >= height:
                return False
            key = (gx, gy)
            result = clear_cache.get(key)
            if result is None:
                px = min_x + gx * cell
                py = min_y + gy * cell
                result = self._navigation_point_clear(px, py, clearance, obstacles)
                clear_cache[key] = result
            return result

        sx, sy = start_cell
        if not (0 <= sx < width and 0 <= sy < height):
            return None
        if not clear(sx, sy):
            nearby = self._navigation_nearest_clear_cell(start, min_x, min_y, cell, width, height,
                                                          clearance, obstacles, max_ring=4)
            if nearby is None:
                return None
            sx, sy = nearby

        goal_x, goal_y = goal_cell
        if (sx, sy) == (goal_x, goal_y):
            return [(local_goal[0], local_goal[1])]

        directions = ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
                      (1, 1, 1.41421356237), (1, -1, 1.41421356237),
                      (-1, 1, 1.41421356237), (-1, -1, 1.41421356237))

        def heuristic(gx, gy):
            return math.hypot(goal_x - gx, goal_y - gy)

        start_node = (sx, sy)
        frontier = [(heuristic(sx, sy), 0.0, start_node)]
        came_from = {}
        cost_so_far = {start_node: 0.0}
        found = False
        expansions = 0
        while frontier and expansions < 16000:
            _, current_cost, current = heapq.heappop(frontier)
            if current == goal_cell:
                found = True
                break
            if current_cost > cost_so_far.get(current, float("inf")) + 1e-9:
                continue
            expansions += 1
            cx, cy = current
            for ox, oy, step_cost in directions:
                nx, ny = cx + ox, cy + oy
                if not clear(nx, ny):
                    continue
                if ox and oy and (not clear(cx + ox, cy) or not clear(cx, cy + oy)):
                    continue
                next_node = (nx, ny)
                new_cost = current_cost + step_cost
                if new_cost >= cost_so_far.get(next_node, float("inf")):
                    continue
                cost_so_far[next_node] = new_cost
                came_from[next_node] = current
                heapq.heappush(frontier, (new_cost + heuristic(nx, ny), new_cost, next_node))

        if not found:
            return None
        cells = []
        node = goal_cell
        while node != start_node:
            cells.append(node)
            node = came_from.get(node)
            if node is None:
                return None
        cells.reverse()
        raw_path = [(min_x + gx * cell, min_y + gy * cell) for gx, gy in cells]
        smoothed = []
        anchor = start
        index = 0
        while index < len(raw_path):
            best_index = index
            for candidate_index in range(len(raw_path) - 1, index - 1, -1):
                if self._navigation_segment_clear(anchor, raw_path[candidate_index], clearance, obstacles):
                    best_index = candidate_index
                    break
            smoothed.append(raw_path[best_index])
            anchor = raw_path[best_index]
            index = best_index + 1
        if smoothed and math.hypot(smoothed[-1][0] - local_goal[0], smoothed[-1][1] - local_goal[1]) > cell:
            if self._navigation_segment_clear(smoothed[-1], local_goal, clearance, obstacles):
                smoothed.append(local_goal)
        return smoothed

    def _navigation_fallback_heading(self, x, y, desired_heading, clearance, lookahead=1500.0):
        obstacles = self.navigation_obstacles()
        best_heading = desired_heading % 360.0
        best_score = float("inf")
        offsets = (0, -15, 15, -30, 30, -45, 45, -60, 60, -78, 78, -100, 100, -125, 125, -155, 155, 180)
        for offset in offsets:
            heading = (desired_heading + offset) % 360.0
            angle = math.radians(heading)
            obstruction = 0.0
            sample_step = max(48.0, min(88.0, clearance * 0.65))
            travelled = sample_step
            while travelled < lookahead:
                px = x + math.cos(angle) * travelled
                py = y + math.sin(angle) * travelled
                if not self._navigation_point_clear(px, py, clearance, obstacles):
                    obstruction = 1350.0 + (lookahead - travelled) * 1.6
                    break
                travelled += sample_step
            if obstruction == 0.0:
                px = x + math.cos(angle) * lookahead
                py = y + math.sin(angle) * lookahead
                if not self._navigation_point_clear(px, py, clearance, obstacles):
                    obstruction = 1350.0
            score = abs(offset) * 2.0 + obstruction
            if score < best_score:
                best_score = score
                best_heading = heading
        return best_heading

    def navigation_heading_for_vessel(self, vessel, target_x, target_y, dt, clearance=90.0,
                                      horizon=2700.0, repath_interval=1.7):
        x = float(vessel.x if vessel is not self else self.ship_x)
        y = float(vessel.y if vessel is not self else self.ship_y)
        target_x = float(target_x)
        target_y = float(target_y)
        distance = math.hypot(target_x - x, target_y - y)
        if distance < 1.0:
            return getattr(vessel, "heading", self.ship_heading)

        simulation_speed = max(1.0, min(16.0, float(getattr(self, "simulation_speed", 1.0))))
        timer = max(0.0, float(getattr(vessel, "_navigation_repath_timer", 0.0)) - max(0.0, dt) / simulation_speed)
        last_goal = getattr(vessel, "_navigation_goal", None)
        goal_changed = (last_goal is None or math.hypot(target_x - last_goal[0], target_y - last_goal[1]) > 260.0)
        route = list(getattr(vessel, "_navigation_route", []))
        route_failed = bool(getattr(vessel, "_navigation_route_failed", False))
        clearance = max(38.0, float(clearance))
        while route and math.hypot(route[0][0] - x, route[0][1] - y) < max(78.0, clearance * 0.82):
            route.pop(0)

        progress_position = getattr(vessel, "_navigation_progress_position", (x, y))
        progress_timer = float(getattr(vessel, "_navigation_progress_timer", 0.0)) + max(0.0, dt)
        if math.hypot(x - progress_position[0], y - progress_position[1]) >= 34.0:
            progress_position = (x, y)
            progress_timer = 0.0
        stuck = progress_timer >= 5.0 and distance > 260.0
        if goal_changed or timer <= 0.0 or (not route and not route_failed) or stuck:
            plan_horizon = min(max(950.0, horizon + (650.0 if stuck else 0.0)), max(950.0, distance))
            route = self._navigation_plan((x, y), (target_x, target_y), clearance, plan_horizon, expanded=stuck)
            if route is None and not stuck:
                route = self._navigation_plan((x, y), (target_x, target_y), clearance, plan_horizon, expanded=True)
            route_failed = not route
            if route is None:
                route = []
            timer = max(0.55, repath_interval * (0.55 if stuck else 1.0))
            if stuck:
                progress_position = (x, y)
                progress_timer = 0.0
        setattr(vessel, "_navigation_route", route)
        setattr(vessel, "_navigation_route_failed", route_failed)
        setattr(vessel, "_navigation_goal", (target_x, target_y))
        setattr(vessel, "_navigation_repath_timer", timer)
        setattr(vessel, "_navigation_progress_position", progress_position)
        setattr(vessel, "_navigation_progress_timer", progress_timer)

        if route:
            waypoint_x, waypoint_y = route[0]
            return math.degrees(math.atan2(waypoint_y - y, waypoint_x - x)) % 360.0
        desired = math.degrees(math.atan2(target_y - y, target_x - x)) % 360.0
        return self._navigation_fallback_heading(x, y, desired, clearance, lookahead=min(1650.0, distance))

    def navigation_heading_for_course(self, vessel, desired_heading, dt, clearance=90.0,
                                      horizon=1900.0, repath_interval=1.8):
        x = float(vessel.x if vessel is not self else self.ship_x)
        y = float(vessel.y if vessel is not self else self.ship_y)
        angle = math.radians(desired_heading)
        target_x = x + math.cos(angle) * horizon
        target_y = y + math.sin(angle) * horizon
        return self.navigation_heading_for_vessel(
            vessel, target_x, target_y, dt, clearance=clearance,
            horizon=horizon, repath_interval=repath_interval,
        )

    def npc_yielding_heading(self, vessel, desired_heading, target_player=False, target_x=None, target_y=None):
        x = float(vessel.x)
        y = float(vessel.y)
        vx = float(getattr(vessel, "vx", 0.0))
        vy = float(getattr(vessel, "vy", 0.0))
        avoid_x = 0.0
        avoid_y = 0.0
        desired_angle = math.radians(desired_heading)
        desired_x = math.cos(desired_angle)
        desired_y = math.sin(desired_angle)
        player_radius = SHIP_COLLISION_RADII.get(self.current_ship, 34.0)
        distance_to_player = math.hypot(self.ship_x - x, self.ship_y - y)
        if distance_to_player < 620.0:
            other_vx, other_vy = self.ship_vx, self.ship_vy
            rel_x, rel_y = self.ship_x - x, self.ship_y - y
            rel_vx, rel_vy = other_vx - vx, other_vy - vy
            velocity_sq = rel_vx * rel_vx + rel_vy * rel_vy
            closest_time = clamp(-(rel_x * rel_vx + rel_y * rel_vy) / max(1.0, velocity_sq), 0.0, 4.0)
            closest_x = rel_x + rel_vx * closest_time
            closest_y = rel_y + rel_vy * closest_time
            closest_distance = math.hypot(closest_x, closest_y)
            separation = SHIP_COLLISION_RADII.get(getattr(vessel, "ship_type", "Sloop"), 30.0) + player_radius + (205.0 if target_player else 235.0)
            if closest_distance < separation:
                strength = clamp((separation - closest_distance) / separation, 0.0, 1.0)
                if closest_distance < 1.0:
                    closest_x, closest_y = rel_x, rel_y
                    closest_distance = max(1.0, math.hypot(closest_x, closest_y))
                avoid_x -= closest_x / closest_distance * (1.6 + strength * 3.0)
                avoid_y -= closest_y / closest_distance * (1.6 + strength * 3.0)

        for other in getattr(self, "traffic_ships", []):
            if other is vessel or other.hull <= 0:
                continue
            dx = other.x - x
            dy = other.y - y
            distance = math.hypot(dx, dy)
            if distance > 360.0 or distance < 1.0:
                continue
            separation = SHIP_COLLISION_RADII.get(getattr(vessel, "ship_type", "Sloop"), 30.0) + SHIP_COLLISION_RADII.get(other.ship_type, 30.0) + 95.0
            if distance < separation:
                strength = clamp((separation - distance) / separation, 0.0, 1.0)
                avoid_x -= dx / distance * strength * 2.2
                avoid_y -= dy / distance * strength * 2.2

        for other in getattr(self, "pirates", []):
            if other is vessel or other.dead or other.hull <= 0:
                continue
            dx = other.x - x
            dy = other.y - y
            distance = math.hypot(dx, dy)
            if distance > 310.0 or distance < 1.0:
                continue
            separation = SHIP_COLLISION_RADII.get(getattr(vessel, "ship_type", "Sloop"), 30.0) + SHIP_COLLISION_RADII.get(getattr(other, "ship_type", "Sloop"), 30.0) + 75.0
            if distance < separation:
                strength = clamp((separation - distance) / separation, 0.0, 1.0)
                avoid_x -= dx / distance * strength * 1.8
                avoid_y -= dy / distance * strength * 1.8

        if abs(avoid_x) + abs(avoid_y) < 0.05:
            return desired_heading % 360.0
        combined_x = desired_x + avoid_x
        combined_y = desired_y + avoid_y
        if target_x is not None and target_y is not None:
            bearing_x = target_x - x
            bearing_y = target_y - y
            bearing_length = max(1.0, math.hypot(bearing_x, bearing_y))
            direct_progress = max(-0.5, (combined_x * bearing_x + combined_y * bearing_y) / bearing_length)
            if direct_progress < -0.1:
                combined_x += bearing_x / bearing_length * 0.55
                combined_y += bearing_y / bearing_length * 0.55
        yielded_heading = math.degrees(math.atan2(combined_y, combined_x)) % 360.0
        clearance = SHIP_COLLISION_RADII.get(getattr(vessel, "ship_type", "Sloop"), 30.0) + 52.0
        return self._navigation_fallback_heading(x, y, yielded_heading, clearance, lookahead=950.0)
