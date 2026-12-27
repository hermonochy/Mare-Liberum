import math
import time

from ..common import *


class AutopilotMixin:
    def world_map_port_at_screen(self, position):
        points = self.world_map_port_marker_positions()
        zoom = float(getattr(self, "world_map_zoom", 1.0))
        radius = max(13.0, min(21.0, 12.0 + zoom * 2.0))
        best = None
        best_distance = radius
        for port, marker in zip(self.ports, points):
            distance = math.hypot(position[0] - marker[0], position[1] - marker[1])
            if distance <= best_distance:
                best = port
                best_distance = distance
        return best

    def simulation_port_at_screen(self, position):
        best = None
        best_distance = float("inf")
        zoom = max(0.25, float(getattr(self, "camera_zoom", 1.0)))
        for port in self.ports:
            port_point = self.world_to_screen(port.x, port.y)
            label_point = self.world_to_screen(port.x, port.y + 42.0)
            shore_point = self.world_to_screen(port.shore_x + 22.0, port.shore_y - 25.0)
            port_distance = math.hypot(position[0] - port_point[0], position[1] - port_point[1])
            shore_distance = math.hypot(position[0] - shore_point[0], position[1] - shore_point[1])
            label_hit = abs(position[0] - label_point[0]) <= 92 and abs(position[1] - label_point[1]) <= 19
            candidate_distance = min(port_distance, shore_distance, 0.0 if label_hit else float("inf"))
            threshold = max(17.0, min(42.0, 16.0 + zoom * 12.0))
            if candidate_distance <= threshold and candidate_distance < best_distance:
                best = port
                best_distance = candidate_distance
        return best

    def clear_autopilot_click_if_dragged(self, position):
        previous = getattr(self, "autopilot_last_port_click", None)
        if not previous:
            return
        old_position = previous[2]
        if math.hypot(position[0] - old_position[0], position[1] - old_position[1]) > 9.0:
            self.autopilot_last_port_click = None

    def register_autopilot_double_click(self, position, source, target_key=None):
        now = time.monotonic()
        previous = getattr(self, "autopilot_last_port_click", None)
        if previous:
            previous_target, previous_source, previous_position, previous_time = previous
            same_target = previous_target == target_key
            same_source = previous_source == source
            close_enough = math.hypot(position[0] - previous_position[0], position[1] - previous_position[1]) <= 18.0
            timely = 0.0 <= now - previous_time <= 0.48
            if same_target and same_source and close_enough and timely:
                self.autopilot_last_port_click = None
                return True
        self.autopilot_last_port_click = (target_key, source, tuple(position), now)
        return False

    def register_port_double_click(self, port, position, source):
        return self.register_autopilot_double_click(position, source)

    def disabled_ship_at_screen(self, position):
        candidates = []
        for vessel in (*getattr(self, "pirates", ()), *getattr(self, "traffic_ships", ()), *getattr(self, "fleet", ())):
            if getattr(vessel, "hull", 0) <= 0 or getattr(vessel, "sinking", False):
                continue
            if not self.ship_is_disabled(vessel):
                continue
            point = self.world_to_screen(vessel.x, vessel.y)
            distance = math.hypot(position[0] - point[0], position[1] - point[1])
            if distance <= max(19.0, min(34.0, 15.0 + self.camera_zoom * 13.0)):
                candidates.append((distance, vessel))
        return min(candidates, key=lambda item: item[0])[1] if candidates else None

    def vessel_is_friendly_to_player(self, vessel):
        if vessel is None:
            return False
        if any(member is vessel for member in getattr(self, "fleet", ())):
            return True
        if getattr(vessel, "player_provoked", False) or getattr(vessel, "hostile_to_player", False):
            return False
        attitude = str(getattr(vessel, "player_attitude", "neutral")).lower()
        if attitude not in {"friendly", "neutral", "hostile"} and hasattr(self, "npc_relation_label"):
            attitude = str(self.npc_relation_label(vessel)).lower()
        return attitude == "friendly"

    def start_repair_autopilot(self, target):
        if target is None or self.ship_is_disabled(self) or self.docked_port:
            return False
        if getattr(target, "hull", 0) <= 0 or not self.ship_is_disabled(target):
            return False
        if not self.vessel_is_friendly_to_player(target):
            self.toast_message("We cannot repair an enemy vessel. Boarding will require a separate action.", 4.0)
            return False
        self.cancel_port_autopilot(show_message=False)
        self.autopilot_repair_target = target
        self.autopilot_port_name = None
        self.autopilot_target_point = (target.x, target.y)
        self.autopilot_previous_oars = bool(self.oars_deployed)
        self.autopilot_course_heading = self.ship_heading
        self.camera_follow = True
        self.invalidate_navigation_route(self)
        self.toast_message(f"First mate is coming alongside {target.name} to make repairs.", 4.0)
        return True

    def autopilot_active(self):
        return bool(getattr(self, "autopilot_port_name", None) or getattr(self, "autopilot_target_point", None) or getattr(self, "autopilot_repair_target", None) or getattr(self, "autopilot_boarding_target", None))

    def autopilot_point_is_navigable(self, x, y):
        if not (0.0 <= x <= WORLD_WIDTH and 0.0 <= y <= WORLD_HEIGHT):
            return False
        clearance = SHIP_COLLISION_RADII.get(self.current_ship, PLAYER_RADIUS) + 12.0
        return self._navigation_point_clear(float(x), float(y), clearance, self.navigation_obstacles())

    def start_point_autopilot(self, x, y):
        if self.ship_is_disabled(self) or getattr(self, "player_sinking_active", False) or getattr(self, "player_lost", False):
            return False
        x, y = float(x), float(y)
        if not self.autopilot_point_is_navigable(x, y):
            self.toast_message("The first mate cannot plot a course there. That position lies upon land, reef, or beyond the chart.", 4.2)
            return False
        if math.hypot(x - self.ship_x, y - self.ship_y) < 95.0:
            self.toast_message("That position is already close aboard.", 2.6)
            return False
        if self.autopilot_active():
            self.cancel_port_autopilot(show_message=False)
        if getattr(self, "port_menu_open", False) and hasattr(self, "close_port_menu"):
            self.close_port_menu()
        if self.docked_port:
            self.undock()
        self.world_map_open = False
        self.world_map_dragging = False
        self.world_map_sort_menu_open = False
        self.camera_dragging = False
        self.camera_follow = True
        self.autopilot_port_name = None
        self.autopilot_target_point = (x, y)
        self.autopilot_previous_oars = bool(self.oars_deployed)
        self.autopilot_course_heading = self.ship_heading
        self._autopilot_navigation_hold_notified = False
        self.autopilot_collision_brake_timer = 0.0
        self.invalidate_navigation_route(self)
        self.toast_message("First mate has the helm. Making for the marked position. Press any arrow key to take command.", 4.8)
        return True

    def start_port_autopilot(self, port):
        if port is None or self.ship_is_disabled(self) or getattr(self, "player_sinking_active", False) or getattr(self, "player_lost", False):
            return False
        if self.docked_port == port.name:
            self.toast_message(f"You are already berthed at {port.name}.", 2.8)
            return False
        if self.port_attitude(port) == "HOSTILE":
            self.toast_message(f"The harbour at {port.name} is hostile. The first mate will not attempt to enter.", 4.0)
            return False
        if self.nearest_available_harbour_slot(port, self.ship_x, self.ship_y) is None:
            self.toast_message(f"Every berth at {port.name} is occupied. Choose another harbour for now.", 3.8)
            return False
        if self.autopilot_active():
            self.cancel_port_autopilot(show_message=False)
        if getattr(self, "port_menu_open", False) and hasattr(self, "close_port_menu"):
            self.close_port_menu()
        if self.docked_port:
            self.undock()
        self.world_map_open = False
        self.world_map_dragging = False
        self.world_map_sort_menu_open = False
        self.camera_dragging = False
        self.camera_follow = True
        self.autopilot_port_name = port.name
        self.autopilot_target_point = None
        self.autopilot_previous_oars = bool(self.oars_deployed)
        self.autopilot_course_heading = self.ship_heading
        self.autopilot_harbour_stage = "approach"
        self._autopilot_navigation_hold_notified = False
        self.autopilot_collision_brake_timer = 0.0
        self.invalidate_navigation_route(self)
        self.toast_message(f"First mate has the helm. Making for {port.name}. Press any arrow key to take command.", 5.0)
        return True

    def cancel_port_autopilot(self, show_message=True, restore_oars=True):
        if not self.autopilot_active():
            return False
        previous_oars = getattr(self, "autopilot_previous_oars", None)
        self.autopilot_port_name = None
        self.autopilot_target_point = None
        self.autopilot_repair_target = None
        self.autopilot_boarding_target = None
        self.autopilot_harbour_stage = None
        self.invalidate_navigation_route(self)
        if restore_oars and previous_oars is not None and not self.docked_port:
            stats = self.player_ship_stats()
            self.oars_deployed = bool(previous_oars and stats.get("rowers", 0) >= 8 and stats.get("oar_power", 0.0) > 0.0)
        self.autopilot_previous_oars = None
        self._autopilot_navigation_hold_notified = False
        if show_message:
            self.toast_message("You have taken the helm. The first mate stands down.", 3.2)
        return True

    def autopilot_harbour_approach_point(self, port):
        layout = getattr(self, "harbour_layouts", {}).get(port.name)
        if not layout:
            return float(port.x), float(port.y)
        axis_x, axis_y = layout["axis"]
        approach_distance = float(layout.get("end_distance", 360.0)) + 700.0
        return (float(port.shore_x) + axis_x * approach_distance,
                float(port.shore_y) + axis_y * approach_distance)

    def autopilot_harbour_alignment_point(self, port):
        layout = getattr(self, "harbour_layouts", {}).get(port.name)
        if not layout:
            return float(port.x), float(port.y)
        axis_x, axis_y = layout["axis"]
        alignment_distance = float(layout.get("end_distance", 360.0)) + 120.0
        return (float(port.shore_x) + axis_x * alignment_distance,
                float(port.shore_y) + axis_y * alignment_distance)

    def autopilot_navigation_heading(self, port, target_point=None, dt=0.04):
        target_x, target_y = target_point if target_point is not None else (port.x, port.y)
        speed = math.hypot(self.ship_vx, self.ship_vy)
        radius = SHIP_COLLISION_RADII.get(self.current_ship, PLAYER_RADIUS)
        stage = getattr(self, "autopilot_harbour_stage", "approach")
        if stage == "enter":
            clearance = radius + 8.0
        elif stage == "align":
            clearance = radius + 12.0
        else:
            clearance = radius + 16.0 + min(58.0, speed * 0.28)
        return self.navigation_heading_for_vessel(
            self, target_x, target_y, dt, clearance=clearance,
            horizon=3600.0, repath_interval=0.68,
        )

    def autopilot_in_harbour_approach_corridor(self, port):
        layout = getattr(self, "harbour_layouts", {}).get(port.name)
        if not layout:
            return True
        axis_x, axis_y = layout["axis"]
        perpendicular_x, perpendicular_y = layout["perpendicular"]
        relative_x = self.ship_x - float(port.shore_x)
        relative_y = self.ship_y - float(port.shore_y)
        along = relative_x * axis_x + relative_y * axis_y
        across = abs(relative_x * perpendicular_x + relative_y * perpendicular_y)
        radius = SHIP_COLLISION_RADII.get(self.current_ship, PLAYER_RADIUS)
        half_width = float(layout.get("half_width", 140.0))
        return (
            float(layout.get("shore_to_berth", 245.0)) - 115.0 <= along
            <= float(layout.get("end_distance", 360.0)) - 18.0
            and across <= max(24.0, half_width - radius - 10.0)
        )

    def autopilot_current_track_clear(self):
        speed = math.hypot(self.ship_vx, self.ship_vy)
        if speed < 3.0:
            return True
        travel = min(620.0, max(110.0, speed * 3.0))
        end = (
            self.ship_x + self.ship_vx / speed * travel,
            self.ship_y + self.ship_vy / speed * travel,
        )
        radius = SHIP_COLLISION_RADII.get(self.current_ship, PLAYER_RADIUS) + 14.0
        return self._navigation_segment_clear(
            (self.ship_x, self.ship_y), end, radius, self.navigation_obstacles()
        )

    def autopilot_point_control_inputs(self, dt):
        repair_target = getattr(self, "autopilot_repair_target", None)
        boarding_target = getattr(self, "autopilot_boarding_target", None)
        target = getattr(self, "autopilot_target_point", None)
        if boarding_target is not None:
            if not self.is_boardable_hostile_ship(boarding_target):
                self.cancel_port_autopilot(show_message=False)
                self.toast_message("The target vessel is no longer available for boarding. The first mate abandons the approach.", 4.0)
                return None
            target = self.boarding_approach_point(boarding_target)
            previous = getattr(self, "boarding_last_target_position", None)
            if previous is None or math.hypot(target[0] - previous[0], target[1] - previous[1]) > 85.0:
                self.invalidate_navigation_route(self)
            self.boarding_last_target_position = target
        elif repair_target is not None:
            if (repair_target.hull <= 0 or not self.ship_is_disabled(repair_target)
                    or not self.vessel_is_friendly_to_player(repair_target)):
                self.autopilot_repair_target = None
                self.cancel_port_autopilot(show_message=False)
                return None
            angle = math.radians(float(getattr(repair_target, "heading", 0.0)) + 90.0)
            target = (repair_target.x + math.cos(angle) * 78.0,
                      repair_target.y + math.sin(angle) * 78.0)
        if not target:
            return None
        target_x, target_y = float(target[0]), float(target[1])
        if self.player_sinking_active or self.player_lost or self.docked_port:
            self.cancel_port_autopilot(show_message=False)
            return None
        if repair_target is None and boarding_target is None and not self.autopilot_point_is_navigable(target_x, target_y):
            self.cancel_port_autopilot(show_message=False)
            self.toast_message("The marked water is no longer navigable. The first mate gives up the course.", 3.8)
            return None
        distance = math.hypot(target_x - self.ship_x, target_y - self.ship_y)
        speed = math.hypot(self.ship_vx, self.ship_vy)
        if boarding_target is not None:
            relative_speed = math.hypot(self.ship_vx - float(getattr(boarding_target, "vx", 0.0)),
                                        self.ship_vy - float(getattr(boarding_target, "vy", 0.0)))
            speed_limit = max(8.0, float(self.boarding_settings().get("approach_speed_limit", 28.0)))
            if distance <= 44.0 and relative_speed <= speed_limit:
                self.ship_x, self.ship_y = target_x, target_y
                self.ship_heading = float(getattr(boarding_target, "heading", self.ship_heading)) % 360.0
                self.ship_vx = float(getattr(boarding_target, "vx", 0.0))
                self.ship_vy = float(getattr(boarding_target, "vy", 0.0))
                self.cancel_port_autopilot(show_message=False, restore_oars=False)
                self.open_boarding_screen(boarding_target)
                return {"docked": True}
        elif distance <= 92.0 and speed <= 25.0:
            if repair_target is not None:
                restored = max(1, int(math.ceil(repair_target.max_hull * 0.20)))
                repair_target.hull = min(repair_target.max_hull, restored)
                repair_target.disabled = False
                repair_target.disabled_heading = None
                self.autopilot_repair_target = None
                self.cancel_port_autopilot(show_message=False, restore_oars=False)
                self.toast_message(f"{repair_target.name} is afloat and manoeuvrable again. The hull still needs proper repairs in port.", 5.0)
            else:
                self.cancel_port_autopilot(show_message=False, restore_oars=False)
                self.toast_message("The ship has reached the marked position. The first mate leaves the helm to you.", 3.8)
            return {"docked": True}

        radius = SHIP_COLLISION_RADII.get(self.current_ship, PLAYER_RADIUS)
        self.autopilot_course_heading = self.navigation_heading_for_vessel(
            self, target_x, target_y, dt, clearance=radius + 18.0,
            horizon=4200.0, repath_interval=0.72,
        )
        course_error = angle_difference(self.autopilot_course_heading, self.ship_heading)
        stats = self.player_ship_stats()
        turn_rate = (7.0 + min(speed, 170.0) * 0.19) * stats["turn"] * (1.0 + self.upgrades["rudder"] * 0.12)
        rudder = clamp(course_error / max(8.0, turn_rate * 1.35), -1.0, 1.0)
        target_speed = clamp(distance * 0.105, 18.0, 116.0)
        if distance < 470.0:
            target_speed = clamp(distance * 0.135, 12.0, 54.0)
        if distance < 190.0:
            target_speed = clamp(distance * 0.16, 8.0, 27.0)
        sail_target = 1.0 if distance > 1150.0 else 0.78 if distance > 520.0 else 0.34 if distance > 190.0 else 0.12
        extra_drag = 0.74 if distance > 520.0 else 1.25 if distance > 190.0 else 2.0
        wind_power = max(0.075, 0.5 + 0.5 * math.cos(
            math.radians(self.autopilot_course_heading - self.wind_angle)
        ))
        can_row = stats.get("rowers", 0) >= 8 and stats.get("oar_power", 0.0) > 0.0
        self.oars_deployed = bool(can_row and distance > 220.0 and (stats.get("base_sail_force", 1.0) < 0.6 or wind_power < 0.30) and speed < target_speed * 0.82)

        if getattr(self, "_navigation_no_safe_heading", False):
            sail_target = 0.0
            self.oars_deployed = False
            target_speed = 0.0
            extra_drag = max(extra_drag, 3.0)
            if not getattr(self, "_autopilot_navigation_hold_notified", False):
                self.toast_message("The first mate is holding position while a safe passage is plotted.", 4.0)
                self._autopilot_navigation_hold_notified = True
        elif not self.autopilot_current_track_clear():
            self._autopilot_navigation_hold_notified = False
            sail_target = 0.0
            self.oars_deployed = False
            target_speed = min(target_speed, max(12.0, speed * 0.48))
            extra_drag = max(extra_drag, 2.8)
        else:
            self._autopilot_navigation_hold_notified = False

        sail_rate = 0.90 if sail_target < self.sail_setting else 0.48
        if abs(sail_target - self.sail_setting) > 0.01:
            self.sail_setting += clamp(sail_target - self.sail_setting, -sail_rate * dt, sail_rate * dt)
        return {"rudder": rudder, "target_speed": target_speed, "extra_drag": extra_drag}

    def autopilot_control_inputs(self, dt):
        target_point = getattr(self, "autopilot_target_point", None)
        if target_point:
            return self.autopilot_point_control_inputs(dt)
        destination_name = getattr(self, "autopilot_port_name", None)
        if not destination_name:
            return None
        port = self.ports_by_name.get(destination_name)
        if port is None or self.docked_port or self.player_sinking_active or self.player_lost:
            self.cancel_port_autopilot(show_message=False)
            return None
        if self.port_attitude(port) == "HOSTILE":
            self.cancel_port_autopilot(show_message=False)
            self.toast_message(f"The harbour at {port.name} has turned hostile. The first mate abandons the approach.", 4.0)
            return None

        distance = math.hypot(port.x - self.ship_x, port.y - self.ship_y)
        speed = math.hypot(self.ship_vx, self.ship_vy)
        stage = getattr(self, "autopilot_harbour_stage", "approach")
        approach_point = self.autopilot_harbour_approach_point(port)
        alignment_point = self.autopilot_harbour_alignment_point(port)
        approach_distance = math.hypot(approach_point[0] - self.ship_x, approach_point[1] - self.ship_y)
        alignment_distance = math.hypot(alignment_point[0] - self.ship_x, alignment_point[1] - self.ship_y)

        if stage == "approach" and approach_distance <= 170.0:
            stage = "align"
            self.autopilot_harbour_stage = stage
            self.invalidate_navigation_route(self)
            self.toast_message(f"The first mate is slowing and lining up with the entrance at {port.name}.", 4.0)

        layout = getattr(self, "harbour_layouts", {}).get(port.name)
        if stage == "align" and layout:
            axis_x, axis_y = layout["axis"]
            inbound_heading = math.degrees(math.atan2(-axis_y, -axis_x)) % 360.0
            lateral = abs(
                (self.ship_x - port.shore_x) * layout["perpendicular"][0]
                + (self.ship_y - port.shore_y) * layout["perpendicular"][1]
            )
            course_error = abs(angle_difference(inbound_heading, self.ship_heading))
            if alignment_distance <= 285.0 and lateral <= 112.0 and course_error <= 58.0:
                stage = "enter"
                self.autopilot_harbour_stage = stage
                self.invalidate_navigation_route(self)
                self.toast_message(f"The approach is clear. The first mate is bringing her through the harbour entrance at {port.name}.", 4.0)

        if distance <= 240.0 and speed <= 112.0 and self.autopilot_in_harbour_approach_corridor(port):
            if self.nearest_available_harbour_slot(port, self.ship_x, self.ship_y) is not None:
                if self.dock(port):
                    self.cancel_port_autopilot(show_message=False, restore_oars=False)
                    return {"docked": True}

        if stage == "approach":
            route_target = approach_point
            target_speed = clamp(55.0 + max(0.0, distance - 380.0) * 0.10, 55.0, 126.0)
            sail_target = 1.0 if distance > 1050.0 else 0.72
            extra_drag = 0.62
        elif stage == "align":
            route_target = alignment_point
            target_speed = clamp(48.0 + max(0.0, alignment_distance - 100.0) * 0.055, 42.0, 88.0)
            sail_target = 0.22
            extra_drag = 1.45
        else:
            route_target = (port.x, port.y)
            target_speed = clamp(distance * 0.22, 28.0, 68.0)
            sail_target = 0.24
            extra_drag = 1.05

        self.autopilot_course_heading = self.autopilot_navigation_heading(port, route_target, dt)
        course_error = angle_difference(self.autopilot_course_heading, self.ship_heading)
        stats = self.player_ship_stats()
        turn_rate = (7.0 + min(speed, 170.0) * 0.19) * stats["turn"] * (1.0 + self.upgrades["rudder"] * 0.12)
        rudder = clamp(course_error / max(8.0, turn_rate * 1.35), -1.0, 1.0)

        wind_power = max(0.075, 0.5 + 0.5 * math.cos(
            math.radians(self.autopilot_course_heading - self.wind_angle)
        ))
        can_row = (stage in ("approach", "align") or stats.get("base_sail_force", 1.0) < 0.6) and stats.get("rowers", 0) >= 8 and stats.get("oar_power", 0.0) > 0.0
        rowing_distance = max(approach_distance, alignment_distance) if stats.get("base_sail_force", 1.0) < 0.6 else (approach_distance if stage == "approach" else alignment_distance)
        self.oars_deployed = bool(
            can_row and rowing_distance > 220.0 and (stats.get("base_sail_force", 1.0) < 0.6 or wind_power < 0.30) and speed < target_speed * 0.82
        )

        if getattr(self, "_navigation_no_safe_heading", False):
            sail_target = 0.0
            self.oars_deployed = False
            target_speed = 0.0
            extra_drag = max(extra_drag, 3.0)
            if not getattr(self, "_autopilot_navigation_hold_notified", False):
                self.toast_message("The first mate is holding position while a safe passage is plotted.", 4.0)
                self._autopilot_navigation_hold_notified = True
        elif not self.autopilot_current_track_clear():
            self._autopilot_navigation_hold_notified = False
            sail_target = 0.0
            self.oars_deployed = False
            target_speed = min(target_speed, max(12.0, speed * 0.48))
            extra_drag = max(extra_drag, 2.8)

        collision_brake_timer = max(0.0, float(getattr(self, "autopilot_collision_brake_timer", 0.0)) - dt)
        self.autopilot_collision_brake_timer = collision_brake_timer
        if collision_brake_timer > 0.0:
            sail_target = 0.0
            self.oars_deployed = False
            target_speed = min(target_speed, max(12.0, speed * 0.52))
            extra_drag = max(extra_drag, 2.8)

        sail_rate = 0.90 if sail_target < self.sail_setting else 0.48
        if abs(sail_target - self.sail_setting) > 0.01:
            self.sail_setting += clamp(sail_target - self.sail_setting, -sail_rate * dt, sail_rate * dt)

        return {"rudder": rudder, "target_speed": target_speed, "extra_drag": extra_drag}

