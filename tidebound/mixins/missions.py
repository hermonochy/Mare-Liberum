from ..common import *
from .. import world_data as world_data_module
from ..contracts import UNITS_PER_LEAGUE, Terms, danger_of, days_allowed, fair_price
from ..mission_expression import MissionExpressionError
from ..mission_progress import MissionProgress
from ..voyage_calendar import SIMULATION_SECONDS_PER_GAME_DAY

ANY_PORT = {"", "any port", "any harbour", "any harbor", "*"}
IN_A_PORT = {"port", "any_port", "any_harbour", "any_harbor"}
DEADLINE_WARNINGS = ((5.0, "{days} days are left for {mission}."), (1.5, "Time is nearly up for {mission}."))


class MissionMixin:
    SCENES_PLAYED_BY_THE_RUNTIME = frozenset({"offer", "accept", "visit", "complete", "fail", "abort"})

    def initialise_missions(self):
        self.mission_states = {mission.mission_id: "available" for mission in self.missions}
        self.missions_in_hand = {}
        self.tracked_mission_id = None
        self.offer_made_this_call = False
        self.mission_taken_this_call = False
        self.mission_fleet_action_serial = 0
        self.mission_result_title = ""
        self.mission_result_reward = 0
        self.mission_result_timer = 0.0
        self.mission_result_open = False
        self.initialise_scenes()

    def _mission_lookup_maps(self):
        signature = (id(self.missions), len(self.missions))
        if getattr(self, "_mission_lookup_signature", None) != signature:
            self._mission_lookup_by_id = {mission.mission_id: mission for mission in self.missions}
            self._mission_lookup_by_label = {}
            for mission in self.missions:
                self._mission_lookup_by_label.setdefault(mission.title, mission)
                self._mission_lookup_by_label.setdefault(mission.name, mission)
            self._mission_lookup_signature = signature
        return self._mission_lookup_by_id, self._mission_lookup_by_label

    def active_missions(self):
        """Every mission in hand, in the order it was taken on."""
        by_id, _ = self._mission_lookup_maps()
        return [by_id[mission_id] for mission_id in self.missions_in_hand if mission_id in by_id]

    def mission_progress(self, mission):
        return self.missions_in_hand.get(mission.mission_id) if mission is not None else None

    def tracked_mission(self):
        """The mission the compass and the chart are pointing to."""
        active = self.active_missions()
        return next((mission for mission in active if mission.mission_id == self.tracked_mission_id), active[0] if active else None)

    def track_next_mission(self):
        active = self.active_missions()
        if len(active) < 2:
            return False
        index = active.index(self.tracked_mission())
        self.track_mission(active[(index + 1) % len(active)])
        return True

    def track_mission(self, mission):
        self.tracked_mission_id = mission.mission_id
        self._notices_expire = 0
        self.toast_message(f"Steering by: {mission.name}.", 2.6)

    def lesson_in_hand(self):
        """The sailing lesson under way, if there is one. Lessons are taken one at a time, before anything else."""
        return next((mission for mission in self.active_missions() if mission.category == "intro"), None)

    def battle_in_hand(self):
        return any(mission.is_battle and not self.mission_progress(mission).returning for mission in self.active_missions())

    def start_departure_scenes(self):
        """The scene on leaving harbour plays once for each mission, however many harbours the voyage calls at."""
        for mission in self.active_missions():
            progress = self.mission_progress(mission)
            if not progress.departed:
                progress.departed = True
                self.play_scene(mission, "depart" if mission.sections.get("depart") else "leave")

    def mission_state(self, mission):
        return self.mission_states.get(mission.mission_id, "available")

    def decline_mission_offer(self, mission):
        if mission is None or mission.mission_id in self.missions_in_hand:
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
        return next((mission for mission in self.missions if mission.category == "intro"), None)

    def intro_mission_completed(self):
        if self.world_flags.get("tutorial_complete", False):
            return True
        return all(self.mission_state(mission) in {"done", "declined"} for mission in self.missions if mission.category == "intro")

    def requirements_met(self, mission):
        if not self.prerequisites_met(mission):
            return False
        try:
            return not mission.offer_expression or self.evaluate_mission_script_expression(mission.offer_expression, mission)
        except MissionExpressionError:
            return False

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
        return all(not expression or self.evaluate_mission_script_expression(expression, mission)
                   for expression in (mission.show_expression, mission.display_expression))

    def reason_not_to_start(self, mission):
        """Why this mission cannot be taken on now, or an empty string. Any number can be in hand, but a harbour only hands out one to a visit."""
        active = self.active_missions()
        if mission.mission_id in self.missions_in_hand:
            return "You are already doing that."
        if mission.category == "intro":
            return "Finish the lesson you have started." if self.lesson_in_hand() else ""
        if self.lesson_in_hand():
            return "Finish the lesson you have started."
        if self.docked_port and self.mission_taken_this_call:
            return f"You have given your word once already at {self.docked_port} today. Put to sea, and ask again when you are next in."
        conflict = next((other for other in active if other.exclusive or mission.exclusive), None)
        return f"That can't be done at the same time as {conflict.name}." if conflict else ""

    def mission_may_start(self, mission):
        if self.mission_state(mission) != "available" or self.reason_not_to_start(mission):
            return False
        if mission.category == "intro" and self.world_flags.get("tutorial_complete", False):
            return False
        return self.mission_is_visible(mission) and self.requirements_met(mission)

    def special_jobs_here(self):
        """The missions on offer in this port, looked up again only when something has had time to change."""
        moment = (self.docked_port, tuple(self.missions_in_hand), self.mission_taken_this_call, self.conversation is None, int(self.world_time), pygame.time.get_ticks() // 700)
        if getattr(self, "_special_jobs_moment", None) != moment:
            self._special_jobs_moment = moment
            self._special_jobs = self.available_missions_at_port()
        return self._special_jobs

    def mission_was_put_off(self, mission):
        return self.ambient_mission_states.get(mission.mission_id, {}).get("status") == "put_off"

    def available_missions_at_port(self):
        if self.docked_port is None or self.mission_taken_this_call or not self.intro_mission_completed():
            return []
        available = [
            mission for mission in self.missions
            if mission.category not in {"intro", "ambient", "event"} and not mission.ambient and not mission.event_expression
            and self.mission_state(mission) == "available"
            and (not mission.offer_expression or self.offer_made_this_call or self.mission_was_put_off(mission))
            and (mission.source == self.docked_port or mission.source.lower() in ANY_PORT and mission.offer_at in IN_A_PORT)
            and self.mission_offer_location_matches(mission) and not self.reason_not_to_start(mission)
            and self.mission_is_visible(mission) and self.requirements_met(mission)
        ]
        priority = {"main": 0, "side": 1}
        return sorted(available, key=lambda mission: (priority.get(mission.category, 2), mission.name))

    def available_intro_mission_at_port(self):
        if self.active_missions() or self.docked_port is None:
            return None
        return next((
            mission for mission in self.missions
            if mission.category == "intro" and mission.source == self.docked_port and self.mission_state(mission) == "available"
            and self.mission_offer_location_matches(mission) and self.mission_is_visible(mission) and self.requirements_met(mission)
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

    def mission_origin(self, mission):
        progress = self.mission_progress(mission)
        return progress.origin_port if progress and progress.origin_port else self.resolve_mission_start_port(mission)

    def mission_route(self, mission, origin):
        """The places a mission goes, in order, as far as they are known beforehand."""
        places = [self.ports_by_name.get(origin), *(self.ports_by_name.get(stop.port) for stop in mission.waypoints)]
        route = [(port.x, port.y) for port in places if port]
        blank = MissionProgress(mission.mission_id).prepare(mission.objectives)
        for index, objective in enumerate(mission.objectives):
            if objective.kind not in {"destroy", "capture", "board", "disable", "hail", "repair", "arrive"}:
                place = self.objective_position(mission, blank, index)
                route += [(place[1], place[2])] if place else []
        destination = self.ports_by_name.get(mission.destination)
        return [*route, (destination.x, destination.y)] if destination else route

    def mission_terms(self, mission, origin=None):
        route = self.mission_route(mission, origin or self.mission_origin(mission))
        enemies = [(ship.ship_class or "Brig", ship.attributes) for ship in mission.enemies]
        support = [(ship.ship_class, ship.attributes) for ship in mission.side("support")]
        return Terms(
            leagues=sum(math.dist(start, end) for start, end in zip(route, route[1:])) / UNITS_PER_LEAGUE,
            passengers=mission.passengers, tons=mission.tons, risk=mission.risk, danger=danger_of(enemies, support) if enemies else 0.0,
            fights=len(enemies), tasks=sum(objective.kind != "kills" for objective in mission.objectives),
            express=mission.deadline_mode == "express", days=mission.deadline_seconds / SIMULATION_SECONDS_PER_GAME_DAY,
        )

    def mission_price(self, mission, origin=None):
        """What the work pays: what its author wrote, or else the going rate for the distance, load, danger and hurry."""
        return mission.reward if mission.reward is not None else fair_price(self.mission_terms(mission, origin), mission.reward_factor)

    def mission_reward(self, mission):
        progress = self.mission_progress(mission)
        return progress.reward if progress else self.mission_price(mission)

    def mission_days_allowed(self, mission, origin=None):
        """Days allowed for the whole mission, or 0 if it can wait for ever."""
        if mission.deadline_seconds > 0.0:
            return math.ceil(mission.deadline_seconds / SIMULATION_SECONDS_PER_GAME_DAY)
        return days_allowed(self.mission_terms(mission, origin), self.player_ship_stats()["speed"]) if mission.deadline_mode else 0

    def mission_enemies_left(self, mission):
        return sum(ship.mission_id == mission.mission_id and ship.objective_target and not ship.dead and ship.hull > 0 for ship in self.pirates)

    def mission_navigation_target(self, mission=None):
        mission = mission or self.tracked_mission()
        if mission is None:
            return None
        progress = self.mission_progress(mission) or MissionProgress(mission.mission_id).prepare(mission.objectives)
        if progress.waypoint_index < len(mission.waypoints):
            port = self.ports_by_name.get(mission.waypoints[progress.waypoint_index].port)
            if port:
                return port.name, port.x, port.y, "waypoint"
        if not progress.returning:
            for index, objective in enumerate(mission.objectives):
                if not progress.done[index] and not objective.optional:
                    place = self.objective_position(mission, progress, index)
                    if place:
                        return place
                    if objective.kind == "kills":
                        return mission.battlefield or "Enemy waters", self.ship_x, self.ship_y, "battlefield"
        port = self.ports_by_name.get(mission.destination)
        return (port.name, port.x, port.y, "port") if port else None

    def lead_navigation_target(self):
        """The harbour where the main story is waiting, when nothing else is under way."""
        lead = self.next_story_mission()
        port = self.ports_by_name.get(lead.source) if lead else None
        return (port.name, port.x, port.y, "lead") if port else None

    def navigation_target(self):
        for target in (self.mission_navigation_target(), self.treasure_navigation_target()):
            if target:
                return target
        places = [(math.hypot(x - self.ship_x, y - self.ship_y), label, x, y, kind) for label, x, y, kind in self.day_job_targets()]
        return min(places)[1:] if places else self.lead_navigation_target()

    def mission_guidance_text(self, mission=None):
        mission = mission or self.tracked_mission()
        return self.mission_task(mission) + self.mission_deadline_note(mission) if mission else ""

    def mission_deadline_note(self, mission):
        days = self.mission_days_left(mission)
        return f" You have {days} day{'s' if days != 1 else ''} left." if days else ""

    def mission_days_left(self, mission):
        progress = self.mission_progress(mission)
        return math.ceil(progress.deadline_remaining / SIMULATION_SECONDS_PER_GAME_DAY) if progress and progress.deadline_remaining > 0.0 else 0

    def mission_task(self, mission):
        """What the captain has to do next, in one or two sentences."""
        progress = self.mission_progress(mission) or MissionProgress(mission.mission_id).prepare(mission.objectives)
        if mission.category == "intro" and not mission.objectives:
            return f"Sail to {mission.destination}. {mission.description}" if mission.destination else mission.description
        if progress.returning:
            return f"It is done. Make for {mission.destination} and tell them so."
        race = self.race_note(mission)
        if progress.waypoint_index < len(mission.waypoints):
            stop = mission.waypoints[progress.waypoint_index]
            count = f" (call {progress.waypoint_index + 1} of {len(mission.waypoints)}, then {mission.destination})" if len(mission.waypoints) > 1 else f" Then on to {mission.destination}." if mission.destination else ""
            return f"{race}Put in at {stop.port}: {stop.objective.rstrip('.')}.{count}"
        tasks = [self.objective_task(mission, progress, index) for index, objective in enumerate(mission.objectives)
                 if not progress.done[index] and self.objective_is_next(mission, progress, index) and objective.kind != "race"]
        if tasks:
            return race + " ".join(tasks)
        return f"{race}Make for {mission.destination}."

    def objective_task(self, mission, progress, index):
        objective = mission.objectives[index]
        enemies = mission.enemies
        if objective.text or objective.kind not in {"kills", "salvage"}:
            have, _ = self.objective_standing(mission, progress, index)
            hint = " Press R when you reach them." if objective.kind == "rescue" and objective.x is not None else ""
            return f"{'If you can: ' if objective.optional else ''}{objective.describe(have)}.{hint}"
        if objective.kind == "salvage":
            return f"Find the wreck of the {self.wreck_title(objective.target)}, lie alongside, and press R to work it."
        if len(enemies) == 1:
            name = enemies[0].name
            return f"Sail to {mission.battlefield}, and sink or take {name if name.startswith('The ') else 'the ' + name}."
        return f"Sail to {mission.battlefield}, and sink or take the ships waiting there ({progress.counts[index]:.0f} of {objective.count:.0f} dealt with)."

    def wreck_title(self, target):
        wreck = self.wreck_named(target)
        return wreck.name.removeprefix("The ") if wreck else target.replace("_", " ").title()

    def mission_reward_label(self, mission):
        if mission.script_reward_mode:
            return "payment depends on your choices"
        reward = self.mission_reward(mission)
        return f"{reward:,} gold" if reward else "no pay"

    def award_mission_script_reward(self, mission, amount):
        amount = int(amount)
        if amount <= 0:
            return 0
        self.gold += amount
        progress = self.mission_progress(mission)
        if progress is not None:
            progress.script_reward += amount
        self.add_journal(f"Received {amount:,} gold from {mission.name if mission is not None else 'a conversation'}.")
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
        if mission.accept_expression and not self.evaluate_mission_script_expression(mission.accept_expression, mission):
            self.toast_message("This contract is not yet available for acceptance.", 4.0)
            return False
        objection = self.reason_not_to_start(mission)
        if objection:
            self.toast_message(objection, 4.5)
            return False
        if mission.category == "intro" and self.docked_port and self.port_menu_open:
            self.close_port_menu()
        self.take_on_mission(mission)
        if start_accept_dialogue:
            self.play_scene(mission, "accept")
        return True

    def take_on_mission(self, mission):
        """Write a mission into the book as under way, with its price and its deadline agreed."""
        origin = self.resolve_mission_start_port(mission)
        allowed = mission.deadline_seconds or self.mission_days_allowed(mission, origin) * SIMULATION_SECONDS_PER_GAME_DAY
        progress = MissionProgress(mission.mission_id, origin, self.mission_price(mission, origin), deadline_total=allowed, deadline_remaining=allowed)
        self.mission_states[mission.mission_id] = "active"
        self.missions_in_hand[mission.mission_id] = progress.prepare(mission.objectives)
        self.tracked_mission_id = mission.mission_id
        if mission.category != "intro" and self.docked_port:
            self.mission_taken_this_call = self.offer_made_this_call = True
        self.add_journal(f"Accepted: {mission.name}. {mission.description}{self.mission_deadline_note(mission)}")
        self.spawn_mission_ships(mission, progress)
        self.toast_message(f"{mission.name}: {self.mission_task(mission)}", 6.0 if mission.is_battle else 5.0)
        self.dispatch_mission_trigger("mission_started", {"mission": mission.title, "name": mission.name})
        return progress

    def story_lead_after(self, completed_mission):
        if completed_mission.category == "intro":
            return ""
        _, by_label = self._mission_lookup_maps()
        for candidate in self.missions:
            requirements = {item.removesuffix(": done").strip() for item in candidate.requires_done}
            if completed_mission.title not in requirements or self.mission_state(candidate) != "available":
                continue
            if candidate.source == completed_mission.destination:
                return ""
            if candidate.lead and all(self.mission_state(by_label[title]) == "done" for title in requirements - {completed_mission.title}):
                return candidate.lead
        return ""

    def start_completion_conversation(self, mission):
        nodes = list(mission.sections.get("complete", []))
        lead = self.story_lead_after(mission)
        if lead:
            nodes.append(TextNode(lead))
            self.add_journal(f"A new lead: {lead}")
        self.open_conversation(mission.section_speakers.get("complete", mission.speaker), mission, nodes, "complete",
                               continuation={"action": "complete_mission", "mission_id": mission.mission_id})

    def open_port_talk(self):
        """The harbour office: what is in hand, what else is wanted, and who is about on the quay."""
        if not self.intro_mission_completed():
            intro = self.available_intro_mission_at_port()
            if intro is not None:
                self.start_conversation(intro, "offer")
            else:
                self.start_custom_conversation("Harbour Office", [TextNode("The clerk looks you over and asks whether you have finished learning which end of the ship is the front. There will be work when you have.")])
            return
        active = self.active_missions()
        options = [
            OptionNode(f"{mission.name}: {self.mission_route_label(mission)}, {self.mission_terms_label(mission)}. {mission.description}",
                       [CommandNode("mission_offer", mission.mission_id)])
            for mission in self.available_missions_at_port()
        ]
        if self.mission_taken_this_call:
            greeting = "The harbourmaster blots your name in the other ledger and shuts it. One promise to a visit is the custom here. He'll have something else for you when you've been to sea and come back."
        elif not self.port_service_available("special_jobs"):
            greeting = f"Nobody keeps that sort of ledger at {self.docked_port}."
        elif options:
            greeting = "The harbourmaster turns the other ledger round to face you. This is the one for people with a reason that they would rather not put on a noticeboard."
        else:
            greeting = "The harbourmaster runs a finger down the other ledger and shakes his head. There is nothing out of the ordinary today. Ordinary work is on the job board."
        if active:
            greeting += " He has your business written down already: " + "; ".join(mission.name for mission in active) + "."
        options.append(OptionNode("Take a turn along the quay and see who's about.", [CommandNode("curiosities")]))
        options += [OptionNode(f"Give up on this: {mission.name}.", [CommandNode("abort_mission", mission.mission_id)]) for mission in active if mission.category != "intro"]
        options.append(OptionNode("That's all, thank you.", [CommandNode("close")]))
        self.start_custom_conversation("Harbour Office", [TextNode(greeting), ChoiceNode(options)])

    def mission_terms_label(self, mission):
        days = self.mission_days_allowed(mission)
        return self.mission_reward_label(mission) + (f", {days} days" if days else "")

    def mission_route_label(self, mission):
        objective = next((objective.target for objective in mission.objectives if objective.target), "")
        calls = [stop.port for stop in mission.waypoints] + [place for place in (mission.destination or mission.battlefield or objective,) if place]
        return "to " + ", then ".join(calls) if calls else "wherever it leads"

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

    def release_temporary_mission_fleets(self, mission_id):
        for pirate in self.pirates:
            if pirate.temporary_owner != mission_id or pirate.dead:
                continue
            pirate.temporary_seconds = -1.0
            pirate.retreating = True
            if not self.ship_is_disabled(pirate):
                pirate.heading = math.degrees(math.atan2(pirate.y - self.ship_y, pirate.x - self.ship_x)) % 360.0

    def fail_mission(self, mission, reason="The contract has been marked as failed.", scene="fail"):
        if mission is None or mission.mission_id not in self.missions_in_hand:
            return False
        self.put_down_mission(mission, self.state_after_setback(mission))
        self.add_journal(f"Failed: {mission.name}. {reason}")
        self.toast_message(f"You have failed at this: {mission.name}. {reason}", 6.0)
        self.dispatch_mission_trigger("mission_failed", {"mission": mission.title, "name": mission.name, "cause": reason})
        self.play_scene(mission, scene if mission.sections.get(scene) else "fail")
        return True

    def abort_mission(self, mission):
        """Give up on a mission. Returns it, or None if it was not in hand."""
        if mission is None or mission.mission_id not in self.missions_in_hand:
            return None
        state = self.state_after_setback(mission)
        self.put_down_mission(mission, state)
        outcome = "It can be taken up again." if state == "available" else "The contract has been marked as failed."
        self.add_journal(f"Abandoned: {mission.name}. {outcome}")
        self.toast_message(f"You have let this go: {mission.name}.", 5.0)
        self.play_scene(mission, "abort")
        return mission

    def put_down_mission(self, mission, state):
        """Take a mission out of the book, and send away everybody who was only there because of it."""
        self.remove_mission_support_fleet(mission.mission_id)
        self.release_temporary_mission_fleets(mission.mission_id)
        self.release_mission_company(mission.mission_id)
        self.mission_states[mission.mission_id] = state
        self.missions_in_hand.pop(mission.mission_id, None)
        if state == "available" and mission.mission_id in self.ambient_mission_states:
            self.ambient_mission_states[mission.mission_id]["status"] = "put_off"
        self.pirates = [pirate for pirate in self.pirates if pirate.mission_id != mission.mission_id or not pirate.objective_target]
        if self.tracked_mission_id == mission.mission_id:
            self.tracked_mission_id = None

    @staticmethod
    def state_after_setback(mission):
        """Story missions can always be tried again; contracts cannot."""
        return "available" if mission.category in {"intro", "main"} else "failed"

    def update_mission_script_conditions(self, dt):
        for mission in self.active_missions():
            self.update_mission_in_hand(mission, dt)
        if self.conversation is None and not self.scene_queue:
            self.start_mission_from_conditions()

    def update_mission_in_hand(self, mission, dt):
        progress = self.mission_progress(mission)
        if progress is None or progress.completion_started:
            return
        self.check_objectives(mission)
        if progress.completion_started or not self.watch_deadline(mission, progress, dt):
            return
        for name, expression in mission.conditions.items():
            if name not in progress.scenes_played and self.mission_condition_holds(mission, expression):
                progress.scenes_played.append(name)
                self.play_scene(mission, name)
        if mission.fail_expression and self.mission_condition_holds(mission, mission.fail_expression):
            self.fail_mission(mission, "A condition in the contract was broken.")
        elif mission.complete_expression and self.mission_condition_holds(mission, mission.complete_expression):
            progress.completion_started = True
            self.play_scene(mission, "complete", continuation={"action": "complete_mission", "mission_id": mission.mission_id})

    def mission_condition_holds(self, mission, expression):
        try:
            return self.evaluate_mission_script_expression(expression, mission)
        except MissionExpressionError as error:
            self.add_journal(f"Mission '{mission.title}' has an invalid condition: {error}")
            return False

    def watch_deadline(self, mission, progress, dt):
        """Run the clock down. False once the time is up."""
        if progress.deadline_remaining <= 0.0:
            return True
        progress.deadline_remaining = max(0.0, progress.deadline_remaining - dt)
        if progress.deadline_remaining <= 0.0:
            self.fail_mission(mission, "The time agreed has run out.", "timeup")
            return False
        days = progress.deadline_remaining / SIMULATION_SECONDS_PER_GAME_DAY
        if progress.warnings_given < len(DEADLINE_WARNINGS) and days <= DEADLINE_WARNINGS[progress.warnings_given][0]:
            words = DEADLINE_WARNINGS[progress.warnings_given][1]
            progress.warnings_given += 1
            self.toast_message(words.format(days=math.ceil(days), mission=mission.name), 5.0)
            self.dispatch_mission_trigger("deadline_near", {"mission": mission.title, "name": mission.name, "amount": days})
        return True

    def start_mission_from_conditions(self):
        """Missions with a start condition and no event begin as soon as it holds."""
        key = (id(self.missions), len(self.missions))
        if getattr(self, "_self_starting_missions_key", None) != key:
            self._self_starting_missions = tuple(mission for mission in self.missions if mission.start_expression and not mission.start_events)
            self._self_starting_missions_key = key
        for mission in self._self_starting_missions:
            if not self.mission_may_start(mission):
                continue
            try:
                if self.evaluate_mission_script_expression(mission.start_expression, mission):
                    self.accept_mission(mission)
                    return
            except MissionExpressionError as error:
                self.add_journal(f"Mission '{mission.title}' has an invalid start condition: {error}")
                self.mission_states[mission.mission_id] = "failed"

    def complete_mission(self, mission):
        progress = self.missions_in_hand[mission.mission_id]
        self.reward_crew_for_successful_voyage(mission)
        self.reward_mission_diplomacy(mission)
        self.world_flags[f"mission_completed_at:{mission.mission_id}"] = float(self.world_time)
        if mission.category == "intro" and self.docked_port:
            self.set_world_flag("tutorial_last_port", self.docked_port)
            self.set_world_flag("tutorial_last_port_visit_count", int(self.world_flags.get(f"port_visits:{self.docked_port}", 0)))
        reward = progress.script_reward if mission.script_reward_mode else int(progress.reward)
        if not mission.script_reward_mode:
            self.gold += reward
        if reward > 0:
            self.add_journal(f"Completed {mission.name}. Received {reward:,} gold.")
            notice = f"Done: {mission.name}. {reward:,} gold."
        else:
            self.add_journal(f"Completed {mission.name}. No payment was taken.")
            notice = f"Done: {mission.name}." + (" You took no payment." if mission.script_reward_mode else "")
        self.mission_result_title = mission.name
        self.mission_result_reward = reward
        self.mission_result_timer = 0.0
        self.mission_result_open = mission.category != "intro"
        if mission.category == "intro":
            notice = f"Learned: {mission.name}." + (f" · +{reward:,} gold" if reward > 0 else "")
        self.toast_message(notice, 5.0 if mission.category == "intro" else 10.0)
        self.put_down_mission(mission, "available" if mission.repeatable else "done")
        self.dispatch_mission_trigger("mission_done", {"mission": mission.title, "name": mission.name, "amount": reward})

    def trigger_port_visit(self, port):
        """Everything that follows from coming into harbour, for every mission in hand."""
        for mission in self.missions:
            if mission.category == "main" and self.mission_was_put_off(mission):
                self.ambient_mission_states[mission.mission_id]["status"] = "waiting"
        self.dispatch_mission_trigger("landing", {
            "port": port.name, "name": port.name, "faction": port.faction, "prosperity": float(port.local_prosperity),
            "services": [key for key, enabled in (port.services or {}).items() if enabled],
            "shipyards": list(world_data_module.PORT_SERVICE_DATA.get(port.name, {}).get("shipyards", [])),
        })
        for mission in self.active_missions():
            self.call_at_port(mission, port)

    def call_at_port(self, mission, port):
        progress = self.mission_progress(mission)
        if progress is None or progress.completion_started:
            return
        self.check_objectives(mission)
        if progress.waypoint_index < len(mission.waypoints):
            self.call_at_waypoint(mission, progress, port)
            return
        if mission.destination != port.name:
            return
        if not progress.returning and not self.tasks_are_done(mission, progress):
            self.finish_race(mission, progress)
            if not self.tasks_are_done(mission, progress):
                if mission.mission_id in self.missions_in_hand:
                    self.toast_message(f"{mission.name}: there is something left to do first. {self.mission_task(mission)}", 5.5)
                return
        else:
            self.finish_race(mission, progress)
        if mission.mission_id not in self.missions_in_hand:
            return
        progress.completion_started = True
        self.play_scene(mission, "visit", continuation={"action": "start_completion", "mission_id": mission.mission_id})

    def call_at_waypoint(self, mission, progress, port):
        expected = mission.waypoints[progress.waypoint_index]
        if port.name != expected.port:
            if port.name == mission.destination and port.name != progress.origin_port:
                self.toast_message(f"You have reached {mission.destination}, but there is still a call to make at {expected.port}.", 5.5)
            return
        progress.waypoint_index += 1
        self.add_journal(f"{mission.name}: {expected.objective} ({port.name}, {progress.waypoint_index} of {len(mission.waypoints)}).")
        self.toast_message(f"{port.name} is done with. That is {progress.waypoint_index} of {len(mission.waypoints)}.", 5.0)
        scene = next((name for name in (f"waypoint_{progress.waypoint_index}", "stopover", "waypoint") if mission.sections.get(name)), None)
        if scene:
            self.play_scene(mission, scene)

    def register_pirate_beaten(self, pirate, by_player=False, captured=False):
        """Settle everything that hangs on this ship: bounties, contracts and the mission that sent you after her."""
        fate = "taken" if captured else "sunk"
        if by_player:
            self.combat_kills += 1
            self.increase_combat_rating(2.5)
            bounty = max(0, int(pirate.bounty_reward))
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
        mission = self.find_event_mission(pirate.mission_id) if pirate.objective_target else None
        progress = self.mission_progress(mission)
        if progress is None or not mission.is_battle or progress.returning:
            return
        index = mission.objectives.index(mission.objective("kills"))
        if progress.done[index]:
            return
        wanted = mission.objectives[index].count
        progress.counts[index] += 1
        self.toast_message(f"{pirate.name} is {fate}. That is {progress.counts[index]:.0f} of {wanted:.0f}.", 4.0)
        self.add_journal(f"{mission.name}: {pirate.name} is {fate} ({progress.counts[index]:.0f} of {wanted:.0f}).")
        finished = progress.counts[index] >= wanted
        scenes = (["capture"] if captured else []) + ["victory", "kill"] if finished else ["kill"]
        scene = next((name for name in scenes if mission.sections.get(name)), None)
        if scene:
            self.play_scene(mission, scene, context={"name": scene, "payload": {"name": pirate.name, "ship_class": pirate.ship_type}})
        if finished:
            self.check_objectives(mission)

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
        self.offer_made_this_call = self.mission_taken_this_call = False
        self.refresh_day_job_board_on_docking(port.name)
        self.set_world_flag(f"visited_port:{port.name}", True)
        visit_key = f"port_visits:{port.name}"
        self.set_world_flag(visit_key, int(self.world_flags.get(visit_key, 0)) + 1)
        self.oars_deployed = False
        self.ship_x, self.ship_y, self.ship_heading = self.berth_pose(port, slot)
        self.ship_vx = 0.0
        self.ship_vy = 0.0
        self.replenish_undercrewed_ships_at_port(port.name)
        self.near_port = port
        self.shake_off_pursuit()
        for mission in self.active_missions():
            self.play_scene(mission, "enter")
        self.trigger_port_visit(port)
        self.complete_day_job_at_port(port)
        if self.conversation is None:
            self.look_after_the_shipwrecked()
        try:
            self.save_game(self.autosave_slot_name(), notify=False)
            self.toast_message(f"Made fast at {port.name}, berth {slot + 1}. Autosaved.", 3.8)
        except (OSError, ValueError) as error:
            self.toast_message(f"Docked at {port.name}, but autosave failed: {error}", 5.0)
        self.open_port_menu("overview")
        return True

    def undock(self):
        port = self.ports_by_name[self.docked_port]
        self.ship_heading = self.departure_heading(port, self.player_berth_slot)
        self.close_port_menu()
        self.docked_port = None
        self.offer_made_this_call = self.mission_taken_this_call = False
        self.start_departure_scenes()
        self.dispatch_mission_trigger("departed", {"port": port.name, "name": port.name, "faction": port.faction})
        self.toast_message("You cast off. Keep the wind in your sails and the rocks off your keel.", 3.0)
