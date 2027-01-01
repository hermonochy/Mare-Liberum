import heapq
import math
import time
from collections import deque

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
            id(reefs), len(reefs),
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
            if point_in_polygon((x, y), polygon, bounds):
                return False
            _, distance = nearest_polygon_edge(x, y, polygon)
            if distance < clearance:
                return False
        return True

    def _navigation_segment_clear(self, start, end, clearance, obstacles):
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        length = math.hypot(dx, dy)
        steps = max(1, int(math.ceil(length / max(18.0, clearance * 0.42))))
        for index in range(1, steps + 1):
            amount = index / steps
            if not self._navigation_point_clear(start[0] + dx * amount, start[1] + dy * amount, clearance, obstacles):
                return False
        return True

    def _navigation_nearest_clear_cell_steps(self, target, origin_x, origin_y, cell, width, height, clearance, obstacles, max_ring=8):
        tx = int(round((target[0] - origin_x) / cell))
        ty = int(round((target[1] - origin_y) / cell))
        candidates = []
        checked = 0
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
                    checked += 1
                    if checked % 16 == 0:
                        yield None
            if candidates:
                _, gx, gy = min(candidates)
                return gx, gy
        return None

    def _navigation_plan_steps(self, start, target, clearance, horizon=2700.0, expanded=False):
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

        if self._navigation_segment_clear(start, local_goal, clearance, obstacles):
            return [local_goal]

        margin = 2600.0 if expanded else 1450.0
        cell = min(108.0, max(40.0, clearance * 0.90))
        if distance < 900.0:
            cell = min(cell, 58.0)
        elif distance < 1850.0:
            cell = min(cell, 78.0)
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
        goal_cell = yield from self._navigation_nearest_clear_cell_steps(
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
            nearby = yield from self._navigation_nearest_clear_cell_steps(start, min_x, min_y, cell, width, height,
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
        while frontier and expansions < 48000:
            _, current_cost, current = heapq.heappop(frontier)
            if current == goal_cell:
                found = True
                break
            if current_cost > cost_so_far.get(current, float("inf")) + 1e-9:
                continue
            expansions += 1
            if expansions % 64 == 0:
                yield None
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
            candidate_checks = 0
            for candidate_index in range(len(raw_path) - 1, index - 1, -1):
                if self._navigation_segment_clear(anchor, raw_path[candidate_index], clearance, obstacles):
                    best_index = candidate_index
                    break
                candidate_checks += 1
                if candidate_checks % 4 == 0:
                    yield None
            smoothed.append(raw_path[best_index])
            anchor = raw_path[best_index]
            index = best_index + 1
            if index % 2 == 0:
                yield None
        if smoothed and math.hypot(smoothed[-1][0] - local_goal[0], smoothed[-1][1] - local_goal[1]) > cell:
            if self._navigation_segment_clear(smoothed[-1], local_goal, clearance, obstacles):
                smoothed.append(local_goal)
        return smoothed

    def _navigation_plan(self, start, target, clearance, horizon=2700.0, expanded=False):
        task = self._navigation_plan_steps(start, target, clearance, horizon, expanded)
        while True:
            try:
                next(task)
            except StopIteration as result:
                return result.value

    def _navigation_plan_sequence(self, start, target, clearance, horizon, expanded=False):
        route = yield from self._navigation_plan_steps(start, target, clearance, horizon, expanded)
        if route is None:
            expanded_horizon = min(max(horizon + 1700.0, 4800.0), max(1050.0, math.hypot(target[0] - start[0], target[1] - start[1])))
            route = yield from self._navigation_plan_steps(start, target, clearance, expanded_horizon, True)
        return route

    def schedule_navigation_plan(self, vessel, start, target, clearance, horizon, expanded=False, repath_interval=1.7):
        task = self._navigation_plan_sequence(start, target, clearance, horizon, expanded)
        vessel._navigation_task = task
        vessel._navigation_task_goal = target
        vessel._navigation_task_clearance = clearance
        vessel._navigation_task_start = start
        vessel._navigation_task_repath_interval = max(0.72, float(repath_interval) * (0.52 if expanded else 1.0))
        queue = getattr(self, "_navigation_task_queue", None)
        if queue is None:
            queue = self._navigation_task_queue = deque()
        queue.append((vessel, task))
        return task

    def _complete_navigation_plan(self, vessel, task, route):
        if getattr(vessel, "_navigation_task", None) is not task:
            return
        target = getattr(vessel, "_navigation_task_goal", None)
        clearance = float(getattr(vessel, "_navigation_task_clearance", 90.0))
        vessel._navigation_task = None
        vessel._navigation_task_goal = None
        vessel._navigation_repath_timer = max(0.72, float(getattr(vessel, "_navigation_task_repath_interval", 1.7)))
        route_failed = not bool(route)
        route = list(route or ())
        if route_failed and target is not None:
            x = float(vessel.x if vessel is not self else self.ship_x)
            y = float(vessel.y if vessel is not self else self.ship_y)
            fallback_clearance = clearance
            if vessel is self:
                fallback_clearance = min(clearance, SHIP_COLLISION_RADII.get(self.current_ship, PLAYER_RADIUS) + 8.0)
            previous_fallback = getattr(vessel, "_navigation_fallback_course", None)
            fallback_heading = math.degrees(math.atan2(target[1] - y, target[0] - x)) % 360.0
            fallback_heading = self._navigation_fallback_heading(
                x, y, fallback_heading, fallback_clearance,
                lookahead=min(2400.0, max(700.0, math.hypot(target[0] - x, target[1] - y))),
                target_x=target[0], target_y=target[1], preferred_heading=previous_fallback,
            )
            vessel._navigation_fallback_course = fallback_heading
            vessel._navigation_no_safe_heading = fallback_heading is None
        else:
            vessel._navigation_fallback_course = None
            vessel._navigation_no_safe_heading = False
        vessel._navigation_route = route
        vessel._navigation_route_failed = route_failed
        if target is not None:
            vessel._navigation_goal = target
            vessel._navigation_progress_target = route[0] if route else target
            x = float(vessel.x if vessel is not self else self.ship_x)
            y = float(vessel.y if vessel is not self else self.ship_y)
            vessel._navigation_progress_distance = math.hypot(vessel._navigation_progress_target[0] - x, vessel._navigation_progress_target[1] - y)
            vessel._navigation_progress_timer = 0.0

    def process_navigation_tasks(self, budget_seconds=0.0022):
        queue = getattr(self, "_navigation_task_queue", None)
        if not queue:
            return
        deadline = time.perf_counter() + max(0.0002, float(budget_seconds))
        slices = 0
        processed = 0
        while queue and slices < 24 and processed < 64 and time.perf_counter() < deadline:
            vessel, task = queue.popleft()
            processed += 1
            if getattr(vessel, "_navigation_task", None) is not task:
                continue
            if vessel is not self and (getattr(vessel, "dead", False) or getattr(vessel, "hull", 1) <= 0):
                vessel._navigation_task = None
                vessel._navigation_task_goal = None
                continue
            slices += 1
            try:
                next(task)
            except StopIteration as result:
                self._complete_navigation_plan(vessel, task, result.value)
            else:
                queue.append((vessel, task))

    def _navigation_fallback_heading(self, x, y, desired_heading, clearance, lookahead=1500.0,
                                     target_x=None, target_y=None, preferred_heading=None):
        obstacles = self.navigation_obstacles()
        desired_heading %= 360.0
        if target_x is None:
            target_x = x + math.cos(math.radians(desired_heading)) * lookahead
        if target_y is None:
            target_y = y + math.sin(math.radians(desired_heading)) * lookahead
        target_angle = math.atan2(target_y - y, target_x - x)
        offsets = (0, -8, 8, -16, 16, -26, 26, -38, 38, -52, 52, -68, 68,
                   -88, 88, -112, 112, -140, 140, 180)
        best_heading = None
        best_score = float("inf")
        best_distance = 0.0
        sample_step = max(28.0, min(58.0, clearance * 0.42))
        minimum_run = max(96.0, clearance * 2.2)
        target_alignment = abs(angle_difference(math.degrees(target_angle), desired_heading))
        if target_alignment <= 0.5:
            direct_angle = math.radians(desired_heading)
            direct_previous = (x, y)
            direct_travelled = 0.0
            direct_clear = True
            while direct_travelled + sample_step <= lookahead:
                next_distance = direct_travelled + sample_step
                point = (x + math.cos(direct_angle) * next_distance,
                         y + math.sin(direct_angle) * next_distance)
                if not self._navigation_segment_clear(direct_previous, point, clearance, obstacles):
                    direct_clear = False
                    break
                direct_previous = point
                direct_travelled = next_distance
            if direct_clear and direct_travelled >= minimum_run:
                return desired_heading
        for offset in offsets:
            heading = (desired_heading + offset) % 360.0
            angle = math.radians(heading)
            previous = (x, y)
            travelled = 0.0
            while travelled + sample_step <= lookahead:
                next_distance = travelled + sample_step
                point = (x + math.cos(angle) * next_distance,
                         y + math.sin(angle) * next_distance)
                if not self._navigation_segment_clear(previous, point, clearance, obstacles):
                    break
                previous = point
                travelled = next_distance
            if travelled < minimum_run:
                continue
            end_x, end_y = previous
            progress = (end_x - x) * math.cos(target_angle) + (end_y - y) * math.sin(target_angle)
            obstruction_cost = (lookahead - travelled) * 3.2
            progress_cost = max(0.0, lookahead - progress) * 0.72
            turn_cost = abs(offset) * 1.55
            continuity_cost = 0.0
            if preferred_heading is not None:
                continuity_cost = abs(angle_difference(heading, preferred_heading)) * 1.05
            score = obstruction_cost + progress_cost + turn_cost + continuity_cost
            if score < best_score:
                best_score = score
                best_heading = heading
                best_distance = travelled
        if best_heading is None or best_distance < minimum_run:
            return None
        return best_heading

    def invalidate_navigation_route(self, vessel):
        setattr(vessel, "_navigation_task", None)
        setattr(vessel, "_navigation_task_goal", None)
        setattr(vessel, "_navigation_route", [])
        setattr(vessel, "_navigation_route_failed", False)
        setattr(vessel, "_navigation_goal", None)
        setattr(vessel, "_navigation_repath_timer", 0.0)
        setattr(vessel, "_navigation_progress_target", None)
        setattr(vessel, "_navigation_progress_distance", float("inf"))
        setattr(vessel, "_navigation_progress_timer", 0.0)
        setattr(vessel, "_navigation_fallback_course", None)
        setattr(vessel, "_navigation_no_safe_heading", False)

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
        course_mode = bool(getattr(vessel, "_navigation_course_mode", False))
        goal_threshold = 520.0 if course_mode else 260.0
        setattr(vessel, "_navigation_course_mode", False)
        goal_changed = (last_goal is None or math.hypot(target_x - last_goal[0], target_y - last_goal[1]) > goal_threshold)
        route = getattr(vessel, "_navigation_route", [])
        route_failed = bool(getattr(vessel, "_navigation_route_failed", False))
        clearance = max(38.0, float(clearance))
        last_position = getattr(vessel, "_navigation_last_position", (x, y))
        previous_x, previous_y = float(last_position[0]), float(last_position[1])
        while route:
            waypoint_x, waypoint_y = route[0]
            waypoint_distance = math.hypot(waypoint_x - x, waypoint_y - y)
            segment_x = waypoint_x - previous_x
            segment_y = waypoint_y - previous_y
            segment_length_sq = segment_x * segment_x + segment_y * segment_y
            passed = False
            if segment_length_sq > 16.0:
                travelled = (x - previous_x) * segment_x + (y - previous_y) * segment_y
                cross_track = abs((x - previous_x) * segment_y - (y - previous_y) * segment_x) / math.sqrt(segment_length_sq)
                passed = travelled >= segment_length_sq and cross_track <= max(190.0, clearance * 1.8)
            if waypoint_distance <= max(66.0, clearance * 0.72) or passed:
                route.pop(0)
            else:
                break

        progress_target = route[0] if route else (target_x, target_y)
        progress_distance = math.hypot(progress_target[0] - x, progress_target[1] - y)
        previous_progress_target = getattr(vessel, "_navigation_progress_target", None)
        progress_best = float(getattr(vessel, "_navigation_progress_distance", float("inf")))
        progress_timer = float(getattr(vessel, "_navigation_progress_timer", 0.0))
        if (goal_changed or previous_progress_target is None
                or math.hypot(progress_target[0] - previous_progress_target[0],
                              progress_target[1] - previous_progress_target[1]) > 36.0):
            progress_best = progress_distance
            progress_timer = 0.0
        elif progress_distance < progress_best - max(9.0, clearance * 0.055):
            progress_best = progress_distance
            progress_timer = 0.0
        else:
            progress_timer += max(0.0, dt)
        stuck_threshold = 3.6 if vessel is not self else 5.0
        stuck = progress_timer >= stuck_threshold and distance > 240.0

        plan_due = goal_changed or timer <= 0.0 or (not route and not route_failed) or stuck
        active_task = getattr(vessel, "_navigation_task", None)
        active_goal = getattr(vessel, "_navigation_task_goal", None)
        task_goal_changed = active_task is not None and (
            active_goal is None or math.hypot(target_x - active_goal[0], target_y - active_goal[1]) > goal_threshold
        )
        if stuck and active_task is not None:
            setattr(vessel, "_navigation_task", None)
            setattr(vessel, "_navigation_task_goal", None)
            active_task = None
        if plan_due and (active_task is None or task_goal_changed):
            if task_goal_changed:
                setattr(vessel, "_navigation_task", None)
            plan_horizon = min(max(1050.0, horizon + (1900.0 if stuck else 0.0)), max(1050.0, distance))
            if vessel is self:
                route = self._navigation_plan((x, y), (target_x, target_y), clearance, plan_horizon, expanded=stuck)
                if route is None:
                    expanded_horizon = min(max(plan_horizon + 1700.0, 4800.0), max(1050.0, distance))
                    route = self._navigation_plan((x, y), (target_x, target_y), clearance, expanded_horizon, expanded=True)
                route_failed = not route
                route = list(route or ())
                if route_failed:
                    fallback_clearance = min(clearance, SHIP_COLLISION_RADII.get(self.current_ship, PLAYER_RADIUS) + 8.0)
                    fallback_heading = math.degrees(math.atan2(target_y - y, target_x - x)) % 360.0
                    fallback_heading = self._navigation_fallback_heading(
                        x, y, fallback_heading, fallback_clearance,
                        lookahead=min(2400.0, max(700.0, distance)), target_x=target_x, target_y=target_y,
                        preferred_heading=getattr(vessel, "_navigation_fallback_course", None),
                    )
                    vessel._navigation_fallback_course = fallback_heading
                    vessel._navigation_no_safe_heading = fallback_heading is None
                else:
                    vessel._navigation_fallback_course = None
                    vessel._navigation_no_safe_heading = False
                timer = max(0.72, repath_interval * (0.52 if stuck else 1.0))
            else:
                self.schedule_navigation_plan(
                    vessel, (x, y), (target_x, target_y), clearance, plan_horizon,
                    expanded=stuck, repath_interval=repath_interval,
                )
                timer = max(0.72, repath_interval * (0.52 if stuck else 1.0))
            if stuck:
                progress_timer = 0.0
            setattr(vessel, "_navigation_goal", (target_x, target_y))
            progress_target = route[0] if route else (target_x, target_y)
            progress_distance = math.hypot(progress_target[0] - x, progress_target[1] - y)
            target_shift = (previous_progress_target is None or
                            math.hypot(progress_target[0] - previous_progress_target[0],
                                       progress_target[1] - previous_progress_target[1]) > max(220.0, clearance * 1.4))
            if stuck or goal_changed or target_shift:
                progress_timer = 0.0
                progress_best = progress_distance
            else:
                progress_best = min(progress_best, progress_distance)

        setattr(vessel, "_navigation_route", route)
        setattr(vessel, "_navigation_route_failed", route_failed)
        setattr(vessel, "_navigation_goal", (target_x, target_y))
        setattr(vessel, "_navigation_repath_timer", timer)
        setattr(vessel, "_navigation_progress_target", progress_target)
        setattr(vessel, "_navigation_progress_distance", progress_best)
        setattr(vessel, "_navigation_progress_timer", progress_timer)
        setattr(vessel, "_navigation_last_position", (x, y))

        if route:
            aim_x, aim_y = route[0]
            velocity_x = float(getattr(vessel, "vx", self.ship_vx if vessel is self else 0.0))
            velocity_y = float(getattr(vessel, "vy", self.ship_vy if vessel is self else 0.0))
            speed = math.hypot(velocity_x, velocity_y)
            lookahead = clamp(180.0 + speed * 1.25, 220.0, 560.0)
            obstacles = self.navigation_obstacles()
            for waypoint_x, waypoint_y in route[1:]:
                waypoint_distance = math.hypot(waypoint_x - x, waypoint_y - y)
                if waypoint_distance > lookahead:
                    break
                if not self._navigation_segment_clear((x, y), (waypoint_x, waypoint_y), clearance, obstacles):
                    break
                aim_x, aim_y = waypoint_x, waypoint_y
            return math.degrees(math.atan2(aim_y - y, aim_x - x)) % 360.0
        if route_failed:
            fallback_heading = getattr(vessel, "_navigation_fallback_course", None)
            if fallback_heading is not None:
                return float(fallback_heading) % 360.0
            return float(getattr(vessel, "heading", self.ship_heading)) % 360.0
        return math.degrees(math.atan2(target_y - y, target_x - x)) % 360.0

    def navigation_heading_for_course(self, vessel, desired_heading, dt, clearance=90.0,
                                      horizon=1900.0, repath_interval=1.8):
        x = float(vessel.x if vessel is not self else self.ship_x)
        y = float(vessel.y if vessel is not self else self.ship_y)
        previous_course = getattr(vessel, "_navigation_course_heading", None)
        if not isinstance(previous_course, (int, float)) or not math.isfinite(previous_course):
            previous_course = getattr(vessel, "heading", self.ship_heading)
        if not isinstance(previous_course, (int, float)) or not math.isfinite(previous_course):
            previous_course = float(self.ship_heading)
        previous_course = float(previous_course) % 360.0
        if not isinstance(desired_heading, (int, float)) or not math.isfinite(desired_heading):
            desired_heading = previous_course
        else:
            desired_heading = float(desired_heading) % 360.0
        if abs(angle_difference(desired_heading, previous_course)) >= 18.0:
            previous_course = desired_heading
        setattr(vessel, "_navigation_course_heading", previous_course)
        setattr(vessel, "_navigation_course_mode", True)
        angle = math.radians(previous_course)
        target_x = x + math.cos(angle) * horizon
        target_y = y + math.sin(angle) * horizon
        return self.navigation_heading_for_vessel(
            vessel, target_x, target_y, dt, clearance=clearance,
            horizon=horizon, repath_interval=repath_interval,
        )

    def rebuild_npc_spatial_index(self):
        cell_size = 400.0
        cells = {}
        orders = {"traffic": {}, "pirate": {}}
        for group_name, ships in (("traffic", getattr(self, "traffic_ships", ())), ("pirate", getattr(self, "pirates", ()))):
            for index, ship in enumerate(ships):
                if group_name == "traffic":
                    if ship.hull <= 0:
                        continue
                elif ship.dead or ship.hull <= 0:
                    continue
                cell = (int(float(ship.x) // cell_size), int(float(ship.y) // cell_size))
                cells.setdefault(cell, []).append((group_name, ship))
                orders[group_name][id(ship)] = index
        self._npc_spatial_index = cells
        self._npc_spatial_index_orders = orders
        self._npc_spatial_index_cell_size = cell_size

    def nearby_npc_spatial_entries(self, x, y, radius):
        cells = getattr(self, "_npc_spatial_index", None)
        cell_size = getattr(self, "_npc_spatial_index_cell_size", 400.0)
        if cells is None:
            return None
        min_x = int((x - radius) // cell_size)
        max_x = int((x + radius) // cell_size)
        min_y = int((y - radius) // cell_size)
        max_y = int((y + radius) // cell_size)

        occupied = sorted(cell for cell in cells if min_x <= cell[0] <= max_x and min_y <= cell[1] <= max_y)
        return (entry for cell in occupied for entry in cells[cell])

    def nearby_npc_projectile_targets(self, start_x, start_y, end_x, end_y, padding=128.0,
                                      include_pirates=True, include_traffic=True):
        mid_x = (start_x + end_x) * 0.5
        mid_y = (start_y + end_y) * 0.5
        radius = math.hypot(end_x - start_x, end_y - start_y) * 0.5 + padding
        entries = self.nearby_npc_spatial_entries(mid_x, mid_y, radius)
        if entries is None:
            return (
                self.pirates if include_pirates else (),
                self.traffic_ships if include_traffic else (),
            )
        pirates = []
        traffic = []
        for group_name, vessel in entries:
            if group_name == "pirate" and include_pirates:
                pirates.append(vessel)
            elif group_name == "traffic" and include_traffic:
                traffic.append(vessel)
        orders = getattr(self, "_npc_spatial_index_orders", {})
        if include_pirates:
            pirate_order = orders.get("pirate", {})
            pirates.sort(key=lambda vessel: pirate_order.get(id(vessel), 0))
        if include_traffic:
            traffic_order = orders.get("traffic", {})
            traffic.sort(key=lambda vessel: traffic_order.get(id(vessel), 0))
        return pirates, traffic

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
        going_alongside, opponent = self.ship_to_come_alongside(vessel), self.opponent_of(vessel)
        if opponent is not None and not self.keeps_her_distance(vessel, opponent):
            opponent = None
        if distance_to_player < 620.0 and going_alongside is not self:
            other_vx, other_vy = self.ship_vx, self.ship_vy
            rel_x, rel_y = self.ship_x - x, self.ship_y - y
            rel_vx, rel_vy = other_vx - vx, other_vy - vy
            velocity_sq = rel_vx * rel_vx + rel_vy * rel_vy
            closest_time = clamp(-(rel_x * rel_vx + rel_y * rel_vy) / max(1.0, velocity_sq), 0.0, 4.0)
            closest_x = rel_x + rel_vx * closest_time
            closest_y = rel_y + rel_vy * closest_time
            closest_distance = math.hypot(closest_x, closest_y)
            separation = SHIP_COLLISION_RADII.get(getattr(vessel, "ship_type", "Sloop"), 30.0) + player_radius + (60.0 if opponent is self else 205.0 if target_player else 235.0)
            if closest_distance < separation:
                strength = clamp((separation - closest_distance) / separation, 0.0, 1.0)
                if closest_distance < 1.0:
                    closest_x, closest_y = rel_x, rel_y
                    closest_distance = max(1.0, math.hypot(closest_x, closest_y))
                avoid_x -= closest_x / closest_distance * (1.6 + strength * 3.0)
                avoid_y -= closest_y / closest_distance * (1.6 + strength * 3.0)

        nearby_entries = self.nearby_npc_spatial_entries(x, y, 360.0)
        if nearby_entries is None:
            nearby_entries = (
                [("traffic", other) for other in getattr(self, "traffic_ships", ())]
                + [("pirate", other) for other in getattr(self, "pirates", ())]
            )
        for group_name, other in nearby_entries:
            if other is vessel or other is going_alongside or other is opponent:
                continue
            dx = other.x - x
            dy = other.y - y
            distance = math.hypot(dx, dy)
            if distance < 1.0:
                continue
            if group_name == "traffic":
                if other.hull <= 0 or distance > 360.0:
                    continue
                separation = SHIP_COLLISION_RADII.get(getattr(vessel, "ship_type", "Sloop"), 30.0) + SHIP_COLLISION_RADII.get(other.ship_type, 30.0) + 95.0
                strength_scale = 2.2
            else:
                if other.dead or other.hull <= 0 or distance > 310.0:
                    continue
                separation = SHIP_COLLISION_RADII.get(getattr(vessel, "ship_type", "Sloop"), 30.0) + SHIP_COLLISION_RADII.get(getattr(other, "ship_type", "Sloop"), 30.0) + 75.0
                strength_scale = 1.8
            if distance < separation:
                strength = clamp((separation - distance) / separation, 0.0, 1.0)
                avoid_x -= dx / distance * strength * strength_scale
                avoid_y -= dy / distance * strength * strength_scale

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
        safe_heading = self._navigation_fallback_heading(x, y, yielded_heading, clearance, lookahead=950.0)
        if safe_heading is None:
            return float(getattr(vessel, "heading", desired_heading)) % 360.0
        return safe_heading
