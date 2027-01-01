from ..common import *

SEA_PAPER = (196, 196, 164)
LAND_PAPER = (214, 180, 122)
SHORE_WASH = ((172, 182, 156), (150, 168, 148), (124, 150, 138))
ROUTE_BLUE = (44, 92, 112)
JOB_COLOURS = {"rescue": (214, 120, 60), "bounty": (170, 50, 38), "survey": (52, 116, 132), "salvage": (122, 92, 54)}
OTHER_MISSION_COLOUR = (150, 84, 70)
HOSTILE, MIDDLING, FRIENDLY, MISSING = (186, 58, 44), (204, 156, 62), (64, 138, 96), (150, 128, 104)
MAP_KEYS = {
    "hostility": (("hostile", HOSTILE), ("neutral", MIDDLING), ("friendly", FRIENDLY)),
    "prosperity": (("high", FRIENDLY), ("moderate", MIDDLING), ("low", HOSTILE)),
    "trade_prices": (("cheap", FRIENDLY), ("middling", MIDDLING), ("dear", HOSTILE)),
}
AVAILABILITY_KEY = (("available", FRIENDLY), ("not here", MISSING))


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

MINI_MAP_REFRESH_MILLISECONDS = 120
ISLAND_NAMES_ZOOM = 1.9

