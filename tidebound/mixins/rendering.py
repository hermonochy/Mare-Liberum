from pathlib import Path
from ..common import *
from ..ship_rendering import build_ship_surface
from ..voyage_calendar import format_voyage_datetime


def region_map_label_positions(region_data, region_labels, ports, world_scale, map_point):
    positions = []
    for entry in region_data:
        region_name = str(entry.get("region", ""))
        regional_ports = [port for port in ports if port.region == region_name]
        fallback = entry.get("fallback")
        if regional_ports:
            world_x = sum(port.x for port in regional_ports) / len(regional_ports)
            world_y = sum(port.y for port in regional_ports) / len(regional_ports)
        elif fallback is not None:
            world_x, world_y = float(fallback[0]) * world_scale, float(fallback[1]) * world_scale
        else:
            continue
        offset = entry.get("offset", (0, 0))
        world_x += float(offset[0]) * world_scale
        world_y += float(offset[1]) * world_scale
        label = str(entry.get("label") or region_labels.get(region_name, region_name).upper())
        positions.append((label, map_point(world_x, world_y)))
    return positions


class RenderingMixin:
    def world_point_visible(self, x, y, margin=120.0):
        width, height = self.screen.get_size()
        zoom = max(0.1, self.camera_zoom)
        half_width = width / (2.0 * zoom) + margin
        half_height = height / (2.0 * zoom) + margin
        return (self.camera_x - half_width <= x <= self.camera_x + half_width
                and self.camera_y - half_height <= y <= self.camera_y + half_height)

    def draw_dashed_route(self, points, colour, outline, width=2, dash_length=12.0, gap_length=7.0):
        if len(points) < 2:
            return
        drawn = 0
        for start, end in zip(points, points[1:]):
            dx = end[0] - start[0]
            dy = end[1] - start[1]
            length = math.hypot(dx, dy)
            if length < 1.0:
                continue
            direction_x = dx / length
            direction_y = dy / length
            distance = 0.0
            while distance < length and drawn < 900:
                dash_end = min(length, distance + dash_length)
                dash_start_point = (
                    int(round(start[0] + direction_x * distance)),
                    int(round(start[1] + direction_y * distance)),
                )
                dash_end_point = (
                    int(round(start[0] + direction_x * dash_end)),
                    int(round(start[1] + direction_y * dash_end)),
                )
                pygame.draw.line(self.screen, outline, dash_start_point, dash_end_point, width + 2)
                pygame.draw.line(self.screen, colour, dash_start_point, dash_end_point, width)
                distance += dash_length + gap_length
                drawn += 1

    def autopilot_route_world_points(self):
        if not self.autopilot_active():
            return []
        route = list(getattr(self, "_navigation_route", ()) or ())
        if not route:
            return []
        points = [(float(self.ship_x), float(self.ship_y))]
        for point in route:
            candidate = (float(point[0]), float(point[1]))
            if math.hypot(candidate[0] - points[-1][0], candidate[1] - points[-1][1]) >= 2.0:
                points.append(candidate)
        goal = getattr(self, "_navigation_goal", None)
        if goal and len(points) > 1:
            goal_point = (float(goal[0]), float(goal[1]))
            if (math.hypot(goal_point[0] - points[-1][0], goal_point[1] - points[-1][1]) <= 280.0
                    and self._navigation_segment_clear(
                        points[-1], goal_point,
                        SHIP_COLLISION_RADII.get(self.current_ship, PLAYER_RADIUS) + 16.0,
                        self.navigation_obstacles(),
                    )):
                points.append(goal_point)
        return points if len(points) > 1 else []

    def day_job_chart_target(self, job):
        target_position = None
        if job.kind in {"rescue", "bounty", "survey", "salvage"}:
            target_stages = {"rescue", "hunt", "survey", "salvage"}
            if job.stage in target_stages:
                target_position = self.day_job_target_position(job)
        if target_position:
            return target_position
        destination = self.ports_by_name.get(job.destination)
        if destination:
            return destination.x, destination.y
        return None

    def toast_message(self, message, duration=3.0):
        text = str(message).strip()
        if not text:
            return
        history = getattr(self, "message_log", None)
        if history is None:
            history = []
            self.message_log = history
        history.append(text)
        if len(history) > 250:
            del history[:-250]
        self.message_log_scroll = 0
        self.toast = text
        self.toast_time = duration

    def message_log_rect(self):
        width, height = self.screen.get_size()
        log_height = min(210, max(120, height - 100))
        panel = self.selected_ship_panel_rect()
        if panel is not None:
            available_height = height - panel.bottom - 30
            log_height = min(log_height, max(48, available_height))
        log_width = max(1, min(640, width - 36))
        return pygame.Rect(18, max(8, height - log_height - 22), log_width, log_height)

    def selected_ship_panel_rect(self):
        vessel = self.selected_vessel_is_available()
        if vessel is None:
            return None
        width = min(480, max(280, self.screen.get_width() - 36))
        height = min(260, max(214, self.screen.get_height() - 372))
        return pygame.Rect(18, 358, width, height)

    def selected_ship_order_buttons(self):
        panel = self.selected_ship_panel_rect()
        escort = self.selected_personal_escort()
        if panel is None or escort is None or panel.width < 420:
            return []
        labels = (("fight", "FIGHT"), ("hold_fire", "HOLD"), ("gather", "GATHER"), ("follow", "FOLLOW"))
        x = panel.x + 148
        gap = 4
        available = panel.right - 12 - x
        button_width = max(44, (available - gap * 3) // 4)
        top = panel.bottom - 25
        return [
            (order, label, pygame.Rect(x + index * (button_width + gap), top, button_width, 19))
            for index, (order, label) in enumerate(labels)
        ]

    def handle_selected_ship_panel_click(self, position):
        panel = self.selected_ship_panel_rect()
        if panel is None or not panel.collidepoint(position):
            return False
        for order, _, rect in self.selected_ship_order_buttons():
            if rect.collidepoint(position):
                self.set_selected_escort_order(order)
                break
        return True

    def selected_ship_identity(self, vessel):
        if vessel is self:
            return "Flagship", "Your fleet"
        if any(member is vessel for member in self.fleet):
            role = "Allied mission support" if getattr(vessel, "mission_support_for", "") else "Escort"
            return role, "Your fleet"
        if any(member is vessel for member in self.traffic_ships):
            role = str(getattr(vessel, "role", "Vessel")).replace("_", " ").title()
            faction = str(getattr(vessel, "faction", "Independent") or "Independent")
            return role, faction
        faction = str(getattr(vessel, "faction", "Pirate Brotherhood") or "Pirate Brotherhood")
        return "Pirate", faction

    def draw_selected_ship_panel(self):
        vessel = self.selected_vessel_is_available()
        panel = self.selected_ship_panel_rect()
        if vessel is None or panel is None:
            return
        pygame.draw.rect(self.screen, (34, 25, 19), panel.inflate(6, 6), border_radius=6)
        pygame.draw.rect(self.screen, (105, 70, 42), panel, border_radius=5)
        pygame.draw.rect(self.screen, (214, 179, 119), panel.inflate(-5, -5), 1, border_radius=4)
        if vessel is self:
            name = self.player_ship_name
            ship_type = self.current_ship
            heading = self.ship_heading
            hull, maximum_hull = self.player_hull, self.player_max_hull
            crew = int(getattr(self, "player_crew", ship_crew_limits(ship_type)[0]))
            morale, loyalty = self.crew_state_for()
            customisation = self.ship_customisation
            cannon_loadout = self.cannon_loadout
            cannon_upgrade = self.upgrades.get("cannons", 0)
            rowing = self.oars_deployed
            rower_count = self.player_ship_stats().get("rowers", 0)
            faction = "player"
            group = "flagship"
            order = None
        else:
            name = str(getattr(vessel, "name", "Unknown vessel"))
            ship_type = str(getattr(vessel, "ship_type", DEFAULT_SHIP_CLASS))
            heading = float(getattr(vessel, "heading", 0.0))
            hull = float(getattr(vessel, "hull", 0.0))
            maximum_hull = max(1.0, float(getattr(vessel, "max_hull", 1.0)))
            crew = int(getattr(vessel, "crew", ship_crew_limits(ship_type)[0]) or 0)
            morale = float(getattr(vessel, "crew_morale", 65.0))
            loyalty = float(getattr(vessel, "crew_loyalty", 65.0))
            customisation = getattr(vessel, "customisation", None)
            cannon_loadout = getattr(vessel, "cannon_loadout", None)
            cannon_upgrade = (getattr(vessel, "upgrades", {}) or {}).get("cannons", 0)
            rowing = bool(getattr(vessel, "npc_oars_deployed", False))
            rower_count = ship_rower_count(ship_type, crew)
            faction = str(getattr(vessel, "faction", ""))
            if any(member is vessel for member in self.fleet):
                group = "fleet"
            elif any(member is vessel for member in self.traffic_ships):
                group = "traffic"
            else:
                group = "pirate"
            order = self.escort_order(vessel) if group == "fleet" and not getattr(vessel, "mission_support_for", "") else None
        role, faction_label = self.selected_ship_identity(vessel)
        directions = ("E", "SE", "S", "SW", "W", "NW", "N", "NE")
        if vessel is self:
            distance = 0.0
            direction_label = "—"
        else:
            dx = float(vessel.x) - self.ship_x
            dy = float(vessel.y) - self.ship_y
            distance = math.hypot(dx, dy)
            bearing = math.degrees(math.atan2(dy, dx)) % 360.0
            direction_label = directions[int((bearing + 22.5) // 45.0) % 8]
        heading_cardinal = directions[int((heading + 22.5) // 45.0) % 8]
        relation = "YOUR SHIP" if vessel is self or any(member is vessel for member in self.fleet) else (
            "FRIENDLY" if self.vessel_is_friendly_to_player(vessel) else (
                "NEUTRAL" if self.vessel_is_non_hostile_to_player(vessel) else "HOSTILE"
            )
        )
        title = fit_text_surface(self.small_font, name, (248, 220, 169), panel.width - 22, 21)
        self.screen.blit(title, (panel.x + 10, panel.y + 5))
        preview_rect = pygame.Rect(panel.x + 9, panel.y + 28, 126, panel.height - 38)
        pygame.draw.rect(self.screen, (27, 36, 34), preview_rect, border_radius=4)
        pygame.draw.rect(self.screen, (121, 103, 77), preview_rect, 1, border_radius=4)
        visual_faction = str(getattr(vessel, "role", faction)) if group == "traffic" else faction
        ship_surface = self.create_ship_surface(
            player=group == "flagship", allied=group == "fleet", rowing=rowing,
            ship_type=ship_type, faction=visual_faction, customisation=customisation,
            sail_setting=self.sail_setting if group == "flagship" else 1.0,
            rower_count=rower_count, cannon_loadout=cannon_loadout, cannon_upgrade=cannon_upgrade,
        )
        ship_surface = pygame.transform.rotate(ship_surface, -heading)
        scale = min((preview_rect.width - 12) / max(1, ship_surface.get_width()),
                    (preview_rect.height - 10) / max(1, ship_surface.get_height()))
        preview_size = (max(1, int(ship_surface.get_width() * scale)),
                        max(1, int(ship_surface.get_height() * scale)))
        ship_surface = pygame.transform.smoothscale(ship_surface, preview_size)
        self.screen.blit(ship_surface, ship_surface.get_rect(center=preview_rect.center))
        text_x = panel.x + 146
        text_width = panel.right - text_x - 10
        if group == "fleet" and order is not None:
            order_display = {"fight": "Fight", "hold_fire": "Hold fire", "gather": "Gather", "follow": "Follow"}.get(order, order.title())
        elif vessel is self:
            order_display = {"fight": "Fight", "hold_fire": "Hold fire", "gather": "Gather", "follow": "Follow"}.get(self.fleet_order, self.fleet_order.title())
        elif getattr(self, "fleet_focus_target", None) is vessel:
            order_display = "Fleet focusing fire on this ship"
        elif group == "traffic" or group == "pirate":
            order_display = "Press F to focus escorts on this ship"
        else:
            order_display = "No individual orders"
        lines = (
            f"Class: {ship_type}",
            f"Role: {role}",
            f"Faction: {faction_label}",
            f"Standing: {relation}",
            f"Direction: {direction_label}",
            f"Distance: {distance:,.0f} chart units",
            f"Heading: {heading_cardinal} {heading:03.0f}°",
            f"Hull: {int(round(hull)):,}/{int(round(maximum_hull)):,}  ·  {max(0, min(100, int(100 * hull / maximum_hull)))}%",
            f"Crew: {crew:,}/{ship_crew_limits(ship_type)[1]:,}",
            f"Morale: {morale:.0f}/100",
            f"Loyalty: {loyalty:.0f}/100",
            f"Orders: {order_display}",
        )
        line_spacing = max(12, min(16, (panel.height - 60) // max(1, len(lines))))
        for index, line in enumerate(lines):
            rendered = fit_text_surface(self.tiny_font, line, (235, 220, 190), text_width, line_spacing - 1)
            self.screen.blit(rendered, (text_x, panel.y + 28 + index * line_spacing))
        if order is not None:
            for key, label, rect in self.selected_ship_order_buttons():
                active = key == order
                pygame.draw.rect(self.screen, (141, 95, 48) if active else (51, 42, 32), rect, border_radius=3)
                pygame.draw.rect(self.screen, (229, 196, 137) if active else (130, 100, 66), rect, 1, border_radius=3)
                rendered = fit_text_surface(self.tiny_font, label, (255, 240, 211), rect.width - 4, rect.height - 2)
                self.screen.blit(rendered, rendered.get_rect(center=rect.center))

    def scroll_message_log(self, amount):
        box = self.message_log_rect()
        lines = self.message_log_lines(max(1, box.width - 4))
        visible = max(1, (box.height - 4) // max(15, self.tiny_font.get_linesize()))
        self.message_log_scroll = max(0, min(max(0, len(lines) - visible),
                                             int(getattr(self, "message_log_scroll", 0)) + int(amount)))

    def draw_disabled_ship_indicator(self, x, y):
        sx, sy = self.world_to_screen(x, y)
        center = (sx + max(13, int(18 * self.camera_zoom)), sy - max(10, int(16 * self.camera_zoom)))
        radius = max(6, min(10, int(8 * max(0.75, self.camera_zoom))))
        pygame.draw.circle(self.screen, (33, 22, 20), center, radius + 3)
        pygame.draw.circle(self.screen, (170, 49, 36), center, radius)
        pygame.draw.line(self.screen, (255, 236, 208), (center[0], center[1] - radius // 2),
                         (center[0], center[1] + radius // 4), max(2, radius // 4))
        pygame.draw.circle(self.screen, (255, 236, 208),
                           (center[0], center[1] + max(2, radius // 2)), max(1, radius // 7))

    def draw_world_label(self, value, center, font=None, text_color=(245, 229, 185), background=(31, 45, 39),
                         padding=(8, 4), max_width=240, offsets=None):
        font = font or self.tiny_font
        max_width = min(max(70, int(max_width)), max(70, self.screen.get_width() - 24))
        label = fit_text_surface(font, value, text_color, max_width, max(16, font.get_linesize() + 3))
        candidates = offsets or ((0, 0), (0, -28), (0, 28), (-45, 0), (45, 0), (0, -52), (0, 52), (-70, -25), (70, -25))
        reserved = getattr(self, "_world_label_rects", [])
        screen_bounds = self.screen.get_rect().inflate(-8, -8)
        for offset_x, offset_y in candidates:
            label_rect = label.get_rect(center=(int(center[0] + offset_x), int(center[1] + offset_y)))
            label_rect.clamp_ip(screen_bounds)
            background_rect = label_rect.inflate(padding[0], padding[1])
            if any(background_rect.colliderect(existing) for existing in reserved):
                continue
            pygame.draw.rect(self.screen, background, background_rect, border_radius=3)
            self.screen.blit(label, label_rect)
            reserved.append(background_rect)
            self._world_label_rects = reserved
            return label_rect
        return None

    def draw_ocean(self):
        self.screen.fill(SEA_COLOUR)
        width, height = self.screen.get_size()
        visible_w = width / self.camera_zoom / 2 + 70
        visible_h = height / self.camera_zoom / 2 + 70
        tile = 118.0
        left = math.floor((self.camera_x - visible_w) / tile) * tile
        right = self.camera_x + visible_w
        top = math.floor((self.camera_y - visible_h) / tile) * tile
        bottom = self.camera_y + visible_h
        line_width = max(1, int(1.35 * self.camera_zoom))
        for world_x in range(int(left), int(right + tile), int(tile)):
            for world_y in range(int(top), int(bottom + tile), int(tile)):
                phase = math.sin(world_x * 0.013 + world_y * 0.007)
                drift = math.cos(world_x * 0.005 - world_y * 0.011)
                length = 24 + int((phase + 1.0) * 7)
                end_offset = int(drift * 5)
                sx, sy = self.world_to_screen(world_x + 17 + phase * 15, world_y + 23 + drift * 18)
                ex, ey = self.world_to_screen(world_x + 17 + phase * 15 + length, world_y + 23 + drift * 18 + end_offset)
                shade = int(108 + (phase + 1.0) * 8)
                color = (shade - 20, shade + 28, shade + 40)
                pygame.draw.line(self.screen, color, (sx, sy), (ex, ey), line_width)

    def draw_islands(self):
        width, height = self.screen.get_size()
        margin_x = 100.0 / max(0.1, self.camera_zoom)
        margin_y = 100.0 / max(0.1, self.camera_zoom)
        view_left = self.camera_x - width / (2.0 * self.camera_zoom) - margin_x
        view_right = self.camera_x + width / (2.0 * self.camera_zoom) + margin_x
        view_top = self.camera_y - height / (2.0 * self.camera_zoom) - margin_y
        view_bottom = self.camera_y + height / (2.0 * self.camera_zoom) + margin_y
        for polygon in self.land:
            min_x, min_y, max_x, max_y = polygon_bounds(polygon)
            if max_x < view_left or min_x > view_right or max_y < view_top or min_y > view_bottom:
                continue
            points = self.polygon_to_screen(polygon)
            center_x = sum(x for x, _ in polygon) / len(polygon)
            center_y = sum(y for _, y in polygon) / len(polygon)
            pygame.draw.polygon(self.screen, (199, 178, 122), points)
            inner = [(center_x + (x - center_x) * 0.91,
                      center_y + (y - center_y) * 0.91) for x, y in polygon]
            pygame.draw.polygon(self.screen, (54, 115, 73), self.polygon_to_screen(inner))
            inner_deep = [(center_x + (x - center_x) * 0.73,
                           center_y + (y - center_y) * 0.73) for x, y in polygon]
            pygame.draw.polygon(self.screen, (47, 99, 67), self.polygon_to_screen(inner_deep))
            pygame.draw.lines(self.screen, (222, 202, 148), True, points, max(1, int(2 * self.camera_zoom)))
        for site in self.treasure_sites:
            if not site.revealed:
                continue
            polygon = site.polygon
            min_x, min_y, max_x, max_y = polygon_bounds(polygon)
            if max_x < view_left or min_x > view_right or max_y < view_top or min_y > view_bottom:
                continue
            points = self.polygon_to_screen(polygon)
            center_x = sum(x for x, _ in polygon) / len(polygon)
            center_y = sum(y for _, y in polygon) / len(polygon)
            pygame.draw.polygon(self.screen, (199, 178, 122), points)
            inner = [(center_x + (x - center_x) * 0.91,
                      center_y + (y - center_y) * 0.91) for x, y in polygon]
            pygame.draw.polygon(self.screen, (54, 115, 73), self.polygon_to_screen(inner))
            inner_deep = [(center_x + (x - center_x) * 0.73,
                           center_y + (y - center_y) * 0.73) for x, y in polygon]
            pygame.draw.polygon(self.screen, (47, 99, 67), self.polygon_to_screen(inner_deep))
            pygame.draw.lines(self.screen, (222, 202, 148), True, points, max(1, int(2 * self.camera_zoom)))
        for island in getattr(self, "dynamic_islands", []):
            if not island.get("revealed", True):
                continue
            polygon = island.get("polygon", [])
            if not polygon:
                continue

    def draw_island_settlements(self):
        screen_width, screen_height = self.screen.get_size()
        for settlement in getattr(self, "port_settlements", {}).values():
            town_sx, town_sy = self.world_to_screen(*settlement["center"])
            margin = max(settlement["span"], settlement["depth"]) * self.camera_zoom * 0.9 + 170 * self.camera_zoom
            if town_sx < -margin or town_sx > screen_width + margin or town_sy < -margin or town_sy > screen_height + margin:
                continue
            roads = settlement["roads"]
            for road in roads:
                points = self.polygon_to_screen(road)
                if len(points) >= 2:
                    road_scale = settlement.get("town_scale", 1.0)
                    pygame.draw.lines(self.screen, (65, 57, 45), False, points, max(2, int(20 * road_scale * self.camera_zoom)))
                    pygame.draw.lines(self.screen, (139, 112, 77), False, points, max(2, int(13 * road_scale * self.camera_zoom)))
                    pygame.draw.lines(self.screen, (193, 169, 125), False, points, max(1, int(6 * road_scale * self.camera_zoom)))
            plaza = settlement.get("plaza", [])
            if plaza:
                plaza_points = self.polygon_to_screen(plaza)
                pygame.draw.polygon(self.screen, (190, 171, 128), plaza_points)
                pygame.draw.lines(self.screen, (117, 94, 66), True, plaza_points, max(1, int(2 * self.camera_zoom)))
            town_wall = settlement.get("town_wall", [])
            if town_wall and self.camera_zoom >= 0.48:
                pygame.draw.lines(self.screen, (105, 94, 76), True, self.polygon_to_screen(town_wall), max(1, int(3 * self.camera_zoom)))
            for building in settlement["buildings"]:
                footprint = self.polygon_to_screen(building["footprint"])
                cx = sum(point[0] for point in footprint) / len(footprint)
                cy = sum(point[1] for point in footprint) / len(footprint)
                shadow = [(int(x + max(1, 2 * self.camera_zoom)), int(y + max(1, 2 * self.camera_zoom))) for x, y in footprint]
                pygame.draw.polygon(self.screen, (49, 54, 45), shadow)
                pygame.draw.polygon(self.screen, building["facade"], footprint)
                roof = [(int(cx + (x - cx) * 0.88), int(cy + (y - cy) * 0.88)) for x, y in footprint]
                pygame.draw.polygon(self.screen, building["roof"], roof)
                pygame.draw.lines(self.screen, (67, 56, 43), True, footprint, max(1, int(self.camera_zoom)))
                for mark in building.get("damage_marks", []):
                    mx, my = self.world_to_screen(mark["x"], mark["y"])
                    crack_angle = float(mark.get("angle", 0.0))
                    dx, dy = math.cos(crack_angle), math.sin(crack_angle)
                    pygame.draw.line(self.screen, (48, 39, 31), (mx - int(5 * dx), my - int(5 * dy)), (mx + int(6 * dx), my + int(6 * dy)), max(1, int(self.camera_zoom)))
                    pygame.draw.line(self.screen, (48, 39, 31), (mx, my), (mx + int(4 * dy), my - int(4 * dx)), max(1, int(self.camera_zoom)))
                if self.camera_zoom >= 0.72:
                    door_x = int((footprint[0][0] + footprint[3][0]) * 0.5)
                    door_y = int((footprint[0][1] + footprint[3][1]) * 0.5)
                    pygame.draw.circle(self.screen, (85, 58, 39), (door_x, door_y), max(1, int(2 * self.camera_zoom)))
                    for edge_a, edge_b in ((footprint[0], footprint[1]), (footprint[2], footprint[3])):
                        wx = int((edge_a[0] + edge_b[0]) * 0.5)
                        wy = int((edge_a[1] + edge_b[1]) * 0.5)
                        pygame.draw.circle(self.screen, (225, 211, 169), (wx, wy), max(1, int(2 * self.camera_zoom)))
                kind = building["kind"]
                if kind == "warehouse":
                    pygame.draw.line(self.screen, (206, 174, 125), roof[0], roof[2], max(1, int(self.camera_zoom)))
                    pygame.draw.line(self.screen, (75, 61, 46), roof[1], roof[3], max(1, int(self.camera_zoom)))
                elif kind == "church":
                    pygame.draw.circle(self.screen, (223, 205, 156), (int(cx), int(cy)), max(2, int(4 * self.camera_zoom)))
                    pygame.draw.line(self.screen, (84, 60, 45), (int(cx), int(cy - 4 * self.camera_zoom)), (int(cx), int(cy + 4 * self.camera_zoom)), max(1, int(self.camera_zoom)))
                    pygame.draw.line(self.screen, (84, 60, 45), (int(cx - 4 * self.camera_zoom), int(cy)), (int(cx + 4 * self.camera_zoom), int(cy)), max(1, int(self.camera_zoom)))
                elif kind == "fort":
                    pygame.draw.rect(self.screen, (173, 160, 128), (int(cx - 3 * self.camera_zoom), int(cy - 3 * self.camera_zoom), max(3, int(6 * self.camera_zoom)), max(3, int(6 * self.camera_zoom))))
                elif kind == "tavern":
                    pygame.draw.circle(self.screen, (224, 183, 94), (int(cx), int(cy)), max(1, int(3 * self.camera_zoom)))
                elif kind == "shop":
                    pygame.draw.line(self.screen, (226, 194, 132), (int(cx - 4 * self.camera_zoom), int(cy)),
                                     (int(cx + 4 * self.camera_zoom), int(cy)), max(1, int(2 * self.camera_zoom)))
                if self.camera_zoom >= 0.9:
                    p1 = (int((footprint[0][0] + footprint[1][0]) * 0.5), int((footprint[0][1] + footprint[1][1]) * 0.5))
                    p2 = (int((footprint[2][0] + footprint[3][0]) * 0.5), int((footprint[2][1] + footprint[3][1]) * 0.5))
                    pygame.draw.line(self.screen, (220, 204, 164), p1, p2, 1)
            if self.camera_zoom >= 1.0:
                cx, cy = self.world_to_screen(*settlement["center"])
                sign = fit_text_surface(self.tiny_font, settlement["style"].upper(), (49, 42, 33), 120, 18)
                sign_rect = sign.get_rect(center=(cx, cy - max(28, int(settlement["depth"] * self.camera_zoom * 0.52))))
                pygame.draw.rect(self.screen, (219, 202, 159), sign_rect.inflate(8, 4), border_radius=2)
                pygame.draw.rect(self.screen, (104, 82, 57), sign_rect.inflate(8, 4), max(1, int(self.camera_zoom)))
                self.screen.blit(sign, sign_rect)

    def draw_reefs(self):
        if not getattr(self, "reefs", None):
            return
        overlay_size = self.screen.get_size()
        overlay = getattr(self, "_reef_overlay_surface", None)
        if overlay is None or overlay.get_size() != overlay_size:
            overlay = pygame.Surface(overlay_size, pygame.SRCALPHA)
            self._reef_overlay_surface = overlay
        overlay.fill((0, 0, 0, 0))
        width, height = overlay_size
        zoom = max(0.1, self.camera_zoom)
        margin_x = 24.0 / zoom
        margin_y = 24.0 / zoom
        view_left = self.camera_x - width / (2.0 * zoom) - margin_x
        view_right = self.camera_x + width / (2.0 * zoom) + margin_x
        view_top = self.camera_y - height / (2.0 * zoom) - margin_y
        view_bottom = self.camera_y + height / (2.0 * zoom) + margin_y
        screen_rect = self.screen.get_rect().inflate(48, 48)
        for reef in self.reefs:
            min_x, min_y, max_x, max_y = reef.bounds
            if max_x < view_left or min_x > view_right or max_y < view_top or min_y > view_bottom:
                continue
            points = self.polygon_to_screen(reef.polygon)
            if not points:
                continue
            xs = [point[0] for point in points]
            ys = [point[1] for point in points]
            if max(xs) < screen_rect.left or min(xs) > screen_rect.right or max(ys) < screen_rect.top or min(ys) > screen_rect.bottom:
                continue
            pygame.draw.polygon(overlay, (197, 43, 48, 66), points)
            pygame.draw.lines(overlay, (236, 86, 77, 175), True, points, max(1, int(2 * zoom)))
            center_x = sum(x for x, _ in points) / len(points)
            center_y = sum(y for _, y in points) / len(points)
            inner = [(int(center_x + (x - center_x) * 0.76),
                      int(center_y + (y - center_y) * 0.76)) for x, y in points]
            pygame.draw.lines(overlay, (255, 137, 113, 100), True, inner, max(1, int(zoom)))
        self.screen.blit(overlay, (0, 0))
        if zoom >= 0.78:
            for reef in self.reefs:
                sx, sy = self.world_to_screen(reef.center_x, reef.center_y)
                if -80 <= sx <= width + 80 and -40 <= sy <= height + 40:
                    self.draw_world_label("REEF", (sx, sy), self.tiny_font,
                                          (255, 220, 203), (105, 28, 31), max_width=76)

    def draw_treasure_features(self):
        for site in self.treasure_sites:
            if not site.map_found:
                sx, sy = self.world_to_screen(site.bottle_x, site.bottle_y)
                if -40 <= sx <= self.screen.get_width() + 40 and -40 <= sy <= self.screen.get_height() + 40:
                    pygame.draw.ellipse(self.screen, (21, 49, 42), (sx - 11, sy - 5, 22, 11))
                    pygame.draw.ellipse(self.screen, (91, 160, 128), (sx - 8, sy - 8, 16, 12))
                    pygame.draw.rect(self.screen, (188, 164, 115), (sx - 3, sy - 12, 6, 6), border_radius=2)
                    pygame.draw.line(self.screen, (232, 218, 175), (sx - 4, sy - 2), (sx + 4, sy - 6), 2)
                    if self.camera_zoom > 0.72:
                        self.draw_world_label("BOTTLE", (sx, sy - 25), self.tiny_font, (246, 231, 186), (31, 45, 39), max_width=76)
            if not site.revealed:
                continue
            chest_pos = self.world_to_screen(site.chest_x, site.chest_y)
            if site.dug:
                pygame.draw.rect(self.screen, (98, 52, 25), (chest_pos[0] - 11, chest_pos[1] - 6, 22, 13), border_radius=3)
                pygame.draw.rect(self.screen, (218, 167, 65), (chest_pos[0] - 11, chest_pos[1] - 6, 22, 5), border_radius=2)
                pygame.draw.circle(self.screen, (245, 213, 126), chest_pos, 3)
            else:
                if site.treasure_id == "gannet_cay":
                    pygame.draw.line(self.screen, (93, 57, 34), (chest_pos[0] - 18, chest_pos[1] + 5), (chest_pos[0] + 15, chest_pos[1] - 4), 5)
                    pygame.draw.line(self.screen, (132, 91, 51), (chest_pos[0] - 12, chest_pos[1] + 3), (chest_pos[0] + 7, chest_pos[1] - 2), 2)
                elif site.treasure_id == "widows_key":
                    pygame.draw.circle(self.screen, (220, 211, 183), (chest_pos[0] - 15, chest_pos[1]), 9)
                    pygame.draw.circle(self.screen, (220, 211, 183), (chest_pos[0] + 15, chest_pos[1]), 9)
                    pygame.draw.circle(self.screen, (160, 151, 129), (chest_pos[0] - 15, chest_pos[1]), 4)
                    pygame.draw.circle(self.screen, (160, 151, 129), (chest_pos[0] + 15, chest_pos[1]), 4)
                else:
                    pygame.draw.line(self.screen, (92, 57, 36), (chest_pos[0] - 23, chest_pos[1] - 7), (chest_pos[0] + 19, chest_pos[1] + 8), 6)
                    pygame.draw.line(self.screen, (177, 145, 98), (chest_pos[0] - 8, chest_pos[1] - 2), (chest_pos[0] - 3, chest_pos[1] + 1), 3)


    def draw_shipwrecks(self):
        for site in getattr(self, "shipwrecks", []):
            if not self.world_point_visible(site.x, site.y, 160.0):
                continue
            sx, sy = self.world_to_screen(site.x, site.y)
            if sx < -110 or sx > self.screen.get_width() + 110 or sy < -90 or sy > self.screen.get_height() + 90:
                continue
            zoom = self.camera_zoom
            angle = math.radians(site.heading)
            cos_a, sin_a = math.cos(angle), math.sin(angle)
            hull_local = [(-42, -9), (-31, -17), (23, -15), (40, -5), (31, 10), (-25, 15), (-43, 3)]
            hull_points = [
                (int(sx + (lx * cos_a - ly * sin_a) * zoom),
                 int(sy + (lx * sin_a + ly * cos_a) * zoom))
                for lx, ly in hull_local
            ]
            if site.discovered:
                hull_color = (57, 43, 31) if not site.fully_salvaged else (91, 78, 62)
                outline_color = (190, 145, 83)
                timber_color = (137, 99, 59)
                foam_color = (182, 204, 190)
            else:
                hull_color = (77, 83, 72)
                outline_color = (163, 166, 143)
                timber_color = (139, 146, 126)
                foam_color = (133, 172, 174)
            pygame.draw.ellipse(self.screen, (foam_color[0], foam_color[1], foam_color[2]),
                                (int(sx - 45 * zoom), int(sy - 19 * zoom),
                                 max(2, int(90 * zoom)), max(2, int(38 * zoom))),
                                max(1, int(2 * zoom)))
            pygame.draw.polygon(self.screen, hull_color, hull_points)
            pygame.draw.lines(self.screen, outline_color, True, hull_points, max(1, int(2 * zoom)))
            mast_start = (sx + int(-14 * cos_a * zoom), sy + int(-12 * sin_a * zoom))
            mast_break = (sx + int(8 * cos_a * zoom - 18 * sin_a * zoom),
                          sy + int(8 * sin_a * zoom + 18 * cos_a * zoom))
            mast_end = (sx + int(42 * cos_a * zoom - 6 * sin_a * zoom),
                        sy + int(42 * sin_a * zoom + 6 * cos_a * zoom))
            pygame.draw.line(self.screen, timber_color, mast_start, mast_break, max(1, int(4 * zoom)))
            pygame.draw.line(self.screen, timber_color, mast_break, mast_end, max(1, int(3 * zoom)))
            for offset, side in ((-28, -1), (-2, 1), (24, -1)):
                plank_start = (int(sx + (offset * cos_a - side * 18 * sin_a) * zoom),
                               int(sy + (offset * sin_a + side * 18 * cos_a) * zoom))
                plank_end = (int(sx + ((offset + 17) * cos_a - side * 13 * sin_a) * zoom),
                             int(sy + ((offset + 17) * sin_a + side * 13 * cos_a) * zoom))
                pygame.draw.line(self.screen, timber_color, plank_start, plank_end, max(1, int(3 * zoom)))
            for wave_offset in (-23, 22):
                wave_y = int(sy + wave_offset * zoom)
                pygame.draw.arc(self.screen, foam_color,
                                (int(sx - 51 * zoom), wave_y - max(2, int(8 * zoom)),
                                 max(2, int(102 * zoom)), max(2, int(16 * zoom))),
                                math.pi * 0.08, math.pi * 0.92, max(1, int(2 * zoom)))
            if site.discovered and zoom >= 0.52:
                label_text = "SALVAGED WRECK" if site.fully_salvaged else "SHIPWRECK"
                self.draw_world_label(label_text, (sx, sy - max(25, int(39 * zoom))), self.tiny_font,
                                      (248, 222, 174), (43, 35, 27), max_width=145)




    def draw_harbour_wall(self, polygon, faction):
        wood = FACTION_VISUALS.get("HARBOUR_WOOD", {})
        neutral = ((66, 55, 43), (125, 102, 76), (184, 151, 107))
        palette = wood.get(faction, wood.get("default", neutral))
        if not isinstance(palette, (list, tuple)) or len(palette) != 3:
            palette = neutral
        try:
            base, deck, highlight = tuple(tuple(max(0, min(255, int(value))) for value in colour) for colour in palette)
            if any(len(colour) != 3 for colour in (base, deck, highlight)):
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            base, deck, highlight = neutral
        points = self.polygon_to_screen(polygon)
        if len(points) != 4:
            pygame.draw.polygon(self.screen, deck, points)
            pygame.draw.lines(self.screen, base, True, points, max(1, int(3 * self.camera_zoom)))
            return
        pygame.draw.polygon(self.screen, base, points)
        center_x = sum(x for x, _ in points) / 4.0
        center_y = sum(y for _, y in points) / 4.0
        inset = [(int(center_x + (x - center_x) * 0.82),
                  int(center_y + (y - center_y) * 0.82)) for x, y in points]
        pygame.draw.polygon(self.screen, deck, inset)
        pygame.draw.lines(self.screen, (35, 25, 18), True, points, max(2, int(4 * self.camera_zoom)))
        pygame.draw.lines(self.screen, highlight, False, [inset[0], inset[1]], max(1, int(2 * self.camera_zoom)))
        pygame.draw.lines(self.screen, (70, 43, 26), False, [inset[2], inset[3]], max(1, int(2 * self.camera_zoom)))
        length = math.hypot(points[1][0] - points[0][0], points[1][1] - points[0][1])
        plank_count = max(1, min(48, int(length / max(16.0, 24.0 * self.camera_zoom))))
        if self.camera_zoom >= 0.45:
            for plank in range(1, plank_count):
                amount = plank / plank_count
                left = (int(points[0][0] + (points[1][0] - points[0][0]) * amount),
                        int(points[0][1] + (points[1][1] - points[0][1]) * amount))
                right = (int(points[3][0] + (points[2][0] - points[3][0]) * amount),
                         int(points[3][1] + (points[2][1] - points[3][1]) * amount))
                pygame.draw.line(self.screen, (78, 49, 29), left, right, max(1, int(self.camera_zoom)))
                if self.camera_zoom >= 0.9:
                    for nail in (left, right):
                        pygame.draw.circle(self.screen, (45, 31, 21), nail, 1)

    def draw_port(self, port):
        layout = getattr(self, "harbour_layouts", {}).get(port.name)
        if layout is None:
            return
        width, height = self.screen.get_size()
        zoom = max(0.1, self.camera_zoom)
        margin_x = 150.0 / zoom
        margin_y = 150.0 / zoom
        min_x, min_y, max_x, max_y = polygon_bounds(layout["basin"])
        if (max_x < self.camera_x - width / (2.0 * zoom) - margin_x
                or min_x > self.camera_x + width / (2.0 * zoom) + margin_x
                or max_y < self.camera_y - height / (2.0 * zoom) - margin_y
                or min_y > self.camera_y + height / (2.0 * zoom) + margin_y):
            return
        basin_points = self.polygon_to_screen(layout["basin"])
        screen_width, screen_height = self.screen.get_size()
        if (max(point[0] for point in basin_points) < -120 or min(point[0] for point in basin_points) > screen_width + 120
                or max(point[1] for point in basin_points) < -120 or min(point[1] for point in basin_points) > screen_height + 120):
            return
        axis_x, axis_y = layout["axis"]
        perp_x, perp_y = layout["perpendicular"]
        shore_x, shore_y = port.shore_x, port.shore_y
        sx, sy = self.world_to_screen(shore_x, shore_y)
        wx, wy = self.world_to_screen(port.x, port.y)

        apron_points = self.polygon_to_screen(layout["apron"])
        pygame.draw.polygon(self.screen, (91, 67, 43), apron_points)
        pygame.draw.lines(self.screen, (51, 35, 23), True, apron_points, max(1, int(2 * self.camera_zoom)))
        if self.camera_zoom >= 0.48:
            for seam in range(1, 8):
                amount = seam / 8.0
                a = layout["apron"][0]
                b = layout["apron"][3]
                c = layout["apron"][1]
                d = layout["apron"][2]
                p1 = self.world_to_screen(a[0] + (b[0] - a[0]) * amount, a[1] + (b[1] - a[1]) * amount)
                p2 = self.world_to_screen(c[0] + (d[0] - c[0]) * amount, c[1] + (d[1] - c[1]) * amount)
                pygame.draw.line(self.screen, (122, 84, 49), p1, p2, max(1, int(self.camera_zoom)))

        for wall in layout["walls"]:
            self.draw_harbour_wall(wall, port.faction)
        self.draw_harbour_wall(layout["quay"], port.faction)
        for dock in layout["docks"]:
            self.draw_harbour_wall(dock, port.faction)

        if self.camera_zoom >= 0.38:
            for berth_x, berth_y in layout["berths"]:
                for along_distance in (-61.0, 61.0):
                    post_x = berth_x + axis_x * along_distance
                    post_y = berth_y + axis_y * along_distance
                    post = self.world_to_screen(post_x, post_y)
                    pygame.draw.circle(self.screen, (40, 28, 19), post, max(2, int(4 * self.camera_zoom)))
                    pygame.draw.circle(self.screen, (154, 99, 53), (post[0] - 1, post[1] - 1), max(1, int(2 * self.camera_zoom)))

        faction_color = FACTION_COLOURS.get(getattr(port, "faction", FACTION_SETTINGS["DEFAULT_FACTION"]), (35, 30, 28))
        flag_x = sx + int(22 * self.camera_zoom)
        flag_y = sy - int(25 * self.camera_zoom)
        pygame.draw.line(self.screen, (45, 31, 21), (flag_x, flag_y), (flag_x, flag_y - int(27 * self.camera_zoom)), max(1, int(2 * self.camera_zoom)))
        flag_points = [(flag_x, flag_y - int(27 * self.camera_zoom)),
                       (flag_x + int(19 * self.camera_zoom), flag_y - int(21 * self.camera_zoom)),
                       (flag_x, flag_y - int(15 * self.camera_zoom))]
        pygame.draw.polygon(self.screen, faction_color, flag_points)
        pygame.draw.lines(self.screen, (225, 205, 164), False, flag_points, max(1, int(self.camera_zoom)))

        for head_x, head_y in layout["heads"]:
            hx, hy = self.world_to_screen(head_x, head_y)
            radius = max(2, int(4 * self.camera_zoom))
            pygame.draw.circle(self.screen, (40, 29, 20), (hx, hy), radius + 1)
            pygame.draw.circle(self.screen, (220, 174, 87), (hx, hy), max(1, radius - 1))

        crane_x = sx - int(axis_x * 23 * self.camera_zoom) + int(perp_x * 22 * self.camera_zoom)
        crane_y = sy - int(axis_y * 23 * self.camera_zoom) + int(perp_y * 22 * self.camera_zoom)
        crane_height = max(8, int(25 * self.camera_zoom))
        pygame.draw.line(self.screen, (54, 36, 22), (crane_x, crane_y),
                         (crane_x + int(perp_x * 16 * self.camera_zoom), crane_y + int(perp_y * 16 * self.camera_zoom) - crane_height),
                         max(2, int(3 * self.camera_zoom)))
        pygame.draw.line(self.screen, (133, 86, 47), (crane_x - int(perp_x * 14 * self.camera_zoom), crane_y - crane_height),
                         (crane_x + int(perp_x * 21 * self.camera_zoom), crane_y - crane_height), max(1, int(2 * self.camera_zoom)))

        label_x, label_y = self.world_to_screen(port.x, port.y + 42)
        label_box = self.draw_world_label(port.name, (label_x, label_y), self.small_font,
                                          (255, 236, 190), (28, 45, 42), max_width=170)
        if label_box:
            pygame.draw.circle(self.screen, faction_color, (label_box.left - 3, label_box.centery), max(3, int(4 * self.camera_zoom)))

    def create_ship_surface(self, player=True, allied=False, rowing=False, ship_type="Sloop", faction="", customisation=None, sail_setting=1.0, rower_count=None, cannon_loadout=None, cannon_upgrade=0):
        cache = getattr(self, "ship_surface_cache", None)
        if cache is None:
            cache = {}
            self.ship_surface_cache = cache
        if not faction:
            faction = "player" if player else "allied" if allied else "pirate"
        customisation = normalise_ship_customisation(customisation) if customisation and (player or allied) else None
        customisation_key = tuple(sorted(customisation.items())) if customisation else None
        sail_frame = int(self.world_time * 8.0) % 16
        cache_key = (player, allied, rowing, ship_type, faction, self.player_livery if player else None,
                     customisation_key, int(round(float(sail_setting) * 100)),
                     int(rower_count or 0), tuple(sorted((cannon_loadout or {}).items())), int(cannon_upgrade), sail_frame,
                     int(round(math.sin(self.world_time * 8.0) * 7)) if rowing else 0)
        cached = cache.get(cache_key)
        if cached is not None:
            return cached
        animation_time = sail_frame / 8.0
        surface = build_ship_surface(player, allied, rowing, ship_type, faction, self.player_livery,
                                     animation_time, customisation, sail_setting, rower_count, cannon_loadout, cannon_upgrade)
        cache[cache_key] = surface
        if len(cache) > 160:
            cache.pop(next(iter(cache)))
        return surface

    def draw_sinking_water_effect(self, x, y, elapsed, progress, ship_type="Sloop"):
        if progress <= 0.015:
            return
        sx, sy = self.world_to_screen(x, y)
        length = SHIP_CLASSES.get(ship_type, SHIP_CLASSES["Sloop"]).get("length", 90.0)
        scale = self.camera_zoom * WORLD_SHIP_RENDER_SCALE
        base_radius = max(9.0, length * scale * 0.22)
        spread = 1.0 + progress * 1.7
        for index in range(3):
            phase = (elapsed * (0.40 + index * 0.07) + index * 0.31) % 1.0
            radius = base_radius * (0.55 + phase * 1.65) * spread
            rect = pygame.Rect(
                int(sx - radius * 1.8), int(sy - radius * 0.56),
                max(4, int(radius * 3.6)), max(4, int(radius * 1.12)),
            )
            start_angle = (elapsed * 0.55 + index * 2.05) % math.tau
            pygame.draw.arc(self.screen, (112, 171, 174), rect, start_angle, start_angle + 4.25,
                            max(1, int(1.8 * self.camera_zoom)))
            inner = rect.inflate(-max(2, int(9 * self.camera_zoom)), -max(2, int(5 * self.camera_zoom)))
            if inner.width > 2 and inner.height > 2:
                pygame.draw.arc(self.screen, (194, 218, 207), inner, start_angle + 0.45, start_angle + 2.6,
                                max(1, int(self.camera_zoom)))
        foam_w = max(12, int(base_radius * (1.15 + progress * 1.25)))
        foam_h = max(7, int(foam_w * 0.34))
        foam_rect = pygame.Rect(sx - foam_w, sy - foam_h, foam_w * 2, foam_h * 2)
        pygame.draw.ellipse(self.screen, (92, 151, 157), foam_rect, max(1, int(2 * self.camera_zoom)))
        for index in range(7):
            angle = elapsed * 0.9 + index * math.tau / 7.0
            radius = base_radius * (0.55 + progress * 0.9) * (0.72 + 0.18 * math.sin(elapsed * 2.1 + index))
            bubble_x = int(sx + math.cos(angle) * radius * 1.15)
            bubble_y = int(sy + math.sin(angle) * radius * 0.48)
            bubble_radius = max(1, int((1.4 + 2.2 * progress) * self.camera_zoom))
            pygame.draw.circle(self.screen, (191, 219, 213), (bubble_x, bubble_y), bubble_radius, 1)

    def draw_ship(self, x, y, heading, player=True, hull=None, max_hull=None, allied=False, rowing=False, ship_type="Sloop", faction="", hit_flash=0.0, sinking_progress=0.0, damage_marks=None, customisation=None, sail_setting=1.0, rower_count=None, cannon_loadout=None, cannon_upgrade=0, sinking_elapsed=None, sinking_direction=1.0, sinking_spin=0.0, sinking_drift=(0.0, 0.0)):
        progress = max(0.0, min(1.0, float(sinking_progress)))
        elapsed = float(sinking_elapsed if sinking_elapsed is not None else progress * NPC_SINK_DURATION)
        base = self.create_ship_surface(player, allied, rowing, ship_type, faction, customisation,
                                        sail_setting, rower_count, cannon_loadout, cannon_upgrade)
        if progress > 0.0:
            cover = max(0.0, min(1.0, (progress - 0.10) / 0.82))
            if cover > 0.0:
                wash = pygame.Surface(base.get_size(), pygame.SRCALPHA)
                cover_width = int(base.get_width() * cover)
                wave_points = []
                for index in range(7):
                    y_pos = int(base.get_height() * index / 6.0)
                    x_pos = min(base.get_width(), max(0, cover_width + int(math.sin(elapsed * 2.4 + index * 1.17) * (3.0 + 5.0 * (1.0 - cover)))))
                    wave_points.append((x_pos, y_pos))
                wash_points = [(0, 0), *wave_points, (0, base.get_height())]
                wash_alpha = int(232 * min(1.0, cover * 1.45))
                pygame.draw.polygon(wash, (15, 66, 86, wash_alpha), wash_points)
                foam_alpha = int(215 * min(1.0, cover * 1.8))
                pygame.draw.lines(wash, (190, 222, 215, foam_alpha), False, wave_points, max(1, int(2.0)))
                base.blit(wash, (0, 0))
        scale_x = 1.0 - 0.43 * progress
        scale_y = 1.0 - 0.29 * progress
        vessel_scale = WORLD_SHIP_RENDER_SCALE * self.camera_zoom
        scaled_w = max(7, int(base.get_width() * vessel_scale * scale_x))
        scaled_h = max(7, int(base.get_height() * vessel_scale * scale_y))
        if scaled_w != base.get_width() or scaled_h != base.get_height():
            base = pygame.transform.smoothscale(base, (scaled_w, scaled_h))
        list_amount = min(1.0, progress / 0.78)
        wobble = math.sin(elapsed * 3.1) * (7.0 * (1.0 - progress * 0.72))
        render_heading = (
            heading + sinking_direction * (5.0 + 67.0 * list_amount + wobble)
            + sinking_spin * elapsed * 0.32 * progress
            if progress > 0.0 else heading
        )
        rotated = pygame.transform.rotate(base, -render_heading)
        if progress > 0.0:
            rotated.set_alpha(max(0, int(255 * (1.0 - max(0.0, progress - 0.72) * 2.6))))
        drift_x, drift_y = sinking_drift
        drift_amount = elapsed * (0.10 + progress * 0.12)
        drift_x = float(drift_x) * drift_amount + sinking_direction * progress * 5.0
        drift_y = float(drift_y) * drift_amount + progress * 7.0
        pos = self.world_to_screen(x + drift_x, y + drift_y)
        if progress > 0.0:
            self.draw_sinking_water_effect(x + drift_x * 0.5, y + drift_y * 0.5, elapsed, progress, ship_type)
        rect = rotated.get_rect(center=pos)
        self.screen.blit(rotated, rect)

        if progress < 0.58 and hull is not None and max_hull:
            ratio = max(0.0, min(1.0, float(hull) / max(1.0, float(max_hull))))
            self.draw_ship_damage_marks(x, y, heading, ratio, hit_flash, damage_marks)
        if not player and hull is not None and max_hull and progress <= 0.02:
            bar_w = max(18, int(42 * self.camera_zoom * WORLD_SHIP_RENDER_SCALE))
            bar = pygame.Rect(pos[0] - bar_w // 2, pos[1] - int(27 * self.camera_zoom), bar_w, 4)
            pygame.draw.rect(self.screen, (40, 28, 27), bar)
            fill = pygame.Rect(bar.x, bar.y, int(bar.width * max(0, hull) / max_hull), bar.height)
            pygame.draw.rect(self.screen, (70, 171, 126) if allied else (171, 52, 40), fill)

    def draw_ship_damage_marks(self, x, y, heading, hull_ratio, hit_flash=0.0, damage_marks=None):
        """Scorch holes and splinter cracks accumulate as a ship loses hull."""
        if hull_ratio >= 0.90 and hit_flash <= 0.0 and not damage_marks:
            return
        angle = math.radians(heading)
        positions = []
        if hull_ratio < 0.90:
            positions.append((-13.0, -5.0))
        if hull_ratio < 0.70:
            positions.extend([(7.0, 6.0), (20.0, -2.0)])
        if hull_ratio < 0.43:
            positions.extend([(-3.0, 9.0), (25.0, 5.0)])
        for index, (local_x, local_y) in enumerate(positions):
            local_x *= WORLD_SHIP_RENDER_SCALE
            local_y *= WORLD_SHIP_RENDER_SCALE
            world_x = x + math.cos(angle) * local_x - math.sin(angle) * local_y
            world_y = y + math.sin(angle) * local_x + math.cos(angle) * local_y
            point = self.world_to_screen(world_x, world_y)
            radius = max(1, int((3.2 + index * 0.30) * self.camera_zoom * WORLD_SHIP_RENDER_SCALE))
            pygame.draw.circle(self.screen, (35, 25, 21), point, radius + 1)
            pygame.draw.circle(self.screen, (105, 55, 35), point, max(1, radius - 1))
            if hull_ratio < 0.43 and index in (1, 3):
                endpoint = self.world_to_screen(world_x + math.cos(angle) * 4.0,
                                                world_y + math.sin(angle) * 4.0)
                pygame.draw.line(self.screen, (42, 29, 23), point, endpoint, max(1, int(1.5 * self.camera_zoom)))

        # Individual cannon impacts leave persistent scars at their actual
        # strike positions, rather than only changing a generic damage level.
        for mark in (damage_marks or [])[-18:]:
            local_x = float(mark.get("x", 0.0)) * WORLD_SHIP_RENDER_SCALE
            local_y = float(mark.get("y", 0.0)) * WORLD_SHIP_RENDER_SCALE
            world_x = x + math.cos(angle) * local_x - math.sin(angle) * local_y
            world_y = y + math.sin(angle) * local_x + math.cos(angle) * local_y
            point = self.world_to_screen(world_x, world_y)
            radius = max(1, int(float(mark.get("size", 3.0)) * self.camera_zoom * WORLD_SHIP_RENDER_SCALE))
            pygame.draw.circle(self.screen, (27, 22, 19), point, radius + 1)
            pygame.draw.circle(self.screen, (112, 62, 39), point, max(1, radius - 1))
            crack_angle = angle + float(mark.get("angle", 0.0))
            crack_length = float(mark.get("length", 10.0)) * WORLD_SHIP_RENDER_SCALE
            end_world = (world_x + math.cos(crack_angle) * crack_length,
                         world_y + math.sin(crack_angle) * crack_length)
            end_point = self.world_to_screen(*end_world)
            pygame.draw.line(self.screen, (37, 25, 20), point, end_point,
                             max(1, int(1.6 * self.camera_zoom)))
            branch_world = (world_x + math.cos(crack_angle + 0.85) * crack_length * 0.52,
                            world_y + math.sin(crack_angle + 0.85) * crack_length * 0.52)
            pygame.draw.line(self.screen, (54, 34, 25), point, self.world_to_screen(*branch_world),
                             max(1, int(self.camera_zoom)))
        if hit_flash > 0.0:
            radius = max(10, int(30 * self.camera_zoom))
            pygame.draw.circle(self.screen, (244, 205, 126), self.world_to_screen(x, y), radius, max(1, int(2 * self.camera_zoom)))

    def draw_floating_debris(self):
        for piece in getattr(self, "floating_debris", []):
            if not self.world_point_visible(piece["x"], piece["y"], 100.0):
                continue
            sx, sy = self.world_to_screen(piece["x"], piece["y"])
            if sx < -80 or sy < -80 or sx > self.screen.get_width() + 80 or sy > self.screen.get_height() + 80:
                continue
            fade = min(1.0, max(0.0, piece.get("life", 0.0) / 12.0))
            angle = float(piece.get("angle", 0.0))
            dx, dy = math.cos(angle), math.sin(angle)
            px, py = -dy, dx
            length = max(3.0, float(piece.get("length", 15.0)) * self.camera_zoom)
            width = max(2.0, float(piece.get("width", 5.0)) * self.camera_zoom)
            shape = piece.get("shape", "sail" if piece.get("cloth") else "plank")
            if shape == "sail":
                points = [
                    (int(sx - dx * length * 0.52), int(sy - dy * length * 0.52)),
                    (int(sx + dx * length * 0.46 - px * width * 0.52), int(sy + dy * length * 0.46 - py * width * 0.52)),
                    (int(sx + dx * length * 0.34 + px * width * 0.58), int(sy + dy * length * 0.34 + py * width * 0.58)),
                    (int(sx - dx * length * 0.34 + px * width * 0.22), int(sy - dy * length * 0.34 + py * width * 0.22)),
                ]
                color = (172, 165, 139)
                color = tuple(int(channel * fade + 35 * (1.0 - fade)) for channel in color)
                pygame.draw.polygon(self.screen, color, points)
                pygame.draw.lines(self.screen, (91, 83, 67), True, points, 1)
                pygame.draw.line(self.screen, (125, 111, 87), points[0], points[2], 1)
            elif shape == "mast":
                points = [
                    (int(sx - dx * length * 0.5 - px * width * 0.5), int(sy - dy * length * 0.5 - py * width * 0.5)),
                    (int(sx + dx * length * 0.5 - px * width * 0.5), int(sy + dy * length * 0.5 - py * width * 0.5)),
                    (int(sx + dx * length * 0.5 + px * width * 0.5), int(sy + dy * length * 0.5 + py * width * 0.5)),
                    (int(sx - dx * length * 0.5 + px * width * 0.5), int(sy - dy * length * 0.5 + py * width * 0.5)),
                ]
                pygame.draw.polygon(self.screen, (82, 55, 36), points)
                pygame.draw.line(self.screen, (174, 129, 78), points[0], points[3], 1)
                pygame.draw.line(self.screen, (49, 39, 30), points[1], points[2], 1)
                band_x = int(sx + dx * length * 0.18)
                band_y = int(sy + dy * length * 0.18)
                pygame.draw.circle(self.screen, (190, 151, 95), (band_x, band_y), max(1, int(width * 0.75)))
            else:
                points = [
                    (int(sx - dx * length * 0.5 - px * width * 0.32), int(sy - dy * length * 0.5 - py * width * 0.32)),
                    (int(sx + dx * length * 0.5 - px * width * 0.22), int(sy + dy * length * 0.5 - py * width * 0.22)),
                    (int(sx + dx * length * 0.5 + px * width * 0.42), int(sy + dy * length * 0.5 + py * width * 0.42)),
                    (int(sx - dx * length * 0.5 + px * width * 0.28), int(sy - dy * length * 0.5 + py * width * 0.28)),
                ]
                pygame.draw.polygon(self.screen, (145, 101, 60), points)
                pygame.draw.lines(self.screen, (76, 52, 36), True, points, 1)
                pygame.draw.line(self.screen, (195, 149, 91), points[0], points[2], 1)

    def draw_cannon_smoke(self):
        # Powder puffs are drawn above the hull so they remain visible even
        # when the muzzle is close to the ship silhouette at normal zoom.
        for puff in self.cannon_smoke:
            sx, sy = self.world_to_screen(puff["x"], puff["y"])
            life_ratio = max(0.0, min(1.0, puff["life"] / max(0.01, puff["max_life"])))
            radius = max(4, int(puff["radius"] * self.camera_zoom))
            if sx < -radius * 3 or sy < -radius * 3 or sx > self.screen.get_width() + radius * 3 or sy > self.screen.get_height() + radius * 3:
                continue
            alpha = int(205 * life_ratio)
            cloud = pygame.Surface((radius * 3 + 4, radius * 3 + 4), pygame.SRCALPHA)
            center = (radius + 2, radius + 2)
            pygame.draw.circle(cloud, (222, 218, 202, alpha), center, radius)
            pygame.draw.circle(cloud, (185, 185, 177, int(alpha * 0.78)), (center[0] + radius // 2, center[1] - radius // 3), max(2, int(radius * 0.62)))
            pygame.draw.circle(cloud, (205, 203, 191, int(alpha * 0.68)), (center[0] - radius // 2, center[1] + radius // 4), max(2, int(radius * 0.48)))
            self.screen.blit(cloud, (sx - center[0], sy - center[1]))

    def draw_cannon_impacts(self):
        for mark in getattr(self, "ground_damage_marks", []):
            if not self.world_point_visible(mark["x"], mark["y"], 35.0):
                continue
            sx, sy = self.world_to_screen(mark["x"], mark["y"])
            radius = max(1, int(mark["size"] * self.camera_zoom))
            pygame.draw.circle(self.screen, (75, 67, 53), (sx, sy), radius, max(1, int(self.camera_zoom)))
            pygame.draw.circle(self.screen, (154, 133, 101), (sx, sy), max(1, radius // 2), 1)
        for impact in getattr(self, "cannon_impacts", []):
            if not self.world_point_visible(impact["x"], impact["y"], 70.0):
                continue
            sx, sy = self.world_to_screen(impact["x"], impact["y"])
            ratio = max(0.0, min(1.0, impact["life"] / max(0.01, impact["max_life"])))
            radius = max(2, int(impact["radius"] * self.camera_zoom))
            alpha = int(220 * ratio)
            if impact["kind"] == "ship":
                pygame.draw.circle(self.screen, (235, 211, 158), (sx, sy), radius, max(1, int(2 * self.camera_zoom)))
                for angle in (0.0, 1.25, 2.5, 3.75, 5.0):
                    ex = sx + int(math.cos(angle) * radius * 1.35)
                    ey = sy + int(math.sin(angle) * radius * 1.35)
                    pygame.draw.line(self.screen, (222, 194, 139), (sx, sy), (ex, ey), max(1, int(2 * self.camera_zoom)))
            else:
                pygame.draw.circle(self.screen, (104, 91, 69), (sx, sy), radius, max(1, int(2 * self.camera_zoom)))
                pygame.draw.circle(self.screen, (211, 190, 145), (sx, sy), max(2, int(radius * 0.48)), max(1, int(self.camera_zoom)))
                for angle in (0.4, 1.8, 3.2, 4.7):
                    ex = sx + int(math.cos(angle) * radius * 1.5)
                    ey = sy + int(math.sin(angle) * radius * 1.5)
                    pygame.draw.line(self.screen, (190, 166, 122), (sx, sy), (ex, ey), max(1, int(self.camera_zoom)))

    def draw_cannonballs(self):
        for ball in self.projectiles:
            if not self.world_point_visible(ball.x, ball.y, 40.0):
                continue
            pos = self.world_to_screen(ball.x, ball.y)
            radius = max(2, int(4.5 * self.camera_zoom))
            pygame.draw.circle(self.screen, (23, 22, 21), pos, radius)
            pygame.draw.circle(self.screen, (129, 113, 87), (pos[0] - 1, pos[1] - 1), max(1, radius // 2))
            trail = self.world_to_screen(ball.x - ball.vx * 0.025, ball.y - ball.vy * 0.025)
            pygame.draw.line(self.screen, (184, 177, 151), trail, pos, max(1, radius // 2))

    def draw_vessel_wakes(self):
        try:
            real_dt = max(0.0, min(0.10, self.clock.get_time() / 1000.0))
        except (AttributeError, TypeError, ValueError):
            real_dt = 1.0 / 60.0
        simulation_dt = max(0.0, float(getattr(self, "_wake_simulation_dt", 0.0)))
        self._wake_simulation_dt = 0.0
        age_dt = simulation_dt if simulation_dt > 0.0 else real_dt
        lifetime = 1.45
        states = getattr(self, "_vessel_wake_states", None)
        if states is None:
            states = {}
            self._vessel_wake_states = states
        vessels = [("player", self.ship_x, self.ship_y, self.ship_vx, self.ship_vy,
                    self.current_ship, not self.docked_port and not self.player_sinking_active and not self.player_lost)]
        for group_name, group in (("fleet", self.fleet), ("traffic", self.traffic_ships), ("pirates", self.pirates)):
            for vessel in group:
                if group_name == "fleet" and getattr(vessel, "parked_port", ""):
                    continue
                sinking = bool(getattr(vessel, "sinking", False))
                alive = getattr(vessel, "hull", 1) > 0 and not getattr(vessel, "dead", False)
                can_emit = alive and not sinking
                if group_name == "traffic":
                    can_emit = can_emit and not getattr(vessel, "berth_port", "")
                vessels.append((group_name, vessel.x, vessel.y, vessel.vx, vessel.vy,
                                vessel.ship_type, can_emit, vessel))
        wake_surface = getattr(self, "_wake_overlay", None)
        if wake_surface is None or wake_surface.get_size() != self.screen.get_size():
            self._wake_overlay = pygame.Surface(self.screen.get_size(), pygame.SRCALPHA)
            wake_surface = self._wake_overlay
        wake_surface.fill((0, 0, 0, 0))
        active_keys = set()
        for vessel_data in vessels:
            if len(vessel_data) == 7:
                group_name, x, y, vx, vy, ship_type, can_emit = vessel_data
                vessel = None
            else:
                group_name, x, y, vx, vy, ship_type, can_emit, vessel = vessel_data
            key = (group_name, id(vessel) if vessel is not None else 0)
            active_keys.add(key)
            state = states.setdefault(key, {"samples": [], "last_stern": None})
            samples = state["samples"]
            if age_dt > 0.0:
                samples[:] = [(sx, sy, heading, age + age_dt, strength)
                              for sx, sy, heading, age, strength in samples
                              if age + age_dt < lifetime]
            if can_emit:
                speed = math.hypot(vx, vy)
            else:
                speed = 0.0
            visible = self.world_point_visible(x, y, 650.0)
            if speed > 12.0 and visible:
                direction = math.atan2(vy, vx)
                ship_data = SHIP_CLASSES.get(ship_type, SHIP_CLASSES["Sloop"])
                stern_distance = ship_data.get("length", 90.0) * 0.46
                stern_x = x - math.cos(direction) * stern_distance
                stern_y = y - math.sin(direction) * stern_distance
                previous = state["last_stern"]
                if previous is not None:
                    dx = stern_x - previous[0]
                    dy = stern_y - previous[1]
                    distance = math.hypot(dx, dy)
                    if distance > 520.0:
                        samples.clear()
                    elif distance > 0.08:
                        steps = max(1, min(24, int(math.ceil(distance / 22.0))))
                        max_speed = max(80.0, ship_data.get("speed", 180.0))
                        strength = min(1.0, max(0.24, speed / (max_speed * 0.78)))
                        heading = math.degrees(direction)
                        for step in range(1, steps + 1):
                            fraction = step / steps
                            samples.append((previous[0] + dx * fraction,
                                            previous[1] + dy * fraction,
                                            heading, age_dt * (1.0 - fraction), strength))
                state["last_stern"] = (stern_x, stern_y)
            else:
                state["last_stern"] = None
            if len(samples) > 92:
                del samples[:-92]
            if not samples:
                continue
            zoom = max(0.1, self.camera_zoom)
            for sx_world, sy_world, heading, age, strength in samples:
                fade = max(0.0, 1.0 - age / lifetime) * strength
                if fade < 0.035:
                    continue
                sx, sy = self.world_to_screen(sx_world, sy_world)
                width_world = (18.0 + age * 38.0) * (0.6 + strength * 0.55)
                length_world = 28.0 + age * 24.0
                radius_x = max(2.0, width_world * zoom)
                radius_y = max(2.0, length_world * zoom * 0.42)
                reach = radius_x + radius_y
                if (sx + reach < 0 or sx - reach > wake_surface.get_width()
                        or sy + reach < 0 or sy - reach > wake_surface.get_height()):
                    continue
                alpha = int(8 + 15 * fade)
                angle = math.radians(heading)
                forward_x, forward_y = math.cos(angle), math.sin(angle)
                side_x, side_y = -forward_y, forward_x
                shape = []
                inner_shape = []
                for point_index in range(14):
                    theta = math.tau * point_index / 14.0
                    along = math.cos(theta) * radius_y
                    across = math.sin(theta) * radius_x
                    shape.append((int(sx + forward_x * along + side_x * across),
                                  int(sy + forward_y * along + side_y * across)))
                    inner_shape.append((int(sx + forward_x * along * 0.76 + side_x * across * 0.70),
                                        int(sy + forward_y * along * 0.76 + side_y * across * 0.70)))
                pygame.draw.polygon(wake_surface, (119, 170, 178, alpha), shape)
                pygame.draw.polygon(wake_surface, (143, 187, 188, max(3, alpha // 2)), inner_shape)
        for stale_key in tuple(states):
            if stale_key not in active_keys:
                del states[stale_key]
        self.screen.blit(wake_surface, (0, 0))

    def draw_world(self):
        self.update_camera()
        self._world_label_rects = []
        self.draw_ocean()
        self.draw_islands()
        self.draw_island_settlements()
        self.draw_reefs()
        self.draw_treasure_features()
        self.draw_shipwrecks()
        self.draw_day_job_target()
        for port in self.ports:
            self.draw_port(port)
        self.draw_mission_waypoint()
        self.draw_vessel_wakes()
        self.draw_floating_debris()
        for escort in self.fleet:
            if getattr(escort, "parked_port", ""):
                continue
            if (escort.hull > 0 or getattr(escort, "sinking", False)) and self.world_point_visible(escort.x, escort.y, 240.0):
                progress = min(1.0, escort.sink_elapsed / NPC_SINK_DURATION) if getattr(escort, "sinking", False) else 0.0
                self.draw_ship(escort.x, escort.y, escort.heading, False, escort.hull, escort.max_hull,
                               allied=True, ship_type=escort.ship_type, hit_flash=getattr(escort, "hit_flash", 0.0),
                               sinking_progress=progress, damage_marks=getattr(escort, "damage_marks", []),
                               customisation=getattr(escort, "customisation", None),
                               rower_count=ship_rower_count(escort.ship_type, getattr(escort, "crew", None)),
                               cannon_loadout=getattr(escort, "cannon_loadout", None),
                               cannon_upgrade=(getattr(escort, "upgrades", {}) or {}).get("cannons", 0),
                               sinking_elapsed=getattr(escort, "sink_elapsed", 0.0),
                               sinking_direction=getattr(escort, "sink_list_direction", 1.0),
                               sinking_spin=getattr(escort, "sink_spin", 0.0),
                               sinking_drift=(getattr(escort, "sink_drift_x", escort.vx), getattr(escort, "sink_drift_y", escort.vy)))
                escort_disabled = self.ship_is_disabled(escort)
                if escort_disabled:
                    self.draw_disabled_ship_indicator(escort.x, escort.y)
                if progress < 0.85:
                    label_pos = self.world_to_screen(escort.x, escort.y - 56)
                    label = f"{escort.name} · DISABLED" if escort_disabled else (f"{escort.name} · allied support" if getattr(escort, "mission_support_for", "") else escort.name)
                    self.draw_world_label(label, label_pos, self.tiny_font,
                                          (255, 209, 183) if escort_disabled else (210, 237, 220),
                                          (64, 29, 24) if escort_disabled else (25, 48, 42), max_width=190)
        for traffic in self.traffic_ships:
            if (traffic.hull > 0 or getattr(traffic, "sinking", False)) and self.world_point_visible(traffic.x, traffic.y, 240.0):
                progress = min(1.0, traffic.sink_elapsed / NPC_SINK_DURATION) if getattr(traffic, "sinking", False) else 0.0
                self.draw_ship(traffic.x, traffic.y, traffic.heading, False, traffic.hull, traffic.max_hull,
                               rowing=bool(getattr(traffic, "npc_oars_deployed", False) and not self.ship_is_disabled(traffic)),
                               ship_type=traffic.ship_type, faction=traffic.role,
                               hit_flash=getattr(traffic, "hit_flash", 0.0), sinking_progress=progress,
                               damage_marks=getattr(traffic, "damage_marks", []),
                               rower_count=ship_rower_count(traffic.ship_type, getattr(traffic, "crew", None)),
                               sinking_elapsed=getattr(traffic, "sink_elapsed", 0.0),
                               sinking_direction=getattr(traffic, "sink_list_direction", 1.0),
                               sinking_spin=getattr(traffic, "sink_spin", 0.0),
                               sinking_drift=(getattr(traffic, "sink_drift_x", traffic.vx), getattr(traffic, "sink_drift_y", traffic.vy)))
                traffic_disabled = self.ship_is_disabled(traffic)
                if traffic_disabled:
                    self.draw_disabled_ship_indicator(traffic.x, traffic.y)
                if self.camera_zoom > 0.82 and progress < 0.85:
                    label_pos = self.world_to_screen(traffic.x, traffic.y - 54)
                    traffic_label = f"{traffic.name} · DISABLED" if traffic_disabled else f"{traffic.name} · {traffic.role.title()}"
                    self.draw_world_label(traffic_label, label_pos, self.tiny_font,
                                          (255, 209, 183) if traffic_disabled else (234, 229, 196),
                                          (64, 29, 24) if traffic_disabled else (29, 47, 53), max_width=220)
        for pirate in self.pirates:
            if (not pirate.dead or getattr(pirate, "sinking", False)) and self.world_point_visible(pirate.x, pirate.y, 240.0):
                progress = min(1.0, pirate.sink_elapsed / NPC_SINK_DURATION) if getattr(pirate, "sinking", False) else 0.0
                self.draw_ship(pirate.x, pirate.y, pirate.heading, False, pirate.hull, pirate.max_hull,
                               rowing=bool(getattr(pirate, "npc_oars_deployed", False) and not self.ship_is_disabled(pirate)),
                               ship_type=pirate.ship_type, faction=getattr(pirate, "faction", FACTION_SETTINGS["PIRATE_FACTION"]),
                               hit_flash=getattr(pirate, "hit_flash", 0.0),
                               sinking_progress=progress, damage_marks=getattr(pirate, "damage_marks", []),
                               rower_count=ship_rower_count(pirate.ship_type, getattr(pirate, "crew", None)),
                               sinking_elapsed=getattr(pirate, "sink_elapsed", 0.0),
                               sinking_direction=getattr(pirate, "sink_list_direction", 1.0),
                               sinking_spin=getattr(pirate, "sink_spin", 0.0),
                               sinking_drift=(getattr(pirate, "sink_drift_x", pirate.vx), getattr(pirate, "sink_drift_y", pirate.vy)))
                pirate_disabled = self.ship_is_disabled(pirate)
                if pirate_disabled:
                    self.draw_disabled_ship_indicator(pirate.x, pirate.y)
                if pirate.objective_target and progress < 0.85 and not pirate_disabled:
                    target_pos = self.world_to_screen(pirate.x, pirate.y)
                    pygame.draw.circle(self.screen, (255, 185, 92), target_pos, max(17, int(27 * self.camera_zoom)), max(2, int(3 * self.camera_zoom)))
                if self.camera_zoom > 0.72 and progress < 0.85:
                    label_pos = self.world_to_screen(pirate.x, pirate.y - 52)
                    label_text = f"{pirate.name} · DISABLED" if pirate_disabled else pirate.name
                    label_color = (255, 191, 150) if pirate_disabled else ((255, 191, 113) if pirate.objective_target else (255, 224, 185))
                    self.draw_world_label(label_text, label_pos, self.tiny_font, label_color,
                                          (64, 29, 24) if pirate_disabled else (37, 28, 24), max_width=220)
        if self.player_sinking_active:
            self.draw_ship(self.ship_x, self.ship_y, self.ship_heading, True, self.player_hull, self.player_max_hull,
                           rowing=False, ship_type=self.current_ship,
                           sinking_progress=min(1.0, self.player_sink_elapsed / PLAYER_SINK_DURATION),
                           damage_marks=self.player_damage_marks, customisation=self.ship_customisation,
                           sinking_elapsed=self.player_sink_elapsed,
                           sinking_direction=getattr(self, "player_sink_direction", 1.0),
                           sinking_spin=getattr(self, "player_sink_spin", 0.0),
                           sinking_drift=(getattr(self, "player_sink_drift_x", self.ship_vx), getattr(self, "player_sink_drift_y", self.ship_vy)),
                           sail_setting=self.sail_setting, rower_count=self.player_ship_stats()["rowers"],
                           cannon_loadout=self.cannon_loadout, cannon_upgrade=self.upgrades.get("cannons", 0))
        elif not self.player_lost:
            self.draw_ship(self.ship_x, self.ship_y, self.ship_heading, True, self.player_hull, self.player_max_hull,
                           rowing=self.oars_deployed and not self.ship_is_disabled(self), ship_type=self.current_ship, hit_flash=self.player_hit_flash,
                           damage_marks=self.player_damage_marks, customisation=self.ship_customisation,
                           sail_setting=self.sail_setting, rower_count=self.player_ship_stats()["rowers"],
                           cannon_loadout=self.cannon_loadout, cannon_upgrade=self.upgrades.get("cannons", 0))
            if self.ship_is_disabled(self):
                self.draw_disabled_ship_indicator(self.ship_x, self.ship_y)
        selected_vessel = self.selected_vessel_is_available()
        if selected_vessel is not None:
            selected_x = self.ship_x if selected_vessel is self else selected_vessel.x
            selected_y = self.ship_y if selected_vessel is self else selected_vessel.y
            if self.world_point_visible(selected_x, selected_y, 180.0):
                selected_outline = [self.world_to_screen(*point) for point in self.vessel_hull_polygon(selected_vessel)]
                outline_left = int(math.floor(min(point[0] for point in selected_outline)))
                outline_top = int(math.floor(min(point[1] for point in selected_outline)))
                outline_right = int(math.ceil(max(point[0] for point in selected_outline)))
                outline_bottom = int(math.ceil(max(point[1] for point in selected_outline)))
                outline_surface = pygame.Surface(
                    (max(1, outline_right - outline_left + 4), max(1, outline_bottom - outline_top + 4)),
                    pygame.SRCALPHA,
                )
                local_outline = [(int(round(x - outline_left + 2)), int(round(y - outline_top + 2)))
                                 for x, y in selected_outline]
                outline_width = max(1, min(2, int(round(self.camera_zoom))))
                pygame.draw.polygon(outline_surface, (194, 174, 139, 112), local_outline, outline_width)
                self.screen.blit(outline_surface, (outline_left - 2, outline_top - 2))
        self.draw_cannon_smoke()
        self.draw_cannonballs()
        self.draw_cannon_impacts()
        self.draw_weather_effects()

    def draw_navigation_compass(self):
        target = self.navigation_target()
        if not target:
            return
        target_name, target_x, target_y, target_kind = target
        dx, dy = target_x - self.ship_x, target_y - self.ship_y
        distance = math.hypot(dx, dy)
        bearing = math.degrees(math.atan2(dy, dx)) % 360.0
        relative = math.radians(angle_difference(bearing, self.ship_heading))
        directions = ("E", "SE", "S", "SW", "W", "NW", "N", "NE")
        cardinal = directions[int((bearing + 22.5) // 45.0) % 8]
        width = self.screen.get_width()
        box_y = 16 if width >= 960 else 299
        if box_y + 58 > self.screen.get_height() - 12:
            box_y = max(12, self.screen.get_height() - 70)
        box = pygame.Rect(width // 2 - 150, box_y, 300, 58)
        pygame.draw.rect(self.screen, (37, 27, 20), box.inflate(6, 6), border_radius=6)
        pygame.draw.rect(self.screen, (110, 76, 46), box, border_radius=6)
        pygame.draw.rect(self.screen, (220, 187, 126), box.inflate(-5, -5), 1, border_radius=5)
        arrow_cx, arrow_cy = box.x + 27, box.centery
        tip = (int(arrow_cx + math.sin(relative) * 16), int(arrow_cy - math.cos(relative) * 16))
        left = (int(arrow_cx + math.sin(relative + 2.45) * 11), int(arrow_cy - math.cos(relative + 2.45) * 11))
        right = (int(arrow_cx + math.sin(relative - 2.45) * 11), int(arrow_cy - math.cos(relative - 2.45) * 11))
        pygame.draw.polygon(self.screen, (246, 210, 139), [tip, left, right])
        title = fit_text_surface(self.tiny_font, f"COURSE TO {target_name.upper()}", (249, 224, 178), box.width - 54, 22)
        detail = fit_text_surface(self.tiny_font, f"{distance:,.0f} chart units  ·  {cardinal}", (235, 216, 184), box.width - 54, 20)
        self.screen.blit(title, (box.x + 48, box.y + 7))
        self.screen.blit(detail, (box.x + 48, box.y + 31))

    def draw_mission_waypoint(self):
        target = self.mission_navigation_target()
        if not target:
            target = self.treasure_navigation_target()
        if not target:
            return
        target_name, target_x, target_y, target_kind = target
        sx, sy = self.world_to_screen(target_x, target_y)
        pulse = 23 + int((math.sin(self.world_time * 3.0) + 1.0) * 5)
        color = (255, 201, 111) if target_kind == "battlefield" else (255, 230, 160)
        if -80 <= sx <= self.screen.get_width() + 80 and -80 <= sy <= self.screen.get_height() + 80:
            pygame.draw.circle(self.screen, color, (sx, sy), max(10, int(pulse * self.camera_zoom)), max(2, int(3 * self.camera_zoom)))
            pygame.draw.line(self.screen, color, (sx - 13, sy), (sx + 13, sy), max(2, int(3 * self.camera_zoom)))
            pygame.draw.line(self.screen, color, (sx, sy - 13), (sx, sy + 13), max(2, int(3 * self.camera_zoom)))
            caption = ("BATTLE WATERS" if target_kind == "battlefield" else
                       "TREASURE BEACH" if target_kind == "treasure" else
                       "NEXT PORT CALL" if target_kind == "waypoint" else "MISSION PORT")
            self.draw_world_label(f"{caption}: {target_name.upper()}",
                                  (sx, sy - max(31, int(38 * self.camera_zoom))), self.tiny_font,
                                  (255, 229, 176), (39, 29, 21), max_width=270)

    def draw_hud(self):
        width, height = self.screen.get_size()
        panel = pygame.Rect(18, 50, 480, 300)
        pygame.draw.rect(self.screen, (38, 25, 19), panel.inflate(6, 6), border_radius=7)
        pygame.draw.rect(self.screen, (120, 77, 43), panel, border_radius=6)
        pygame.draw.rect(self.screen, (221, 185, 122), panel.inflate(-6, -6), 2, border_radius=5)
        title = fit_text_surface(self.title_font, "MARE LIBERUM", (247, 221, 170), panel.width - 28, 48)
        self.screen.blit(title, (panel.x + 14, panel.y + 7))
        gold_text = fit_text_surface(self.small_font, f"Pieces of eight: {format_gold(self.gold)} g", (255, 236, 193), panel.width - 32, 31)
        self.screen.blit(gold_text, (panel.x + 16, panel.y + 63))
        hull_text = fit_text_surface(self.small_font, f"Hull {int(100 * self.player_hull / max(1, self.player_max_hull))}%", (245, 224, 185), 98, 31)
        self.screen.blit(hull_text, (panel.x + 16, panel.y + 112))
        bar = pygame.Rect(panel.x + 121, panel.y + 119, 112, 13)
        pygame.draw.rect(self.screen, (37, 31, 25), bar)
        fill = pygame.Rect(bar.x, bar.y, int(bar.width * self.player_hull / max(1, self.player_max_hull)), bar.height)
        pygame.draw.rect(self.screen, (159, 55, 42), fill)
        pygame.draw.rect(self.screen, (232, 202, 155), bar, 1)
        speed = math.hypot(self.ship_vx, self.ship_vy)
        if self.ship_is_disabled(self):
            way_text = fit_text_surface(self.small_font, "DISABLED · AWAITING AID", (255, 174, 145), 220, 31)
        else:
            way_text = fit_text_surface(self.small_font, f"Spd: {int(speed)} kn", (255, 236, 193), 220, 31)
        self.screen.blit(way_text, (panel.x + 260, panel.y + 112))
        ship_line = fit_text_surface(self.tiny_font, f"Flagship: {self.player_ship_name}", (255, 236, 193), panel.width - 32, 23)
        order_display = {"fight": "Fight", "hold_fire": "Hold fire", "gather": "Gather", "follow": "Follow"}.get(self.fleet_order, self.fleet_order.title())
        personal_escort_count = len(self.personal_fleet_entries())
        support_count = sum(1 for escort in self.fleet if getattr(escort, "mission_support_for", ""))
        fleet_status = f"{self.current_ship}  |  Escorts: {personal_escort_count}"
        if support_count:
            fleet_status += f"  |  Allied support: {support_count}"
        fleet_status += f"  |  Orders: {order_display}"
        fleet_line = fit_text_surface(self.tiny_font, fleet_status, (255, 236, 193), panel.width - 32, 23)
        self.screen.blit(ship_line, (panel.x + 16, panel.y + 147))
        self.screen.blit(fleet_line, (panel.x + 16, panel.y + 171))
        crew_stats = self.player_ship_stats()
        cargo_text = fit_text_surface(
            self.tiny_font,
            f"Crew: {crew_stats['crew']:,}/{crew_stats['max_crew']:,}  ·  Morale {getattr(self, 'player_crew_morale', 65):.0f}  ·  Loyalty {getattr(self, 'player_crew_loyalty', 65):.0f}  ·  Cargo: {self.cargo_load():.1f}/{self.cargo_capacity():.0f} units",
            (255, 236, 193), panel.width - 32, 22
        )
        self.screen.blit(cargo_text, (panel.x + 16, panel.y + 194))
        if self.combat_speed_override_timer > 0.0 and self.auto_slowdown_under_attack:
            speed_label_text = "UNDER ATTACK  ·  SPEED AUTO-REDUCED TO 1×"
            speed_label_color = (255, 175, 130)
        else:
            speed_label_text = f"ATTACK SLOW-DOWN: {'ON' if self.auto_slowdown_under_attack else 'OFF'}  ·  +/- KEYS"
            speed_label_color = (255, 221, 166)
        speed_label = fit_text_surface(self.tiny_font, speed_label_text, speed_label_color, panel.width - 32, 18)
        self.screen.blit(speed_label, (panel.x + 16, panel.y + 210))
        combat_rating = self.player_combat_rating()
        combat_label = fit_text_surface(self.tiny_font, f"COMBAT RATING: {combat_rating:.0f}  ·  Vessels sunk: {int(getattr(self, 'combat_kills', 0))}", (245, 207, 145), panel.width - 32, 18)
        self.screen.blit(combat_label, (panel.x + 16, panel.y + 234))
        self.draw_selected_ship_panel()
        for button_index, (multiplier, button) in enumerate(self.simulation_speed_buttons(), start=1):
            selected = multiplier == self.simulation_speed
            pygame.draw.rect(self.screen, (150, 99, 49) if selected else (68, 48, 33), button, border_radius=4)
            pygame.draw.rect(self.screen, (245, 218, 165) if selected else (157, 116, 71), button, 2, border_radius=4)
            button_text = fit_text_surface(self.tiny_font, f"{multiplier}×", (255, 243, 216), button.width - 6, button.height - 4)
            self.screen.blit(button_text, button_text.get_rect(center=button.center))
        right_x = width - 285
        info = pygame.Rect(right_x, 16, 267, 192)
        pygame.draw.rect(self.screen, (38, 25, 19), info.inflate(6, 6), border_radius=7)
        pygame.draw.rect(self.screen, (120, 77, 43), info, border_radius=6)
        pygame.draw.rect(self.screen, (221, 185, 122), info.inflate(-6, -6), 2, border_radius=5)
        wind_text = fit_text_surface(self.small_font, f"Wind: {int(self.wind_angle)} deg", (255, 236, 193), 175, 28)
        sails_text = fit_text_surface(self.small_font, f"Sails: {int(self.sail_setting * 100)}%", (255, 236, 193), 175, 28)
        zoom_text = fit_text_surface(self.small_font, f"Chart zoom: {int(self.camera_zoom * 100)}%", (255, 236, 193), 175, 28)
        oars_text = fit_text_surface(self.small_font, f"Oars: {'OUT' if self.oars_deployed else 'STOWED'}  (O)", (255, 236, 193), 175, 28)
        self.screen.blit(wind_text, (info.x + 14, info.y + 12))
        self.screen.blit(sails_text, (info.x + 14, info.y + 45))
        self.screen.blit(zoom_text, (info.x + 14, info.y + 78))
        self.screen.blit(oars_text, (info.x + 14, info.y + 109))
        if self.autopilot_active():
            destination = getattr(self, "autopilot_port_name", None) or "charted position"
            helm_text = fit_text_surface(self.tiny_font, f"FIRST MATE AT HELM: {destination}  ·  Arrow key to override", (255, 218, 145), info.width - 24, 19)
            self.screen.blit(helm_text, (info.x + 12, info.y + 151))
        date_label = format_voyage_datetime(self.world_time)
        date_text = fit_text_surface(self.tiny_font, date_label, (255, 236, 193), 300, 20)
        date_box = pygame.Rect(18, 14, 300, 26)
        pygame.draw.rect(self.screen, (31, 22, 17), date_box, border_radius=3)
        pygame.draw.rect(self.screen, (120, 87, 54), date_box, 1, border_radius=3)
        self.screen.blit(date_text, date_text.get_rect(center=date_box.center))
        arrow_center = (info.x + 226, info.y + 64)
        pygame.draw.circle(self.screen, (225, 200, 153), arrow_center, 20, 2)
        direction = math.radians(self.wind_angle)
        tip = (arrow_center[0] + int(math.cos(direction) * 15), arrow_center[1] + int(math.sin(direction) * 15))
        pygame.draw.line(self.screen, (245, 226, 182), arrow_center, tip, 3)
        pygame.draw.circle(self.screen, (245, 226, 182), tip, 3)
        self.draw_navigation_compass()
        self.draw_mini_map()
        if self.mission_result_timer > 0:
            result_width = min(680, width - 48)
            result_box = pygame.Rect(width // 2 - result_width // 2, 222, result_width, 88)
            pygame.draw.rect(self.screen, (37, 25, 18), result_box.inflate(8, 8), border_radius=7)
            pygame.draw.rect(self.screen, (221, 190, 123), result_box, border_radius=6)
            pygame.draw.rect(self.screen, (126, 83, 43), result_box.inflate(-6, -6), 2, border_radius=5)
            heading = fit_text_surface(self.font, "VOYAGE COMPLETE", (255, 230, 173), result_box.width - 28, 32)
            result_detail = (
                f"{self.mission_result_title}  •  Reward: {self.mission_result_reward:,} gold"
                if self.mission_result_reward > 0
                else f"{self.mission_result_title}  •  No payment taken"
            )
            detail = fit_text_surface(self.small_font, result_detail, (255, 239, 207), result_box.width - 32, 25)
            self.screen.blit(heading, heading.get_rect(midtop=(result_box.centerx, result_box.y + 7)))
            self.screen.blit(detail, detail.get_rect(midtop=(result_box.centerx, result_box.y + 49)))
        active = self.active_mission()
        if active:
            objective = self.mission_guidance_text(active)
            quest_box = pygame.Rect(18, height - 190, min(760, width - 36), 84)
            pygame.draw.rect(self.screen, (38, 25, 19), quest_box.inflate(5, 5), border_radius=6)
            pygame.draw.rect(self.screen, (120, 77, 43), quest_box, border_radius=6)
            pygame.draw.rect(self.screen, (221, 185, 122), quest_box.inflate(-5, -5), 1, border_radius=5)
            quest_title = fit_text_surface(self.small_font, active.name.upper(), (250, 222, 168), quest_box.width - 28, 24)
            self.screen.blit(quest_title, (quest_box.x + 14, quest_box.y + 7))
            objective_lines = wrap_text(self.tiny_font, objective, quest_box.width - 28)
            for line_index, line in enumerate(objective_lines[:2]):
                fitted_line = fit_text_surface(self.tiny_font, line, (240, 239, 212), quest_box.width - 28, 18)
                self.screen.blit(fitted_line, (quest_box.x + 14, quest_box.y + 39 + line_index * 20))
        day_job_lines = self.day_job_hud_texts()
        if day_job_lines:
            row_count = min(3, len(day_job_lines))
            day_box_height = 48 + row_count * 25
            if active and width < 1320:
                day_box = pygame.Rect(18, height - 202 - day_box_height, min(720, width - 36), day_box_height)
            else:
                day_box = pygame.Rect(max(18, width - 570), height - 190 - day_box_height + 84, min(552, width - 36), day_box_height)
            pygame.draw.rect(self.screen, (38, 31, 20), day_box.inflate(5, 5), border_radius=6)
            pygame.draw.rect(self.screen, (126, 96, 50), day_box, border_radius=6)
            pygame.draw.rect(self.screen, (229, 197, 125), day_box.inflate(-5, -5), 1, border_radius=5)
            day_title = fit_text_surface(self.small_font, f"DAY WORK  |  {len(self.active_day_jobs)} ACTIVE", (250, 222, 168), day_box.width - 28, 24)
            self.screen.blit(day_title, (day_box.x + 14, day_box.y + 7))
            for line_index, line in enumerate(day_job_lines[:3]):
                fitted_line = fit_text_surface(self.tiny_font, line, (240, 239, 212), day_box.width - 28, 20)
                self.screen.blit(fitted_line, (day_box.x + 14, day_box.y + 35 + line_index * 24))
        if self.near_port and not self.docked_port:
            faction_name = getattr(self.near_port, "faction", FACTION_SETTINGS["DEFAULT_FACTION"])
            prompt = fit_text_surface(self.small_font, f"L  Take nearest open berth at {self.near_port.name} · {faction_name}", (255, 239, 198), width - 54, 34)
            box = prompt.get_rect(center=(width // 2, height - 35)).inflate(25, 13)
            pygame.draw.rect(self.screen, (36, 29, 21), box, border_radius=5)
            self.screen.blit(prompt, prompt.get_rect(center=box.center))
        elif self.docked_port:
            port_record = self.ports_by_name.get(self.docked_port)
            faction_name = getattr(port_record, "faction", FACTION_SETTINGS["DEFAULT_FACTION"])
            standing = self.faction_attitude(faction_name)
            prompt_text = f"{self.docked_port} · {faction_name} ({standing})  |  L: depart  ·  E: port services"
            prompt = fit_text_surface(self.small_font, prompt_text, (255, 239, 198), width - 54, 34)
            box = prompt.get_rect(center=(width // 2, height - 35)).inflate(25, 13)
            pygame.draw.rect(self.screen, (36, 29, 21), box, border_radius=5)
            self.screen.blit(prompt, prompt.get_rect(center=box.center))
        if not self.docked_port:
            bottle = self.nearest_unfound_bottle(175.0)
            site = self.nearest_treasure_shore(230.0)
            wreck = self.nearest_shipwreck(230.0)
            prompt_text = None
            job_interactions = []
            for job in self.active_day_jobs:
                if job.kind not in {"rescue", "survey", "salvage"} or job.stage not in {"rescue", "survey", "salvage"}:
                    continue
                if job.target_x is None or job.target_y is None:
                    continue
                distance = math.hypot(self.ship_x - job.target_x, self.ship_y - job.target_y)
                limit = 185.0 if job.kind == "salvage" else 145.0
                if distance <= limit:
                    job_interactions.append((distance, job))
            if job_interactions:
                nearest_job = min(job_interactions, key=lambda item: item[0])[1]
                prompt_text = {
                    "rescue": "R  Bring the stranded crew aboard",
                    "survey": "R  Take the chart soundings",
                    "salvage": "R  Recover the sealed dispatch case",
                }[nearest_job.kind]
            elif wreck and not wreck.fully_salvaged:
                prompt_text = f"R  Investigate the wreck of {wreck.name}"
            elif wreck and wreck.fully_salvaged:
                prompt_text = f"The wreck of {wreck.name} has been salvaged"
            elif bottle:
                prompt_text = "R  Recover the bottle and its treasure chart"
            elif site and site.map_found and not site.dug:
                prompt_text = f"R  Search the beach of {site.island_name}"
            elif site and site.dug:
                prompt_text = f"Treasure claimed on {site.island_name}"
            elif site and not site.map_found:
                prompt_text = f"{site.island_name}: an uncharted beach — find a treasure map"
            if prompt_text:
                prompt = fit_text_surface(self.small_font, prompt_text, (255, 239, 198), width - 58, 30)
                box = prompt.get_rect(center=(width // 2, height - 78)).inflate(28, 14)
                box.clamp_ip(self.screen.get_rect())
                pygame.draw.rect(self.screen, (36, 29, 21), box, border_radius=5)
                pygame.draw.rect(self.screen, (157, 116, 71), box, 2, border_radius=5)
                self.screen.blit(prompt, prompt.get_rect(center=box.center))

    def draw_mini_map(self):
        width, height = self.screen.get_size()
        rect = pygame.Rect(width - 230, 218, 210, 145)
        pygame.draw.rect(self.screen, (29, 39, 36), rect.inflate(6, 6), border_radius=5)
        pygame.draw.rect(self.screen, (154, 119, 76), rect, border_radius=4)
        inner = rect.inflate(-7, -7)
        zoom = max(0.1, self.camera_zoom)
        map_scale = min(inner.width / max(1.0, width / zoom * 1.3),
                        inner.height / max(1.0, height / zoom * 1.3))
        view_width = inner.width / max(0.0001, map_scale)
        view_height = inner.height / max(0.0001, map_scale)
        left = self.camera_x - view_width / 2
        top = self.camera_y - view_height / 2
        sx = inner.width / view_width
        sy = inner.height / view_height
        previous_clip = self.screen.get_clip()
        self.screen.set_clip(inner)
        for polygon in self.land:
            points = [(inner.x + int((x - left) * sx), inner.y + int((y - top) * sy)) for x, y in polygon]
            pygame.draw.polygon(self.screen, (75, 123, 78), points)
            pygame.draw.lines(self.screen, (190, 171, 120), True, points, 1)
        for site in self.treasure_sites:
            if site.revealed:
                points = [(inner.x + int((x - left) * sx), inner.y + int((y - top) * sy)) for x, y in site.polygon]
                pygame.draw.polygon(self.screen, (73, 132, 81), points)
                pygame.draw.lines(self.screen, (208, 188, 135), True, points, 1)
        for port in self.ports:
            px = inner.x + int((port.x - left) * sx)
            py = inner.y + int((port.y - top) * sy)
            if inner.collidepoint(px, py):
                pygame.draw.circle(self.screen, FACTION_COLOURS.get(getattr(port, "faction", FACTION_SETTINGS["DEFAULT_FACTION"]), (243, 210, 139)), (px, py), 3)
        for wreck in getattr(self, "shipwrecks", []):
            if wreck.discovered:
                wx = inner.x + int((wreck.x - left) * sx)
                wy = inner.y + int((wreck.y - top) * sy)
                if inner.collidepoint(wx, wy):
                    pygame.draw.line(self.screen, (237, 207, 150), (wx - 3, wy - 3), (wx + 3, wy + 3), 2)
                    pygame.draw.line(self.screen, (237, 207, 150), (wx - 3, wy + 3), (wx + 3, wy - 3), 2)
        for pirate in self.pirates:
            if not pirate.dead:
                px = inner.x + int((pirate.x - left) * sx)
                py = inner.y + int((pirate.y - top) * sy)
                if inner.collidepoint(px, py):
                    color = (255, 177, 74) if pirate.objective_target else (184, 60, 49)
                    radius = 4 if pirate.objective_target else 2
                    pygame.draw.circle(self.screen, color, (px, py), radius)
        for traffic in self.traffic_ships:
            if traffic.hull > 0:
                px = inner.x + int((traffic.x - left) * sx)
                py = inner.y + int((traffic.y - top) * sy)
                if inner.collidepoint(px, py):
                    color = (105, 222, 200) if traffic.role == "merchant" else (220, 216, 170) if traffic.role in {"fishing", "whaler"} else (140, 177, 231)
                    pygame.draw.circle(self.screen, color, (px, py), 2)
        for escort in getattr(self, "fleet", []):
            if escort.hull > 0 and not escort.sinking:
                ex = inner.x + int((escort.x - left) * sx)
                ey = inner.y + int((escort.y - top) * sy)
                if inner.collidepoint(ex, ey):
                    points = [(ex, ey - 4), (ex + 4, ey), (ex, ey + 4), (ex - 4, ey)]
                    pygame.draw.polygon(self.screen, (15, 42, 52), points)
                    pygame.draw.polygon(self.screen, (107, 221, 229), points, 1)
        viewport_left = inner.x + int((self.camera_x - width / (2.0 * zoom) - left) * sx)
        viewport_right = inner.x + int((self.camera_x + width / (2.0 * zoom) - left) * sx)
        viewport_top = inner.y + int((self.camera_y - height / (2.0 * zoom) - top) * sy)
        viewport_bottom = inner.y + int((self.camera_y + height / (2.0 * zoom) - top) * sy)
        viewport = pygame.Rect(viewport_left, viewport_top, max(1, viewport_right - viewport_left), max(1, viewport_bottom - viewport_top))
        viewport_clip = viewport.clip(inner)
        if viewport_clip.width > 0 and viewport_clip.height > 0:
            pygame.draw.rect(self.screen, (221, 207, 159), viewport_clip, 1)
        ship_raw_x = inner.x + int((self.ship_x - left) * sx)
        ship_raw_y = inner.y + int((self.ship_y - top) * sy)
        ship_visible = inner.collidepoint(ship_raw_x, ship_raw_y)
        player_px = max(inner.left + 6, min(inner.right - 7, ship_raw_x))
        player_py = max(inner.top + 6, min(inner.bottom - 7, ship_raw_y))
        heading = math.radians(self.ship_heading)
        if ship_visible:
            tip = (player_px + int(math.cos(heading) * 6), player_py + int(math.sin(heading) * 6))
            rear_left = (player_px + int(math.cos(heading + 2.45) * 5), player_py + int(math.sin(heading + 2.45) * 5))
            rear_right = (player_px + int(math.cos(heading - 2.45) * 5), player_py + int(math.sin(heading - 2.45) * 5))
            pygame.draw.polygon(self.screen, (255, 250, 222), [tip, rear_left, rear_right])
        else:
            bearing = math.atan2(ship_raw_y - inner.centery, ship_raw_x - inner.centerx)
            tip = (player_px + int(math.cos(bearing) * 7), player_py + int(math.sin(bearing) * 7))
            rear_left = (player_px + int(math.cos(bearing + 2.5) * 6), player_py + int(math.sin(bearing + 2.5) * 6))
            rear_right = (player_px + int(math.cos(bearing - 2.5) * 6), player_py + int(math.sin(bearing - 2.5) * 6))
            pygame.draw.polygon(self.screen, (255, 250, 222), [tip, rear_left, rear_right])
        autopilot_route = self.autopilot_route_world_points()
        if autopilot_route:
            route_points = [
                (inner.x + int((x - left) * sx), inner.y + int((y - top) * sy))
                for x, y in autopilot_route
            ]
            self.draw_dashed_route(route_points, (106, 225, 226), (20, 54, 61), 2, 8.0, 5.0)
            autopilot_port = self.ports_by_name.get(self.autopilot_port_name)
            destination = (autopilot_port.x, autopilot_port.y) if autopilot_port else getattr(self, "autopilot_target_point", None)
            if destination:
                destination_point = (
                    inner.x + int((destination[0] - left) * sx),
                    inner.y + int((destination[1] - top) * sy),
                )
                if inner.collidepoint(destination_point):
                    pygame.draw.circle(self.screen, (20, 54, 61), destination_point, 7, 3)
                    pygame.draw.circle(self.screen, (106, 225, 226), destination_point, 5, 1)
        navigation = self.navigation_target()
        if navigation:
            target_name, target_x, target_y, target_kind = navigation
            target_raw_x = inner.x + int((target_x - left) * sx)
            target_raw_y = inner.y + int((target_y - top) * sy)
            dx = target_raw_x - player_px
            dy = target_raw_y - player_py
            outside = not inner.collidepoint(target_raw_x, target_raw_y)
            if outside:
                scale = min((inner.width * 0.46) / max(1.0, abs(dx)), (inner.height * 0.42) / max(1.0, abs(dy)))
                target_px = int(player_px + dx * scale)
                target_py = int(player_py + dy * scale)
            else:
                target_px, target_py = target_raw_x, target_raw_y
            if ship_visible:
                pygame.draw.line(self.screen, (255, 214, 130), (player_px, player_py), (target_px, target_py), 2)
            pygame.draw.circle(self.screen, (255, 222, 135), (target_px, target_py), 5 if outside else 6)
            if outside:
                bearing = math.atan2(dy, dx)
                tip = (target_px + int(math.cos(bearing) * 7), target_py + int(math.sin(bearing) * 7))
                left_wing = (target_px + int(math.cos(bearing + 2.5) * 7), target_py + int(math.sin(bearing + 2.5) * 7))
                right_wing = (target_px + int(math.cos(bearing - 2.5) * 7), target_py + int(math.sin(bearing - 2.5) * 7))
                pygame.draw.polygon(self.screen, (255, 222, 135), [tip, left_wing, right_wing])
        for day_job in self.active_day_jobs[:8]:
            target_position = self.day_job_target_position(day_job) if day_job.kind in {"rescue", "bounty", "survey", "salvage"} else None
            if target_position and day_job.stage in {"rescue", "hunt", "survey", "salvage"}:
                target_px = inner.x + int((target_position[0] - left) * sx)
                target_py = inner.y + int((target_position[1] - top) * sy)
                dx, dy = target_px - player_px, target_py - player_py
                outside = not inner.collidepoint(target_px, target_py)
                if outside:
                    scale = min((inner.width * 0.46) / max(1.0, abs(dx)), (inner.height * 0.42) / max(1.0, abs(dy)))
                    target_px = int(player_px + dx * scale)
                    target_py = int(player_py + dy * scale)
                marker_colour = {"rescue": (255, 151, 101), "bounty": (220, 95, 77), "survey": (105, 193, 211), "salvage": (196, 167, 118)}[day_job.kind]
                pygame.draw.circle(self.screen, marker_colour, (target_px, target_py), 4 if outside else 5, 1)
                if inner.collidepoint(player_px, player_py):
                    pygame.draw.line(self.screen, marker_colour, (player_px, player_py), (target_px, target_py), 1)
            else:
                destination = self.ports_by_name.get(day_job.destination)
                if destination:
                    job_px = inner.x + int((destination.x - left) * sx)
                    job_py = inner.y + int((destination.y - top) * sy)
                    dx, dy = job_px - player_px, job_py - player_py
                    outside = not inner.collidepoint(job_px, job_py)
                    if outside:
                        scale = min((inner.width * 0.46) / max(1.0, abs(dx)), (inner.height * 0.42) / max(1.0, abs(dy)))
                        job_px = int(player_px + dx * scale)
                        job_py = int(player_py + dy * scale)
                    if inner.collidepoint(player_px, player_py):
                        pygame.draw.line(self.screen, (255, 211, 126), (player_px, player_py), (job_px, job_py), 2)
                    pygame.draw.circle(self.screen, (255, 218, 146), (job_px, job_py), 3 if outside else 4, 1)
        self.screen.set_clip(previous_clip)
        title = fit_text_surface(self.tiny_font, "LOCAL WATERS  •  M: FULL CHART", (246, 222, 174), rect.width - 16, 18)
        self.screen.blit(title, (rect.x + 8, rect.y + 5))

    def draw_world_map(self):
        width, height = self.screen.get_size()
        self.world_map_port_list_rects = {}
        self.world_map_sort_option_rects = {}
        self.world_map_sort_menu_rect = None
        shade = pygame.Surface((width, height), pygame.SRCALPHA)
        shade.fill((8, 16, 19, 210))
        self.screen.blit(shade, (0, 0))
        box = pygame.Rect(34, 28, width - 68, height - 56)
        pygame.draw.rect(self.screen, (42, 31, 22), box.inflate(12, 12), border_radius=8)
        pygame.draw.rect(self.screen, (222, 190, 135), box, border_radius=6)
        pygame.draw.rect(self.screen, (116, 79, 48), box.inflate(-8, -8), 2, border_radius=5)
        title = fit_text_surface(self.big_font, f"{ACTIVE_WORLD_NAME.upper()} — WORLD ATLAS", (0, 0, 0), box.width - 60, 54)
        self.screen.blit(title, title.get_rect(midtop=(box.centerx, box.y + 10)))

        content_top = box.y + 76
        controls_top = box.bottom - 78
        available_height = controls_top - content_top
        legend_width = min(326, int(box.width * 0.29))
        gap = 18
        chart_width = box.width - 40 - legend_width - gap
        chart_height = int(chart_width * WORLD_HEIGHT / WORLD_WIDTH)
        if chart_height > available_height:
            chart_height = available_height
            chart_width = int(chart_height * WORLD_WIDTH / WORLD_HEIGHT)
        chart = pygame.Rect(box.x + 20, content_top + (available_height - chart_height) // 2, chart_width, chart_height)
        legend = pygame.Rect(chart.right + gap, content_top, box.right - chart.right - gap - 18, available_height)
        self.world_map_chart_rect = chart

        pygame.draw.rect(self.screen, (132, 174, 178), chart, border_radius=4)
        pygame.draw.rect(self.screen, (177, 146, 99), chart, 2, border_radius=4)

        def draw_chart_label(text_surface, text_rect, fill=(237, 226, 198), border=(108, 83, 55), padding=(6, 3)):
            backing = text_rect.inflate(padding[0] * 2, padding[1] * 2)
            pygame.draw.rect(self.screen, fill, backing, border_radius=3)
            pygame.draw.rect(self.screen, border, backing, 1, border_radius=3)
            self.screen.blit(text_surface, text_rect)
        sx = chart.width / WORLD_WIDTH
        sy = chart.height / WORLD_HEIGHT
        zoom = float(getattr(self, "world_map_zoom", 1.0))
        pan_x = float(getattr(self, "world_map_pan_x", 0.0))
        pan_y = float(getattr(self, "world_map_pan_y", 0.0))

        def map_point(world_x, world_y):
            return (
                int(chart.centerx + (world_x * sx - chart.width / 2) * zoom + pan_x),
                int(chart.centery + (world_y * sy - chart.height / 2) * zoom + pan_y),
            )

        previous_clip = self.screen.get_clip()
        self.screen.set_clip(chart)
        for polygon in self.land:
            points = [map_point(x, y) for x, y in polygon]
            if len(points) >= 3:
                pygame.draw.polygon(self.screen, (83, 132, 82), points)
                pygame.draw.lines(self.screen, (204, 184, 137), True, points, 1)
        for site in self.treasure_sites:
            if site.revealed:
                points = [map_point(x, y) for x, y in site.polygon]
                if len(points) >= 3:
                    pygame.draw.polygon(self.screen, (102, 143, 85), points)
        reef_overlay = pygame.Surface(chart.size, pygame.SRCALPHA)
        for reef in getattr(self, "reefs", []):
            points = [(x - chart.x, y - chart.y) for x, y in (map_point(px, py) for px, py in reef.polygon)]
            if len(points) >= 3:
                pygame.draw.polygon(reef_overlay, (225, 55, 55, 92), points)
                pygame.draw.lines(reef_overlay, (255, 133, 117, 195), True, points, 1)
        self.screen.blit(reef_overlay, chart.topleft)

        for label_text, position in region_map_label_positions(
                REGION_MAP_LABEL_DATA, REGION_MAP_LABELS, self.ports, WORLD_SCALE, map_point):
            label = fit_text_surface(self.map_heading_font, label_text, (43, 51, 43), 180, 26)
            draw_chart_label(label, label.get_rect(center=position), fill=(231, 221, 188), border=(128, 105, 72), padding=(8, 4))

        port_entries = [(index, port, map_point(port.x, port.y)) for index, port in enumerate(self.ports, start=1)]
        display_port_points = self.world_map_port_marker_positions()
        for (index, port, raw_point), (px, py) in zip(port_entries, display_port_points):
            colour = self.world_map_port_colour(port)
            if math.hypot(px - raw_point[0], py - raw_point[1]) > 3:
                pygame.draw.line(self.screen, (23, 37, 35), raw_point, (px, py), 3)
                pygame.draw.line(self.screen, colour, raw_point, (px, py), 1)
            marker_radius = max(7, min(12, int(8 * min(1.5, zoom))))
            pygame.draw.circle(self.screen, (18, 31, 31), (px, py), marker_radius + 3)
            pygame.draw.circle(self.screen, colour, (px, py), marker_radius)
            pygame.draw.circle(self.screen, (255, 239, 197), (px, py), 3)
            pygame.draw.circle(self.screen, (245, 226, 187), (px, py), marker_radius + 2, 1)
            if zoom >= 1.35:
                label = fit_text_surface(self.map_font, port.name, (39, 43, 36), 145, 20)
                label_rect = label.get_rect(midleft=(px + marker_radius + 5, py))
                draw_chart_label(label, label_rect, fill=(242, 232, 205), border=(111, 83, 53), padding=(5, 2))
            else:
                number = fit_text_surface(self.tiny_font, f"{index:02d}", (42, 43, 35), 22, 15)
                number_rect = number.get_rect(midtop=(px, py + marker_radius + 2))
                draw_chart_label(number, number_rect, fill=(235, 226, 199), border=(125, 97, 65), padding=(3, 1))

        for wreck in getattr(self, "shipwrecks", []):
            if wreck.discovered:
                wx, wy = map_point(wreck.x, wreck.y)
                if chart.collidepoint(wx, wy):
                    pygame.draw.line(self.screen, (247, 219, 165), (wx - 5, wy - 5), (wx + 5, wy + 5), 2)
                    pygame.draw.line(self.screen, (247, 219, 165), (wx - 5, wy + 5), (wx + 5, wy - 5), 2)

        player_point = map_point(self.ship_x, self.ship_y)
        day_job_targets = []
        for day_job in getattr(self, "active_day_jobs", []):
            job_target = self.day_job_chart_target(day_job)
            if job_target:
                distance = math.hypot(job_target[0] - self.ship_x, job_target[1] - self.ship_y)
                day_job_targets.append((distance, job_target))
        for _, job_target in sorted(day_job_targets, key=lambda entry: entry[0])[:8]:
            target_point = map_point(*job_target)
            pygame.draw.line(self.screen, (255, 211, 126), player_point, target_point, 2)
            if chart.collidepoint(target_point):
                pygame.draw.circle(self.screen, (255, 211, 126), target_point, 6, 2)

        autopilot_route = self.autopilot_route_world_points()
        if autopilot_route:
            route_points = [map_point(x, y) for x, y in autopilot_route]
            self.draw_dashed_route(route_points, (106, 225, 226), (20, 54, 61), 3, 13.0, 8.0)
            autopilot_port = self.ports_by_name.get(self.autopilot_port_name)
            destination = (autopilot_port.x, autopilot_port.y) if autopilot_port else getattr(self, "autopilot_target_point", None)
            if destination:
                destination_point = map_point(*destination)
                if chart.collidepoint(destination_point):
                    pygame.draw.circle(self.screen, (20, 54, 61), destination_point, 11, 3)
                    pygame.draw.circle(self.screen, (106, 225, 226), destination_point, 8, 2)
        if chart.collidepoint(player_point):
            pygame.draw.circle(self.screen, (20, 30, 30), player_point, 10)
            pygame.draw.circle(self.screen, (255, 255, 229), player_point, 7)
            pygame.draw.circle(self.screen, (32, 31, 25), player_point, 7, 1)

        living_escorts = [escort for escort in getattr(self, "fleet", []) if escort.hull > 0 and not escort.sinking]
        raw_escort_points = [map_point(escort.x, escort.y) for escort in living_escorts]
        reserved = [player_point] if chart.collidepoint(player_point) else []
        display_escort_points = self.spread_world_map_points(raw_escort_points, 16, reserved)
        for escort_index, (escort, raw_point, display_point) in enumerate(zip(living_escorts, raw_escort_points, display_escort_points), start=1):
            ex, ey = display_point
            if not chart.collidepoint(ex, ey):
                continue
            if math.hypot(ex - raw_point[0], ey - raw_point[1]) > 3:
                pygame.draw.line(self.screen, (25, 61, 69), raw_point, (ex, ey), 2)
            marker_size = max(6, min(9, int(7 * min(1.3, zoom))))
            diamond = [(ex, ey - marker_size), (ex + marker_size, ey), (ex, ey + marker_size), (ex - marker_size, ey)]
            pygame.draw.polygon(self.screen, (14, 35, 49), diamond)
            pygame.draw.polygon(self.screen, (107, 221, 229), diamond, 2)
            if zoom >= 1.2:
                label = fit_text_surface(self.tiny_font, f"E{escort_index}", (31, 53, 57), 28, 16)
                label_rect = label.get_rect(midtop=(ex, ey + marker_size + 1))
                draw_chart_label(label, label_rect, fill=(207, 231, 222), border=(66, 113, 117), padding=(3, 1))

        navigation = self.mission_navigation_target()
        if navigation:
            target_name, target_x, target_y, target_kind = navigation
            target = map_point(target_x, target_y)
            if chart.collidepoint(player_point) and chart.collidepoint(target):
                pygame.draw.line(self.screen, (255, 211, 126), player_point, target, 2)
                pygame.draw.circle(self.screen, (255, 210, 115), target, 7, 2)

        self.screen.set_clip(previous_clip)

        mode = getattr(self, "world_map_sort_mode", "faction")
        mode_label = self.world_map_sort_label(mode).upper()
        pygame.draw.rect(self.screen, (224, 213, 184), legend, border_radius=4)
        pygame.draw.rect(self.screen, (128, 96, 61), legend, 1, border_radius=4)
        legend_title = fit_text_surface(self.map_heading_font, f"PORTS BY {mode_label}", (43, 43, 34), legend.width - 24, 23)
        self.screen.blit(legend_title, (legend.x + 12, legend.y + 7))
        key_y = legend.y + 34
        if mode == "hostility":
            key_items = [("Hostile", (204, 69, 57)), ("Neutral", (211, 171, 82)), ("Friendly", (83, 166, 119))]
        elif mode == "faction":
            key_items = [(name, colour) for name, colour in FACTION_COLOURS.items()]
        elif mode in {"shipyard", "outfitter", "repairs"}:
            key_items = [("Available", (83, 166, 119)), ("Unavailable", (160, 102, 86))]
        elif mode == "prosperity":
            key_items = [
                ("High", (83, 166, 119)),
                ("Moderate", (211, 171, 82)),
                ("Low", (204, 69, 57)),
            ]
        elif mode == "trade_prices":
            key_items = [
                ("Lower prices", (83, 166, 119)),
                ("Middle prices", (211, 171, 82)),
                ("Higher prices", (204, 69, 57)),
            ]
        else:
            key_items = []
        key_x = legend.x + 12
        key_gap = 8
        for key_name, key_colour in key_items:
            label = fit_text_surface(self.tiny_font, key_name, (49, 48, 39), 92, 16)
            item_width = label.get_width() + 18
            if key_x + item_width > legend.right - 8:
                key_x = legend.x + 12
                key_y += 18
            pygame.draw.circle(self.screen, key_colour, (key_x + 4, key_y + 7), 4)
            self.screen.blit(label, (key_x + 12, key_y))
            key_x += item_width + key_gap

        grouped = self.world_map_port_groups()
        grouped = [(name, ports) for name, ports in grouped if ports]
        columns = [[], []]
        heights = [0, 0]
        for region_name, ports_in_region in grouped:
            target_col = 0 if heights[0] <= heights[1] else 1
            columns[target_col].append((region_name, ports_in_region))
            heights[target_col] += 1 + len(ports_in_region)
        active = self.active_mission()
        navigation_target = self.mission_navigation_target(active) if active else None
        target_port = navigation_target[0] if navigation_target and navigation_target[3] in {"port", "waypoint"} else None
        col_gap = 8
        col_width = (legend.width - 30 - col_gap) // 2
        content_top_y = key_y + 20
        content_height = legend.bottom - content_top_y - 24
        for col_index, sections in enumerate(columns):
            x = legend.x + 12 + col_index * (col_width + col_gap)
            total_rows = sum(1 + len(items) for _, items in sections)
            row_step = min(18, max(11, content_height // max(1, total_rows)))
            y = content_top_y
            for region_name, ports_in_region in sections:
                heading_surf = fit_text_surface(self.map_heading_font, region_name.upper(), (91, 66, 42), col_width, row_step)
                self.screen.blit(heading_surf, (x, y))
                y += row_step
                for index, port in ports_in_region:
                    label = f"{index:02d}  {port.name}"
                    if port.name == target_port:
                        label = "> " + label
                    detail = getattr(self, "world_map_port_details", {}).get(id(port))
                    if detail:
                        label = f"{label}  ·  {detail}"
                    row_rect = pygame.Rect(x, y, max(1, col_width - 2), row_step)
                    self.world_map_port_list_rects[port.name] = row_rect
                    if row_rect.collidepoint(pygame.mouse.get_pos()):
                        pygame.draw.rect(self.screen, (214, 197, 158), row_rect, border_radius=2)
                    pygame.draw.circle(self.screen, self.world_map_port_colour(port),
                                       (x + 4, y + max(3, row_step // 2)), max(2, min(4, row_step // 3)))
                    entry_colour = (78, 48, 25) if row_rect.collidepoint(pygame.mouse.get_pos()) else (42, 44, 37)
                    entry = fit_text_surface(self.map_font, label, entry_colour, col_width - 12, row_step)
                    self.screen.blit(entry, (x + 12, y))
                    y += row_step

        escorts_text = f"ESCORTS: {len(living_escorts)}"
        status_text = "YOUR SHIP: ON CHART" if chart.collidepoint(player_point) else "YOUR SHIP: BEYOND THE CHART"
        status = fit_text_surface(self.map_font, f"{status_text}  •  {escorts_text}", (43, 48, 39), chart.width - 16, 20)
        status_rect = status.get_rect(topleft=(chart.x + 8, chart.bottom + 6))
        draw_chart_label(status, status_rect, fill=(233, 223, 194), border=(131, 105, 69), padding=(5, 2))

        selector = pygame.Rect(box.centerx - 138, box.bottom - 63, 276, 29)
        self.world_map_sort_selector_rect = selector
        pygame.draw.rect(self.screen, (37, 49, 43), selector, border_radius=4)
        pygame.draw.rect(self.screen, (185, 147, 94), selector, 1, border_radius=4)
        selector_text = fit_text_surface(self.map_font, f"Sort ports by: {self.world_map_sort_label()}  v", (250, 232, 196), selector.width - 16, 22)
        self.screen.blit(selector_text, selector_text.get_rect(center=selector.center))
        if getattr(self, "world_map_sort_menu_open", False):
            options = self.world_map_sort_options()
            columns_count = 2
            rows_count = (len(options) + columns_count - 1) // columns_count
            option_height = 25
            option_gap = 4
            panel_padding = 8
            panel_width = min(288, max(160, chart.width - 16))
            option_width = (panel_width - panel_padding * 2 - (columns_count - 1) * option_gap) // columns_count
            panel_height = panel_padding * 2 + rows_count * option_height + (rows_count - 1) * option_gap
            panel_x = max(box.x + 8, chart.right - panel_width - 8)
            panel_y = max(box.y + 82, selector.y - panel_height - 7)
            self.world_map_sort_menu_rect = pygame.Rect(panel_x, panel_y, panel_width, panel_height)
            pygame.draw.rect(self.screen, (224, 213, 184), self.world_map_sort_menu_rect, border_radius=5)
            pygame.draw.rect(self.screen, (128, 96, 61), self.world_map_sort_menu_rect, 2, border_radius=5)
            for index, (option_mode, option_label) in enumerate(options):
                column = index // rows_count
                row = index % rows_count
                option_rect = pygame.Rect(
                    panel_x + panel_padding + column * (option_width + option_gap),
                    panel_y + panel_padding + row * (option_height + option_gap),
                    option_width,
                    option_height,
                )
                self.world_map_sort_option_rects[option_mode] = option_rect
                active_option = option_mode == mode
                hovered_option = option_rect.collidepoint(pygame.mouse.get_pos())
                fill = (71, 79, 59) if active_option else (190, 174, 141) if hovered_option else (244, 235, 211)
                text_colour = (250, 232, 196) if active_option else (48, 45, 35)
                pygame.draw.rect(self.screen, fill, option_rect, border_radius=3)
                pygame.draw.rect(self.screen, (190, 154, 104), option_rect, 1, border_radius=3)
                option_text = fit_text_surface(self.map_font, option_label, text_colour, option_rect.width - 12, 21)
                self.screen.blit(option_text, option_text.get_rect(center=option_rect.center))

        hint = fit_text_surface(self.tiny_font, f"Wheel: zoom  •  Drag: pan  •  Double-click a port name: autopilot  •  Home: reset  •  M / Esc: close  •  {len(self.ports)} ports  •  Gold crosses: wrecks  •  Blue diamonds: escorts", (0, 0, 0), box.width - 40, 19)
        self.screen.blit(hint, hint.get_rect(midbottom=(box.centerx, box.bottom - 12)))

    def draw_help(self):
        width, height = self.screen.get_size()
        box_width = min(560, max(300, width - 32))
        box_height = min(370, max(250, height - 32))
        box = pygame.Rect(width - box_width - 16, height - box_height - 16, box_width, box_height)
        pygame.draw.rect(self.screen, (35, 26, 21), box, border_radius=7)
        pygame.draw.rect(self.screen, (146, 104, 64), box, 2, border_radius=7)
        heading = fit_text_surface(self.small_font, "CAPTAIN'S ORDERS", (248, 221, 172), box.width - 28, 27)
        self.screen.blit(heading, heading.get_rect(center=(box.centerx, box.y + 18)))
        pygame.draw.line(self.screen, (130, 95, 61), (box.x + 14, box.y + 39), (box.right - 14, box.y + 39), 1)
        lines = [
            "Up / Down  Set / reef sails", "Left / Right  Steer", "+ / −  Change simulation speed", "O  Deploy / stow oars",
            "Hold A / D  Port / starboard guns", "W / S  Bow / stern chasers",
            "L  Dock / cast off", "Q  Harbour office / jobs",
            "R  Interact / salvage / treasure", "B  Shipyard (in port)",
            "F / H / G / V  Escort orders", "M  Full sea chart", "C  Centre camera",
            "Wheel / drag  Zoom / pan", "Home  Reset atlas", "J  Captain's journal", "T  Treasure charts",
            "N  Commanders' ledger", "I  Faction diplomacy", "F5  Save voyage", "Y  Trade market (in port)",
            "P / Esc / F9  Pause menu", "F1  Hide these orders",
            "Red water  Reef hazard", "Gold marker  Story objective", "Gold cross  Discovered wreck",
        ]
        split = (len(lines) + 1) // 2
        columns = (lines[:split], lines[split:])
        gap = 14
        col_width = (box.width - 36 - gap) // 2
        row_height = max(18, min(25, (box.height - 60) // split))
        previous_clip = self.screen.get_clip()
        self.screen.set_clip(box)
        for col_index, column in enumerate(columns):
            x = box.x + 14 + col_index * (col_width + gap)
            for row_index, line in enumerate(column):
                rendered = fit_text_surface(self.tiny_font, line, (235, 222, 194), col_width, row_height - 1)
                self.screen.blit(rendered, (x, box.y + 49 + row_index * row_height))
        self.screen.set_clip(previous_clip)

    def message_log_lines(self, width):
        font = self.tiny_font
        lines = []
        indent = "    "
        for message in getattr(self, "message_log", []):
            words = str(message).split()
            if not words:
                lines.append("")
                continue
            current = ""
            first_line = True
            for word in words:
                prefix = "" if first_line else indent
                candidate = word if not current else current + " " + word
                if current and font.size(prefix + candidate)[0] > width:
                    lines.append(("" if first_line else indent) + current)
                    first_line = False
                    current = word
                else:
                    current = candidate
            if current:
                lines.append(("" if first_line else indent) + current)
        return lines

    def draw_message_log(self):
        history = getattr(self, "message_log", [])
        if not history:
            return
        box = self.message_log_rect()
        if box.width < 100 or box.height < 60:
            return
        line_height = max(15, self.tiny_font.get_linesize())
        content = box.inflate(-4, -4)
        lines = self.message_log_lines(content.width)
        visible = max(1, content.height // line_height)
        scroll = max(0, min(len(lines) - visible, int(getattr(self, "message_log_scroll", 0))))
        end = max(0, len(lines) - scroll)
        start = max(0, end - visible)
        previous_clip = self.screen.get_clip()
        self.screen.set_clip(content)
        y = content.y
        docked = bool(getattr(self, "docked_port", None))
        text_colour = (166, 151, 130) if docked else (246, 232, 205)
        for line in lines[start:end]:
            rendered = self.tiny_font.render(line, True, text_colour)
            if docked:
                rendered.set_alpha(185)
            self.screen.blit(rendered, (content.x, y))
            y += line_height
        self.screen.set_clip(previous_clip)

    def dialogue_parchment_surface(self, size):
        cached = getattr(self, "_dialogue_parchment_cache", None)
        if cached is None or cached[0] != size:
            path = Path(__file__).resolve().parents[2] / "assets" / "dialogue" / "parchment.png"
            surface = pygame.transform.smoothscale(pygame.image.load(str(path)).convert_alpha(), size)
            self._dialogue_parchment_cache = (size, surface)
        return self._dialogue_parchment_cache[1]

    def dialogue_illustration(self):
        mission = self.conversation.mission
        key = getattr(mission, "mission_id", "")
        cache = getattr(self, "_dialogue_art", {})
        if key not in cache:
            path = Path(__file__).resolve().parents[2] / "assets" / "dialogue" / "illustrations" / (key + ".png")
            cache[key] = pygame.image.load(str(path)).convert_alpha() if key and path.is_file() else None
            self._dialogue_art = cache
        return cache[key]

    @staticmethod
    def dialogue_bezier_points(start, control_one, control_two, end, steps=24):
        points = []
        for index in range(steps + 1):
            t = index / steps
            inverse = 1.0 - t
            x = (inverse ** 3 * start[0] + 3 * inverse ** 2 * t * control_one[0]
                 + 3 * inverse * t ** 2 * control_two[0] + t ** 3 * end[0])
            y = (inverse ** 3 * start[1] + 3 * inverse ** 2 * t * control_one[1]
                 + 3 * inverse * t ** 2 * control_two[1] + t ** 3 * end[1])
            points.append((round(x), round(y)))
        return points

    def dialogue_divider_radius(self, width):
        return min(29, max(18, int(width * 0.026))) + 9

    def draw_dialogue_divider(self, center_x, y, width):
        width = max(1, int(width))
        radius = self.dialogue_divider_radius(width)
        cache = getattr(self, "_dialogue_dividers", {})
        if width not in cache:
            scale = 3
            surface = pygame.Surface((width * scale, (2 * radius + 1) * scale), pygame.SRCALPHA)
            ink = (83, 45, 20)
            unit = min(radius / 23, width / 180)
            cx, cy = width / 2, radius

            def point(x, y):
                return (round((cx + x * unit) * scale), round((cy + y * unit) * scale))

            def leaf(start, c1, c2, end, weight):
                left, right = [], []
                for i in range(49):
                    t = i / 48
                    u = 1 - t
                    x = u**3 * start[0] + 3*u*u*t*c1[0] + 3*u*t*t*c2[0] + t**3*end[0]
                    y = u**3 * start[1] + 3*u*u*t*c1[1] + 3*u*t*t*c2[1] + t**3*end[1]
                    dx = 3*u*u*(c1[0]-start[0]) + 6*u*t*(c2[0]-c1[0]) + 3*t*t*(end[0]-c2[0])
                    dy = 3*u*u*(c1[1]-start[1]) + 6*u*t*(c2[1]-c1[1]) + 3*t*t*(end[1]-c2[1])
                    length = max(.001, math.hypot(dx, dy))
                    thickness = .25 + weight * math.sin(math.pi*t)**.85
                    nx, ny = -dy / length * thickness, dx / length * thickness
                    left.append(point(x+nx, y+ny))
                    right.append(point(x-nx, y-ny))
                pygame.draw.polygon(surface, ink, left + right[::-1])

            for side in (-1, 1):
                reach = (width / 2 - 1) / unit
                pygame.draw.polygon(surface, ink, [point(side*x, yy) for x, yy in [(48, 0), (60, -1.7), (reach, 0), (60, 1.7)]])
                for vertical in (-1, 1):
                    def p(x, y):
                        return side*x, vertical*y
                    leaf(p(4, 0), p(13, -19), p(27, -15), p(29, -5), 1.15)
                    leaf(p(29, -5), p(26, 3), p(16, -2), p(20, -8), .85)
                    leaf(p(10, 0), p(25, -3), p(34, -16), p(45, 0), 1.25)
                    leaf(p(32, -3), p(38, -8), p(43, -4), p(51, 0), .75)
                    leaf(p(0, -20), p(2, -12), p(14, -12), p(0, -3), 1.05)
                pygame.draw.polygon(surface, ink, [point(side*x, yy) for x, yy in [(43, 0), (49, -3), (55, 0), (49, 3)]])
            pygame.draw.polygon(surface, ink, [point(0, -8), point(7, 0), point(0, 8), point(-7, 0)])
            pygame.draw.polygon(surface, (0, 0, 0, 0), [point(0, -4), point(3, 0), point(0, 4), point(-3, 0)])
            cache[width] = pygame.transform.smoothscale(surface, (width, 2 * radius + 1))
            if len(cache) > 24:
                cache.pop(next(iter(cache)))
            self._dialogue_dividers = cache
        self.screen.blit(cache[width], (center_x - width // 2, y - radius))

    def dialogue_fonts(self):
        size = max(16, min(32, round(self.screen.get_height() / 36)))
        cached = getattr(self, "_dialogue_fonts", None)
        if cached is None or cached[0] != size:
            family = pygame.font.match_font("georgia,timesnewroman,nimbusroman,liberationserif,dejavuserif")
            body = pygame.font.Font(family, size)
            italic = pygame.font.Font(family, size)
            italic.set_italic(True)
            title = pygame.font.Font(family, round(size * 1.85))
            title.set_bold(True)
            cached = (size, body, italic, title)
            self._dialogue_fonts = cached
        return cached[1:]

    def draw_conversation_history(self, area):
        body, italic, _ = self.dialogue_fonts()
        step = body.get_linesize() + 3
        art = self.dialogue_illustration()
        art_width = int(area.width * .36) if art else 0
        art_height = min(int(art_width * art.get_height() / art.get_width()), int(area.height * .85)) if art else 0
        art_rows = (art_height + step - 1) // step if art else 0
        paragraphs = list(self.conversation.read_history)
        if isinstance(self.conversation.current, TextNode):
            paragraphs.append(self.conversation.current.text)
        lines = []
        for paragraph in paragraphs:
            if lines:
                lines.append(("", False))
            chosen = paragraph.startswith("› ")
            font = italic if chosen else body
            words = (paragraph[2:] if chosen else paragraph).split()
            line = ""
            for word in words:
                candidate = (line + " " + word).strip()
                available = area.width - (art_width + 22 if len(lines) < art_rows else 0) - (24 if chosen else 0)
                if line and font.size(candidate)[0] > available:
                    lines.append((line, chosen))
                    line = word
                else:
                    line = candidate
            if line:
                lines.append((line, chosen))
        visible = max(1, area.height // step)
        maximum = max(0, max(len(lines), art_rows) - visible)
        conversation = self.conversation
        conversation.scroll_offset = max(0, min(maximum, int(conversation.scroll_offset)))
        previous = self.screen.get_clip()
        self.screen.set_clip(area)
        if art:
            size = (art_width, art_height)
            cached = getattr(self, "_dialogue_scaled_art", None)
            if cached is None or cached[:2] != (art, size):
                cached = (art, size, pygame.transform.smoothscale(art, size))
                self._dialogue_scaled_art = cached
            self.screen.blit(cached[2], (area.x, area.y - conversation.scroll_offset * step))
        for index in range(conversation.scroll_offset, min(len(lines), conversation.scroll_offset + visible)):
            line, chosen = lines[index]
            x = area.x + (art_width + 22 if index < art_rows else 0) + (24 if chosen else 0)
            y = area.y + (index - conversation.scroll_offset) * step
            self.screen.blit((italic if chosen else body).render(line, True, (112, 67, 37) if chosen else (38, 25, 15)), (x, y))
        self.screen.set_clip(previous)

    def dialogue_button(self, rect, text, selected, font):
        cut = 8
        points = [(rect.left + cut, rect.top), (rect.right - cut, rect.top), (rect.right, rect.top + cut), (rect.right, rect.bottom - cut), (rect.right - cut, rect.bottom), (rect.left + cut, rect.bottom), (rect.left, rect.bottom - cut), (rect.left, rect.top + cut)]
        texture = self.screen.subsurface(rect).copy()
        texture.fill((105, 72, 40) if selected else (247, 226, 190), special_flags=pygame.BLEND_RGB_MULT)
        mask = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.polygon(mask, (255, 255, 255, 255), [(x - rect.x, y - rect.y) for x, y in points])
        texture = texture.convert_alpha()
        texture.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        self.screen.blit(texture, rect)
        pygame.draw.polygon(self.screen, (250, 205, 105) if selected else (105, 63, 28), points, 2)
        if selected:
            pygame.draw.rect(self.screen, (180, 121, 44), rect.inflate(-9, -8), 1, border_radius=4)
            pygame.draw.polygon(self.screen, (255, 223, 151), [(rect.x + 12, rect.centery - 6), (rect.x + 21, rect.centery), (rect.x + 12, rect.centery + 6)])
        lines = wrap_text(font, text, rect.width - 44)
        step = font.get_linesize()
        y = rect.centery - len(lines) * step // 2
        for line in lines:
            self.screen.blit(font.render(line, True, (255, 240, 209) if selected else (53, 31, 17)), (rect.x + 30, y))
            y += step

    def draw_conversation_panel(self, choice_prompt):
        width, height = self.screen.get_size()
        body, italic, title_font = self.dialogue_fonts()
        shade = pygame.Surface((width, height), pygame.SRCALPHA)
        shade.fill((9, 17, 19, 90))
        self.screen.blit(shade, (0, 0))
        panel = pygame.Rect(int(width * .065), int(height * .035), int(width * .87), int(height * .93))
        self.screen.blit(self.dialogue_parchment_surface(panel.size), panel.topleft)
        box = pygame.Rect(int(width * .10), int(height * .09), int(width * .80), int(height * .82))
        mission = self.conversation.mission
        heading = getattr(mission, "title", "") or getattr(mission, "name", "") or self.dialogue_speaker
        label = fit_text_surface(title_font, heading, (48, 28, 13), box.width - 30, int(height * .085))
        title_top = box.y + max(8, round(height * .012))
        self.screen.blit(label, label.get_rect(midtop=(box.centerx, title_top)))
        divider_width = int(box.width * .76)
        radius = self.dialogue_divider_radius(divider_width)
        gap = max(7, round(height * .009))
        divider_y = title_top + label.get_height() + gap + radius
        self.draw_dialogue_divider(box.centerx, divider_y, divider_width)
        margin = int(box.width * .045)
        content_top = divider_y + radius + gap
        area = pygame.Rect(box.x + margin, content_top, box.width - 2 * margin, max(1, box.bottom - content_top - gap))
        if not self.dialogue_illustration():
            reading_width = min(area.width, body.size("n" * 86)[0])
            area.x = box.centerx - reading_width // 2
            area.width = reading_width
        current = self.conversation.current
        self._dialogue_click_targets = []
        self._dialogue_click_owner = (self.conversation, current)
        if isinstance(current, ChoiceNode) and current.options:
            step = body.get_linesize()
            heights = [max(42, len(wrap_text(body, option.text, area.width - 44)) * step + 18) for option in current.options]
            separator = 2 * self.dialogue_divider_radius(area.width) + 2 * gap
            budget = max(1, min(area.height - separator - body.get_linesize(), int(area.height * .48)))
            selected = self.conversation.selected
            first = selected
            last = selected + 1
            used = heights[selected]
            while first > 0 and used + heights[first - 1] + 7 <= budget:
                first -= 1
                used += heights[first] + 7
            while last < len(heights) and used + heights[last] + 7 <= budget:
                used += heights[last] + 7
                last += 1
            history = area.copy()
            history.height = max(1, area.height - used - separator)
            self.draw_conversation_history(history)
            y = history.bottom + separator
            self.draw_dialogue_divider(area.centerx, history.bottom + separator // 2, area.width)
            for i in range(first, last):
                row = pygame.Rect(area.x, y, area.width, heights[i])
                self.dialogue_button(row, current.options[i].text, i == selected, body)
                self._dialogue_click_targets.append((row, i))
                y += heights[i] + 7
            if first or last < len(heights):
                hint = italic.render(f"{selected + 1} / {len(heights)}  ·  ↑ ↓", True, (110, 75, 43))
                self.screen.blit(hint, hint.get_rect(midtop=(box.centerx, area.bottom + 2)))
        elif isinstance(current, TextNode):
            row = pygame.Rect(0, 0, min(250, area.width), 46)
            row.midbottom = (area.centerx, area.bottom)
            history = area.copy()
            history.height = max(1, row.top - area.top - 20)
            self.draw_conversation_history(history)
            self.dialogue_button(row, "Continue  ›", True, body)
            self._dialogue_click_targets.append((row, None))

    def draw_conversation(self):
        if self.conversation and self.conversation.current:
            self.draw_conversation_panel("What do you say?")

    def draw_treasure_chart(self):
        width, height = self.screen.get_size()
        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill((9, 17, 19, 205))
        self.screen.blit(overlay, (0, 0))
        box_width = min(1100, max(320, width - 48))
        box_height = min(720, max(360, height - 48))
        box = pygame.Rect((width - box_width) // 2, (height - box_height) // 2, box_width, box_height)
        pygame.draw.rect(self.screen, (45, 27, 18), box.inflate(10, 10), border_radius=8)
        pygame.draw.rect(self.screen, (225, 207, 163), box, border_radius=5)
        pygame.draw.rect(self.screen, (144, 105, 66), box, 3, border_radius=5)
        previous_clip = self.screen.get_clip()
        self.screen.set_clip(box)
        title = fit_text_surface(self.big_font, "BOTTLES, CHARTS & BURIED GOLD", (75, 44, 27), box.width - 105, 50)
        self.screen.blit(title, (box.x + 24, box.y + 17))
        self.treasure_chart_close_rect = pygame.Rect(box.right - 49, box.y + 17, 27, 27)
        pygame.draw.rect(self.screen, (111, 72, 41), self.treasure_chart_close_rect, border_radius=4)
        close_label = self.font.render("×", True, (255, 239, 211))
        self.screen.blit(close_label, close_label.get_rect(center=self.treasure_chart_close_rect.center))
        pygame.draw.line(self.screen, (156, 119, 77), (box.x + 20, box.y + 70), (box.right - 20, box.y + 70), 2)
        body_top = box.y + 88
        body_bottom = box.bottom - 84
        list_width = max(150, min(340, int(box.width * 0.34)))
        list_rect = pygame.Rect(box.x + 20, body_top, list_width, body_bottom - body_top)
        detail_rect = pygame.Rect(list_rect.right + 18, body_top, box.right - list_rect.right - 38, body_bottom - body_top)
        for panel_rect in (list_rect, detail_rect):
            pygame.draw.rect(self.screen, (211, 192, 151), panel_rect, border_radius=5)
            pygame.draw.rect(self.screen, (159, 123, 80), panel_rect, 2, border_radius=5)
        list_heading = fit_text_surface(self.small_font, "RECOVERED CHARTS", (76, 43, 27), list_rect.width - 20, 25)
        detail_heading = fit_text_surface(self.small_font, "CHART DETAILS", (76, 43, 27), detail_rect.width - 20, 25)
        self.screen.blit(list_heading, (list_rect.x + 10, list_rect.y + 9))
        self.screen.blit(detail_heading, (detail_rect.x + 13, detail_rect.y + 9))
        sites = self.treasure_chart_sites()
        row_area = pygame.Rect(list_rect.x + 7, list_rect.y + 39, list_rect.width - 14, list_rect.height - 47)
        visible_count = max(1, min(8, row_area.height // 58))
        self.treasure_chart_visible_rows = visible_count
        selected = self.selected_treasure_site()
        selected_index = next((i for i, site in enumerate(sites) if selected is site), 0) if sites else 0
        self.select_treasure_chart_site(selected_index) if sites else None
        self.treasure_chart_row_rects = []
        if not sites:
            message = "No charts recovered yet. Keep a lookout for green-glass bottles drifting on the open water. Sail close and press R to recover one."
            lines = wrap_text(self.small_font, message, row_area.width - 16)
            line_step = self.small_font.get_linesize() + 3
            self.screen.set_clip(row_area)
            for index, line in enumerate(lines[:max(1, row_area.height // line_step)]):
                rendered = fit_text_surface(self.small_font, line, (78, 55, 35), row_area.width - 18, line_step - 2)
                self.screen.blit(rendered, (row_area.x + 8, row_area.y + 10 + index * line_step))
            self.screen.set_clip(box)
        else:
            row_height = max(42, row_area.height // visible_count)
            scroll = max(0, min(getattr(self, "treasure_chart_scroll", 0), max(0, len(sites) - visible_count)))
            self.treasure_chart_scroll = scroll
            self.screen.set_clip(row_area)
            for visible_index, site_index in enumerate(range(scroll, min(len(sites), scroll + visible_count))):
                site = sites[site_index]
                row = pygame.Rect(row_area.x, row_area.y + visible_index * row_height, row_area.width, row_height - 5)
                selected_row = site is selected
                fill = (192, 166, 122) if selected_row else ((226, 210, 176) if visible_index % 2 == 0 else (216, 198, 160))
                pygame.draw.rect(self.screen, fill, row, border_radius=4)
                if selected_row:
                    pygame.draw.rect(self.screen, (128, 83, 45), row, 2, border_radius=4)
                status = "RECOVERED" if site.dug else ("ISLAND FOUND" if site.revealed else "UNLOCATED")
                name = fit_text_surface(self.small_font, site.map_title, (66, 43, 28), row.width - 15, 23)
                status_surface = fit_text_surface(self.tiny_font, status, (99, 69, 43), row.width - 15, 18)
                self.screen.blit(name, (row.x + 8, row.y + 6))
                self.screen.blit(status_surface, (row.x + 8, row.y + 29))
                self.treasure_chart_row_rects.append(row.copy())
            self.screen.set_clip(box)
            if scroll > 0:
                marker = self.tiny_font.render("▲ more above", True, (97, 66, 41))
                self.screen.blit(marker, (row_area.x + 5, row_area.y - 1))
            if scroll + visible_count < len(sites):
                marker = self.tiny_font.render("▼ more below", True, (97, 66, 41))
                self.screen.blit(marker, marker.get_rect(bottomright=(row_area.right - 4, row_area.bottom + 1)))
        selected = self.selected_treasure_site()
        detail_content = pygame.Rect(detail_rect.x + 14, detail_rect.y + 42, detail_rect.width - 28, detail_rect.height - 52)
        self.screen.set_clip(detail_content)
        if selected:
            status = "CHEST RECOVERED" if selected.dug else ("ISLAND CHARTED" if selected.revealed else "ISLAND NOT YET SIGHTED")
            name = fit_text_surface(self.title_font, selected.map_title, (76, 43, 27), detail_content.width, 34)
            self.screen.blit(name, (detail_content.x, detail_content.y))
            y = detail_content.y + 43
            for label, value in (("DESTINATION", selected.island_name), ("STATUS", status), ("CHART CLUE", selected.clue), ("BEACH RIDDLE", selected.riddle)):
                if y >= detail_content.bottom - 20:
                    break
                heading = fit_text_surface(self.small_font, label, (111, 73, 42), detail_content.width, 22)
                self.screen.blit(heading, (detail_content.x, y))
                y += 25
                lines = wrap_text(self.small_font, value, detail_content.width)
                line_step = self.small_font.get_linesize() + 3
                max_lines = max(0, min(len(lines), (detail_content.bottom - y - 12) // line_step))
                for line_index, line in enumerate(lines[:max_lines]):
                    rendered = fit_text_surface(self.small_font, line, (72, 54, 37), detail_content.width, line_step - 2)
                    self.screen.blit(rendered, (detail_content.x, y + line_index * line_step))
                y += max_lines * line_step + 12
            if getattr(self, "treasure_navigation_id", None) == selected.treasure_id:
                route_text = "COURSE PLOTTED · APPROACH THE MARKED BEACH"
            elif selected.dug:
                route_text = "THIS CHEST HAS ALREADY BEEN CLAIMED"
            else:
                route_text = "SELECT PLOT COURSE TO MARK A SAFE APPROACH"
            route = fit_text_surface(self.tiny_font, route_text, (104, 74, 40), detail_content.width, 20)
            self.screen.blit(route, (detail_content.x, min(y + 2, detail_content.bottom - route.get_height())))
        else:
            message = "Your recovered charts will appear here. Select a chart to study its clue, identify the island and plot a course to a safe point off the shore."
            line_step = self.small_font.get_linesize() + 4
            for index, line in enumerate(wrap_text(self.small_font, message, detail_content.width)[:max(1, detail_content.height // line_step)]):
                rendered = fit_text_surface(self.small_font, line, (72, 54, 37), detail_content.width, line_step - 2)
                self.screen.blit(rendered, (detail_content.x, detail_content.y + index * line_step))
        self.screen.set_clip(box)
        button_y = box.bottom - 64
        button_width = max(110, min(190, (detail_rect.width - 14) // 2))
        self.treasure_chart_plot_rect = pygame.Rect(detail_rect.x + 8, button_y, button_width, 36)
        self.treasure_chart_clear_rect = pygame.Rect(self.treasure_chart_plot_rect.right + 10, button_y, button_width, 36)
        for rect, label, active in (
            (self.treasure_chart_plot_rect, "PLOT COURSE", bool(selected and not selected.dug)),
            (self.treasure_chart_clear_rect, "CLEAR COURSE", bool(getattr(self, "treasure_navigation_id", None))),
        ):
            fill = (105, 75, 43) if active else (145, 128, 103)
            pygame.draw.rect(self.screen, fill, rect, border_radius=5)
            pygame.draw.rect(self.screen, (144, 105, 66), rect, 2, border_radius=5)
            label_surface = fit_text_surface(self.small_font, label, (255, 239, 211), rect.width - 10, rect.height - 8)
            self.screen.blit(label_surface, label_surface.get_rect(center=rect.center))
        footer = fit_text_surface(self.tiny_font, "Click a chart to select  ·  Up/Down: browse  ·  Enter: plot course  ·  C: clear course  ·  T / Esc: close",
                                  (104, 74, 48), box.width - 48, 21)
        self.screen.blit(footer, footer.get_rect(midbottom=(box.centerx, box.bottom - 12)))
        self.screen.set_clip(previous_clip)

    def draw_day_job_result_dialog(self):
        width, height = self.screen.get_size()
        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill((7, 13, 15, 190))
        self.screen.blit(overlay, (0, 0))
        box_width = min(740, width - 40)
        box_height = min(430, height - 40)
        box = pygame.Rect((width - box_width) // 2, (height - box_height) // 2, box_width, box_height)
        pygame.draw.rect(self.screen, (40, 25, 17), box.inflate(12, 12), border_radius=9)
        pygame.draw.rect(self.screen, (225, 207, 163), box, border_radius=7)
        pygame.draw.rect(self.screen, (144, 105, 66), box, 3, border_radius=7)
        pygame.draw.rect(self.screen, (240, 224, 187), box.inflate(-12, -12), 1, border_radius=5)
        heading_text = str(getattr(self, "day_job_result_heading", "DAY WORK COMPLETE"))
        heading = fit_text_surface(self.big_font, heading_text, (75, 44, 27), box.width - 54, 52)
        self.screen.blit(heading, heading.get_rect(midtop=(box.centerx, box.y + 22)))
        jobs = list(getattr(self, "day_job_result_jobs", []))
        if len(jobs) == 1:
            summary = str(jobs[0].get("title", "Harbour contract"))
        else:
            summary = f"{len(jobs)} HARBOUR JOBS DELIVERED"
        title = fit_text_surface(self.title_font, summary, (83, 57, 34), box.width - 66, 40)
        self.screen.blit(title, title.get_rect(midtop=(box.centerx, box.y + 82)))
        port_name = str(getattr(self, "day_job_result_port", "the harbour"))
        location_text = f"Contract settled at {port_name}"
        location = fit_text_surface(self.small_font, location_text, (104, 74, 48), box.width - 66, 26)
        self.screen.blit(location, location.get_rect(midtop=(box.centerx, box.y + 125)))
        pygame.draw.line(self.screen, (165, 126, 78), (box.x + 34, box.y + 157), (box.right - 34, box.y + 157), 2)
        row_step = self.small_font.get_linesize() + self.tiny_font.get_linesize() + 9
        reward_y = box.bottom - 87
        available_rows = max(1, min(4, (reward_y - box.y - 166) // row_step))
        visible_jobs = jobs[:available_rows]
        for index, job in enumerate(visible_jobs):
            row_y = box.y + 166 + index * row_step
            line = f"{job.get('title', 'Harbour contract')}  ·  +{int(job.get('reward', 0)):,} gold"
            rendered = fit_text_surface(self.small_font, line, (78, 58, 39), box.width - 84, self.small_font.get_linesize())
            self.screen.blit(rendered, rendered.get_rect(midtop=(box.centerx, row_y)))
            detail = str(job.get("detail", ""))
            if detail:
                detail_surface = fit_text_surface(self.tiny_font, detail, (104, 74, 48), box.width - 96, self.tiny_font.get_linesize())
                self.screen.blit(detail_surface, detail_surface.get_rect(midtop=(box.centerx, row_y + self.small_font.get_linesize() + 1)))
        remaining = len(jobs) - len(visible_jobs)
        more_y = box.y + 166 + len(visible_jobs) * row_step
        if remaining > 0 and more_y + self.small_font.get_linesize() <= reward_y - 8:
            more = fit_text_surface(self.small_font, f"And {remaining} more completed job(s)", (104, 74, 48), box.width - 84, self.small_font.get_linesize())
            self.screen.blit(more, more.get_rect(midtop=(box.centerx, more_y)))
        total = int(getattr(self, "day_job_result_total", 0))
        reward_text = f"PAYMENT RECEIVED: +{total:,} GOLD" if total > 0 else "NO PAYMENT RECEIVED"
        reward = fit_text_surface(self.font, reward_text, (91, 105, 58) if total > 0 else (135, 72, 49), box.width - 62, 34)
        self.screen.blit(reward, reward.get_rect(center=(box.centerx, reward_y)))
        footer = fit_text_surface(self.small_font, "Press Enter, Space or Esc — or click anywhere — to continue", (104, 74, 48), box.width - 48, 26)
        self.screen.blit(footer, footer.get_rect(midbottom=(box.centerx, box.bottom - 18)))

    def draw_mission_result_dialog(self):
        width, height = self.screen.get_size()
        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill((7, 13, 15, 190))
        self.screen.blit(overlay, (0, 0))
        box_width = min(720, width - 48)
        box_height = min(330, height - 48)
        box = pygame.Rect((width - box_width) // 2, (height - box_height) // 2, box_width, box_height)
        pygame.draw.rect(self.screen, (40, 25, 17), box.inflate(12, 12), border_radius=9)
        pygame.draw.rect(self.screen, (225, 207, 163), box, border_radius=7)
        pygame.draw.rect(self.screen, (144, 105, 66), box, 3, border_radius=7)
        inner = box.inflate(-12, -12)
        pygame.draw.rect(self.screen, (240, 224, 187), inner, 1, border_radius=5)
        heading = fit_text_surface(self.big_font, "MISSION COMPLETE", (75, 44, 27), box.width - 54, 52)
        self.screen.blit(heading, heading.get_rect(midtop=(box.centerx, box.y + 24)))
        title = fit_text_surface(self.title_font, self.mission_result_title, (83, 57, 34), box.width - 66, 40)
        self.screen.blit(title, title.get_rect(midtop=(box.centerx, box.y + 88)))
        pygame.draw.line(self.screen, (165, 126, 78), (box.x + 34, box.y + 140), (box.right - 34, box.y + 140), 2)
        if self.mission_result_reward > 0:
            reward_text = f"REWARD RECEIVED: +{self.mission_result_reward:,} GOLD"
            reward_colour = (91, 105, 58)
            message = "The contract has been fulfilled. Your payment has been added to your purse, and the completion has been entered in the Captain's Log."
        else:
            reward_text = "NO PAYMENT TAKEN"
            reward_colour = (135, 72, 49)
            message = "You asked for nothing in return. The people you helped have a chance to begin again, and the outcome has been entered in the Captain's Log."
        reward = fit_text_surface(self.font, reward_text, reward_colour, box.width - 62, 34)
        self.screen.blit(reward, reward.get_rect(midtop=(box.centerx, box.y + 158)))
        line_step = self.small_font.get_linesize() + 4
        lines = wrap_text(self.small_font, message, box.width - 76)
        for index, line in enumerate(lines[:3]):
            rendered = fit_text_surface(self.small_font, line, (78, 58, 39), box.width - 76, line_step - 2)
            self.screen.blit(rendered, rendered.get_rect(center=(box.centerx, box.y + 213 + index * line_step)))
        footer = fit_text_surface(self.small_font, "Press Enter, Space or Esc — or click anywhere — to continue", (104, 74, 48), box.width - 48, 26)
        self.screen.blit(footer, footer.get_rect(midbottom=(box.centerx, box.bottom - 18)))

    def draw_journal(self):
        width, height = self.screen.get_size()
        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill((9, 17, 19, 185))
        self.screen.blit(overlay, (0, 0))
        box = pygame.Rect(width // 2 - 390, height // 2 - 325, 780, 650)
        pygame.draw.rect(self.screen, (45, 27, 18), box.inflate(10, 10), border_radius=8)
        pygame.draw.rect(self.screen, (225, 207, 163), box, border_radius=5)
        pygame.draw.rect(self.screen, (144, 105, 66), box, 3, border_radius=5)
        previous_clip = self.screen.get_clip()
        self.screen.set_clip(box)
        title = fit_text_surface(self.big_font, "THE CAPTAIN'S LOG", (75, 44, 27), box.width - 56, 54)
        self.screen.blit(title, (box.x + 28, box.y + 20))
        y = box.y + 82
        active = self.active_mission()
        day_jobs = self.active_day_jobs
        if active:
            objective = self.mission_guidance_text(active)
            voyage_line = fit_text_surface(self.font, f"Current voyage: {active.name}", (73, 47, 31), box.width - 60, 34)
            self.screen.blit(voyage_line, (box.x + 30, y))
            objective_lines = wrap_text(self.small_font, objective, box.width - 60)
            objective_step = max(22, self.small_font.get_linesize() + 2)
            for line_index, line in enumerate(objective_lines[:2]):
                line_surface = fit_text_surface(self.small_font, line, (97, 66, 42), box.width - 60, objective_step - 2)
                self.screen.blit(line_surface, (box.x + 30, y + 36 + line_index * objective_step))
            y += 88 if len(objective_lines) > 1 else 78
        else:
            empty_voyage = fit_text_surface(self.font, "No story voyage under contract.", (73, 47, 31), box.width - 60, 34)
            self.screen.blit(empty_voyage, (box.x + 30, y))
            y += 43
        if day_jobs:
            day_heading = fit_text_surface(self.font, f"Active day work: {len(day_jobs)} job(s)", (73, 47, 31), box.width - 60, 34)
            self.screen.blit(day_heading, (box.x + 30, y))
            y += 38
            for job in day_jobs[:4]:
                lines = wrap_text(self.small_font, f"• {job.title}: {self.day_job_objective(job)}", box.width - 66)
                line_step = max(22, self.small_font.get_linesize() + 2)
                for line in lines[:2]:
                    line_surface = fit_text_surface(self.small_font, line, (97, 66, 42), box.width - 76, line_step - 2)
                    self.screen.blit(line_surface, (box.x + 38, y))
                    y += line_step
                y += 3
            y += 8
        pygame.draw.line(self.screen, (160, 125, 80), (box.x + 25, y), (box.right - 25, y), 1)
        y += 18
        for entry in self.journal[-10:]:
            lines = wrap_text(self.small_font, "- " + entry, box.width - 60)
            for line in lines:
                if y > box.bottom - 42:
                    break
                line_step = max(22, self.small_font.get_linesize() + 2)
                line_surface = fit_text_surface(self.small_font, line, (70, 55, 39), box.width - 64, line_step - 2)
                self.screen.blit(line_surface, (box.x + 32, y))
                y += line_step
            y += 9
        close = fit_text_surface(self.small_font, "J / Esc: close the log", (104, 74, 48), box.width - 50, 27)
        self.screen.blit(close, close.get_rect(bottomright=(box.right - 25, box.bottom - 13)))
        self.screen.set_clip(previous_clip)

    def draw_commander_ledger(self):
        width, height = self.screen.get_size()
        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill((9, 17, 19, 195))
        self.screen.blit(overlay, (0, 0))
        box = pygame.Rect(max(24, width // 2 - 470), max(24, height // 2 - 330), min(940, width - 48), min(660, height - 48))
        pygame.draw.rect(self.screen, (45, 27, 18), box.inflate(10, 10), border_radius=8)
        pygame.draw.rect(self.screen, (225, 207, 163), box, border_radius=5)
        pygame.draw.rect(self.screen, (144, 105, 66), box, 3, border_radius=5)
        previous_clip = self.screen.get_clip()
        self.screen.set_clip(box)
        title = fit_text_surface(self.title_font, "THE ADMIRALS' & CAPTAINS' LEDGER", (75, 44, 27), box.width - 48, 42)
        self.screen.blit(title, (box.x + 24, box.y + 16))
        subtitle = fit_text_surface(self.small_font, "Reputation measures standing; notoriety measures how widely a name is feared or known.", (97, 66, 42), box.width - 52, 29)
        self.screen.blit(subtitle, (box.x + 26, box.y + 76))
        records = sorted(getattr(self, "commander_records", {}).values(),
                         key=lambda record: (int(record.get("notoriety", 0)) + int(record.get("reputation", 50)),
                                             int(record.get("victories", 0))), reverse=True)
        if not records:
            message = fit_text_surface(self.font, "No commanders have yet made a name for themselves.", (73, 47, 31), box.width - 60, 34)
            self.screen.blit(message, (box.x + 30, box.y + 150))
        else:
            visible = 7
            max_scroll = max(0, len(records) - visible)
            self.commander_ledger_scroll = max(0, min(int(getattr(self, "commander_ledger_scroll", 0)), max_scroll))
            for index, record in enumerate(records[self.commander_ledger_scroll:self.commander_ledger_scroll + visible]):
                y = box.y + 116 + index * 69
                row = pygame.Rect(box.x + 22, y, box.width - 44, 63)
                pygame.draw.rect(self.screen, (213, 195, 157) if index % 2 == 0 else (222, 205, 169), row, border_radius=4)
                name = record.get("commander", "Unknown Commander")
                faction = self.commander_faction_label(record.get("faction", "Unknown"))
                rank = self.commander_rank(record)
                label = fit_text_surface(self.font, f"{name}  —  {rank}", (68, 43, 27), row.width - 24, 26)
                self.screen.blit(label, (row.x + 12, row.y + 5))
                personal = int(getattr(self, "commander_relations", {}).get(name, 0))
                stats = (f"{faction}  |  Reputation {int(record.get('reputation', 50))}/100"
                         f"  |  Notoriety {int(record.get('notoriety', 0))}"
                         f"  |  Your standing with them {personal:+d} ({self.relation_label(personal).lower()})")
                detail = fit_text_surface(self.map_font, stats, (92, 66, 43), row.width - 26, 21)
                self.screen.blit(detail, (row.x + 13, row.y + 31))
                history = (f"Victories {int(record.get('victories', 0))}  |  Ships sunk/lost "
                           f"{int(record.get('ships_sunk', 0))}/{int(record.get('ships_lost', 0))}"
                           f"  |  Retreats {int(record.get('retreats', 0))}")
                history_surf = fit_text_surface(self.map_font, history, (92, 66, 43), row.width - 26, 15)
                self.screen.blit(history_surf, (row.x + 13, row.y + 47))
        footer_text = f"Showing {min(7, len(records))} of {len(records)} commanders   •   Up/Down: scroll   •   N / Esc: close"
        footer = fit_text_surface(self.small_font, footer_text, (104, 74, 48), box.width - 40, 26)
        self.screen.blit(footer, footer.get_rect(midbottom=(box.centerx, box.bottom - 13)))
        self.screen.set_clip(previous_clip)

    def draw_diplomacy_ledger(self):
        width, height = self.screen.get_size()
        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill((7, 15, 17, 205))
        self.screen.blit(overlay, (0, 0))
        box = pygame.Rect(max(22, width // 2 - 440), max(22, height // 2 - 300), min(880, width - 44), min(600, height - 44))
        pygame.draw.rect(self.screen, (43, 27, 19), box.inflate(10, 10), border_radius=8)
        pygame.draw.rect(self.screen, (226, 208, 166), box, border_radius=6)
        pygame.draw.rect(self.screen, (145, 104, 66), box, 3, border_radius=6)
        previous_clip = self.screen.get_clip()
        self.screen.set_clip(box)
        title = fit_text_surface(self.big_font, "THE LEDGER OF FLAGS & TREATIES", (76, 46, 29), box.width - 48, 48)
        self.screen.blit(title, (box.x + 24, box.y + 18))
        subtitle = fit_text_surface(self.small_font, "Factions remember your deeds. Their ports and captains respond to your standing.", (96, 68, 44), box.width - 52, 27)
        self.screen.blit(subtitle, (box.x + 26, box.y + 76))
        factions = list(FACTION_NAMES)
        row_top = box.y + 116
        for index, faction in enumerate(factions):
            row = pygame.Rect(box.x + 22, row_top + index * 51, box.width - 44, 45)
            selected = index == self.diplomacy_selection
            pygame.draw.rect(self.screen, (192, 173, 137) if selected else (216, 199, 162), row, border_radius=4)
            if selected:
                pygame.draw.rect(self.screen, (104, 62, 34), row, 3, border_radius=4)
            colour = FACTION_COLOURS.get(faction, (89, 89, 89))
            pygame.draw.rect(self.screen, colour, pygame.Rect(row.x + 10, row.y + 9, 8, 27), border_radius=2)
            score = self.faction_standing(faction)
            state = self.relation_label(score)
            left = fit_text_surface(self.font, faction, (67, 44, 29), 270, 30)
            self.screen.blit(left, (row.x + 28, row.y + 7))
            right = fit_text_surface(self.small_font, f"{state}   ·   Standing {score:+d}", (72, 54, 37), 250, 28)
            self.screen.blit(right, right.get_rect(midright=(row.right - 14, row.centery)))
            port_count = sum(1 for port in self.ports if port.faction == faction)
            ports = fit_text_surface(self.tiny_font, f"{port_count} harbour(s)", (105, 78, 51), 110, 22)
            self.screen.blit(ports, ports.get_rect(midright=(row.right - 280, row.centery)))
        selected_faction = factions[self.diplomacy_selection]
        selected_score = self.faction_standing(selected_faction)
        detail = fit_text_surface(self.small_font,
            f"{selected_faction}: {self.relation_label(selected_score)}. Friendly ≥ +30; hostile ≤ -30.",
            (81, 57, 37), box.width - 50, 25)
        self.screen.blit(detail, (box.x + 26, box.bottom - 143))
        econ = self.faction_economy_summary(selected_faction)
        economy_line = (f"Treasury {econ['treasury']:,}g  ·  Balance {econ['trade_balance']:+,}g  ·  "
                        f"Prosperity {econ['prosperity']:.0f}/100  ·  Shortages {econ['shortage_pressure']:.0f}%")
        economy_surface = fit_text_surface(self.tiny_font, economy_line, (89, 83, 51), box.width - 50, 22)
        self.screen.blit(economy_surface, (box.x + 26, box.bottom - 113))
        hint = fit_text_surface(self.tiny_font, self.diplomatic_action_hint(), (101, 73, 46), box.width - 50, 23)
        self.screen.blit(hint, (box.x + 26, box.bottom - 82))
        footer = fit_text_surface(self.small_font, "Up/Down: select faction   ·   P: request safe conduct   ·   G: give harbour gift   ·   I / Esc: close",
                                  (104, 74, 48), box.width - 42, 25)
        self.screen.blit(footer, footer.get_rect(midbottom=(box.centerx, box.bottom - 13)))
        self.screen.set_clip(previous_clip)

    def draw_job_board(self):
        if not self.job_board_open or not self.docked_port:
            return
        width, height = self.screen.get_size()
        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill((8, 16, 18, 205))
        self.screen.blit(overlay, (0, 0))
        panel, rows, accept_rect, close_rect = self.job_board_layout()
        pygame.draw.rect(self.screen, (42, 26, 18), panel.inflate(12, 12), border_radius=10)
        pygame.draw.rect(self.screen, (226, 210, 170), panel, border_radius=7)
        pygame.draw.rect(self.screen, (143, 98, 57), panel, 3, border_radius=7)
        previous_clip = self.screen.get_clip()
        self.screen.set_clip(panel)
        title = fit_text_surface(self.big_font, "HARBOUR JOB BOARD", (76, 45, 28), panel.width - 56, 48)
        self.screen.blit(title, (panel.x + 28, panel.y + 17))
        subtitle_text = f"{self.docked_port}  •  {len(self.day_job_offers.get(self.docked_port, []))} posted now  ·  stock shifts between 2 and 9 as new work arrives and old contracts expire."
        subtitle = fit_text_surface(self.small_font, subtitle_text, (103, 74, 47), panel.width - 60, 28)
        self.screen.blit(subtitle, (panel.x + 30, panel.y + 76))
        offers = self.day_job_offers.get(self.docked_port, [])
        for index, row in enumerate(rows[:len(offers)]):
            job = offers[index]
            selected = job.job_id in self.job_board_selected_ids
            background = (198, 180, 143) if selected else (218, 201, 165)
            pygame.draw.rect(self.screen, background, row, border_radius=5)
            if index == self.job_board_selected_index:
                pygame.draw.rect(self.screen, (116, 68, 34), row, 4, border_radius=5)
            else:
                pygame.draw.rect(self.screen, (143, 103, 66), row, 2, border_radius=5)
            checkbox_size = max(16, min(20, row.height - 6))
            checkbox = pygame.Rect(row.x + 12, row.centery - checkbox_size // 2, checkbox_size, checkbox_size)
            pygame.draw.rect(self.screen, (246, 236, 210), checkbox, border_radius=3)
            pygame.draw.rect(self.screen, (91, 64, 42), checkbox, 2, border_radius=3)
            if selected:
                pygame.draw.line(self.screen, (47, 112, 70), (checkbox.x + 3, checkbox.y + checkbox.height // 2),
                                 (checkbox.x + checkbox.width // 2 - 1, checkbox.bottom - 3), 2)
                pygame.draw.line(self.screen, (47, 112, 70), (checkbox.x + checkbox.width // 2 - 1, checkbox.bottom - 3),
                                 (checkbox.right - 3, checkbox.y + 3), 2)
            kind_labels = {"cargo": "CARGO", "letter": "LETTER", "passenger": "PASSAGE", "rescue": "RESCUE", "bounty": "BOUNTY", "smuggling": "SMUGGLING", "survey": "SURVEY", "salvage": "SALVAGE"}
            title_height = max(11, min(16, row.height // 2))
            detail_height = max(10, min(16, row.height - title_height - 2))
            urgency_label = "  ·  EXPRESS" if getattr(job, "express", False) else ""
            job_title = fit_text_surface(self.tiny_font, f"{job.title}  ·  {kind_labels.get(job.kind, 'WORK')}{urgency_label}", (68, 43, 28), max(80, row.width - 225), title_height)
            self.screen.blit(job_title, (row.x + 43, row.y + 1))
            reward = fit_text_surface(self.tiny_font, f"{job.reward:,} gold", (76, 105, 64), 140, title_height)
            self.screen.blit(reward, reward.get_rect(topright=(row.right - 12, row.y + 1)))
            if job.kind == "bounty":
                detail_text = f"Target: {job.target_name}  ·  Hunt the vessel and claim the posted reward."
            elif job.kind == "rescue":
                detail_text = f"To {job.destination}  ·  Recover {job.payload} from the sea."
            elif job.kind == "survey":
                detail_text = f"{job.target_name}  ·  Take soundings, then deliver to {job.destination}."
            elif job.kind == "salvage":
                detail_text = f"Wreck: {job.target_name}  ·  Recover the dispatch case and deliver to {job.destination}."
            else:
                detail_text = f"To {job.destination}  ·  {job.payload}"
            preview_limit = self.day_job_clock(self.day_job_time_limit(job))
            detail_text += f"  ·  {preview_limit} allowed"
            if getattr(job, "express", False):
                detail_text += "  ·  direct passage"
            detail = fit_text_surface(self.tiny_font, detail_text, (99, 69, 43), row.width - 60, detail_height)
            self.screen.blit(detail, (row.x + 43, row.y + title_height + 2))
        if not offers:
            empty = fit_text_surface(self.font, "No work is posted at this harbour just now.", (76, 48, 30), panel.width - 60, 34)
            self.screen.blit(empty, empty.get_rect(center=(panel.centerx, panel.centery)))
        active_count = len(self.active_day_jobs)
        active_text = fit_text_surface(self.small_font, f"Already aboard: {active_count} active job(s).  Selected: {len(self.job_board_selected_ids)}", (96, 68, 43), panel.width - 60, 28)
        self.screen.blit(active_text, (panel.x + 30, panel.bottom - 113))
        pygame.draw.rect(self.screen, (115, 78, 47), close_rect, border_radius=5)
        pygame.draw.rect(self.screen, (226, 206, 165), close_rect, 2, border_radius=5)
        close_text = fit_text_surface(self.small_font, "Leave board", (255, 239, 211), close_rect.width - 12, close_rect.height - 8)
        self.screen.blit(close_text, close_text.get_rect(center=close_rect.center))
        pygame.draw.rect(self.screen, (55, 103, 68), accept_rect, border_radius=5)
        pygame.draw.rect(self.screen, (226, 206, 165), accept_rect, 2, border_radius=5)
        accept_text = fit_text_surface(self.small_font, f"Accept selected ({len(self.job_board_selected_ids)})", (255, 243, 215), accept_rect.width - 12, accept_rect.height - 8)
        self.screen.blit(accept_text, accept_text.get_rect(center=accept_rect.center))
        footer = fit_text_surface(self.tiny_font, "Up / Down move  •  Space select  •  Enter accept  •  Click rows to select  •  Esc close", (103, 74, 47), panel.width - 40, 24)
        self.screen.blit(footer, footer.get_rect(midbottom=(panel.centerx, panel.bottom - 12)))
        self.screen.set_clip(previous_clip)

    def draw(self):
        if not getattr(self, "_world_state_ready", False):
            self._draw_menu_background()
            if self.menu_mode == "world_select":
                worlds = getattr(self, "world_selection_worlds", [])
                labels = [record["name"] for record in worlds] or ["No playable worlds found"]
                action = getattr(self, "world_selection_action", "new")
                subtitle = "Choose the world for your new voyage." if action == "new" else "Choose the world containing the voyage to load."
                self.draw_menu_panel("SELECT A WORLD", subtitle, labels,
                                     selected=self.menu_selection,
                                     footer="Up / Down: choose    Enter: select    Esc: back")
            elif self.menu_mode == "main":
                self.draw_main_menu()
            elif self.menu_mode == "load":
                self.draw_load_menu()
            elif self.menu_mode == "settings":
                self.draw_settings_menu()
            elif self.menu_mode == "guide":
                self.draw_guide_menu()
            pygame.display.flip()
            return
        self.draw_world()
        self.draw_hud()
        if getattr(self, "boarding_open", False):
            self.draw_boarding_screen()
            pygame.display.flip()
            return
        if getattr(self, "mission_result_open", False) and self.conversation is None:
            self.draw_mission_result_dialog()
            pygame.display.flip()
            return
        if getattr(self, "day_job_result_open", False) and self.conversation is None:
            self.draw_day_job_result_dialog()
            pygame.display.flip()
            return
        if self.menu_mode == "world_select":
            worlds = getattr(self, "world_selection_worlds", [])
            labels = [record["name"] for record in worlds] or ["No playable worlds found"]
            action = getattr(self, "world_selection_action", "new")
            subtitle = "Choose the world for your new voyage." if action == "new" else "Choose the world containing the voyage to load."
            self.draw_menu_panel("SELECT A WORLD", subtitle, labels,
                                 selected=self.menu_selection,
                                 footer="Up / Down: choose    Enter: select    Esc: back")
            pygame.display.flip()
            return
        if self.menu_mode == "main":
            self.draw_main_menu()
            pygame.display.flip()
            return
        if self.menu_mode == "pause":
            self.draw_pause_menu()
            pygame.display.flip()
            return
        if self.menu_mode == "load":
            self.draw_load_menu()
            pygame.display.flip()
            return
        if self.menu_mode == "settings":
            self.draw_settings_menu()
            pygame.display.flip()
            return
        if self.menu_mode == "guide":
            self.draw_guide_menu()
            pygame.display.flip()
            return
        if getattr(self, "port_menu_open", False):
            self.draw_port_menu()
            if self.conversation:
                self.draw_conversation()
            self.draw_message_log()
            pygame.display.flip()
            return
        if self.menu_mode == "game_over":
            self.draw_menu_panel(
                "YOUR SHIP IS LOST",
                "The flagship has sunk. This voyage is over; choose a saved captain's log to sail again.",
                ["Load Last Save", "Choose a Save", "Return to Main Menu", "Quit"],
                selected=self.menu_selection,
                footer="Your last save has not been changed. Enter: select",
            )
            pygame.display.flip()
            return
        if self.save_dialog_open:
            self.draw_save_dialog()
            pygame.display.flip()
            return
        if self.show_help and not self.conversation and not self.journal_open:
            self.draw_help()
        self.draw_message_log()
        if self.conversation:
            self.draw_conversation()
        if self.journal_open:
            self.draw_journal()
        if getattr(self, "commander_ledger_open", False):
            self.draw_commander_ledger()
        if getattr(self, "diplomacy_open", False):
            self.draw_diplomacy_ledger()
        if self.treasure_chart_open:
            self.draw_treasure_chart()
        if self.shipyard_open:
            self.draw_shipyard()
        if self.world_map_open:
            self.draw_world_map()
        if self.job_board_open:
            self.draw_job_board()
        if getattr(self, "market_open", False):
            self.draw_trade_market()
        pygame.display.flip()
