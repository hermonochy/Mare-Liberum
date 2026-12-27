from ..common import *


class TrafficMixin:


    def initialise_traffic_ships(self, count=6):
        self.traffic_ships = []
        for _ in range(count):
            self.spawn_traffic_ship()

    def choose_traffic_destination(self, exclude=None):
        choices = [port for port in self.ports if port.name != exclude]
        if not choices:
            return None
        weights = [0.65 + float(getattr(self, "faction_economies", {}).get(port.faction, {}).get("prosperity", 50.0)) / 100.0 for port in choices]
        return self.rng.choices(choices, weights=weights, k=1)[0]

    @staticmethod
    def harbour_berth_position(port, slot):
        axis_x, axis_y = port.x - port.shore_x, port.y - port.shore_y
        length = max(1.0, math.hypot(axis_x, axis_y))
        axis_x, axis_y = axis_x / length, axis_y / length
        perp_x, perp_y = -axis_y, axis_x
        offset = (int(slot) - PORT_BERTH_CENTER_SLOT) * PORT_BERTH_SPACING
        return port.x + axis_x * 26.0 + perp_x * offset, port.y + axis_y * 26.0 + perp_y * offset

    def occupied_harbour_slots(self, port):
        """Return quay slots occupied by the player and berthed NPC vessels."""
        used = set()
        if self.docked_port == port.name:
            player_slot = int(getattr(self, "player_berth_slot", PORT_BERTH_CENTER_SLOT))
            if player_slot in range(PORT_BERTH_COUNT):
                used.add(player_slot)
        for ship in getattr(self, "traffic_ships", []):
            slot = int(getattr(ship, "berth_slot", -1))
            if (ship.hull > 0 and getattr(ship, "port_dwell", 0.0) > 0.0
                    and getattr(ship, "berth_port", "") == port.name
                    and slot in range(PORT_BERTH_COUNT)):
                used.add(slot)
        return used

    def nearest_available_harbour_slot(self, port, x, y, occupied=None):
        """Find the free berth closest to an approaching ship's current position."""
        used = self.occupied_harbour_slots(port) if occupied is None else set(occupied)
        available = [slot for slot in range(PORT_BERTH_COUNT) if slot not in used]
        if not available:
            return None
        return min(
            available,
            key=lambda slot: math.hypot(
                self.harbour_berth_position(port, slot)[0] - x,
                self.harbour_berth_position(port, slot)[1] - y,
            ),
        )


    def spawn_traffic_ship(self):
        if len(self.traffic_ships) >= 44:
            return False
        roles = list(TRAFFIC_ROLES)
        weights = self.trade_traffic_role_weights() if hasattr(self, "trade_traffic_role_weights") else [42, 23, 14, 15, 6]
        role = self.rng.choices(roles, weights=weights, k=1)[0]
        profile = TRAFFIC_ROLES[role]
        destination = self.choose_traffic_destination()
        if destination is None:
            return False
        position = None
        land_polygons = self.collision_land_polygons()
        for _ in range(1400):
            x = self.rng.uniform(260.0, WORLD_WIDTH - 260.0)
            y = self.rng.uniform(260.0, WORLD_HEIGHT - 260.0)
            if math.hypot(x - self.ship_x, y - self.ship_y) < 620.0:
                continue
            if any(point_in_polygon((x, y), polygon) for polygon in land_polygons):
                continue
            if not self.reef_clear_at(x, y, 105.0):
                continue
            if any(nearest_polygon_edge(x, y, polygon)[1] < 86.0 for polygon in self.land):
                continue
            if any(math.hypot(x - port.x, y - port.y) < 190.0 for port in self.ports):
                continue
            if any(math.hypot(x - ship.x, y - ship.y) < 150.0 for ship in self.traffic_ships):
                continue
            if any(ship.hull > 0 and not getattr(ship, "parked_port", "")
                   and math.hypot(x - ship.x, y - ship.y) < 145.0 for ship in self.fleet):
                continue
            if any(not pirate.dead and math.hypot(x - pirate.x, y - pirate.y) < 150.0 for pirate in self.pirates):
                continue
            position = (x, y)
            break
        if position is None:
            return False
        x, y = position
        heading = math.degrees(math.atan2(destination.y - y, destination.x - x)) % 360.0
        name = generate_ship_name(self.rng, self.used_ship_names)
        ship_type = self.rng.choice(profile["types"])
        ship_stats = SHIP_CLASSES[ship_type]
        quality = roll_ship_quality(self.rng)
        ship_hull = max(1, int(round(max(int(profile["hull"]), int(round(ship_stats["hull"] / 35.0))) * ship_hull_quality(quality))))
        configured_choices = TRAFFIC_FACTION_WEIGHTS.get(role, [])
        faction_choices = []
        for entry in configured_choices:
            if not isinstance(entry, (list, tuple)) or len(entry) != 2:
                continue
            faction_name, weight = str(entry[0]), float(entry[1])
            if faction_name in FACTION_NAMES and math.isfinite(weight) and weight > 0.0:
                faction_choices.append((faction_name, weight))
        if not faction_choices:
            fallback_faction = FACTION_SETTINGS.get("NPC_ROLE_FACTIONS", {}).get(
                role, FACTION_SETTINGS.get("DEFAULT_FACTION", FACTION_NAMES[0] if FACTION_NAMES else "")
            )
            if fallback_faction not in FACTION_NAMES:
                fallback_faction = FACTION_SETTINGS.get("DEFAULT_FACTION", FACTION_NAMES[0] if FACTION_NAMES else "")
            faction_choices = [(fallback_faction, 1.0)] if fallback_faction else []
        ship_faction = self.rng.choices(
            [item[0] for item in faction_choices],
            weights=[item[1] for item in faction_choices],
            k=1,
        )[0] if faction_choices else FACTION_SETTINGS.get("DEFAULT_FACTION", "")
        attitude = self.relation_label(self.faction_standing(ship_faction))
        ship = TrafficShip(
            name=name,
            role=role,
            ship_type=ship_type,
            x=x,
            y=y,
            heading=heading,
            destination=destination.name,
            hull=ship_hull,
            max_hull=ship_hull,
            wander=self.rng.random() * math.tau,
            faction=ship_faction,
            player_attitude=attitude.lower(),
            hostile_to_player=(attitude == "HOSTILE"),
            cannon_type=roll_npc_cannon_type(self.rng, ship_type, role),
            quality=quality,
        )
        if role == "merchant":
            ship.route_kind = "merchant"
            self.build_merchant_route(ship, destination)
        elif role == "naval patrol":
            ship.route_kind = "naval patrol"
            self.build_naval_patrol_route(ship, destination)
        self.traffic_ships.append(ship)
        self.traffic_serial += 1
        return True


    def organise_npc_fleets(self):
        """Occasionally bind nearby ships into named, persistent NPC squadrons."""
        for role in ("merchant", "naval patrol"):
            unassigned = [s for s in self.traffic_ships if s.hull > 0 and s.role == role and not s.fleet_id]
            while len(unassigned) >= 2:
                leader = unassigned.pop(0)
                same_flag = [ship for ship in unassigned if getattr(ship, "faction", "") == getattr(leader, "faction", "")]
                if self.rng.random() > (0.76 if role == "naval patrol" else 0.58):
                    continue
                nearby = sorted(same_flag, key=lambda s: math.hypot(s.x-leader.x, s.y-leader.y))
                if not nearby or math.hypot(nearby[0].x-leader.x, nearby[0].y-leader.y) > 1180:
                    continue
                wing = [nearby[0]]
                unassigned.remove(nearby[0])
                maximum_wing = 3 if role == "naval patrol" else 2
                while len(wing) < maximum_wing and self.rng.random() < 0.46:
                    remaining_same_flag = [ship for ship in unassigned if getattr(ship, "faction", "") == getattr(leader, "faction", "")]
                    if not remaining_same_flag:
                        break
                    extra = min(remaining_same_flag, key=lambda s: math.hypot(s.x-leader.x, s.y-leader.y))
                    if math.hypot(extra.x-leader.x, extra.y-leader.y) > 1480:
                        break
                    wing.append(extra)
                    unassigned.remove(extra)
                fid = f"{role.replace(' ','-')}-{leader.name.replace(' ','-')}"
                commander = self.rng.choice(ADMIRAL_NAMES[role])
                members = [leader] + wing
                state = self.commander_fleet_state(fid, commander, role, len(members))
                self.ensure_commander_record(commander, role)
                for slot, member in enumerate(members):
                    member.fleet_id, member.commander_name = fid, commander
                    member.formation_slot = slot
                    member.fleet_size = len(members)
                    member.fleet_morale = 1.0
                    member.route_kind = leader.route_kind
                    member.route_plan = [dict(stop) for stop in leader.route_plan]
                    member.route_index = leader.route_index
                    member.destination = leader.destination
                if state is not None and leader.route_plan:
                    state["route_origin"] = str(leader.route_plan[0].get("port", ""))
                    state["route_kind"] = leader.route_kind
                    state["route_plan"] = [dict(stop) for stop in leader.route_plan]
        # Pirate bands form around a nearby uncommitted captain.
        free = [p for p in self.pirates if not p.dead and not p.objective_target and not p.fleet_id]
        while len(free) >= 2:
            leader = free.pop(0)
            if self.rng.random() > 0.62:
                continue
            wing = min(free, key=lambda p: math.hypot(p.x-leader.x, p.y-leader.y), default=None)
            if wing is None or math.hypot(wing.x-leader.x, wing.y-leader.y) > 900:
                continue
            free.remove(wing)
            members = [leader, wing]
            if free and self.rng.random() < 0.35:
                extra = min(free, key=lambda p: math.hypot(p.x-leader.x, p.y-leader.y))
                if math.hypot(extra.x-leader.x, extra.y-leader.y) < 1150:
                    members.append(extra); free.remove(extra)
            fid = f"pirate-{leader.name.replace(' ','-')}"
            commander = self.rng.choice(ADMIRAL_NAMES["pirate"])
            self.commander_fleet_state(fid, commander, "pirate", len(members))
            self.ensure_commander_record(commander, "pirate")
            for slot, member in enumerate(members):
                member.fleet_id, member.commander_name = fid, commander
                member.formation_slot, member.fleet_morale = slot, 1.0
                member.fleet_size = len(members)


    def ensure_commander_record(self, commander_name, faction):
        if not commander_name:
            return None
        records = getattr(self, "commander_records", None)
        if records is None:
            self.commander_records = {}
            records = self.commander_records
        record = records.setdefault(commander_name, {
            "commander": commander_name,
            "faction": faction,
            "reputation": 50,
            "notoriety": 0,
            "victories": 0,
            "defeats": 0,
            "ships_sunk": 0,
            "ships_lost": 0,
            "retreats": 0,
            "last_event": f"Recently entered the waters of {ACTIVE_WORLD_NAME.removeprefix('The ')}",
        })
        # Keep a commander's allegiance stable if a similarly named captain is
        # ever encountered in another context.
        record.setdefault("faction", faction)
        for key, default in (("reputation", 50), ("notoriety", 0), ("victories", 0),
                             ("defeats", 0), ("ships_sunk", 0), ("ships_lost", 0),
                             ("retreats", 0), ("last_event", "No recent reports")):
            record.setdefault(key, default)
        return record

    def commander_rank(self, record):
        faction = record.get("faction", "")
        reputation = int(record.get("reputation", 50))
        notoriety = int(record.get("notoriety", 0))
        if faction == "pirate":
            if notoriety >= 90: return f"Terror of the {ACTIVE_WORLD_NAME.removeprefix('The ')}"
            if notoriety >= 65: return "Dread Captain"
            if notoriety >= 40: return "Infamous Raider"
            if notoriety >= 20: return "Wanted Captain"
            return "Rising Pirate"
        if faction == "naval patrol":
            if reputation >= 90: return "Legendary Admiral"
            if reputation >= 72: return "Decorated Commander"
            if reputation >= 55: return "Respected Officer"
            if reputation >= 40: return "Promising Officer"
            if reputation >= 25: return "Under Scrutiny"
            return "Disgraced Commander"
        if reputation >= 85: return "Master of the Trade Routes"
        if reputation >= 68: return "Trusted Convoy Master"
        if reputation >= 52: return "Respected Merchant"
        if reputation >= 35: return "Risky Speculator"
        return "Shunned Merchant"

    def adjust_commander_record(self, commander_name, faction, *, reputation=0, notoriety=0,
                                event=None, counter=None):
        record = self.ensure_commander_record(commander_name, faction)
        if record is None:
            return None
        record["reputation"] = max(0, min(100, int(record.get("reputation", 50)) + int(reputation)))
        record["notoriety"] = max(0, min(1000, int(record.get("notoriety", 0)) + int(notoriety)))
        if counter:
            record[counter] = int(record.get(counter, 0)) + 1
        if event:
            record["last_event"] = event
        return record

    def commander_fleet_state(self, fleet_id, commander_name="", faction="", fleet_size=1):
        if not fleet_id:
            return None
        states = getattr(self, "commander_fleets", None)
        if states is None:
            self.commander_fleets = {}
            states = self.commander_fleets
        state = states.setdefault(fleet_id, {
            "commander": commander_name,
            "faction": faction,
            "size": max(1, int(fleet_size)),
            "losses": 0,
            "retreat_recorded": False,
            "defeat_recorded": False,
        })
        state["size"] = max(int(state.get("size", 1)), int(fleet_size), 1)
        if commander_name:
            state["commander"] = commander_name
        if faction:
            state["faction"] = faction
        return state

    def record_commander_retreat(self, members):
        if not members:
            return
        leader = min(members, key=lambda member: getattr(member, "formation_slot", 0))
        commander = getattr(leader, "commander_name", "")
        if not commander:
            return
        faction = "pirate" if isinstance(leader, PirateShip) else leader.role
        fleet_id = getattr(leader, "fleet_id", "")
        state = self.commander_fleet_state(fleet_id, commander, faction, getattr(leader, "fleet_size", len(members)))
        if state and state.get("retreat_recorded"):
            return
        if state:
            state["retreat_recorded"] = True
        rep_change = -4 if faction == "naval patrol" else (-2 if faction == "pirate" else -3)
        notoriety_change = 2 if faction == "pirate" else 1
        record = self.adjust_commander_record(
            commander, faction, reputation=rep_change, notoriety=notoriety_change,
            event="Ordered a withdrawal after taking heavy losses", counter="retreats")
        if record:
            self.add_journal(f"{commander} ordered a retreat. Reports now describe them as {self.commander_rank(record).lower()}.")

    def record_commander_ship_loss(self, victim, cause="an independent sea battle", attacker=None):
        victim_commander = getattr(victim, "commander_name", "")
        victim_faction = "pirate" if isinstance(victim, PirateShip) else getattr(victim, "role", "merchant")
        if victim_commander:
            record = self.adjust_commander_record(
                victim_commander, victim_faction, reputation=-5, notoriety=2,
                event=f"Lost {victim.name} to {cause}", counter="ships_lost")
            fleet_id = getattr(victim, "fleet_id", "")
            state = self.commander_fleet_state(fleet_id, victim_commander, victim_faction,
                                               getattr(victim, "fleet_size", 1))
            if state and not state.get("defeat_recorded"):
                state["losses"] = int(state.get("losses", 0)) + 1
                if state["losses"] >= int(state.get("size", 1)):
                    state["defeat_recorded"] = True
                    record["defeats"] = int(record.get("defeats", 0)) + 1
                    record["reputation"] = max(0, int(record.get("reputation", 50)) - 10)
                    record["notoriety"] = min(1000, int(record.get("notoriety", 0)) + 4)
                    record["last_event"] = "Commanded a fleet that was destroyed"
                    self.add_journal(f"The fleet of {victim_commander} has been destroyed; their standing suffers across the {ACTIVE_WORLD_NAME.removeprefix('The ')}.")
        if attacker:
            attacker_name = getattr(attacker, "source_commander", "")
            attacker_faction = getattr(attacker, "source_faction", "")
            if attacker_name:
                reward = 6 if attacker_faction == "naval patrol" else (4 if attacker_faction == "merchant" else 5)
                fear = 7 if attacker_faction == "pirate" else (2 if attacker_faction == "naval patrol" else 1)
                record = self.adjust_commander_record(
                    attacker_name, attacker_faction, reputation=reward, notoriety=fear,
                    event=f"Sank {victim.name}", counter="ships_sunk")
                record["victories"] = int(record.get("victories", 0)) + 1
                self.add_journal(f"{attacker_name} wins renown after {victim.name} is sunk in an independent battle.")

    def commander_faction_label(self, faction):
        return FACTION_SETTINGS.get("NPC_ROLE_DISPLAY_NAMES", {}).get(faction, faction.title())

    def rebuild_npc_fleet_index(self, force=False):
        signature = (
            id(self.traffic_ships),
            tuple((id(vessel), getattr(vessel, "fleet_id", "")) for vessel in self.traffic_ships),
            id(self.pirates),
            tuple((id(vessel), getattr(vessel, "fleet_id", "")) for vessel in self.pirates),
        )
        if not force and getattr(self, "_npc_fleet_index_signature", None) == signature:
            return
        fleets = {}
        for vessel in self.traffic_ships:
            fleet_id = getattr(vessel, "fleet_id", "")
            if fleet_id:
                fleets.setdefault(fleet_id, []).append(vessel)
        for vessel in self.pirates:
            fleet_id = getattr(vessel, "fleet_id", "")
            if fleet_id:
                fleets.setdefault(fleet_id, []).append(vessel)
        self._npc_fleet_index = fleets
        self._npc_fleet_index_signature = signature

    def fleet_members(self, ship):
        fleet_id = getattr(ship, "fleet_id", "")
        if not fleet_id:
            return [ship]
        index = getattr(self, "_npc_fleet_index", None)
        if index is None:
            members = [s for s in (*self.traffic_ships, *self.pirates) if getattr(s, "fleet_id", "") == fleet_id]
        else:
            members = index.get(fleet_id, ())
        living = [s for s in members if (getattr(s, "hull", 0) > 0 if hasattr(s, "hull") else not s.dead)]
        return living or [ship]

    def fleet_formation_point(self, ship):
        members = self.fleet_members(ship)
        leader = min(members, key=lambda m: getattr(m, "formation_slot", 0))
        if ship is leader:
            return None
        angle = math.radians(leader.heading)
        slot = getattr(ship, "formation_slot", 1)
        row = (slot + 1) // 2
        side = -1 if slot % 2 else 1
        return (leader.x - math.cos(angle) * (105.0 * row) - math.sin(angle) * side * 82.0,
                leader.y - math.sin(angle) * (105.0 * row) + math.cos(angle) * side * 82.0)

    def update_fleet_commanders(self, dt):
        # Commanders weigh the squadron's remaining strength and order a withdrawal
        # when losses make the engagement untenable.
        seen = set()
        for ship in self.traffic_ships + self.pirates:
            fid = getattr(ship, "fleet_id", "")
            if not fid or fid in seen:
                continue
            seen.add(fid)
            members = self.fleet_members(ship)
            living = [m for m in members if (m.hull > 0 if hasattr(m, "hull") else not m.dead)
                      and not self.ship_is_disabled(m)]
            if not living:
                continue
            leader = min(living, key=lambda m: getattr(m, "formation_slot", 0))
            faction = "pirate" if isinstance(leader, PirateShip) else leader.role
            state = self.commander_fleet_state(fid, leader.commander_name, faction, getattr(leader, "fleet_size", len(members)))
            fleet_size = max(1, int(state.get("size", len(members))) if state else len(members))
            strength = sum(max(0, m.hull) / max(1, m.max_hull) for m in living) / fleet_size
            should_retreat = strength < 0.43 or (len(living) / fleet_size <= 0.5)
            if should_retreat and not any(getattr(m, "retreating", False) for m in members):
                self.record_commander_retreat(members)
            for member in members:
                if self.ship_is_disabled(member):
                    continue
                member.fleet_morale = strength
                if should_retreat:
                    member.retreating = True
                elif strength > 0.78:
                    member.retreating = False
                    if state:
                        state["retreat_recorded"] = False
            if any(getattr(m, "retreating", False) for m in members):
                # Retreat as a squadron toward the leader's next port, or away
                # from its pursuer when a pirate band has no port itinerary.
                leader = min(living, key=lambda m: getattr(m, "formation_slot", 0))
                if hasattr(leader, "destination") and leader.destination in self.ports_by_name:
                    dest = self.ports_by_name[leader.destination]
                    away = math.degrees(math.atan2(dest.y-leader.y, dest.x-leader.x))
                else:
                    threats = [v for v in self.traffic_ships if v.hull > 0 and not self.ship_is_disabled(v)]
                    threats += [p for p in self.pirates if not p.dead and p.fleet_id != fid and not self.ship_is_disabled(p)]
                    target_name = getattr(leader, "npc_target_name", "")
                    named_target = next((v for v in threats if getattr(v, "name", "") == target_name), None)
                    threat = named_target or (min(threats, key=lambda v: math.hypot(v.x-leader.x, v.y-leader.y)) if threats else None)
                    if threat is not None:
                        away = math.degrees(math.atan2(leader.y-threat.y, leader.x-threat.x))
                    else:
                        away = leader.heading
                for member in living:
                    if self.ship_is_disabled(member):
                        continue
                    member.heading = (member.heading + clamp(angle_difference(away, member.heading), -30*dt, 30*dt)) % 360

    def assign_npc_battle_targets(self):
        living_pirates = [pirate for pirate in self.pirates if not pirate.dead and pirate.hull > 0 and not self.ship_is_disabled(pirate)]
        battle_vessels = [
            ship for ship in self.traffic_ships
            if ship.hull > 0 and not self.ship_is_disabled(ship) and ship.role in {"merchant", "naval patrol"}
        ]
        living_escorts = [escort for escort in self.fleet
                          if escort.hull > 0 and not self.ship_is_disabled(escort) and not getattr(escort, "sinking", False)
                          and not getattr(escort, "parked_port", "")]
        player_targets = []
        if not self.docked_port and not getattr(self, "player_sinking_active", False) and not getattr(self, "player_lost", False) and not self.ship_is_disabled(self):
            player_targets.append(("__player__", self, self.ship_x, self.ship_y))
            player_targets.extend((escort.name, escort, escort.x, escort.y) for escort in living_escorts)

        target_load = {}
        fleet_targets = {}
        player_relation = self.faction_standing(FACTION_SETTINGS["PIRATE_FACTION"])
        active_mission_id = getattr(self, "active_mission_id", "")
        active_bounty_ids = {
            getattr(job, "target_event_id", "")
            for job in getattr(self, "active_day_jobs", [])
            if getattr(job, "kind", "") == "bounty" and getattr(job, "target_event_id", "")
        }
        for pirate in living_pirates:
            pirate.npc_target_name = ""
            if pirate.retreating:
                continue

            friendly_to_player = str(getattr(pirate, "player_attitude", "neutral")).lower() == "friendly"
            forced_player_engagement = bool(
                not friendly_to_player and (
                    (pirate.player_attitude == "hostile" and not pirate.objective_target)
                    or pirate.player_provoked
                    or player_relation <= -30
                )
            )
            candidates = []
            explicit_target = str(getattr(pirate, "mission_target", "")).strip().lower()
            nearby_entries = self.nearby_npc_spatial_entries(pirate.x, pirate.y, 1450.0)
            candidate_vessels = battle_vessels if nearby_entries is None else (
                vessel for group_name, vessel in nearby_entries if group_name == "traffic"
            )
            for ship in candidate_vessels:
                if ship.hull <= 0 or self.ship_is_disabled(ship) or ship.role not in {"merchant", "naval patrol"}:
                    continue
                ship_is_hostile = bool(getattr(ship, "hostile_to_player", False))
                target_match = explicit_target in {
                    str(getattr(ship, "name", "")).lower(),
                    str(getattr(ship, "faction", "")).lower(),
                    str(getattr(ship, "role", "")).lower(),
                    str(getattr(ship, "fleet_id", "")).lower(),
                    "hostile" if ship_is_hostile else "friendly",
                } or (explicit_target == "enemy" and ship_is_hostile)
                if friendly_to_player and not (getattr(ship, "hostile_to_player", False) or target_match):
                    continue
                distance = math.hypot(ship.x - pirate.x, ship.y - pirate.y)
                limit = 1450.0 if ship.role == "naval patrol" else 1120.0
                if distance <= limit and not forced_player_engagement:
                    score = distance * (0.78 if ship.role == "naval patrol" else 1.0)
                    if target_match:
                        score -= 220.0
                    candidates.append((score, distance, ship.name))

            can_attack_player = (
                (not friendly_to_player or pirate.player_provoked)
                and (player_relation < 30 or pirate.player_provoked or pirate.objective_target)
            )
            player_range = 1700.0 if forced_player_engagement or player_relation <= -30 else 1160.0
            if can_attack_player:
                preferred_fleet_target = fleet_targets.get(pirate.fleet_id) if pirate.fleet_id else None
                for target_name, target, x, y in player_targets:
                    support_mission_id = getattr(target, "mission_support_for", "")
                    if support_mission_id and not (
                        pirate.objective_target and pirate.mission_id == support_mission_id
                    ):
                        continue
                    distance = math.hypot(x - pirate.x, y - pirate.y)
                    if distance > player_range:
                        continue
                    load = target_load.get(target_name, 0)
                    score = distance + load * 460.0
                    if target_name == "__player__":
                        score += 115.0
                    if forced_player_engagement:
                        score -= 420.0
                    if preferred_fleet_target == target_name:
                        score -= 160.0
                    candidates.append((score, distance, target_name))

            if getattr(pirate, "event_id", "") or getattr(pirate, "mission_behavior", "standard") != "standard":
                for other in living_pirates:
                    if other is pirate or other.fleet_id == pirate.fleet_id or other.retreating:
                        continue
                    other_attitude = str(getattr(other, "player_attitude", "neutral")).lower()
                    if other_attitude == str(getattr(pirate, "player_attitude", "neutral")).lower():
                        continue
                    target_match = explicit_target in {
                        str(getattr(other, "name", "")).lower(),
                        str(getattr(other, "faction", "")).lower(),
                        str(getattr(other, "fleet_id", "")).lower(),
                        "enemy",
                        "hostile" if other_attitude == "hostile" else "friendly",
                    }
                    opposing_mission_fleet = bool(
                        getattr(other, "event_id", "")
                        and getattr(pirate, "event_id", "")
                        and other_attitude != str(getattr(pirate, "player_attitude", "neutral")).lower()
                    )
                    aggressive = getattr(pirate, "mission_behavior", "") in {"aggressive", "escort", "bounty"}
                    if not (target_match or opposing_mission_fleet or aggressive):
                        continue
                    distance = math.hypot(other.x - pirate.x, other.y - pirate.y)
                    if distance <= 1450.0:
                        score = distance - (220.0 if target_match else 0.0)
                        candidates.append((score, distance, other.name))
            if not candidates:
                continue
            _, _, target_name = min(candidates, key=lambda item: item[0])
            pirate.npc_target_name = target_name
            if target_name == "__player__" or any(escort.name == target_name for escort in living_escorts):
                target_load[target_name] = target_load.get(target_name, 0) + 1
                if pirate.fleet_id:
                    fleet_targets.setdefault(pirate.fleet_id, target_name)

        for ship in self.traffic_ships:
            ship.combat_target_name = ""
            ship.under_attack = False
            if ship.hostile_to_player and ship.hull > 0 and not ship.retreating and not self.ship_is_disabled(self):
                ship.combat_target_name = "__player__"
                ship.under_attack = True
                continue
            if ship.hull <= 0 or self.ship_is_disabled(ship) or ship.retreating or ship.role not in {"merchant", "naval patrol"}:
                continue
            candidates = []
            nearby_entries = self.nearby_npc_spatial_entries(ship.x, ship.y, 1650.0)
            candidate_pirates = living_pirates if nearby_entries is None else (
                vessel for group_name, vessel in nearby_entries if group_name == "pirate"
            )
            for pirate in candidate_pirates:
                if pirate.dead or pirate.hull <= 0 or self.ship_is_disabled(pirate):
                    continue
                if getattr(pirate, "player_attitude", "neutral") == "friendly" and not pirate.player_provoked:
                    continue
                if pirate.objective_target:
                    mission_target = bool(active_mission_id and pirate.mission_id == active_mission_id)
                    event_id = getattr(pirate, "event_id", "")
                    bounty_target = bool(event_id and event_id in active_bounty_ids)
                    if not (mission_target or bounty_target):
                        continue
                distance = math.hypot(pirate.x - ship.x, pirate.y - ship.y)
                limit = 1650.0 if ship.role == "naval patrol" else 760.0
                if distance <= limit:
                    candidates.append((distance, pirate))
            if candidates:
                distance, target = min(candidates, key=lambda item: item[0])
                ship.combat_target_name = target.name
                ship.under_attack = distance <= 500.0

    def rebuild_npc_target_lookup(self, force=False):
        signature = (
            id(self.traffic_ships), tuple(id(ship) for ship in self.traffic_ships),
            id(self.pirates), tuple(id(pirate) for pirate in self.pirates),
            id(self.fleet), tuple((id(ship), ship.name, getattr(ship, "parked_port", "")) for ship in self.fleet),
        )
        if not force and getattr(self, "_npc_target_lookup_signature", None) == signature:
            return
        self._npc_traffic_target_lookup = {ship.name: ship for ship in self.traffic_ships}
        self._npc_fleet_target_lookup = {ship.name: ship for ship in self.fleet
                                         if not getattr(ship, "parked_port", "")}
        self._npc_pirate_target_lookup = {pirate.name: pirate for pirate in self.pirates}
        self._npc_target_lookup_signature = signature

    def _combat_target_for_traffic(self, ship):
        if ship.combat_target_name == "__player__":
            return None if self.ship_is_disabled(self) else self
        if not ship.combat_target_name:
            return None
        target = getattr(self, "_npc_pirate_target_lookup", {}).get(ship.combat_target_name)
        return target if target is not None and not target.dead and not self.ship_is_disabled(target) else None

    def _battle_target_position(self, target):
        if target is self:
            return self.ship_x, self.ship_y
        return target.x, target.y

    def provoke_traffic_ship(self, ship, source="Your guns"):
        """A friendly vessel struck by player-owned guns turns hostile with its squadron."""
        was_hostile = bool(ship.hostile_to_player)
        self.record_player_attack_on_npc(ship, source)
        if not was_hostile:
            self.add_journal(f"{source} struck {ship.name}. {ship.name} and any surviving ships in its fleet now regard your vessel as hostile.")
            self.toast_message(f"{ship.name} turns hostile and brings its guns to bear!", 3.2)
            self.start_active_mission_hook("provoke")

    def _combat_target_for_pirate(self, pirate):
        if pirate.npc_target_name == "__player__":
            return None if self.ship_is_disabled(self) else self
        if not pirate.npc_target_name:
            return None
        target = getattr(self, "_npc_fleet_target_lookup", {}).get(pirate.npc_target_name)
        if target is not None and getattr(target, "hull", 0) > 0 and not self.ship_is_disabled(target):
            return target
        target = getattr(self, "_npc_traffic_target_lookup", {}).get(pirate.npc_target_name)
        return target if target is not None and getattr(target, "hull", 0) > 0 and not self.ship_is_disabled(target) else None

    @staticmethod
    def _broadside_course(bearing, current_heading, distance):
        if distance > 820.0:
            return bearing
        choices = ((bearing - 90.0) % 360.0, (bearing + 90.0) % 360.0)
        return min(choices, key=lambda course: abs(angle_difference(course, current_heading)))

    def fire_npc_broadside(self, attacker, target, owner, shot_count=3):
        if self.ship_is_disabled(attacker) or self.vessel_crew_misfires(attacker):
            return False
        cannon_type = getattr(attacker, "cannon_type", "Standard Culverins")
        profile = CANNON_TYPES.get(cannon_type, CANNON_TYPES["Standard Culverins"])
        quality = normalise_ship_quality(getattr(attacker, "quality", None))
        projectile_speed = float(profile["speed"])
        projectile_life = float(profile["life"])
        range_limit = min(1080.0, max(300.0, projectile_speed * projectile_life))
        target_x, target_y = self._battle_target_position(target)
        target_vx = self.ship_vx if target is self else float(getattr(target, "vx", 0.0))
        target_vy = self.ship_vy if target is self else float(getattr(target, "vy", 0.0))
        distance = math.hypot(target_x - attacker.x, target_y - attacker.y)
        if distance < 105.0 or distance > range_limit:
            return False
        lead_time = min(2.1, distance / max(1.0, projectile_speed))
        predicted_x = target_x + target_vx * lead_time
        predicted_y = target_y + target_vy * lead_time
        aim_x = predicted_x - attacker.x
        aim_y = predicted_y - attacker.y
        bearing = math.degrees(math.atan2(aim_y, aim_x))
        port_alignment = abs(angle_difference((attacker.heading - 90.0) % 360.0, bearing))
        starboard_alignment = abs(angle_difference((attacker.heading + 90.0) % 360.0, bearing))
        if min(port_alignment, starboard_alignment) > 36.0:
            return False
        side = -1.0 if port_alignment <= starboard_alignment else 1.0
        forward = math.radians(attacker.heading)
        broadside = forward + side * math.pi / 2.0
        shot_count = max(1, int(shot_count))
        base_dispersion = self.cannon_dispersion_degrees(attacker, target, profile, quality)
        volley_error = self.cannon_volley_error_radians(base_dispersion) + math.radians(self.vessel_crew_fire_error(attacker))
        centre_muzzle_x = attacker.x + math.cos(broadside) * CANNON_MUZZLE_OFFSET
        centre_muzzle_y = attacker.y + math.sin(broadside) * CANNON_MUZZLE_OFFSET
        target_angle = math.atan2(predicted_y - centre_muzzle_y, predicted_x - centre_muzzle_x)
        traverse = clamp(angle_difference(math.degrees(broadside), math.degrees(target_angle)), -18.0, 18.0)
        firing_angle = broadside + math.radians(traverse)
        fire_efficiency = self.vessel_crew_efficiency(attacker, "fire")
        damage = float(profile["damage"]) * ship_damage_quality(quality) * fire_efficiency
        if target is self:
            self.trigger_combat_speed_override()
        offsets = cannon_deck_offsets(getattr(attacker, "ship_type", getattr(attacker, "ship_class", "Sloop")),
                                      shot_count, getattr(attacker, "customisation", None))
        for index in range(shot_count):
            offset = offsets[index]
            muzzle_x = attacker.x + math.cos(forward) * offset + math.cos(broadside) * CANNON_MUZZLE_OFFSET
            muzzle_y = attacker.y + math.sin(forward) * offset + math.sin(broadside) * CANNON_MUZZLE_OFFSET
            shot_error = self.cannon_shot_error_radians(base_dispersion)
            aim = firing_angle + volley_error + shot_error
            self.projectiles.append(Cannonball(
                muzzle_x, muzzle_y,
                math.cos(aim) * projectile_speed + attacker.vx * 0.12,
                math.sin(aim) * projectile_speed + attacker.vy * 0.12,
                projectile_life, owner,
                getattr(attacker, "commander_name", ""),
                str(getattr(attacker, "faction", FACTION_SETTINGS["PIRATE_FACTION"])) if isinstance(attacker, PirateShip) else getattr(attacker, "role", ""),
                getattr(attacker, "fleet_id", ""), damage=damage,
            ))
            self.spawn_cannon_smoke(muzzle_x, muzzle_y, math.cos(broadside), math.sin(broadside), amount=1)
        self.apply_cannon_recoil(attacker, math.cos(broadside), math.sin(broadside), 8.5)
        distance_to_player = math.hypot(attacker.x - self.ship_x, attacker.y - self.ship_y)
        self.audio.play("cannon_fire", volume=max(0.03, 0.24 * (1.0 - distance_to_player / 3200.0)))
        return True

    def update_npc_battles(self, dt):
        battle_notice_timer = max(0.0, getattr(self, "npc_battle_notice_timer", 0.0) - dt)
        self.npc_battle_notice_timer = battle_notice_timer

        for pirate in self.pirates:
            if pirate.dead or pirate.hull <= 0 or pirate.sinking or pirate.retreating or self.ship_is_disabled(pirate):
                continue
            if self._npc_boarding_target_for(pirate) is not None or self._npc_rescue_target_for(pirate) is not None:
                continue
            target = self._combat_target_for_pirate(pirate)
            if target is None:
                continue
            is_event_ship = bool(getattr(pirate, "event_id", ""))
            pirate_fire_efficiency = self.vessel_crew_efficiency(pirate, "fire")
            pirate_shots = max(1, min(8, int(round(getattr(pirate, "gun_count", 3) * 0.72 * pirate_fire_efficiency))))
            projectile_owner = (
                "event_friendly"
                if is_event_ship and getattr(pirate, "player_attitude", "hostile") == "friendly"
                else "event_pirate" if is_event_ship else "npc_pirate"
            )
            if pirate.cooldown <= 0.0 and self.fire_npc_broadside(
                    pirate, target, projectile_owner, shot_count=pirate_shots):
                profile = CANNON_TYPES.get(getattr(pirate, "cannon_type", "Standard Culverins"), CANNON_TYPES["Standard Culverins"])
                reload_seconds = max(0.95, float(getattr(pirate, "reload_seconds", 2.8)) * profile["reload"] * ship_reload_quality(getattr(pirate, "quality", None)) / max(0.20, pirate_fire_efficiency))
                pirate.cooldown = reload_seconds + self.rng.uniform(0.08, 0.28)
                if math.hypot(pirate.x - self.ship_x, pirate.y - self.ship_y) < 1500.0 and self.npc_battle_notice_timer <= 0.0:
                    target_name = "your flagship" if target is self else getattr(target, "name", "your escort")
                    self.toast_message(f"{pirate.name} opens fire on {target_name}.", 2.6)
                    self.npc_battle_notice_timer = 5.0

        for ship in self.traffic_ships:
            if ship.hull <= 0 or self.ship_is_disabled(ship) or ship.retreating:
                continue
            if self._npc_boarding_target_for(ship) is not None or self._npc_rescue_target_for(ship) is not None:
                continue
            if ship.role not in {"merchant", "naval patrol"} and not ship.hostile_to_player:
                continue
            target = self._combat_target_for_traffic(ship)
            if target is None:
                continue
            target_x, target_y = self._battle_target_position(target)
            distance = math.hypot(target_x - ship.x, target_y - ship.y)
            bearing = math.degrees(math.atan2(target_y - ship.y, target_x - ship.x))
            desired = self._broadside_course(bearing, ship.heading, distance)
            ship_stats = SHIP_CLASSES.get(ship.ship_type, SHIP_CLASSES["Sloop"])
            speed = math.hypot(ship.vx, ship.vy)
            turn_rate = (7.0 + min(speed, 170.0) * 0.19) * float(ship_stats.get("turn", 1.0))
            turn_rate *= ship_customisation_effects(getattr(ship, "customisation", None))["turn"]
            turn_rate *= 0.96 + normalise_ship_quality(getattr(ship, "quality", None))["crew"] * 0.04
            turn_rate *= self.vessel_crew_efficiency(ship, "movement")
            turn_rate *= self.weather_turn_factor()
            ship.heading = (ship.heading + clamp(angle_difference(desired, ship.heading), -turn_rate * dt, turn_rate * dt)) % 360.0
            ship.combat_cooldown = max(0.0, ship.combat_cooldown - dt)
            shot_limit = 820.0 if ship.role == "naval patrol" else 730.0
            if distance <= shot_limit and ship.combat_cooldown <= 0.0:
                base_guns = SHIP_CLASSES.get(ship.ship_type, SHIP_CLASSES["Sloop"])["guns"]
                fire_efficiency = self.vessel_crew_efficiency(ship, "fire")
                shots = min(max_broadside_guns(ship.ship_type), max(1, int(round(max(2, int(base_guns * (0.78 if ship.role == "naval patrol" else 0.48))) * fire_efficiency))))
                owner = "npc_traffic_hostile" if target is self else ("npc_navy" if ship.role == "naval patrol" else "npc_merchant")
                if self.fire_npc_broadside(ship, target, owner, shot_count=shots):
                    profile = CANNON_TYPES.get(getattr(ship, "cannon_type", "Standard Culverins"), CANNON_TYPES["Standard Culverins"])
                    base_reload = SHIP_CLASSES.get(ship.ship_type, SHIP_CLASSES["Sloop"])["reload"]
                    ship.combat_cooldown = max(1.0, base_reload * profile["reload"] * ship_reload_quality(getattr(ship, "quality", None)) / max(0.20, fire_efficiency)) + self.rng.uniform(0.08, 0.30)
                    if math.hypot(ship.x - self.ship_x, ship.y - self.ship_y) < 1500.0 and self.npc_battle_notice_timer <= 0.0:
                        target_name = "your flagship" if target is self else target.name
                        self.toast_message(f"{ship.name} opens fire on {target_name}.", 2.6)
                        self.npc_battle_notice_timer = 5.0

        self.update_npc_boarding_and_rescue_actions(dt)

    def update_traffic_ships(self, dt):
        self.traffic_spawn_timer -= dt
        if self.traffic_spawn_timer <= 0.0:
            self.spawn_traffic_ship()
            self.traffic_spawn_timer = self.rng.uniform(10.0, 17.0)

        occupied_berths = {}
        if self.docked_port:
            player_slot = int(getattr(self, "player_berth_slot", PORT_BERTH_CENTER_SLOT))
            if player_slot in range(PORT_BERTH_COUNT):
                occupied_berths.setdefault(self.docked_port, set()).add(player_slot)
        for berthed_ship in self.traffic_ships:
            slot = int(getattr(berthed_ship, "berth_slot", -1))
            berth_port = getattr(berthed_ship, "berth_port", "")
            if (berthed_ship.hull > 0 and getattr(berthed_ship, "port_dwell", 0.0) > 0.0
                    and berth_port and slot in range(PORT_BERTH_COUNT)):
                occupied_berths.setdefault(berth_port, set()).add(slot)

        for ship in self.traffic_ships:
            if ship.hull <= 0 or self.ship_is_disabled(ship):
                continue
            self.ensure_traffic_route(ship)
            boarding_target = self._npc_boarding_target_for(ship)
            rescue_target = self._npc_rescue_target_for(ship) if boarding_target is None else None
            approach_target = boarding_target or rescue_target
            combat_target = None if ship.retreating else (approach_target or self._combat_target_for_traffic(ship))

            if ship.port_queue_wait > 0.0 and combat_target is None and not ship.retreating:
                target_x, target_y, target_port = self.traffic_route_stop(ship)
                if target_port is not None:
                    ship.x, ship.y = self.harbour_holding_position(target_port, ship)
                    ship.vx = ship.vy = 0.0
                    ship.heading = target_port.exit_heading
                ship.port_queue_wait = max(0.0, ship.port_queue_wait - dt)
                if ship.port_queue_wait > 0.0:
                    continue

            if ship.route_wait > 0.0 and combat_target is None and not ship.retreating:
                ship.route_wait = max(0.0, ship.route_wait - dt)
                ship.vx *= math.exp(-1.1 * dt)
                ship.vy *= math.exp(-1.1 * dt)
                if ship.route_wait > 0.0:
                    continue
                self.advance_traffic_route(ship)

            if ship.port_dwell > 0.0 and ship.berth_port and combat_target is None and not ship.retreating:
                player_distance = math.hypot(ship.x - self.ship_x, ship.y - self.ship_y)
                if player_distance < 360.0 and not self.docked_port:
                    ship.port_dwell = 0.0
                else:
                    berth = self.ports_by_name.get(ship.berth_port)
                    if berth is not None:
                        ship.port_dwell = max(0.0, ship.port_dwell - dt)
                        ship.x, ship.y = self.harbour_berth_position(berth, ship.berth_slot)
                        ship.vx = ship.vy = 0.0
                        ship.heading = berth.exit_heading
                        if ship.port_dwell > 0.0:
                            continue
                    current_port = self.ports_by_name.get(ship.berth_port)
                    ship.berth_port = ""
                    ship.berth_slot = -1
                    if current_port is not None:
                        ship.x, ship.y = self.harbour_holding_position(current_port, ship)
                        ship.vx = ship.vy = 0.0
                        ship.heading = current_port.exit_heading
                        self.invalidate_navigation_route(ship)
                        self.advance_traffic_route(ship, current_port)
            elif ship.berth_port and (combat_target is not None or ship.retreating):
                occupied_berths.get(ship.berth_port, set()).discard(ship.berth_slot)
                ship.berth_port = ""
                ship.berth_slot = -1
                ship.port_dwell = 0.0
                ship.port_queue_wait = 0.0

            target_x, target_y, target_port = self.traffic_route_stop(ship)
            if target_port is None and not ship.route_plan:
                destination = self.ports_by_name.get(ship.destination)
                if destination is None:
                    destination = self.choose_traffic_destination()
                    if destination is None:
                        continue
                    ship.destination = destination.name
                target_x, target_y, target_port = destination.x, destination.y, destination

            dx = target_x - ship.x
            dy = target_y - ship.y
            distance = math.hypot(dx, dy)

            if combat_target is None and not ship.retreating and target_port is not None and distance < 205.0:
                used = occupied_berths.setdefault(target_port.name, set())
                available = [slot for slot in range(PORT_BERTH_COUNT) if slot not in used]
                if available:
                    slot = min(available, key=lambda value: abs(value - PORT_BERTH_CENTER_SLOT) + self.rng.random() * 0.2)
                    used.add(slot)
                    ship.berth_port = target_port.name
                    ship.berth_slot = slot
                    ship.port_dwell = self.traffic_port_dwell(ship)
                    if ship.fleet_id:
                        ship.port_dwell += min(12.0, max(0, ship.fleet_size - 1) * 3.0)
                    self.traffic_port_call_started(ship, target_port)
                    self.replenish_npc_ship_at_port(ship)
                    ship.x, ship.y = self.harbour_berth_position(target_port, slot)
                    ship.vx = ship.vy = 0.0
                    ship.heading = target_port.exit_heading
                    continue
                ship.x, ship.y = self.harbour_holding_position(target_port, ship)
                ship.vx = ship.vy = 0.0
                ship.heading = target_port.exit_heading
                ship.port_queue_wait = self.rng.uniform(4.0, 7.5)
                continue

            if (combat_target is None and not ship.retreating and target_port is None
                    and ship.route_kind == "naval patrol" and distance < 145.0):
                ship.x, ship.y = target_x, target_y
                ship.vx = ship.vy = 0.0
                ship.route_wait = self.rng.uniform(7.0, 13.0)
                continue

            navigation_target = (target_x, target_y)
            if ship.retreating:
                desired = ship.heading
            elif approach_target is not None:
                battle_target_x, battle_target_y = self._npc_approach_target_position(approach_target)
                navigation_target = (battle_target_x, battle_target_y)
                battle_dx = battle_target_x - ship.x
                battle_dy = battle_target_y - ship.y
                battle_bearing = math.degrees(math.atan2(battle_dy, battle_dx))
                desired = battle_bearing
            elif combat_target is not None:
                battle_target_x, battle_target_y = self._battle_target_position(combat_target)
                battle_dx = battle_target_x - ship.x
                battle_dy = battle_target_y - ship.y
                battle_distance = math.hypot(battle_dx, battle_dy)
                battle_bearing = math.degrees(math.atan2(battle_dy, battle_dx))
                desired = self._broadside_course(battle_bearing, ship.heading, battle_distance)
            else:
                desired = math.degrees(math.atan2(dy, dx))
                point = self.fleet_formation_point(ship)
                if point and not ship.retreating:
                    members = self.fleet_members(ship)
                    leader = min(members, key=lambda member: getattr(member, "formation_slot", 0))
                    leader_at_port = bool(getattr(leader, "berth_port", "") and getattr(leader, "port_dwell", 0.0) > 0.0)
                    if not leader_at_port:
                        navigation_target = point
                        desired = math.degrees(math.atan2(point[1] - ship.y, point[0] - ship.x))

            ship_clearance_radius = SHIP_COLLISION_RADII.get(ship.ship_type, 32.0)
            if combat_target is None and not ship.retreating:
                route_distance = math.hypot(navigation_target[0] - ship.x, navigation_target[1] - ship.y)
                turn_margin = 18.0 if route_distance < 480.0 else 42.0 + min(55.0, route_distance * 0.028)
                desired = self.navigation_heading_for_vessel(
                    ship, navigation_target[0], navigation_target[1], dt,
                    clearance=ship_clearance_radius + turn_margin,
                    horizon=3200.0, repath_interval=1.6,
                )
            else:
                desired = self.navigation_heading_for_course(
                    ship, desired, dt, clearance=ship_clearance_radius + 82.0,
                    horizon=1900.0, repath_interval=1.5,
                )
            desired += self.vessel_crew_steering_error(ship)
            desired = self.npc_yielding_heading(ship, desired, target_player=(combat_target is self),
                                                target_x=navigation_target[0], target_y=navigation_target[1])
            difference = angle_difference(desired, ship.heading)
            ship_stats = SHIP_CLASSES.get(ship.ship_type, SHIP_CLASSES["Sloop"])
            speed = math.hypot(ship.vx, ship.vy)
            turn_rate = (7.0 + min(speed, 170.0) * 0.19) * float(ship_stats.get("turn", 1.0))
            turn_rate *= ship_customisation_effects(getattr(ship, "customisation", None))["turn"]
            turn_rate *= 0.96 + normalise_ship_quality(getattr(ship, "quality", None))["crew"] * 0.04
            turn_rate *= self.vessel_crew_efficiency(ship, "movement")
            turn_rate *= self.weather_turn_factor()
            ship.heading = (ship.heading + clamp(difference, -turn_rate * dt, turn_rate * dt)) % 360.0
            heading = math.radians(ship.heading)
            forward_x, forward_y = math.cos(heading), math.sin(heading)
            side_x, side_y = -forward_y, forward_x
            profile = TRAFFIC_ROLES[ship.role]
            if approach_target is not None:
                approach_distance = math.hypot(navigation_target[0] - ship.x, navigation_target[1] - ship.y)
                approach_thrust = 48.0 if approach_distance > 420.0 else (24.0 if approach_distance > 185.0 else 7.0)
                thrust = self.npc_propulsion_thrust(ship, approach_thrust)
            else:
                thrust = self.npc_propulsion_thrust(ship, profile["speed"] * 0.62)
            ship.vx += forward_x * thrust * dt
            ship.vy += forward_y * thrust * dt
            forward_speed = ship.vx * forward_x + ship.vy * forward_y
            lateral_speed = ship.vx * side_x + ship.vy * side_y
            sea_drag = self.WEATHER_PROFILES[self.weather_name]["sea"]
            lateral_speed *= math.exp(-(0.92 + sea_drag * 1.1) * dt)
            forward_speed *= math.exp(-(0.115 + sea_drag * 0.24) * dt)
            ship.vx = forward_x * forward_speed + side_x * lateral_speed
            ship.vy = forward_y * forward_speed + side_y * lateral_speed
            speed = math.hypot(ship.vx, ship.vy)
            maximum = profile["speed"] * self.vessel_crew_efficiency(ship, "movement")
            if speed > maximum:
                ship.vx *= maximum / speed
                ship.vy *= maximum / speed
            ship.x += ship.vx * dt
            ship.y += ship.vy * dt
            old_heading = ship.heading
            ship.x, ship.y, ship.vx, ship.vy, collided = self.resolve_ship_land_collision(
                ship.x, ship.y, ship.vx, ship.vy, SHIP_COLLISION_RADII.get(ship.ship_type, 32.0)
            )
            if collided:
                ship.heading = (old_heading + self.rng.choice([-1, 1]) * self.rng.uniform(48.0, 82.0)) % 360.0
                ship.vx *= 0.42
                ship.vy *= 0.42
                self.invalidate_navigation_route(ship)
                setattr(ship, "_navigation_course_heading", None)
            self.apply_reef_damage(ship, dt, kind="npc", ship_radius=SHIP_COLLISION_RADII.get(ship.ship_type, 32.0))

    def _ship_collision_bodies(self):
        bodies = []
        bodies.append({
            "entity": self,
            "x_key": "ship_x", "y_key": "ship_y", "vx_key": "ship_vx", "vy_key": "ship_vy",
            "radius": SHIP_COLLISION_RADII.get(self.current_ship, 34.0) + 3.0,
            "mass": max(1.0, self.player_max_hull / 95.0), "player": True,
            "static": bool(self.docked_port),
        })
        for ship in self.fleet:
            if ship.hull > 0 and not getattr(ship, "parked_port", ""):
                bodies.append({
                    "entity": ship, "x_key": "x", "y_key": "y", "vx_key": "vx", "vy_key": "vy",
                    "radius": SHIP_COLLISION_RADII.get(ship.ship_type, 32.0),
                    "mass": max(0.9, ship.max_hull / 100.0), "player": False, "static": False,
                })
        for ship in self.pirates:
            if not ship.dead:
                bodies.append({
                    "entity": ship, "x_key": "x", "y_key": "y", "vx_key": "vx", "vy_key": "vy",
                    "radius": SHIP_COLLISION_RADII.get(ship.ship_type, 32.0),
                    "mass": max(0.9, ship.max_hull / 6.5), "player": False, "static": False,
                })
        for ship in self.traffic_ships:
            if ship.hull > 0:
                bodies.append({
                    "entity": ship, "x_key": "x", "y_key": "y", "vx_key": "vx", "vy_key": "vy",
                    "radius": SHIP_COLLISION_RADII.get(ship.ship_type, 32.0),
                    "mass": max(0.9, ship.max_hull / 6.5), "player": False, "static": bool(getattr(ship, "port_dwell", 0.0) > 0.0),
                })
        return bodies

    @staticmethod
    def _body_value(body, key):
        return getattr(body["entity"], body[key])

    @staticmethod
    def _set_body_value(body, key, value):
        setattr(body["entity"], body[key], value)

    def resolve_ship_collisions(self, dt=0.04):
        bodies = self._ship_collision_bodies()
        if len(bodies) < 2:
            return
        cell_size = 144.0
        player_bumped = False
        positions_changed = False
        for _ in range(5):
            buckets = {}
            for index, body in enumerate(bodies):
                x = self._body_value(body, "x_key")
                y = self._body_value(body, "y_key")
                cell = (math.floor(x / cell_size), math.floor(y / cell_size))
                buckets.setdefault(cell, []).append(index)
            for cell, indexes in buckets.items():
                for offset_x in (-1, 0, 1):
                    for offset_y in (-1, 0, 1):
                        neighbour = (cell[0] + offset_x, cell[1] + offset_y)
                        for index_a in indexes:
                            for index_b in buckets.get(neighbour, ()):
                                if index_a >= index_b:
                                    continue
                                a, b = bodies[index_a], bodies[index_b]
                                ax = self._body_value(a, "x_key")
                                ay = self._body_value(a, "y_key")
                                bx = self._body_value(b, "x_key")
                                by = self._body_value(b, "y_key")
                                dx, dy = bx - ax, by - ay
                                distance = math.hypot(dx, dy)
                                minimum = a["radius"] + b["radius"]
                                if distance >= minimum:
                                    continue
                                if distance < 0.001:
                                    angle = (index_a * 2.399963229728653 + index_b) % math.tau
                                    nx, ny, distance = math.cos(angle), math.sin(angle), 0.001
                                else:
                                    nx, ny = dx / distance, dy / distance
                                overlap = minimum - distance + 0.8
                                inverse_a = 0.0 if a["static"] or a["player"] else 1.0 / max(0.25, a["mass"])
                                inverse_b = 0.0 if b["static"] or b["player"] else 1.0 / max(0.25, b["mass"])
                                inverse_total = inverse_a + inverse_b
                                if inverse_total <= 0.0:
                                    continue
                                positions_changed = True
                                move_a = overlap * inverse_a / inverse_total
                                move_b = overlap * inverse_b / inverse_total
                                self._set_body_value(a, "x_key", ax - nx * move_a)
                                self._set_body_value(a, "y_key", ay - ny * move_a)
                                self._set_body_value(b, "x_key", bx + nx * move_b)
                                self._set_body_value(b, "y_key", by + ny * move_b)
                                avx = self._body_value(a, "vx_key")
                                avy = self._body_value(a, "vy_key")
                                bvx = self._body_value(b, "vx_key")
                                bvy = self._body_value(b, "vy_key")
                                relative_normal = (bvx - avx) * nx + (bvy - avy) * ny
                                if relative_normal < 0.0:
                                    restitution = 0.58
                                    impulse = -(1.0 + restitution) * relative_normal / inverse_total
                                    avx -= impulse * inverse_a * nx
                                    avy -= impulse * inverse_a * ny
                                    bvx += impulse * inverse_b * nx
                                    bvy += impulse * inverse_b * ny
                                    self._set_body_value(a, "vx_key", avx)
                                    self._set_body_value(a, "vy_key", avy)
                                    self._set_body_value(b, "vx_key", bvx)
                                    self._set_body_value(b, "vy_key", bvy)
                                if a["player"] or b["player"]:
                                    player_bumped = True
        if positions_changed:
            rebuild_spatial = getattr(self, "rebuild_npc_spatial_index", None)
            if rebuild_spatial is not None:
                rebuild_spatial()
        if player_bumped and self.ship_collision_notice_timer <= 0.0:
            self.toast_message("Ships collide! The hulls glance apart and both vessels are knocked off course.", 2.4)
            self.ship_collision_notice_timer = 2.5
        self.ship_collision_notice_timer = max(0.0, self.ship_collision_notice_timer - dt)
