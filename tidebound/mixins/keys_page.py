from ..common import *

KEY_GROUPS = (
    (
        ("Sailing", (
            ("Up, Down", "make sail, or take it in"), ("Hold Down", "back the sails to stop her"), ("Left, Right", "steer"), ("O", "oars out, or oars in"),
            ("L", "dock, cast off, or go ashore"), ("B", "lower the boat, or hoist it"), ("Double-click", "send the first mate there"),
        )),
        ("Guns", (("A, D", "port guns, starboard guns"), ("W, S", "bow chasers, stern chasers"))),
    ),
    (
        ("Your escorts", (
            ("F", "fight"), ("H", "hold fire"), ("G", "gather round you"), ("V", "follow in formation"), ("X", "scatter"), ("Z", "run for it"),
            ("Shift + click", "send them somewhere"),
        )),
        ("In harbour", (("E", "harbour services"), ("Y", "market"), ("B", "shipyard"))),
    ),
    (
        ("The voyage", (
            ("R", "hail a ship, or search"), ("Tab", "steer by the next mission"), ("+, -", "hurry time along"), ("C", "centre the view"),
            ("F5", "save"), ("P, Esc", "pause menu"),
        )),
        ("Books and charts", (
            ("J", "captain's log"), ("M", "chart"), ("T", "treasure charts"), ("I", "friends and enemies"), ("N", "captains of note"), ("F1", "this page"),
        )),
    ),
)
PAGE_SIZE = (1120, 680)
HEADING_ROWS = 1.7
LONGEST_COLUMN = max(sum(HEADING_ROWS + len(keys) for _, keys in column) for column in KEY_GROUPS)


class KeysPageMixin:
    """The list of keys, which stays shut until somebody asks for it."""

    def keys_button_rect(self):
        plate = self.wind_plate_rect()
        return pygame.Rect(plate.x, plate.bottom + self.hud.px(9), plate.width, self.hud.px(28))

    def draw_keys_button(self):
        self.ui.draw_button(self.screen, self.keys_button_rect(), "Keys: F1", self.hud.tiny)

    def toggle_keys_page(self):
        self.keys_page_open = not self.keys_page_open

    def draw_keys_page(self):
        sheet, page = self.ui.draw_page(self.screen, PAGE_SIZE, "Keys", self.title_font)
        width = page.width // len(KEY_GROUPS)
        step = min(self.tiny_font.get_linesize() + 7, page.height / LONGEST_COLUMN)
        for index, column in enumerate(KEY_GROUPS):
            left, y = page.x + index * width, page.y
            for heading, keys in column:
                self.ui.draw_line(self.screen, heading, self.heading_font, self.ui.RUBRIC, (left, y), width - 24)
                y += step * HEADING_ROWS - 8
                for key, meaning in keys:
                    self.ui.draw_line(self.screen, key, self.tiny_font, self.ui.INK, (left, y), 100)
                    self.ui.draw_line(self.screen, meaning, self.tiny_font, self.ui.INK_FADED, (left + 108, y), width - 128)
                    y += step
                y += 8
        self.ui.draw_footer(self.screen, sheet, "Time stands still while this is open  ·  F1, Esc or a click closes it", self.tiny_font)
