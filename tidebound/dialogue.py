import pygame
import shlex

from .mission_system import BranchNode, ChoiceNode, CommandNode, GotoNode, LabelNode, OptionNode, TextNode


class Conversation:
    def __init__(self, game, mission, nodes, on_end=None, section_name="", continuation=None):
        self.game = game
        self.mission = mission
        self.nodes = []
        self.labels = {}
        self.index = 0
        self.current = None
        self.selected = 0
        self.on_end = on_end
        self.section_name = section_name
        self.continuation = dict(continuation) if isinstance(continuation, dict) else None
        self.trigger_context = {}
        self.scroll_offset = 0
        self.read_history = []
        self.ended = False
        self.flatten(nodes)
        self.advance()

    def flatten(self, nodes):
        option_bodies = []
        self.append_nodes(nodes, option_bodies)
        self.nodes.append(CommandNode("end"))
        while option_bodies:
            label, actions, return_label = option_bodies.pop(0)
            self.labels[label] = len(self.nodes)
            self.append_nodes(actions, option_bodies)
            self.nodes.append(GotoNode(return_label))

    def append_nodes(self, nodes, option_bodies):
        for node in nodes:
            if isinstance(node, LabelNode):
                self.labels[node.name] = len(self.nodes)
                self.append_nodes(node.children, option_bodies)
            elif isinstance(node, TextNode):
                self.nodes.append(TextNode(self.expand(node.text)))
            elif isinstance(node, ChoiceNode):
                position = len(self.nodes)
                return_label = f"@after_{position}"
                self.labels[return_label] = position + 1
                options = []
                for index, option in enumerate(node.options):
                    label = f"@option_{position}_{index}"
                    option_bodies.append((label, option.actions, return_label))
                    options.append(OptionNode(self.expand(option.text), [GotoNode(label)]))
                self.nodes.append(ChoiceNode(options))
            else:
                self.nodes.append(node)

    def expand(self, text):
        return text.replace("<ship>", str(getattr(self.game, "player_ship_name", "") or "the ship"))

    def finish(self):
        if self.ended:
            return
        if (
            self.mission is not None
            and self.section_name == "offer"
            and isinstance(self.continuation, dict)
            and self.continuation.get("action") == "finish_ambient_scene"
            and not getattr(self.mission, "ambient", False)
            and self.game.mission_state(self.mission) == "available"
        ):
            self.game.set_world_flag(f"mission_deferred:{self.mission.mission_id}", True)
        self.ended = True
        self.current = None
        callback = self.on_end
        continuation = self.continuation
        self.game.conversation = None
        if continuation and hasattr(self.game, "resume_conversation_continuation"):
            self.game.resume_conversation_continuation(continuation)
        elif callback:
            callback()

    def escape(self):
        """Leave an offer, or skip ahead to the next decision so no outcome is lost."""
        if self.mission is None or self.section_name == "offer":
            self.finish()
            return
        while isinstance(self.current, TextNode) and not self.ended:
            self.advance()

    def jump(self, label):
        if label not in self.labels:
            self.finish()
            return
        self.index = self.labels[label]
        self.advance()

    def run_command(self, node):
        if node.command == "accept":
            mission = self.mission
            accepted = False
            if mission is not None and not getattr(mission, "ambient", False):
                accepted = self.game.accept_mission(mission, start_accept_dialogue=False)
                if not accepted and self.section_name == "offer" and self.continuation is not None:
                    self.game.set_world_flag(f"mission_deferred:{mission.mission_id}", True)
            self.finish()
            if accepted and mission.sections.get("accept"):
                self.game.start_conversation(mission, "accept")
            return True
        if node.command in {"close", "launch", "decline", "defer", "depart", "flee"}:
            mission = self.mission
            is_offer = mission is not None and self.section_name == "offer"
            if node.command == "decline" and is_offer:
                self.game.decline_mission_offer(mission)
                if getattr(mission, "repeatable", False):
                    self.game.toast_message(f"Declined: {mission.name}. It may be offered again later.", 4.0)
                else:
                    self.game.toast_message(f"Declined: {mission.name}. This offer will not return.", 4.0)
            if node.command == "defer" and is_offer:
                if self.on_end is not None or self.continuation is not None:
                    self.game.set_world_flag(f"mission_deferred:{mission.mission_id}", True)
                self.game.toast_message(f"Deferred: {mission.name}. The offer may return later.", 4.0)
            if node.command == "close" and is_offer and (self.on_end is not None or self.continuation is not None):
                self.game.set_world_flag(f"mission_deferred:{mission.mission_id}", True)
            self.finish()
            if is_offer and node.command in {"decline", "defer"} and mission.sections.get(node.command):
                self.game.start_conversation(mission, node.command)
            return True
        if node.command == "abort_mission":
            mission = self.game.abort_active_mission(start_abort_dialogue=False)
            self.finish()
            if mission is not None and mission.sections.get("abort"):
                self.game.start_conversation(mission, "abort")
            return True
        if node.command == "end":
            self.finish()
            return True
        if node.command == "log":
            self.game.add_journal(node.value)
            return False
        if node.command == "log_person":
            name, _, note = node.value.partition("\n")
            self.game.record_person(name, note)
            return False
        if node.command in {"set_flag", "set"}:
            parts = shlex.split(node.value)
            if parts:
                raw = parts[1].lower() if len(parts) > 1 else "true"
                parsed = True if raw == "true" else False if raw == "false" else raw
                try:
                    numeric = float(raw)
                    parsed = int(numeric) if numeric.is_integer() else numeric
                except ValueError:
                    pass
                self.game.set_world_flag(parts[0], parsed)
            return False
        if node.command in {"clear_flag", "clear"}:
            parts = shlex.split(node.value)
            if parts:
                self.game.world_flags.pop(parts[0], None)
            return False
        if node.command == "increment_flag":
            parts = shlex.split(node.value)
            if len(parts) >= 2:
                key = parts[0]
                try:
                    amount = int(parts[1])
                except ValueError:
                    amount = 1
                current = self.game.world_flags.get(key, 0)
                try:
                    current = int(current)
                except (TypeError, ValueError):
                    current = 0
                self.game.set_world_flag(key, current + amount)
            return False
        if node.command in {"set_salary", "adjust_salary"}:
            parts = shlex.split(node.value)
            if len(parts) >= 2:
                name = parts[0].strip()
                try:
                    amount = int(float(parts[1]))
                except (TypeError, ValueError):
                    amount = 0
                if name:
                    salaries = getattr(self.game, "player_salaries", None)
                    if not isinstance(salaries, dict):
                        salaries = {}
                        self.game.player_salaries = salaries
                    if node.command == "set_salary":
                        salaries[name] = amount
                    else:
                        salaries[name] = int(salaries.get(name, 0)) + amount
                    current = salaries[name]
                    if current > 0:
                        description = f"{current:,} gold per month paid to you"
                    elif current < 0:
                        description = f"{abs(current):,} gold per month paid by you"
                    else:
                        description = "no monthly payment"
                    self.game.add_journal(f"Salary arrangement '{name}' set to {description}.")
                    self.game.toast_message(f"Salary arrangement: {name} — {description}.", 4.0)
            return False
        if node.command == "give_gold":
            amount = int(float(node.value.strip() or 0))
            self.game.gold = max(0, self.game.gold + amount)
            return False
        if node.command == "reward":
            amount = int(node.value.strip() or 0)
            self.game.award_mission_script_reward(self.mission, amount)
            return False
        if node.command == "adjust_relation":
            parts = shlex.split(node.value)
            if len(parts) >= 2:
                self.game.adjust_faction_relation(parts[0], int(float(parts[1])), "A conversation changed your standing.")
            return False
        if node.command == "schedule_event":
            parts = shlex.split(node.value)
            if parts:
                delay = float(parts[1]) if len(parts) > 1 else None
                self.game.schedule_mission_event(parts[0], delay)
            return False
        if node.command == "reveal_island":
            parts = shlex.split(node.value)
            if parts:
                self.game.reveal_event_island(parts[0])
            return False
        if node.command == "reveal_wreck":
            parts = shlex.split(node.value)
            target = parts[0] if parts else ""
            wreck = next((item for item in self.game.shipwrecks if item.wreck_id == target or item.name == target), None)
            if wreck:
                wreck.discovered = True
            return False
        if node.command == "set_wind":
            parts = node.value.split()
            if len(parts) >= 2:
                self.game.mission_wind_override = {
                    "angle": float(parts[0]) % 360.0,
                    "strength": max(0.0, min(1.0, float(parts[1]))),
                    "remaining": float(parts[2]) if len(parts) > 2 else 240.0,
                }
            return False
        if node.command == "set_sea_state":
            parts = shlex.split(node.value)
            state_name = parts[0] if parts else ""
            strengths = {"calm": 0.16, "swell": 0.38, "rough": 0.68, "storm": 0.92}
            if state_name in strengths:
                self.game.mission_wind_override = {
                    "angle": self.game.wind_angle,
                    "strength": strengths[state_name],
                    "remaining": float(parts[1]) if len(parts) > 1 else 240.0,
                }
                self.game.set_world_flag("sea_state", state_name)
            return False
        if node.command in {
            "spawn_fleet", "add_cargo", "remove_cargo", "repair_ship",
            "grant_item", "grant_upgrade", "set_bounty", "set_gold",
            "add_flag", "remove_flag", "set_mission_state", "enable_event",
            "disable_event", "retreat_fleet", "spawn_island", "set_port_faction",
            "reveal_island", "reveal_wreck", "set_wind", "set_sea_state",
            "create_entity", "spawn_entity", "modify_entity", "set_entity_property",
            "delete_entity", "remove_entity", "move_entity", "add_port_service",
            "remove_port_service", "add_shipyard_ship", "remove_shipyard_ship",
            "set_variable", "add_variable", "remove_variable", "schedule_action", "emit_event",
        }:
            self.game.execute_mission_script_action(node.command, node.value, self.mission)
            return False
        if node.command == "mission_offer":
            self.finish()
            self.game.show_mission_offer_by_id(node.value)
            return True
        if node.command == "day_jobs":
            self.finish()
            self.game.open_day_job_board()
            return True
        if node.command == "shipyard":
            self.finish()
            self.game.open_shipyard()
            return True
        if node.command == "treasure_solve":
            self.game.complete_treasure(node.value)
            self.finish()
            return True
        if node.command == "treasure_wrong":
            self.game.fail_treasure_guess(node.value)
            self.finish()
            return True
        if node.command == "wreck_surface":
            self.game.salvage_wreck_surface(node.value)
            self.finish()
            return True
        if node.command == "wreck_deep":
            wreck_id = node.value
            self.finish()
            self.game.salvage_wreck_deep(wreck_id)
            return True
        if node.command in {"wreck_abandon", "wreck_haul", "wreck_personal_dive"}:
            wreck_id = node.value
            self.finish()
            self.game.resolve_wreck_salvage_choice(node.command, wreck_id)
            return True
        if node.command == "curiosities":
            self.finish()
            self.game.open_curiosities()
            return True
        if node.command == "purchase_unique":
            self.game.purchase_unique_offer(node.value)
            self.finish()
            return True
        if node.command == "inspect_scam":
            self.game.inspect_scam_offer(node.value)
            self.finish()
            return True
        if node.command == "learn_secret":
            self.game.learn_local_secret(node.value)
            self.finish()
            return True
        return False

    def advance(self):
        if isinstance(self.current, TextNode):
            self.read_history.append(self.current.text)
            self.scroll_offset = 10 ** 9
        while self.index < len(self.nodes):
            node = self.nodes[self.index]
            self.index += 1
            if isinstance(node, TextNode):
                self.current = node
                self.selected = 0
                self.scroll_offset = 10 ** 9 if self.read_history else 0
                return
            if isinstance(node, ChoiceNode):
                self.current = node
                self.selected = 0
                self.scroll_offset = 10 ** 9
                return
            if isinstance(node, GotoNode):
                self.jump(node.label)
                return
            if isinstance(node, BranchNode):
                try:
                    if node.expression and self.game.evaluate_mission_script_expression(node.expression):
                        self.jump(node.label)
                        return
                except (ValueError, TypeError) as error:
                    self.game.add_journal(f"A conversation condition could not be evaluated: {error}")
            if isinstance(node, CommandNode) and self.run_command(node):
                return
        self.finish()

    @staticmethod
    def node_to_data(node):
        if isinstance(node, TextNode):
            return {"type": "text", "text": node.text}
        if isinstance(node, GotoNode):
            return {"type": "goto", "label": node.label}
        if isinstance(node, BranchNode):
            return {"type": "branch", "label": node.label, "expression": node.expression}
        if isinstance(node, CommandNode):
            return {"type": "command", "command": node.command, "value": node.value}
        if isinstance(node, LabelNode):
            return {"type": "label", "name": node.name, "children": [Conversation.node_to_data(child) for child in node.children]}
        if isinstance(node, OptionNode):
            return {"type": "option", "text": node.text, "actions": [Conversation.node_to_data(child) for child in node.actions]}
        if isinstance(node, ChoiceNode):
            return {"type": "choice", "options": [Conversation.node_to_data(option) for option in node.options]}
        raise TypeError(f"Unsupported conversation node: {type(node).__name__}")

    @staticmethod
    def node_from_data(data):
        if not isinstance(data, dict):
            raise ValueError("Invalid saved conversation node")
        kind = data.get("type")
        if kind == "text":
            return TextNode(str(data.get("text", "")))
        if kind == "goto":
            return GotoNode(str(data.get("label", "")))
        if kind == "branch":
            return BranchNode(str(data.get("label", "")), str(data.get("expression", "")))
        if kind == "command":
            return CommandNode(str(data.get("command", "")), str(data.get("value", "")))
        if kind == "label":
            children = [Conversation.node_from_data(child) for child in data.get("children", [])]
            return LabelNode(str(data.get("name", "")), children)
        if kind == "option":
            actions = [Conversation.node_from_data(action) for action in data.get("actions", [])]
            return OptionNode(str(data.get("text", "")), actions)
        if kind == "choice":
            options = [Conversation.node_from_data(option) for option in data.get("options", [])]
            return ChoiceNode(options)
        raise ValueError(f"Unknown saved conversation node type: {kind}")

    def to_save_data(self):
        current_index = next((index for index, node in enumerate(self.nodes) if node is self.current), None)
        return {
            "mission_id": self.mission.mission_id if self.mission is not None else None,
            "section_name": self.section_name,
            "nodes": [self.node_to_data(node) for node in self.nodes],
            "labels": {str(label): int(index) for label, index in self.labels.items()},
            "index": int(self.index),
            "current_index": current_index,
            "selected": int(self.selected),
            "scroll_offset": int(self.scroll_offset),
            "read_history": list(self.read_history),
            "continuation": dict(self.continuation) if self.continuation else None,
            "trigger_context": dict(getattr(self, "trigger_context", {}) or {}),
        }

    @classmethod
    def from_save_data(cls, game, mission, data):
        if not isinstance(data, dict):
            raise ValueError("Invalid saved conversation")
        conversation = cls.__new__(cls)
        conversation.game = game
        conversation.mission = mission
        conversation.nodes = [cls.node_from_data(node) for node in data.get("nodes", [])]
        if any(
            isinstance(node, ChoiceNode) and any(not isinstance(option.actions[0], GotoNode) for option in node.options)
            for node in conversation.nodes
        ):
            raise ValueError("Saved conversation predates the current format")
        conversation.labels = {
            str(label): max(0, min(len(conversation.nodes), int(index)))
            for label, index in data.get("labels", {}).items()
        }
        conversation.index = max(0, min(len(conversation.nodes), int(data.get("index", 0))))
        current_index = data.get("current_index")
        if current_index is None:
            conversation.current = None
        else:
            current_index = int(current_index)
            conversation.current = conversation.nodes[current_index] if 0 <= current_index < len(conversation.nodes) else None
        conversation.selected = max(0, int(data.get("selected", 0)))
        if isinstance(conversation.current, ChoiceNode) and conversation.current.options:
            conversation.selected = min(conversation.selected, len(conversation.current.options) - 1)
        conversation.on_end = None
        conversation.section_name = str(data.get("section_name", ""))
        continuation = data.get("continuation")
        conversation.continuation = dict(continuation) if isinstance(continuation, dict) else None
        trigger_context = data.get("trigger_context", {})
        conversation.trigger_context = dict(trigger_context) if isinstance(trigger_context, dict) else {}
        conversation.scroll_offset = max(0, int(data.get("scroll_offset", 0)))
        history = data.get("read_history", [])
        conversation.read_history = [str(value) for value in history] if isinstance(history, list) else []
        conversation.ended = False
        return conversation

    def choose(self):
        if not isinstance(self.current, ChoiceNode) or not self.current.options:
            return
        option = self.current.options[self.selected]
        self.read_history.append(f"› {option.text}")
        self.scroll_offset = 10 ** 9
        self.jump(option.actions[0].label)

    def scroll_by(self, amount):
        if isinstance(self.current, (TextNode, ChoiceNode)):
            self.scroll_offset = max(0, int(self.scroll_offset) + int(amount))

    def handle_key(self, key):
        if isinstance(self.current, TextNode):
            if key in (pygame.K_UP, pygame.K_w):
                self.scroll_by(-1)
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.scroll_by(1)
            elif key == pygame.K_PAGEUP:
                self.scroll_by(-6)
            elif key == pygame.K_PAGEDOWN:
                self.scroll_by(6)
            elif key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_e, pygame.K_KP_ENTER):
                self.advance()
        elif isinstance(self.current, ChoiceNode):
            if key in (pygame.K_UP, pygame.K_w):
                self.selected = (self.selected - 1) % len(self.current.options)
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.selected = (self.selected + 1) % len(self.current.options)
            elif key in (pygame.K_PAGEUP,):
                self.scroll_by(-6)
            elif key in (pygame.K_PAGEDOWN,):
                self.scroll_by(6)
            elif key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_e):
                self.choose()
        elif key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_e):
            self.advance()
