from ..common import *

SIMULATION_SPEEDS = (1, 2, 4, 8, 16)
CONFIRM_KEYS = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)
FASTER_KEYS = (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS)
SLOWER_KEYS = (pygame.K_MINUS, pygame.K_KP_MINUS)
HELM_KEYS = (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT)
GUN_KEYS = (pygame.K_a, pygame.K_d, pygame.K_w, pygame.K_s)
ORDER_KEYS = {pygame.K_f: "fight", pygame.K_h: "hold_fire", pygame.K_g: "gather", pygame.K_v: "follow"}
CLOSE_ENOUGH_TO_DOCK = 62


class ControlsMixin:
    def selectable_vessel_at_screen(self, position):
        candidates = []
        if not self.player_sinking_active and not self.player_lost:
            candidates.append(self)
        candidates.extend(
            escort for escort in self.fleet
            if escort.hull > 0 and not getattr(escort, "sinking", False)
            and not getattr(escort, "parked_port", "")
        )
        candidates.extend(
            ship for ship in self.traffic_ships
            if ship.hull > 0 and not getattr(ship, "sinking", False)
        )
        candidates.extend(
            ship for ship in self.pirates
            if not ship.dead and ship.hull > 0 and not getattr(ship, "sinking", False)
        )
        world_position = self.screen_to_world(*position)
        best = None
        best_distance = float("inf")
        for vessel in candidates:
            polygon = self.vessel_hull_polygon(vessel)
            edge_tolerance = 7.0 / max(0.25, float(getattr(self, "camera_zoom", 1.0)))
            if (not point_in_polygon(world_position, polygon)
                    and nearest_polygon_edge(world_position[0], world_position[1], polygon)[1] > edge_tolerance):
                continue
            vessel_x = self.ship_x if vessel is self else vessel.x
            vessel_y = self.ship_y if vessel is self else vessel.y
            distance = math.hypot(world_position[0] - vessel_x, world_position[1] - vessel_y)
            if distance < best_distance:
                best = vessel
                best_distance = distance
        return best

    def selected_vessel_is_available(self):
        vessel = getattr(self, "selected_vessel", None)
        if vessel is None:
            return None
        if vessel is self:
            return None if self.player_lost else vessel
        collections = (self.fleet, self.traffic_ships, self.pirates)
        if not any(any(candidate is vessel for candidate in collection) for collection in collections):
            self.selected_vessel = None
            return None
        if getattr(vessel, "hull", 0) <= 0 and not getattr(vessel, "sinking", False):
            self.selected_vessel = None
            return None
        return vessel

    def vessel_is_non_hostile_to_player(self, vessel):
        if vessel is None:
            return False
        if any(member is vessel for member in self.fleet):
            return True
        if vessel is self:
            return True
        if vessel.player_provoked or getattr(vessel, "hostile_to_player", False) or self.is_wanted(vessel):
            return False
        if self.is_attacking_player(vessel):
            return False
        attitude = str(getattr(vessel, "player_attitude", "neutral")).lower()
        if attitude not in {"friendly", "neutral", "hostile"} and hasattr(self, "npc_relation_label"):
            attitude = str(self.npc_relation_label(vessel)).lower()
        return attitude != "hostile"

    def is_attacking_player(self, vessel):
        target = getattr(vessel, "npc_target_name", "") or getattr(vessel, "combat_target_name", "")
        return bool(target) and (target == "__player__" or any(escort.name == target for escort in self.fleet))

    def selected_friendly_fire_target(self):
        vessel = self.selected_vessel_is_available()
        if vessel is None or vessel is self:
            return None
        return vessel if self.vessel_is_non_hostile_to_player(vessel) else None

    def set_simulation_speed(self, multiplier):
        if multiplier not in SIMULATION_SPEEDS:
            return
        self.requested_simulation_speed = float(multiplier)
        if self.auto_slowdown_under_attack and (self.combat_speed_override_timer > 0.0 or self.player_under_attack()):
            self.simulation_speed = 1.0
            self.toast_message(f"Time is slowed while you are under attack. It will run at {multiplier}x again afterwards.", 3.0)
        else:
            self.simulation_speed = float(multiplier)
            self.toast_message(f"Time runs at {multiplier}x.", 2.2)

    def page_is_open(self):
        """Whether a full-screen page such as the logbook covers the sea."""
        return self.journal_open or self.treasure_chart_open or self.world_map_open or self.commander_ledger_open or self.diplomacy_open

    def on_deck(self):
        """Whether clicks and keys should reach the ship rather than a menu, page or conversation."""
        return not (
            self.menu_mode or self.save_dialog_open or self.port_menu_open or self.boarding_open or self.conversation
            or self.mission_result_open or self.day_job_result_open or self.prompt or self.page_is_open()
        )

    def change_simulation_speed(self, step):
        index = SIMULATION_SPEEDS.index(int(self.requested_simulation_speed)) + step
        self.set_simulation_speed(SIMULATION_SPEEDS[max(0, min(len(SIMULATION_SPEEDS) - 1, index))])

    def handle_simulation_speed_click(self, position):
        if not self.on_deck() or self.player_sinking_active or self.player_lost:
            return False
        for multiplier, rect in self.simulation_speed_buttons():
            if rect.collidepoint(position):
                self.set_simulation_speed(multiplier)
                return True
        return False

    def release_guns(self):
        for side in (-1, 1):
            self.cannon_held[side] = False
        for end in ("bow", "stern"):
            self.chaser_held[end] = False

    def handle_keydown(self, event):
        key = event.key
        if key not in GUN_KEYS + HELM_KEYS:
            self.chaser_held.update(bow=False, stern=False)
        if key in HELM_KEYS and self.autopilot_active():
            self.cancel_port_autopilot()
        if self.menu_mode or self.save_dialog_open:
            self.handle_menu_key(key)
        elif self.player_sinking_active or self.player_lost:
            return
        elif self.conversation:
            if key == pygame.K_ESCAPE:
                self.conversation.escape()
            else:
                self.conversation.handle_key(key)
        elif self.mission_result_open or self.day_job_result_open:
            if key in (*CONFIRM_KEYS, pygame.K_ESCAPE):
                self.mission_result_open = self.day_job_result_open = False
        elif self.port_menu_open:
            self.handle_port_menu_key(key)
        elif self.page_is_open():
            self.handle_page_key(key)
        else:
            self.handle_deck_key(key)

    def handle_page_key(self, key):
        step = (key in (pygame.K_DOWN, pygame.K_s)) - (key in (pygame.K_UP, pygame.K_w))
        if self.diplomacy_open:
            self.handle_diplomacy_key(key)
        elif self.commander_ledger_open:
            if key in (pygame.K_n, pygame.K_ESCAPE):
                self.commander_ledger_open = False
            else:
                self.commander_ledger_scroll += step
        elif self.world_map_open:
            if key in (pygame.K_m, pygame.K_ESCAPE):
                self.world_map_open = self.world_map_dragging = self.world_map_sort_menu_open = False
            elif key in FASTER_KEYS:
                self.zoom_world_map(1.18)
            elif key in SLOWER_KEYS:
                self.zoom_world_map(1 / 1.18)
            elif key == pygame.K_HOME:
                self.reset_world_map_view()
        elif self.journal_open:
            if key in (pygame.K_ESCAPE, pygame.K_j):
                self.journal_open = False
            else:
                self.handle_logbook_key(key)
        elif self.treasure_chart_open:
            if key in (pygame.K_ESCAPE, pygame.K_t):
                self.treasure_chart_open = False
            elif step:
                self.move_treasure_chart_selection(step)
            elif key in CONFIRM_KEYS:
                self.plot_selected_treasure_course()
            elif key == pygame.K_c:
                self.clear_treasure_course()

    def handle_deck_key(self, key):
        self.note_lesson_key(key)
        if key in (pygame.K_ESCAPE, pygame.K_F9, pygame.K_p):
            self.release_guns()
            self.show_menu("pause")
        elif key in ORDER_KEYS:
            self.set_selected_or_fleet_order(ORDER_KEYS[key])
        elif key in FASTER_KEYS or key in SLOWER_KEYS:
            self.change_simulation_speed(1 if key in FASTER_KEYS else -1)
        elif key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN):
            self.scroll_message_log(5 if key == pygame.K_PAGEUP else -5)
        elif key in (pygame.K_a, pygame.K_d):
            self.set_cannon_held(-1 if key == pygame.K_a else 1, True)
        elif key in (pygame.K_w, pygame.K_s):
            end = "bow" if key == pygame.K_w else "stern"
            self.chaser_held[end] = True
            self.fire_chaser_battery(end)
        else:
            commands = {
                pygame.K_F5: lambda: self.begin_save_dialog(return_to_pause=False),
                pygame.K_F1: self.toggle_help,
                pygame.K_m: lambda: setattr(self, "world_map_open", True),
                pygame.K_j: lambda: setattr(self, "journal_open", True),
                pygame.K_t: lambda: setattr(self, "treasure_chart_open", True),
                pygame.K_n: self.open_commander_ledger,
                pygame.K_i: self.open_diplomacy_ledger,
                pygame.K_y: self.open_trade_market,
                pygame.K_b: self.use_boat,
                pygame.K_e: self.open_harbour_services,
                pygame.K_q: self.ask_at_harbour_office,
                pygame.K_r: self.hail_or_look_about,
                pygame.K_x: lambda: self.signal_escorts("scatter"),
                pygame.K_z: lambda: self.signal_escorts("flee"),
                pygame.K_TAB: self.track_next_mission,
                pygame.K_c: self.recenter_camera,
                pygame.K_o: self.toggle_oars,
                pygame.K_l: self.dock_or_cast_off,
            }
            if key in commands:
                commands[key]()

    def note_lesson_key(self, key):
        lesson = self.lesson_in_hand()
        if lesson is None or self.docked_port:
            return
        if lesson.title == "The Canvas" and key in (pygame.K_UP, pygame.K_DOWN):
            self.set_world_flag("tutorial_sails_practised", True)
        elif lesson.title == "A Gunner's Lesson" and key in GUN_KEYS:
            self.set_world_flag("tutorial_combat_practised", True)

    def toggle_help(self):
        self.show_help = not self.show_help
        self.save_user_settings()

    def open_commander_ledger(self):
        self.commander_ledger_open = True
        self.commander_ledger_scroll = 0

    def open_harbour_services(self):
        if self.docked_port:
            self.open_port_menu("overview")

    def ask_at_harbour_office(self):
        if not self.docked_port:
            return
        if self.special_jobs_here():
            self.open_port_menu("harbourmaster")
        else:
            self.open_port_talk()

    def hail_or_look_about(self):
        if not self.hail_selected_ship():
            self.look_about()

    def look_about(self):
        """Work whatever is alongside: people in the water, a job, then a wreck, then a bottle or beach."""
        if not self.rescue_for_mission() and not self.try_interact_day_job() and not self.interact_shipwreck():
            self.interact_treasure()

    def something_to_work_here(self):
        return bool(self.rescue_within_reach() or self.day_job_within_reach() or self.nearest_shipwreck(230.0)
                    or self.nearest_unfound_bottle(175.0) or self.nearest_treasure_shore(230.0))

    def toggle_oars(self):
        if self.ship_is_disabled(self):
            return
        stats = self.player_ship_stats()
        if self.docked_port:
            self.toast_message("Your rowers are ashore.", 2.8)
        elif stats.get("oar_power", 0.0) <= 0 or not pulls_oars(self.current_ship, stats["rowers"]):
            self.toast_message("There are no oars that would move her.", 3.0)
        elif stats.get("base_sail_force", 1.0) <= 0.0:
            self.toast_message("Up to pull harder, Down to ease off. There's nothing here but oars.", 3.4)
        else:
            self.oars_deployed = not self.oars_deployed
            lesson = self.lesson_in_hand()
            if lesson is not None and lesson.title == "The Oars":
                self.set_world_flag("tutorial_oars_practised", True)
            self.toast_message(f"{stats['rowers']} at the oars. Pull." if self.oars_deployed else "Oars in. Let the canvas do it.", 3.0)

    def dock_or_cast_off(self):
        if self.docked_port:
            self.undock()
        elif self.near_port is None or self.port_attitude(self.near_port) == "HOSTILE" and self.shore_within_reach():
            self.land_here()
        elif math.hypot(self.ship_vx, self.ship_vy) > CLOSE_ENOUGH_TO_DOCK:
            self.toast_message("Too much way on her. Take in sail and come alongside slowly.", 3.0)
        else:
            self.dock(self.near_port)

    @staticmethod
    def wheel_position(event):
        if hasattr(event, "mouse_x") and hasattr(event, "mouse_y"):
            return event.mouse_x, event.mouse_y
        return pygame.mouse.get_pos()

    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.VIDEORESIZE:
            self.screen = pygame.display.get_surface() or self.screen
        elif not self._world_state_ready or self.menu_mode or self.save_dialog_open:
            self.handle_menu_event(event)
        elif self.prompt:
            self.handle_prompt_event(event)
        elif self.conversation:
            self.handle_conversation_event(event)
        elif self.boarding_open:
            self.handle_boarding_event(event)
        elif self.mission_result_open or self.day_job_result_open:
            if event.type == pygame.KEYDOWN:
                self.handle_keydown(event)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.mission_result_open = self.day_job_result_open = False
        elif self.port_menu_open:
            self.handle_port_menu_event(event)
        elif self.page_is_open():
            self.handle_page_event(event)
        else:
            self.handle_deck_event(event)

    def handle_menu_event(self, event):
        if event.type == pygame.KEYDOWN:
            self.handle_menu_key(event.key)
        elif event.type == pygame.TEXTINPUT and self.save_dialog_open:
            allowed = "".join(character for character in event.text if character.isprintable() and character not in "/\\:")
            self.save_name_input = (self.save_name_input + allowed)[:36]
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.handle_menu_click(event.pos)

    def handle_boarding_event(self, event):
        if event.type == pygame.KEYDOWN:
            self.handle_boarding_key(event.key)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.handle_boarding_click(event.pos)
        elif event.type == pygame.MOUSEWHEEL:
            self.handle_boarding_wheel(event.y)

    def handle_conversation_event(self, event):
        if event.type == pygame.KEYDOWN:
            self.handle_keydown(event)
        elif event.type == pygame.TEXTINPUT:
            self.conversation.type_text(event.text)
        elif event.type == pygame.MOUSEWHEEL:
            self.conversation.scroll_by(-event.y * 3)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self._dialogue_click_owner != (self.conversation, self.conversation.current):
                return
            for rect, index in self._dialogue_click_targets:
                if rect.collidepoint(event.pos):
                    if isinstance(self.conversation.current, AskNode):
                        self.conversation.give_answer()
                    elif index is None:
                        self.conversation.advance()
                    else:
                        self.conversation.selected = index
                        self.conversation.choose()
                    return

    def handle_port_menu_event(self, event):
        if event.type == pygame.KEYDOWN:
            self.handle_keydown(event)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.handle_port_menu_click(event.pos, getattr(event, "mod", pygame.key.get_mods()))
        elif event.type == pygame.MOUSEMOTION and getattr(self, "port_menu_drag_source_record", None) is not None:
            self.port_menu_handle_drag_motion(event.pos, getattr(event, "buttons", (0, 0, 0)))
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.port_menu_finish_drag(event.pos)
        elif event.type == pygame.MOUSEWHEEL:
            self.handle_port_menu_scroll(-event.y, pygame.mouse.get_pos())

    def handle_page_event(self, event):
        clicked = event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
        if event.type == pygame.KEYDOWN:
            self.handle_keydown(event)
        elif self.world_map_open:
            self.handle_world_map_event(event)
        elif event.type == pygame.MOUSEWHEEL:
            if self.journal_open:
                self.scroll_logbook(-event.y * 3)
            elif self.treasure_chart_open:
                self.move_treasure_chart_selection(-event.y)
            elif self.commander_ledger_open:
                self.commander_ledger_scroll -= event.y
        elif clicked and self.journal_open:
            self.handle_logbook_click(event.pos)
        elif clicked and self.treasure_chart_open:
            self.handle_treasure_chart_click(event.pos)

    def handle_world_map_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 2, 3):
            self.handle_world_map_click(event.pos, button=event.button)
        elif event.type == pygame.MOUSEBUTTONUP and event.button in (1, 2, 3):
            self.world_map_dragging = False
        elif event.type == pygame.MOUSEMOTION and self.world_map_dragging:
            self.clear_autopilot_click_if_dragged(event.pos)
            self.pan_world_map(event.pos[0] - self.world_map_drag_last[0], event.pos[1] - self.world_map_drag_last[1])
            self.world_map_drag_last = event.pos
        elif event.type == pygame.MOUSEWHEEL:
            anchor = self.wheel_position(event)
            chart = self.world_map_chart_rect
            self.zoom_world_map(1.16 ** event.y, anchor if chart is None or chart.collidepoint(anchor) else chart.center)

    def handle_deck_event(self, event):
        if event.type == pygame.KEYDOWN:
            self.handle_keydown(event)
        elif event.type == pygame.KEYUP:
            if event.key in (pygame.K_a, pygame.K_d):
                self.set_cannon_held(-1 if event.key == pygame.K_a else 1, False)
            elif event.key in (pygame.K_w, pygame.K_s):
                self.chaser_held["bow" if event.key == pygame.K_w else "stern"] = False
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 2, 3):
            if event.button == 1 and getattr(event, "mod", pygame.key.get_mods()) & pygame.KMOD_SHIFT and not self.click_lands_on_hud(event.pos):
                self.point_escorts_at(event.pos)
            elif event.button != 1 or not self.handle_deck_click(event.pos):
                self.camera_dragging = True
                self.camera_drag_last = event.pos
        elif event.type == pygame.MOUSEBUTTONUP and event.button in (1, 2, 3):
            self.camera_dragging = False
        elif event.type == pygame.MOUSEMOTION and self.camera_dragging:
            self.clear_autopilot_click_if_dragged(event.pos)
            self.camera_x -= (event.pos[0] - self.camera_drag_last[0]) / self.camera_zoom
            self.camera_y -= (event.pos[1] - self.camera_drag_last[1]) / self.camera_zoom
            self.camera_follow = False
            self.camera_drag_last = event.pos
        elif event.type == pygame.MOUSEWHEEL:
            position = self.wheel_position(event)
            if self.message_log_rect().collidepoint(position):
                self.scroll_message_log(event.y * 3)
            else:
                self.zoom(1.12 ** event.y, position)

    def handle_deck_click(self, position):
        """Act on a click at sea. False if it should start dragging the view instead."""
        if self.handle_simulation_speed_click(position) or self.handle_selected_ship_panel_click(position) or self.handle_notice_click(position):
            return True
        vessel = self.selectable_vessel_at_screen(position)
        self.selected_vessel = vessel
        if vessel is not None:
            self.camera_dragging = False
            if self.register_autopilot_double_click(position, "ship", id(vessel)):
                if vessel is not self and self.ship_is_disabled(vessel) and self.vessel_is_friendly_to_player(vessel):
                    self.start_repair_autopilot(vessel)
                elif self.is_boardable_hostile_ship(vessel):
                    self.start_boarding_autopilot(vessel)
            return True
        if self.register_autopilot_double_click(position, "sailing"):
            port = self.simulation_port_at_screen(position)
            if self.ship_is_disabled(self):
                self.toast_message("She will not answer the helm. She is disabled.", 3.2)
            elif port is not None:
                self.start_port_autopilot(port)
            else:
                self.start_point_autopilot(*self.screen_to_world(*position))
            return True
        return False
