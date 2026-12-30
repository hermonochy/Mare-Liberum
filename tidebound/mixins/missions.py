from ..common import *
from ..voyage_calendar import SIMULATION_SECONDS_PER_GAME_DAY
from .. import world_data as world_data_module
from ..mission_expression import MissionExpression, MissionExpressionError


class MissionMixin:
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

    def start_departure_scene(self):
        """The scene on leaving harbour plays once, however many harbours the voyage calls at."""
        mission = self.active_mission()
        if mission is None or self.world_flags.get("departed_on") == mission.mission_id:
            return
        self.set_world_flag("departed_on", mission.mission_id)
        if not self.start_active_mission_hook("depart"):
            self.start_active_mission_hook("leave")

    def mission_state(self, mission):
        return self.mission_states.get(mission.mission_id, "available")

    def decline_mission_offer(self, mission):
        if mission is None or self.active_mission_id == mission.mission_id:
            return False
        if mission.repeatable or mission.category == "main":
            self.add_journal(f"Declined offer: {mission.name}. This offer may return later.")
            return True
        self.mission_states[mission.mission_id] = "declined"
        self.add_journal(f"Declined: {mission.name}. This offer will not be available again.")
        return True

    def credit_earlier_missions(self):
        """A story that has grown since the voyage was saved carries on from where the captain had got to."""
        _, by_label = self._mission_lookup_maps()
        behind = [mission for mission in self.missions if self.mission_state(mission) in {"active", "done"}]
        while behind:
            for requirement in behind.pop().requires_done:
                earlier = by_label.get(requirement.removesuffix(": done").strip())
                if earlier is not None and self.mission_state(earlier) == "available":
                    self.mission_states[earlier.mission_id] = "done"
                    behind.append(earlier)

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

    def special_jobs_here(self):
        """The missions on offer in this port, looked up again only when something has had time to change."""
        moment = (self.docked_port, self.active_mission_id, self.conversation is None, int(self.world_time), pygame.time.get_ticks() // 700)
        if getattr(self, "_special_jobs_moment", None) != moment:
            self._special_jobs_moment = moment
            self._special_jobs = self.available_missions_at_port()
        return self._special_jobs

    def mission_was_put_off(self, mission):
        return self.ambient_mission_states.get(mission.mission_id, {}).get("status") == "put_off"

    def available_missions_at_port(self):
        if self.active_mission_id is not None or self.docked_port is None or not self.intro_mission_completed():
            return []
        available = [
            mission for mission in self.missions
            if mission.category not in {"intro", "ambient", "event"}
            and not mission.ambient
            and not mission.event_expression
            and self.mission_state(mission) == "available"
            and (not mission.offer_expression or self.mission_was_put_off(mission))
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
        if mission.objective_type != "kills":
            return []
        authored = mission.directives.get("support_roster")
        if authored:
            return authored
        if mission.category != "main":
            return []
        tier = next(
            tier for tier in MISSION_SUPPORT_CONFIG["main_campaign_reward_tiers"]
            if tier.get("reward_below") is None or mission.reward < tier["reward_below"]
        )
        count = min(tier["maximum_count"], max(tier["minimum_count"], mission.objective_count + tier["target_count_bonus"]))
        return [("", ship_type) for ship_type in tier["ship_types"][:count]]

    def spawn_mission_support_fleet(self, mission):
        roster = self.mission_support_roster(mission)
        if not roster or any(getattr(ship, "mission_support_for", "") == mission.mission_id for ship in self.fleet):
            return []
        original_count = len(self.active_fleet_entries())
        total_count = original_count + len(roster)
        spawned = []
        for offset, (authored_name, ship_type) in enumerate(roster):
            afloat = any(ship.name == authored_name for ship in (*self.fleet, *self.pirates, *self.traffic_ships))
            name = generate_ship_name(self.rng, self.used_ship_names) if afloat or not authored_name else authored_name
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
            support.give_attributes(mission.ship_attributes.get(authored_name) or [DEFAULT_CONDUCT])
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
            self.toast_message(f"{names} will sail with you.", 6.0)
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
            ship_type = mission.enemy_classes.get(name) or self.rng.choice(SHIP_SPAWN_POOLS["mission_enemy"])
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
                post=[x, y],
            )
            pirate.give_attributes(mission.ship_attributes.get(name) or attributes_for_role(self.rng, "mission enemy"))
            self.pirates.append(pirate)
            spawned.append(pirate)
        self.mission_fleet_spawned = len(spawned) == mission.objective_count
        if self.mission_fleet_spawned:
            self.toast_message(
                f"Sighted: {', '.join(names)}. The place is marked on your chart.",
                6.0,
            )
            self.add_journal(f"Enemy fleet located near {mission.battlefield}: " + ", ".join(p.name for p in spawned) + ".")
        else:
            self.toast_message(
                f"Enemy fleet sighting near {mission.battlefield} is incomplete. Check the gold chart marker.",
                6.0,
            )
            self.add_journal(f"Warning: only {len(spawned)} of {mission.objective_count} mission ships were placed near {mission.battlefield}.")

    def mission_origin(self, mission):
        if getattr(self, "active_mission_id", None) == mission.mission_id:
            return getattr(self, "mission_origin_port", "") or mission.source
        return mission.source

    def mission_objective_target_name(self, mission):
        target = str(getattr(mission, "objective_target", ""))
        wreck = next((item for item in getattr(self, "shipwrecks", []) if item.wreck_id == target or item.name == target), None)
        return wreck.name if wreck else target.replace("_", " ").title()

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

    def lead_navigation_target(self):
        """The harbour where the main story is waiting, when nothing else is under way."""
        lead = self.next_story_mission()
        port = self.ports_by_name.get(lead.source) if lead else None
        return (port.name, port.x, port.y, "lead") if port else None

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
            return self.lead_navigation_target()
        _, label, x, y, kind = min(candidates, key=lambda entry: entry[0])
        return label, x, y, kind

    def mission_guidance_text(self, mission=None):
        mission = mission or self.active_mission()
        if mission is None:
            return ""
        return self.mission_task(mission) + self.mission_deadline_note(mission)

    def mission_deadline_note(self, mission):
        remaining = float(getattr(self, "mission_deadline_remaining", 0.0))
        if self.active_mission_id != mission.mission_id or remaining <= 0.0:
            return ""
        days = math.ceil(remaining / SIMULATION_SECONDS_PER_GAME_DAY)
        return f" You have {days} day{'s' if days != 1 else ''} left."

    def mission_task(self, mission):
        """What the captain has to do next, in one or two sentences."""
        if mission.category == "intro":
            return f"Sail to {mission.destination}. {mission.description}" if mission.destination else mission.description
        if mission.objective_type == "kills":
            if self.mission_returning:
                return f"It is done. Make for {mission.destination} and tell them so."
            if mission.objective_count == 1 and mission.enemy_names:
                name = mission.enemy_names[0]
                return f"Sail to {mission.battlefield}, and sink or take {name if name.startswith('The ') else 'the ' + name}."
            return f"Sail to {mission.battlefield}, and sink or take the ships waiting there ({self.mission_kills} of {mission.objective_count} dealt with)."
        if mission.objective_type == "explore":
            return f"Find {mission.objective_target} and close with the shore."
        if mission.objective_type == "salvage":
            return f"Find the wreck of the {self.mission_objective_target_name(mission)}, lie alongside, and press R to work it."
        if mission.objective_type == "discover_wreck":
            return f"Find the wreck of the {self.mission_objective_target_name(mission)}."
        stop_index = max(0, int(getattr(self, "mission_waypoint_index", 0)))
        if stop_index < len(mission.waypoints):
            stop = mission.waypoints[stop_index]
            count = f" (call {stop_index + 1} of {len(mission.waypoints)}, then {mission.destination})" if len(mission.waypoints) > 1 else f" Then on to {mission.destination}."
            return f"Put in at {stop.port}: {stop.objective.rstrip('.')}.{count}"
        return f"Make for {mission.destination}."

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
        self.toast_message(f"Paid {amount:,} gold.", 4.5)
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
        self.world_flags.pop("departed_on", None)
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
                f"{mission.name}: {self.mission_task(mission)}",
                6.0,
            )
        else:
            self.toast_message(f"{mission.name}: {self.mission_task(mission)}", 5.0)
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
        if completed_mission.category == "intro":
            return ""
        for candidate in self.missions:
            requirements = {item.removesuffix(": done").strip() for item in candidate.requires_done}
            if completed_mission.title not in requirements or self.mission_state(candidate) != "available":
                continue
            if candidate.source == completed_mission.destination:
                return ""
            others_done = all(
                self.mission_state(self._mission_lookup_maps()[1][title]) == "done"
                for title in requirements - {completed_mission.title}
            )
            if candidate.lead and others_done:
                return candidate.lead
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
        """The harbour office: what is in hand, what else is wanted, and who is about on the quay."""
        if not self.intro_mission_completed():
            intro = self.available_intro_mission_at_port()
            if intro is not None:
                self.start_conversation(intro, "offer")
            else:
                self.start_custom_conversation("Harbour Office", [TextNode("The clerk looks you over and asks whether you have finished learning which end of the ship is the front. There will be work when you have.")])
            return
        active = self.active_mission()
        options = [
            OptionNode(f"{mission.name}: {self.mission_route_label(mission)}, {self.mission_reward_label(mission)}. {mission.description}",
                       [CommandNode("mission_offer", mission.mission_id)])
            for mission in self.available_missions_at_port()
        ]
        if active:
            greeting = f"The harbourmaster has your business written down already. {self.mission_guidance_text(active)}"
        elif not self.port_service_available("special_jobs"):
            greeting = f"Nobody keeps that sort of ledger at {self.docked_port}."
        elif options:
            greeting = "The harbourmaster turns the other ledger round to face you. This is the one for people with a reason that they would rather not put on a noticeboard."
        else:
            greeting = "The harbourmaster runs a finger down the other ledger and shakes his head. There is nothing out of the ordinary today. Ordinary work is on the job board."
        options.append(OptionNode("Take a turn along the quay and see who's about.", [CommandNode("curiosities")]))
        if active and active.category != "intro":
            options.append(OptionNode(f"Give up on this: {active.name}.", [CommandNode("abort_mission")]))
        options.append(OptionNode("That's all, thank you.", [CommandNode("close")]))
        self.start_custom_conversation("Harbour Office", [TextNode(greeting), ChoiceNode(options)])

    def mission_route_label(self, mission):
        calls = [stop.port for stop in mission.waypoints] + [mission.destination or mission.battlefield or mission.objective_target]
        return "to " + ", then ".join(calls)

    def show_mission_offer_by_id(self, mission_id):
        mission = next((item for item in self.available_missions_at_port() if item.mission_id == mission_id), None)
        if mission is None:
            self.toast_message("That posting has already been taken or is no longer available.", 3.0)
            return
        self.start_conversation(mission, "offer")

    def open_curiosities(self):
        stall = PORT_CURIOSITIES.get(self.docked_port) or PORT_CURIOSITIES.get("default")
        if not stall:
            self.toast_message("There is nobody selling curiosities here.", 3.0)
            return
        options = [
            OptionNode(offer["text"], [CommandNode(offer["command"], offer["payload"].replace("{port}", self.docked_port))])
            for offer in stall["offers"]
        ]
        options.append(OptionNode("Leave the matter for another time.", [CommandNode("close")]))
        self.start_custom_conversation(stall["speaker"], [TextNode(stall["intro"]), ChoiceNode(options)])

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
        self.mission_states[mission.mission_id] = self.state_after_setback(mission)
        self.clear_active_mission()
        self.add_journal(f"Failed: {mission.name}. {reason}")
        self.toast_message(f"You have failed at this: {mission.name}.", 6.0)
        self.start_conversation(mission, event_name if mission.sections.get(event_name) else "fail")
        return True

    def abort_active_mission(self, start_abort_dialogue=True):
        mission = self.active_mission()
        if mission is None:
            return None
        self.remove_mission_support_fleet(mission.mission_id)
        self.release_temporary_mission_fleets(mission.mission_id)
        state = self.state_after_setback(mission)
        self.mission_states[mission.mission_id] = state
        self.clear_active_mission()
        self.dismiss_mission_targets(mission)
        outcome = "It can be taken up again." if state == "available" else "The contract has been marked as failed."
        self.add_journal(f"Abandoned: {mission.name}. {outcome}")
        self.toast_message(f"You have let this go: {mission.name}.", 5.0)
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
            completion_notice = f"Done: {mission.name}. {reward_total:,} gold."
        elif getattr(mission, "script_reward_mode", False):
            self.add_journal(f"Completed {mission.name}. No payment was offered or accepted.")
            completion_notice = f"Done: {mission.name}. You took no payment."
        else:
            self.add_journal(f"Completed {mission.name}. No payment was taken.")
            completion_notice = f"Done: {mission.name}."
        self.mission_result_title = mission.name
        self.mission_result_reward = reward_total
        self.mission_script_reward_mission_id = None
        self.mission_script_reward_total = 0
        self.mission_result_timer = 0.0
        self.mission_result_open = mission.category != "intro"
        if mission.category == "intro":
            completion_notice = f"Learned: {mission.name}."
            if reward_total > 0:
                completion_notice += f" · +{reward_total:,} gold"
        self.toast_message(completion_notice, 5.0 if mission.category == "intro" else 10.0)
        self.clear_active_mission()
        self.dismiss_mission_targets(mission)

    @staticmethod
    def state_after_setback(mission):
        """Story missions can always be tried again; contracts cannot."""
        return "available" if mission.category in {"intro", "main"} else "failed"

    def clear_active_mission(self):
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

    def dismiss_mission_targets(self, mission):
        self.pirates = [
            pirate for pirate in self.pirates
            if pirate.mission_id != mission.mission_id or not pirate.objective_target
        ]

    def trigger_port_visit(self, port):
        for mission in self.missions:
            if mission.category == "main" and self.mission_was_put_off(mission):
                self.ambient_mission_states[mission.mission_id]["status"] = "waiting"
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
            self.toast_message(f"{port.name} is done with. That is {self.mission_waypoint_index} of {len(waypoints)}.", 5.0)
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

    def register_pirate_beaten(self, pirate, by_player=False, captured=False):
        """Settle everything that hangs on this ship: bounties, contracts and the mission that sent you after her."""
        fate = "taken" if captured else "sunk"
        if by_player:
            self.combat_kills = max(0, int(getattr(self, "combat_kills", 0))) + 1
            self.increase_combat_rating(2.5)
            bounty = max(0, int(getattr(pirate, "bounty_reward", 0)))
            if bounty:
                self.gold += bounty
                self.add_journal(f"Collected a {bounty:,} gold bounty. {pirate.name} is {fate}.")
                self.toast_message(f"A bounty of {bounty:,} gold is paid.", 4.5)
                pirate.bounty_reward = 0
            if not captured:
                self.record_player_sunk_pirate(pirate)
                if not pirate.objective_target and not pirate.event_id:
                    self.gold += 65
                    self.add_journal(f"Sank {pirate.name}. Salvaged 65 gold from the wreckage.")
                    self.toast_message(f"{pirate.name} is going down. You fish 65 gold out of the wreckage.", 3.6)
        self.settle_day_job_bounty(pirate, by_player, fate)
        mission = self.active_mission()
        if (mission is None or mission.objective_type != "kills" or self.mission_returning
                or not pirate.objective_target or pirate.mission_id != mission.mission_id):
            return
        self.mission_kills += 1
        self.toast_message(f"{pirate.name} is {fate}. That is {self.mission_kills} of {mission.objective_count}.", 4.0)
        self.add_journal(f"Mission target {fate}: {pirate.name} ({self.mission_kills}/{mission.objective_count}).")
        finished = self.mission_kills >= mission.objective_count
        scenes = (["capture"] if captured else []) + ["victory", "kill"] if finished else ["kill"]
        scene = next((name for name in scenes if mission.sections.get(name)), None)
        if scene:
            self.start_conversation(mission, scene)
        if finished:
            self.mission_returning = True
            self.toast_message(f"That is the last of them. Make for {mission.destination}.", 8.0)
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
        if self.conversation is None:
            self.look_after_the_shipwrecked()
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
        self.start_departure_scene()
        self.toast_message("You cast off. Keep the wind in your sails and the rocks off your keel.", 3.0)
