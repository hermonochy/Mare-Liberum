from ..common import *
from ..port_catalogue import (
    OUTFITTER_CATEGORIES,
    OUTFITTER_CATEGORY_BY_FITTING,
    SHIPYARD_CATEGORIES,
    SHIPYARD_CATEGORY_BY_CLASS,
    filter_outfitter_items,
    filter_ship_types,
)
from ..port_services import (
    PORT_SERVICE_LABELS, PORT_SERVICE_PROSPERITY_MINIMUMS, PORT_FACILITY_KEYS, shipyard_stock_for,
    outfitter_categories_for, filter_outfitter_categories,
)

PAGES_OF_PROSE = {"overview", "crew", "captain"}


class PortMenuMixin:
    PORT_MENU_PAGES = (
        ("PORT", (("overview", "Port Overview"), ("trade", "Trade & Cargo"), ("jobs", "Job Board"), ("harbourmaster", "Special Jobs"))),
        ("VESSELS", (("shipyard", "Shipyard"), ("outfitter", "Outfitter"), ("repairs", "Repairs"), ("crew", "Crew Management"), ("fleet", "Fleet Orders"))),
        ("CAPTAIN", (("diplomacy", "Diplomacy"), ("captain", "Captain's Log"))),
    )

    def initialise_port_menu(self):
        self.port_menu_open = False
        self.port_menu_page = "overview"
        self.port_menu_selection = 0
        self.port_menu_fleet_scroll = 0
        self.port_menu_ship_selection = -1
        self.port_menu_selected_ship_keys = {("flagship", -1)}
        self.port_menu_ship_selection_anchor = 0
        self.port_menu_drag_source_record = None
        self.port_menu_drag_start = None
        self.port_menu_drag_position = None
        self.port_menu_dragging = False
        self.port_menu_list_scroll = 0
        self.port_menu_detail_scroll = 0
        self.port_menu_detail_scroll_max = 0
        self.port_menu_content_scroll = 0
        self.port_menu_content_scroll_max = 0
        self.port_menu_faction_selection = 0
        self.port_menu_nav_group = 0
        self.port_menu_shipyard_category = "All Ships"
        self.port_menu_outfitter_category = "All Fittings"

    def open_port_menu(self, page="overview"):
        if not self.docked_port:
            return False
        if page == "jobs" and not self.intro_mission_completed():
            self.toast_message("Complete the harbour introduction before taking other harbour work.", 4.5)
            return False
        service = self.port_page_service(page)
        if not self.port_page_available(page):
            if page == "crew":
                self.toast_message("There are no local hands available for hire here.", 3.5)
            elif service:
                self.toast_message(f"There is no {PORT_SERVICE_LABELS[service].lower()} at {self.docked_port}.", 3.5)
            return False
        page_names = {name for _, entries in self.port_menu_groups() for name, _ in entries}
        self.port_menu_page = page if page in page_names else "overview"
        self.port_menu_open = True
        self.port_menu_selection = 0
        self.port_menu_fleet_scroll = 0
        self.port_menu_list_scroll = 0
        self.port_menu_detail_scroll = 0
        self.port_menu_detail_scroll_max = 0
        self.port_menu_content_scroll = 0
        self.port_menu_content_scroll_max = 0
        self.diplomacy_open = False
        if self.port_menu_page == "jobs":
            self.ensure_day_job_board(self.docked_port)
        if self.port_menu_page in {"shipyard", "outfitter"}:
            self.port_menu_reset_invalid_category()
        self.cannon_held[-1] = False
        self.cannon_held[1] = False
        return True

    def close_port_menu(self):
        self.port_menu_open = False
        self.port_menu_fleet_scroll = 0
        self.port_menu_drag_source_record = None
        self.port_menu_drag_start = None
        self.port_menu_drag_position = None
        self.port_menu_dragging = False

    def port_local_prosperity(self, port=None):
        port = port or self.ports_by_name.get(self.docked_port)
        if port is None:
            return 0.0
        if hasattr(port, "refresh_service_profile"):
            port.refresh_service_profile()
        return max(0.0, min(100.0, float(getattr(port, "local_prosperity", 0.0))))

    def port_service_available(self, service, port=None):
        port = port or self.ports_by_name.get(self.docked_port)
        if port is None or service not in PORT_SERVICE_LABELS:
            return False
        if hasattr(port, "refresh_service_profile"):
            port.refresh_service_profile()
        services = getattr(port, "services", {}) or {}
        if not bool(services.get(service, False)):
            return False
        return self.port_local_prosperity(port) >= PORT_SERVICE_PROSPERITY_MINIMUMS[service]

    def port_page_service(self, page):
        return {
            "trade": "trade",
            "jobs": "job_board",
            "harbourmaster": "special_jobs",
            "shipyard": "shipyard",
            "outfitter": "outfitter",
            "repairs": "repairs",
            "fleet": "fleet",
            "diplomacy": "diplomacy",
        }.get(page, "")

    def port_page_available(self, page, port=None):
        port = port or self.ports_by_name.get(self.docked_port)
        if page == "crew":
            return bool(port and str(port.faction).lower() != "derelict" and self.port_local_prosperity(port) > 0.0)
        if page == "harbourmaster" and self.special_jobs_here():
            return True
        service = self.port_page_service(page)
        return not service or self.port_service_available(service, port)

    def port_menu_groups(self):
        groups = []
        for group, entries in self.PORT_MENU_PAGES:
            available = [(page, label) for page, label in entries if self.port_page_available(page)]
            if available:
                groups.append((group, available))
        return groups

    def port_menu_navigation(self):
        return [(key, label) for _, entries in self.port_menu_groups() for key, label in entries]

    def port_shipyard_stock(self, port=None):
        port = port or self.ports_by_name.get(self.docked_port)
        if port is None or not self.port_service_available("shipyard", port):
            return []
        prosperity = self.port_local_prosperity(port)
        return [ship_type for ship_type in shipyard_stock_for(port.name, port.faction, prosperity)
                if ship_type in SHIP_CLASSES]

    def port_outfitter_categories(self, port=None):
        port = port or self.ports_by_name.get(self.docked_port)
        if port is None or not self.port_service_available("outfitter", port):
            return []
        prosperity = self.port_local_prosperity(port)
        authored_categories = getattr(port, "outfitter_categories", None)
        available = (outfitter_categories_for(port.name, port.faction, prosperity)
                     if authored_categories is None else list(authored_categories))
        return filter_outfitter_categories(available, port.faction, prosperity)

    def port_menu_layout(self):
        width, height = self.screen.get_size()
        panel_width = min(1400, width - 40)
        panel_height = min(860, height - 36)
        panel = pygame.Rect((width - panel_width) // 2, (height - panel_height) // 2, panel_width, panel_height)
        header = pygame.Rect(panel.x + 28, panel.y + 18, panel.width - 56, 82)
        body_y = panel.y + 120
        body_h = panel.bottom - body_y - 48
        nav_w = max(188, min(245, int(panel.width * 0.19)))
        fleet_w = max(246, min(305, int(panel.width * 0.245)))
        nav = pygame.Rect(panel.x + 26, body_y, nav_w, body_h)
        fleet = pygame.Rect(panel.right - 26 - fleet_w, body_y, fleet_w, body_h)
        content = pygame.Rect(nav.right + 24, body_y, fleet.left - nav.right - 48, body_h)
        content_list_w = max(132, int(content.width * (0.47 if self.port_menu_page in {"outfitter", "shipyard", "jobs", "fleet", "harbourmaster"} else 0.405)))
        list_rect = pygame.Rect(content.x + 8, content.y + 62, content_list_w - 12, content.height - 78)
        detail_rect = pygame.Rect(list_rect.right + 14, list_rect.y,
                                  content.right - list_rect.right - 22, list_rect.height)
        if self.port_menu_page == "crew":
            detail_rect = pygame.Rect(content.x + 8, content.y + 62, content.width - 16, content.height - 78)
        category_rect = None
        if self.port_menu_page in {"shipyard", "outfitter"}:
            category_count = len(self.port_menu_category_definitions())
            category_rows = (category_count + 3) // 4
            category_height = category_rows * 22 + max(0, category_rows - 1) * 4
            category_rect = pygame.Rect(content.x + 8, content.y + 55, content.width - 16, category_height)
            list_bottom = list_rect.bottom
            list_rect.y = category_rect.bottom + 8
            list_rect.height = max(80, list_bottom - list_rect.y)
            detail_rect.y = list_rect.y
            detail_rect.height = max(80, list_bottom - detail_rect.y)
        action_rects = {}
        action_names = self.port_menu_actions()
        action_gap = 8
        if len(action_names) <= 2:
            columns = max(1, len(action_names))
            action_width = max(56, (detail_rect.width - 24 - action_gap * (columns - 1)) // columns)
            total_width = action_width * columns + action_gap * (columns - 1)
            x_start = detail_rect.x + (detail_rect.width - total_width) // 2
            for index, (name, _) in enumerate(action_names):
                action_rects[name] = pygame.Rect(x_start + index * (action_width + action_gap),
                                                  detail_rect.bottom - 41, action_width, 32)
        else:
            columns = 2
            action_width = max(56, (detail_rect.width - 24 - action_gap) // columns)
            rows = (len(action_names) + 1) // 2
            for index, (name, _) in enumerate(action_names):
                row = index // columns
                column = index % columns
                row_count = min(columns, len(action_names) - row * columns)
                row_width = row_count * action_width + (row_count - 1) * action_gap
                x_start = detail_rect.x + (detail_rect.width - row_width) // 2
                action_rects[name] = pygame.Rect(x_start + column * (action_width + action_gap),
                                                  detail_rect.bottom - 40 - (rows - 1 - row) * 38,
                                                  action_width, 32)
        return {"panel": panel, "header": header, "nav": nav, "content": content, "fleet": fleet,
                "list": list_rect, "detail": detail_rect, "categories": category_rect, "actions": action_rects,
                "margin": 20, "body_y": body_y}
    def port_menu_actions(self):
        page = self.port_menu_page
        if page == "overview":
            return [("depart", "Depart")]
        if page == "trade":
            lot = str(self.selected_trade_quantity()).replace("MAX", "all")
            return [("quantity_down", "Smaller lots"), ("quantity_up", "Bigger lots"), ("buy", f"Buy {lot}"), ("sell", f"Sell {lot}")]
        if page == "jobs":
            return [("toggle_job", "Select / Remove"), ("accept_jobs", "Accept Selected")]
        if page == "shipyard":
            return [("hire_escort", "Buy as Escort")]
        if page == "outfitter":
            return [("install", "Fit It"), ("sell_fitting", "Sell the old (X)")]
        if page == "repairs":
            return [("repair_selected", "Repair Selected"), ("repair_all", "Repair Entire Fleet")]
        if page == "crew":
            return [("hire_one", "Hire 1"), ("hire_five", "Hire 5"),
                    ("hire_max", "Fill to Max"), ("fire_one", "Discharge 1"),
                    ("fire_five", "Discharge 5"), ("pay_debt", "Pay Wage Debt")]
        if page == "fleet":
            selected_escorts = [record for record in self.port_menu_selected_ships()
                                if record["kind"] == "escort"]
            actions = [("set_order", "Apply Fleet Order"), ("sell_ship", "Sell Focused Ship"),
                       ("change_livery", "Change Flagship Colours")]
            parkable = [record for record in selected_escorts
                        if not record.get("parked_port")
                        and record["hull"] > 0]
            recommissionable = [record for record in selected_escorts
                                if record.get("parked_port") == self.docked_port]
            if parkable:
                label = "Park Selected Escorts" if len(parkable) > 1 else "Park Selected Escort"
                actions.insert(0, ("park_selected_escorts", label))
            if recommissionable:
                label = "Unpark Selected Escorts" if len(recommissionable) > 1 else "Unpark Selected Escort"
                actions.insert(0, ("unpark_selected_escorts", label))
            return actions
        if page == "diplomacy":
            return [("safe_conduct", "Request Safe Conduct"), ("gift", "Present Gift")]
        if page == "harbourmaster":
            hear = [("hear_out", "Hear Them Out")] if self.special_jobs_here() else []
            return [*hear, ("talk", "Harbour Office")]
        if page == "captain":
            return [("journal", "Open Captain's Log")]
        return []

    def port_menu_ship_records(self):
        records = [{"kind": "flagship", "index": -1, "selection_key": ("flagship", -1), "name": self.player_ship_name,
                    "type": self.current_ship, "hull": self.player_hull,
                    "max_hull": self.player_max_hull, "upgrades": self.upgrades,
                    "customisation": self.ship_customisation, "cannon_loadout": self.cannon_loadout,
                    "quality": normalise_ship_quality(getattr(self, "ship_quality", None)),
                    "crew": int(getattr(self, "player_crew", 0)),
                    "min_crew": ship_crew_limits(self.current_ship)[0],
                    "max_crew": ship_crew_limits(self.current_ship)[1]}]
        for index, escort in self.personal_fleet_entries():
            records.append({"kind": "escort", "index": index, "selection_key": ("escort", id(escort)), "name": escort.name,
                            "type": escort.ship_type, "hull": escort.hull,
                            "max_hull": escort.max_hull,
                            "upgrades": getattr(escort, "upgrades", {}) or {},
                            "customisation": normalise_ship_customisation(getattr(escort, "customisation", None)),
                            "cannon_loadout": getattr(escort, "cannon_loadout", {}) or {},
                            "quality": normalise_ship_quality(getattr(escort, "quality", None)),
                            "crew": int(getattr(escort, "crew", 0)),
                            "min_crew": ship_crew_limits(escort.ship_type)[0],
                            "max_crew": ship_crew_limits(escort.ship_type)[1],
                            "parked_port": getattr(escort, "parked_port", "")})
        return records

    def port_menu_selected_ship(self):
        records = self.port_menu_ship_records()
        selection = max(-1, min(len(records) - 2, int(self.port_menu_ship_selection)))
        self.port_menu_ship_selection = selection
        return records[selection + 1]

    def port_menu_sync_ship_selection(self):
        records = self.port_menu_ship_records()
        valid = {record["selection_key"] for record in records}
        selected = set(getattr(self, "port_menu_selected_ship_keys", set())) & valid
        if not selected:
            selected = {records[0]["selection_key"]}
        self.port_menu_selected_ship_keys = selected
        selected_ship = self.port_menu_selected_ship()
        if selected_ship["selection_key"] not in selected:
            first_selected = next(index for index, record in enumerate(records)
                                  if record["selection_key"] in selected)
            self.port_menu_ship_selection = first_selected - 1

    def port_menu_selected_ships(self):
        records = self.port_menu_ship_records()
        selected_keys = set(getattr(self, "port_menu_selected_ship_keys", set()))
        selected = [record for record in records if record["selection_key"] in selected_keys]
        if not selected:
            selected = [self.port_menu_selected_ship()]
        return selected

    def hire_crew_for_selected_ship(self, amount):
        if not self.docked_port or not self.port_page_available("crew"):
            self.toast_message("Crew can only be hired at a settled harbour.", 3.0)
            return False
        selected = self.port_menu_selected_ship()
        _, maximum = ship_crew_limits(selected["type"])
        current = normalise_ship_crew(selected["type"], selected["crew"])
        target = maximum if amount is None else min(maximum, current + max(0, int(amount)))
        hired = target - current
        if hired <= 0:
            self.toast_message(f"{selected['name']} already carries her full complement of {maximum:,} hands.", 3.2)
            return False
        if selected["kind"] == "flagship":
            self.player_crew = target
            self.adjust_crew_state(1.0, 0.5, reason="New hands have joined the ship.")
        else:
            escort = self.fleet[selected["index"]]
            escort.crew = target
            self.adjust_crew_state(1.0, 0.5, vessel=escort, reason="New hands have joined the ship.")
        self.add_journal(
            f"Hired {hired:,} additional hands aboard {selected['name']} at {self.docked_port}. "
            f"Her complement is now {target:,}/{maximum:,}; weekly wages are {target:,} gold."
        )
        self.toast_message(
            f"Hired {hired:,} hands aboard {selected['name']}. Crew: {target:,}/{maximum:,}. "
            f"Weekly wages: {target:,} gold.", 4.0
        )
        return True

    def discharge_crew_from_selected_ship(self, amount):
        selected = self.port_menu_selected_ship()
        minimum, _ = ship_crew_limits(selected["type"])
        current = normalise_ship_crew(selected["type"], selected["crew"])
        target = max(minimum, current - max(0, int(amount)))
        discharged = current - target
        if discharged <= 0:
            self.toast_message(f"{selected['name']} cannot fall below her minimum complement of {minimum:,}.", 3.2)
            return False
        if selected["kind"] == "flagship":
            self.player_crew = target
            self.adjust_crew_state(-0.5, 0.0, reason="Some hands have been discharged.")
        else:
            escort = self.fleet[selected["index"]]
            escort.crew = target
            self.adjust_crew_state(-0.5, 0.0, vessel=escort, reason="Some hands have been discharged.")
        self.add_journal(f"Discharged {discharged:,} hands from {selected['name']} at {self.docked_port}. Her complement is now {target:,}.")
        self.toast_message(f"Discharged {discharged:,} crew from {selected['name']}. {target:,} remain.", 3.5)
        return True

    def pay_crew_wage_debt(self):
        debt = max(0, int(getattr(self, "crew_wage_debt", 0)))
        if debt <= 0:
            self.toast_message("Your crew wages are fully paid.", 2.8)
            return False
        payment = min(max(0, int(self.gold)), debt)
        if payment <= 0:
            self.toast_message(f"You owe {debt:,} gold in crew wages, but have no funds to pay it.", 3.4)
            return False
        self.gold -= payment
        self.crew_wage_debt = debt - payment
        if self.crew_wage_debt:
            self.toast_message(f"Paid {payment:,} gold toward wages. {self.crew_wage_debt:,} gold remains owed.", 3.6)
        else:
            self.toast_message(f"Paid {payment:,} gold. Your crew wage debt is cleared.", 3.4)
        self.add_journal(f"Paid {payment:,} gold toward outstanding crew wages; {self.crew_wage_debt:,} gold remains owed.")
        return True

    def port_menu_shipyard_items(self):
        items = []
        filtered_types = set(filter_ship_types(SHIP_CLASSES, self.port_menu_shipyard_category))
        filtered_types.intersection_update(self.port_shipyard_stock())
        for name, stats in SHIP_CLASSES.items():
            if name not in filtered_types:
                continue
            category = SHIPYARD_CATEGORY_BY_CLASS.get(name, "Other")
            escort_price = max(240, int(stats["cost"] * 0.62))
            capacity = float(stats["outfit_capacity"])
            standard_space = float(stats["standard_outfit_space"])
            weekly_cost = int(round(float(stats.get("costs", 0.0))))
            items.append({"key": name, "kind": "ship", "group": category, "label": f"{name}  ·  {escort_price:,}g", "caption": category,
                          "detail": f"{stats['description']} Hull {stats['hull']}; crew {stats['min_crew']:,}–{stats['max_crew']:,}; {stats['guns'] * 2} fitted cannons / {stats['max_cannons']} maximum; cargo {stats['cargo']:.0f}; outfit capacity {capacity:.1f}, with {capacity - standard_space:.1f} free on the standard fit. Weekly ship running cost: {weekly_cost:+,} gold.",
                          "escort_cost": escort_price, "cost": escort_price})
        return items

    def port_menu_refit_items(self):
        ship = self.port_menu_selected_ship()
        base_stats = SHIP_CLASSES[ship["type"]]
        upgrades = ship["upgrades"]
        customisation = normalise_ship_customisation(ship.get("customisation"))
        loadout = normalise_cannon_loadout(
            ship.get("cannon_loadout"), ship["type"], customisation["cannon_type"], upgrades.get("cannons", 0)
        )
        used_space = ship_outfit_usage(ship["type"], upgrades, customisation, loadout)
        capacity = ship_outfit_capacity(ship["type"])
        remaining = capacity - used_space
        keys = [key for key in base_stats["outfitting"] if key in OUTFIT_UPGRADES]
        items = []
        for key in keys:
            level = int(upgrades.get(key, 0))
            definition = outfit_upgrade(key)
            space = float(definition.get("space", 0.0))
            cost = outfit_upgrade_cost(key, level)
            available_count = ship_outfit_max_additional_upgrade_count(
                ship["type"], upgrades, customisation, loadout, key
            )
            fitted = ""
            if key == "cannons":
                fitted = f" Fitted: {base_stats['guns'] + level}/{max_broadside_guns(ship['type'])} guns per broadside."
            action = "upgrade" if available_count > 0 else "none"
            count_text = f"Installed {level} · {space:.1f} space each · {available_count} more fit" if available_count else f"Installed {level} · {space:.1f} space each · no room for more"
            weekly_cost = float(definition.get("costs", 0.0))
            cost_detail = f" Weekly cost per fitting: {int(round(weekly_cost)):+,} gold." if weekly_cost else ""
            items.append({"kind": "upgrade", "key": key, "group": definition.get("group", OUTFITTER_CATEGORY_BY_FITTING.get(key, "Other")),
                          "caption": f"{level} fitted" if level else "Refit",
                          "label": f"{definition['name']}  ·  {cost:,}g", "detail": f"{definition['detail']} {count_text}.{fitted}{cost_detail}",
                          "cost": cost, "level": level, "space": space, "action": action})
        installed_text = ", ".join(f"{name} × {count}" for name, count in loadout.items())
        for cannon_type, cannon in CANNON_TYPES.items():
            source_type = cannon_replacement_type(loadout, cannon_type)
            fitted_count = loadout.get(cannon_type, 0)
            available = source_type is not None
            cost = int(cannon["price"])
            replacement_loadout = dict(loadout)
            delta = 0.0
            if available:
                replacement_loadout[source_type] -= 1
                if replacement_loadout[source_type] <= 0:
                    del replacement_loadout[source_type]
                replacement_loadout[cannon_type] = replacement_loadout.get(cannon_type, 0) + 1
                projected = ship_outfit_usage(ship["type"], upgrades, customisation, replacement_loadout)
                delta = projected - used_space
                available = projected <= capacity + 0.0001
            cannon_space = float(outfit_option("cannon_type", cannon_type).get("space", 0.0))
            label = f"{cannon_type}  ·  {cost:,}g" if available else f"{cannon_type}  ·  "
            cannon_weekly_cost = float(outfit_option("cannon_type", cannon_type).get("costs", 0.0))
            detail = f"{cannon['detail']} Battery: {installed_text or 'No guns fitted'}. Each pair means one port and one starboard gun. Outfit-space change: {delta:+.1f} ({cannon_space:.1f} per pair)."
            if cannon_weekly_cost:
                detail += f" Weekly cost per pair: {int(round(cannon_weekly_cost)):+,} gold."
            if source_type:
                detail += f" Replaces one pair of {source_type}."
            items.append({"kind": "cannon_pair", "group": "Weapons", "cannon_type": cannon_type, "source_type": source_type,
                          "caption": f"{fitted_count} pair{'s' if fitted_count != 1 else ''} fitted" if fitted_count else "A pair of guns", "loadout": replacement_loadout,
                          "label": label, "detail": detail, "cost": cost, "space_delta": delta,
                          "action": "cannon_pair" if available else "none"})
        for category, title, options in CUSTOMISATION_CATEGORIES:
            if category == "cannon_type":
                continue
            for option, values in options.items():
                if not ship_fitting_available(ship["type"], category, option):
                    continue
                installed = customisation[category] == option
                price = int(values["price"])
                option_space = float(outfit_option(category, option).get("space", 0.0))
                projected_customisation = dict(customisation)
                projected_customisation[category] = option
                projected = ship_outfit_usage(ship["type"], upgrades, projected_customisation, loadout)
                can_fit = projected <= capacity + 0.0001
                action = "none" if installed or not can_fit else "customise"
                label = f"{option}  ·  {'fitted' if installed else f'{price:,}g'}"
                detail = values.get("detail", "A shipwright's custom fitting.")
                weekly_cost = float(values.get("costs", 0.0))
                if weekly_cost:
                    detail += f" Weekly running cost: {int(round(weekly_cost)):+,} gold."
                if installed:
                    detail = "Currently installed on this vessel. " + detail
                else:
                    detail += f" Outfit space: {option_space:.1f}; projected use {projected:.1f}/{capacity:.1f}."
                    if not can_fit:
                        detail += " Not enough room aboard this vessel."
                items.append({"kind": "customisation", "category": category, "caption": title,
                              "group": OUTFITTER_CATEGORY_BY_FITTING.get(category, "Other"), "option": option,
                              "label": label, "detail": detail, "cost": price, "space": option_space,
                              "installed": installed, "action": action})
        allowed_categories = set(self.port_outfitter_categories())
        items = [item for item in items if item.get("group") in allowed_categories]
        return filter_outfitter_items(items, self.port_menu_outfitter_category)

    def port_menu_category_definitions(self):
        if self.port_menu_page == "shipyard":
            available_ships = set(self.port_shipyard_stock())
            definitions = [(label, ship_types) for label, ship_types in SHIPYARD_CATEGORIES
                           if ship_types is None or any(ship_type in available_ships for ship_type in ship_types)]
            return tuple(definitions)
        if self.port_menu_page == "outfitter":
            available = set(self.port_outfitter_categories())
            return tuple((label, fitting_keys) for label, fitting_keys in OUTFITTER_CATEGORIES
                         if label == "All Fittings" or label in available)
        return ()

    def port_menu_category_rects(self, layout):
        definitions = self.port_menu_category_definitions()
        category_rect = layout.get("categories")
        if not definitions or category_rect is None:
            return []
        columns = 4
        gap_x = 4
        gap_y = 4
        rows = (len(definitions) + columns - 1) // columns
        button_height = 22
        button_width = (category_rect.width - gap_x * (columns - 1)) // columns
        rects = []
        for index, (label, _) in enumerate(definitions):
            row, column = divmod(index, columns)
            rect = pygame.Rect(category_rect.x + column * (button_width + gap_x),
                               category_rect.y + row * (button_height + gap_y),
                               button_width, button_height)
            rects.append((label, rect))
        return rects

    def port_menu_set_category(self, category):
        if self.port_menu_page in {"shipyard", "outfitter"}:
            valid = {label for label, _ in self.port_menu_category_definitions()}
            if category in valid and self.port_menu_page == "shipyard":
                self.port_menu_shipyard_category = category
            elif category in valid and self.port_menu_page == "outfitter":
                self.port_menu_outfitter_category = category
        self.port_menu_selection = 0
        self.port_menu_list_scroll = 0

    def port_menu_current_items(self):
        page = self.port_menu_page
        if page == "harbourmaster":
            return [{"key": mission.mission_id, "mission": mission, "label": f"{mission.name}  ·  {self.mission_reward_label(mission)}",
                     "detail": mission.description} for mission in self.special_jobs_here()]
        service = self.port_page_service(page)
        if service and not self.port_service_available(service):
            return []
        if page == "trade":
            return [{"key": good["id"], "label": good["name"], "detail": good["description"]} for good in TRADE_GOODS]
        if page == "jobs":
            items = []
            kind_labels = {"cargo": "Cargo", "letter": "Letter", "passenger": "Passenger", "rescue": "Rescue", "bounty": "Bounty", "smuggling": "Smuggling", "survey": "Survey", "salvage": "Salvage"}
            for job in self.day_job_offers.get(self.docked_port, []):
                destination = f"Target: {job.target_name}" if job.kind in {"bounty", "survey", "salvage"} else f"To {job.destination}"
                items.append({"key": job.job_id, "label": f"{job.title}  ·  {kind_labels.get(job.kind, 'Work')}",
                              "detail": f"{destination}  ·  {job.reward:,} gold  ·  {job.payload}"})
            return items
        if page == "shipyard":
            return self.port_menu_shipyard_items()
        if page == "outfitter":
            return self.port_menu_refit_items()
        if page == "crew":
            return []
        if page == "repairs":
            ship = self.port_menu_selected_ship()
            return [{"key": "selected", "label": f"Repair {ship['name']}",
                     "detail": f"Restore hull from {ship['hull']:.0f} to {ship['max_hull']:.0f}.",
                     "cost": max(0, int(ship["max_hull"] - ship["hull"]) * 2)}]
        if page == "fleet":
            orders = (("follow", "Follow in Formation", "Sail in formation and defend the fleet when threatened."),
                      ("gather", "Gather around Flagship", "Regroup in a close protective formation."),
                      ("fight", "Fight Nearby Enemies", "Hunt nearby hostile ships and attack."),
                      ("hold_fire", "Hold Fire", "Maintain formation without shooting or pursuing."))
            return [{"key": key, "label": f"{label}{'  ·  in force' if self.fleet_order == key else ''}", "detail": detail}
                    for key, label, detail in orders]
        if page == "diplomacy":
            return [{"key": faction, "label": faction} for faction in FACTION_NAMES]
        return []

    def port_menu_reset_invalid_category(self):
        if self.port_menu_page == "shipyard":
            valid = {label for label, _ in self.port_menu_category_definitions()}
            if self.port_menu_shipyard_category not in valid:
                self.port_menu_shipyard_category = "All Ships"
        elif self.port_menu_page == "outfitter":
            valid = {label for label, _ in self.port_menu_category_definitions()}
            if self.port_menu_outfitter_category not in valid:
                self.port_menu_outfitter_category = "All Fittings"

    def port_menu_set_page(self, page):
        service = self.port_page_service(page)
        if not self.port_page_available(page):
            if page == "crew":
                self.toast_message("There are no local hands available for hire here.", 3.5)
            elif service:
                self.toast_message(f"There is no {PORT_SERVICE_LABELS[service].lower()} at {self.docked_port}.", 3.5)
            return
        if page == "jobs" and not self.intro_mission_completed():
            self.toast_message("Complete the harbour introduction before taking other harbour work.", 4.5)
            return
        if page == "trade" and self.port_attitude(self.ports_by_name[self.docked_port]) == "HOSTILE":
            self.toast_message("The harbour's factors refuse to trade with a hostile captain.", 3.2)
            return
        if page == "jobs":
            self.ensure_day_job_board(self.docked_port)
        self.port_menu_page = page
        self.port_menu_nav_group = next((index for index, (_, entries) in enumerate(self.port_menu_groups())
                                         if any(name == page for name, _ in entries)), 0)
        self.port_menu_selection = 0
        self.port_menu_list_scroll = 0
        self.port_menu_detail_scroll = 0
        self.port_menu_detail_scroll_max = 0
        self.port_menu_content_scroll = 0
        self.port_menu_content_scroll_max = 0
        if page in {"shipyard", "outfitter"}:
            self.port_menu_reset_invalid_category()
        if page == "diplomacy":
            self.port_menu_faction_selection = max(0, min(len(FACTION_NAMES) - 1, self.port_menu_faction_selection))

    def port_menu_select_ship(self, selection, shift=False):
        records = self.port_menu_ship_records()
        target_index = max(0, min(len(records) - 1, int(selection) + 1))
        self.port_menu_ship_selection = target_index - 1
        target_key = records[target_index]["selection_key"]
        if shift:
            anchor = max(0, min(len(records) - 1, int(getattr(self, "port_menu_ship_selection_anchor", 0))))
            low, high = sorted((anchor, target_index))
            self.port_menu_selected_ship_keys = {records[index]["selection_key"] for index in range(low, high + 1)}
        else:
            self.port_menu_selected_ship_keys = {target_key}
            self.port_menu_ship_selection_anchor = target_index
        self.port_menu_selection = 0

    def port_menu_activate_action(self, action):
        page = self.port_menu_page
        service = self.port_page_service(page)
        if service and not self.port_service_available(service):
            self.toast_message(f"There is no {PORT_SERVICE_LABELS[service].lower()} at {self.docked_port}.", 3.5)
            return
        items = self.port_menu_current_items()
        selected = items[self.port_menu_selection] if items and self.port_menu_selection < len(items) else None
        if action == "depart":
            self.undock()
            return
        if action == "trade":
            self.port_menu_set_page("trade")
            return
        if action == "jobs":
            self.port_menu_set_page("jobs")
            return
        if action == "shipyard":
            self.port_menu_set_page("shipyard")
            return
        if action == "talk":
            self.open_port_talk()
            return
        if action == "journal":
            self.close_port_menu()
            self.journal_open = True
            return
        if page == "trade" and selected:
            good_id = selected["key"]
            if action == "buy":
                self.buy_trade_cargo(good_id)
            elif action == "sell":
                self.sell_trade_cargo(good_id)
            elif action == "quantity_down":
                self.market_quantity_index = max(0, self.market_quantity_index - 1)
            elif action == "quantity_up":
                self.market_quantity_index = min(2, self.market_quantity_index + 1)
            return
        if action == "hear_out":
            if selected:
                self.show_mission_offer_by_id(selected["key"])
            return
        if page == "jobs":
            if action == "toggle_job" and selected:
                self.toggle_day_job_selection(self.port_menu_selection)
            elif action == "accept_jobs":
                self.accept_selected_day_jobs()
            return
        if page == "shipyard" and selected:
            if action == "hire_escort":
                self.execute_shipyard_item({"action": "hire", "key": selected["key"], "cost": selected["escort_cost"]})
            return
        if page == "outfitter":
            if action == "install" and selected:
                self.port_menu_install_selected_fitting(selected)
            elif action == "sell_fitting":
                self.port_menu_sell_selected_fitting()
            return
        if page == "repairs":
            if action == "repair_selected":
                ship = self.port_menu_selected_ship()
                missing = max(0, int(ship["max_hull"] - ship["hull"]))
                cost = missing * 2
                if not missing:
                    self.toast_message(f"{ship['name']} is already shipshape.", 2.7)
                elif self.gold < cost:
                    self.toast_message(f"Repairs cost {format_gold(cost)} gold. You have {format_gold(self.gold)}.", 3.2)
                elif ship["kind"] == "flagship":
                    self.execute_shipyard_item({"action": "repair_flagship", "key": ""})
                else:
                    escort = self.fleet[ship["index"]]
                    self.gold -= cost
                    escort.hull = escort.max_hull
                    escort.disabled = False
                    escort.disabled_heading = None
                    self.toast_message(f"{escort.name} fully repaired for {cost} gold.", 3.0)
                return
            if action == "repair_all":
                missing_flagship = max(0, self.player_max_hull - self.player_hull)
                personal_fleet = [escort for _, escort in self.personal_fleet_entries()]
                missing_fleet = sum(max(0, escort.max_hull - escort.hull) for escort in personal_fleet)
                total_cost = (missing_flagship + missing_fleet) * 2
                if total_cost == 0:
                    self.toast_message("Your entire fleet is already shipshape.", 2.8)
                elif self.gold < total_cost:
                    self.toast_message(f"Fleet-wide repairs cost {format_gold(total_cost)} gold. You have {format_gold(self.gold)}.", 3.4)
                else:
                    self.gold -= total_cost
                    self.player_hull = self.player_max_hull
                    self.player_disabled = False
                    self.player_disabled_heading = None
                    for escort in personal_fleet:
                        escort.hull = escort.max_hull
                        escort.disabled = False
                        escort.disabled_heading = None
                    self.toast_message(f"The entire fleet has been repaired for {total_cost:,} gold.", 3.5)
                return
        if page == "crew":
            if action == "hire_one":
                self.hire_crew_for_selected_ship(1)
            elif action == "hire_five":
                self.hire_crew_for_selected_ship(5)
            elif action == "hire_max":
                self.hire_crew_for_selected_ship(None)
            elif action == "fire_one":
                self.discharge_crew_from_selected_ship(1)
            elif action == "fire_five":
                self.discharge_crew_from_selected_ship(5)
            elif action == "pay_debt":
                self.pay_crew_wage_debt()
            return
        if page == "fleet" and selected:
            if action in {"park_selected_escorts", "park_escort"}:
                self.park_selected_escorts()
            elif action in {"unpark_selected_escorts", "unpark_escort"}:
                self.unpark_selected_escorts()
            elif action == "set_order":
                self.set_fleet_order(selected["key"])
            elif action == "sell_ship":
                self.port_menu_sell_selected_ship()
            elif action == "change_livery":
                self.player_livery = (self.player_livery + 1) % len(SHIP_LIVERIES)
                self.toast_message(f"New livery: {SHIP_LIVERIES[self.player_livery][0]}.", 2.8)
            return
        if page == "diplomacy" and selected:
            faction = selected["key"]
            self.port_menu_faction_selection = FACTION_NAMES.index(faction)
            if action == "gift":
                self.offer_diplomatic_gift(faction)
            elif action == "safe_conduct":
                self.request_safe_conduct(faction)
            return

    def port_menu_install_selected_fitting(self, item):
        if not self.port_service_available("outfitter"):
            self.toast_message(f"There is no outfitter at {self.docked_port}.", 3.2)
            return
        ships = self.port_menu_selected_ships()
        fitting_kind = item.get("kind")
        eligible = []
        skipped = 0
        for ship in ships:
            ship_upgrades = ship["upgrades"]
            ship_customisation = normalise_ship_customisation(ship.get("customisation"))
            ship_loadout = normalise_cannon_loadout(
                ship.get("cannon_loadout"), ship["type"], ship_customisation["cannon_type"],
                ship_upgrades.get("cannons", 0)
            )
            if fitting_kind == "customisation":
                category = item["category"]
                option = item["option"]
                candidate = dict(ship_customisation)
                candidate[category] = option
                candidate_loadout = (default_cannon_loadout(ship["type"], option, ship_upgrades.get("cannons", 0))
                                     if category == "cannon_type" else ship_loadout)
                projected = ship_outfit_usage(ship["type"], ship_upgrades, candidate, candidate_loadout)
                if (not ship_fitting_available(ship["type"], category, option)
                        or ship_customisation.get(category) == option
                        or projected > ship_outfit_capacity(ship["type"]) + 0.0001):
                    skipped += 1
                    continue
                cost = ship_customisation_price(category, option)
                eligible.append((ship, cost))
            elif fitting_kind == "cannon_pair":
                source_type = cannon_replacement_type(ship_loadout, item["cannon_type"])
                if source_type is None:
                    skipped += 1
                    continue
                candidate_loadout = dict(ship_loadout)
                candidate_loadout[source_type] -= 1
                if candidate_loadout[source_type] <= 0:
                    del candidate_loadout[source_type]
                candidate_loadout[item["cannon_type"]] = candidate_loadout.get(item["cannon_type"], 0) + 1
                projected = ship_outfit_usage(ship["type"], ship_upgrades, ship_customisation, candidate_loadout)
                if projected > ship_outfit_capacity(ship["type"]) + 0.0001:
                    skipped += 1
                    continue
                eligible.append((ship, int(item["cost"])))
            elif fitting_kind == "upgrade":
                key = item["key"]
                space = outfit_upgrade_space(key)
                available_count = ship_outfit_max_additional_upgrade_count(
                    ship["type"], ship_upgrades, ship_customisation, ship_loadout, key, requested=1
                )
                if key not in SHIP_CLASSES[ship["type"]]["outfitting"] or available_count < 1:
                    skipped += 1
                    continue
                cost = outfit_upgrade_cost(key, int(ship_upgrades.get(key, 0)))
                eligible.append((ship, cost))
        if not eligible:
            self.toast_message("None of the selected vessels can accept that fitting.", 3.2)
            return
        total_cost = sum(cost for _, cost in eligible)
        if self.gold < total_cost:
            self.toast_message(f"Fitting {len(eligible)} vessels costs {format_gold(total_cost)} gold. You have {format_gold(self.gold)}.", 3.8)
            return
        for ship, cost in eligible:
            if fitting_kind == "customisation":
                self.install_ship_customisation(ship, item["category"], item["option"])
            elif fitting_kind == "cannon_pair":
                self.install_cannon_pair(ship, item["cannon_type"], cost)
            elif ship["kind"] == "flagship":
                self.execute_shipyard_item({"action": "upgrade", "key": item["key"]})
            else:
                self.execute_shipyard_item({"action": "upgrade_escort",
                                            "key": f"{ship['index']}:{item['key']}", "cost": cost})
        skipped_text = f" {skipped} selected vessel(s) could not take it." if skipped else ""
        self.toast_message(f"Fitting installed aboard {len(eligible)} vessel(s) for {format_gold(total_cost)} gold.{skipped_text}", 4.2)

    def port_menu_outfit_sale_plan(self):
        if self.port_menu_page != "outfitter":
            return []
        items = self.port_menu_current_items()
        if not items:
            return []
        item_index = max(0, min(len(items) - 1, int(self.port_menu_selection)))
        item = items[item_index]
        plan = []
        for record in self.port_menu_selected_ships():
            ship_type = record["type"]
            upgrades = record["upgrades"]
            customisation = normalise_ship_customisation(record.get("customisation"))
            loadout = normalise_cannon_loadout(
                record.get("cannon_loadout"), ship_type, customisation["cannon_type"], upgrades.get("cannons", 0)
            )
            item_kind = item.get("kind")
            if item_kind == "upgrade":
                key = item.get("key", "")
                level = max(0, int(upgrades.get(key, 0)))
                if level <= 0:
                    continue
                definition = outfit_upgrade(key)
                paid_price = outfit_upgrade_cost(key, level - 1)
                value = int(round(paid_price * float(definition["resale_fraction"])))
            elif item_kind == "customisation":
                category = item.get("category", "")
                option = item.get("option", "")
                if (customisation.get(category) != option
                        or DEFAULT_SHIP_CUSTOMISATION.get(category) == option):
                    continue
                definition = outfit_option(category, option)
                paid_price = ship_customisation_price(category, option)
                value = int(round(paid_price * float(definition["resale_fraction"])))
            elif item_kind == "cannon_pair":
                cannon_type = item.get("cannon_type", "")
                if cannon_type == "Standard Culverins" or int(loadout.get(cannon_type, 0)) <= 0:
                    continue
                definition = CANNON_TYPES.get(cannon_type, {})
                paid_price = int(definition.get("price", 0))
                value = int(round(paid_price * float(definition["resale_fraction"])))
            else:
                continue
            if paid_price != 0:
                plan.append({"record": record, "item": item, "value": value, "paid_price": paid_price})
        return plan

    def port_menu_sell_selected_fitting(self):
        if not self.port_service_available("outfitter"):
            self.toast_message(f"There is no outfitter at {self.docked_port}.", 3.2)
            return False
        plan = self.port_menu_outfit_sale_plan()
        if not plan:
            self.toast_message("Select an installed fitting before selling. Standard equipment cannot be sold.", 3.2)
            return False
        total_value = sum(int(entry["value"]) for entry in plan)
        if total_value < 0 and self.gold < abs(total_value):
            self.toast_message(
                f"Removing these fittings requires {abs(total_value):,} gold. You have {self.gold:,}.", 3.5
            )
            return False
        item = plan[0]["item"]
        item_name = item.get("label", "fitting").split("  ·  ")[0]
        for entry in plan:
            record = entry["record"]
            selected_item = entry["item"]
            ship_type = record["type"]
            upgrades = record["upgrades"]
            customisation = normalise_ship_customisation(record.get("customisation"))
            loadout = normalise_cannon_loadout(
                record.get("cannon_loadout"), ship_type, customisation["cannon_type"], upgrades.get("cannons", 0)
            )
            item_kind = selected_item["kind"]
            if item_kind == "upgrade":
                key = selected_item["key"]
                upgrades[key] = max(0, int(upgrades.get(key, 0)) - 1)
                if key == "cannons":
                    removable = [name for name, count in loadout.items() if int(count) > 0]
                    if removable:
                        least_cost_type = min(removable, key=lambda name: (int(CANNON_TYPES.get(name, {}).get("price", 0)), name))
                        loadout[least_cost_type] -= 1
                        if loadout[least_cost_type] <= 0:
                            del loadout[least_cost_type]
                    loadout = normalise_cannon_loadout(
                        loadout, ship_type, customisation["cannon_type"], upgrades.get("cannons", 0)
                    )
                    self.port_menu_store_ship_cannon_loadout(record, loadout)
                if key == "hull":
                    self.port_menu_refresh_ship_hull(record, customisation, upgrades)
            elif item_kind == "customisation":
                category = selected_item["category"]
                if record["kind"] == "flagship":
                    old_max_hull = max(1, int(self.player_ship_stats()["hull"]))
                    old_hull_ratio = max(0.0, min(1.0, self.player_hull / old_max_hull))
                else:
                    escort = self.fleet[record["index"]]
                    old_hull_ratio = max(0.0, min(1.0, escort.hull / max(1, escort.max_hull)))
                customisation[category] = DEFAULT_SHIP_CUSTOMISATION[category]
                self.port_menu_store_ship_customisation(record, customisation)
                self.port_menu_refresh_ship_hull(record, customisation, upgrades)
                if record["kind"] == "flagship":
                    self.player_hull = max(1, min(self.player_max_hull, int(round(self.player_max_hull * old_hull_ratio))))
                else:
                    escort.hull = max(1, min(escort.max_hull, int(round(escort.max_hull * old_hull_ratio))))
                if category == "cannon_mount" and record["kind"] == "flagship":
                    self.chaser_cooldowns = {"bow": 0.0, "stern": 0.0}
                    self.chaser_held = {"bow": False, "stern": False}
            elif item_kind == "cannon_pair":
                cannon_type = selected_item["cannon_type"]
                loadout[cannon_type] = max(0, int(loadout.get(cannon_type, 0)) - 1)
                if loadout[cannon_type] <= 0:
                    loadout.pop(cannon_type, None)
                loadout["Standard Culverins"] = loadout.get("Standard Culverins", 0) + 1
                loadout = normalise_cannon_loadout(
                    loadout, ship_type, customisation["cannon_type"], upgrades.get("cannons", 0)
                )
                self.port_menu_store_ship_cannon_loadout(record, loadout)
            self.add_journal(
                f"Sold one {item_name} fitting from {record['name']} at {self.docked_port} for {entry['value']:,} gold."
            )
        self.gold += total_value
        self.cannon_battery_timers = {-1: [], 1: []}
        self.cannon_battery_rates = {-1: [], 1: []}
        self.cannon_first_volley_fired = {-1: False, 1: False}
        if hasattr(self, "chaser_cooldowns") and any(
                entry["item"].get("kind") == "customisation"
                and entry["item"].get("category") == "cannon_mount" for entry in plan):
            self.chaser_cooldowns = {"bow": 0.0, "stern": 0.0}
            self.chaser_held = {"bow": False, "stern": False}
        vessel_count = len(plan)
        self.toast_message(
            f"Sold {item_name} from {vessel_count} vessel{'s' if vessel_count != 1 else ''} for {total_value:,} gold.", 4.0
        )
        return True

    def port_menu_store_ship_customisation(self, record, customisation):
        selected = normalise_ship_customisation(customisation)
        if record["kind"] == "flagship":
            self.ship_customisation = selected
        else:
            self.fleet[record["index"]].customisation = selected

    def port_menu_store_ship_cannon_loadout(self, record, loadout):
        if record["kind"] == "flagship":
            self.cannon_loadout = dict(loadout)
        else:
            escort = self.fleet[record["index"]]
            escort.cannon_loadout = dict(loadout)
            escort.cooldown = 0.0

    def port_menu_refresh_ship_hull(self, record, customisation, upgrades):
        if record["kind"] == "flagship":
            stats = self.player_ship_stats()
            self.player_max_hull = stats["hull"]
            self.player_hull = max(1, min(self.player_max_hull, int(self.player_hull)))
            return
        escort = self.fleet[record["index"]]
        effects = ship_customisation_effects(customisation)
        base_hull = SHIP_CLASSES[escort.ship_type]["hull"] * ship_hull_quality(getattr(escort, "quality", None))
        hull_upgrade = max(0, int(upgrades.get("hull", 0))) * ESCORT_HULL_UPGRADE_AMOUNT
        escort.max_hull = max(1, int(round(base_hull * effects["hull"])) + hull_upgrade)
        escort.hull = max(1, min(escort.max_hull, int(escort.hull)))

    def port_menu_promote_escort_to_flagship(self, escort_index, demote_old=True):
        try:
            promoted = self.fleet[int(escort_index)]
        except (ValueError, IndexError):
            self.toast_message("That escort is no longer in the fleet.", 3.0)
            return False
        if getattr(promoted, "parked_port", ""):
            self.toast_message(f"{promoted.name} is laid up at {promoted.parked_port}. Recommission her before taking command.", 3.8)
            return False
        if getattr(promoted, "mission_support_for", "") or promoted.hull <= 0:
            self.toast_message("Only a surviving ship in your personal fleet can become flagship.", 3.2)
            return False
        promoted_customisation = normalise_ship_customisation(getattr(promoted, "customisation", None))
        promoted_upgrades = getattr(promoted, "upgrades", {}) or {}
        promoted_capacity = (CARGO_CAPACITY_BY_SHIP.get(promoted.ship_type, 42.0)
                             * ship_customisation_effects(promoted_customisation)["cargo"]
                             + max(0, int(promoted_upgrades.get("cargo", 0))) * 12.0)
        if self.cargo_load() > promoted_capacity + 0.001:
            self.toast_message(f"Your cargo will not fit aboard {promoted.name}. Reduce the hold before changing flagship.", 4.0)
            return False
        personal_indices = [index for index, ship in self.personal_fleet_entries()]
        if int(escort_index) not in personal_indices:
            return False
        old_flagship = None
        old_flagship_name = self.player_ship_name
        if demote_old:
            old_flagship = FleetShip(
                old_flagship_name, self.current_ship, self.ship_x, self.ship_y,
                self.ship_heading, max(1, int(self.player_hull)), max(1, int(self.player_max_hull)),
                vx=getattr(self, "ship_vx", 0.0), vy=getattr(self, "ship_vy", 0.0),
                quality=normalise_ship_quality(getattr(self, "ship_quality", None)),
                crew=int(getattr(self, "player_crew", ship_crew_limits(self.current_ship)[0])),
            )
            old_flagship.upgrades = {key: int(value) for key, value in self.upgrades.items()}
            old_flagship.customisation = normalise_ship_customisation(self.ship_customisation)
            old_flagship.cannon_loadout = dict(self.cannon_loadout)
            old_flagship.anchor_x = old_flagship.x
            old_flagship.anchor_y = old_flagship.y
        promoted_data = {
            "name": promoted.name,
            "type": promoted.ship_type,
            "quality": normalise_ship_quality(getattr(promoted, "quality", None)),
            "customisation": normalise_ship_customisation(getattr(promoted, "customisation", None)),
            "upgrades": {key: int(value) for key, value in (getattr(promoted, "upgrades", {}) or {}).items()},
            "cannon_loadout": dict(getattr(promoted, "cannon_loadout", {}) or {}),
            "crew": int(getattr(promoted, "crew", ship_crew_limits(promoted.ship_type)[0])),
            "hull_ratio": max(0.0, min(1.0, promoted.hull / max(1, promoted.max_hull))),
        }
        self.current_ship = promoted_data["type"]
        self.player_ship_name = promoted_data["name"][:24]
        self.ship_quality = promoted_data["quality"]
        self.ship_customisation = promoted_data["customisation"]
        self.upgrades = promoted_data["upgrades"]
        self.player_crew = normalise_ship_crew(self.current_ship, promoted_data["crew"])
        for key in ("cannons", "hull", "rigging", "rudder", "cargo"):
            self.upgrades[key] = max(0, int(self.upgrades.get(key, 0)))
        self.cannon_loadout = normalise_cannon_loadout(
            promoted_data["cannon_loadout"], self.current_ship,
            self.ship_customisation.get("cannon_type", "Standard Culverins"), self.upgrades["cannons"],
        )
        self.player_max_hull = self.player_ship_stats()["hull"]
        self.player_hull = max(1, min(self.player_max_hull, int(round(self.player_max_hull * promoted_data["hull_ratio"]))))
        self.fleet.pop(int(escort_index))
        if old_flagship is not None:
            self.fleet.insert(min(int(escort_index), len(self.fleet)), old_flagship)
        self.cannon_held = {-1: False, 1: False}
        self.cannon_first_volley_fired = {-1: False, 1: False}
        self.cannon_battery_timers = {-1: [], 1: []}
        self.cannon_battery_rates = {-1: [], 1: []}
        self.chaser_cooldowns = {"bow": 0.0, "stern": 0.0}
        self.chaser_held = {"bow": False, "stern": False}
        self.port_menu_ship_selection = -1
        self.port_menu_selected_ship_keys = {("flagship", -1)}
        self.port_menu_ship_selection_anchor = 0
        self.port_menu_fleet_scroll = 0
        self.add_journal(f"Promoted {promoted_data['name']} to flagship at {self.docked_port}; {old_flagship_name} joined the personal fleet.")
        self.toast_message(f"{promoted_data['name']} is now your flagship. {old_flagship_name} has joined your escorts.", 4.2)
        return True

    def port_menu_set_selected_as_flagship(self):
        selected = self.port_menu_selected_ship()
        if selected["kind"] != "escort":
            self.toast_message("Select one of your escorts before setting a new flagship.", 3.2)
            return False
        return self.port_menu_promote_escort_to_flagship(selected["index"], demote_old=True)

    def port_menu_move_ship_row(self, source_index, target_index):
        records = self.port_menu_ship_records()
        if not records:
            return
        source_index = max(0, min(len(records) - 1, int(source_index)))
        target_index = max(0, min(len(records) - 1, int(target_index)))
        if source_index == target_index:
            return
        if source_index == 0:
            self.port_menu_promote_escort_to_flagship(records[target_index]["index"], demote_old=True)
            return
        if target_index == 0:
            self.port_menu_promote_escort_to_flagship(records[source_index]["index"], demote_old=True)
            return
        personal_slots = [index for index, _ in self.personal_fleet_entries()]
        personal_ships = [self.fleet[index] for index in personal_slots]
        source_rank = source_index - 1
        target_rank = target_index - 1
        if source_rank >= len(personal_ships) or target_rank >= len(personal_ships):
            return
        moving = personal_ships.pop(source_rank)
        personal_ships.insert(target_rank, moving)
        for slot, ship in zip(personal_slots, personal_ships):
            self.fleet[slot] = ship
        self.port_menu_ship_selection = target_index - 1
        self.port_menu_ship_selection_anchor = target_index
        self.port_menu_sync_ship_selection()

    def port_menu_handle_drag_motion(self, position, buttons):
        if self.port_menu_drag_source_record is None or not buttons or not buttons[0]:
            return
        self.port_menu_drag_position = tuple(position)
        if self.port_menu_drag_start is not None:
            dx = position[0] - self.port_menu_drag_start[0]
            dy = position[1] - self.port_menu_drag_start[1]
            if dx * dx + dy * dy >= 64:
                self.port_menu_dragging = True

    def port_menu_finish_drag(self, position):
        if self.port_menu_dragging:
            layout = self.port_menu_layout()
            records = self.port_menu_ship_records()
            rows = self.port_menu_ship_row_rects(layout["fleet"])
            visible = max(1, len(rows))
            start = max(0, min(self.port_menu_fleet_scroll, max(0, len(records) - visible)))
            target = next((start + index for index, row in enumerate(rows) if row.collidepoint(position)), None)
            if target is not None:
                self.port_menu_move_ship_row(self.port_menu_drag_source_record, target)
        self.port_menu_drag_source_record = None
        self.port_menu_drag_start = None
        self.port_menu_drag_position = None
        self.port_menu_dragging = False

    def park_selected_escorts(self):
        selected_escorts = [record for record in self.port_menu_selected_ships()
                            if record["kind"] == "escort"]
        if not selected_escorts:
            self.toast_message("Select one or more escorts to lay up in harbour.", 3.0)
            return
        parked_count = 0
        skipped_count = 0
        parked_port = self.ports_by_name.get(self.docked_port)
        for record in selected_escorts:
            escort = self.fleet[record["index"]]
            if getattr(escort, "mission_support_for", "") or escort.hull <= 0 or getattr(escort, "sinking", False):
                skipped_count += 1
                continue
            if getattr(escort, "parked_port", ""):
                skipped_count += 1
                continue
            escort.parked_port = self.docked_port
            if parked_port is not None:
                escort.x, escort.y = self.harbour_berth_position(parked_port, PORT_BERTH_CENTER_SLOT)
            escort.vx = escort.vy = 0.0
            escort.cooldown = 0.0
            escort.anchor_x, escort.anchor_y = escort.x, escort.y
            self.add_journal(f"Laid up {escort.name} at {self.docked_port}; she will remain there until recommissioned.")
            parked_count += 1
        self.port_menu_sync_ship_selection()
        if parked_count:
            self.toast_message(f"Laid up {parked_count} selected escort{'s' if parked_count != 1 else ''} at {self.docked_port}."
                               + (f" {skipped_count} could not be parked." if skipped_count else ""), 4.0)
        else:
            self.toast_message("None of the selected escorts could be laid up here.", 3.4)

    def unpark_selected_escorts(self):
        selected_escorts = [record for record in self.port_menu_selected_ships()
                            if record["kind"] == "escort"]
        if not selected_escorts:
            self.toast_message("Select one or more laid-up escorts first.", 3.0)
            return
        recommissioned = []
        elsewhere = 0
        for record in selected_escorts:
            escort = self.fleet[record["index"]]
            parked_port = str(getattr(escort, "parked_port", "") or "")
            if not parked_port:
                continue
            if parked_port != self.docked_port:
                elsewhere += 1
                continue
            escort.parked_port = ""
            escort.heading = self.ship_heading
            escort.vx = escort.vy = 0.0
            escort.cooldown = 0.0
            recommissioned.append(escort)
            self.add_journal(f"Recommissioned {escort.name} at {self.docked_port}; she has rejoined the fleet.")
        active = self.active_fleet_entries()
        for formation_index, (_, escort) in enumerate(active):
            if escort in recommissioned:
                escort.x, escort.y = self.fleet_formation_target(formation_index, max(1, len(active)), "follow")
                escort.anchor_x, escort.anchor_y = escort.x, escort.y
        self.port_menu_sync_ship_selection()
        if recommissioned:
            message = f"Recommissioned {len(recommissioned)} selected escort{'s' if len(recommissioned) != 1 else ''} at {self.docked_port}."
            if elsewhere:
                message += f" {elsewhere} remain laid up at other ports."
            self.toast_message(message, 4.0)
        elif elsewhere:
            self.toast_message(f"Visit the port where those escorts are laid up to recommission them. ({elsewhere} elsewhere.)", 4.2)
        else:
            self.toast_message("None of the selected escorts are laid up at this port.", 3.2)

    def port_menu_sell_selected_ship(self):
        selected = self.port_menu_selected_ship()
        if selected["kind"] == "escort":
            escort = self.fleet[selected["index"]]
            base = int(SHIP_CLASSES[escort.ship_type]["cost"])
            value = max(90, int(base * 0.56 * max(0.25, escort.hull / max(1, escort.max_hull))))
            self.fleet.remove(escort)
            self.gold += value
            self.port_menu_ship_selection = -1
            self.port_menu_selected_ship_keys = {("flagship", -1)}
            self.port_menu_ship_selection_anchor = 0
            self.toast_message(f"Sold {escort.name} for {value:,} gold.", 3.4)
            self.add_journal(f"Sold escort {escort.name} at {self.docked_port} for {value} gold.")
            return
        personal_fleet = self.personal_fleet_entries()
        if not personal_fleet:
            self.toast_message("You cannot sell your only ship. Commission a replacement or add an escort first.", 3.5)
            return
        promoted_entry = next(((index, escort) for index, escort in personal_fleet
                               if escort.hull > 0 and not getattr(escort, "parked_port", "")), None)
        if promoted_entry is None:
            self.toast_message("No surviving escort can take the flagship's place.", 3.3)
            return
        promote_index, _ = promoted_entry
        promoted = self.fleet.pop(promote_index)
        old_name = self.player_ship_name
        port = self.ports_by_name[self.docked_port]
        self.ship_x, self.ship_y = self.harbour_berth_position(port, self.player_berth_slot)
        self.ship_heading = port.exit_heading
        self.ship_vx = 0.0
        self.ship_vy = 0.0
        base = int(SHIP_CLASSES[self.current_ship]["cost"])
        value = max(90, int(base * 0.56 * max(0.25, self.player_hull / max(1, self.player_max_hull))))
        self.current_ship = promoted.ship_type
        self.player_ship_name = promoted.name[:24]
        self.ship_customisation = normalise_ship_customisation(getattr(promoted, "customisation", None))
        self.upgrades = {key: int(value) for key, value in getattr(promoted, "upgrades", {}).items()
                         if key in {"cannons", "hull", "rigging", "rudder", "cargo"}}
        self.player_crew = normalise_ship_crew(self.current_ship, getattr(promoted, "crew", None))
        for key in ("cannons", "hull", "rigging", "rudder", "cargo"):
            self.upgrades[key] = max(0, int(self.upgrades.get(key, 0)))
        self.cannon_loadout = normalise_cannon_loadout(
            getattr(promoted, "cannon_loadout", None), self.current_ship,
            self.ship_customisation.get("cannon_type", "Standard Culverins"), self.upgrades["cannons"],
        )
        hull_ratio = max(0.0, min(1.0, promoted.hull / max(1, promoted.max_hull)))
        self.player_max_hull = self.player_ship_stats()["hull"]
        self.player_hull = max(1, min(self.player_max_hull, int(self.player_max_hull * hull_ratio)))
        self.cannon_held = {-1: False, 1: False}
        self.cannon_first_volley_fired = {-1: False, 1: False}
        self.cannon_battery_timers = {-1: [], 1: []}
        self.cannon_battery_rates = {-1: [], 1: []}
        self.chaser_cooldowns = {"bow": 0.0, "stern": 0.0}
        self.chaser_held = {"bow": False, "stern": False}
        self.gold += value
        self.port_menu_ship_selection = -1
        self.port_menu_selected_ship_keys = {("flagship", -1)}
        self.port_menu_ship_selection_anchor = 0
        self.toast_message(f"Sold {old_name}; {promoted.name} has taken the flagship's place. Received {value:,} gold.", 4.5)
        self.add_journal(f"Sold flagship {old_name} for {value} gold and promoted {promoted.name} to flagship.")

    def handle_port_menu_key(self, key):
        if self.conversation:
            if key == pygame.K_ESCAPE:
                self.conversation.finish()
            else:
                self.conversation.handle_key(key)
            return
        if self.ship_rename_mode:
            if key == pygame.K_ESCAPE:
                self.ship_rename_mode = False
                pygame.key.stop_text_input()
            elif key == pygame.K_BACKSPACE:
                self.ship_name_input = self.ship_name_input[:-1]
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                name = self.ship_name_input.strip()[:24]
                if name:
                    ship = self.port_menu_selected_ship()
                    if ship["kind"] == "flagship":
                        self.player_ship_name = name
                    else:
                        self.fleet[ship["index"]].name = name
                    self.used_ship_names.add(name)
                    self.add_journal(f"Renamed a vessel to {name} at {self.docked_port}.")
                    self.toast_message(f"Vessel renamed to {name}.", 3.0)
                self.ship_rename_mode = False
                pygame.key.stop_text_input()
            return
        if key == pygame.K_ESCAPE:
            self.close_port_menu()
            return
        if self.port_menu_page in {"jobs", "overview", "harbourmaster", "captain", "crew"} and key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN, pygame.K_HOME, pygame.K_END):
            detail_panel = self.port_menu_page not in PAGES_OF_PROSE
            scroll = self.port_menu_detail_scroll if detail_panel else self.port_menu_content_scroll
            maximum = self.port_menu_detail_scroll_max if detail_panel else self.port_menu_content_scroll_max
            if key == pygame.K_HOME:
                scroll = 0
            elif key == pygame.K_END:
                scroll = maximum
            else:
                direction = -1 if key == pygame.K_PAGEUP else 1
                scroll += direction * max(100, self.port_menu_detail_scroll_step() * 4)
            scroll = max(0, min(maximum, scroll))
            if detail_panel:
                self.port_menu_detail_scroll = scroll
            else:
                self.port_menu_content_scroll = scroll
            return
        if key in (pygame.K_UP, pygame.K_w):
            items = self.port_menu_current_items()
            self.port_menu_selection = (self.port_menu_selection - 1) % max(1, len(items))
            self.port_menu_detail_scroll = 0
            self.port_menu_detail_scroll_max = 0
            self.port_menu_ensure_list_visible()
        elif key in (pygame.K_DOWN, pygame.K_s):
            items = self.port_menu_current_items()
            self.port_menu_selection = (self.port_menu_selection + 1) % max(1, len(items))
            self.port_menu_detail_scroll = 0
            self.port_menu_detail_scroll_max = 0
            self.port_menu_ensure_list_visible()
        elif key in (pygame.K_LEFT, pygame.K_a):
            if self.port_menu_page == "trade":
                self.market_quantity_index = max(0, self.market_quantity_index - 1)
            else:
                pages = [key for key, _ in self.port_menu_navigation()]
                index = pages.index(self.port_menu_page)
                self.port_menu_set_page(pages[(index - 1) % len(pages)])
        elif key in (pygame.K_RIGHT, pygame.K_d, pygame.K_TAB):
            if self.port_menu_page == "trade":
                self.market_quantity_index = min(2, self.market_quantity_index + 1)
            else:
                pages = [key for key, _ in self.port_menu_navigation()]
                index = pages.index(self.port_menu_page)
                self.port_menu_set_page(pages[(index + 1) % len(pages)])
        elif key == pygame.K_SPACE and self.port_menu_page == "jobs":
            self.port_menu_activate_action("toggle_job")
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            defaults = {"overview": "depart", "trade": "buy", "jobs": "accept_jobs", "shipyard": "hire_escort",
                        "outfitter": "install", "repairs": "repair_selected", "fleet": "set_order",
                        "diplomacy": "gift", "harbourmaster": "hear_out" if self.special_jobs_here() else "talk", "captain": "journal"}
            action = defaults.get(self.port_menu_page)
            if action:
                self.port_menu_activate_action(action)
        elif key == pygame.K_x and self.port_menu_page == "outfitter":
            self.port_menu_activate_action("sell_fitting")
        elif key == pygame.K_l and self.docked_port:
            self.undock()
        elif key == pygame.K_b:
            self.port_menu_set_page("shipyard")
        elif key == pygame.K_y:
            self.port_menu_set_page("trade")
        elif key == pygame.K_q:
            self.port_menu_set_page("harbourmaster")

    def handle_port_menu_click(self, position, modifiers=0):
        if self.conversation:
            return True
        layout = self.port_menu_layout()
        nav = layout["nav"]
        if layout["header"].collidepoint(position):
            return True
        nav_y = nav.y + 55
        for group_index, (group, entries) in enumerate(self.port_menu_groups()):
            group_row = pygame.Rect(nav.x + 3, nav_y, nav.width - 10, 31)
            if group_row.collidepoint(position):
                self.port_menu_nav_group = group_index
                return True
            nav_y += 34
            if group_index == self.port_menu_nav_group:
                for page, label in entries:
                    row = pygame.Rect(nav.x + 12, nav_y, nav.width - 22, 31)
                    if row.collidepoint(position):
                        self.port_menu_set_page(page)
                        return True
                    nav_y += 34
            nav_y += 6
        fleet = layout["fleet"]
        ship_rows = self.port_menu_ship_row_rects(fleet)
        records = self.port_menu_ship_records()
        visible_ships = max(1, len(ship_rows))
        ship_start = max(0, min(self.port_menu_fleet_scroll, max(0, len(records) - visible_ships)))
        for visible_index, row in enumerate(ship_rows):
            if row.collidepoint(position):
                record_index = ship_start + visible_index
                self.port_menu_select_ship(record_index - 1, shift=bool(modifiers & pygame.KMOD_SHIFT))
                self.port_menu_drag_source_record = record_index
                self.port_menu_drag_start = tuple(position)
                self.port_menu_drag_position = tuple(position)
                self.port_menu_dragging = False
                return True
        sidebar_actions = self.port_menu_sidebar_action_rects(fleet)
        if sidebar_actions["rename"].collidepoint(position):
            selected_ship = self.port_menu_selected_ship()
            self.ship_name_input = selected_ship["name"]
            self.ship_rename_mode = True
            pygame.key.start_text_input()
            return True
        if sidebar_actions["refit"].collidepoint(position):
            self.port_menu_set_page("outfitter")
            return True
        if sidebar_actions["flagship"].collidepoint(position):
            self.port_menu_set_selected_as_flagship()
            return True
        if sidebar_actions["sell"].collidepoint(position):
            self.port_menu_sell_selected_ship()
            return True
        if fleet.collidepoint(position):
            return True
        for category, category_rect in self.port_menu_category_rects(layout):
            if category_rect.collidepoint(position):
                self.port_menu_set_category(category)
                return True
        list_rect = layout["list"]
        items = self.port_menu_current_items()
        rows = self.port_menu_item_row_rects(list_rect, len(items))
        visible_rows = max(1, len(rows))
        list_start = max(0, min(self.port_menu_list_scroll, max(0, len(items) - visible_rows)))
        for visible_index, row in enumerate(rows):
            if row.collidepoint(position):
                index = list_start + visible_index
                self.port_menu_selection = index
                self.port_menu_detail_scroll = 0
                self.port_menu_detail_scroll_max = 0
                if self.port_menu_page == "jobs":
                    self.toggle_day_job_selection(index)
                return True
        for action, rect in layout["actions"].items():
            if rect.collidepoint(position):
                self.port_menu_activate_action(action)
                return True
        return True

    def port_menu_ensure_list_visible(self):
        items = self.port_menu_current_items()
        list_rect = self.port_menu_layout()["list"]
        visible = max(1, (list_rect.height - 8) // self.port_menu_row_height(list_rect, len(items)))
        if self.port_menu_selection < self.port_menu_list_scroll:
            self.port_menu_list_scroll = self.port_menu_selection
        elif self.port_menu_selection >= self.port_menu_list_scroll + visible:
            self.port_menu_list_scroll = self.port_menu_selection - visible + 1
        self.port_menu_list_scroll = max(0, min(self.port_menu_list_scroll, max(0, len(items) - visible)))

    def handle_port_menu_scroll(self, direction, position=None):
        layout = self.port_menu_layout()
        if position and self.port_menu_page not in PAGES_OF_PROSE and layout["detail"].collidepoint(position):
            self.port_menu_detail_scroll = max(0, min(self.port_menu_detail_scroll_max, self.port_menu_detail_scroll + direction * self.port_menu_detail_scroll_step()))
            return
        if position and self.port_menu_page in PAGES_OF_PROSE and layout["content"].collidepoint(position):
            self.port_menu_content_scroll = max(
                0, min(self.port_menu_content_scroll_max,
                       self.port_menu_content_scroll + direction * self.port_menu_detail_scroll_step())
            )
            return
        if position and layout["fleet"].collidepoint(position):
            visible = max(1, len(self.port_menu_ship_row_rects(layout["fleet"])))
            records = self.port_menu_ship_records()
            self.port_menu_fleet_scroll = max(0, min(max(0, len(records) - visible), self.port_menu_fleet_scroll + direction))
            return
        items = self.port_menu_current_items()
        self.port_menu_selection = max(0, min(max(0, len(items) - 1), self.port_menu_selection + direction))
        self.port_menu_detail_scroll = 0
        self.port_menu_detail_scroll_max = 0
        self.port_menu_ensure_list_visible()

    def port_menu_is_illustrated(self):
        return self.port_menu_page in {"shipyard", "outfitter"}

    def port_menu_row_height(self, rect, count):
        if self.port_menu_is_illustrated():
            return self.tiny_font.get_linesize() * 2 + self.map_font.get_linesize() - 6
        return max(36, min(54, (rect.height - 8) // max(1, min(count, 12))))

    def port_menu_item_row_rects(self, rect, count):
        row_h = self.port_menu_row_height(rect, count)
        visible = max(1, (rect.height - 8) // row_h)
        start = max(0, min(self.port_menu_list_scroll, max(0, count - visible)))
        return [pygame.Rect(rect.x + 4, rect.y + 4 + index * row_h, rect.width - 8, row_h - 4)
                for index in range(min(visible, count - start))]

    def port_menu_ship_row_rects(self, rect):
        row_h = 92
        visible = max(1, (rect.height - 196) // row_h)
        records = self.port_menu_ship_records()
        start = max(0, min(self.port_menu_fleet_scroll, max(0, len(records) - visible)))
        return [pygame.Rect(rect.x + 12, rect.y + 56 + index * row_h, rect.width - 24, row_h - 6)
                for index in range(min(visible, len(records) - start))]

    def port_menu_sidebar_action_rects(self, rect):
        gap = 7
        button_width = (rect.width - 24 - gap) // 2
        top = rect.bottom - 86
        bottom = rect.bottom - 47
        rename = pygame.Rect(rect.x + 12, top, button_width, 31)
        refit = pygame.Rect(rename.right + gap, top, button_width, 31)
        flagship = pygame.Rect(rect.x + 12, bottom, button_width, 31)
        sell = pygame.Rect(flagship.right + gap, bottom, button_width, 31)
        return {"rename": rename, "refit": refit, "flagship": flagship, "sell": sell}