class ChartsMixin:
    """The mini-map, the full chart and the treasure charts."""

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

    def chart_waypoints(self):
        """(x, y, colour) for every mission in hand and the day's work, or, failing any mission, the next lead."""
        tracked = self.tracked_mission()
        others = [target for mission in self.active_missions() if mission is not tracked and (target := self.mission_navigation_target(mission))]
        leading = self.mission_navigation_target() or self.treasure_navigation_target() or self.lead_navigation_target()
        points = [(x, y, OTHER_MISSION_COLOUR) for _, x, y, _ in others]
        points += [(leading[1], leading[2], self.ui.RUBRIC)] if leading else []
        return points + [(x, y, JOB_COLOURS.get(kind, (128, 86, 40))) for _, x, y, kind in self.day_job_targets()[:8]]

    def draw_chart_ship(self, position, heading, size):
        angle = math.radians(heading)
        shape = [
            (position[0] + math.cos(angle + turn) * size * reach, position[1] + math.sin(angle + turn) * size * reach)
            for turn, reach in ((0.0, 1.5), (2.5, 1.0), (math.pi, 0.5), (-2.5, 1.0))
        ]
        pygame.draw.polygon(self.screen, self.ui.RUBRIC, shape)
        pygame.draw.aalines(self.screen, self.ui.INK, True, shape)

    def draw_chart_cross(self, position, size, colour, width=2):
        x, y = position
        pygame.draw.line(self.screen, colour, (x - size, y - size), (x + size, y + size), width)
        pygame.draw.line(self.screen, colour, (x + size, y - size), (x - size, y + size), width)

    def draw_mini_map(self):
        px = self.hud.px
        frame = pygame.Rect(self.screen.get_width() - px(226), px(150), *px(210, 160))
        view = frame.inflate(-14, -14)
        self.ui.draw_parchment(self.screen, frame, border=False)
        key = (view.size, pygame.time.get_ticks() // MINI_MAP_REFRESH_MILLISECONDS)
        if self.scene.mini_map_key != key:
            self.paint_mini_map(view)
            self.scene.mini_map, self.scene.mini_map_key = self.screen.subsurface(view).copy(), key
        self.screen.blit(self.scene.mini_map, view)

    def known_region_labels(self):
        """A region where people live isn't named on the chart before one of its harbours is on it."""
        known = {port.region for port in self.known_ports()}
        secret = {port.region for port in self.every_port()} - known
        return [label for label in REGION_MAP_LABEL_DATA if label.get("region") not in secret]

    def charted_coasts(self):
        """Every island that the charts show, or that the captain has found."""
        return [island.polygon for island in self.islands if island.charted and self.island_is_there(island)]

    def paint_mini_map(self, view):
        scale = view.width / max(9000.0, self.screen.get_width() / self.camera_zoom * 2.4)

        def place(x, y):
            return round(view.centerx + (x - self.ship_x) * scale), round(view.centery + (y - self.ship_y) * scale)
        reach_x, reach_y = view.width / scale / 2, view.height / scale / 2
        previous_clip = self.screen.get_clip()
        self.screen.set_clip(view)
        pygame.draw.rect(self.screen, SEA_PAPER, view)
        coasts = self.charted_coasts()
        nearby = []
        for polygon in coasts:
            min_x, min_y, max_x, max_y = polygon_bounds(polygon)
            if min_x < self.ship_x + reach_x and max_x > self.ship_x - reach_x and min_y < self.ship_y + reach_y and max_y > self.ship_y - reach_y:
                nearby.append([place(x, y) for x, y in polygon])
        for points in nearby:
            pygame.draw.lines(self.screen, SHORE_WASH[1], True, points, 7)
        for points in nearby:
            pygame.draw.polygon(self.screen, LAND_PAPER, points)
            pygame.draw.aalines(self.screen, self.ui.INK, True, points)
        for reef in self.reefs:
            if abs(reef.center_x - self.ship_x) < reach_x and abs(reef.center_y - self.ship_y) < reach_y:
                pygame.draw.polygon(self.screen, (178, 96, 72), [place(x, y) for x, y in reef.polygon], 1)
        for port in self.known_ports():
            if abs(port.x - self.ship_x) < reach_x and abs(port.y - self.ship_y) < reach_y:
                pygame.draw.circle(self.screen, self.ui.INK, place(port.x, port.y), 5)
                pygame.draw.circle(self.screen, FACTION_COLOURS.get(port.faction, (243, 210, 139)), place(port.x, port.y), 4)
        for wreck in self.shipwrecks:
            if wreck.discovered:
                self.draw_chart_cross(place(wreck.x, wreck.y), 3, self.ui.INK_FADED)
        for vessels, colour in ((self.traffic_ships, (74, 98, 104)), (self.pirates, self.ui.BLOOD), (self.fleet, (38, 112, 84))):
            for vessel in vessels:
                if vessel.hull > 0 and not getattr(vessel, "sinking", False):
                    pygame.draw.circle(self.screen, colour, place(vessel.x, vessel.y), 3 if getattr(vessel, "objective_target", False) else 2)
                    if vessel.has("bounty"):
                        pygame.draw.circle(self.screen, self.ui.GOLD, place(vessel.x, vessel.y), 5, 1)
        for x, y, colour in self.chart_waypoints():
            self.draw_mini_map_bearing(view, place(x, y), colour)
        self.draw_chart_ship(view.center, self.ship_heading, 6)
        self.screen.set_clip(previous_clip)
        pygame.draw.rect(self.screen, self.ui.INK_FADED, view, 1)

    def draw_mini_map_bearing(self, view, target, colour):
        """Ring a target on the map, or point to it from the edge."""
        inner = view.inflate(-12, -12)
        if inner.collidepoint(target):
            pygame.draw.circle(self.screen, colour, target, 6, 2)
            return
        dx, dy = target[0] - view.centerx, target[1] - view.centery
        squeeze = min(inner.width / 2 / max(1, abs(dx)), inner.height / 2 / max(1, abs(dy)))
        self.draw_pointer((view.centerx + dx * squeeze, view.centery + dy * squeeze), math.atan2(dy, dx), 8, colour)

    def draw_pointer(self, position, angle, size, colour):
        shape = [(position[0] + math.cos(angle + turn) * size, position[1] + math.sin(angle + turn) * size) for turn in (0.0, 2.4, -2.4)]
        pygame.draw.polygon(self.screen, colour, shape)

    def draw_world_map(self):
        width, height = self.screen.get_size()
        self.world_map_port_list_rects = {}
        self.world_map_sort_option_rects = {}
        self.world_map_sort_menu_rect = None
        self.ui.draw_shade(self.screen)
        sheet = pygame.Rect(22, 18, width - 44, height - 36)
        self.ui.draw_parchment(self.screen, sheet)
        index_width = max(250, min(340, round(sheet.width * 0.25)))
        room = pygame.Rect(sheet.x + 30, sheet.y + 74, sheet.width - index_width - 78, sheet.height - 134)
        chart_width = min(room.width, round(room.height * WORLD_WIDTH / WORLD_HEIGHT))
        chart = pygame.Rect(room.x, 0, chart_width, round(chart_width * WORLD_HEIGHT / WORLD_WIDTH))
        chart.centery = room.centery
        index = pygame.Rect(chart.right + 20, room.y, sheet.right - chart.right - 48, room.height)
        self.world_map_chart_rect = chart
        self.ui.draw_line(self.screen, f"A Chart of {ACTIVE_WORLD_NAME}", self.title_font, self.ui.RUBRIC, (sheet.centerx, sheet.y + 22), sheet.width - 100, "midtop")

        groups = [(name, ports) for name, ports in self.world_map_port_groups() if ports]
        self.screen.blit(self.scene.chart_surface(self.chart_view_key(), self.paint_chart), chart)
        previous_clip = self.screen.get_clip()
        self.screen.set_clip(chart)
        self.draw_chart_markers(chart)
        self.screen.set_clip(previous_clip)
        pygame.draw.rect(self.screen, self.ui.INK, chart, 2)
        pygame.draw.rect(self.screen, self.ui.INK_FADED, chart.inflate(8, 8), 1)
        self.draw_port_index(index, groups)
        self.draw_sort_selector(index)
        self.ui.draw_footer(self.screen, sheet, "Wheel zooms  ·  Drag to move  ·  Double-click a port or open water and the mate will steer for it  ·  Home resets  ·  M or Esc closes", self.map_font)

    def chart_view_key(self):
        return (self.world_map_chart_rect.size, round(self.world_map_zoom, 4), round(self.world_map_pan_x), round(self.world_map_pan_y),
                tuple(id(coast) for coast in self.charted_coasts()))

    def paint_chart(self):
        """The parts of the chart that do not move: sea, coasts, reefs, rhumb lines and the names of regions."""
        chart = self.world_map_chart_rect
        paper = pygame.Surface(chart.size)
        paper.blit(pygame.transform.smoothscale(self.textures.image("parchment"), chart.size), (0, 0))
        paper.fill(SEA_PAPER, special_flags=pygame.BLEND_RGB_MULT)
        paper.fill((44, 44, 40), special_flags=pygame.BLEND_RGB_ADD)

        def place(x, y):
            px, py = self.world_map_point(x, y)
            return px - chart.x, py - chart.y
        rose_position = self.emptiest_water()
        for centre in (place(*rose_position), place(WORLD_WIDTH - rose_position[0], WORLD_HEIGHT - rose_position[1])):
            for ray in range(32):
                angle = ray * math.tau / 32
                far = (centre[0] + math.cos(angle) * 4000, centre[1] + math.sin(angle) * 4000)
                pygame.draw.aaline(paper, (182, 176, 146) if ray % 4 else (166, 150, 118), centre, far)
        coasts = [[place(x, y) for x, y in polygon] for polygon in self.charted_coasts()]
        spread = min(2.4, self.world_map_zoom ** 0.5)
        for reach, colour in zip((13, 8, 4), SHORE_WASH):
            for points in coasts:
                pygame.draw.lines(paper, colour, True, points, round(reach * spread))
                for point in points:
                    pygame.draw.circle(paper, colour, point, reach * spread / 2)
        for points in coasts:
            pygame.draw.polygon(paper, LAND_PAPER, points)
            self.hatch_coast(paper, points)
            pygame.draw.lines(paper, self.ui.INK, True, points, 1)
            pygame.draw.aalines(paper, self.ui.INK, True, points)
        for reef in self.reefs:
            x, y = place(reef.center_x, reef.center_y)
            reach = max(4, round(reef.radius_x * chart.width / WORLD_WIDTH * self.world_map_zoom))
            for step in range(-reach, reach + 1, 4):
                pygame.draw.line(paper, (164, 72, 52), (x + step - 1, y - 1), (x + step + 1, y + 1))
                pygame.draw.line(paper, (164, 72, 52), (x + step + 1, y - 1), (x + step - 1, y + 1))
        for name, position in region_map_label_positions(self.known_region_labels(), REGION_MAP_LABELS, self.known_ports(), WORLD_SCALE, place):
            letters = self.label_font.render("  ".join(name.title()), True, self.ui.INK_FADED)
            letters.set_alpha(170)
            paper.blit(letters, letters.get_rect(center=position))
        rose = self.ui.roses.get(46, lambda: self.ui.build_rose(46))
        paper.blit(rose, rose.get_rect(center=place(*rose_position)))
        return paper

    def emptiest_water(self):
        """Somewhere on the chart to draw the compass rose without covering anything."""
        marks = [(port.x, port.y) for port in self.ports] + [point for polygon in self.land for point in polygon]

        def clearance(spot):
            x, y = spot
            edge = min(x, y, WORLD_WIDTH - x, WORLD_HEIGHT - y)
            return min(edge * 1.4, min((math.hypot(x - mx, y - my) for mx, my in marks), default=edge))
        return max(((WORLD_WIDTH * column / 24, WORLD_HEIGHT * row / 16) for column in range(1, 24) for row in range(1, 16)), key=clearance)

    @staticmethod
    def hatch_coast(paper, points):
        """Short strokes inside the coast, as an engraver would shade high ground."""
        centre = (sum(x for x, _ in points) / len(points), sum(y for _, y in points) / len(points))
        for start, end in zip(points, points[1:] + points[:1]):
            strokes = max(1, round(math.dist(start, end) / 7))
            for stroke in range(strokes):
                x = start[0] + (end[0] - start[0]) * stroke / strokes
                y = start[1] + (end[1] - start[1]) * stroke / strokes
                reach = min(0.28, 9 / max(1.0, math.dist((x, y), centre)))
                pygame.draw.aaline(paper, (166, 128, 80), (x, y), (x + (centre[0] - x) * reach, y + (centre[1] - y) * reach))

    def draw_chart_markers(self, chart):
        ship = self.world_map_point(self.ship_x, self.ship_y)
        for x, y, colour in self.chart_waypoints():
            target = self.world_map_point(x, y)
            self.draw_dashed_route([ship, target], colour, SEA_PAPER, 2, 7.0, 6.0)
            pygame.draw.circle(self.screen, colour, target, 15, 2)
        route = self.autopilot_route_world_points()
        if route:
            self.draw_dashed_route([self.world_map_point(x, y) for x, y in route], ROUTE_BLUE, SEA_PAPER, 3, 11.0, 7.0)
        for wreck in self.shipwrecks:
            if wreck.discovered:
                self.draw_chart_cross(self.world_map_point(wreck.x, wreck.y), 4, self.ui.INK_FADED)
        occupied = [pygame.Rect(ship[0] - 9, ship[1] - 9, 18, 18)]
        hovered = self.world_map_port_at_screen(pygame.mouse.get_pos()) if chart.collidepoint(pygame.mouse.get_pos()) else None
        markers = list(zip(self.known_ports(), self.world_map_port_marker_positions()))
        for port, (x, y) in markers:
            anchor = self.world_map_point(port.x, port.y)
            if math.dist(anchor, (x, y)) > 4:
                pygame.draw.aaline(self.screen, self.ui.INK_FADED, anchor, (x, y))
            radius = 8 if port is hovered else 6
            pygame.draw.circle(self.screen, self.ui.INK, (x, y), radius + 1)
            pygame.draw.circle(self.screen, self.world_map_port_colour(port), (x, y), radius)
            pygame.draw.circle(self.screen, self.ui.CREAM, (x, y), 2)
            occupied.append(pygame.Rect(x - radius, y - radius, radius * 2, radius * 2))
        self.name_ports(chart, markers, hovered, occupied)
        if self.world_map_zoom >= ISLAND_NAMES_ZOOM:
            self.name_islands(chart, occupied)
        for escort in self.fleet:
            if escort.hull > 0 and not escort.sinking:
                self.draw_chart_ship(self.world_map_point(escort.x, escort.y), escort.heading, 4)
        pygame.draw.circle(self.screen, self.ui.CREAM, ship, 11)
        pygame.draw.circle(self.screen, self.ui.RUBRIC, ship, 11, 1)
        self.draw_chart_ship(ship, self.ship_heading, 7)

    def name_islands(self, chart, occupied):
        """The names of the islands the captain has seen, where no harbour speaks for them."""
        for island in self.islands:
            if island.found and not island.harbours:
                name = self.map_font.render(island.name, True, self.ui.INK_FADED)
                place = name.get_rect(center=self.world_map_point(*island.centre)).move(0, 13)
                if chart.contains(place) and place.collidelist(occupied) < 0:
                    occupied.append(place)
                    self.screen.blit(name, place)

    def name_ports(self, chart, markers, hovered, occupied):
        """Write in as many port names as there is room for, the important ones first."""
        target = self.navigation_target() or self.lead_navigation_target()
        important = {hovered and hovered.name, self.docked_port, target and target[0]}
        for port, (x, y) in sorted(markers, key=lambda marker: (marker[0] is not hovered, marker[0].name not in important, marker[1][1])):
            name = self.map_font.render(port.name, True, self.ui.INK)
            for place in (
                name.get_rect(midleft=(x + 10, y)), name.get_rect(midright=(x - 10, y)),
                name.get_rect(midtop=(x, y + 8)), name.get_rect(midbottom=(x, y - 8)),
            ):
                if chart.contains(place) and place.collidelist(occupied) < 0:
                    occupied.append(place)
                    halo = self.map_font.render(port.name, True, (222, 214, 178))
                    for offset in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        self.screen.blit(halo, place.move(offset))
                    self.screen.blit(name, place)
                    break

    def draw_port_index(self, area, groups):
        mode = self.world_map_sort_mode
        self.ui.draw_line(self.screen, "Harbours", self.heading_font, self.ui.INK, (area.x, area.y - 4), area.width)
        key = MAP_KEYS.get(mode, AVAILABILITY_KEY if mode in {"shipyard", "outfitter", "repairs"} else ())
        x = area.x
        for name, colour in key:
            pygame.draw.circle(self.screen, colour, (x + 5, area.y + 41), 5)
            x = self.ui.draw_line(self.screen, name, self.map_font, self.ui.INK_FADED, (x + 14, area.y + 31), 90).right + 12
        target = self.navigation_target() or self.lead_navigation_target()
        target_name = target[0] if target else None
        columns, heights = ([], []), [0, 0]
        for group in sorted(groups, key=lambda group: -len(group[1])):
            shorter = 0 if heights[0] <= heights[1] else 1
            columns[shorter].append(group)
            heights[shorter] += len(group[1]) + 1.5
        top = area.y + (54 if key else 34)
        step = min(21, max(13, (area.bottom - 40 - top) / max(1.0, max(heights))))
        column_width = (area.width - 14) // 2
        mouse = pygame.mouse.get_pos()
        for number, column in enumerate(columns):
            x, y = area.x + number * (column_width + 14), top
            for name, ports in column:
                self.screen.blit(fit_text_surface(self.map_heading_font, name, self.ui.RUBRIC, column_width, step + 2), (x, round(y)))
                y += step
                for _, port in ports:
                    row = pygame.Rect(x, round(y), column_width, round(step))
                    self.world_map_port_list_rects[port.name] = row
                    if row.collidepoint(mouse):
                        self.ui.draw_row(self.screen, row, selected=True)
                    pygame.draw.circle(self.screen, self.world_map_port_colour(port), (x + 5, row.centery), 4)
                    detail = self.world_map_port_details.get(id(port))
                    label = f"{port.name}  {detail}" if detail else port.name
                    colour = self.ui.RUBRIC if port.name == target_name else self.ui.INK
                    self.screen.blit(fit_text_surface(self.map_font, label, colour, column_width - 16, step + 2), (x + 14, row.y - 1))
                    y += step
                y += step * 0.5

    def draw_sort_selector(self, area):
        selector = pygame.Rect(area.x, area.bottom - 30, area.width, 30)
        self.world_map_sort_selector_rect = selector
        self.ui.draw_button(self.screen, selector, f"Sorted by {self.world_map_sort_label().lower()}", self.tiny_font)
        if not self.world_map_sort_menu_open:
            return
        options = self.world_map_sort_options()
        menu = pygame.Rect(selector.x, 0, selector.width, len(options) * 32 + 14)
        menu.bottom = selector.top - 6
        self.world_map_sort_menu_rect = menu
        self.ui.draw_wood(self.screen, menu)
        for index, (mode, label) in enumerate(options):
            option = pygame.Rect(menu.x + 10, menu.y + 8 + index * 32, menu.width - 20, 28)
            self.world_map_sort_option_rects[mode] = option
            self.ui.draw_button(self.screen, option, label, self.tiny_font, selected=mode == self.world_map_sort_mode)

    def draw_treasure_chart(self):
        sheet, area = self.ui.draw_page(self.screen, (1100, 720), "Bottles, Charts and Buried Gold", self.title_font)
        body = pygame.Rect(area.x, area.y, area.width, area.height - 40)
        shelf = pygame.Rect(body.x, body.y, min(340, round(body.width * 0.36)), body.height)
        page = pygame.Rect(shelf.right + 26, body.y, body.right - shelf.right - 26, body.height)
        self.treasure_chart_close_rect = pygame.Rect(sheet.right - 62, sheet.y + 26, 30, 30)
        self.ui.draw_button(self.screen, self.treasure_chart_close_rect, "x", self.small_font)
        self.draw_treasure_shelf(shelf)
        site = self.selected_treasure_site()
        if site is None:
            self.draw_paragraphs(page, ["You have no treasure charts yet.", "Now and then a green bottle goes by with paper in it. Lie close to it and press R."], self.dialogue_font, self.ui.INK, "topleft")
        else:
            self.draw_treasure_clue(page, site)
        width = min(200, (page.width - 14) // 2)
        self.treasure_chart_plot_rect = pygame.Rect(page.x, page.bottom + 6, width, 36)
        self.treasure_chart_clear_rect = pygame.Rect(page.x + width + 14, page.bottom + 6, width, 36)
        self.ui.draw_button(self.screen, self.treasure_chart_plot_rect, "Lay a course", self.small_font, enabled=bool(site and not site.dug))
        self.ui.draw_button(self.screen, self.treasure_chart_clear_rect, "Forget it", self.small_font, enabled=bool(self.treasure_navigation_id))
        self.ui.draw_footer(self.screen, sheet, "Up and Down choose  ·  Enter lays a course  ·  C forgets it  ·  T or Esc closes", self.tiny_font)

    def draw_treasure_shelf(self, shelf):
        self.ui.draw_well(self.screen, shelf)
        sites = self.treasure_chart_sites()
        visible = max(1, (shelf.height - 16) // 62)
        self.treasure_chart_visible_rows = visible
        self.treasure_chart_scroll = max(0, min(self.treasure_chart_scroll, len(sites) - visible))
        self.treasure_chart_row_rects = []
        chosen = self.selected_treasure_site()
        for index, site in enumerate(sites[self.treasure_chart_scroll:self.treasure_chart_scroll + visible]):
            row = pygame.Rect(shelf.x + 8, shelf.y + 8 + index * 62, shelf.width - 16, 56)
            self.ui.draw_row(self.screen, row, selected=site is chosen, alternate=index % 2 == 0)
            state = "dug up" if site.dug else "island found" if site.revealed else "not yet found"
            self.ui.draw_line(self.screen, site.map_title, self.tiny_font, self.ui.INK, (row.x + 10, row.y + 3), row.width - 20)
            self.ui.draw_line(self.screen, state, self.map_font, self.ui.INK_FADED, (row.x + 10, row.bottom - 3), row.width - 20, "bottomleft")
            self.treasure_chart_row_rects.append(row)

    def clue_height(self, font, passages, width):
        return sum(37 + len(wrap_text(font, text, width)) * font.get_linesize() for _, text in passages)

    def draw_treasure_clue(self, page, site):
        self.ui.draw_line(self.screen, site.map_title, self.heading_font, self.ui.RUBRIC, page.topleft, page.width)
        y = page.y + 42
        passages = (("The island", site.island_name), ("The clue", site.clue), ("On the back", site.riddle))
        font = next((face for face in (self.dialogue_font, self.small_font) if self.clue_height(face, passages, page.width) <= page.height - 72), self.tiny_font)
        for heading, text in passages:
            self.ui.draw_line(self.screen, heading, self.label_font, self.ui.INK_FADED, (page.x, y), page.width)
            y = self.draw_paragraphs(pygame.Rect(page.x, y + 25, page.width, 10), [text], font, self.ui.INK, "topleft") + 4
        note = ("You have had what was here." if site.dug else
                "The mate has the course. He will bring her in off the beach." if self.treasure_navigation_id == site.treasure_id else "")
        self.ui.draw_line(self.screen, note, self.italic_font, self.ui.INK_FADED, (page.x, y), page.width)
