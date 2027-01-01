from ..common import *

STANDARD_ENEMY = "mission_enemy"
RACE_LOST = "Somebody else was first home."
RACING_ROLE = "mail packet"
COMPANY_ROLE = "merchant"
SIGHTED_AT = 1300.0


class MissionShipsMixin:
    """The ships that come with a mission: enemies, company, ships with errands of their own, and rivals in a race."""

    def spawn_mission_ships(self, mission, progress):
        self.spawn_mission_support_fleet(mission)
        if mission.enemies or mission.is_battle:
            progress.ships_spawned = self.spawn_mission_fleet(mission)
        for ship in (*mission.side("company"), *mission.side("racer")):
            self.spawn_mission_company(mission, ship)

    def mission_support_roster(self, mission):
        """Ships that sail with the player. Battles in the main story are given some if their author named none."""
        authored = [(ship.name, ship.ship_class, ship.attributes, self.scaled_stops(ship.stops)) for ship in mission.side("support")]
        if authored or not mission.is_battle or mission.category != "main":
            return authored
        pay = self.mission_reward(mission)
        tier = next(tier for tier in MISSION_SUPPORT_CONFIG["main_campaign_reward_tiers"] if tier.get("reward_below") is None or pay < tier["reward_below"])
        count = min(tier["maximum_count"], max(tier["minimum_count"], len(mission.enemies) + tier["target_count_bonus"]))
        return [("", ship_type, [], []) for ship_type in tier["ship_types"][:count]]

    def unused_ship_name(self, wanted=""):
        """The name asked for, unless there is a ship of that name about already."""
        afloat = any(ship.name == wanted for ship in (*self.fleet, *self.pirates, *self.traffic_ships))
        name = generate_ship_name(self.rng, self.used_ship_names) if afloat or not wanted else wanted
        self.used_ship_names.add(name)
        return name

    def spawn_mission_support_fleet(self, mission):
        roster = self.mission_support_roster(mission)
        if not roster or any(ship.mission_support_for == mission.mission_id for ship in self.fleet):
            return []
        original_count = len(self.active_fleet_entries())
        spawned = []
        for offset, (authored_name, ship_type, attributes, stops) in enumerate(roster):
            name = self.unused_ship_name(authored_name)
            quality = roll_ship_quality(self.rng)
            maximum_hull = max(1, int(round(SHIP_CLASSES[ship_type]["hull"] * ship_hull_quality(quality))))
            x, y = self.fleet_formation_target(original_count + offset, original_count + len(roster), "follow")
            x, y = self.find_safe_water_position(x, y, clearance=SHIP_COLLISION_RADII.get(ship_type, 32.0) + 24.0) or (x, y)
            support = FleetShip(name, ship_type, x, y, self.ship_heading, max(1, int(round(maximum_hull * 0.90))), maximum_hull, quality=quality)
            support.mission_support_for = mission.mission_id
            support.give_attributes(attributes or ["fighting"])
            support.customisation["cannon_type"] = roll_npc_cannon_type(self.rng, ship_type, "naval patrol")
            support.cannon_loadout = default_cannon_loadout(ship_type, support.customisation["cannon_type"], support.upgrades.get("cannons", 0))
            support.anchor_x, support.anchor_y = x, y
            support.cooldown = self.rng.uniform(0.5, 1.2)
            if stops:
                self.give_orders(support, "sail_to", stops=stops)
            self.fleet.append(support)
            spawned.append(support)
        names = ", ".join(ship.name for ship in spawned)
        self.add_journal(f"Sailing with us for {mission.name}: {names}.")
        self.toast_message(f"{names} will sail with you.", 6.0)
        return spawned

    def remove_mission_support_fleet(self, mission_id):
        departing = [ship for ship in self.fleet if ship.mission_support_for == mission_id]
        if departing:
            self.fleet = [ship for ship in self.fleet if ship.mission_support_for != mission_id]
            self.toast_message(f"{', '.join(ship.name for ship in departing)} {'goes her' if len(departing) == 1 else 'go their'} own way.", 4.0)

    def spawn_mission_fleet(self, mission):
        """Put a mission's enemies where they are waiting. True if there was room for all of them."""
        wanted = mission.enemies
        existing = {pirate.name for pirate in self.pirates if not pirate.dead and pirate.mission_id == mission.mission_id and pirate.objective_target}
        spawned = []
        for index, enemy in enumerate(wanted):
            position = self.mission_spawn_position(mission, index, len(wanted))
            if position is None or enemy.name in existing:
                continue
            x, y = position
            name = self.unused_ship_name(enemy.name)
            ship_type = enemy.ship_class or self.rng.choice(SHIP_SPAWN_POOLS[STANDARD_ENEMY])
            stats = SHIP_CLASSES[ship_type]
            quality = roll_ship_quality(self.rng)
            hull = max(6, int(round(stats["hull"] / 17.0 * ship_hull_quality(quality))))
            pirate_faction = FACTION_SETTINGS["PIRATE_FACTION"]
            pirate = PirateShip(
                name, x, y, math.degrees(math.atan2(self.ship_y - y, self.ship_x - x)) % 360.0,
                hull=hull, max_hull=hull, side_choice=self.rng.choice([-1, 1]), wander=self.rng.random() * 6.0,
                mission_id=mission.mission_id, objective_target=mission.is_battle, ship_type=ship_type,
                gun_count=min(10, max_broadside_guns(ship_type)), reload_seconds=float(stats["reload"]),
                cannon_type=roll_npc_cannon_type(self.rng, ship_type, pirate_faction if mission.enemy_faction == pirate_faction else "naval patrol"),
                quality=quality, faction=mission.enemy_faction, scripted_mission_target=True, post=[x, y],
            )
            pirate.give_attributes(enemy.attributes or attributes_for_role(self.rng, "mission enemy"))
            if enemy.stops:
                self.give_orders(pirate, "sail_to", stops=self.scaled_stops(enemy.stops))
            self.pirates.append(pirate)
            spawned.append(pirate)
        complete = len(spawned) + len(existing) >= len(wanted)
        place = mission.battlefield or "these waters"
        if spawned:
            self.toast_message(f"Sighted: {', '.join(ship.name for ship in spawned)}. The place is marked on your chart.", 6.0)
            self.add_journal(f"Reported near {place}: {', '.join(ship.name for ship in spawned)}.")
        if not complete:
            self.add_journal(f"Only {len(spawned)} of {len(wanted)} ships could be found room for near {place}.")
        return complete

    def spawn_mission_company(self, mission, ship):
        """A ship that goes about her own business, on her own course, for as long as the mission lasts."""
        racing = ship.side == "racer"
        stops = self.scaled_stops(ship.stops) or ([{"port": stop.port} for stop in mission.waypoints] + [{"port": mission.destination}] if racing else [])
        vessel = self.launch_scripted_ship(ship.name, ship.ship_class, ship.attitude or "friendly", ship.attributes or ["fleeing"], stops=stops,
                                           role=RACING_ROLE if racing else COMPANY_ROLE)
        vessel.mission_id = mission.mission_id
        vessel.racing = racing
        return vessel

    def launch_scripted_ship(self, name, ship_class, attitude="neutral", attributes=("fighting",), stops=(), near=None, role=COMPANY_ROLE, faction=""):
        """Put one ship to sea near the player, or near a place, with somewhere to go."""
        name = self.unused_ship_name(name)
        x, y = near or (self.place_in_sight() if attitude == "hostile" else self.place_beside_player(sum(ship.scripted for ship in self.traffic_ships)))
        x, y = self.find_safe_water_position(x, y, clearance=SHIP_COLLISION_RADII.get(ship_class, 32.0) + 30.0) or (x, y)
        quality = roll_ship_quality(self.rng)
        hull = max(4, int(round(SHIP_CLASSES[ship_class]["hull"] / 17.0 * ship_hull_quality(quality))))
        heading = self.ship_heading
        faction = faction or (FACTION_SETTINGS["PIRATE_FACTION"] if attitude == "hostile" else FACTION_SETTINGS["DEFAULT_FACTION"])
        if attitude == "hostile":
            vessel = PirateShip(name, x, y, heading, hull=hull, max_hull=hull, ship_type=ship_class, faction=faction, quality=quality,
                                side_choice=self.rng.choice([-1, 1]), gun_count=min(10, max_broadside_guns(ship_class)),
                                reload_seconds=float(SHIP_CLASSES[ship_class]["reload"]), cannon_type=roll_npc_cannon_type(self.rng, ship_class, faction), post=[x, y])
            self.pirates.append(vessel)
        else:
            vessel = TrafficShip(name, role, ship_class, x, y, heading, next((stop["port"] for stop in reversed(list(stops)) if "port" in stop), self.last_docked_port or ""),
                                 hull=hull, max_hull=hull, faction=faction, player_attitude=attitude, quality=quality,
                                 cannon_type=roll_npc_cannon_type(self.rng, ship_class, "merchant"))
            self.traffic_ships.append(vessel)
        vessel.give_attributes(parse_attributes(attributes, ("fighting",)))
        self.change_attitude(vessel, attitude)
        vessel.scripted = True
        if stops:
            self.give_orders(vessel, "sail_to", stops=list(stops))
        return vessel

    def place_in_sight(self):
        """Near enough to be seen from the deck, and far enough off to do something about it."""
        bearing = self.rng.uniform(0.0, math.tau)
        return self.ship_x + math.cos(bearing) * SIGHTED_AT, self.ship_y + math.sin(bearing) * SIGHTED_AT

    def place_beside_player(self, index):
        """Somewhere close by: off the harbour mouth if the ship is berthed, and abeam of her at sea."""
        port = self.ports_by_name.get(self.docked_port or "")
        row, side = index // 4, index % 4 - 1.5
        if port is not None:
            layout = self.harbour_layouts[port.name]
            out = layout.end_distance + 150.0 + row * 120.0
            return (port.shore_x + layout.axis[0] * out + layout.perpendicular[0] * side * 120.0,
                    port.shore_y + layout.axis[1] * out + layout.perpendicular[1] * side * 120.0)
        angle = math.radians(self.ship_heading + 90.0)
        return self.ship_x + math.cos(angle) * (side * 130.0 + math.copysign(60.0, side)), self.ship_y + math.sin(angle) * (side * 130.0 + math.copysign(60.0, side)) + row * 120.0

    def release_mission_company(self, owner_id):
        """When a mission or a job is over, its ships become ordinary ones, and finish their voyages like anybody else."""
        for ship in self.traffic_ships:
            if ship.mission_id == owner_id:
                ship.mission_id = ""
                ship.racing = ship.scripted = False
                if ship.orders.get("arrived"):
                    ship.orders = {}

    def mission_company(self, owner_id):
        return [ship for ship in self.traffic_ships if ship.mission_id == owner_id and ship.hull > 0 and not ship.sinking]

    def racers_for(self, owner_id):
        return [ship for ship in self.mission_company(owner_id) if ship.racing]

    def distance_still_to_sail(self, x, y, places):
        points = [(x, y), *places]
        return sum(math.dist(start, end) for start, end in zip(points, points[1:]))

    def racer_distance(self, ship):
        return 0.0 if ship.orders.get("arrived") else self.distance_still_to_sail(ship.x, ship.y, self.stops_ahead(ship))

    def player_race_distance(self, owner_id):
        """How far the player has still to sail in a race, whether it is a mission or a job."""
        mission = self.find_event_mission(owner_id)
        progress = self.mission_progress(mission)
        if progress is not None:
            names = [stop.port for stop in mission.waypoints[progress.waypoint_index:]] + [mission.destination]
        else:
            job = next((job for job in self.active_day_jobs if job.job_id == owner_id), None)
            names = [job.destination] if job else []
        ports = [self.ports_by_name[name] for name in names if name in self.ports_by_name]
        return self.distance_still_to_sail(self.ship_x, self.ship_y, [(port.x, port.y) for port in ports])

    def race_position(self, owner_id):
        """(the player's place, how many are in it), or None if this is not a race."""
        racers = self.racers_for(owner_id)
        if not racers:
            return None
        distance = self.player_race_distance(owner_id)
        return 1 + sum(ship.orders.get("arrived", False) or self.racer_distance(ship) < distance for ship in racers), len(racers) + 1

    def race_note(self, mission):
        position = self.race_position(mission.mission_id)
        return f"You are {self.ordinal(position[0])} of {position[1]}. " if position else ""

    def race_place_text(self, mission):
        progress = self.mission_progress(mission)
        position = self.race_position(mission.mission_id)
        return self.ordinal(progress.race_place if progress and progress.race_place else position[0] if position else 1)

    def race_leader_name(self, mission):
        racers = self.racers_for(mission.mission_id)
        leader = min(racers, key=self.racer_distance, default=None)
        return leader.name if leader else "nobody"

    @staticmethod
    def ordinal(number):
        return {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth"}.get(number, f"{number}th")

    def finish_race(self, mission, progress):
        """The player has come home. Settle the placings, if there were any."""
        if progress.race_place or not mission.side("racer"):
            return
        ahead = sum(ship.orders.get("arrived", False) for ship in self.racers_for(mission.mission_id))
        progress.race_place = 1 + ahead
        won = progress.race_place == 1
        self.add_journal(f"{mission.name}: finished {self.ordinal(progress.race_place)} of {len(mission.side('racer')) + 1}.")
        self.dispatch_mission_trigger("race_finished", {"mission": mission.title, "name": mission.name, "amount": progress.race_place, "won": won})
        self.play_scene(mission, "race_won" if won else "race_lost")
        race = mission.objective("race")
        if race is not None:
            if won or race.optional:
                self.check_objectives(mission)
            else:
                self.fail_mission(mission, RACE_LOST)
