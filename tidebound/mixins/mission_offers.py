from ..common import *
from ..mission_expression import MissionExpressionError

ANY_PORT = {"", "any port", "any harbour", "any harbor", "*"}
WAITING_LIST_KEPT_FOR = 700


class MissionOffersMixin:
    """Who comes to find the captain. In harbour one mission is offered for each docking, and the rest wait for the next."""

    def initialise_offers(self):
        self.offer_made_this_call = False
        self.mission_taken_this_call = False
        self.last_mission_offered = ""
        self.missions_put_off = []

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

    def missions_waiting_here(self):
        """Everybody in this harbour who wants the captain for something, in the order they will speak up."""
        if self.docked_port is None:
            return []
        moment = (self.docked_port, tuple(self.missions_in_hand), self.conversation is None, int(self.world_time), pygame.time.get_ticks() // WAITING_LIST_KEPT_FOR)
        if getattr(self, "_waiting_list_moment", None) != moment:
            self._waiting_list_moment = moment
            learning = not self.intro_mission_completed()
            self._waiting_list = sorted(
                (mission for mission in self.missions if (mission.category == "intro") == learning and self.could_be_offered_here(mission)),
                key=self.offer_order)
        return self._waiting_list

    def could_be_offered_here(self, mission):
        if (self.mission_state(mission) != "available" or mission.ambient or mission.event_expression or mission.category in {"ambient", "event"}
                or mission.mission_id in self.missions_in_hand or not mission.sections.get("offer")):
            return False
        if mission.source != self.docked_port and mission.source.lower() not in ANY_PORT:
            return False
        return (self.mission_offer_location_matches(mission) and not self.offer_is_resting(mission)
                and self.mission_is_visible(mission) and self.requirements_met(mission))

    def offer_order(self, mission):
        """The story first, then whoever has waited longest. Whoever spoke up last time lets somebody else go first."""
        put_off = self.missions_put_off.index(mission.mission_id) + 1 if mission.mission_id in self.missions_put_off else 0
        return mission.mission_id == self.last_mission_offered, mission.category != "main", put_off, -mission.priority, mission.name

    def offer_mission_in_port(self):
        if self.offer_made_this_call or self.mission_taken_this_call or self.lesson_in_hand():
            return
        mission = next((mission for mission in self.missions_waiting_here() if not self.reason_not_to_start(mission)), None)
        if mission is not None:
            self.offer_mission(mission)

    def offer_mission(self, mission):
        if self.docked_port and not mission.ambient:
            self.offer_made_this_call = True
            self.last_mission_offered = mission.mission_id
            self._waiting_list_moment = None
        self.start_conversation(mission, "offer", continuation={"action": "finish_ambient_scene", "mission_id": mission.mission_id})

    def offer_record(self, mission):
        return self.ambient_mission_states.setdefault(mission.mission_id, {"status": "waiting", "trigger_count": 0, "cooldown_remaining": 0.0})

    def offer_is_resting(self, mission):
        """Whether this has been offered as often as it should be, or too lately to be offered again."""
        record = self.ambient_mission_states.get(mission.mission_id)
        if record is None:
            return False
        used_up = mission.max_triggers and record["trigger_count"] >= mission.max_triggers
        return bool(used_up or record["cooldown_remaining"] > 0.0 or record["status"] == "completed" and not mission.repeatable)

    def update_ambient_missions(self, dt):
        """Offer whatever is ready to be offered, and play the scenes that are only there for company."""
        if self.conversation is not None or self.scene_queue:
            return
        if self.docked_port:
            self.offer_mission_in_port()
        if self.conversation is not None or not self.intro_mission_completed():
            return
        for mission in self.missions_that_offer_themselves():
            record = self.offer_record(mission)
            if self.mission_state(mission) != "available":
                record["status"] = "completed"
                continue
            if record["status"] == "active":
                record["status"] = "waiting"
            record["cooldown_remaining"] = max(0.0, record["cooldown_remaining"] - dt)
            if self.offer_is_resting(mission) or (not mission.ambient and (self.docked_port or self.reason_not_to_start(mission))):
                continue
            if mission.source and self.docked_port and mission.source != self.docked_port and mission.offer_at == "port":
                continue
            if not self.mission_offer_location_matches(mission) or not self.mission_is_visible(mission) or not self.requirements_met(mission):
                continue
            record["status"] = "active"
            self.offer_mission(mission)
            if self.conversation is not None:
                return

    def missions_that_offer_themselves(self):
        key = (id(self.missions), len(self.missions))
        if getattr(self, "_self_offering_missions_key", None) != key:
            self._self_offering_missions_key = key
            self._self_offering_missions = tuple(sorted(
                (mission for mission in self.missions if mission.ambient or mission.offer_expression or mission.offer_at != "port"),
                key=lambda mission: (-mission.priority, mission.name)))
        return self._self_offering_missions

    def finish_ambient_scene(self, mission_id):
        mission = self.find_event_mission(mission_id)
        if mission is None:
            return
        record = self.offer_record(mission)
        if self.world_flags.pop(f"mission_deferred:{mission_id}", False):
            record["status"] = "waiting"
            if mission_id in self.missions_put_off:
                self.missions_put_off.remove(mission_id)
            self.missions_put_off.append(mission_id)
            if not self.docked_port:
                record["cooldown_remaining"] = max(12.0, min(30.0, float(mission.cooldown_seconds)))
            return
        record["trigger_count"] += 1
        worth_repeating = mission.repeatable and self.mission_state(mission) not in {"declined", "active", "done"}
        record["status"] = "waiting" if worth_repeating else "completed"
        if worth_repeating:
            record["cooldown_remaining"] = max(0.0, float(mission.cooldown_seconds))

    def decline_mission_offer(self, mission):
        if mission is None or mission.mission_id in self.missions_in_hand:
            return False
        if mission.repeatable or mission.category == "main":
            self.add_journal(f"Declined offer: {mission.name}. This offer may return later.")
            return True
        self.mission_states[mission.mission_id] = "declined"
        self.add_journal(f"Declined: {mission.name}. This offer will not be available again.")
        return True

    def show_mission_offer_by_id(self, mission_id):
        """A mission script can send the captain straight to another offer."""
        mission = next((mission for mission in self.missions_waiting_here() if mission.mission_id == mission_id), None)
        if mission is None:
            self.toast_message("That posting has already been taken or is no longer available.", 3.0)
            return
        self.offer_mission(mission)
