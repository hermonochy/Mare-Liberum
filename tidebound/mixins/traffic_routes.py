from ..common import *


class TrafficRoutesMixin:

    @staticmethod
    def traffic_port_stop(port):
        return {"port": port.name, "x": float(port.x), "y": float(port.y)}

    @staticmethod
    def traffic_sea_stop(x, y):
        return {"port": "", "x": float(x), "y": float(y)}

    def traffic_route_stop(self, ship):
        plan = getattr(ship, "route_plan", [])
        index = int(getattr(ship, "route_index", 0))
        if plan and 0 <= index < len(plan):
            stop = plan[index]
            port = self.ports_by_name.get(str(stop.get("port", "")))
            if port is not None:
                return port.x, port.y, port
            return float(stop.get("x", ship.x)), float(stop.get("y", ship.y)), None
        port = self.ports_by_name.get(ship.destination)
        if port is not None:
            return port.x, port.y, port
        return ship.x, ship.y, None

    def merchant_route_destination(self, origin, exclude=None):
        candidates = []
        origin_produces = FACTION_PRODUCES.get(origin.faction, set())
        for destination in self.ports:
            if destination.name == origin.name or destination.name == exclude:
                continue
            distance = math.hypot(destination.x - origin.x, destination.y - origin.y)
            spread_score = 0.0
            if getattr(self, "market_state", None):
                for good in TRADE_GOODS:
                    source = self.market_record(origin.name, good["id"]) or {}
                    target = self.market_record(destination.name, good["id"]) or {}
                    if float(source.get("stock", 0.0)) < 3.0:
                        continue
                    buy = self.market_buy_price(origin.name, good["id"])
                    sell = self.market_sell_price(destination.name, good["id"])
                    profit = sell - buy - distance * 0.00035
                    if good["id"] in origin_produces:
                        profit += 3.5
                    if good["id"] in FACTION_WANTS.get(destination.faction, set()):
                        profit += 4.5
                    spread_score = max(spread_score, profit)
            else:
                overlap = origin_produces & FACTION_WANTS.get(destination.faction, set())
                spread_score = 8.0 + len(overlap) * 12.0
                if not overlap:
                    spread_score += len(FACTION_WANTS.get(destination.faction, set()) & origin_produces) * 2.0
            prosperity = float(getattr(self, "faction_economies", {}).get(destination.faction, {}).get("prosperity", 50.0))
            score = max(1.0, spread_score + prosperity * 0.055 - distance * 0.0007)
            candidates.append((score, destination))
        if not candidates:
            return self.choose_traffic_destination(origin.name)
        candidates.sort(key=lambda item: item[0], reverse=True)
        shortlist = candidates[:min(4, len(candidates))]
        return self.rng.choices(
            [item[1] for item in shortlist],
            weights=[max(1.0, item[0] - shortlist[-1][0] * 0.35) for item in shortlist],
            k=1,
        )[0]

    def merchant_cargo_for_route(self, ship, origin, destination):
        candidates = []
        for good in TRADE_GOODS:
            record = self.market_record(origin.name, good["id"]) if getattr(self, "market_state", None) else None
            stock = float((record or {}).get("stock", 30.0))
            if stock < 3.0:
                continue
            if getattr(self, "market_state", None):
                margin = self.market_sell_price(destination.name, good["id"]) - self.market_buy_price(origin.name, good["id"])
            else:
                margin = 0.0
            score = margin
            if good["id"] in FACTION_PRODUCES.get(origin.faction, set()):
                score += 12.0
            if good["id"] in FACTION_WANTS.get(destination.faction, set()):
                score += 15.0
            if good["id"] == "contraband" and destination.faction != FACTION_SETTINGS["PIRATE_FACTION"]:
                score -= 8.0
            candidates.append((score, good["id"], record))
        if not candidates:
            ship.trade_good = ""
            ship.trade_cargo = 0
            return
        candidates.sort(key=lambda item: item[0], reverse=True)
        shortlist = candidates[:min(3, len(candidates))]
        chosen = self.rng.choices(
            shortlist,
            weights=[max(1.0, item[0] - shortlist[-1][0] * 0.25 + 5.0) for item in shortlist],
            k=1,
        )[0]
        quantity = self.rng.randint(4, 10)
        if chosen[2] is not None:
            quantity = min(quantity, max(0, int(float(chosen[2].get("stock", 0.0)))))
            chosen[2]["stock"] = round(max(0.0, float(chosen[2].get("stock", 0.0)) - quantity), 1)
        ship.trade_good = chosen[1] if quantity > 0 else ""
        ship.trade_cargo = quantity if quantity > 0 else 0

    def unload_merchant_cargo(self, ship, port):
        good_id = getattr(ship, "trade_good", "")
        quantity = max(0, int(getattr(ship, "trade_cargo", 0)))
        if not good_id or quantity <= 0:
            return
        record = self.market_record(port.name, good_id) if getattr(self, "market_state", None) else None
        if record is not None:
            record["stock"] = round(min(150.0, float(record.get("stock", 0.0)) + quantity), 1)
            record["demand"] = max(10, int(record.get("demand", 50)) - 1)
        ship.trade_good = ""
        ship.trade_cargo = 0

    def _fleet_route_state(self, ship):
        fleet_id = getattr(ship, "fleet_id", "")
        if not fleet_id:
            return None
        commander = getattr(ship, "commander_name", "")
        return self.commander_fleet_state(fleet_id, commander, ship.role, getattr(ship, "fleet_size", 1))

    def build_merchant_route(self, ship, origin, exclude=None):
        state = self._fleet_route_state(ship)
        if state and state.get("route_origin") == origin.name and state.get("route_kind") == "merchant":
            plan = state.get("route_plan", [])
            if len(plan) >= 2:
                ship.route_plan = [dict(stop) for stop in plan]
                ship.route_index = 0
                ship.destination = origin.name
                return
        second = self.merchant_route_destination(origin, exclude=exclude)
        if second is None:
            ship.route_plan = [self.traffic_port_stop(origin)]
            ship.route_index = 0
            ship.destination = origin.name
            return
        third = self.merchant_route_destination(second, exclude=origin.name)
        plan = [self.traffic_port_stop(origin), self.traffic_port_stop(second)]
        if third is not None and third.name not in {origin.name, second.name}:
            plan.append(self.traffic_port_stop(third))
        ship.route_plan = plan
        ship.route_index = 0
        ship.destination = origin.name
        if state is not None:
            state["route_origin"] = origin.name
            state["route_kind"] = "merchant"
            state["route_plan"] = [dict(stop) for stop in plan]

    def patrol_sea_waypoint(self, first, second):
        dx, dy = second.x - first.x, second.y - first.y
        length = max(1.0, math.hypot(dx, dy))
        perp_x, perp_y = -dy / length, dx / length
        midpoint_x = (first.x + second.x) * 0.5
        midpoint_y = (first.y + second.y) * 0.5
        land_polygons = self.collision_land_polygons()
        offsets = [self.rng.choice((-1.0, 1.0)) * self.rng.uniform(280.0, 620.0) for _ in range(8)]
        offsets.extend((0.0, 420.0, -420.0, 760.0, -760.0))
        for offset in offsets:
            x = midpoint_x + perp_x * offset
            y = midpoint_y + perp_y * offset
            if not (180.0 < x < WORLD_WIDTH - 180.0 and 180.0 < y < WORLD_HEIGHT - 180.0):
                continue
            if any(point_in_polygon((x, y), polygon) for polygon in land_polygons):
                continue
            if not self.reef_clear_at(x, y, 125.0):
                continue
            return self.traffic_sea_stop(x, y)
        for port in (first, second):
            axis_x, axis_y = port.x - port.shore_x, port.y - port.shore_y
            axis_length = max(1.0, math.hypot(axis_x, axis_y))
            axis_x, axis_y = axis_x / axis_length, axis_y / axis_length
            perp_x, perp_y = -axis_y, axis_x
            for distance in (360.0, 520.0, 700.0):
                for side in (0.0, 260.0, -260.0):
                    x = port.x + axis_x * distance + perp_x * side
                    y = port.y + axis_y * distance + perp_y * side
                    if not (180.0 < x < WORLD_WIDTH - 180.0 and 180.0 < y < WORLD_HEIGHT - 180.0):
                        continue
                    if any(point_in_polygon((x, y), polygon) for polygon in land_polygons):
                        continue
                    if self.reef_clear_at(x, y, 125.0):
                        return self.traffic_sea_stop(x, y)
        return self.traffic_sea_stop(midpoint_x, midpoint_y)

    def build_naval_patrol_route(self, ship, home_port):
        state = self._fleet_route_state(ship)
        if state and state.get("route_origin") == home_port.name and state.get("route_kind") == "naval patrol":
            plan = state.get("route_plan", [])
            if len(plan) >= 4:
                ship.route_plan = [dict(stop) for stop in plan]
                ship.route_index = 0
                ship.destination = home_port.name
                return
        candidates = [port for port in self.ports if port.name != home_port.name]
        same_faction = [port for port in candidates if port.faction == ship.faction]
        preferred = same_faction or candidates
        preferred.sort(key=lambda port: math.hypot(port.x - home_port.x, port.y - home_port.y))
        nearby = preferred[:min(5, len(preferred))]
        patrol_ports = []
        if nearby:
            first = self.rng.choice(nearby[:min(3, len(nearby))])
            patrol_ports.append(first)
            remaining = [port for port in nearby if port.name != first.name]
            if remaining:
                second = self.rng.choice(remaining[:min(3, len(remaining))])
                patrol_ports.append(second)
        plan = [self.traffic_port_stop(home_port)]
        previous = home_port
        for port in patrol_ports:
            plan.append(self.patrol_sea_waypoint(previous, port))
            plan.append(self.traffic_port_stop(port))
            previous = port
        plan.append(self.patrol_sea_waypoint(previous, home_port))
        plan.append(self.traffic_port_stop(home_port))
        ship.route_plan = plan
        ship.route_index = 0
        ship.destination = home_port.name
        if state is not None:
            state["route_origin"] = home_port.name
            state["route_kind"] = "naval patrol"
            state["route_plan"] = [dict(stop) for stop in plan]

    def advance_traffic_route(self, ship, current_port=None):
        plan = getattr(ship, "route_plan", [])
        index = int(getattr(ship, "route_index", 0))
        if ship.route_kind == "naval patrol" and plan:
            ship.route_index = index + 1 if index + 1 < len(plan) else 1
        elif ship.route_kind == "merchant" and plan and index + 1 < len(plan):
            ship.route_index = index + 1
        elif ship.route_kind == "merchant" and current_port is not None:
            self.build_merchant_route(ship, current_port, exclude=getattr(ship, "destination", ""))
            ship.route_index = 1 if len(ship.route_plan) > 1 else 0
        elif ship.route_kind == "naval patrol" and current_port is not None:
            self.build_naval_patrol_route(ship, current_port)
            ship.route_index = 1 if len(ship.route_plan) > 1 else 0
        else:
            destination = self.choose_traffic_destination(getattr(current_port, "name", None))
            if destination is not None:
                ship.destination = destination.name
            ship.route_plan = []
            ship.route_index = 0
        next_stop = ship.route_plan[ship.route_index] if ship.route_plan and 0 <= ship.route_index < len(ship.route_plan) else None
        if next_stop:
            next_port = self.ports_by_name.get(str(next_stop.get("port", "")))
            if next_port is not None:
                ship.destination = next_port.name
            elif ship.route_kind == "naval patrol":
                next_port_stop = next((stop for stop in ship.route_plan[ship.route_index + 1:] if stop.get("port")), None)
                if next_port_stop:
                    ship.destination = str(next_port_stop["port"])

    def traffic_port_call_started(self, ship, port):
        if ship.route_kind == "merchant":
            self.unload_merchant_cargo(ship, port)
            if ship.route_index >= len(ship.route_plan) - 1:
                self.build_merchant_route(ship, port, exclude=getattr(ship, "destination", ""))
            next_stop = ship.route_plan[min(ship.route_index + 1, len(ship.route_plan) - 1)]
            next_port = self.ports_by_name.get(str(next_stop.get("port", "")))
            if next_port is not None:
                self.merchant_cargo_for_route(ship, port, next_port)

    def traffic_port_dwell(self, ship):
        if ship.role == "merchant":
            return self.rng.uniform(32.0, 68.0)
        if ship.role == "naval patrol":
            return self.rng.uniform(28.0, 56.0)
        if ship.role == "mail packet":
            return self.rng.uniform(10.0, 20.0)
        if ship.role == "whaler":
            return self.rng.uniform(42.0, 82.0)
        return self.rng.uniform(22.0, 42.0)

    def harbour_holding_position(self, port, ship):
        axis_x, axis_y = port.x - port.shore_x, port.y - port.shore_y
        length = max(1.0, math.hypot(axis_x, axis_y))
        axis_x, axis_y = axis_x / length, axis_y / length
        offset_seed = sum((index + 1) * ord(character) for index, character in enumerate(ship.name))
        side = (offset_seed % 7) - 3
        return port.x + axis_x * 260.0 - axis_y * side * 62.0, port.y + axis_y * 260.0 + axis_x * side * 62.0

    def ensure_traffic_route(self, ship):
        if ship.role not in {"merchant", "naval patrol"}:
            return
        if getattr(ship, "route_plan", None):
            return
        port = self.ports_by_name.get(ship.destination) or self.choose_traffic_destination()
        if port is None:
            return
        if ship.role == "merchant":
            ship.route_kind = "merchant"
            self.build_merchant_route(ship, port)
        else:
            ship.route_kind = "naval patrol"
            self.build_naval_patrol_route(ship, port)

