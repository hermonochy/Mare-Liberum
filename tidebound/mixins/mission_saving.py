from ..mission_progress import MissionProgress


class MissionSavingMixin:
    """Writes down every mission in hand, and picks them up again when a voyage is loaded."""

    def missions_for_save(self):
        return {
            "mission_states": dict(self.mission_states),
            "missions_in_hand": [progress.for_save() for progress in self.missions_in_hand.values()],
            "tracked_mission_id": self.tracked_mission_id,
            "scene_queue": list(self.scene_queue),
            "pending_mission_triggers": list(self.pending_mission_triggers),
            "mission_fleet_action_serial": self.mission_fleet_action_serial,
            "mission_result_title": self.mission_result_title,
            "mission_result_reward": self.mission_result_reward,
            "offer_made_this_call": self.offer_made_this_call,
            "mission_taken_this_call": self.mission_taken_this_call,
            "last_mission_offered": self.last_mission_offered,
            "missions_put_off": list(self.missions_put_off),
            "pursued_by": list(self.pursued_by),
        }

    def restore_missions(self, story):
        self.initialise_missions()
        by_id, _ = self._mission_lookup_maps()
        self.mission_states.update({key: value for key, value in story.get("mission_states", {}).items() if key in self.mission_states})
        saved = story.get("missions_in_hand")
        for entry in self.old_mission_in_hand(story) if saved is None else saved:
            mission = by_id.get(entry.get("mission_id"))
            if mission is not None:
                progress = MissionProgress.from_save(entry).prepare(mission.objectives)
                progress.waypoint_index = max(0, min(len(mission.waypoints), int(progress.waypoint_index)))
                self.missions_in_hand[mission.mission_id] = progress
                self.mission_states[mission.mission_id] = "active"
        for mission_id, state in self.mission_states.items():
            if state == "active" and mission_id not in self.missions_in_hand:
                self.mission_states[mission_id] = "available"
        self.tracked_mission_id = story.get("tracked_mission_id")
        self.scene_queue = [scene for scene in story.get("scene_queue", []) if scene.get("mission_id") in by_id]
        self.pending_mission_triggers = list(story.get("pending_mission_triggers", []))
        self.mission_fleet_action_serial = max(0, int(story.get("mission_fleet_action_serial", 0)))
        self.mission_result_title = str(story.get("mission_result_title", ""))
        self.mission_result_reward = max(0, int(story.get("mission_result_reward", 0)))
        self.offer_made_this_call = bool(story.get("offer_made_this_call", False))
        self.mission_taken_this_call = bool(story.get("mission_taken_this_call", False))
        self.last_mission_offered = str(story.get("last_mission_offered", ""))
        self.missions_put_off = [mission_id for mission_id in story.get("missions_put_off", []) if mission_id in by_id]
        self.pursued_by = list(story.get("pursued_by", []))

    def old_mission_in_hand(self, story):
        """Voyages saved when there could only be one mission at a time."""
        by_id, _ = self._mission_lookup_maps()
        mission = by_id.get(story.get("active_mission_id"))
        if mission is None:
            return []
        returning = bool(story.get("mission_returning", False))
        return [{
            "mission_id": mission.mission_id, "origin_port": str(story.get("mission_origin_port") or ""), "reward": self.mission_price(mission, str(story.get("mission_origin_port") or "") or None),
            "script_reward": int(story.get("mission_script_reward_total", 0)), "waypoint_index": int(story.get("mission_waypoint_index", 0)),
            "counts": [float(story.get("mission_kills", 0)) if objective.kind == "kills" else 0.0 for objective in mission.objectives],
            "done": [returning] * len(mission.objectives), "returning": returning, "departed": True,
            "completion_started": bool(story.get("mission_completion_started", False)), "ships_spawned": bool(story.get("mission_fleet_spawned", False)),
            "deadline_remaining": float(story.get("mission_deadline_remaining", 0.0)),
        }]

    def resume_interrupted_endings(self):
        """A mission saved just as it was ending plays its last scene again, unless that scene is still there to be finished."""
        waiting = {scene["mission_id"] for scene in self.scene_queue if scene.get("continuation")}
        if self.conversation is not None and self.conversation.continuation:
            waiting.add(self.conversation.continuation.get("mission_id"))
        for mission in self.active_missions():
            if self.mission_progress(mission).completion_started and mission.mission_id not in waiting:
                at_destination = self.docked_port == mission.destination
                self.play_scene(mission, "visit" if at_destination else "complete",
                                continuation={"action": "start_completion" if at_destination else "complete_mission", "mission_id": mission.mission_id})
