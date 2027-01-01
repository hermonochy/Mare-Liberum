from ..common import *


class AtlasMixin:
    """The state of the full chart: its zoom, how its ports are grouped, and clicks on it."""

    def world_map_sort_options(self):
        return (
            ("faction", "Faction"),
            ("hostility", "Hostility"),
            ("trade_prices", "Trade prices"),
            ("prosperity", "Prosperity"),
            ("shipyard", "Shipyard"),
            ("outfitter", "Outfitter"),
            ("repairs", "Repairs"),
        )

    def world_map_sort_label(self, mode=None):
        return dict(self.world_map_sort_options()).get(mode or self.world_map_sort_mode, "Faction")

    @staticmethod
    def spread_world_map_points(points, minimum_spacing=16, reserved_points=()):
        placed = [(int(round(point[0])), int(round(point[1]))) for point in reserved_points]
        output = []
        for point_index, point in enumerate(points):
            candidate = (float(point[0]), float(point[1]))
            collision = lambda location: any(
                math.hypot(round(location[0]) - other[0], round(location[1]) - other[1]) < minimum_spacing
                for other in placed
            )
            if collision(candidate):
                found = None
                for ring in range(1, 5):
                    radius = minimum_spacing * (0.65 + ring * 0.35)
                    for step in range(24):
                        angle = (2 * math.pi * step / 24) + point_index * 0.173
                        trial = (
                            candidate[0] + math.cos(angle) * radius,
                            candidate[1] + math.sin(angle) * radius,
                        )
                        if not collision(trial):
                            found = trial
                            break
                    if found is not None:
                        break
                if found is not None:
                    candidate = found
            rounded_candidate = (int(round(candidate[0])), int(round(candidate[1])))
            placed.append(rounded_candidate)
            output.append(rounded_candidate)
        return output

    def world_map_point(self, world_x, world_y):
        chart = self.world_map_chart_rect
        if chart is None:
            return 0, 0
        sx = chart.width / WORLD_WIDTH
        sy = chart.height / WORLD_HEIGHT
        zoom = self.world_map_zoom
        pan_x = self.world_map_pan_x
        pan_y = self.world_map_pan_y
        x = chart.centerx + (world_x * sx - chart.width / 2) * zoom + pan_x
        y = chart.centery + (world_y * sy - chart.height / 2) * zoom + pan_y
        return int(x), int(y)

    def world_map_screen_to_world(self, screen_x, screen_y):
        chart = self.world_map_chart_rect
        if chart is None or chart.width <= 0 or chart.height <= 0:
            return None
        zoom = max(0.01, self.world_map_zoom)
        pan_x = self.world_map_pan_x
        pan_y = self.world_map_pan_y
        map_x = (float(screen_x) - chart.centerx - pan_x) / zoom + chart.width / 2.0
        map_y = (float(screen_y) - chart.centery - pan_y) / zoom + chart.height / 2.0
        return map_x * WORLD_WIDTH / chart.width, map_y * WORLD_HEIGHT / chart.height

    def world_map_port_marker_positions(self):
        points = [self.world_map_point(port.x, port.y) for port in self.known_ports()]
        if self.world_map_zoom < 2.2:
            return self.spread_world_map_points(points, 20)
        return points

    def zoom_world_map(self, amount, anchor=None):
        chart = self.world_map_chart_rect
        if chart is None:
            return
        if anchor is None:
            anchor = chart.center
        old_zoom = self.world_map_zoom
        new_zoom = clamp(old_zoom * amount, 1.0, 7.0)
        if abs(new_zoom - old_zoom) < 0.000001:
            return
        base_x = (anchor[0] - chart.centerx - self.world_map_pan_x) / old_zoom
        base_y = (anchor[1] - chart.centery - self.world_map_pan_y) / old_zoom
        self.world_map_zoom = new_zoom
        self.world_map_pan_x = anchor[0] - chart.centerx - base_x * new_zoom
        self.world_map_pan_y = anchor[1] - chart.centery - base_y * new_zoom
        self.pan_world_map(0, 0)

    def pan_world_map(self, delta_x, delta_y):
        chart = self.world_map_chart_rect
        if chart is None:
            return
        zoom = self.world_map_zoom
        limit_x = chart.width * max(0.0, zoom - 1.0) / 2
        limit_y = chart.height * max(0.0, zoom - 1.0) / 2
        self.world_map_pan_x = clamp(self.world_map_pan_x + delta_x, -limit_x, limit_x)
        self.world_map_pan_y = clamp(self.world_map_pan_y + delta_y, -limit_y, limit_y)

    def reset_world_map_view(self):
        self.world_map_zoom = 1.0
        self.world_map_pan_x = 0.0
        self.world_map_pan_y = 0.0
        self.world_map_dragging = False

    def world_map_port_colour(self, port):
        colours = self.world_map_port_colours
        return colours.get(id(port), FACTION_COLOURS.get(getattr(port, "faction", FACTION_SETTINGS["DEFAULT_FACTION"]), (255, 222, 152)))

    def world_map_port_service_value(self, port, mode):
        if mode == "shipyard":
            return bool(self.port_shipyard_stock(port))
        if mode == "outfitter":
            return bool(self.port_outfitter_categories(port))
        if mode == "repairs":
            return self.port_service_available("repairs", port)
        if mode == "crew":
            return self.port_page_available("crew", port)
        if mode == "trade":
            return self.port_service_available("trade", port)
        if mode == "jobs":
            return self.port_service_available("job_board", port)
        return False

    def world_map_port_average_buy_price(self, port):
        prices = [
            self.market_buy_price(port.name, good["id"])
            for good in TRADE_GOODS
            if good.get("id")
        ]
        return sum(prices) / len(prices) if prices else 0.0

    def world_map_port_groups(self):
        mode = self.world_map_sort_mode
        ports = list(enumerate(self.known_ports(), start=1))
        self.world_map_port_colours = {}
        self.world_map_port_details = {}
        faction_colours = FACTION_COLOURS
        hostility_colours = {
            "HOSTILE": (204, 69, 57),
            "NEUTRAL": (211, 171, 82),
            "FRIENDLY": (83, 166, 119),
        }
        available_colour = (83, 166, 119)
        unavailable_colour = (160, 102, 86)
        prosperity_colours = {
            "High prosperity": (83, 166, 119),
            "Moderate prosperity": (211, 171, 82),
            "Low prosperity": (204, 69, 57),
        }
        price_colours = {
            "Lower average prices": (83, 166, 119),
            "Middle average prices": (211, 171, 82),
            "Higher average prices": (204, 69, 57),
        }

        if mode == "faction":
            for _, port in ports:
                self.world_map_port_colours[id(port)] = faction_colours.get(port.faction, (255, 222, 152))
            return [
                (faction, [(index, port) for index, port in ports if port.faction == faction])
                for faction in faction_colours
            ]

        if mode == "hostility":
            for _, port in ports:
                self.world_map_port_colours[id(port)] = hostility_colours.get(self.port_attitude(port), (211, 171, 82))
            return [
                (attitude.title(), [(index, port) for index, port in ports if self.port_attitude(port) == attitude])
                for attitude in ("HOSTILE", "NEUTRAL", "FRIENDLY")
            ]

        if mode in {"shipyard", "outfitter", "repairs", "crew", "trade", "jobs"}:
            values = {}
            for _, port in ports:
                available = self.world_map_port_service_value(port, mode)
                values[id(port)] = available
                self.world_map_port_colours[id(port)] = available_colour if available else unavailable_colour
            return [
                ("Available", [(index, port) for index, port in ports if values[id(port)]]),
                ("Unavailable", [(index, port) for index, port in ports if not values[id(port)]]),
            ]

        if mode == "prosperity":
            groups = {
                "High prosperity": [],
                "Moderate prosperity": [],
                "Low prosperity": [],
            }
            for index, port in ports:
                prosperity = self.port_local_prosperity(port)
                if prosperity >= 70.0:
                    group = "High prosperity"
                elif prosperity >= 35.0:
                    group = "Moderate prosperity"
                else:
                    group = "Low prosperity"
                groups[group].append((index, port))
                self.world_map_port_colours[id(port)] = prosperity_colours[group]
                self.world_map_port_details[id(port)] = f"{prosperity:.0f}%"
            for group in groups:
                groups[group].sort(key=lambda entry: self.port_local_prosperity(entry[1]), reverse=True)
            return [(group, entries) for group, entries in groups.items()]

        if mode == "trade_prices":
            priced_ports = [
                (self.world_map_port_average_buy_price(port), index, port)
                for index, port in ports
            ]
            priced_ports.sort(key=lambda entry: (entry[0], entry[2].name.casefold()))
            groups = {
                "Lower average prices": [],
                "Middle average prices": [],
                "Higher average prices": [],
            }
            total = len(priced_ports)
            for rank, (price, index, port) in enumerate(priced_ports):
                band = min(2, (rank * 3) // max(1, total))
                group = tuple(groups)[band]
                groups[group].append((index, port))
                self.world_map_port_colours[id(port)] = price_colours[group]
                self.world_map_port_details[id(port)] = f"avg {price:.0f}g"
            return [(group, entries) for group, entries in groups.items()]

        for _, port in ports:
            self.world_map_port_colours[id(port)] = faction_colours.get(port.faction, (255, 222, 152))
        return [
            (faction, [(index, port) for index, port in ports if port.faction == faction])
            for faction in faction_colours
        ]

    def handle_world_map_click(self, position, button=1):
        selector = self.world_map_sort_selector_rect
        if selector and selector.collidepoint(position):
            if hasattr(self, "autopilot_last_port_click"):
                self.autopilot_last_port_click = None
            self.world_map_sort_menu_open = not self.world_map_sort_menu_open
            if not self.world_map_sort_menu_open:
                self.world_map_sort_menu_rect = None
            return
        for mode, rect in self.world_map_sort_option_rects.items():
            if rect.collidepoint(position):
                if hasattr(self, "autopilot_last_port_click"):
                    self.autopilot_last_port_click = None
                self.world_map_sort_mode = mode
                self.world_map_sort_menu_open = False
                self.world_map_sort_menu_rect = None
                return
        menu_rect = self.world_map_sort_menu_rect
        if menu_rect and menu_rect.collidepoint(position):
            self.world_map_sort_menu_open = False
            self.world_map_sort_menu_rect = None
            if hasattr(self, "autopilot_last_port_click"):
                self.autopilot_last_port_click = None
            return
        if self.world_map_sort_menu_open:
            self.world_map_sort_menu_open = False
        for port_name, rect in self.world_map_port_list_rects.items():
            if rect.collidepoint(position):
                if button == 1 and self.register_autopilot_double_click(rect.center, "atlas_list", ("port", port_name)):
                    port = self.ports_by_name.get(port_name)
                    if port is not None:
                        self.start_port_autopilot(port)
                elif button != 1 and hasattr(self, "autopilot_last_port_click"):
                    self.autopilot_last_port_click = None
                return
        chart = self.world_map_chart_rect
        if chart and chart.collidepoint(position):
            if button != 1 and hasattr(self, "autopilot_last_port_click"):
                self.autopilot_last_port_click = None
            if button == 1 and hasattr(self, "register_autopilot_double_click"):
                port = self.world_map_port_at_screen(position)
                target_key = ("port", port.name) if port is not None else ("point",)
                if self.register_autopilot_double_click(position, "atlas", target_key):
                    if port is not None:
                        self.start_port_autopilot(port)
                    else:
                        target = self.world_map_screen_to_world(*position)
                        if target is not None:
                            self.start_point_autopilot(*target)
                    return
            self.world_map_dragging = True
            self.world_map_drag_last = position
        elif hasattr(self, "autopilot_last_port_click"):
            self.autopilot_last_port_click = None
