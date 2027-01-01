from ..common import *


class TradeMixin:
    """Player cargo trading, port supply/demand markets and faction economies."""

    def initialise_trade_economy(self):
        self.market_state = {}
        self.cargo_hold = {}
        self.cargo_average_cost = {}
        self.salvage_hold = []
        self.trade_ledger = {
            "trades": 0, "gold_spent": 0, "gold_earned": 0,
            "realised_profit": 0, "trade_volume": 0,
        }
        self.faction_economies = {
            faction: {
                "treasury": 25000,
                "prosperity": 50.0,
                "trade_balance": 0,
                "trade_volume": 0,
                "shortage_pressure": 0.0,
            }
            for faction in getattr(self, "FACTION_NAMES", ())
        }
        self.market_tick_timer = 0.0
        self.market_selection = 0
        self.market_quantity_index = 0
        self.market_scroll = 0
        self._market_last_action = ""

        for port_index, port in enumerate(self.ports):
            # Seed each harbour independently so starting markets are stable
            # between new voyages and do not consume the campaign RNG stream.
            seed = sum((i + 1) * ord(character) for i, character in enumerate(port.name)) + port_index * 7919
            market_rng = random.Random(seed)
            produces = set(FACTION_PRODUCES.get(port.faction, set()))
            wants = set(FACTION_WANTS.get(port.faction, set()))
            name_lower = port.name.lower()
            region_lower = port.region.lower()
            for rule in TRADE_GOODS_RULES["port_name_region_production"]:
                name_match = any(token in name_lower for token in rule.get("tokens", ()))
                region_match = any(token in region_lower for token in rule.get("regions", ()))
                if name_match or region_match:
                    produces.update(rule["goods"])

            records = {}
            for good in TRADE_GOODS:
                good_id = good["id"]
                target = market_rng.randint(52, 82)
                demand = market_rng.randint(34, 66)
                if good_id in wants:
                    demand += market_rng.randint(17, 28)
                if good_id in produces:
                    demand -= market_rng.randint(8, 16)
                if good_id == "contraband" and port.faction != FACTION_SETTINGS["PIRATE_FACTION"]:
                    demand += market_rng.randint(4, 14)
                demand = max(12, min(96, demand))
                production = 0.12 + (market_rng.uniform(1.25, 2.45) if good_id in produces else 0.0)
                consumption = 0.18 + demand / 100.0 * market_rng.uniform(0.62, 1.05)
                stock = target * market_rng.uniform(0.58, 1.12)
                if good_id in produces:
                    stock += market_rng.uniform(10, 28)
                records[good_id] = {
                    "stock": round(max(0.0, min(150.0, stock)), 1),
                    "demand": int(demand),
                    "target": int(target),
                    "production": round(production, 2),
                    "consumption": round(consumption, 2),
                }
            self.market_state[port.name] = records
        self.refresh_faction_shortages()

    def cargo_capacity_for_ship(self, ship_name=None, upgrades=None):
        ship_name = ship_name or getattr(self, "current_ship", DEFAULT_SHIP_CLASS)
        upgrade_values = upgrades if upgrades is not None else getattr(self, "upgrades", {})
        base = CARGO_CAPACITY_BY_SHIP.get(ship_name, 42.0)
        if ship_name == getattr(self, "current_ship", None):
            base *= ship_customisation_effects(getattr(self, "ship_customisation", None))["cargo"]
        return base + max(0, int(upgrade_values.get("cargo", 0))) * 12.0

    def cargo_capacity(self):
        return self.cargo_capacity_for_ship()

    def cargo_load(self):
        total = 0.0
        for good_id, quantity in getattr(self, "cargo_hold", {}).items():
            good = TRADE_GOODS_BY_ID.get(good_id)
            if good:
                total += max(0, int(quantity)) * good["space"]
        for item in getattr(self, "salvage_hold", []):
            try:
                total += max(0, int(item.get("quantity", 0))) * max(0.0, float(item.get("space", 0.0)))
            except (AttributeError, TypeError, ValueError, OverflowError):
                continue
        return total

    def cargo_free_space(self):
        return max(0.0, self.cargo_capacity() - self.cargo_load())

    def cargo_quantity(self, good_id):
        return max(0, int(getattr(self, "cargo_hold", {}).get(good_id, 0)))

    def market_record(self, port_name, good_id):
        return self.market_state.get(port_name, {}).get(good_id)

    def market_mid_price(self, port_name, good_id):
        good = TRADE_GOODS_BY_ID[good_id]
        record = self.market_record(port_name, good_id)
        if not record:
            return int(good["base"])
        stock = max(0.0, float(record.get("stock", 0.0)))
        demand = max(0.0, min(100.0, float(record.get("demand", 50.0))))
        target = max(1.0, float(record.get("target", 60.0)))
        demand_factor = 0.62 + (demand / 100.0) * 0.82
        scarcity_factor = max(0.58, min(2.25, (target + 24.0) / (stock + 24.0)))
        return max(1, int(round(good["base"] * demand_factor * scarcity_factor)))

    def market_buy_price(self, port_name, good_id):
        return max(1, int(round(self.market_mid_price(port_name, good_id) * 1.06)))

    def market_sell_price(self, port_name, good_id):
        return max(1, int(round(self.market_mid_price(port_name, good_id) * 0.94)))

    def market_status(self, port_name, good_id):
        record = self.market_record(port_name, good_id) or {}
        stock = float(record.get("stock", 0.0))
        target = max(1.0, float(record.get("target", 60.0)))
        demand = int(record.get("demand", 50))
        if stock < target * 0.24:
            return "There is hardly any to be had"
        if stock > target * 1.18:
            return "The warehouses are full of it"
        if demand >= 75:
            return "Badly wanted here"
        if demand <= 30:
            return "Nobody much wants it"
        return "Trade in it is steady"

    def open_trade_market(self):
        if not self.docked_port:
            self.toast_message("Trade is conducted at a harbour market. Make fast alongside a port first.", 3.2)
            return False
        if not self.port_service_available("trade"):
            self.toast_message(f"There is no functioning trade market at {self.docked_port}.", 3.2)
            return False
        if self.port_attitude(self.ports_by_name[self.docked_port]) == "HOSTILE":
            self.toast_message("The harbour's factors refuse to trade with a hostile captain.", 3.2)
            return False
        self.open_port_menu("trade")
        return True


    def selected_trade_quantity(self):
        return TRADE_QUANTITY_OPTIONS[max(0, min(2, int(self.market_quantity_index)))]

    def maximum_buy_quantity(self, port_name, good_id):
        record = self.market_record(port_name, good_id) or {}
        good = TRADE_GOODS_BY_ID[good_id]
        stock_limit = max(0, int(float(record.get("stock", 0.0))))
        space_limit = int(self.cargo_free_space() // good["space"])
        price = self.market_buy_price(port_name, good_id)
        money_limit = max(0, int(self.gold) // price)
        return max(0, min(stock_limit, space_limit, money_limit))

    def maximum_sell_quantity(self, good_id):
        return self.cargo_quantity(good_id)


    def _faction_economy(self, faction):
        if faction not in self.faction_economies:
            self.faction_economies[faction] = {
                "treasury": 25000, "prosperity": 50.0, "trade_balance": 0,
                "trade_volume": 0, "shortage_pressure": 0.0,
            }
        return self.faction_economies[faction]

    def buy_trade_cargo(self, good_id, quantity=None):
        if not self.docked_port or good_id not in TRADE_GOODS_BY_ID:
            return 0
        if not self.port_service_available("trade"):
            self.toast_message(f"There is no functioning trade market at {self.docked_port}.", 3.2)
            return 0
        port_name = self.docked_port
        good = TRADE_GOODS_BY_ID[good_id]
        requested = self.selected_trade_quantity() if quantity is None else quantity
        maximum = self.maximum_buy_quantity(port_name, good_id)
        quantity = maximum if requested == "MAX" else min(maximum, max(0, int(requested)))
        if quantity <= 0:
            if self.cargo_free_space() < good["space"]:
                self.toast_message("Your hold is full. Sell cargo or commission a larger hold at the shipyard.", 3.4)
            elif float(self.market_record(port_name, good_id).get("stock", 0.0)) < 1:
                self.toast_message(f"There is no {good['name'].lower()} left in the harbour warehouses.", 3.2)
            else:
                self.toast_message("You cannot afford even one unit at the current market price.", 3.0)
            return 0
        unit_price = self.market_buy_price(port_name, good_id)
        total = unit_price * quantity
        if total > self.gold:
            self.toast_message("You do not have enough gold for that purchase.", 3.0)
            return 0
        old_quantity = self.cargo_quantity(good_id)
        old_basis = float(self.cargo_average_cost.get(good_id, 0.0)) * old_quantity
        self.gold -= total
        self.cargo_hold[good_id] = old_quantity + quantity
        self.cargo_average_cost[good_id] = round((old_basis + total) / (old_quantity + quantity), 2)
        record = self.market_record(port_name, good_id)
        record["stock"] = max(0.0, round(float(record["stock"]) - quantity, 1))
        record["demand"] = min(100, int(record["demand"]) + max(1, quantity // 8))
        faction = self.ports_by_name[port_name].faction
        economy = self._faction_economy(faction)
        economy["treasury"] = int(economy.get("treasury", 0)) + int(total * 0.08)
        economy["trade_balance"] = int(economy.get("trade_balance", 0)) + total
        economy["trade_volume"] = int(economy.get("trade_volume", 0)) + total
        economy["prosperity"] = max(0.0, min(100.0, float(economy.get("prosperity", 50.0)) + quantity * 0.025))
        if record["stock"] < record["target"] * 0.25:
            economy["shortage_pressure"] = min(100.0, float(economy.get("shortage_pressure", 0.0)) + quantity * 0.12)
        self.trade_ledger["trades"] += 1
        self.trade_ledger["gold_spent"] += total
        self.trade_ledger["trade_volume"] += total
        self._market_last_action = f"Bought {quantity} {good['name']} at {port_name}."
        self.add_journal(f"Bought {quantity} units of {good['name']} at {port_name} for {total} gold ({unit_price} each).")
        self.toast_message(f"Loaded {quantity} {good['name']} for {total} gold. Hold: {self.cargo_load():.1f}/{self.cargo_capacity():.0f}.", 3.8)
        self.refresh_faction_shortages()
        self.dispatch_mission_trigger("cargo_bought", {"name": good_id, "good": good_id, "amount": quantity, "port": port_name, "price": unit_price})
        return quantity

    def sell_trade_cargo(self, good_id, quantity=None):
        if not self.docked_port or good_id not in TRADE_GOODS_BY_ID:
            return 0
        if not self.port_service_available("trade"):
            self.toast_message(f"There is no functioning trade market at {self.docked_port}.", 3.2)
            return 0
        good = TRADE_GOODS_BY_ID[good_id]
        requested = self.selected_trade_quantity() if quantity is None else quantity
        maximum = self.maximum_sell_quantity(good_id)
        quantity = maximum if requested == "MAX" else min(maximum, max(0, int(requested)))
        if quantity <= 0:
            self.toast_message(f"You have no {good['name'].lower()} to sell.", 2.8)
            return 0
        port_name = self.docked_port
        unit_price = self.market_sell_price(port_name, good_id)
        revenue = unit_price * quantity
        average_cost = float(self.cargo_average_cost.get(good_id, 0.0))
        realised = int(round((unit_price - average_cost) * quantity))
        self.gold += revenue
        remaining = maximum - quantity
        if remaining <= 0:
            self.cargo_hold.pop(good_id, None)
            self.cargo_average_cost.pop(good_id, None)
        else:
            self.cargo_hold[good_id] = remaining
        record = self.market_record(port_name, good_id)
        demand_before = int(record["demand"])
        record["stock"] = min(180.0, round(float(record["stock"]) + quantity, 1))
        record["demand"] = max(8, demand_before - max(1, quantity // 10))
        faction = self.ports_by_name[port_name].faction
        economy = self._faction_economy(faction)
        economy["treasury"] = max(0, int(economy.get("treasury", 0)) - int(revenue * 0.04))
        economy["trade_balance"] = int(economy.get("trade_balance", 0)) - revenue
        economy["trade_volume"] = int(economy.get("trade_volume", 0)) + revenue
        demand_factor = max(0.25, demand_before / 100.0)
        prosperity_gain = quantity * (0.045 + demand_factor * 0.11)
        economy["prosperity"] = max(0.0, min(100.0, float(economy.get("prosperity", 50.0)) + prosperity_gain))
        economy["shortage_pressure"] = max(0.0, float(economy.get("shortage_pressure", 0.0)) - quantity * demand_factor * 0.24)
        self.trade_ledger["trades"] += 1
        self.trade_ledger["gold_earned"] += revenue
        self.trade_ledger["realised_profit"] += realised
        self.trade_ledger["trade_volume"] += revenue
        self._market_last_action = f"Sold {quantity} {good['name']} at {port_name}."
        self.add_journal(f"Sold {quantity} units of {good['name']} at {port_name} for {revenue} gold ({unit_price} each); realised cargo profit {realised:+d} gold.")
        if good_id == "contraband" and faction in FACTION_SETTINGS["CONTRABAND_RESTRICTED_FACTIONS"] and quantity >= 4:
            self.adjust_faction_relation(faction, -1, f"Customs officers discovered undeclared contraband at {port_name}.", announce=False)
            self.toast_message(f"Sold {quantity} contraband for {revenue} gold. Customs officers have taken an interest in your manifest.", 4.0)
        elif demand_before >= 78 and quantity >= 5:
            self.adjust_faction_relation(faction, 1, f"You supplied a scarce shipment of {good['name']} to {port_name}.", announce=False)
            self.toast_message(f"Sold {quantity} {good['name']} for {revenue} gold. The {faction} welcome the much-needed supply.", 4.2)
        else:
            self.toast_message(f"Sold {quantity} {good['name']} for {revenue} gold. Cargo result: {realised:+d} gold.", 3.8)
        self.refresh_faction_shortages()
        self.dispatch_mission_trigger("cargo_sold", {"name": good_id, "good": good_id, "amount": quantity, "port": port_name, "price": unit_price})
        return quantity

    def refresh_faction_shortages(self):
        for faction in getattr(self, "FACTION_NAMES", ()):
            ports = [port for port in self.ports if port.faction == faction]
            shortages = 0
            total = 0
            for port in ports:
                for good in TRADE_GOODS:
                    record = self.market_record(port.name, good["id"])
                    if not record:
                        continue
                    total += 1
                    if float(record["stock"]) < float(record["target"]) * 0.28:
                        shortages += 1
            pressure = 100.0 * shortages / max(1, total)
            economy = self._faction_economy(faction)
            economy["shortage_pressure"] = round(pressure, 1)

    def update_trade_economy(self, dt):
        self.market_tick_timer += max(0.0, float(dt))
        ticks = 0
        while self.market_tick_timer >= MARKET_TICK_SECONDS and ticks < 4:
            self.market_tick_timer -= MARKET_TICK_SECONDS
            ticks += 1
            for port_name, records in self.market_state.items():
                for record in records.values():
                    stock = float(record.get("stock", 0.0))
                    stock += float(record.get("production", 0.0)) - float(record.get("consumption", 0.0))
                    record["stock"] = round(max(0.0, min(180.0, stock)), 1)
                    target = float(record.get("target", 60.0))
                    if record["stock"] < target * 0.30:
                        record["demand"] = min(100, int(record.get("demand", 50)) + 1)
                    elif record["stock"] > target * 1.25:
                        record["demand"] = max(8, int(record.get("demand", 50)) - 1)
            self.refresh_faction_shortages()
            for faction, economy in self.faction_economies.items():
                pressure = float(economy.get("shortage_pressure", 0.0))
                prosperity = float(economy.get("prosperity", 50.0))
                prosperity += (48.0 - pressure) * 0.0015
                economy["prosperity"] = round(max(0.0, min(100.0, prosperity)), 2)

    def faction_economy_summary(self, faction):
        economy = self._faction_economy(faction)
        return {
            "treasury": int(economy.get("treasury", 0)),
            "prosperity": float(economy.get("prosperity", 50.0)),
            "trade_balance": int(economy.get("trade_balance", 0)),
            "trade_volume": int(economy.get("trade_volume", 0)),
            "shortage_pressure": float(economy.get("shortage_pressure", 0.0)),
        }

    def trade_traffic_role_weights(self):
        economies = getattr(self, "faction_economies", {})
        trading = [economies.get(name, {}) for name in tuple(FACTION_SETTINGS["TRADE_FACTIONS"])]
        prosperity = sum(float(entry.get("prosperity", 50.0)) for entry in trading) / max(1, len(trading))
        shortages = sum(float(entry.get("shortage_pressure", 0.0)) for entry in trading) / max(1, len(trading))
        settings = TRAFFIC_ROLE_SELECTION
        merchant_weight = max(settings["merchant_weight_minimum"], min(
            settings["merchant_weight_maximum"],
            int(round(settings["merchant_weight_base"] + (prosperity - 50.0) * settings["merchant_prosperity_factor"] - shortages * settings["merchant_shortage_factor"])),
        ))
        return [merchant_weight, *settings["fixed_role_weights"]]

    def best_market_for(self, origin_port_name, good_id):
        """(port name, profit per unit) for the best place to take a good bought here, or None."""
        origin = self.ports_by_name[origin_port_name]
        buy_price = self.market_buy_price(origin_port_name, good_id)
        offers = [
            (self.market_sell_price(port.name, good_id) - buy_price - math.hypot(port.x - origin.x, port.y - origin.y) * 0.0005 - 2.0, port.name)
            for port in self.ports
            if port is not origin and float((self.market_record(port.name, good_id) or {}).get("stock", 0.0)) <= 150
        ]
        profit, name = max(offers, default=(0.0, ""))
        return (name, int(profit)) if profit >= 1.0 else None

    def trade_state_for_save(self):
        return {
            "cargo_hold": dict(self.cargo_hold),
            "salvage_hold": [dict(item) for item in getattr(self, "salvage_hold", [])],
            "cargo_average_cost": dict(self.cargo_average_cost),
            "trade_ledger": dict(self.trade_ledger),
            "market_tick_timer": round(self.market_tick_timer, 2),
            "market_state": self.market_state,
            "faction_economies": self.faction_economies,
        }

    def restore_trade_state(self, saved):
        if not isinstance(saved, dict) or not saved:
            self.cargo_hold = {}
            self.cargo_average_cost = {}
            self.salvage_hold = []
            self.trade_ledger = {"trades": 0, "gold_spent": 0, "gold_earned": 0, "realised_profit": 0, "trade_volume": 0}
            self.market_tick_timer = 0.0
            self.refresh_faction_shortages()
            return
        valid_goods = set(TRADE_GOODS_BY_ID)
        self.cargo_hold = {
            good_id: max(0, min(100000, int(quantity)))
            for good_id, quantity in saved.get("cargo_hold", {}).items()
            if good_id in valid_goods and int(quantity) > 0
        }
        self.cargo_average_cost = {
            good_id: max(0.0, min(1000000.0, float(value)))
            for good_id, value in saved.get("cargo_average_cost", {}).items()
            if good_id in valid_goods
        }
        self.salvage_hold = []
        for item in saved.get("salvage_hold", []):
            if not isinstance(item, dict):
                continue
            try:
                quantity = max(0, min(10000, int(item.get("quantity", 0))))
                space = max(0.0, min(10000.0, float(item.get("space", 0.0))))
                name = str(item.get("name", "Recovered fitting"))[:80]
                category = str(item.get("category", ""))[:40]
                option = str(item.get("option", ""))[:80]
                if quantity and space > 0.0:
                    self.salvage_hold.append({
                        "id": str(item.get("id", "recovered_fitting"))[:100],
                        "name": name, "category": category, "option": option,
                        "quantity": quantity, "space": space,
                    })
            except (TypeError, ValueError, OverflowError):
                continue
        ledger_defaults = {"trades": 0, "gold_spent": 0, "gold_earned": 0, "realised_profit": 0, "trade_volume": 0}
        ledger_defaults.update({key: int(value) for key, value in saved.get("trade_ledger", {}).items() if key in ledger_defaults})
        self.trade_ledger = ledger_defaults
        saved_markets = saved.get("market_state", {})
        for port in self.ports:
            source = saved_markets.get(port.name, {}) if isinstance(saved_markets, dict) else {}
            target_records = self.market_state.get(port.name, {})
            for good in TRADE_GOODS:
                good_id = good["id"]
                entry = source.get(good_id, {}) if isinstance(source, dict) else {}
                if not isinstance(entry, dict):
                    continue
                record = target_records[good_id]
                record["stock"] = max(0.0, min(180.0, float(entry.get("stock", record["stock"]))))
                record["demand"] = max(8, min(100, int(entry.get("demand", record["demand"]))))
        saved_economies = saved.get("faction_economies", {})
        for faction in FACTION_NAMES:
            economy = self._faction_economy(faction)
            entry = saved_economies.get(faction, {}) if isinstance(saved_economies, dict) else {}
            if not isinstance(entry, dict):
                continue
            economy["treasury"] = max(0, min(10**12, int(entry.get("treasury", economy["treasury"]))))
            economy["prosperity"] = max(0.0, min(100.0, float(entry.get("prosperity", economy["prosperity"]))))
            economy["trade_balance"] = max(-(10**12), min(10**12, int(entry.get("trade_balance", 0))))
            economy["trade_volume"] = max(0, min(10**12, int(entry.get("trade_volume", 0))))
            economy["shortage_pressure"] = max(0.0, min(100.0, float(entry.get("shortage_pressure", 0.0))))
        self.market_tick_timer = max(0.0, min(MARKET_TICK_SECONDS, float(saved.get("market_tick_timer", 0.0))))
        overflow = self.cargo_load() - self.cargo_capacity()
        if overflow > 0.001:
            for good in reversed(TRADE_GOODS):
                good_id = good["id"]
                quantity = self.cargo_quantity(good_id)
                if quantity <= 0:
                    continue
                remove = min(quantity, int(math.ceil(overflow / good["space"])))
                self.cargo_hold[good_id] = quantity - remove
                if self.cargo_hold[good_id] <= 0:
                    self.cargo_hold.pop(good_id, None)
                    self.cargo_average_cost.pop(good_id, None)
                overflow = self.cargo_load() - self.cargo_capacity()
                if overflow <= 0.001:
                    break
            if hasattr(self, "add_journal"):
                self.add_journal("The saved cargo manifest exceeded the ship's hold. Excess cargo was jettisoned during loading.")
        self.refresh_faction_shortages()
