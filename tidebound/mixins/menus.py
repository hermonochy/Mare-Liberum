import json

from ..common import *
from .. import world_data

MENU_ROW_HEIGHT = 50
MENU_ROW_STEP = 58
MENU_HEADER = 134
MENU_FOOTER = 62
SETTING_STEP = 0.05

GUIDE_PAGES = (
    ("Getting under way", (
        "Up sets more sail and Down reefs it. Left and Right steer. O runs out the oars when the wind is unkind. A ship carries her way, so take in sail before you make a harbour. Hold Down after the sails are in and she will back them, and stop.",
        "L takes the nearest berth, or casts off if you are lying at one. The prompt tells you when you are close enough. E opens the harbour's services while you are berthed.",
        "Double-click open water, here or on the chart, and the first mate will take her there; double-click a port and he will bring her into its harbour. He steers around islands and reefs. Touch an arrow key and the helm is yours again.",
        "The wheel zooms, dragging looks about, and C brings the view back to your ship. + and - hurry the voyage along. F1 lists the keys.",
    )),
    ("People and the story", (
        "Anybody who wants a captain will come and find you when you dock, one at a time. If several are waiting, put to sea and come in again, and the next of them will speak up.",
        "You can have several voyages in hand, as long as you take them on one landing at a time. Tab, or a click on its slip, chooses which one the compass points to.",
        "J opens your logbook. Voyage is what has happened and what you are doing now. Loose threads is where the story can be picked up next, and where to go for it. People is what you know about everyone you have met.",
        "When you have nothing in hand, the slip at the bottom right tells you which harbour the story is waiting in, and the chart marks it.",
        "In a conversation, Up and Down choose and Enter answers. Escape skips ahead to the next thing you have to decide, and walks away from an offer you have not accepted.",
        "Failing or abandoning a voyage never closes the main story. Go back to where it began and take it up again. To give one up, press X in the logbook.",
    )),
    ("Guns and company", (
        "Hold A to fire the port guns and D for starboard. If you carry chasers, W fires the bow gun and S the stern. Keep the enemy abeam and give each gun time to be loaded.",
        "Long Nines reach furthest, Demi-cannons hit hardest, Carronades are murderous close to, and Swivel Guns reload fastest.",
        f"The {FACTION_SETTINGS['PIRATE_FACTION']} fight for one another: strike one and her consorts will turn on you. A stray ball can make an enemy of a friend, so look before you fire.",
        "Watch the hull gauge. A crippled ship can be boarded with a double-click, or sunk, or left to her luck. So can you. A ship with a gold piece over her has a price on her head.",
    )),
    ("Hailing and orders", (
        "Click a ship to see who she is, and press R to hail her. A friend will come and help you if you are crippled, and others may want paying. They have news, and some of them will trade over the rail if you care to haggle.",
        "An enemy may take a bribe, if it is big enough, or think twice if your guns are. Some have been paid by somebody else already.",
        "Your own escorts answer F to fight, H to hold fire, G to gather and V to follow. X scatters them, and Z sends them running.",
        "Hold Shift and click to send them somewhere: a harbour, a stretch of water, a friend to keep company with or to mend, or an enemy to go after. With one of them selected, only she will go.",
        "R with an escort selected opens her orders. She can wait for you in a harbour, or keep another ship company.",
    )),
    ("The ship's boat", (
        "Any outfitter will sell you a boat, and she rides on the deck of the ship you bought her for. B lowers her once you have taken in sail. B again, close to your ship, and she is hoisted back in.",
        "A boat goes over reefs unharmed, and up the beach of any island, so long as you keep clear of the quays. Row in close and press L to go ashore. In a boat without a sail, Up and Down set how hard the crew pull.",
        "If your ship goes down with a boat on her deck, you leave in it with your gold and as many hands as will fit. Nothing else comes with you.",
        "Bring the boat alongside one of your escorts and press B, and she is your flagship. Without an escort, make for a harbour and begin again.",
    )),
    ("Charts and discoveries", (
        "M opens the full chart. The wheel zooms, dragging moves it, Home resets it. Gold marks where your voyage or the story wants you.",
        "White water breaking over red coral is a reef. Give it room: it will open a hull faster than any gun.",
        "Lie close to a wreck and press R to look it over. What floats is safe to take. What does not is worth more, and may cost you.",
        "Bottles hold treasure charts. T reads them, and R digs once you are at the right beach.",
    )),
    ("Harbours, trade and the log", (
        "In harbour, B opens the shipyard and Y the market. Any number of day jobs can be carried at once, and some of them are convoys or races.",
        "Prices move with what a harbour lacks. Your hold has a fixed size, which a cargo refit improves.",
        "I shows how you stand with each faction, and N follows the captains whose names are known.",
        "F5 saves the voyage at your last berth, even from the open sea. Every captain has an autosave of their own, made each time you dock. P or Escape opens the pause menu.",
    )),
)


