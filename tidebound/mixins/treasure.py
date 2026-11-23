from ..common import *


class TreasureMixin:
    def position_treasure_bottles(self):
        sites = list(getattr(self, "treasure_sites", []))
        if not sites:
            return
        fixed_blockers = list(getattr(self, "land", []))
        fixed_blockers.extend(reef.polygon for reef in getattr(self, "reefs", []))
        fixed_blockers.extend(getattr(self, "harbour_wall_polygons", []))
        fixed_blockers.extend(
            island.get("polygon", []) for island in getattr(self, "dynamic_islands", [])
            if island.get("polygon")
        )
        for site in sites:
            original = (float(site.bottle_x), float(site.bottle_y))
            polygon = site.polygon
            center = (
                sum(point[0] for point in polygon) / len(polygon),
                sum(point[1] for point in polygon) / len(polygon),
            )
            blockers = fixed_blockers + [other.polygon for other in sites if other is not site]
            candidates = []
            for index, start in enumerate(polygon):
                end = polygon[(index + 1) % len(polygon)]
                for fraction in (0.2, 0.5, 0.8):
                    edge_x = start[0] + (end[0] - start[0]) * fraction
                    edge_y = start[1] + (end[1] - start[1]) * fraction
                    dx, dy = edge_x - center[0], edge_y - center[1]
                    length = math.hypot(dx, dy)
                    if length < 0.001:
                        dx, dy = -(end[1] - start[1]), end[0] - start[0]
                        length = max(0.001, math.hypot(dx, dy))
                    dx, dy = dx / length, dy / length
                    for gap in (52.0, 68.0, 86.0, 108.0, 132.0):
                        point = (edge_x + dx * gap, edge_y + dy * gap)
                        own_distance = nearest_polygon_edge(point[0], point[1], polygon)[1]
                        if point_in_polygon(point, polygon) or not 42.0 <= own_distance <= 138.0:
                            continue
                        blocked = False
                        for other in blockers:
                            if not other:
                                continue
                            if point_in_polygon(point, other) or nearest_polygon_edge(point[0], point[1], other)[1] < 34.0:
                                blocked = True
                                break
                        if blocked:
                            continue
                        score = math.hypot(point[0] - original[0], point[1] - original[1]) * 0.08 + abs(own_distance - 72.0) * 4.0
                        candidates.append((score, point))
            if not candidates:
                for radius in (55.0, 80.0, 110.0, 145.0, 190.0, 250.0, 330.0, 430.0, 540.0):
                    for step in range(48):
                        angle = math.tau * step / 48.0
                        point = (original[0] + math.cos(angle) * radius, original[1] + math.sin(angle) * radius)
                        if point_in_polygon(point, polygon):
                            continue
                        own_distance = nearest_polygon_edge(point[0], point[1], polygon)[1]
                        if own_distance < 34.0:
                            continue
                        if any(
                            point_in_polygon(point, other) or nearest_polygon_edge(point[0], point[1], other)[1] < 34.0
                            for other in blockers if other
                        ):
                            continue
                        candidates.append((math.hypot(point[0] - original[0], point[1] - original[1]), point))
                    if candidates:
                        break
            if candidates:
                _, chosen = min(candidates, key=lambda item: item[0])
                site.bottle_x, site.bottle_y = chosen

    def nearest_unfound_bottle(self, maximum_distance=175.0):
        candidates = [
            (math.hypot(self.ship_x - site.bottle_x, self.ship_y - site.bottle_y), site)
            for site in self.treasure_sites if not site.map_found
        ]
        if not candidates:
            return None
        distance, site = min(candidates, key=lambda item: item[0])
        return site if distance <= maximum_distance else None

    def nearest_treasure_shore(self, maximum_distance=210.0):
        candidates = [
            (nearest_polygon_edge(self.ship_x, self.ship_y, site.polygon)[1], site)
            for site in self.treasure_sites if site.revealed
        ]
        if not candidates:
            return None
        distance, site = min(candidates, key=lambda item: item[0])
        return site if distance <= maximum_distance else None

    def treasure_chart_sites(self):
        return [site for site in self.treasure_sites if site.map_found]

    def selected_treasure_site(self):
        sites = self.treasure_chart_sites()
        selected_id = getattr(self, "treasure_chart_selected_id", None)
        selected = next((site for site in sites if site.treasure_id == selected_id), None)
        if selected is None and sites:
            selected = sites[0]
            self.treasure_chart_selected_id = selected.treasure_id
        return selected

    def select_treasure_chart_site(self, index):
        sites = self.treasure_chart_sites()
        if not sites:
            self.treasure_chart_selected_id = None
            self.treasure_chart_scroll = 0
            return None
        index = max(0, min(len(sites) - 1, int(index)))
        self.treasure_chart_selected_id = sites[index].treasure_id
        visible = max(1, int(getattr(self, "treasure_chart_visible_rows", 5)))
        scroll = max(0, int(getattr(self, "treasure_chart_scroll", 0)))
        if index < scroll:
            scroll = index
        elif index >= scroll + visible:
            scroll = index - visible + 1
        self.treasure_chart_scroll = scroll
        return sites[index]

    def move_treasure_chart_selection(self, amount):
        sites = self.treasure_chart_sites()
        if not sites:
            return None
        selected = self.selected_treasure_site()
        index = next((i for i, site in enumerate(sites) if site is selected), 0)
        return self.select_treasure_chart_site(index + amount)

    def treasure_shore_approach_point(self, site, distance=145.0):
        edge, _ = nearest_polygon_edge(self.ship_x, self.ship_y, site.polygon)
        if edge is None:
            return site.chest_x, site.chest_y
        center_x = sum(point[0] for point in site.polygon) / len(site.polygon)
        center_y = sum(point[1] for point in site.polygon) / len(site.polygon)
        dx, dy = edge[0] - center_x, edge[1] - center_y
        length = max(0.001, math.hypot(dx, dy))
        return edge[0] + dx / length * distance, edge[1] + dy / length * distance

    def treasure_navigation_target(self):
        treasure_id = getattr(self, "treasure_navigation_id", None)
        if not treasure_id:
            return None
        site = next((item for item in self.treasure_sites if item.treasure_id == treasure_id), None)
        if site is None or not site.map_found or site.dug:
            self.treasure_navigation_id = None
            self.treasure_navigation_point = None
            return None
        point = getattr(self, "treasure_navigation_point", None)
        if point is None:
            point = self.treasure_shore_approach_point(site)
            self.treasure_navigation_point = point
        x, y = point
        return f"{site.island_name} beach", x, y, "treasure"

    def plot_selected_treasure_course(self):
        site = self.selected_treasure_site()
        if site is None:
            self.toast_message("Recover a treasure chart before plotting a course.", 3.0)
            return False
        if site.dug:
            self.toast_message("That treasure has already been recovered.", 3.0)
            return False
        self.treasure_navigation_id = site.treasure_id
        self.treasure_navigation_point = self.treasure_shore_approach_point(site)
        self.treasure_chart_open = False
        self.toast_message(f"Course plotted for {site.island_name}. Approach the marked beach and press R to search.", 5.0)
        return True

    def clear_treasure_course(self):
        self.treasure_navigation_id = None
        self.treasure_navigation_point = None
        self.toast_message("Treasure course cleared.", 2.5)

    def handle_treasure_chart_click(self, position):
        for index, rect in enumerate(getattr(self, "treasure_chart_row_rects", [])):
            if rect.collidepoint(position):
                self.select_treasure_chart_site(self.treasure_chart_scroll + index)
                return True
        plot_rect = getattr(self, "treasure_chart_plot_rect", None)
        if plot_rect and plot_rect.collidepoint(position):
            self.plot_selected_treasure_course()
            return True
        clear_rect = getattr(self, "treasure_chart_clear_rect", None)
        if clear_rect and clear_rect.collidepoint(position):
            self.clear_treasure_course()
            return True
        close_rect = getattr(self, "treasure_chart_close_rect", None)
        if close_rect and close_rect.collidepoint(position):
            self.treasure_chart_open = False
            return True
        return False

    def update_treasure_discovery(self):
        for site in self.treasure_sites:
            if site.revealed:
                continue
            distance = math.hypot(self.ship_x - (sum(p[0] for p in site.polygon) / len(site.polygon)), self.ship_y - (sum(p[1] for p in site.polygon) / len(site.polygon)))
            reveal_distance = 610.0 if site.map_found else 235.0
            if distance <= reveal_distance:
                site.revealed = True
                if site.map_found:
                    self.toast_message(f"The chart is true! {site.island_name} lies ahead. Search its beach for the mark.", 5.0)
                else:
                    self.toast_message(f"Land ho! An uncharted island has appeared: {site.island_name}.", 4.5)
                    self.add_journal(f"Discovered {site.island_name}, an uncharted cay hidden among the reefs.")

    def interact_treasure(self):
        if self.docked_port or self.conversation or self.journal_open or self.treasure_chart_open:
            return
        bottle = self.nearest_unfound_bottle()
        if bottle:
            bottle.map_found = True
            self.add_journal(f"Recovered a bottle containing {bottle.map_title}. {bottle.clue}")
            self.toast_message(f"Treasure chart recovered: {bottle.map_title}. Press T to study it.", 5.0)
            self.update_treasure_discovery()
            return
        site = self.nearest_treasure_shore()
        if site:
            if site.dug:
                self.toast_message(f"The chest on {site.island_name} has already been claimed.", 3.0)
            elif not site.map_found:
                self.toast_message("The beach is full of old footprints, but you need a chart to find the buried chest.", 4.0)
            else:
                self.start_treasure_riddle(site)
            return
        self.toast_message("Nothing to search here. Keep watch for green-glass bottles drifting on the tide.", 3.5)

    def start_treasure_riddle(self, site):
        options = []
        for index, answer in enumerate(site.answers):
            command = "treasure_solve" if index == site.correct_answer else "treasure_wrong"
            options.append(OptionNode(answer, [CommandNode(command, site.treasure_id)]))
        nodes = [
            TextNode(f"You follow the chart's marks along the beach of {site.island_name}. Beneath the sand you find a weathered chest, its lock carved with a final riddle."),
            TextNode(site.riddle),
            ChoiceNode(options),
        ]
        self.start_custom_conversation("The old pirate's riddle", nodes)

    def complete_treasure(self, treasure_id):
        site = next((item for item in self.treasure_sites if item.treasure_id == treasure_id), None)
        if site is None or site.dug:
            return
        site.dug = True
        if getattr(self, "treasure_navigation_id", None) == site.treasure_id:
            self.treasure_navigation_id = None
            self.treasure_navigation_point = None
        self.gold += site.reward
        self.relics.append(site.relic)
        self.add_journal(f"Unearthed the treasure of {site.island_name}: {site.reward} gold and {site.relic}.")
        self.toast_message(f"TREASURE FOUND! +{site.reward} gold — {site.relic}", 6.0)

    def fail_treasure_guess(self, treasure_id):
        site = next((item for item in self.treasure_sites if item.treasure_id == treasure_id), None)
        if site:
            self.toast_message("The lock clicks shut. That answer was not right. Study the chart and try again.", 4.5)
