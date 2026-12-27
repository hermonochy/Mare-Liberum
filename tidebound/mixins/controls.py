from ..common import *


class ControlsMixin:
    def simulation_speed_buttons(self):
        panel = pygame.Rect(18, 50, 480, 300)
        multipliers = (1, 2, 4, 8, 16)
        button_width = 57
        button_gap = 8
        top = panel.y + 267
        return [
            (multiplier, pygame.Rect(panel.x + 16 + index * (button_width + button_gap), top, button_width, 25))
            for index, multiplier in enumerate(multipliers)
        ]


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
        if getattr(vessel, "player_provoked", False) or getattr(vessel, "hostile_to_player", False):
            return False
        attitude = str(getattr(vessel, "player_attitude", "neutral")).lower()
        if attitude not in {"friendly", "neutral", "hostile"} and hasattr(self, "npc_relation_label"):
            attitude = str(self.npc_relation_label(vessel)).lower()
        return attitude != "hostile"

    def selected_friendly_fire_target(self):
        vessel = self.selected_vessel_is_available()
        if vessel is None or vessel is self:
            return None
        return vessel if self.vessel_is_non_hostile_to_player(vessel) else None

    def set_simulation_speed(self, multiplier):
        if multiplier not in (1, 2, 4, 8, 16):
            return
        self.requested_simulation_speed = float(multiplier)
        if self.auto_slowdown_under_attack and (self.combat_speed_override_timer > 0.0 or self.player_under_attack()):
            self.simulation_speed = 1.0
            self.toast_message(f"Combat is slowing the simulation. {multiplier}× will resume when the danger passes.", 3.0)
        else:
            self.simulation_speed = float(multiplier)
            self.toast_message(f"Simulation speed: {multiplier}×", 2.2)

    def set_simulation_speed_from_key(self, key):
        increase_keys = (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS)
        decrease_keys = (pygame.K_MINUS, pygame.K_KP_MINUS)
        speeds = (1, 2, 4, 8, 16)
        current = int(getattr(self, "requested_simulation_speed", 1.0))
        if key in increase_keys:
            index = speeds.index(current) if current in speeds else 0
            self.set_simulation_speed(speeds[min(len(speeds) - 1, index + 1)])
            return True
        if key in decrease_keys:
            index = speeds.index(current) if current in speeds else 0
            self.set_simulation_speed(speeds[max(0, index - 1)])
            return True
        return False

    def handle_simulation_speed_click(self, position):
        blocked = (
            self.menu_mode or self.save_dialog_open or getattr(self, "port_menu_open", False)
            or self.world_map_open or self.conversation or self.journal_open or self.treasure_chart_open
            or self.shipyard_open or self.job_board_open or getattr(self, "market_open", False)
            or getattr(self, "commander_ledger_open", False) or getattr(self, "diplomacy_open", False)
            or getattr(self, "day_job_result_open", False)
            or self.player_sinking_active or self.player_lost
        )
        if blocked:
            return False
        for multiplier, rect in self.simulation_speed_buttons():
            if rect.collidepoint(position):
                self.set_simulation_speed(multiplier)
                return True
        return False
    def handle_keydown(self, event):
        key = event.key
        if key not in (pygame.K_w, pygame.K_s, pygame.K_a, pygame.K_d,
                       pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT):
            self.chaser_held["bow"] = False
            self.chaser_held["stern"] = False
        if self.autopilot_active() and key in (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT):
            self.cancel_port_autopilot()
        if getattr(self, "mission_result_open", False) and self.conversation is None:
            if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_ESCAPE):
                self.mission_result_open = False
            return
        if getattr(self, "day_job_result_open", False) and self.conversation is None:
            if key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE, pygame.K_ESCAPE):
                self.day_job_result_open = False
            return
        if self.menu_mode or self.save_dialog_open:
            self.handle_menu_key(key)
            return
        # Once the flagship is sinking, the player cannot steer, fire or create
        # a new save; only the brief sinking animation and game-over screen remain.
        if getattr(self, "player_sinking_active", False) or getattr(self, "player_lost", False):
            return
        if key == pygame.K_p and not getattr(self, "ship_rename_mode", False) and not getattr(self, "port_menu_open", False) and not self.conversation and not getattr(self, "diplomacy_open", False):
            self.cannon_held[-1] = False
            self.cannon_held[1] = False
            self.chaser_held["bow"] = False
            self.chaser_held["stern"] = False
            self.menu_mode = "pause"
            self.menu_selection = 0
            self.menu_scroll = 0
            return
        if not getattr(self, "ship_rename_mode", False) and self.set_simulation_speed_from_key(key):
            return
        if getattr(self, "port_menu_open", False):
            self.handle_port_menu_key(key)
            return
        if self.conversation:
            if key == pygame.K_ESCAPE:
                self.conversation.finish()
            else:
                self.conversation.handle_key(key)
            return
        if self.docked_port and key == pygame.K_e:
            self.open_port_menu("overview")
            return
        if getattr(self, "market_open", False):
            self.handle_trade_market_key(key)
            return
        if getattr(self, "diplomacy_open", False):
            self.handle_diplomacy_key(key)
            return
        if self.job_board_open:
            offers = self.day_job_offers.get(self.docked_port, [])
            if key in (pygame.K_ESCAPE, pygame.K_q):
                self.close_day_job_board()
            elif key in (pygame.K_UP, pygame.K_w):
                self.job_board_selected_index = (self.job_board_selected_index - 1) % max(1, len(offers))
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.job_board_selected_index = (self.job_board_selected_index + 1) % max(1, len(offers))
            elif key in (pygame.K_SPACE, pygame.K_e):
                self.toggle_day_job_selection(self.job_board_selected_index)
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.accept_selected_day_jobs()
            return
        if getattr(self, "commander_ledger_open", False):
            if key in (pygame.K_n, pygame.K_ESCAPE):
                self.commander_ledger_open = False
            elif key in (pygame.K_UP, pygame.K_w):
                self.commander_ledger_scroll = max(0, self.commander_ledger_scroll - 1)
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.commander_ledger_scroll += 1
            return
        if self.world_map_open:
            if key in (pygame.K_m, pygame.K_ESCAPE):
                self.world_map_open = False
                self.world_map_dragging = False
                self.world_map_sort_menu_open = False
            elif key in (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS):
                self.zoom_world_map(1.18)
            elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                self.zoom_world_map(1 / 1.18)
            elif key == pygame.K_HOME:
                self.reset_world_map_view()
            return
        if self.shipyard_open:
            if self.ship_rename_mode:
                if key == pygame.K_ESCAPE:
                    self.ship_rename_mode = False
                    pygame.key.stop_text_input()
                elif key == pygame.K_BACKSPACE:
                    self.ship_name_input = self.ship_name_input[:-1]
                elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    clean_name = self.ship_name_input.strip()[:24]
                    if clean_name:
                        self.player_ship_name = clean_name
                        self.add_journal(f"Renamed your flagship to {clean_name}.")
                        self.toast_message(f"Your ship shall be known as {clean_name}.", 3.0)
                    self.ship_rename_mode = False
                    pygame.key.stop_text_input()
                return
            if key in (pygame.K_ESCAPE, pygame.K_b):
                self.shipyard_open = False
                return
            if key in (pygame.K_LEFT, pygame.K_a, pygame.K_TAB):
                self.shipyard_tab = (self.shipyard_tab - 1) % len(self.shipyard_tabs)
                self.shipyard_selection = 0
            elif key in (pygame.K_RIGHT, pygame.K_d):
                self.shipyard_tab = (self.shipyard_tab + 1) % len(self.shipyard_tabs)
                self.shipyard_selection = 0
            elif key in (pygame.K_UP, pygame.K_w):
                items = self.shipyard_items()
                if items:
                    self.shipyard_selection = (self.shipyard_selection - 1) % len(items)
            elif key in (pygame.K_DOWN, pygame.K_s):
                items = self.shipyard_items()
                if items:
                    self.shipyard_selection = (self.shipyard_selection + 1) % len(items)
            elif key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_e):
                self.execute_shipyard_selection()
            return
        if self.journal_open:
            if key in (pygame.K_ESCAPE, pygame.K_j):
                self.journal_open = False
            return
        if self.treasure_chart_open:
            if key in (pygame.K_ESCAPE, pygame.K_t):
                self.treasure_chart_open = False
            elif key in (pygame.K_UP, pygame.K_w):
                self.move_treasure_chart_selection(-1)
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.move_treasure_chart_selection(1)
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.plot_selected_treasure_course()
            elif key == pygame.K_c:
                self.clear_treasure_course()
            return
        tutorial = self.active_mission()
        if tutorial is not None and tutorial.category == "intro" and not self.docked_port:
            if tutorial.title == "The Canvas" and key in (pygame.K_UP, pygame.K_DOWN):
                self.set_world_flag("tutorial_sails_practised", True)
            elif tutorial.title == "A Gunner's Lesson" and key in (pygame.K_a, pygame.K_d, pygame.K_w, pygame.K_s):
                self.set_world_flag("tutorial_combat_practised", True)
        if key in (pygame.K_ESCAPE, pygame.K_F9):
            self.cannon_held[-1] = False
            self.cannon_held[1] = False
            self.chaser_held["bow"] = False
            self.chaser_held["stern"] = False
            self.menu_mode = "pause"
            self.menu_selection = 0
            self.menu_scroll = 0
        elif key == pygame.K_F5:
            self.begin_save_dialog(return_to_pause=False)
        elif key == pygame.K_F1:
            self.set_show_help(not self.show_help)
        elif key == pygame.K_m:
            self.world_map_open = True
        elif key == pygame.K_j:
            self.journal_open = True
        elif key == pygame.K_n:
            self.commander_ledger_open = True
            self.commander_ledger_scroll = 0
        elif key == pygame.K_i:
            self.open_diplomacy_ledger()
        elif key == pygame.K_y:
            self.open_trade_market()
        elif key == pygame.K_t:
            self.treasure_chart_open = True
        elif key == pygame.K_r:
            if not self.try_interact_day_job():
                if not self.interact_shipwreck():
                    self.interact_treasure()
        elif key in (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS):
            self.zoom(1.12)
        elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
            self.zoom(1 / 1.12)
        elif key == pygame.K_c:
            self.recenter_camera()
        elif key == pygame.K_o:
            if self.ship_is_disabled(self):
                return
            stats = self.player_ship_stats()
            if self.docked_port:
                self.toast_message("The oarsmen are ashore while the ship is moored.", 2.8)
            elif stats.get("oar_power", 0.0) <= 0 or stats.get("rowers", 0) < 8:
                self.toast_message("This vessel is built for sail, not oars.", 3.0)
            else:
                self.oars_deployed = not self.oars_deployed
                tutorial = self.active_mission()
                if tutorial is not None and tutorial.title == "The Oars" and tutorial.category == "intro":
                    self.set_world_flag("tutorial_oars_practised", True)
                if self.oars_deployed:
                    rowers = stats["rowers"]
                    self.toast_message(f"OARS OUT! {rowers} oarsmen take their benches. Pull against the wind!", 3.6)
                else:
                    self.toast_message("Oars shipped. Let the canvas carry you.", 2.8)
        elif key == pygame.K_q:
            if self.docked_port:
                self.open_port_talk()
        elif key == pygame.K_b:
            if self.docked_port:
                self.open_shipyard()
            else:
                self.toast_message("The shipyard is in port, captain. Make fast alongside first.", 3.0)
        elif key == pygame.K_l:
            if self.docked_port:
                self.undock()
            elif self.near_port:
                speed = math.hypot(self.ship_vx, self.ship_vy)
                if speed > 62:
                    self.toast_message("Too much way on! Reef the sails and come alongside slowly.", 3.0)
                else:
                    self.dock(self.near_port)
        elif key == pygame.K_w:
            self.chaser_held["bow"] = True
            self.fire_chaser_battery("bow")
        elif key == pygame.K_s:
            self.chaser_held["stern"] = True
            self.fire_chaser_battery("stern")
        elif key == pygame.K_a:
            self.set_cannon_held(-1, True)
        elif key == pygame.K_d:
            self.set_cannon_held(1, True)
        elif key == pygame.K_f:
            self.set_selected_or_fleet_order("fight")
        elif key == pygame.K_h:
            self.set_selected_or_fleet_order("hold_fire")
        elif key == pygame.K_g:
            self.set_selected_or_fleet_order("gather")
        elif key == pygame.K_v:
            self.set_selected_or_fleet_order("follow")

    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.running = False
            return
        if not getattr(self, "_world_state_ready", False):
            if event.type == pygame.KEYDOWN and getattr(self, "menu_mode", None):
                self.handle_menu_key(event.key)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and (getattr(self, "menu_mode", None) or getattr(self, "save_dialog_open", False)):
                self.handle_menu_click(event.pos)
            elif event.type == getattr(pygame, "VIDEORESIZE", -1):
                current_surface = pygame.display.get_surface()
                if current_surface is not None:
                    self.screen = current_surface
            return
        if getattr(self, "boarding_open", False):
            if event.type == pygame.KEYDOWN:
                self.handle_boarding_key(event.key)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.handle_boarding_click(event.pos)
            elif event.type == pygame.MOUSEWHEEL:
                self.handle_boarding_wheel(event.y)
            return
        if getattr(self, "mission_result_open", False) and self.conversation is None:
            if event.type == pygame.KEYDOWN:
                self.handle_keydown(event)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.mission_result_open = False
            return
        if getattr(self, "day_job_result_open", False) and self.conversation is None:
            if event.type == pygame.KEYDOWN:
                self.handle_keydown(event)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.day_job_result_open = False
            return
        if self.treasure_chart_open:
            if event.type == pygame.KEYDOWN:
                self.handle_keydown(event)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.handle_treasure_chart_click(event.pos)
            elif event.type == pygame.MOUSEWHEEL:
                self.move_treasure_chart_selection(-event.y)
            return
        if self.conversation and event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            owner = getattr(self, "_dialogue_click_owner", None)
            if owner == (self.conversation, self.conversation.current):
                for rect, index in getattr(self, "_dialogue_click_targets", []):
                    if rect.collidepoint(event.pos):
                        if index is None:
                            self.conversation.advance()
                        else:
                            self.conversation.selected = index
                            self.conversation.choose()
                        break
            return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.handle_simulation_speed_click(event.pos):
            return
        if getattr(self, "port_menu_open", False):
            if event.type == pygame.TEXTINPUT and self.ship_rename_mode:
                allowed = "".join(character for character in event.text if character.isprintable())
                self.ship_name_input = (self.ship_name_input + allowed)[:24]
            elif event.type == pygame.KEYDOWN:
                self.handle_keydown(event)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.handle_port_menu_click(event.pos, getattr(event, "mod", pygame.key.get_mods()))
            elif event.type == pygame.MOUSEMOTION and getattr(self, "port_menu_drag_source_record", None) is not None:
                self.port_menu_handle_drag_motion(event.pos, getattr(event, "buttons", (0, 0, 0)))
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                self.port_menu_finish_drag(event.pos)
            elif event.type == pygame.MOUSEWHEEL:
                if self.conversation:
                    self.conversation.scroll_by(-event.y * 3)
                else:
                    self.handle_port_menu_scroll(-event.y, pygame.mouse.get_pos())
            return
        if self.world_map_open:
            if event.type == pygame.KEYDOWN:
                self.handle_keydown(event)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 2, 3):
                self.handle_world_map_click(event.pos, button=event.button)
            elif event.type == pygame.MOUSEBUTTONUP and event.button in (1, 2, 3):
                self.world_map_dragging = False
            elif event.type == pygame.MOUSEMOTION and self.world_map_dragging:
                self.clear_autopilot_click_if_dragged(event.pos)
                dx = event.pos[0] - self.world_map_drag_last[0]
                dy = event.pos[1] - self.world_map_drag_last[1]
                self.pan_world_map(dx, dy)
                self.world_map_drag_last = event.pos
            elif event.type == pygame.MOUSEWHEEL:
                anchor = getattr(event, "mouse_pos", None)
                if anchor is None and hasattr(event, "mouse_x") and hasattr(event, "mouse_y"):
                    anchor = (event.mouse_x, event.mouse_y)
                if anchor is None:
                    anchor = pygame.mouse.get_pos()
                chart = getattr(self, "world_map_chart_rect", None)
                if chart is not None and not chart.collidepoint(anchor):
                    anchor = chart.center
                self.zoom_world_map(1.16 ** event.y, anchor)
            return
        if event.type == pygame.MOUSEWHEEL and self.conversation:
            self.conversation.scroll_by(-event.y * 3)
            return
        if event.type == pygame.TEXTINPUT and self.save_dialog_open:
            allowed = "".join(character for character in event.text if character.isprintable() and character not in "/\\:")
            self.save_name_input = (self.save_name_input + allowed)[:36]
        elif event.type == pygame.TEXTINPUT and self.shipyard_open and self.ship_rename_mode:
            allowed = "".join(character for character in event.text if character.isprintable())
            self.ship_name_input = (self.ship_name_input + allowed)[:24]
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and (self.menu_mode or self.save_dialog_open):
            self.handle_menu_click(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.market_open:
            self.handle_trade_market_click(event.pos)
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_PAGEUP:
                self.scroll_message_log(5)
            elif event.key == pygame.K_PAGEDOWN:
                self.scroll_message_log(-5)
            else:
                self.handle_keydown(event)
        elif event.type == pygame.KEYUP:
            if event.key == pygame.K_a:
                self.set_cannon_held(-1, False)
            elif event.key == pygame.K_d:
                self.set_cannon_held(1, False)
            elif event.key == pygame.K_w:
                self.chaser_held["bow"] = False
            elif event.key == pygame.K_s:
                self.chaser_held["stern"] = False
        elif event.type == pygame.MOUSEBUTTONDOWN and self.job_board_open and event.button == 1:
            self.handle_day_job_board_click(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 2, 3):
            if not self.menu_mode and not self.save_dialog_open and not self.conversation and not self.journal_open and not self.treasure_chart_open and not self.shipyard_open and not self.job_board_open and not self.world_map_open and not self.market_open:
                if event.button == 1:
                    if self.handle_selected_ship_panel_click(event.pos):
                        return
                    selected_target = self.selectable_vessel_at_screen(event.pos)
                    if selected_target is not None:
                        self.selected_vessel = selected_target
                        self.camera_dragging = False
                        if self.register_autopilot_double_click(event.pos, "ship", id(selected_target)):
                            if selected_target is not self and self.ship_is_disabled(selected_target) and self.vessel_is_friendly_to_player(selected_target):
                                self.start_repair_autopilot(selected_target)
                            elif self.is_boardable_hostile_ship(selected_target):
                                self.start_boarding_autopilot(selected_target)
                        return
                    self.selected_vessel = None
                    if self.register_autopilot_double_click(event.pos, "sailing"):
                        if self.ship_is_disabled(self):
                            self.toast_message("Your flagship is disabled and cannot take the helm.", 3.2)
                            return
                        port = self.simulation_port_at_screen(event.pos)
                        if port is not None:
                            self.start_port_autopilot(port)
                        else:
                            self.start_point_autopilot(*self.screen_to_world(*event.pos))
                        return
                self.camera_dragging = True
                self.camera_drag_last = event.pos
        elif event.type == pygame.MOUSEBUTTONUP and event.button in (1, 2, 3):
            self.camera_dragging = False
        elif event.type == pygame.MOUSEMOTION and self.camera_dragging:
            if not self.menu_mode and not self.save_dialog_open and not self.conversation and not self.journal_open and not self.treasure_chart_open and not self.shipyard_open and not self.job_board_open and not self.world_map_open and not self.market_open:
                self.clear_autopilot_click_if_dragged(event.pos)
                dx = event.pos[0] - self.camera_drag_last[0]
                dy = event.pos[1] - self.camera_drag_last[1]
                self.camera_x -= dx / self.camera_zoom
                self.camera_y -= dy / self.camera_zoom
                self.camera_follow = False
                self.camera_drag_last = event.pos
        elif event.type == pygame.MOUSEWHEEL and not self.menu_mode and not self.save_dialog_open and not self.conversation and not self.journal_open and not self.treasure_chart_open and not self.shipyard_open and not self.job_board_open and not self.world_map_open and not self.market_open:
            if self.message_log_rect().collidepoint(pygame.mouse.get_pos()):
                self.scroll_message_log(-event.y * 3)
                return
            anchor = getattr(event, "mouse_pos", None)
            if anchor is None and hasattr(event, "mouse_x") and hasattr(event, "mouse_y"):
                anchor = (event.mouse_x, event.mouse_y)
            if anchor is None:
                anchor = pygame.mouse.get_pos()
            self.zoom(1.12 ** event.y, anchor)
        elif event.type == pygame.QUIT:
            self.running = False
