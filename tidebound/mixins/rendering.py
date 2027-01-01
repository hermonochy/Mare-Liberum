from ..common import *

STILL_PAGE_REFRESH_SECONDS = 0.12


class RenderingMixin:
    def draw_if_needed(self, had_input, seconds):
        """Menus and pages only change when something is pressed, so most of their frames can be skipped."""
        self._seconds_since_draw += seconds
        if had_input or not self.view_is_still() or self._seconds_since_draw >= STILL_PAGE_REFRESH_SECONDS:
            self._seconds_since_draw = 0.0
            self.draw()

    def draw(self):
        if self._world_state_ready and self.menu_mode != "main":
            self.draw_voyage()
        else:
            self.draw_menu()
        pygame.display.flip()

    def view_is_still(self):
        """Whether a page covers the sea and the scene behind it has finished being painted."""
        if not self._world_state_ready or self.menu_mode == "main":
            return True
        return not self.on_deck() and self.menu_mode != "game_over" and self.scene.terrain.settled

    def draw_voyage(self):
        self.draw_sea()
        if self.menu_mode or self.save_dialog_open:
            self.draw_menu()
        elif self.boarding_open and self.conversation is None:
            self.draw_boarding_screen()
        elif self.mission_result_open and self.conversation is None:
            self.draw_mission_result_dialog()
        elif self.day_job_result_open and self.conversation is None:
            self.draw_day_job_result_dialog()
        elif self.conversation:
            self.draw_conversation()
        elif self.port_menu_open:
            self.draw_port_menu()
            self.draw_toast()
        elif not self.draw_open_page():
            self.draw_hud()
            if self.show_help:
                self.draw_help()
            self.draw_message_log()
        if self.prompt and not self.menu_mode:
            self.draw_prompt_window()

    def draw_sea(self):
        """The living sea on deck, or one still picture of it behind a page."""
        scene = self.scene
        if not self.view_is_still():
            scene.backdrop = None
            self.draw_world()
            return
        key = (self.screen.get_size(), self.docked_port, self.camera_zoom)
        if scene.backdrop is None or scene.backdrop_key != key:
            self.draw_world()
            scene.backdrop, scene.backdrop_key = self.screen.copy(), key
        self.screen.blit(scene.backdrop, (0, 0))

    def draw_open_page(self):
        """Draw whichever full-screen page is open. False if the captain is on deck."""
        pages = (
            (self.journal_open, self.draw_journal),
            (self.commander_ledger_open, self.draw_commander_ledger),
            (self.diplomacy_open, self.draw_diplomacy_ledger),
            (self.treasure_chart_open, self.draw_treasure_chart),
            (self.world_map_open, self.draw_world_map),
        )
        for is_open, draw_page in reversed(pages):
            if is_open:
                draw_page()
                self.draw_toast()
                return True
        return False
