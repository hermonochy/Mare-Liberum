from ..common import *
from .. import world_data as world_data_module
from ..mission_expression import MissionExpression, MissionExpressionError


class MissionMixin:
    def add_journal(self, entry):
        if entry and entry not in self.journal:
            self.journal.append(entry)
            self.journal = self.journal[-24:]

    def _mission_lookup_maps(self):
        missions = self.missions
        signature = (id(missions), len(missions))
        if getattr(self, "_mission_lookup_signature", None) != signature:
            by_id = {}
            by_label = {}
            intro = None
            for mission in missions:
                by_id[mission.mission_id] = mission
                by_label.setdefault(mission.title, mission)
                by_label.setdefault(mission.name, mission)
                if intro is None and mission.category == "intro":
                    intro = mission
            self._mission_lookup_by_id = by_id
            self._mission_lookup_by_label = by_label
            self._mission_intro_record = intro
            self._mission_lookup_signature = signature
        return self._mission_lookup_by_id, self._mission_lookup_by_label

    def active_mission(self):
        if self.active_mission_id is None:
            return None
        by_id, _ = self._mission_lookup_maps()
        return by_id.get(self.active_mission_id)

    def start_active_mission_hook(self, event_name):
        mission = self.active_mission()
        if mission and mission.sections.get(event_name):
            self.start_conversation(mission, event_name)
            return True
        return False

    def mission_state(self, mission):
        return self.mission_states.get(mission.mission_id, "available")

    def decline_mission_offer(self, mission):
        if mission is None or self.active_mission_id == mission.mission_id:
            return False
        if getattr(mission, "repeatable", False):
            self.add_journal(f"Declined offer: {mission.name}. This offer may return later.")
            return True
        self.mission_states[mission.mission_id] = "declined"
        self.add_journal(f"Declined: {mission.name}. This offer will not be available again.")
        return True

    def intro_mission_record(self):
        self._mission_lookup_maps()
        return getattr(self, "_mission_intro_record", None)

    def intro_mission_completed(self):
        if getattr(self, "world_flags", {}).get("tutorial_complete", False):
            return True
        tutorials = [mission for mission in self.missions if mission.category == "intro"]
        return not tutorials or all(self.mission_state(mission) in {"done", "declined"} for mission in tutorials)

    def requirements_met(self, mission):
        _, by_label = self._mission_lookup_maps()
        for requirement in mission.requires_done:
            target = requirement.removesuffix(": done").strip()
            matching = by_label.get(target)
            if matching is None or self.mission_state(matching) != "done":
                return False
        expression = getattr(mission, "offer_expression", "")
        if expression:
            try:
                return self.evaluate_mission_script_expression(expression)
            except MissionExpressionError:
                return False
        return True

    def mission_offer_location_matches(self, mission):
        location = str(getattr(mission, "offer_at", "port") or "port").lower()
        if location == "anywhere":
            return True
        if location == "sea":
            return self.docked_port is None
        if location in {"port", "any_port", "any_harbour", "any_harbor"}:
            return self.docked_port is not None
        if location.startswith(("near:", "at:", "port:")):
            selector, port_name = location.split(":", 1)
            port = self.ports_by_name.get(port_name.strip())
            if selector in {"at", "port"}:
                return bool(port and self.docked_port == port.name)
            return bool(port and math.hypot(port.x - self.ship_x, port.y - self.ship_y) <= 1500.0)
        if location in {"near_ship", "near_vessel"}:
            vessels = [ship for ship in self.traffic_ships if ship.hull > 0]
            vessels.extend(ship for ship in self.pirates if not ship.dead and ship.hull > 0)
            return any(math.hypot(ship.x - self.ship_x, ship.y - self.ship_y) <= 650.0 for ship in vessels)
        if location in {"near_wreck", "near_shipwreck"}:
            return any(math.hypot(site.x - self.ship_x, site.y - self.ship_y) <= 700.0 for site in self.shipwrecks if not site.surface_salvaged)
        if location.startswith("region:"):
            return self.current_player_region() == location.split(":", 1)[1].strip()
        return self.docked_port == location

    def mission_is_visible(self, mission):
        if mission.category != "intro" and not self.intro_mission_completed():
            return False
        for expression in (getattr(mission, "show_expression", ""), getattr(mission, "display_expression", "")):
            if expression and not self.evaluate_mission_script_expression(expression):
                return False
        return True

    def available_missions_at_port(self):
        if self.active_mission_id is not None or self.docked_port is None or not self.intro_mission_completed():
            return []
        available = [
            mission for mission in self.missions
            if mission.category not in {"intro", "ambient", "event"}
            and not mission.ambient
            and not mission.event_expression
            and not getattr(mission, "offer_expression", "")
            and self.mission_state(mission) == "available"
            and (
                mission.source.lower() in {"", "any port", "any harbour", "any harbor", "*"}
                and mission.offer_at in {"port", "any_port", "any_harbour", "any_harbor"}
                or mission.source == self.docked_port
            )
            and self.mission_offer_location_matches(mission)
            and self.mission_is_visible(mission)
            and self.requirements_met(mission)
        ]
        priority = {"main": 0, "side": 1}
        return sorted(available, key=lambda mission: (priority.get(mission.category, 2), mission.name))

    def available_intro_mission_at_port(self):
        if self.active_mission_id is not None or self.docked_port is None:
            return None
        return next((
            mission for mission in self.missions
            if mission.category == "intro"
            and mission.source == self.docked_port
            and self.mission_offer_location_matches(mission)
            and self.mission_is_visible(mission)
            and self.mission_state(mission) == "available"
            and self.requirements_met(mission)
        ), None)

    def mission_spawn_position(self, mission, index, count):
        center_x = mission.battlefield_x
        center_y = mission.battlefield_y
        if center_x is None or center_y is None:
            angle = math.radians(self.ship_heading + 180.0)
            center_x = self.ship_x + math.cos(angle) * 720.0
            center_y = self.ship_y + math.sin(angle) * 720.0

        base_angle = math.tau * index / max(1, count)
        polygons = list(self.land) + [site.polygon for site in self.treasure_sites]
        for attempt in range(720):
            angle = base_angle + (attempt % 36) * math.tau / 36.0 + self.rng.uniform(-0.08, 0.08)
            radius = 125.0 + (attempt // 36) * 14.0
            x = center_x + math.cos(angle) * radius
            y = center_y + math.sin(angle) * radius
            if any(point_in_polygon((x, y), polygon) for polygon in polygons):
                continue
            if not self.reef_clear_at(x, y, 100.0):
                continue
            too_close_to_shore = False
            for polygon in polygons:
                _, distance = nearest_polygon_edge(x, y, polygon)
                if distance < 58:
                    too_close_to_shore = True
                    break
            if too_close_to_shore:
                continue
            if any(math.hypot(x - port.x, y - port.y) < 245 for port in self.ports):
                continue
            if any(not pirate.dead and math.hypot(x - pirate.x, y - pirate.y) < 76 for pirate in self.pirates):
                continue
            return x, y
        return None

    def mission_support_roster(self, mission):
        rosters = {
            "Clear the Cutlass Shoals": [
                ("HMS Resolute", "Brigantine"),
                ("HMS Swift", "Schooner"),
            ],
            "The Gallows Tide": [
                ("Marta's Mercy", "Brigantine"),
                ("The Free Wind", "Brig"),
                ("Peregrine", "Schooner"),
            ],
            "The Black Fleet Rises": [
                ("Bonny's Resolve", "Corvette"),
                ("The Fortune", "Brig"),
                ("The Sea Flower", "Brigantine"),
            ],
            "The Last Broadside": [
                ("Bonny's Resolve", "Corvette"),
                ("The Resolute", "Frigate"),
                ("The Fortune", "Brig"),
                ("The Free Wind", "Brigantine"),
            ],
            "A Convoy in the Shoals": [
                ("Mariner's Rest Guard", "Brigantine"),
                ("Open Door", "Brig"),
                ("Little Gull Patrol", "Schooner"),
            ],
        }
        if mission.objective_type != "kills":
            return []
        if mission.name in rosters:
            return rosters[mission.name]
        if mission.category != "main":
            return []
        target_count = max(1, int(mission.objective_count))
        reward = int(mission.reward)
        if reward < 800:
            support_count = min(3, max(2, target_count))
            ship_types = ["Brigantine", "Schooner", "Brig"]
        elif reward < 1200:
            support_count = min(4, max(3, target_count))
            ship_types = ["Brig", "Brigantine", "Corvette", "Schooner"]
        elif reward < 1600:
            support_count = min(5, max(3, target_count))
            ship_types = ["Corvette", "Brig", "Frigate", "Brigantine", "Schooner"]
        else:
            support_count = min(6, max(3, target_count + 1))
            ship_types = ["Frigate", "Corvette", "Brig", "Brigantine", "Schooner", "Corvette"]
        return [("", ship_types[index]) for index in range(support_count)]

    def spawn_mission_support_fleet(self, mission):
        roster = self.mission_support_roster(mission)
        if not roster or any(getattr(ship, "mission_support_for", "") == mission.mission_id for ship in self.fleet):
            return []
        original_count = len(self.active_fleet_entries())
        total_count = original_count + len(roster)
        spawned = []
        for offset, (name, ship_type) in enumerate(roster):
            if not name or name in self.used_ship_names:
                name = generate_ship_name(self.rng, self.used_ship_names)
            self.used_ship_names.add(name)
            stats = SHIP_CLASSES[ship_type]
            quality = roll_ship_quality(self.rng)
            maximum_hull = max(1, int(round(stats["hull"] * ship_hull_quality(quality))))
            hull = max(1, int(round(maximum_hull * 0.90)))
            x, y = self.fleet_formation_target(original_count + offset, total_count, "follow")
            safe_position = self.find_safe_water_position(
                x, y, clearance=SHIP_COLLISION_RADII.get(ship_type, 32.0) + 24.0
            ) if hasattr(self, "find_safe_water_position") else None
            if safe_position:
                x, y = safe_position
            support = FleetShip(
                name, ship_type, x, y, self.ship_heading, hull, maximum_hull,
                quality=quality,
            )
            support.mission_support_for = mission.mission_id
            support.customisation["cannon_type"] = roll_npc_cannon_type(self.rng, ship_type, "naval patrol")
            support.cannon_loadout = default_cannon_loadout(
                ship_type, support.customisation["cannon_type"], support.upgrades.get("cannons", 0)
            )
            support.anchor_x = x
            support.anchor_y = y
            support.cooldown = self.rng.uniform(0.5, 1.2)
            self.fleet.append(support)
            spawned.append(support)
        if spawned:
            names = ", ".join(ship.name for ship in spawned)
            self.add_journal(f"Allied naval support assigned for {mission.name}: {names}. These ships will engage the mission's marked enemy vessels independently of your fleet orders.")
            self.toast_message(f"ALLIED SUPPORT JOINED: {names}", 6.0)
        return spawned

    def remove_mission_support_fleet(self, mission_id):
        departing = [ship for ship in self.fleet if getattr(ship, "mission_support_for", "") == mission_id]
        if not departing:
            return
        for ship in departing:
            self.fleet.remove(ship)
        self.add_journal(f"The allied squadron assigned to {mission_id} has returned to its own station.")
        self.toast_message("The allied squadron is released from the operation.", 4.0)

    def spawn_mission_fleet(self, mission):
        self.spawn_mission_support_fleet(mission)
        existing = [
            pirate for pirate in self.pirates
            if not pirate.dead and pirate.mission_id == mission.mission_id and pirate.objective_target
        ]
        if len(existing) >= mission.objective_count:
            self.mission_fleet_spawned = True
            return
        names = list(mission.enemy_names)
        while len(names) < mission.objective_count:
            names.append(generate_ship_name(self.rng, self.used_ship_names))
        names = names[:mission.objective_count]
        self.used_ship_names.update(names)
        spawned = list(existing)
        for index in range(len(existing), len(names)):
            name = names[index]
            position = self.mission_spawn_position(mission, index, len(names))
            if position is None:
                continue
            x, y = position
            heading = math.degrees(math.atan2(self.ship_y - y, self.ship_x - x)) % 360.0
            ship_type = self.rng.choice(["Cutter", "Sloop", "Xebec", "Schooner", "Brigantine", "Brig", "Corvette", "Frigate"])
            stats = SHIP_CLASSES[ship_type]
            quality = roll_ship_quality(self.rng)
            hull = max(6, int(round(stats["hull"] / 17.0 * ship_hull_quality(quality))))
            pirate = PirateShip(
                name,
                x,
                y,
                heading,
                hull=hull,
                max_hull=hull,
                side_choice=self.rng.choice([-1, 1]),
                wander=self.rng.random() * 6.0,
                mission_id=mission.mission_id,
                objective_target=True,
                ship_type=ship_type,
                gun_count=min(10, max_broadside_guns(ship_type)),
                reload_seconds=float(stats["reload"]),
                cannon_type=roll_npc_cannon_type(self.rng, ship_type, FACTION_SETTINGS["PIRATE_FACTION"] if mission.enemy_faction == FACTION_SETTINGS["PIRATE_FACTION"] else "naval patrol"),
                quality=quality,
                faction=mission.enemy_faction,
                scripted_mission_target=True,
            )
            self.pirates.append(pirate)
            spawned.append(pirate)
        self.mission_fleet_spawned = len(spawned) == mission.objective_count
        if self.mission_fleet_spawned:
            self.toast_message(
                f"Enemy fleet sighted near {mission.battlefield}! {len(spawned)} named ships are on your chart.",
                6.0,
            )
            self.add_journal(f"Enemy fleet located near {mission.battlefield}: " + ", ".join(p.name for p in spawned) + ".")
        else:
            self.toast_message(
                f"Enemy fleet sighting near {mission.battlefield} is incomplete. Check the gold chart marker.",
                6.0,
            )
            self.add_journal(f"Warning: only {len(spawned)} of {mission.objective_count} mission ships were placed near {mission.battlefield}.")

    def mission_source_label(self, mission):
        source = str(getattr(mission, "source", "") or "").strip()
        if source.lower() in {"", "any port", "any harbour", "any harbor", "*"}:
            return "Any harbour"
        return source

    def mission_origin(self, mission):
        if getattr(self, "active_mission_id", None) == mission.mission_id:
            return getattr(self, "mission_origin_port", "") or mission.source
        return mission.source

    def mission_route_stops(self, mission):
        return [self.mission_origin(mission)] + [stop.port for stop in getattr(mission, "waypoints", [])] + [mission.destination]

    def mission_route_distance(self, mission):
        source = self.ports_by_name.get(self.mission_origin(mission))
        destination = self.ports_by_name.get(mission.destination)
        if source is None or destination is None:
            return 0.0
        if mission.objective_type == "kills" and mission.battlefield_x is not None and mission.battlefield_y is not None:
            first_leg = math.hypot(mission.battlefield_x - source.x, mission.battlefield_y - source.y)
            second_leg = math.hypot(destination.x - mission.battlefield_x, destination.y - mission.battlefield_y)
            return first_leg + second_leg
        if getattr(mission, "waypoints", None):
            ports = [self.ports_by_name.get(name) for name in self.mission_route_stops(mission)]
            if any(port is None for port in ports):
                return 0.0
            return sum(math.hypot(b.x - a.x, b.y - a.y) for a, b in zip(ports, ports[1:]))
        return math.hypot(destination.x - source.x, destination.y - source.y)

    def mission_route_description(self, distance):
        if distance < 1500:
            return "a short island passage"
        if distance < 3000:
            return "a neighbouring-island crossing"
        if distance < 4500:
            return "a regional passage"
        if distance < 7000:
            return "a long inter-island voyage"
        if distance < 12000:
            return "an extended open-water voyage"
        return "a major ocean crossing"

    def mission_objective_target_name(self, mission):
        target = str(getattr(mission, "objective_target", ""))
        wreck = next((item for item in getattr(self, "shipwrecks", []) if item.wreck_id == target or item.name == target), None)
        return wreck.name if wreck else target.replace("_", " ").title()

    def mission_route_brief(self, mission):
        if mission.category == "intro" and not mission.destination:
            return f"LESSON: {mission.description}"
        if mission.objective_type == "explore":
            return f"Objective: sail to {mission.objective_target} and make a close survey of the island."
        if mission.objective_type == "salvage":
            return f"Objective: recover the surface and deep salvage from the wreck {self.mission_objective_target_name(mission)}."
        if mission.objective_type == "discover_wreck":
            return f"Objective: locate and identify the wreck {self.mission_objective_target_name(mission)}."
        distance = self.mission_route_distance(mission)
        description = self.mission_route_description(distance)
        route = f"The full chart distance is about {distance:,.0f} chart units: {description}. Allow extra time to skirt reefs and shoals."
        if getattr(mission, "waypoints", None):
            stops = " → ".join(self.mission_route_stops(mission))
            calls = "; ".join(f"{stop.port}: {stop.objective}" for stop in mission.waypoints)
            return f"Route: {stops}. {route} Required calls: {calls}. Each call must be completed in order before the final destination will accept the voyage."
        if mission.objective_type == "kills" and mission.battlefield:
            return f"Route note: {route} The course runs via {mission.battlefield}, then on to {mission.destination}."
        return f"Route note: {route} Your destination is {mission.destination}."

    def mission_navigation_target(self, mission=None):
        mission = mission or self.active_mission()
        if mission is None:
            return None
        if mission.objective_type == "kills" and not self.mission_returning:
            if mission.battlefield_x is not None and mission.battlefield_y is not None:
                return mission.battlefield, mission.battlefield_x, mission.battlefield_y, "battlefield"
            return mission.battlefield or "Enemy waters", self.ship_x, self.ship_y, "battlefield"
        if mission.objective_type == "explore":
            target = self.mission_objective_coordinates(mission)
            if target:
                return mission.objective_target, target[0], target[1], "island"
        if mission.objective_type in {"salvage", "discover_wreck"}:
            wreck = next((item for item in self.shipwrecks if item.wreck_id == mission.objective_target or item.name == mission.objective_target), None)
            if wreck:
                return wreck.name, wreck.x, wreck.y, "wreck"
        waypoints = getattr(mission, "waypoints", [])
        waypoint_index = max(0, int(getattr(self, "mission_waypoint_index", 0)))
        if waypoint_index < len(waypoints):
            stop = waypoints[waypoint_index]
            port = self.ports_by_name.get(stop.port)
            if port:
                return port.name, port.x, port.y, "waypoint"
        port = self.ports_by_name.get(mission.destination)
        if port:
            return port.name, port.x, port.y, "port"
        return None

    def navigation_target(self):
        story_target = self.mission_navigation_target()
        if story_target:
            return story_target
        treasure_target = self.treasure_navigation_target()
        if treasure_target:
            return treasure_target
        candidates = []
        for job in getattr(self, "active_day_jobs", []):
            target_position = self.day_job_target_position(job) if job.kind in {"rescue", "bounty", "survey", "salvage"} else None
            if target_position and job.stage in {"rescue", "hunt", "survey", "salvage"}:
                x, y = target_position
                label_prefix = {"bounty": "Bounty", "rescue": "Rescue", "survey": "Survey", "salvage": "Salvage"}[job.kind]
                label = f"{label_prefix} · {job.target_name or job.destination}"
                kind = job.kind
            else:
                port = self.ports_by_name.get(job.destination)
                if port is None:
                    continue
                x, y = port.x, port.y
                label = job.destination
                kind = "day_job"
            candidates.append((math.hypot(x - self.ship_x, y - self.ship_y), label, x, y, kind))
        if not candidates:
            return None
        _, label, x, y, kind = min(candidates, key=lambda entry: entry[0])
        return label, x, y, kind

    def mission_guidance_text(self, mission=None):
        mission = mission or self.active_mission()
        if mission is None:
            return ""
        def finish(text):
            remaining = float(getattr(self, "mission_deadline_remaining", 0.0))
            if getattr(self, "active_mission_id", None) == mission.mission_id and remaining > 0.0:
                total_minutes = max(1, int(math.ceil(remaining / 60.0)))
                hours, minutes = divmod(total_minutes, 60)
                clock = f"{hours}h {minutes:02d}m" if hours else f"{minutes}m"
                return f"{text}  •  DEADLINE {clock}"
            return text
        if mission.category == "intro":
            if mission.destination:
                return finish(f"SAIL TO {mission.destination.upper()}  •  {mission.description}")
            return finish(f"LESSON: {mission.description}")
        if mission.objective_type == "kills":
            if self.mission_returning:
                return finish(f"RETURN TO {mission.destination.upper()}  •  berth there for your debrief")
            return finish(f"SAIL TO {mission.battlefield.upper()}  •  SINK {self.mission_kills}/{mission.objective_count} TARGET SHIPS")
        if mission.objective_type == "explore":
            return finish(f"EXPLORE {mission.objective_target.upper()}  •  CLOSE THE DISTANCE TO THE ISLAND")
        if mission.objective_type == "salvage":
            return finish(f"SALVAGE THE WRECK OF {self.mission_objective_target_name(mission).upper()}")
        if mission.objective_type == "discover_wreck":
            return finish(f"LOCATE THE WRECK OF {self.mission_objective_target_name(mission).upper()}")
        waypoints = getattr(mission, "waypoints", [])
        waypoint_index = max(0, int(getattr(self, "mission_waypoint_index", 0)))
        if waypoint_index < len(waypoints):
            stop = waypoints[waypoint_index]
            return finish(f"SAIL TO {stop.port.upper()}  •  {stop.objective.upper()}  •  PORT CALL {waypoint_index + 1}/{len(waypoints)}")
        if waypoints:
            return finish(f"ALL PORT CALLS COMPLETE  •  SAIL TO {mission.destination.upper()} FOR FINAL DELIVERY")
        return finish(f"SAIL TO {mission.destination.upper()}  •  follow the gold route on your chart")

    def mission_reward_label(self, mission):
        if getattr(mission, "script_reward_mode", False):
            return "payment depends on your choices"
        return f"{mission.reward:,} gold"

    def award_mission_script_reward(self, mission, amount):
        amount = int(amount)
        if amount <= 0:
            return 0
        self.gold = max(0, int(self.gold) + amount)
        if mission is not None:
            if getattr(self, "mission_script_reward_mission_id", None) != mission.mission_id:
                self.mission_script_reward_mission_id = mission.mission_id
                self.mission_script_reward_total = 0
            self.mission_script_reward_total = max(0, int(getattr(self, "mission_script_reward_total", 0))) + amount
        self.add_journal(f"Received {amount:,} gold from {mission.name if mission is not None else 'a conversation' }.")
        self.toast_message(f"REWARD RECEIVED: +{amount:,} GOLD", 4.5)
        return amount

    def resolve_mission_start_port(self, mission):
        source = str(getattr(mission, "source", "") or "").strip()
        if source.lower() not in {"", "any port", "any harbour", "any harbor", "*"}:
            return source
        if self.docked_port:
            return self.docked_port
        nearest = min(
            self.ports,
            key=lambda port: math.hypot(port.x - self.ship_x, port.y - self.ship_y),
            default=None,
        )
        return nearest.name if nearest else ""

    def accept_mission(self, mission, start_accept_dialogue=True):
        if mission is None:
            return False
        accept_expression = getattr(mission, "accept_expression", "")
        if accept_expression and not self.evaluate_mission_script_expression(accept_expression):
            self.toast_message("This contract is not yet available for acceptance.", 4.0)
            return False
        if self.active_mission_id is not None:
            self.toast_message("You already have a voyage to finish.")
            return False
        if mission.category == "intro" and self.docked_port and getattr(self, "port_menu_open", False):
            self.close_port_menu()
        self.mission_states[mission.mission_id] = "active"
        self.active_mission_id = mission.mission_id
        self.mission_origin_port = self.resolve_mission_start_port(mission)
        if getattr(self, "mission_script_reward_mission_id", None) != mission.mission_id:
            self.mission_script_reward_mission_id = mission.mission_id
            self.mission_script_reward_total = 0
        self.mission_kills = 0
        self.mission_waypoint_index = 0
        self.mission_returning = False
        self.mission_completion_started = False
        self.mission_fleet_spawned = False
        self.mission_result_timer = 0.0
        self.mission_deadline_remaining = max(0.0, float(getattr(mission, "deadline_seconds", 0.0)))
        self.mission_result_open = False
        self.add_journal(f"Accepted: {mission.name}. {mission.description}")
        if mission.objective_type == "kills":
            self.spawn_mission_fleet(mission)
            self.toast_message(
                f"Voyage accepted: {mission.name}. {self.mission_route_brief(mission)}",
                6.0,
            )
        else:
            self.toast_message(f"Voyage accepted: {mission.name}. {self.mission_route_brief(mission)}", 5.0)
        if start_accept_dialogue and mission.sections.get("accept"):
            self.start_conversation(mission, "accept")
        return True

    def start_conversation(self, mission, event, on_end=None, continuation=None):
        nodes = mission.sections.get(event, []) if mission else []
        if not nodes:
            if continuation:
                self.resume_conversation_continuation(continuation)
            elif on_end:
                on_end()
            return
        self.dialogue_speaker = mission.section_speakers.get(event, mission.speaker) if mission else "Harbourmaster"
        self.conversation = None
        conversation = Conversation(self, mission, nodes, on_end, event, continuation)
        if not conversation.ended:
            self.conversation = conversation

    def resume_conversation_continuation(self, continuation):
        if not isinstance(continuation, dict):
            return
        action = str(continuation.get("action", ""))
        mission_id = str(continuation.get("mission_id", ""))
        mission = next((item for item in self.missions if item.mission_id == mission_id), None)
        if action == "trigger_port_visit":
            port = self.ports_by_name.get(str(continuation.get("port_name", "")))
            if port is not None:
                self.trigger_port_visit(port)
        elif action == "start_completion" and mission is not None:
            self.start_completion_conversation(
                mission,
                continuation={"action": "complete_mission", "mission_id": mission.mission_id},
            )
        elif action == "complete_mission" and mission is not None:
            if self.active_mission_id == mission.mission_id and self.mission_completion_started:
                self.complete_mission(mission)
        elif action == "finish_ambient_scene" and hasattr(self, "finish_ambient_scene"):
            self.finish_ambient_scene(mission_id)

    def story_lead_after(self, completed_mission):
        if completed_mission.category != "main":
            return ""
        for candidate in self.missions:
            if candidate.category != "main" or self.mission_state(candidate) != "available":
                continue
            if candidate.source == completed_mission.destination:
                continue
            required_titles = {item.removesuffix(": done").strip() for item in candidate.requires_done}
            if completed_mission.title not in required_titles:
                continue
            other_requirements_met = True
            for required_title in required_titles - {completed_mission.title}:
                required_mission = next((item for item in self.missions if item.title == required_title or item.name == required_title), None)
                if required_mission is None or self.mission_state(required_mission) != "done":
                    other_requirements_met = False
                    break
            if not other_requirements_met:
                continue
            if candidate.lead:
                return candidate.lead
            port = self.ports_by_name.get(candidate.source)
            detail = port.description if port else "a busy harbour on the trade routes"
            return (
                f"Before you go, {candidate.speaker} has been asking after you at {candidate.source}. "
                f"{detail} It is not urgent; there are other ports and other work between here and there."
            )
        return ""

    def start_completion_conversation(self, mission, on_end=None, continuation=None):
        nodes = list(mission.sections.get("complete", []))
        lead = self.story_lead_after(mission)
        if lead:
            nodes.append(TextNode(lead))
            self.add_journal(f"A new lead: {lead}")
        self.dialogue_speaker = mission.section_speakers.get("complete", mission.speaker)
        self.conversation = None
        conversation = Conversation(self, mission, nodes, on_end, "complete", continuation)
        if not conversation.ended:
            self.conversation = conversation

    def start_custom_conversation(self, speaker, nodes):
        self.dialogue_speaker = speaker
        self.conversation = None
        conversation = Conversation(self, None, nodes)
        if not conversation.ended:
            self.conversation = conversation

    def open_port_talk(self):
        if not self.intro_mission_completed():
            intro = self.available_intro_mission_at_port()
            if intro is not None:
                self.start_conversation(intro, "offer")
            else:
                self.start_custom_conversation(
                    "Harbour office",
                    [TextNode("Your harbour introduction is still in progress. The next lesson or passage will become available when its conditions are met.")],
                )
            return
        if self.docked_port and hasattr(self, "port_service_available") and not self.port_service_available("special_jobs"):
            self.start_custom_conversation("Harbour office", [TextNode(f"There is no special commissions office at {self.docked_port}. The harbour has no ledger for unusual contracts.")])
            return
        available = self.available_missions_at_port()
        options = []
        for mission in available:
            route = " → ".join([self.mission_source_label(mission)] + [stop.port for stop in getattr(mission, "waypoints", [])] + [mission.destination])
            options.append(OptionNode(
                f"{mission.name} — {route} — {self.mission_reward_label(mission)}. {mission.description}",
                [CommandNode("mission_offer", mission.mission_id)],
            ))
        if options:
            options.append(OptionNode("No, thank you.", [CommandNode("close")]))
            nodes = [TextNode("The harbourmaster opens the special commissions ledger. These are personal contracts and unusual assignments, separate from the ordinary work posted on the job board."), ChoiceNode(options)]
        else:
            nodes = [TextNode("The harbourmaster checks the special commissions ledger. There are no special assignments available here at present. Ordinary cargo and local work can be found on the job board.")]
        self.start_custom_conversation("Harbourmaster", nodes)

    def open_intro_mission_offer(self):
        mission = self.available_intro_mission_at_port()
        if mission is None:
            message = "You have completed the harbour introduction. The next chapter is yours to choose." if self.intro_mission_completed() else "The harbour introduction continues as you travel. The next lesson will begin when you reach the right moment in your voyage."
            self.start_custom_conversation("Harbour office", [TextNode(message)])
            return
        self.start_conversation(mission, "offer")

    @staticmethod
    def make_option(text, command):
        return OptionNode(text, [CommandNode(command)])

    def open_mission_offer(self):
        available = self.available_missions_at_port()
        if not available:
            active = self.active_mission()
            if active:
                if active.objective_type == "kills":
                    if self.mission_returning:
                        message = (
                            f"The harbourmaster says, \"All {active.objective_count} target ships are down. "
                            f"Return to {active.destination} and make fast for your debrief, captain.\""
                        )
                    else:
                        message = (
                            f"The harbourmaster taps the chart. \"Your orders are to sail for {active.battlefield}. "
                            f"You have sunk {self.mission_kills} of {active.objective_count} named enemy ships. "
                            f"The gold marker shows the battle waters.\""
                        )
                elif getattr(active, "waypoints", []):
                    target = self.mission_navigation_target(active)
                    next_port = target[0] if target else active.destination
                    message = f"The harbourmaster taps the marked route. \"Your next required call is {next_port}, captain. {self.mission_guidance_text(active)}. The remaining calls must be made in order before {active.destination}.\""
                else:
                    message = f"The harbourmaster taps your chart. \"Your business is not finished. Sail to {active.destination}, captain. Follow the gold route on your chart.\""
            else:
                message = "The harbourmaster turns a page in the ledger. \"No new work just now. Check the notice board another day, or listen for news in the taverns.\""
            nodes = [TextNode(message)]
            if active:
                nodes.append(ChoiceNode([
                    OptionNode("Keep the contract. I will continue the voyage.", [CommandNode("close")]),
                    OptionNode("Abandon this contract.", [CommandNode("abort_mission")]),
                ]))
            self.start_custom_conversation("Harbourmaster", nodes)
            return
        if len(available) == 1:
            self.start_conversation(available[0], "offer")
            return
        options = [
            OptionNode(
                f"[{('SIDE ADVENTURE' if mission.category == 'side' else 'MAIN STORY')}] {mission.name}  —  {' → '.join([self.mission_source_label(mission)] + [stop.port for stop in getattr(mission, 'waypoints', [])] + [mission.destination])}  —  {self.mission_reward_label(mission)}  —  {mission.description}",
                [CommandNode("mission_offer", mission.mission_id)],
            )
            for mission in available
        ]
        options.append(OptionNode("Not today. I will look around the harbour first.", [CommandNode("close")]))
        self.start_custom_conversation(
            "Harbourmaster",
            [
                TextNode("The harbourmaster opens the ledger. There are several matters being discussed around the islands; some are urgent, others can wait until you have a mind for them."),
                ChoiceNode(options),
            ],
        )

    def show_mission_offer_by_id(self, mission_id):
        mission = next((item for item in self.available_missions_at_port() if item.mission_id == mission_id), None)
        if mission is None:
            self.toast_message("That posting has already been taken or is no longer available.", 3.0)
            return
        self.start_conversation(mission, "offer")

    def open_curiosities(self):
        port = self.docked_port
        options = []
        if port == "Wreckers' Moon":
            options = [
                OptionNode("Buy a salvaged brass diving bell (unique keepsake, 320 gold).", [CommandNode("purchase_unique", "Salvager's Diving Bell|320|A small brass diving bell recovered from a wreck.")]),
                OptionNode("Hear the reef pilot's secret passage through the shoals.", [CommandNode("learn_secret", "Wreckers' Moon|The reef pilot marks a safe passage through the outer shoals in your journal.")]),
            ]
            speaker = "Marda Quill, salvage broker"
        elif port == "Bellweather Cay":
            options = [
                OptionNode("Buy an astronomer's tideglass (unique keepsake, 480 gold).", [CommandNode("purchase_unique", "Bellweather Tideglass|480|A finely etched instrument for reading the height and turn of the tide.")]),
                OptionNode("Ask the observatory keeper about the strange lights.", [CommandNode("learn_secret", "Bellweather Cay|The observatory records describe blue lights moving against the current near the Drowned Kingdom.")]),
            ]
            speaker = "Keeper Orlan"
        elif port == "San Aurelio":
            options = [
                OptionNode("Buy a sealed monastery folio (unique keepsake, 600 gold).", [CommandNode("purchase_unique", "Monastery Folio|600|A sealed folio containing fragments of an old sea chronicle.")]),
                OptionNode("Ask who has been buying old charts.", [CommandNode("learn_secret", "San Aurelio|A discreet buyer named Doctor Inez Salvatierra has been collecting charts of the western shoals.")]),
            ]
            speaker = "Brother Mateo"
        elif port == "Gallows Key":
            options = [
                OptionNode("Inspect the captain's too-good-to-be-true 'royal' compass.", [CommandNode("inspect_scam", "Royal Compass|260|The brass is plated and the needle is fixed; the seller hopes you will not notice.")]),
                OptionNode("Buy a genuine privateer's signal book (unique keepsake, 390 gold).", [CommandNode("purchase_unique", "Privateer's Signal Book|390|A coded signal book used by a long-dead privateer squadron.")]),
                OptionNode("Ask which captains have been meeting here.", [CommandNode("learn_secret", "Gallows Key|Three former fleet officers have been meeting at Gallows Key to discuss the blue lights and a lost expedition.")]),
            ]
            speaker = "Silas Rook, beachcomber"
        else:
            options = [
                OptionNode("Ask after a traveller called Doctor Inez Salvatierra.", [CommandNode("learn_secret", f"{port}|A travelling scholar named Doctor Inez Salvatierra has been asking about your voyages and the old western charts.")]),
                OptionNode("Ask for a rumour worth remembering.", [CommandNode("learn_secret", f"{port}|A quay-side rumour mentions lights at sea and a bell heard beneath the water on windless nights.")]),
            ]
            speaker = "A familiar face at the quay"
        options.append(OptionNode("Leave the matter for another time.", [CommandNode("close")]))
        intro = {
            "Wreckers' Moon": "Marda Quill has a table of salvaged curiosities. She insists every item has a story, though not every story is true.",
            "Bellweather Cay": "The observatory keeper offers a look at instruments and tide records. The charts on his wall are covered in careful annotations.",
            "San Aurelio": "A monk and a travelling scholar are speaking in low voices beside the monastery gate.",
            "Gallows Key": "A beachcomber has laid out several objects on a blanket. One compass looks suspiciously new for something supposedly recovered from a Spanish wreck.",
        }.get(port, "A sailor at the quay lowers their voice and offers a little local knowledge.")
        self.start_custom_conversation(speaker, [TextNode(intro), ChoiceNode(options)])

    def purchase_unique_offer(self, payload):
        parts = payload.split("|", 2)
        if len(parts) < 2:
            return
        item, price_text = parts[:2]
        description = parts[2] if len(parts) > 2 else "A rare object from the islands."
        price = max(0, int(price_text))
        if item in getattr(self, "unique_items", []):
            self.toast_message(f"You already own {item}.", 3.5)
            return
        if self.gold < price:
            self.toast_message(f"You need {format_gold(price)} gold to buy {item}; you have {format_gold(self.gold)}.", 4.0)
            return
        self.gold -= price
        self.unique_items = getattr(self, "unique_items", [])
        self.unique_items.append(item)
        self.relics.append(item)
        self.add_journal(f"Purchased {item} for {price} gold. {description}")
        self.toast_message(f"Purchased {item} for {price} gold.", 4.0)

    def inspect_scam_offer(self, payload):
        parts = payload.split("|", 2)
        item = parts[0] if parts else "the suspicious object"
        description = parts[2] if len(parts) > 2 else "The offer is not what it seems."
        if self.rng.random() < 0.82:
            self.add_journal(f"Exposed a harbour scam: {item}. {description}")
            self.toast_message(f"You spot the fraud before paying. The seller hurriedly packs up.", 4.5)
        else:
            loss = min(self.gold, 90)
            self.gold -= loss
            self.add_journal(f"A confidence trickster distracted you while you inspected {item}; {loss} gold went missing.")
            self.toast_message(f"The seller's accomplice lifts {loss} gold while you inspect the goods.", 4.5)

    def learn_local_secret(self, payload):
        parts = payload.split("|", 1)
        place, secret = parts if len(parts) == 2 else ("A harbour", payload)
        entry = f"Local knowledge from {place}: {secret}"
        self.add_journal(entry)
        self.toast_message("You have learned something worth keeping. Check your journal.", 4.0)

    def show_port_news(self):
        port = self.ports_by_name.get(self.docked_port)
        if port is None or not self.port_service_available("harbour_news", port):
            self.toast_message("No harbour news is available here.", 3.0)
            return
        message = self.news_by_port.get(self.docked_port, "No fresh reports have reached this harbour.")
        self.start_custom_conversation("A sailor at the quay", [TextNode(message)])

    def mission_objective_coordinates(self, mission):
        target = str(getattr(mission, "objective_target", ""))
        for island in getattr(self, "dynamic_islands", []):
            if island.get("name") == target:
                polygon = island.get("polygon", [])
                if polygon:
                    return (sum(x for x, _ in polygon) / len(polygon), sum(y for _, y in polygon) / len(polygon))
        for site in self.treasure_sites:
            if site.island_name == target or site.treasure_id == target:
                polygon = site.polygon
                return (sum(x for x, _ in polygon) / len(polygon), sum(y for _, y in polygon) / len(polygon))
        return None

    def mission_objective_met(self, mission):
        target = str(getattr(mission, "objective_target", ""))
        if mission.objective_type == "explore":
            point = self.mission_objective_coordinates(mission)
            return bool(point and math.hypot(point[0] - self.ship_x, point[1] - self.ship_y) <= 900.0)
        if mission.objective_type == "salvage":
            wreck = next((item for item in self.shipwrecks if item.wreck_id == target or item.name == target), None)
            return bool(wreck and wreck.fully_salvaged)
        if mission.objective_type == "discover_wreck":
            wreck = next((item for item in self.shipwrecks if item.wreck_id == target or item.name == target), None)
            return bool(wreck and wreck.discovered)
        if mission.objective_type == "visit_port":
            return bool(self.world_flags.get(f"visited_port:{target}", False))
        if mission.objective_type == "event":
            return self.mission_event_states.get(target, {}).get("status") == "completed"
        return False

    def release_temporary_mission_fleets(self, mission_id):
        for pirate in self.pirates:
            if getattr(pirate, "temporary_owner", "") != mission_id or pirate.dead:
                continue
            pirate.temporary_seconds = -1.0
            pirate.retreating = True
            pirate.mission_behavior = "retreat"
            if not self.ship_is_disabled(pirate):
                pirate.heading = math.degrees(math.atan2(pirate.y - self.ship_y, pirate.x - self.ship_x)) % 360.0

    def fail_active_mission(self, mission=None, reason="The contract has been marked as failed.", event_name="fail"):
        mission = mission or self.active_mission()
        if mission is None:
            return False
        if self.mission_state(mission) != "active":
            return False
        self.remove_mission_support_fleet(mission.mission_id)
        self.release_temporary_mission_fleets(mission.mission_id)
        self.mission_states[mission.mission_id] = "available" if getattr(mission, "category", "main") == "intro" else "failed"
        self.active_mission_id = None
        self.mission_origin_port = ""
        self.mission_script_reward_mission_id = None
        self.mission_script_reward_total = 0
        self.mission_kills = 0
        self.mission_waypoint_index = 0
        self.mission_returning = False
        self.mission_completion_started = False
        self.mission_fleet_spawned = False
        self.mission_deadline_remaining = 0.0
        self.add_journal(f"Failed: {mission.name}. {reason}")
        self.toast_message(f"CONTRACT FAILED · {mission.name}", 6.0)
        self.start_conversation(mission, event_name if mission.sections.get(event_name) else "fail")
        return True

    def abort_active_mission(self, start_abort_dialogue=True):
        mission = self.active_mission()
        if mission is None:
            return None
        self.remove_mission_support_fleet(mission.mission_id)
        self.release_temporary_mission_fleets(mission.mission_id)
        self.mission_states[mission.mission_id] = "available" if getattr(mission, "category", "main") == "intro" else "failed"
        self.active_mission_id = None
        self.mission_origin_port = ""
        self.mission_script_reward_mission_id = None
        self.mission_script_reward_total = 0
        self.mission_kills = 0
        self.mission_waypoint_index = 0
        self.mission_returning = False
        self.mission_completion_started = False
        self.mission_fleet_spawned = False
        self.mission_deadline_remaining = 0.0
        self.pirates = [
            pirate for pirate in self.pirates
            if pirate.mission_id != mission.mission_id or not pirate.objective_target
        ]
        self.add_journal(f"Abandoned: {mission.name}. The contract has been marked as failed.")
        self.toast_message(f"CONTRACT ABANDONED · {mission.name}", 5.0)
        if start_abort_dialogue and mission.sections.get("abort"):
            self.start_conversation(mission, "abort")
        return mission

    def update_mission_script_conditions(self, dt):
        active = self.active_mission()
        if active is not None:
            if active.objective_type in {"explore", "salvage", "discover_wreck", "visit_port", "event"} and self.mission_objective_met(active):
                if not self.mission_completion_started:
                    self.mission_completion_started = True
                    self.start_conversation(active, "complete", continuation={"action": "complete_mission", "mission_id": active.mission_id})
                return
            if self.mission_deadline_remaining > 0.0:
                self.mission_deadline_remaining = max(0.0, self.mission_deadline_remaining - dt)
                if self.mission_deadline_remaining <= 0.0:
                    self.fail_active_mission(active, "The agreed deadline passed before the work was completed.", "timeup")
                    return
            expression = getattr(active, "fail_expression", "")
            if expression:
                try:
                    if self.evaluate_mission_script_expression(expression):
                        self.fail_active_mission(active, "A condition in the contract was broken.")
                        return
                except MissionExpressionError as error:
                    self.add_journal(f"Mission '{active.title}' has an invalid failure condition: {error}")
            expression = getattr(active, "complete_expression", "")
            if expression and not self.mission_completion_started:
                try:
                    if self.evaluate_mission_script_expression(expression):
                        self.mission_completion_started = True
                        self.start_conversation(active, "complete", continuation={"action": "complete_mission", "mission_id": active.mission_id})
                        return
                except MissionExpressionError as error:
                    self.add_journal(f"Mission '{active.title}' has an invalid completion condition: {error}")
            return
        if self.conversation is not None:
            return
        cache_key = (id(self.missions), len(self.missions))
        if getattr(self, "_mission_start_condition_candidates_key", None) != cache_key:
            self._mission_start_condition_candidates = tuple(
                mission for mission in self.missions
                if getattr(mission, "start_expression", "") and not getattr(mission, "start_events", [])
            )
            self._mission_start_condition_candidates_key = cache_key
        for mission in self._mission_start_condition_candidates:
            expression = getattr(mission, "start_expression", "")
            if self.mission_state(mission) != "available":
                continue
            if mission.category == "intro" and getattr(self, "world_flags", {}).get("tutorial_complete", False):
                continue
            if mission.category != "intro" and not self.intro_mission_completed():
                continue
            if not self.requirements_met(mission) or not self.mission_is_visible(mission):
                continue
            try:
                if self.evaluate_mission_script_expression(expression):
                    self.accept_mission(mission)
                    return
            except MissionExpressionError as error:
                self.add_journal(f"Mission '{mission.title}' has an invalid start condition: {error}")
                self.mission_states[mission.mission_id] = "failed"

    def complete_mission(self, mission):
        self.reward_crew_for_successful_voyage(mission)
        self.remove_mission_support_fleet(mission.mission_id)
        self.release_temporary_mission_fleets(mission.mission_id)
        self.reward_mission_diplomacy(mission)
        self.world_flags[f"mission_completed_at:{mission.mission_id}"] = float(self.world_time)
        self.mission_states[mission.mission_id] = "available" if getattr(mission, "repeatable", False) else "done"
        if mission.category == "intro" and self.docked_port:
            self.set_world_flag("tutorial_last_port", self.docked_port)
            self.set_world_flag("tutorial_last_port_visit_count", int(self.world_flags.get(f"port_visits:{self.docked_port}", 0)))
        if getattr(mission, "script_reward_mode", False):
            reward_total = (
                int(getattr(self, "mission_script_reward_total", 0))
                if getattr(self, "mission_script_reward_mission_id", None) == mission.mission_id
                else 0
            )
        else:
            reward_total = int(mission.reward)
            self.gold += reward_total
        if reward_total > 0:
            self.add_journal(f"Completed {mission.name}. Received {reward_total:,} gold through the mission dialogue.")
            completion_notice = f"MISSION COMPLETE: {mission.name}  •  +{reward_total:,} gold"
        elif getattr(mission, "script_reward_mode", False):
            self.add_journal(f"Completed {mission.name}. No payment was offered or accepted.")
            completion_notice = f"MISSION COMPLETE: {mission.name}  •  No payment accepted"
        else:
            self.add_journal(f"Completed {mission.name}. No payment was taken.")
            completion_notice = f"MISSION COMPLETE: {mission.name}  •  No payment taken"
        self.mission_result_title = mission.name
        self.mission_result_reward = reward_total
        self.mission_script_reward_mission_id = None
        self.mission_script_reward_total = 0
        self.mission_result_timer = 0.0
        self.mission_result_open = mission.category != "intro"
        if mission.category == "intro":
            completion_notice = f"LESSON COMPLETE · {mission.name}"
            if reward_total > 0:
                completion_notice += f" · +{reward_total:,} gold"
        self.toast_message(completion_notice, 5.0 if mission.category == "intro" else 10.0)
        self.active_mission_id = None
        self.mission_origin_port = ""
        self.mission_script_reward_mission_id = None
        self.mission_script_reward_total = 0
        self.mission_kills = 0
        self.mission_waypoint_index = 0
        self.mission_returning = False
        self.mission_completion_started = False
        self.mission_fleet_spawned = False
        self.mission_deadline_remaining = 0.0
        self.pirates = [
            pirate for pirate in self.pirates
            if pirate.mission_id != mission.mission_id or not pirate.objective_target
        ]

    def trigger_port_visit(self, port):
        if self.dispatch_mission_trigger("landing", {
            "port": port.name,
            "name": port.name,
            "faction": port.faction,
            "prosperity": float(getattr(port, "local_prosperity", 0.0)),
            "services": [key for key, enabled in (getattr(port, "services", {}) or {}).items() if enabled],
            "shipyards": list(world_data_module.PORT_SERVICE_DATA.get(port.name, {}).get("shipyards", [])),
        }):
            return
        mission = self.active_mission()
        if not mission:
            return
        if mission.objective_type in {"explore", "salvage", "discover_wreck", "visit_port", "event"}:
            return

        waypoints = getattr(mission, "waypoints", [])
        waypoint_index = max(0, int(getattr(self, "mission_waypoint_index", 0)))
        if waypoints and mission.objective_type != "kills" and waypoint_index < len(waypoints):
            expected = waypoints[waypoint_index]
            if port.name != expected.port:
                if port.name == mission.destination:
                    self.toast_message(
                        f"You have reached {mission.destination}, but the passengers still need their call at {expected.port}. Return to the marked route first.",
                        5.5,
                    )
                return

            self.mission_waypoint_index = waypoint_index + 1
            entry = f"Voyage waypoint {self.mission_waypoint_index}/{len(waypoints)} completed at {port.name}: {expected.objective}."
            self.add_journal(entry)
            self.toast_message(f"PORT CALL COMPLETE · {port.name}  ({self.mission_waypoint_index}/{len(waypoints)})", 5.0)
            event = f"waypoint_{waypoint_index + 1}"
            if mission.sections.get(event):
                self.start_conversation(mission, event)
            elif mission.sections.get("stopover"):
                self.start_conversation(mission, "stopover")
            elif mission.sections.get("waypoint"):
                self.start_conversation(mission, "waypoint")
            return

        if mission.destination != port.name:
            return
        if mission.objective_type == "kills" and not self.mission_returning:
            return
        if self.mission_completion_started:
            return
        self.mission_completion_started = True

        self.start_conversation(
            mission, "visit",
            continuation={"action": "start_completion", "mission_id": mission.mission_id},
        )

    def register_pirate_sunk(self, pirate, by_player=False):
        if by_player:
            self.combat_kills = max(0, int(getattr(self, "combat_kills", 0))) + 1
            self.increase_combat_rating(2.5)
            bounty = max(0, int(getattr(pirate, "bounty_reward", 0)))
            if bounty:
                self.gold += bounty
                self.add_journal(f"Collected a {bounty:,} gold bounty for sinking {pirate.name}.")
                self.toast_message(f"BOUNTY COLLECTED · +{bounty:,} GOLD", 4.5)
                pirate.bounty_reward = 0
            self.record_player_sunk_pirate(pirate)
            if not getattr(pirate, "objective_target", False) and not getattr(pirate, "event_id", ""):
                self.gold += 65
                self.add_journal(f"Sank {pirate.name}. Salvaged 65 gold from the wreckage.")
                self.toast_message(f"{pirate.name} is going down! +65 gold", 3.6)
        self.settle_day_job_bounty(pirate, by_player)
        mission = self.active_mission()
        if (
            mission
            and mission.objective_type == "kills"
            and pirate.objective_target
            and pirate.mission_id == mission.mission_id
            and not self.mission_returning
        ):
            self.mission_kills += 1
            self.toast_message(
                f"MISSION TARGET SUNK: {pirate.name}  •  {self.mission_kills}/{mission.objective_count}",
                4.0,
            )
            self.add_journal(f"Mission target destroyed: {pirate.name} ({self.mission_kills}/{mission.objective_count}).")
            if mission.sections.get("kill"):
                self.start_conversation(mission, "kill")
            if self.mission_kills >= mission.objective_count:
                self.mission_returning = True
                self.toast_message(
                    f"BATTLE OBJECTIVE COMPLETE! Return to {mission.destination} for your debrief and {mission.reward} gold reward.",
                    8.0,
                )
                self.add_journal(f"Battle objective complete. Return to {mission.destination} for the debrief and reward.")

    def dock(self, port):
        if self.port_attitude(port) == "HOSTILE":
            self.toast_message(f"The harbour guns of {port.name} refuse your entry. Press I near the harbour to seek safe conduct.", 5.0)
            return False

        slot = self.nearest_available_harbour_slot(port, self.ship_x, self.ship_y)
        if slot is None:
            self.toast_message(f"Every berth at {port.name} is occupied. Circle the harbour and try again shortly.", 4.5)
            return False

        self.player_berth_slot = slot
        self.last_docked_port_slot = slot
        self.docked_port = port.name
        self.last_docked_port = port.name
        if hasattr(self, "refresh_day_job_board_on_docking"):
            self.refresh_day_job_board_on_docking(port.name)
        if hasattr(self, "set_world_flag"):
            self.set_world_flag(f"visited_port:{port.name}", True)
            visit_key = f"port_visits:{port.name}"
            self.set_world_flag(visit_key, int(self.world_flags.get(visit_key, 0)) + 1)
        self.oars_deployed = False
        self.ship_heading = port.exit_heading
        self.ship_x, self.ship_y = self.harbour_berth_position(port, slot)
        self.ship_vx = 0.0
        self.ship_vy = 0.0
        if hasattr(self, "replenish_undercrewed_ships_at_port"):
            self.replenish_undercrewed_ships_at_port(port.name)
        self.near_port = port
        self.toast_message(f"Made fast at {port.name}, berth {slot + 1}. Q: speak to the harbourmaster.", 4.0)
        active = self.active_mission()
        if active and active.sections.get("enter"):
            self.start_conversation(
                active, "enter",
                continuation={"action": "trigger_port_visit", "port_name": port.name},
            )
        else:
            self.trigger_port_visit(port)
        self.complete_day_job_at_port(port)
        try:
            self.save_game(AUTOSAVE_SLOT_NAME, notify=False)
            self.toast_message(f"Made fast at {port.name}, berth {slot + 1}. Autosaved.", 3.8)
        except (OSError, ValueError) as error:
            self.toast_message(f"Docked at {port.name}, but autosave failed: {error}", 5.0)
        if hasattr(self, "open_port_menu"):
            self.open_port_menu("overview")
        return True

    def undock(self):
        port = self.ports_by_name[self.docked_port]
        self.ship_heading = port.exit_heading
        if hasattr(self, "close_port_menu"):
            self.close_port_menu()
        self.docked_port = None
        if not self.start_active_mission_hook("depart"):
            self.start_active_mission_hook("leave")
        self.toast_message("Cast off! Keep the wind in your sails and the rocks off your keel.", 3.0)
