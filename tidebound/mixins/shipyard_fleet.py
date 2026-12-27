from ..common import *


class ShipyardFleetMixin:
    def personal_fleet_entries(self):
        return [(index, ship) for index, ship in enumerate(self.fleet)
                if not getattr(ship, "mission_support_for", "")]

    def active_fleet_entries(self):
        return [(index, ship) for index, ship in enumerate(self.fleet)
                if not getattr(ship, "parked_port", "")]

    def player_ship_stats(self):
        stats = dict(SHIP_CLASSES[self.current_ship])
        fitting_effects = ship_customisation_effects(getattr(self, "ship_customisation", None))
        stats["hull"] = int(round(stats["hull"] * fitting_effects["hull"] * ship_hull_quality(getattr(self, "ship_quality", None)))) + self.upgrades["hull"] * 25
        stats["speed"] *= fitting_effects["speed"]
        stats["turn"] *= fitting_effects["turn"]
        stats["cargo"] *= fitting_effects["cargo"]
        stats["sail_force"] = fitting_effects["sail_force"] * stats.get("base_sail_force", 1.0)
        minimum_crew, maximum_crew = ship_crew_limits(self.current_ship)
        crew = normalise_ship_crew(self.current_ship, getattr(self, "player_crew", minimum_crew))
        self.player_crew = crew
        stats["crew"] = crew
        stats["min_crew"] = minimum_crew
        stats["max_crew"] = maximum_crew
        stats["rowers"] = ship_rower_count(self.current_ship, crew)
        morale = max(0.0, min(100.0, float(getattr(self, "player_crew_morale", 65.0))))
        loyalty = max(0.0, min(100.0, float(getattr(self, "player_crew_loyalty", 65.0))))
        effectiveness = 0.88 + 0.0012 * morale + 0.0004 * loyalty
        crew_efficiency = self.vessel_crew_efficiency(self, "movement")
        stats["speed"] *= effectiveness * crew_efficiency
        stats["turn"] *= effectiveness * crew_efficiency
        stats["sail_force"] *= crew_efficiency
        base_rowers = max(1, int(stats.get("minimum_rowers", 1)))
        stats["oar_power"] *= math.sqrt(max(0.0, stats["rowers"]) / base_rowers) * effectiveness * crew_efficiency
        self.player_max_hull = stats["hull"]
        return stats

    def install_cannon_pair(self, ship_record, cannon_type, cost):
        if cannon_type not in CANNON_TYPES:
            return
        if ship_record["kind"] == "flagship":
            upgrades = self.upgrades
            customisation = normalise_ship_customisation(self.ship_customisation)
            loadout = normalise_cannon_loadout(self.cannon_loadout, self.current_ship,
                                               customisation["cannon_type"], upgrades.get("cannons", 0))
            ship_type = self.current_ship
        else:
            escort = self.fleet[ship_record["index"]]
            upgrades = getattr(escort, "upgrades", {}) or {}
            customisation = normalise_ship_customisation(getattr(escort, "customisation", None))
            loadout = normalise_cannon_loadout(getattr(escort, "cannon_loadout", None), escort.ship_type,
                                               customisation["cannon_type"], upgrades.get("cannons", 0))
            ship_type = escort.ship_type
        source_type = cannon_replacement_type(loadout, cannon_type)
        if source_type is None:
            self.toast_message(f"The {ship_record['name']} already carries as many {cannon_type} as its battery can hold.", 3.0)
            return
        cost = int(cost)
        if self.gold < cost:
            self.toast_message(f"One pair of {cannon_type} costs {format_gold(cost)} gold. You have {format_gold(self.gold)}.", 3.3)
            return
        loadout[source_type] -= 1
        if loadout[source_type] <= 0:
            del loadout[source_type]
        loadout[cannon_type] = loadout.get(cannon_type, 0) + 1
        fitted = normalise_cannon_loadout(loadout, ship_type, customisation["cannon_type"], upgrades.get("cannons", 0))
        if ship_outfit_usage(ship_type, upgrades, customisation, fitted) > ship_outfit_capacity(ship_type) + 0.0001:
            self.toast_message(f"There is not enough outfit space aboard {ship_record['name']} for that cannon pair.", 3.4)
            return
        self.gold -= cost
        if ship_record["kind"] == "flagship":
            self.cannon_loadout = fitted
            self.cannon_battery_timers = {-1: [], 1: []}
            self.cannon_battery_rates = {-1: [], 1: []}
            self.cannon_first_volley_fired = {-1: False, 1: False}
        else:
            escort.cannon_loadout = fitted
            escort.cooldown = 0.0
        self.ship_surface_cache = {}
        if hasattr(self, "port_menu_thumbnail_cache"):
            self.port_menu_thumbnail_cache.clear()
        battery = ", ".join(f"{name} × {count}" for name, count in fitted.items())
        self.add_journal(f"Refitted one pair of {cannon_type} aboard {ship_record['name']} at {self.docked_port} for {cost:,} gold.")
        self.toast_message(f"Fitted a pair of {cannon_type} aboard {ship_record['name']}. Battery: {battery}.", 4.0)

    def install_ship_customisation(self, ship_record, category, option):
        catalogues = {key: options for key, _, options in CUSTOMISATION_CATEGORIES}
        if category not in catalogues or option not in catalogues[category]:
            return
        if not ship_fitting_available(ship_record["type"], category, option):
            self.toast_message(f"{option} is too heavy or complex for a {ship_record['type']}.", 3.0)
            return
        if ship_record["kind"] == "flagship":
            customisation = self.ship_customisation
            old_max = self.player_ship_stats()["hull"]
            old_ratio = self.player_hull / max(1, old_max)
        else:
            escort = self.fleet[ship_record["index"]]
            customisation = normalise_ship_customisation(getattr(escort, "customisation", None))
            old_max = escort.max_hull
            old_ratio = escort.hull / max(1, old_max)
        if customisation.get(category) == option:
            self.toast_message("That fitting is already installed aboard this vessel.", 2.6)
            return
        candidate = dict(customisation)
        candidate[category] = option
        if ship_record["kind"] == "flagship":
            upgrades = self.upgrades
            loadout = (default_cannon_loadout(self.current_ship, option, upgrades.get("cannons", 0))
                       if category == "cannon_type" else self.cannon_loadout)
        else:
            upgrades = getattr(escort, "upgrades", {}) or {}
            loadout = (default_cannon_loadout(escort.ship_type, option, upgrades.get("cannons", 0))
                       if category == "cannon_type" else getattr(escort, "cannon_loadout", {}))
        if ship_outfit_usage(ship_record["type"], upgrades, candidate, loadout) > ship_outfit_capacity(ship_record["type"]) + 0.0001:
            self.toast_message(f"There is not enough outfit space aboard {ship_record['name']} for {option}.", 3.4)
            return
        cost = ship_customisation_price(category, option)
        if self.gold < cost:
            self.toast_message(f"The {option} fitting costs {format_gold(cost)} gold. You have {format_gold(self.gold)}.", 3.2)
            return
        self.gold -= cost
        customisation[category] = option
        if ship_record["kind"] == "flagship":
            self.ship_customisation = normalise_ship_customisation(customisation)
            if category == "cannon_type":
                self.cannon_loadout = default_cannon_loadout(self.current_ship, option, self.upgrades.get("cannons", 0))
            new_max = self.player_ship_stats()["hull"]
            self.player_hull = max(1, min(new_max, int(round(new_max * old_ratio))))
        else:
            escort.customisation = normalise_ship_customisation(customisation)
            if category == "cannon_type":
                escort.cannon_loadout = default_cannon_loadout(escort.ship_type, option, (getattr(escort, "upgrades", {}) or {}).get("cannons", 0))
            effects = ship_customisation_effects(escort.customisation)
            base_hull = SHIP_CLASSES[escort.ship_type]["hull"] * ship_hull_quality(getattr(escort, "quality", None))
            hull_upgrade = int((getattr(escort, "upgrades", {}) or {}).get("hull", 0)) * ESCORT_HULL_UPGRADE_AMOUNT
            escort.max_hull = max(1, int(round(base_hull * effects["hull"])) + hull_upgrade)
            escort.hull = max(1, min(escort.max_hull, int(round(escort.max_hull * old_ratio))))
        self.ship_surface_cache = {}
        if hasattr(self, "port_menu_thumbnail_cache"):
            self.port_menu_thumbnail_cache.clear()
        self.cannon_battery_timers = {-1: [], 1: []}
        self.cannon_battery_rates = {-1: [], 1: []}
        self.cannon_first_volley_fired = {-1: False, 1: False}
        self.chaser_cooldowns = {"bow": 0.0, "stern": 0.0}
        self.chaser_held = {"bow": False, "stern": False}
        self.add_journal(f"Installed {option} on {ship_record['name']} at {self.docked_port} for {cost:,} gold.")
        self.toast_message(f"{option} fitted to {ship_record['name']} for {cost:,} gold.", 3.3)

    def open_shipyard(self):
        if not self.docked_port:
            self.toast_message("The shipwright works in port. Come alongside first.", 3.0)
            return
        if hasattr(self, "open_port_menu"):
            self.open_port_menu("shipyard")
            return
        self.shipyard_open = True
        self.shipyard_tab = 0
        self.shipyard_selection = 0
        self.ship_rename_mode = False
        self.toast_message(f"The shipwright at {self.docked_port} is ready to do business.", 2.5)

    def shipyard_items(self):
        items = []
        if self.shipyard_tab == 0:
            available = set(self.port_shipyard_stock()) if self.docked_port and hasattr(self, "port_shipyard_stock") else set(SHIP_CLASSES)
            for ship_name, stats in SHIP_CLASSES.items():
                if ship_name not in available:
                    continue
                cost = max(240, int(stats["cost"] * 0.62))
                outfit_capacity = float(stats["outfit_capacity"])
                standard_space = float(stats["standard_outfit_space"])
                weekly_cost = int(round(float(stats.get("costs", 0.0))))
                items.append({
                    "label": f"Buy a {ship_name} escort  —  {cost:,} gold",
                    "detail": f"{stats['description']} Hull {stats['hull']}, crew {stats['min_crew']:,}–{stats['max_crew']:,}, {stats['guns'] * 2} fitted cannons / {stats['max_cannons']} maximum, top way {int(stats['speed'])} kn. Outfit capacity: {outfit_capacity:.1f}; standard fit uses {standard_space:.1f}, leaving {outfit_capacity - standard_space:.1f} for refits. Weekly ship running cost: {weekly_cost:+,} gold.",
                    "action": "hire", "key": ship_name, "cost": cost,
                })
        elif self.shipyard_tab == 1:
            stats = SHIP_CLASSES[self.current_ship]
            for key in stats["outfitting"]:
                definition = outfit_upgrade(key)
                if not definition:
                    continue
                title = definition["name"]
                detail = definition["detail"]
                level = self.upgrades.get(key, 0)
                space = outfit_upgrade_space(key)
                remaining = ship_outfit_space_remaining(self.current_ship, self.upgrades, self.ship_customisation, self.cannon_loadout)
                available_count = ship_outfit_max_additional_upgrade_count(
                    self.current_ship, self.upgrades, self.ship_customisation, self.cannon_loadout, key
                )
                cost = self.upgrade_cost(key)
                action = "upgrade" if available_count > 0 else "none"
                label = f"Fit {title}  —  {cost:,} gold" if action == "upgrade" else f"{title}  —  insufficient outfit space"
                items.append({"label": label, "detail": f"{detail} Installed: {level}; outfit space per fitting: {space:.1f}; {available_count} more fit; {remaining:.1f} total space remains.", "action": action, "key": key})
        elif self.shipyard_tab == 2:
            order_info = [
                ("fight", "Fight (F)", "Hunt nearby pirate ships and attack with your broadsides."),
                ("hold_fire", "Hold fire (H)", "Keep station in formation, but never fire or pursue enemies."),
                ("gather", "Gather around flagship (G)", "Regroup in a close protective formation around your ship."),
                ("follow", "Follow in formation (V)", "Sail in a wider formation and defend the fleet when threatened."),
            ]
            for order, label, detail in order_info:
                active = "  [ACTIVE]" if self.fleet_order == order else ""
                items.append({
                    "label": f"Order fleet: {label}{active}",
                    "detail": detail,
                    "action": "set_order", "key": order,
                })
        elif self.shipyard_tab == 3:
            for escort_index, escort in self.personal_fleet_entries():
                levels = dict(getattr(escort, "upgrades", {}) or {})
                for upgrade_name in ("hull", "cannons", "rigging", "rudder", "cargo"):
                    levels[upgrade_name] = max(0, int(levels.get(upgrade_name, 0)))
                escort.upgrades = levels
                for upgrade_key in SHIP_CLASSES[escort.ship_type]["outfitting"]:
                    definition = outfit_upgrade(upgrade_key)
                    if not definition:
                        continue
                    title = definition["name"]
                    detail = definition["detail"]
                    level = int(levels.get(upgrade_key, 0))
                    cost = outfit_upgrade_cost(upgrade_key, level)
                    space = outfit_upgrade_space(upgrade_key)
                    remaining = ship_outfit_space_remaining(escort.ship_type, levels, escort.customisation, escort.cannon_loadout)
                    available_count = ship_outfit_max_additional_upgrade_count(
                        escort.ship_type, levels, escort.customisation, escort.cannon_loadout, upgrade_key
                    )
                    action = "upgrade_escort" if available_count > 0 else "none"
                    label = (f"{escort.name}: fit {title} — {cost:,} gold" if action == "upgrade_escort"
                             else f"{escort.name}: {title} — insufficient outfit space")
                    items.append({"label": label, "detail": f"{detail} Installed: {level}; space per fitting: {space:.1f}; {available_count} more fit; {remaining:.1f} total space remains.",
                                  "action": action, "key": f"{escort_index}:{upgrade_key}", "cost": cost})
            if not self.personal_fleet_entries():
                items.append({"label": "No personal escorts in your fleet", "detail": "Hire ships on the Fleet page before fitting them. Allied mission vessels cannot be refitted.", "action": "none", "key": ""})
        elif self.shipyard_tab == 4:
            flagship_missing = max(0, self.player_max_hull - self.player_hull)
            flagship_cost = flagship_missing * 2
            items.append({
                "label": f"Repair flagship  —  {flagship_cost} gold",
                "detail": f"Restore your flagship to full hull. Current condition: {self.player_hull:.0f}/{self.player_max_hull:.0f}.",
                "action": "repair_flagship", "key": "",
            })
            fleet_missing = sum(max(0, escort.max_hull - escort.hull) for _, escort in self.personal_fleet_entries())
            fleet_cost = fleet_missing * 2
            items.append({
                "label": f"Repair all escorts  —  {fleet_cost} gold",
                "detail": f"Restore all surviving fleet ships. Combined missing hull: {fleet_missing:.0f}.",
                "action": "repair_fleet", "key": "",
            })
        else:
            items.append({
                "label": f"Rename flagship: {self.player_ship_name}",
                "detail": "Give your vessel a name worthy of the legend. Select this and type a new name.",
                "action": "rename", "key": "",
            })
            livery_name = SHIP_LIVERIES[self.player_livery][0]
            items.append({
                "label": f"Change paint and sails: {livery_name}",
                "detail": "Cycle through five hull, trim, and sail colour schemes.",
                "action": "livery", "key": "",
            })
        return items

    def upgrade_cost(self, key):
        return outfit_upgrade_cost(key, self.upgrades.get(key, 0))

    def execute_shipyard_selection(self):
        items = self.shipyard_items()
        if not items:
            return
        self.execute_shipyard_item(items[self.shipyard_selection % len(items)])

    def execute_shipyard_item(self, item):
        action = item["action"]
        key = item.get("key", "")
        if action == "hire":
            if not self.docked_port or not self.port_service_available("shipyard"):
                self.toast_message("This harbour has no operating shipyard.", 3.2)
                return
            if key not in self.port_shipyard_stock():
                self.toast_message(f"The shipwrights at {self.docked_port} do not stock a {key}.", 3.2)
                return
        elif action in {"repair_flagship", "repair_fleet"}:
            if not self.docked_port or not self.port_service_available("repairs"):
                self.toast_message("This harbour has no repair yard.", 3.2)
                return
        elif action in {"upgrade", "upgrade_escort"}:
            if not self.docked_port or not self.port_service_available("outfitter"):
                self.toast_message("This harbour has no outfitter.", 3.2)
                return
        if action == "upgrade":
            cost = self.upgrade_cost(key)
            space = outfit_upgrade_space(key)
            remaining = ship_outfit_space_remaining(self.current_ship, self.upgrades, self.ship_customisation, self.cannon_loadout)
            available_count = ship_outfit_max_additional_upgrade_count(
                self.current_ship, self.upgrades, self.ship_customisation, self.cannon_loadout, key, requested=1
            )
            if (key not in self.upgrades or key not in OUTFIT_UPGRADES
                    or key not in SHIP_CLASSES[self.current_ship]["outfitting"] or available_count < 1):
                self.toast_message(f"There is not enough outfit space for another {key} fitting. {remaining:.1f} space remains; {space:.1f} is required.", 3.4)
            elif self.gold < cost:
                self.toast_message(f"The refit costs {format_gold(cost)} gold. You have {format_gold(self.gold)}.", 3.0)
            else:
                self.gold -= cost
                old_max = self.player_max_hull
                self.upgrades[key] += 1
                stats = self.player_ship_stats()
                if key == "hull":
                    self.player_hull += stats["hull"] - old_max
                if key == "cannons":
                    self.cannon_loadout = normalise_cannon_loadout(self.cannon_loadout, self.current_ship, self.ship_customisation["cannon_type"], self.upgrades["cannons"])
                    self.cannon_battery_timers = {-1: [], 1: []}
                    self.cannon_battery_rates = {-1: [], 1: []}
                    self.cannon_first_volley_fired = {-1: False, 1: False}
                self.toast_message(f"Refit complete: {key.title()} level {self.upgrades[key]} ({space:.1f} outfit space).", 3.0)
                self.add_journal(f"Installed level {self.upgrades[key]} {key} refit at {self.docked_port}.")
        elif action == "hire":
            cost = item["cost"]
            if self.gold < cost:
                self.toast_message(f"Hiring this escort costs {format_gold(cost)} gold. You have {format_gold(self.gold)}.", 3.0)
                return
            stats = SHIP_CLASSES[key]
            self.gold -= cost
            self.fleet_serial += 1
            name = generate_ship_name(self.rng, self.used_ship_names)
            active_entries = self.active_fleet_entries()
            new_fleet_count = len(active_entries) + 1
            for index, (_, existing) in enumerate(active_entries):
                existing_x, existing_y = self.fleet_formation_target(index, new_fleet_count, "follow")
                existing.x = existing_x
                existing.y = existing_y
                existing.vx = 0.0
                existing.vy = 0.0
            spawn_x, spawn_y = self.fleet_formation_target(new_fleet_count - 1, new_fleet_count, "follow")
            quality = roll_ship_quality(self.rng)
            fitted_hull = max(1, int(round(stats["hull"] * ship_hull_quality(quality))))
            escort = FleetShip(name, key, spawn_x, spawn_y, self.ship_heading, fitted_hull, fitted_hull, quality=quality)
            escort.customisation["cannon_type"] = roll_npc_cannon_type(self.rng, key, "merchant")
            escort.cannon_loadout = default_cannon_loadout(key, escort.customisation["cannon_type"], escort.upgrades.get("cannons", 0))
            escort.anchor_x = escort.x
            escort.anchor_y = escort.y
            self.fleet.append(escort)
            self.add_journal(f"Hired {name}, a {key}, into your personal fleet.")
            self.toast_message(f"{name}, your new {key} escort, joins the fleet.", 4.0)
        elif action == "upgrade_escort":
            try:
                escort_index_text, upgrade_key = key.split(":", 1)
                escort_index = int(escort_index_text)
                escort = self.fleet[escort_index]
            except (ValueError, IndexError):
                self.toast_message("That escort is no longer in the fleet.", 3.0)
                return
            levels = dict(getattr(escort, "upgrades", {}) or {})
            for upgrade_name in ("hull", "cannons", "rigging", "rudder", "cargo"):
                levels[upgrade_name] = max(0, int(levels.get(upgrade_name, 0)))
            escort.upgrades = levels
            level = int(levels.get(upgrade_key, 0))
            cost = item.get("cost", 999999)
            space = outfit_upgrade_space(upgrade_key)
            remaining = ship_outfit_space_remaining(escort.ship_type, levels, escort.customisation, escort.cannon_loadout)
            available_count = ship_outfit_max_additional_upgrade_count(
                escort.ship_type, levels, escort.customisation, escort.cannon_loadout, upgrade_key, requested=1
            )
            if (upgrade_key not in OUTFIT_UPGRADES
                    or upgrade_key not in SHIP_CLASSES[escort.ship_type]["outfitting"]
                    or available_count < 1):
                self.toast_message(f"{escort.name} has insufficient outfit space. {remaining:.1f} remains; {space:.1f} is required.", 3.4)
            elif self.gold < cost:
                self.toast_message(f"The escort refit costs {format_gold(cost)} gold. You have {format_gold(self.gold)}.", 3.2)
            else:
                self.gold -= cost
                levels[upgrade_key] = level + 1
                if upgrade_key == "hull":
                    escort.max_hull += ESCORT_HULL_UPGRADE_AMOUNT
                    escort.hull = min(escort.max_hull, escort.hull + ESCORT_HULL_UPGRADE_AMOUNT)
                elif upgrade_key == "cannons":
                    escort.cannon_loadout = normalise_cannon_loadout(
                        escort.cannon_loadout, escort.ship_type,
                        normalise_ship_customisation(escort.customisation)["cannon_type"],
                        levels["cannons"],
                    )
                self.add_journal(f"Installed level {level + 1} {upgrade_key} refit aboard {escort.name} at {self.docked_port}.")
                self.toast_message(f"{escort.name}: {upgrade_key.title()} upgraded to level {level + 1}.", 3.5)
        elif action == "sell_escort":
            try:
                escort = self.fleet[int(key)]
            except (ValueError, IndexError):
                self.toast_message("That escort is no longer in the fleet.", 3.0)
                return
            base = int(SHIP_CLASSES[escort.ship_type]["cost"])
            value = max(90, int(base * 0.56 * max(0.25, escort.hull / max(1, escort.max_hull))))
            self.fleet.remove(escort)
            self.gold += value
            self.add_journal(f"Sold escort {escort.name} at {self.docked_port} for {value} gold.")
            self.toast_message(f"Sold {escort.name} for {value:,} gold.", 3.4)
        elif action == "set_order":
            self.set_fleet_order(key)
        elif action == "repair_flagship":
            missing = max(0, self.player_max_hull - self.player_hull)
            cost = missing * 2
            if missing == 0:
                self.toast_message("Your flagship is already shipshape.", 2.5)
            elif self.gold >= cost:
                self.gold -= cost
                self.player_hull = self.player_max_hull
                self.player_disabled = False
                self.player_disabled_heading = None
                self.toast_message(f"Flagship repaired. {cost} gold paid.", 3.0)
            else:
                self.toast_message(f"Repairs cost {format_gold(cost)} gold. You have {format_gold(self.gold)}.", 3.0)
        elif action == "repair_fleet":
            personal_fleet = [escort for _, escort in self.personal_fleet_entries()]
            missing = sum(max(0, escort.max_hull - escort.hull) for escort in personal_fleet)
            cost = missing * 2
            if missing == 0:
                self.toast_message("Your escorts are already shipshape.", 2.5)
            elif self.gold >= cost:
                self.gold -= cost
                for escort in personal_fleet:
                    escort.hull = escort.max_hull
                    escort.disabled = False
                    escort.disabled_heading = None
                self.toast_message(f"Fleet repaired. {cost} gold paid.", 3.0)
            else:
                self.toast_message(f"Fleet repairs cost {format_gold(cost)} gold. You have {format_gold(self.gold)}.", 3.0)
        elif action == "rename":
            self.ship_name_input = self.player_ship_name
            self.ship_rename_mode = True
            pygame.key.start_text_input()
        elif action == "livery":
            self.player_livery = (self.player_livery + 1) % len(SHIP_LIVERIES)
            self.toast_message(f"New livery: {SHIP_LIVERIES[self.player_livery][0]}.", 2.5)
        self.shipyard_selection = min(self.shipyard_selection, max(0, len(self.shipyard_items()) - 1))

    def set_fleet_order(self, order):
        order_names = {
            "fight": "Fight: hunt and attack nearby pirates",
            "hold_fire": "Hold fire: maintain formation without shooting",
            "gather": "Gather: close formation around your flagship",
            "follow": "Follow: sail in formation and defend when threatened",
        }
        if order not in order_names:
            return
        self.fleet_order = order
        self.fleet_focus_target = None
        for _, escort in self.personal_fleet_entries():
            escort.fleet_order = ""
            escort.anchor_x = escort.x
            escort.anchor_y = escort.y
        if self.personal_fleet_entries():
            self.toast_message(f"Fleet orders: {order_names[order]}.", 3.2)
        else:
            self.toast_message(f"Orders set: {order_names[order]}. They will apply when you hire escorts.", 3.2)


    def selected_personal_escort(self):
        selected = getattr(self, "selected_vessel", None)
        for _, escort in self.personal_fleet_entries():
            if escort is selected:
                return escort
        return None

    def escort_order(self, escort):
        order = str(getattr(escort, "fleet_order", "") or "")
        return order if order in {"fight", "hold_fire", "gather", "follow"} else self.fleet_order

    def set_selected_escort_order(self, order):
        if order not in {"fight", "hold_fire", "gather", "follow"}:
            return False
        escort = self.selected_personal_escort()
        if escort is None:
            return False
        escort.fleet_order = order
        escort.anchor_x = escort.x
        escort.anchor_y = escort.y
        labels = {"fight": "Fight", "hold_fire": "Hold fire", "gather": "Gather", "follow": "Follow"}
        self.toast_message(f"{escort.name}: {labels[order]} orders issued.", 3.0)
        return True

    def active_fleet_focus_target(self):
        target = getattr(self, "fleet_focus_target", None)
        if target is None:
            return None
        present = any(target is vessel for vessel in self.pirates) or any(
            target is vessel for vessel in self.traffic_ships
        )
        if not present or getattr(target, "hull", 0) <= 0 or getattr(target, "sinking", False):
            self.fleet_focus_target = None
            return None
        return target

    def set_selected_or_fleet_order(self, order):
        if order == "fight":
            selected = self.selected_vessel_is_available()
            if (selected is not None and selected is not self
                    and not any(member is selected for member in self.fleet)
                    and (any(member is selected for member in self.pirates)
                         or any(member is selected for member in self.traffic_ships))):
                self.fleet_focus_target = selected
                self.fleet_order = "fight"
                for _, escort in self.personal_fleet_entries():
                    escort.fleet_order = "fight"
                    escort.anchor_x = escort.x
                    escort.anchor_y = escort.y
                self.toast_message(
                    f"Fleet focus: {selected.name}. Your personal escorts will attack this ship.", 3.4
                )
                return
        if not self.set_selected_escort_order(order):
            self.set_fleet_order(order)

    def fleet_formation_target(self, index, count, order):
        heading = math.radians(self.ship_heading)
        forward = (math.cos(heading), math.sin(heading))
        side = (-forward[1], forward[0])
        if order == "gather":
            remaining = index
            ring = 1
            while remaining >= 6 * ring:
                remaining -= 6 * ring
                ring += 1
            capacity = 6 * ring
            angle = heading + (remaining / capacity) * math.tau
            radius = 140.0 + (ring - 1) * 125.0
            return self.ship_x + math.cos(angle) * radius, self.ship_y + math.sin(angle) * radius
        columns = 4
        row = index // columns
        row_start = row * columns
        row_count = min(columns, count - row_start)
        column = index - row_start
        lateral = (column - (row_count - 1) / 2.0) * 132.0
        trailing = 170.0 + row * 136.0
        direction = 1.0 if self.docked_port else -1.0
        target_x = self.ship_x + forward[0] * trailing * direction + side[0] * lateral
        target_y = self.ship_y + forward[1] * trailing * direction + side[1] * lateral
        return target_x, target_y

    def steer_escort_toward(self, escort, target_x, target_y, dt, turn_rate=54.0, thrust=58.0):
        fitting_effects = ship_customisation_effects(getattr(escort, "customisation", None))
        ship_stats = SHIP_CLASSES.get(escort.ship_type, SHIP_CLASSES["Sloop"])
        speed = math.hypot(escort.vx, escort.vy)
        turn_rate = (7.0 + min(speed, 170.0) * 0.19) * float(ship_stats.get("turn", 1.0))
        turn_rate *= fitting_effects["turn"]
        quality = normalise_ship_quality(getattr(escort, "quality", None))
        turn_rate *= 0.96 + quality["crew"] * 0.04
        crew_efficiency = self.vessel_crew_efficiency(escort, "movement")
        turn_rate *= crew_efficiency
        turn_rate *= self.weather_turn_factor()
        thrust *= fitting_effects["sail_force"] * (0.97 + quality["maintenance"] * 0.03) * crew_efficiency
        dx = target_x - escort.x
        dy = target_y - escort.y
        distance = math.hypot(dx, dy)
        if distance > 34.0:
            desired = self.navigation_heading_for_vessel(
                escort, target_x, target_y, dt,
                clearance=SHIP_COLLISION_RADII.get(escort.ship_type, 21.0) + 76.0,
                horizon=2050.0, repath_interval=1.35,
            )
            desired += self.vessel_crew_steering_error(escort)
            difference = angle_difference(desired, escort.heading)
            escort.heading = (escort.heading + clamp(difference, -turn_rate * dt, turn_rate * dt)) % 360.0
            angle = math.radians(escort.heading)
            acceleration = min(thrust, distance * 0.16)
            escort.vx += math.cos(angle) * acceleration * dt
            escort.vy += math.sin(angle) * acceleration * dt

    def aim_and_fire_fleet_broadside(self, escort, target, dt):
        customisation = normalise_ship_customisation(getattr(escort, "customisation", None))
        mount_mode = CANNON_MOUNTS[customisation["cannon_mount"]]["mode"]
        bearing = math.degrees(math.atan2(target.y - escort.y, target.x - escort.x))
        if mount_mode == "chasers":
            desired_heading = bearing % 360.0
        else:
            heading_options = ((bearing - 90.0) % 360.0, (bearing + 90.0) % 360.0)
            desired_heading = min(heading_options, key=lambda value: abs(angle_difference(value, escort.heading)))
        difference = angle_difference(desired_heading, escort.heading)
        rudder_level = (getattr(escort, "upgrades", {}) or {}).get("rudder", 0)
        ship_stats = SHIP_CLASSES.get(escort.ship_type, SHIP_CLASSES["Sloop"])
        speed = math.hypot(escort.vx, escort.vy)
        aim_turn_rate = (7.0 + min(speed, 170.0) * 0.19) * float(ship_stats.get("turn", 1.0))
        aim_turn_rate *= ship_customisation_effects(getattr(escort, "customisation", None))["turn"]
        aim_turn_rate *= 1.0 + rudder_level * ESCORT_RUDDER_TURN_PER_LEVEL
        aim_turn_rate *= 0.96 + normalise_ship_quality(getattr(escort, "quality", None))["crew"] * 0.04
        aim_turn_rate *= self.weather_turn_factor()
        escort.heading = (escort.heading + clamp(difference, -aim_turn_rate * dt, aim_turn_rate * dt)) % 360.0
        if abs(difference) < 24.0 and escort.cooldown <= 0:
            self.fire_fleet_broadside(escort, target)

    def update_fleet(self, dt):
        if self.docked_port or self.conversation or self.shipyard_open:
            return
        nearby_pirates = [pirate for pirate in self.pirates if not pirate.dead and pirate.hull > 0 and not self.ship_is_disabled(pirate) and not pirate.sinking and not pirate.retreating]
        active_entries = self.active_fleet_entries()
        fleet_count = len(active_entries)
        fleet_focus_target = self.active_fleet_focus_target()
        target_load = {}
        assisted_escorts = set()
        for formation_index, (index, escort) in enumerate(active_entries):
            if escort.hull <= 0 or self.ship_is_disabled(escort):
                continue
            escort.cooldown = max(0.0, escort.cooldown - dt)
            if self.ship_is_disabled(self):
                if formation_index == 0:
                    angle = math.radians(self.ship_heading + 90.0)
                    recovery_x = self.ship_x + math.cos(angle) * 78.0
                    recovery_y = self.ship_y + math.sin(angle) * 78.0
                    distance_to_player = math.hypot(recovery_x - escort.x, recovery_y - escort.y)
                    if distance_to_player <= 92.0 and math.hypot(escort.vx, escort.vy) <= 28.0:
                        self.player_hull = min(self.player_max_hull, max(1.0, math.ceil(self.player_max_hull * 0.20)))
                        self.player_disabled = False
                        self.player_disabled_heading = None
                        self.toast_message(f"{escort.name} has come alongside and restored your ship's manoeuvrability. Full repairs are still needed in port.", 5.0)
                    else:
                        self.steer_escort_toward(escort, recovery_x, recovery_y, dt, 52.0, 42.0)
                continue
            disabled_friends = [
                vessel for _, vessel in active_entries
                if vessel is not escort and id(vessel) not in assisted_escorts
                and vessel.hull > 0 and not getattr(vessel, "sinking", False)
                and self.ship_is_disabled(vessel)
            ]
            if disabled_friends:
                disabled_friend = min(disabled_friends, key=lambda vessel: math.hypot(vessel.x - escort.x, vessel.y - escort.y))
                assisted_escorts.add(id(disabled_friend))
                side = math.radians(float(getattr(disabled_friend, "heading", escort.heading)) + 90.0)
                recovery_x = disabled_friend.x + math.cos(side) * 78.0
                recovery_y = disabled_friend.y + math.sin(side) * 78.0
                distance_to_friend = math.hypot(recovery_x - escort.x, recovery_y - escort.y)
                relative_speed = math.hypot(escort.vx - disabled_friend.vx, escort.vy - disabled_friend.vy)
                if distance_to_friend <= 92.0 and relative_speed <= 28.0:
                    restored = max(1, int(math.ceil(disabled_friend.max_hull * 0.20)))
                    disabled_friend.hull = min(disabled_friend.max_hull, max(disabled_friend.hull, restored))
                    disabled_friend.disabled = False
                    disabled_friend.disabled_heading = None
                    self.toast_message(f"{escort.name} has come alongside {disabled_friend.name} and restored her manoeuvrability.", 4.4)
                else:
                    self.steer_escort_toward(escort, recovery_x, recovery_y, dt, 52.0, 42.0)
                continue
            support_mission_id = getattr(escort, "mission_support_for", "")
            mission_support = bool(support_mission_id and self.active_mission_id == support_mission_id)
            escort_order = self.escort_order(escort)
            target_pirate = None
            target_score = float("inf")
            engage_radius = 2300.0 if mission_support else (1600.0 if escort_order == "fight" else (980.0 if escort_order == "follow" else 660.0))
            if mission_support:
                mission_targets = [
                    pirate for pirate in nearby_pirates
                    if pirate.objective_target and pirate.mission_id == support_mission_id
                ]
                for pirate in mission_targets:
                    distance = math.hypot(pirate.x - escort.x, pirate.y - escort.y)
                    if distance > engage_radius:
                        continue
                    score = distance + target_load.get(pirate.name, 0) * 310.0
                    if score < target_score:
                        target_score = score
                        target_pirate = pirate
            elif escort_order == "fight" and fleet_focus_target is not None:
                target_pirate = fleet_focus_target
            elif escort_order != "hold_fire":
                for pirate in nearby_pirates:
                    distance = math.hypot(pirate.x - escort.x, pirate.y - escort.y)
                    if distance > engage_radius:
                        continue
                    score = distance + target_load.get(pirate.name, 0) * 310.0
                    if getattr(pirate, "npc_target_name", "") == escort.name:
                        score -= 560.0
                    elif getattr(pirate, "npc_target_name", "") == "__player__":
                        score -= 245.0
                    if getattr(pirate, "objective_target", False):
                        score -= 85.0
                    if score < target_score:
                        target_score = score
                        target_pirate = pirate
            enemy_distance = math.hypot(target_pirate.x - escort.x, target_pirate.y - escort.y) if target_pirate else float("inf")
            if target_pirate:
                target_load[target_pirate.name] = target_load.get(target_pirate.name, 0) + 1

            escort_rudder = (getattr(escort, "upgrades", {}) or {}).get("rudder", 0)
            if (mission_support or escort_order == "fight") and target_pirate:
                if enemy_distance > 455.0:
                    self.steer_escort_toward(
                        escort, target_pirate.x, target_pirate.y, dt,
                        54.0 * (1.0 + escort_rudder * ESCORT_RUDDER_TURN_PER_LEVEL), 62.0,
                    )
                elif enemy_distance < 145.0:
                    dx = escort.x - target_pirate.x
                    dy = escort.y - target_pirate.y
                    distance = max(1.0, math.hypot(dx, dy))
                    self.steer_escort_toward(
                        escort, escort.x + dx / distance * 260.0, escort.y + dy / distance * 260.0,
                        dt, 48.0, 52.0,
                    )
                if 105.0 < enemy_distance < 1080.0:
                    self.aim_and_fire_fleet_broadside(escort, target_pirate, dt)
            else:
                formation_order = "gather" if escort_order == "gather" else "follow"
                target_x, target_y = self.fleet_formation_target(formation_index, fleet_count, formation_order)
                self.steer_escort_toward(
                    escort, target_x, target_y, dt,
                    58.0 * (1.0 + escort_rudder * ESCORT_RUDDER_TURN_PER_LEVEL), 64.0,
                )
                if target_pirate and escort_order == "follow" and 105.0 < enemy_distance < 920.0:
                    self.aim_and_fire_fleet_broadside(escort, target_pirate, dt)
                elif target_pirate and escort_order == "gather" and getattr(target_pirate, "npc_target_name", "") in {escort.name, "__player__"} and 105.0 < enemy_distance < 690.0:
                    self.aim_and_fire_fleet_broadside(escort, target_pirate, dt)

            escort.vx *= math.exp(-0.19 * dt)
            escort.vy *= math.exp(-0.19 * dt)
            speed = math.hypot(escort.vx, escort.vy)
            escort_upgrades = getattr(escort, "upgrades", {}) or {}
            customisation_effects = ship_customisation_effects(getattr(escort, "customisation", None))
            quality = normalise_ship_quality(getattr(escort, "quality", None))
            formation_speed = 0.84 if mission_support else 0.68
            max_speed = SHIP_CLASSES[escort.ship_type]["speed"] * customisation_effects["speed"] * quality["maintenance"] * formation_speed * (1.0 + escort_upgrades.get("rigging", 0) * ESCORT_RIGGING_SPEED_PER_LEVEL) * self.vessel_crew_efficiency(escort, "movement")
            if speed > max_speed:
                escort.vx *= max_speed / speed
                escort.vy *= max_speed / speed
            escort.x += escort.vx * dt
            escort.y += escort.vy * dt
            escort_radius = SHIP_COLLISION_RADII.get(escort.ship_type, 21.0)
            escort.x, escort.y, escort.vx, escort.vy, collided = self.resolve_ship_land_collision(
                escort.x, escort.y, escort.vx, escort.vy, escort_radius
            )
            if collided:
                self.invalidate_navigation_route(escort)
            self.apply_reef_damage(escort, dt, kind="npc", ship_radius=SHIP_COLLISION_RADII.get(escort.ship_type, 21.0))

    def fire_fleet_broadside(self, escort, target):
        if self.vessel_crew_misfires(escort):
            return
        customisation = normalise_ship_customisation(getattr(escort, "customisation", None))
        mount_mode = CANNON_MOUNTS[customisation["cannon_mount"]]["mode"]
        escort_upgrades = getattr(escort, "upgrades", {}) or {}
        quality = normalise_ship_quality(getattr(escort, "quality", None))
        sequence = cannon_loadout_sequence(
            normalise_cannon_loadout(getattr(escort, "cannon_loadout", None), escort.ship_type,
                                     customisation["cannon_type"], escort_upgrades.get("cannons", 0)),
            escort.ship_type, customisation["cannon_type"], escort_upgrades.get("cannons", 0),
        )
        target_vx = float(getattr(target, "vx", 0.0))
        target_vy = float(getattr(target, "vy", 0.0))
        initial_distance = math.hypot(target.x - escort.x, target.y - escort.y)
        average_speed = sum(CANNON_TYPES[name]["speed"] for name in sequence) / max(1, len(sequence))
        lead_time = min(1.75, initial_distance / max(1.0, average_speed))
        predicted_x = target.x + target_vx * lead_time
        predicted_y = target.y + target_vy * lead_time
        bearing = math.degrees(math.atan2(predicted_y - escort.y, predicted_x - escort.x))
        angle = math.radians(escort.heading)
        forward = (math.cos(angle), math.sin(angle))
        fired_profiles = []
        average_profile = {
            "speed": sum(CANNON_TYPES[name]["speed"] for name in sequence) / max(1, len(sequence)),
            "life": sum(CANNON_TYPES[name]["life"] for name in sequence) / max(1, len(sequence)),
        }
        dispersion = self.cannon_dispersion_degrees(escort, target, average_profile, quality)
        volley_error = self.cannon_volley_error_radians(dispersion)
        projectile_owner = "mission_support" if getattr(escort, "mission_support_for", "") else "fleet"
        focused_target = self.active_fleet_focus_target()
        friendly_target = target if (
            projectile_owner == "fleet" and target is focused_target
            and self.vessel_is_non_hostile_to_player(target)
        ) else None
        crew_fire_efficiency = self.vessel_crew_efficiency(escort, "fire")
        if mount_mode == "chasers":
            difference = abs(angle_difference(bearing, escort.heading))
            if difference > 30.0:
                return
            profile = CANNON_TYPES[sequence[-1]]
            fired_profiles.append(profile)
            x = escort.x + forward[0] * CANNON_MUZZLE_OFFSET
            y = escort.y + forward[1] * CANNON_MUZZLE_OFFSET
            chaser_correction = clamp(angle_difference(bearing, escort.heading), -18.0, 18.0)
            firing_angle = angle + math.radians(chaser_correction)
            shot_dispersion = self.cannon_dispersion_degrees(escort, target, profile, quality)
            shot_error = self.cannon_shot_error_radians(shot_dispersion)
            projectile_angle = firing_angle + volley_error + shot_error
            firing_direction = (math.cos(projectile_angle), math.sin(projectile_angle))
            vx = firing_direction[0] * profile["speed"] + escort.vx * 0.14
            vy = firing_direction[1] * profile["speed"] + escort.vy * 0.14
            damage = profile["damage"] * ship_damage_quality(quality) * crew_fire_efficiency
            self.projectiles.append(Cannonball(
                x, y, vx, vy, profile["life"],
                projectile_owner,
                damage=damage, friendly_target=friendly_target,
            ))
            self.spawn_cannon_smoke(x, y, firing_direction[0], firing_direction[1], amount=1)
            self.apply_cannon_recoil(escort, firing_direction[0], firing_direction[1], 8.0)
        else:
            options = []
            for side in (-1, 1):
                broadside_bearing = (escort.heading + side * 90.0) % 360.0
                options.append((abs(angle_difference(bearing, broadside_bearing)), side))
            alignment, side = min(options)
            if alignment > 30:
                return
            broadside_angle = angle + side * math.pi / 2
            broadside = (math.cos(broadside_angle), math.sin(broadside_angle))
            target_angle = math.atan2(predicted_y - escort.y, predicted_x - escort.x)
            traverse = clamp(angle_difference(math.degrees(broadside_angle), math.degrees(target_angle)), -18.0, 18.0)
            firing_angle = broadside_angle + math.radians(traverse)
            gun_count = cannon_pair_capacity(escort.ship_type, escort_upgrades.get("cannons", 0))
            if gun_count > 0 and crew_fire_efficiency < 0.999:
                gun_count = max(1, int(round(gun_count * crew_fire_efficiency)))
            offsets = cannon_deck_offsets(escort.ship_type, gun_count, escort.customisation)
            for index in range(gun_count):
                profile = CANNON_TYPES[sequence[min(index, len(sequence) - 1)]]
                fired_profiles.append(profile)
                offset = offsets[index]
                x = escort.x + forward[0] * offset + broadside[0] * CANNON_MUZZLE_OFFSET
                y = escort.y + forward[1] * offset + broadside[1] * CANNON_MUZZLE_OFFSET
                shot_dispersion = self.cannon_dispersion_degrees(escort, target, profile, quality)
                shot_error = self.cannon_shot_error_radians(shot_dispersion)
                projectile_angle = firing_angle + volley_error + shot_error
                vx = math.cos(projectile_angle) * profile["speed"] + escort.vx * 0.14
                vy = math.sin(projectile_angle) * profile["speed"] + escort.vy * 0.14
                damage = profile["damage"] * ship_damage_quality(quality) * crew_fire_efficiency
                self.projectiles.append(Cannonball(
                    x, y, vx, vy, profile["life"],
                    projectile_owner,
                    damage=damage, friendly_target=friendly_target,
                ))
                self.spawn_cannon_smoke(x, y, broadside[0], broadside[1], amount=1)
            self.apply_cannon_recoil(escort, broadside[0], broadside[1], 8.0)
        if not fired_profiles:
            return
        distance_to_player = math.hypot(escort.x - self.ship_x, escort.y - self.ship_y)
        self.audio.play("cannon_fire", volume=max(0.04, 0.25 * (1.0 - distance_to_player / 2700.0)))
        reload_base = SHIP_CLASSES[escort.ship_type]["reload"]
        reload_factor = sum(profile["reload"] for profile in fired_profiles) / len(fired_profiles)
        escort.cooldown = reload_base * reload_factor * ship_reload_quality(quality) * max(0.72, 1.0 - escort_upgrades.get("cannons", 0) * ESCORT_CANNON_RELOAD_PER_LEVEL) / max(0.20, crew_fire_efficiency) * self.rng.uniform(0.92, 1.10) + 0.18

    def draw_shipyard(self):
        width, height = self.screen.get_size()
        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill((9, 15, 16, 205))
        self.screen.blit(overlay, (0, 0))
        box_width = min(1120, width - 42)
        box_height = min(700, height - 36)
        box = pygame.Rect(width // 2 - box_width // 2, height // 2 - box_height // 2, box_width, box_height)
        pygame.draw.rect(self.screen, (35, 22, 16), box.inflate(12, 12), border_radius=9)
        pygame.draw.rect(self.screen, (222, 203, 159), box, border_radius=7)
        pygame.draw.rect(self.screen, (142, 98, 60), box, 3, border_radius=7)
        previous_clip = self.screen.get_clip()
        self.screen.set_clip(box.inflate(-8, -8))
        title = fit_text_surface(self.big_font, "THE SHIPWRIGHT'S YARD", (77, 43, 25), box.width - 50, 42)
        self.screen.blit(title, title.get_rect(midtop=(box.centerx, box.y + 13)))
        sub = fit_text_surface(self.small_font, f"{self.docked_port}  |  Pieces of eight: {format_gold(self.gold)} g  |  Flagship: {self.player_ship_name}", (87, 60, 38), box.width - 54, 25)
        self.screen.blit(sub, sub.get_rect(midtop=(box.centerx, box.y + 67)))
        tab_y = box.y + 111
        tab_width = (box.width - 42) // len(self.shipyard_tabs)
        for index, tab in enumerate(self.shipyard_tabs):
            tab_rect = pygame.Rect(box.x + 21 + index * tab_width, tab_y, tab_width - 5, 44)
            selected = index == self.shipyard_tab
            pygame.draw.rect(self.screen, (130, 78, 43) if selected else (193, 171, 130), tab_rect, border_radius=4)
            color = (255, 231, 184) if selected else (75, 51, 34)
            label = fit_text_surface(self.small_font, tab, color, tab_rect.width - 12, tab_rect.height - 8)
            self.screen.blit(label, label.get_rect(center=tab_rect.center))
        items = self.shipyard_items()
        start_y = tab_y + 56
        available_rows_height = max(1, box.bottom - start_y - 54)
        visible_rows = max(3, min(5, available_rows_height // 72))
        row_height = min(88, available_rows_height // visible_rows)
        if self.ship_rename_mode:
            prompt = fit_text_surface(self.title_font, "Name your flagship", (77, 43, 25), box.width - 84, 38)
            self.screen.blit(prompt, (box.x + 42, start_y + 18))
            input_box = pygame.Rect(box.x + 40, start_y + 82, box.width - 80, 58)
            pygame.draw.rect(self.screen, (246, 235, 210), input_box, border_radius=5)
            pygame.draw.rect(self.screen, (142, 98, 60), input_box, 2, border_radius=5)
            text = fit_text_surface(self.font, self.ship_name_input + "▏", (54, 43, 30), input_box.width - 30, input_box.height - 14)
            self.screen.blit(text, (input_box.x + 15, input_box.y + (input_box.height - text.get_height()) // 2))
            hint = fit_text_surface(self.small_font, "Type a name, then press Enter. Esc cancels.", (87, 60, 38), box.width - 84, 25)
            self.screen.blit(hint, (input_box.x, input_box.bottom + 16))
        elif not items:
            message = fit_text_surface(self.font, "Nothing needs doing on this page, captain.", (77, 54, 36), box.width - 84, 32)
            self.screen.blit(message, (box.x + 42, start_y + 30))
        else:
            visible_start = max(0, min(self.shipyard_selection - visible_rows + 1, len(items) - visible_rows))
            for visible_index, item in enumerate(items[visible_start:visible_start + visible_rows]):
                index = visible_start + visible_index
                row = pygame.Rect(box.x + 24, start_y + visible_index * row_height, box.width - 48, row_height - 7)
                selected = index == self.shipyard_selection
                pygame.draw.rect(self.screen, (196, 173, 132) if selected else (211, 195, 161), row, border_radius=5)
                if selected:
                    pygame.draw.rect(self.screen, (117, 69, 38), row, 3, border_radius=5)
                label = fit_text_surface(self.font, item["label"], (73, 43, 27), row.width - 30, 25)
                self.screen.blit(label, (row.x + 15, row.y + 6))
                for line_index, line in enumerate(wrap_text(self.small_font, item["detail"], row.width - 30)[:2]):
                    fitted_line = fit_text_surface(self.small_font, line, (94, 68, 43), row.width - 30, 17)
                    self.screen.blit(fitted_line, (row.x + 15, row.y + min(34, row.height - 39) + line_index * 18))
        footer = fit_text_surface(self.small_font, "Up / Down: choose   Enter: confirm   Left / Right: pages   B / Esc: leave the yard", (91, 62, 40), box.width - 48, 22)
        self.screen.blit(footer, footer.get_rect(midbottom=(box.centerx, box.bottom - 12)))
        self.screen.set_clip(previous_clip)