class MenusMixin:
    """The title screen, pause menu, settings and guide."""

    def open_world_selection(self, action="new"):
        self.world_selection_worlds = world_data.discover_worlds()
        self.world_selection_action = action
        self.pending_load_world_record = None
        self.show_menu("world_select")

    def begin_in_world(self, world_id):
        record = next((record for record in world_data.discover_worlds() if record["id"] == world_id), None)
        if record is None:
            self.menu_error = f"There is no world in a folder called {world_id}."
            return
        self.world_selection_action = "new"
        self.select_world_for_menu(record)

    def select_world_for_menu(self, record):
        if self.world_selection_action == "load":
            self.load_return_selection = self.menu_selection
            self.open_load_menu("world_select", world_record=record)
            return
        if record["id"] != world_data.ACTIVE_WORLD_ID:
            world_data.activate_world(record["id"])
        self.world_id = record["id"]
        self.world_name = record["name"]
        if self._initialise_selected_world():
            self.start_new_voyage()

    def open_load_menu(self, return_mode="main", world_record=None):
        self.cannon_held = {-1: False, 1: False}
        self.load_return_mode = return_mode
        self.pending_load_world_record = world_record
        self.load_menu_saves = [(path, self.describe_save(path)) for path in self.load_menu_save_files()]
        self.show_menu("load")

    @staticmethod
    def describe_save(path):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            port = data.get("last_berth", {}).get("port", "an unknown harbour")
            return f"{path.stem}   ·   {port}   ·   {format_gold(data.get('captain', {}).get('gold', 0))} gold"
        except (OSError, ValueError, AttributeError):
            return f"{path.stem}   ·   unreadable"

    def open_settings(self, return_mode="main"):
        self.settings_return_mode = return_mode
        self.show_menu("settings")

    def open_guide(self, return_mode="main"):
        self.guide_return_mode = return_mode
        self.guide_page_index = 0
        self.show_menu("guide")

    def show_menu(self, mode, selection=0):
        self.menu_mode = mode
        self.menu_selection = selection
        self.menu_scroll = 0

    def quit_game(self):
        self.running = False

    def menu_entries(self):
        """The open menu as (label, action) pairs."""
        mode = self.menu_mode
        if mode == "main":
            return [
                ("New voyage", lambda: self.open_world_selection("new")),
                ("Load voyage", lambda: self.open_world_selection("load")),
                ("Captain's guide", lambda: self.open_guide("main")),
                ("Settings", lambda: self.open_settings("main")),
                ("Quit", self.quit_game),
            ]
        if mode == "pause":
            return [
                ("Resume sailing", self.leave_menu),
                ("Save voyage", lambda: self.begin_save_dialog(return_to_pause=True)),
                ("Load voyage", lambda: self.open_load_menu("pause")),
                ("Captain's guide", lambda: self.open_guide("pause")),
                ("Settings", lambda: self.open_settings("pause")),
                ("Main menu", lambda: self.show_menu("main")),
                ("Quit", self.quit_game),
            ]
        if mode == "game_over":
            return [
                ("Return to the last save", self.load_last_save),
                ("Choose a save", lambda: self.open_load_menu("game_over")),
                ("Main menu", lambda: self.show_menu("main")),
                ("Quit", self.quit_game),
            ]
        if mode == "world_select":
            return [(record["name"], lambda record=record: self.select_world_for_menu(record)) for record in self.world_selection_worlds]
        if mode == "load":
            return [(label, self.load_selected_save) for _, label in self.load_menu_saves]
        if mode == "settings":
            return [(label, lambda adjust=adjust: adjust(None)) for label, adjust in self.settings_entries()]
        return []

    def settings_entries(self):
        """Settings as (label, adjust) pairs. adjust takes -1, +1, or None to toggle or press."""
        def volume(name):
            return lambda direction: self.adjust_audio_volume(name, SETTING_STEP * (direction or 1))

        def toggle(name, apply=None):
            def adjust(direction):
                value = not getattr(self, name) if direction is None else direction > 0
                if apply:
                    apply(value)
                else:
                    setattr(self, name, value)
                    self.save_user_settings()
            return adjust

        def state(name):
            return "on" if getattr(self, name) else "off"
        return [
            (f"Text size: {round(self.text_scale * 100)}%", lambda direction: self.adjust_text_scale(SETTING_STEP * (direction or 1))),
            (f"Sound effects: {round(self.effects_volume * 100)}%", volume("effects")),
            (f"Wind and waves: {round(self.ambience_volume * 100)}%", volume("ambience")),
            (f"Day and night: {state('daylight_cycle')}", toggle("daylight_cycle")),
            (f"Slow down when attacked: {state('auto_slowdown_under_attack')}", toggle("auto_slowdown_under_attack", self.set_auto_combat_slowdown)),
            ("Restore defaults", lambda direction: self.reset_user_settings() if direction is None else None),
            ("Back", lambda direction: self.leave_menu() if direction is None else None),
        ]

    def set_auto_combat_slowdown(self, enabled):
        self.auto_slowdown_under_attack = bool(enabled)
        if self._world_state_ready:
            if enabled and self.player_under_attack():
                self.combat_speed_override_timer = 3.0
                self.simulation_speed = 1.0
            elif not enabled:
                self.combat_speed_override_timer = 0.0
                self.simulation_speed = float(self.requested_simulation_speed)
        self.save_user_settings()

    def leave_menu(self):
        """Go back one step from the open menu."""
        mode = self.menu_mode
        if mode == "pause":
            self.menu_mode = None
        elif mode == "world_select":
            self.show_menu("main")
        elif mode == "load":
            self.pending_load_world_record = None
            self.show_menu(self.load_return_mode, self.load_return_selection if self.load_return_mode == "world_select" else 0)
        elif mode == "settings":
            self.show_menu(self.settings_return_mode, 3 if self.settings_return_mode == "main" else 4)
        elif mode == "guide":
            self.show_menu(self.guide_return_mode, 2 if self.guide_return_mode == "main" else 3)

    def handle_menu_key(self, key):
        confirm = key in (pygame.K_RETURN, pygame.K_KP_ENTER)
        if self.save_dialog_open:
            if key == pygame.K_ESCAPE:
                self.cancel_save_dialog()
            elif key == pygame.K_BACKSPACE:
                self.save_name_input = self.save_name_input[:-1]
            elif confirm:
                self.finish_save_dialog()
            return
        step = (key in (pygame.K_DOWN, pygame.K_s)) - (key in (pygame.K_UP, pygame.K_w))
        turn = (key in (pygame.K_RIGHT, pygame.K_d)) - (key in (pygame.K_LEFT, pygame.K_a))
        if key == pygame.K_ESCAPE or (self.menu_mode == "pause" and key in (pygame.K_F9, pygame.K_p)):
            self.leave_menu()
        elif self.menu_mode == "guide":
            if turn:
                self.guide_page_index = (self.guide_page_index + turn) % len(GUIDE_PAGES)
            elif confirm:
                self.leave_menu()
        elif self.menu_mode == "settings" and turn:
            self.settings_entries()[self.menu_selection][1](turn)
        else:
            self.navigate_menu(step, confirm or key == pygame.K_SPACE)

    def navigate_menu(self, step, confirm):
        entries = self.menu_entries()
        if not entries:
            if confirm:
                self.leave_menu()
            return
        if step:
            self.menu_selection = (self.menu_selection + step) % len(entries)
            visible = len(self.menu_option_rects(len(entries))[0])
            self.menu_scroll = max(self.menu_selection - visible + 1, min(self.menu_scroll, self.menu_selection))
        elif confirm:
            entries[self.menu_selection][1]()

    def handle_menu_click(self, position):
        if self.save_dialog_open:
            return False
        if self.menu_mode == "guide":
            self.handle_menu_key(pygame.K_RIGHT if position[0] > self.screen.get_width() / 2 else pygame.K_LEFT)
            return True
        entries = self.menu_entries()
        rects, start = self.menu_option_rects(len(entries))
        for index, rect in enumerate(rects, start):
            if rect.collidepoint(position):
                self.menu_selection = index
                if self.menu_mode == "settings" and index < 3:
                    self.settings_entries()[index][1](-1 if position[0] < rect.centerx else 1)
                else:
                    entries[index][1]()
                break
        return True

    def menu_panel_rect(self, option_count):
        width, height = self.screen.get_size()
        panel = pygame.Rect(0, 0, min(720, width - 50), min(MENU_HEADER + MENU_FOOTER + max(2, option_count) * MENU_ROW_STEP, height - 40))
        panel.center = (width // 2, height // 2)
        return panel

    def menu_option_rects(self, option_count):
        """Rects for the options on screen, and the index of the first."""
        width, height = self.screen.get_size()
        if self.menu_mode == "main":
            column = min(330, width - 60)
            left = round(width * 0.655) - column // 2
            return [pygame.Rect(left, round(height * 0.44) + row * MENU_ROW_STEP, column, MENU_ROW_HEIGHT) for row in range(option_count)], 0
        panel = self.menu_panel_rect(option_count)
        visible = max(1, min(option_count, (panel.height - MENU_HEADER - MENU_FOOTER) // MENU_ROW_STEP))
        start = max(0, min(self.menu_scroll, option_count - visible))
        return [
            pygame.Rect(panel.x + 64, panel.y + MENU_HEADER + row * MENU_ROW_STEP, panel.width - 128, MENU_ROW_HEIGHT)
            for row in range(min(visible, option_count - start))
        ], start

    def draw_menu(self):
        if self._world_state_ready:
            self.ui.draw_shade(self.screen, 130)
        else:
            self.draw_title_art(70 if self.menu_mode != "main" else 0)
        if self.save_dialog_open:
            self.draw_save_dialog()
        elif self.menu_mode == "main":
            self.draw_title_screen()
        elif self.menu_mode == "guide":
            self.draw_guide()
        else:
            heading, subtitle, footer = self.menu_captions()
            self.draw_menu_panel(heading, subtitle, [label for label, _ in self.menu_entries()], footer)

    def menu_captions(self):
        keys = "Up and Down choose  ·  Enter selects  ·  Esc goes back"
        return {
            "world_select": ("Choose a World", "Where will you sail?" if self.world_selection_action == "new" else "Whose log will you open?", keys),
            "load": ("Captain's Logs", "Choose a voyage to take up again." if self.load_menu_saves else "No voyages have been saved here yet.", keys),
            "pause": ("Hove To", "The sea can wait a moment, captain.", "Esc returns to the deck"),
            "settings": ("Settings", "Changes are kept as you make them.", "Left and Right adjust  ·  Esc goes back"),
            "game_over": ("Lost With Her Colours Up", "Your flagship is lost. The last log you wrote is still dry.", "Up and Down choose  ·  Enter selects"),
        }[self.menu_mode]

    def draw_title_art(self, dimming=0):
        width, height = self.screen.get_size()
        if self._title_art is None:
            self.screen.fill((28, 48, 55))
            return
        if self._title_art_fitted is None or self._title_art_fitted.get_size() != (width, height):
            source = self._title_art
            scale = max(width / source.get_width(), height / source.get_height())
            fitted = pygame.transform.smoothscale(source, (math.ceil(source.get_width() * scale), math.ceil(source.get_height() * scale)))
            self._title_art_fitted = fitted.subsurface(((fitted.get_width() - width) // 2, (fitted.get_height() - height) // 2, width, height))
        self.screen.blit(self._title_art_fitted, (0, 0))
        if dimming:
            self.ui.draw_shade(self.screen, dimming)

    def draw_title_screen(self):
        width, height = self.screen.get_size()
        centre = (round(width * 0.655), round(height * 0.24))
        size = max(60, min(136, round(width * 0.098)))
        title = self.ui.engraved_title("Mare Liberum", size)
        self.screen.blit(title, title.get_rect(center=centre))
        self.draw_shadowed_text("The sea is free. Somebody would like to change that.", self.dialogue_italic_font, (255, 242, 212), (centre[0], centre[1] + round(size * 0.72)))
        rects, start = self.menu_option_rects(5)
        for index, (rect, (label, _)) in enumerate(zip(rects, self.menu_entries()), start):
            self.ui.draw_button(self.screen, rect, label, self.heading_font, selected=index == self.menu_selection)
        if self.menu_error:
            self.draw_shadowed_text(self.menu_error, self.small_font, (255, 206, 180), (width // 2, height - 30))

    def draw_shadowed_text(self, text, font, colour, centre):
        for offset, shade in (((2, 2), (20, 14, 10)), ((0, 0), colour)):
            line = fit_text_surface(font, text, shade, self.screen.get_width() - 40, font.get_linesize() + 4)
            self.screen.blit(line, line.get_rect(center=(centre[0] + offset[0], centre[1] + offset[1])))

    def draw_menu_heading(self, panel, title, subtitle):
        heading = fit_text_surface(self.big_font, title, self.ui.RUBRIC, panel.width - 90, 62)
        self.screen.blit(heading, heading.get_rect(center=(panel.centerx, panel.y + 52)))
        line = fit_text_surface(self.dialogue_italic_font, subtitle, self.ui.INK_FADED, panel.width - 90, 30)
        self.screen.blit(line, line.get_rect(center=(panel.centerx, panel.y + 92)))
        self.ui.draw_rule(self.screen, panel.x + 64, panel.right - 64, panel.y + 116)

    def draw_menu_panel(self, title, subtitle, options, footer=""):
        panel = self.menu_panel_rect(len(options))
        self.ui.draw_parchment(self.screen, panel)
        self.draw_menu_heading(panel, title, subtitle)
        rects, start = self.menu_option_rects(len(options))
        for index, rect in enumerate(rects, start):
            if index < len(options):
                self.ui.draw_button(self.screen, rect, options[index], self.small_font, selected=index == self.menu_selection)
        if start > 0 or start + len(rects) < len(options):
            footer = f"{self.menu_selection + 1} of {len(options)}  ·  {footer}"
        foot = fit_text_surface(self.tiny_font, footer, self.ui.INK_FADED, panel.width - 60, 25)
        self.screen.blit(foot, foot.get_rect(center=(panel.centerx, panel.bottom - 34)))

    def draw_save_dialog(self):
        self.menu_selection = 0
        self.draw_menu_panel("Save the Voyage", f"She will be lying at {self.last_docked_port} when you come back to her.",
                             [f"{self.save_name_input}|"], "Type a name  ·  Enter saves  ·  Esc cancels")

    def draw_guide(self):
        width, height = self.screen.get_size()
        panel = pygame.Rect(0, 0, min(980, width - 48), min(700, height - 44))
        panel.center = (width // 2, height // 2)
        self.ui.draw_parchment(self.screen, panel)
        title, paragraphs = GUIDE_PAGES[self.guide_page_index]
        self.draw_menu_heading(panel, "Captain's Guide", title)
        area = pygame.Rect(panel.x + 64, panel.y + 134, panel.width - 128, panel.height - 190)
        font = self.small_font
        lines = [line for paragraph in paragraphs for line in (*wrap_text(font, paragraph, area.width), "")]
        if len(lines) * font.get_linesize() > area.height:
            font = self.tiny_font
            lines = [line for paragraph in paragraphs for line in (*wrap_text(font, paragraph, area.width), "")]
        y = area.y
        for line in lines:
            if y + font.get_linesize() > area.bottom + 6:
                break
            self.screen.blit(self.ui.lettering(font, line, self.ui.INK), (area.x, y))
            y += font.get_linesize() if line else font.get_linesize() * 0.55
        footer = f"Page {self.guide_page_index + 1} of {len(GUIDE_PAGES)}  ·  Left and Right turn the page  ·  Esc closes"
        foot = fit_text_surface(self.tiny_font, footer, self.ui.INK_FADED, panel.width - 60, 25)
        self.screen.blit(foot, foot.get_rect(center=(panel.centerx, panel.bottom - 34)))
