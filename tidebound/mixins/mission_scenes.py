import copy
from contextlib import contextmanager

from ..common import *
from ..mission_expression import MissionExpressionError
from ..mission_system import MissionParser

WAITING_TRIGGERS_KEPT = 40


class MissionScenesMixin:
    """Conversations, and the events that start them. Several missions can have something to say about the same event,
    so scenes wait their turn."""

    def initialise_scenes(self):
        self.scene_queue = []
        self.pending_mission_triggers = []
        self.mission_trigger_context = {}
        self.mission_context_id = None

    def start_conversation(self, mission, event, on_end=None, continuation=None, context=None):
        nodes = mission.sections.get(event, []) if mission else []
        if not nodes:
            if continuation:
                self.resume_conversation_continuation(continuation)
            elif on_end:
                on_end()
            return
        speaker = mission.section_speakers.get(event.partition("|")[0], mission.speaker) if mission else "Harbourmaster"
        self.open_conversation(speaker, mission, nodes, event, on_end, continuation, context)

    def start_custom_conversation(self, speaker, nodes):
        self.open_conversation(speaker, None, nodes)

    def open_conversation(self, speaker, mission, nodes, event="", on_end=None, continuation=None, context=None):
        self.dialogue_speaker = speaker
        self.conversation = None
        self.release_guns()
        conversation = Conversation(self, mission, nodes, on_end, event, continuation, context)
        if not conversation.ended:
            self.conversation = conversation

    def play_scene(self, mission, section, continuation=None, context=None):
        """Play one of a mission's scenes, now or as soon as whoever is talking has finished."""
        if not mission.sections.get(section) and not continuation:
            return False
        if section in mission.once:
            progress = self.mission_progress(mission)
            if progress is not None:
                if section in progress.scenes_played:
                    return False
                progress.scenes_played.append(section)
        scene = {"mission_id": mission.mission_id, "section": section, "continuation": continuation, "context": copy.deepcopy(context or {})}
        if self.conversation is not None or self.scene_queue:
            self.scene_queue.append(scene)
        else:
            self.start_conversation(mission, section, continuation=continuation, context=scene["context"])
        return True

    def play_next_scene(self):
        """Start the next scene that is waiting, if nothing else has the captain's attention."""
        while self.scene_queue and self.conversation is None and not self.mission_result_open and not self.boarding_open:
            scene = self.scene_queue.pop(0)
            mission = self.find_event_mission(scene["mission_id"])
            if mission is not None:
                self.start_conversation(mission, scene["section"], continuation=scene.get("continuation"), context=scene.get("context"))

    def resume_conversation_continuation(self, continuation):
        action = str(continuation.get("action", "")) if isinstance(continuation, dict) else ""
        mission = self.find_event_mission(continuation.get("mission_id", "")) if action else None
        if mission is None:
            return
        progress = self.mission_progress(mission)
        if action == "start_completion":
            self.start_completion_conversation(mission)
        elif action == "complete_mission" and progress is not None and progress.completion_started:
            self.complete_mission(mission)
        elif action == "fail_mission" and progress is not None:
            self.fail_mission(mission, str(continuation.get("reason", "")))
        elif action == "finish_ambient_scene":
            self.finish_ambient_scene(mission.mission_id)

    @contextmanager
    def speaking_for(self, mission, context=None):
        """While this is open, mission variables and event details belong to this mission and this event."""
        previous = self.mission_context_id, self.mission_trigger_context
        self.mission_context_id = mission.mission_id if mission is not None else self.mission_context_id
        self.mission_trigger_context = context if context else self.mission_trigger_context
        try:
            yield
        finally:
            self.mission_context_id, self.mission_trigger_context = previous

    def trigger_context(self):
        return self.mission_trigger_context or getattr(self.conversation, "trigger_context", None) or {}

    def trigger_payload(self):
        return self.trigger_context().get("payload") or {}

    def trigger_name(self):
        return str(self.trigger_context().get("name", ""))

    def dispatch_mission_trigger(self, event_name, payload=None):
        """Tell every mission that something has happened. True if one of them had something to say about it."""
        event_name = MissionParser.normalise_event_name(event_name)
        payload = copy.deepcopy(payload) if isinstance(payload, dict) else {}
        context = {"name": event_name, "payload": payload}
        answered = False
        self.count_towards_objectives(event_name, payload)
        for mission in self.active_missions():
            scene = mission.scene_for(event_name, payload)
            if scene and event_name not in self.SCENES_PLAYED_BY_THE_RUNTIME:
                answered = self.play_scene(mission, scene, context=context) or answered
        if any(event_name in mission.start_events and self.mission_state(mission) == "available" for mission in self.missions):
            if self.conversation is not None or self.scene_queue:
                self.pending_mission_triggers.append({"event": event_name, "payload": payload})
                del self.pending_mission_triggers[:-WAITING_TRIGGERS_KEPT]
            else:
                answered = self.start_mission_from_event(context) or answered
        return answered

    def start_mission_from_event(self, context):
        event_name = context["name"]
        candidates = sorted((mission for mission in self.missions if event_name in mission.start_events),
                            key=lambda mission: (-mission.priority, mission.title.casefold()))
        for mission in candidates:
            if not self.mission_may_start(mission):
                continue
            with self.speaking_for(mission, context):
                try:
                    if mission.start_expression and not self.evaluate_mission_script_expression(mission.start_expression):
                        continue
                except MissionExpressionError as error:
                    self.add_journal(f"Mission '{mission.title}' has an invalid start condition: {error}")
                    continue
                if self.accept_mission(mission, start_accept_dialogue=False):
                    self.play_scene(mission, mission.scene_for(event_name, context["payload"]) or "accept", context=context)
                    return True
        return False

    def process_pending_mission_triggers(self):
        """Offer events that came at an awkward moment to the missions that start with them."""
        if self.conversation is not None or self.scene_queue or not self.pending_mission_triggers:
            return
        waiting, self.pending_mission_triggers = self.pending_mission_triggers, []
        for index, item in enumerate(waiting):
            if self.start_mission_from_event({"name": item.get("event", ""), "payload": item.get("payload", {})}):
                self.pending_mission_triggers = waiting[index + 1:]
                return
