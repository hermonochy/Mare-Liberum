from ..common import *

PACES = {"urgent": 1.0, "steady": 0.65, "leisurely": 0.35}
RACING_PRESS = 0.85
ARRIVING_AT_PORT = 150.0
ARRIVING_AT_SEA = 170.0
CALL_SECONDS = 7.0
KEEPING_COMPANY = 190.0
ALONGSIDE = 95.0
SCATTER_DISTANCE = 2600.0
SAFE_DISTANCE = 2300.0
RACE_STAGGER = 9000.0
ATTACK_BEGINS = 620.0
HARBOUR_SPEED = 80.0
NOTICED_WITHIN = 2200.0
ORDER_WORDS = {
    "sail_to": "making for {place}", "follow": "following {ship}", "attack": "attacking {ship}", "repair": "going to help {ship}",
    "flee": "getting away", "scatter": "scattering", "hold": "holding her position", "moored": "lying in {place} until you come", "clearing": "coming out of {place}",
}


class OrdersMixin:
    """Orders that take a ship somewhere of her own: to a port, after another ship, or out of the way.

    The player, a mission script or a job can give them, and any ship can carry them out.
    """

    def give_orders(self, ship, kind, *, stops=(), other="", pace="", announce=False):
        """Replace whatever this ship was told before. True if she can do it.

        A ship on her way somewhere goes on with that afterwards, unless she is sent somewhere else."""
        errand = ship.orders if ship.orders.get("kind") == "sail_to" and not ship.orders.get("arrived") else ship.orders.get("then")
        if kind == "resume":
            ship.orders = {}
        elif kind == "sail_to":
            places = [dict(stop) for stop in stops if "x" in stop or stop.get("port") in self.ports_by_name]
            if not places:
                return False
            ship.orders = {"kind": kind, "stops": places, "index": 0}
        elif kind in {"follow", "attack", "repair"}:
            if not other:
                return False
            ship.orders = {"kind": kind, "ship": other}
        elif kind in {"flee", "scatter"}:
            bearing = self.rng.uniform(0.0, 360.0) if kind == "scatter" else self.bearing_to_safety(ship, other)
            reach = SCATTER_DISTANCE if kind == "scatter" else SAFE_DISTANCE
            x, y = ship.x + math.cos(math.radians(bearing)) * reach, ship.y + math.sin(math.radians(bearing)) * reach
            x, y = self.find_safe_water_position(clamp(x, 200.0, WORLD_WIDTH - 200.0), clamp(y, 200.0, WORLD_HEIGHT - 200.0)) or (ship.x, ship.y)
            ship.orders = {"kind": kind, "stops": [{"x": x, "y": y}], "index": 0, "ship": other}
            pace = pace or "urgent"
        elif kind == "hold":
            ship.orders = {"kind": kind, "x": ship.x, "y": ship.y}
        else:
            return False
        if ship.orders and pace:
            ship.orders["pace"] = pace
        if errand and kind not in {"resume", "sail_to"}:
            ship.orders["then"] = errand
        if isinstance(ship, TrafficShip):
            if ship.berth_port in self.ports_by_name and ship.port_dwell > 0.0:
                ship.x, ship.y = self.harbour_holding_position(self.ports_by_name[ship.berth_port], ship)
            ship.berth_port, ship.berth_slot, ship.port_dwell, ship.route_wait, ship.port_queue_wait = "", -1, 0.0, 0.0, 0.0
        self.invalidate_navigation_route(ship)
        if kind != "resume" or announce:
            self.dispatch_mission_trigger("order_given", {"name": ship.name, "order": kind, "ship": other})
        if announce:
            self.toast_message(f"{ship.name}: {self.order_words(ship) or 'back in company'}.", 3.2)
        return True

    def finish_orders(self, ship):
        ship.orders = ship.orders.get("then", {})
        self.invalidate_navigation_route(ship)

    def order_words(self, ship):
        """What she is doing, in a few words, or an empty string if nobody has told her anything in particular."""
        orders = ship.orders
        if not orders:
            return ""
        stop = orders["stops"][min(orders["index"], len(orders["stops"]) - 1)] if orders.get("stops") else orders
        return ORDER_WORDS[orders["kind"]].format(place=stop.get("port", "the marked water"), ship=self.ship_called(orders.get("ship", "")))

    def ship_called(self, name):
        return "you" if name in {"player", "__player__"} else name or "nobody"

    def vessel_named(self, name):
        if name in {"player", "__player__", self.player_ship_name}:
            return self
        return next((ship for ship in (*self.fleet, *self.traffic_ships, *self.pirates) if ship.name == name and ship.hull > 0 and not ship.sinking), None)

    def bearing_to_safety(self, ship, other):
        threat = self.vessel_named(other) if other else None
        if threat is None:
            foes = self.traffic_ships if isinstance(ship, PirateShip) else self.pirates
            threat = min((foe for foe in foes if foe.hull > 0 and foe is not ship), key=lambda foe: self.distance_between(ship, foe), default=None)
        if threat is None:
            return ship.heading
        x, y = self._battle_target_position(threat)
        return math.degrees(math.atan2(ship.y - y, ship.x - x))

    def press_of(self, ship):
        """The share of her canvas she carries when left to herself: what her orders say, or else what she is like."""
        named = "urgent" if getattr(ship, "running_from", "") else ship.orders.get("pace") or next((pace for pace in PACES if ship.has(pace)), "")
        if getattr(ship, "racing", False):
            lead = self.player_race_distance(ship.mission_id) - self.racer_distance(ship)
            return clamp(RACING_PRESS - lead / RACE_STAGGER, 0.4, 1.0)
        return PACES[named] if named else TRAFFIC_ROLES.get(getattr(ship, "role", ""), {}).get("sail", PACES["steady"])

    def stop_position(self, stop):
        port = self.ports_by_name.get(stop.get("port", ""))
        return (port.x, port.y) if port else (float(stop.get("x", self.ship_x)), float(stop.get("y", self.ship_y)))

    def stops_ahead(self, ship):
        orders = ship.orders.get("then") or ship.orders
        return [self.stop_position(stop) for stop in orders.get("stops", [])[orders.get("index", 0):]]

    def ordered_point(self, ship, dt):
        """Where her orders take her next, or None if they are finished with."""
        orders = ship.orders
        kind = orders["kind"]
        if kind in {"sail_to", "flee", "scatter"}:
            return self.next_stop_for(ship, dt)
        if kind == "hold":
            return orders["x"], orders["y"]
        other = self.vessel_named(orders["ship"])
        if other is None or other is ship:
            self.finish_orders(ship)
            return None
        if kind == "repair":
            return self.go_and_repair(ship, other)
        if kind == "follow":
            heading = math.radians(other.heading)
            return other.x - math.cos(heading) * KEEPING_COMPANY, other.y - math.sin(heading) * KEEPING_COMPANY
        return other.x, other.y

    def next_stop_for(self, ship, dt):
        orders = ship.orders
        stop = orders["stops"][orders["index"]]
        x, y = self.harbour_holding_position(self.ports_by_name[stop["port"]], ship) if stop.get("port") in self.ports_by_name else self.stop_position(stop)
        if math.hypot(x - ship.x, y - ship.y) > (ARRIVING_AT_PORT if "port" in stop else ARRIVING_AT_SEA):
            return x, y
        final = orders["index"] + 1 >= len(orders["stops"])
        if "port" in stop and not final and orders.get("called", 0.0) < CALL_SECONDS:
            orders["called"] = orders.get("called", 0.0) + dt
            return ship.x, ship.y
        self.report_arrival(ship, stop, final)
        orders["called"] = 0.0
        if not final:
            orders["index"] += 1
        elif orders["kind"] == "sail_to":
            orders["arrived"] = True
            self.settle_arrival(ship, stop)
        else:
            self.finish_orders(ship)
        return x, y

    def report_arrival(self, ship, stop, final):
        owner = getattr(ship, "mission_id", "") or getattr(ship, "mission_support_for", "")
        mission = self.find_event_mission(owner) if owner else None
        progress = self.mission_progress(mission)
        if progress is not None and final and ship.name not in progress.arrivals:
            progress.arrivals.append(ship.name)
        self.dispatch_mission_trigger("ship_arrived", {
            "name": ship.name, "port": stop.get("port", ""), "ship_class": ship.ship_type, "final": final,
            "mission": mission.title if mission else "", "x": ship.x, "y": ship.y,
        })
        if "port" in stop and (owner or ship in self.fleet):
            self.toast_message(f"{ship.name} has {'come into' if final else 'called at'} {stop['port']}.", 3.6)
        self.note_job_ship_arrival(ship, final)

    def settle_arrival(self, ship, stop):
        """Your own ships go into harbour and wait there for you. Ships with a mission lie in the berth until it is over,
        and the rest go back to their own affairs."""
        port = self.ports_by_name.get(stop.get("port", ""))
        if ship in self.fleet:
            if port is None:
                self.give_orders(ship, "hold")
            elif not ship.mission_support_for:
                self.moor(ship, port)
        elif isinstance(ship, TrafficShip):
            if port is not None:
                self.bring_into_berth(ship, port)
            if not ship.mission_id:
                ship.orders, ship.scripted = {}, False
        elif not ship.mission_id:
            ship.orders, ship.post = {}, [ship.x, ship.y]

    def bring_into_berth(self, ship, port):
        """Put her in a free berth, or off the harbour mouth if there is only one left and the player may want it."""
        slot = self.spare_berth(port)
        ship.vx = ship.vy = 0.0
        ship.destination = port.name
        if slot is None:
            ship.x, ship.y = self.harbour_holding_position(port, ship)
        else:
            ship.berth_port, ship.berth_slot, ship.port_dwell = port.name, slot, 20.0
            ship.x, ship.y, ship.heading = self.berth_pose(port, slot)

    def spare_berth(self, port):
        taken = self.occupied_harbour_slots(port)
        free = [slot for slot in self.berth_slots(port) if slot not in taken]
        return free[0] if len(free) > 1 else None

    def moor(self, ship, port):
        """Make one of your own ships fast in a berth. She stays there, in commission, until you have come in and go out again."""
        slot = self.spare_berth(port)
        ship.orders = {"kind": "moored", "port": port.name, "slot": slot}
        ship.vx = ship.vy = 0.0
        if slot is None:
            ship.x, ship.y = self.harbour_holding_position(port, ship)
        else:
            ship.x, ship.y, ship.heading = self.berth_pose(port, slot)
        self.add_journal(f"{ship.name} is lying at {port.name}, and will leave with us when we do.")

    def is_moored(self, ship, port_name=""):
        orders = getattr(ship, "orders", None) or {}
        return orders.get("kind") == "moored" and port_name in ("", orders["port"])

    def cast_off_together(self, port):
        """The ships that have been waiting here go out with the flagship."""
        waiting = [ship for ship in self.fleet if self.is_moored(ship, port.name)]
        for ship in waiting:
            ship.heading = self.way_out(port, ship.x, ship.y)
            ship.orders = {"kind": "clearing", "port": port.name}
        return waiting

    def clear_harbour(self, ship, dt):
        """Sail out between the walls before taking up a station. False once there is open water all round."""
        port = self.ports_by_name.get(ship.orders["port"])
        if port is None or self.is_clear_of_harbour(port, ship.x, ship.y):
            self.finish_orders(ship)
            return False
        ship._open_water = (None, 0.0)
        self.steer(ship, self.way_out(port, ship.x, ship.y), dt, speed=HARBOUR_SPEED)
        return True

    def go_and_repair(self, ship, other):
        """Lie alongside a crippled ship and get her moving again."""
        if not self.ship_is_disabled(other):
            self.finish_orders(ship)
            return None
        x, y = self._battle_target_position(other)
        side = math.radians((self.ship_heading if other is self else other.heading) + 90.0)
        x, y = x + math.cos(side) * 78.0, y + math.sin(side) * 78.0
        if math.hypot(x - ship.x, y - ship.y) <= ALONGSIDE and math.hypot(ship.vx, ship.vy) <= 34.0:
            self.patch_up(other, ship.name)
            self.finish_orders(ship)
            return None
        return x, y

    def patch_up(self, vessel, helper=""):
        """Enough carpentry to steer by. Real repairs need a harbour."""
        share = float(self.boarding_settings().get("npc_rescue_hull_fraction", 0.20))
        if vessel is self:
            self.player_hull = min(self.player_max_hull, max(self.player_hull, math.ceil(self.player_max_hull * share)))
            self.player_disabled, self.player_disabled_heading = False, None
            name = self.player_ship_name
        else:
            vessel.hull = min(vessel.max_hull, max(vessel.hull, math.ceil(vessel.max_hull * share)))
            vessel.disabled, vessel.disabled_heading = False, None
            name = vessel.name
        if helper and self.distance_between(self.vessel_named(helper) or vessel, self) < NOTICED_WITHIN:
            whom = "your ship" if vessel is self else name
            self.toast_message(f"{helper} has come alongside {whom} and got her moving again. She still needs a harbour.", 5.0)
        self.dispatch_mission_trigger("repaired", {"name": name, "helper": helper, "flagship": vessel is self, "where": "at sea"})

    def minds_her_errand(self, ship):
        """Whether her orders leave her no time for other people's quarrels."""
        orders = getattr(ship, "orders", None)
        if not orders:
            return False
        return orders["kind"] in {"flee", "scatter", "repair"} or "urgent" in {orders.get("pace"), *ship.attributes} or ship.has("fleeing")

    def foe_under_orders(self, ship, foe):
        """Whom she should be fighting, given what she has been told and whom she would choose for herself."""
        if ship.orders.get("kind") == "attack":
            target = self.vessel_named(ship.orders["ship"])
            if target is not None and self.distance_between(ship, target) < ATTACK_BEGINS * 2:
                return "__player__" if target is self else target.name
        return "" if self.minds_her_errand(ship) else foe

    def stands_to_fight(self, ship):
        """Whether there is an enemy close enough that she will see to him before getting on with her errand."""
        if self.minds_her_errand(ship):
            return False
        if isinstance(ship, PirateShip):
            return bool(ship.npc_target_name)
        if isinstance(ship, TrafficShip):
            return bool(ship.combat_target_name)
        return self.escort_order(ship) != "hold_fire" and any(
            pirate.npc_target_name == ship.name and not pirate.dead and self.distance_between(ship, pirate) < 900.0 for pirate in self.pirates)

    def carry_out_orders(self, ship, dt):
        """Sail a ship on her own errand for one step. False if she is to be handled in the ordinary way."""
        if not ship.orders:
            return False
        kind = ship.orders["kind"]
        if kind == "clearing":
            return self.clear_harbour(ship, dt)
        if kind == "moored" and ship.orders["port"] not in self.ports_by_name:
            self.finish_orders(ship)
            return False
        if kind == "moored" or ship.orders.get("arrived"):
            ship.vx = ship.vy = 0.0
            return True
        if kind != "attack" and self.stands_to_fight(ship):
            return False
        target = self.ordered_point(ship, dt)
        if target is None:
            return False
        distance = math.dist(target, (ship.x, ship.y))
        if kind == "attack" and distance < ATTACK_BEGINS:
            return False
        if kind == "follow":
            self.keep_station(ship, *target, self.vessel_named(ship.orders["ship"]), dt)
            return True
        easing = 14.0 + distance * (0.34 if kind in {"hold", "repair"} else 0.9)
        self.make_for(ship, *self.next_mark(ship, *target), dt, self.press_of(ship), min(easing, self.quarry_speed_limit(ship)))
        return True

    def ships_answering_to(self, who, mission=None):
        """The ships a script or a player means by a name, a fleet, "escorts", "convoy" or "enemies"."""
        wanted, owner = str(who), mission.mission_id if mission else ""
        if wanted in {"escorts", "fleet"}:
            return [ship for _, ship in self.personal_fleet_entries() if ship.hull > 0 and not ship.parked_port]
        if wanted == "convoy":
            return [ship for ship in (*self.fleet, *self.traffic_ships) if owner and owner in {getattr(ship, "mission_support_for", ""), getattr(ship, "mission_id", "")} and ship.hull > 0]
        if wanted == "enemies":
            return [ship for ship in self.pirates if ship.hull > 0 and not ship.dead and owner and ship.mission_id == owner]
        return [ship for ship in (*self.fleet, *self.traffic_ships, *self.pirates) if ship.hull > 0 and (ship.name == wanted or getattr(ship, "fleet_id", "") == wanted)]
