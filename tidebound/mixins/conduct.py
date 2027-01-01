from collections import namedtuple

from ..common import *
from ..sailing import Course

SIGHT = 2000.0
AGGRESSIVE_REACH = 1700.0
DEFENSIVE_REACH = 950.0
ESCORT_REACH = 1250.0
CASUAL_REACH = 1160.0
FLIGHT_STARTS = 1350.0
FLIGHT_ENDS = 1950.0
CORNERED = 420.0
GUARD_RADIUS = 1500.0
HUNTING_RANGE = 6000.0
REPORT_RANGE = 7000.0
PLAYER_REPORT_RANGE = 2600.0
QUARRY_SPEED = 0.58
PURSUIT_RANGE = 2600.0
SHAKEN_OFF_AFTER = 10.0
CLOSING_SPEED = 22.0
OUT_OF_GUNSHOT = 820.0
LONG_SHOT = 660.0
GUN_RANGE = 460.0
FIGHTING_SPEED = 62.0

Sighting = namedtuple("Sighting", "name ship distance score threat")


class ConductMixin:
    """How other captains decide whom to fight, whom to run from, and where to go looking."""

    def pursuers(self):
        """Ships that are after the player and close enough to worry about."""
        if self.docked_port:
            return []
        after = [ship for ship in self.pirates if not ship.dead and ship.npc_target_name == "__player__"]
        after += [ship for ship in self.pirates if not ship.dead and ship.has("hunting") and ship not in after and not ship.npc_target_name]
        after += [ship for ship in self.traffic_ships if ship.combat_target_name == "__player__"]
        return [ship for ship in after if ship.hull > 0 and not ship.disabled and not ship.retreating and self.distance_between(ship, self) <= PURSUIT_RANGE]

    def watch_pursuit(self, dt):
        """Notice when somebody begins to chase the player, and when they have all been shaken off."""
        chasing = self.pursuers()
        if chasing:
            if not self.pursued_by:
                self.dispatch_mission_trigger("pursued", {"name": chasing[0].name, "ship_class": chasing[0].ship_type, "faction": chasing[0].faction, "count": len(chasing)})
            self.pursued_by = list(dict.fromkeys([*self.pursued_by, *(ship.name for ship in chasing)]))
            self.clear_water = 0.0
        elif self.pursued_by:
            self.clear_water += dt
            if self.clear_water >= SHAKEN_OFF_AFTER:
                self.shake_off_pursuit()

    def shake_off_pursuit(self):
        """Nobody is in sight astern any more. It only counts as an escape if they are still afloat to be escaped from."""
        escaped = [name for name in self.pursued_by if any(ship.name == name and ship.hull > 0 and not ship.disabled for ship in (*self.pirates, *self.traffic_ships))]
        self.pursued_by, self.clear_water = [], 0.0
        if escaped:
            self.dispatch_mission_trigger("escaped", {"name": escaped[0], "names": escaped, "count": len(escaped)})

    def assign_npc_battle_targets(self):
        pirates = [ship for ship in self.pirates if self.fit_to_fight(ship) and not ship.dead]
        player_side = self.player_side_afloat()
        crowding, squadron_choice = {}, {}
        for pirate in self.pirates:
            if pirate.dead or not self.fit_to_fight(pirate):
                pirate.npc_target_name = pirate.running_from = ""
                continue
            foe = self.stay_with_opponent(pirate, self.choose_foe(pirate, self.foes_of_pirate(pirate, pirates, player_side, crowding, squadron_choice)))
            pirate.npc_target_name = self.foe_under_orders(pirate, foe)
            if pirate.npc_target_name in player_side:
                crowding[pirate.npc_target_name] = crowding.get(pirate.npc_target_name, 0) + 1
                if pirate.fleet_id:
                    squadron_choice.setdefault(pirate.fleet_id, pirate.npc_target_name)
        for ship in self.traffic_ships:
            if self.fit_to_fight(ship):
                ship.combat_target_name = self.foe_under_orders(ship, self.stay_with_opponent(ship, self.choose_foe(ship, self.foes_of_traffic(ship, pirates, player_side))))
            else:
                ship.combat_target_name = ship.running_from = ""

    def stay_with_opponent(self, ship, foe):
        """Nobody turns away to another enemy in the middle of a broadside."""
        opponent = self.opponent_of(ship)
        if opponent is None or ship.running_from:
            return foe
        return "__player__" if opponent is self else opponent.name

    def fit_to_fight(self, ship):
        return ship.hull > 0 and not ship.sinking and not self.ship_is_disabled(ship)

    def player_side_afloat(self):
        """The flagship and her escorts by name, leaving out any that are in harbour or helpless."""
        if self.docked_port or self.player_sinking_active or self.player_lost:
            return {}
        side = {} if self.ship_is_disabled(self) or self.in_boat() else {"__player__": self}
        side.update((escort.name, escort) for escort in self.fleet if self.fit_to_fight(escort) and not escort.parked_port and not self.is_moored(escort))
        return side

    def foes_of_pirate(self, pirate, pirates, player_side, crowding, squadron_choice):
        sightings = []
        standing = self.faction_standing(FACTION_SETTINGS["PIRATE_FACTION"])
        friendly = pirate.player_attitude == "friendly" and not pirate.player_provoked
        made_peace = pirate.attitude_settled and not pirate.player_provoked
        if not friendly and not made_peace and (standing < 30 or pirate.player_provoked or pirate.objective_target):
            grudge = pirate.player_provoked or pirate.player_attitude == "hostile" or pirate.has("hunting")
            for name, vessel in player_side.items():
                squadron = "" if vessel is self else vessel.mission_support_for
                if squadron and not (pirate.objective_target and pirate.mission_id == squadron):
                    continue
                distance = self.distance_between(pirate, vessel)
                if not grudge and distance > CASUAL_REACH:
                    continue
                score = distance + crowding.get(name, 0) * 460.0 + (115.0 if vessel is self else 0.0)
                score -= 900.0 if grudge else 0.0
                score -= 160.0 if squadron_choice.get(pirate.fleet_id) == name else 0.0
                sightings.append(Sighting(name, vessel, distance, score, True))
        for ship in self.others_near(pirate, "traffic", self.traffic_ships):
            if self.fit_to_fight(ship) and self.pirate_is_against(pirate, ship):
                distance = self.distance_between(pirate, ship)
                score = distance * (0.78 if ship.has("aggressive") else 1.0) - (220.0 if self.is_her_mark(pirate, ship) else 0.0)
                sightings.append(Sighting(ship.name, ship, distance, score, ship.has("aggressive") or ship.combat_target_name == pirate.name))
        if friendly or pirate.event_id or pirate.mission_target:
            for other in pirates:
                if self.pirate_is_against(pirate, other):
                    distance = self.distance_between(pirate, other)
                    sightings.append(Sighting(other.name, other, distance, distance, True))
        return [sighting for sighting in sightings if sighting.distance <= SIGHT]

    def foes_of_traffic(self, ship, pirates, player_side):
        sightings = []
        if ship.hostile_to_player and "__player__" in player_side:
            distance = self.distance_between(ship, self)
            sightings.append(Sighting("__player__", self, distance, distance - 400.0, True))
        for pirate in self.others_near(ship, "pirate", pirates):
            if not pirate.dead and self.fit_to_fight(pirate) and self.traffic_is_against(ship, pirate):
                distance = self.distance_between(ship, pirate)
                sightings.append(Sighting(pirate.name, pirate, distance, distance, pirate.has("aggressive") or pirate.npc_target_name == ship.name))
        return [sighting for sighting in sightings if sighting.distance <= SIGHT]

    def others_near(self, vessel, kind, everyone):
        nearby = self.nearby_npc_spatial_entries(vessel.x, vessel.y, SIGHT)
        return everyone if nearby is None else [other for group, other in nearby if group == kind]

    def pirate_is_against(self, pirate, other):
        if other is pirate or other.retreating or (pirate.fleet_id and other.fleet_id == pirate.fleet_id):
            return False
        if self.is_her_mark(pirate, other):
            return True
        friendly = pirate.player_attitude == "friendly" and not pirate.player_provoked
        if isinstance(other, PirateShip):
            return friendly != (other.player_attitude == "friendly" and not other.player_provoked)
        if friendly:
            return other.hostile_to_player
        return other.role != "fishing" and other.faction != pirate.faction

    def traffic_is_against(self, ship, pirate):
        if pirate.faction == ship.faction or (pirate.player_attitude == "friendly" and not pirate.player_provoked and not ship.hostile_to_player):
            return False
        return not pirate.objective_target or self.is_wanted(pirate)

    def is_her_mark(self, pirate, other):
        """Whether a mission script named this ship, or a side she is on, as the target."""
        mark = pirate.mission_target.strip().lower()
        if not mark:
            return False
        hostile = other.player_attitude == "hostile" or getattr(other, "hostile_to_player", False)
        return mark in {
            other.name.lower(), other.faction.lower(), other.fleet_id.lower(), getattr(other, "role", "").lower() or None,
            "hostile" if hostile else "friendly", "enemy" if hostile else None,
        }

    def is_wanted(self, vessel):
        """Whether dealing with this ship is part of a job the player has taken on."""
        if not getattr(vessel, "objective_target", False):
            return False
        if vessel.mission_id in self.missions_in_hand:
            return True
        return any(job.kind == "bounty" and job.target_event_id and job.target_event_id == vessel.event_id for job in self.active_day_jobs)

    def choose_foe(self, vessel, sightings):
        """The name of the ship she means to fight, if any. Sets running_from when she would sooner get away."""
        was_running = bool(vessel.running_from)
        vessel.running_from = ""
        if vessel.retreating or not sightings:
            return ""
        if vessel.has("fleeing"):
            threat = min((sighting for sighting in sightings if sighting.threat), key=lambda sighting: sighting.distance, default=None)
            alarmed = threat is not None and threat.distance <= (FLIGHT_ENDS if was_running else FLIGHT_STARTS)
            if alarmed and not self.likes_the_odds(vessel, threat.ship, was_running):
                vessel.running_from = threat.name
                return threat.name if threat.distance <= CORNERED else ""
            if not vessel.has("fighting"):
                return ""
        within_reach = [sighting for sighting in sightings if self.will_go_for(vessel, sighting)]
        return min(within_reach, key=lambda sighting: sighting.score).name if within_reach else ""

    def will_go_for(self, vessel, sighting):
        if vessel.has("guarding") and getattr(vessel, "post", None):
            x, y = self._battle_target_position(sighting.ship)
            return math.hypot(x - vessel.post[0], y - vessel.post[1]) <= GUARD_RADIUS
        if vessel.has("aggressive") or (vessel.player_provoked and sighting.ship is self):
            return sighting.distance <= AGGRESSIVE_REACH
        return sighting.distance <= (ESCORT_REACH if vessel.has("escort") else DEFENSIVE_REACH)

    def likes_the_odds(self, vessel, foe, was_running):
        if not vessel.has("fighting"):
            return False
        return self.strength_beside(vessel) >= self.strength_beside(foe) * (1.25 if was_running else 0.9)

    def strength_beside(self, vessel):
        if vessel is self or isinstance(vessel, FleetShip):
            return self.player_fleet_power()
        companions = self.fleet_members(vessel) if vessel.fleet_id else self.mission_companions(vessel)
        return sum(
            self.vessel_combat_power(SHIP_CLASSES[ship.ship_type]["hull"], SHIP_CLASSES[ship.ship_type]["guns"], ship.hull / max(1, ship.max_hull))
            for ship in companions if self.distance_between(vessel, ship) <= SIGHT
        )

    def mission_companions(self, vessel):
        mission_id = getattr(vessel, "mission_id", "")
        if not mission_id:
            return [vessel]
        return [ship for ship in self.pirates if ship.mission_id == mission_id and not ship.dead and ship.player_attitude == vessel.player_attitude]

    def distance_between(self, vessel, other):
        x, y = self._battle_target_position(other)
        return math.hypot(x - vessel.x, y - vessel.y)

    def flight_course(self, vessel):
        """Away from the threat, leaning towards whichever side has the better wind."""
        threat = self._npc_vessel_by_name(vessel.running_from)
        if threat is None:
            return vessel.heading
        x, y = self._battle_target_position(threat)
        away = math.degrees(math.atan2(vessel.y - y, vessel.x - x))

        def merit(course):
            return sum(weight * math.cos(math.radians(angle_difference(course, wish)))
                       for weight, wish in ((1.0, away), (0.5, self.wind_angle), (0.15, vessel.heading)))

        return max((away + lean for lean in (-50.0, -25.0, 0.0, 25.0, 50.0)), key=merit)

    def quarry_speed_limit(self, vessel):
        """The captain of a ship that the player has been sent after never quite crowds on enough sail to get away."""
        if self.is_wanted(vessel) and (vessel.running_from or vessel.orders):
            return SHIP_CLASSES[self.current_ship]["speed"] * QUARRY_SPEED
        return math.inf

    def send_out_searchers(self):
        """Give aggressive ships with nobody to fight the last report of an enemy to follow."""
        pirates = [ship for ship in self.pirates if not ship.dead and self.fit_to_fight(ship)]
        for ship in self.traffic_ships:
            ship.search_point = []
            if self.free_to_search(ship) and not ship.combat_target_name and not ship.berth_port:
                ship.search_point = self.nearest_report(ship, [pirate for pirate in pirates if self.traffic_is_against(ship, pirate)])
        for pirate in pirates:
            pirate.search_point = []
            if pirate.npc_target_name or not self.free_to_search(pirate) or pirate.has("hunting") or pirate.objective_target:
                continue
            if pirate.player_attitude == "hostile" and not self.docked_port and self.distance_between(pirate, self) <= PLAYER_REPORT_RANGE:
                pirate.search_point = [self.ship_x, self.ship_y]
            else:
                pirate.search_point = self.nearest_report(pirate, [
                    ship for ship in self.traffic_ships
                    if self.fit_to_fight(ship) and not ship.berth_port and self.pirate_is_against(pirate, ship)
                ])

    def free_to_search(self, ship):
        return (ship.has("aggressive") and not ship.has("guarding") and not ship.has("escort") and not ship.retreating
                and self.fit_to_fight(ship) and self.fleet_formation_point(ship) is None)

    def nearest_report(self, ship, enemies):
        enemy = min(enemies, key=lambda other: self.distance_between(ship, other), default=None)
        if enemy is None or self.distance_between(ship, enemy) > REPORT_RANGE:
            return []
        return [enemy.x + self.rng.uniform(-300.0, 300.0), enemy.y + self.rng.uniform(-300.0, 300.0)]

    def battle_course(self, ship, foe):
        """Close with an enemy, then fight him side by side, or run along at gun range and match his pace."""
        alongside = self.side_by_side_course(ship, foe)
        if alongside is not None:
            return alongside
        bearing, distance = self.bearing_and_distance(ship, foe.x, foe.y)
        if distance > OUT_OF_GUNSHOT:
            return Course(bearing)
        side = min((-1.0, 1.0), key=lambda side: abs(angle_difference(bearing + side * 90.0, ship.heading))
                   + 1.2 * abs(angle_difference(bearing + side * 90.0, foe.heading)))
        lean = clamp((distance - GUN_RANGE) * 0.06, -18.0, 12.0) + max(0.0, distance - LONG_SHOT) * 0.22
        pace = math.hypot(foe.vx, foe.vy) + (distance - GUN_RANGE) * 0.12
        return Course(bearing + side * (90.0 - lean), speed=max(FIGHTING_SPEED, pace))

    def course_alongside(self, ship, target):
        """Fast over the open water, and slow enough at the end to come alongside without ramming."""
        bearing, distance = self.bearing_and_distance(ship, target.x, target.y)
        return Course(bearing, speed=CLOSING_SPEED + distance * 0.22)

    def pirate_course(self, pirate, dt):
        if pirate.retreating:
            return Course(self.retreat_heading(pirate))
        if pirate.running_from:
            return Course(self.flight_course(pirate), speed=self.quarry_speed_limit(pirate))
        approach = self.ship_to_come_alongside(pirate)
        if approach is not None:
            return self.course_alongside(pirate, approach)
        foe = self._combat_target_for_pirate(pirate)
        if foe is not None:
            return self.battle_course(pirate, foe)
        charge = self.charge_of(pirate) if pirate.has("escort") else None
        if charge is not None:
            return self.station_beside(pirate, charge)
        if pirate.has("hunting") and self.distance_between(pirate, self) <= HUNTING_RANGE:
            bearing, distance = self.bearing_and_distance(pirate, self.ship_x, self.ship_y)
            return Course(bearing) if distance > 900.0 else Course(bearing + 90.0 * pirate.side_choice, 0.45)
        if pirate.search_point:
            bearing, distance = self.bearing_and_distance(pirate, *pirate.search_point)
            if distance > 300.0:
                return Course(bearing, 0.85)
        if pirate.post:
            return self.beat_around(pirate, *pirate.post)
        pirate.wander += dt * 0.22
        return Course(pirate.heading + math.sin(pirate.wander) * 17.0, 0.25)

    @staticmethod
    def retreat_heading(ship):
        return ship.heading if ship.retreat_course is None else ship.retreat_course

    def beat_around(self, vessel, x, y):
        """Sail an easy circle round a point, coming straight back to it from any distance."""
        bearing, distance = self.bearing_and_distance(vessel, x, y)
        lean = 90.0 * clamp(1.0 - (distance - 260.0) / 200.0, 0.0, 1.25)
        return Course(bearing + lean * vessel.side_choice, 0.7 if distance > 700.0 else 0.25)

    @staticmethod
    def bearing_and_distance(vessel, x, y):
        return math.degrees(math.atan2(y - vessel.y, x - vessel.x)), math.hypot(x - vessel.x, y - vessel.y)

    def charge_of(self, escort):
        """The ship an escort looks after: the player for a friend, otherwise the ship she was sent out with."""
        if escort.player_attitude == "friendly":
            return self
        return next((ship for ship in self.pirates if ship is not escort and not ship.dead and not ship.has("escort")
                     and ((escort.fleet_id and ship.fleet_id == escort.fleet_id) or (escort.mission_id and ship.mission_id == escort.mission_id))), None)

    def station_beside(self, escort, charge):
        abeam = math.radians(charge.heading + 90.0 * escort.side_choice)
        return self.station_course(escort, charge.x + math.cos(abeam) * 210.0, charge.y + math.sin(abeam) * 210.0, charge)
