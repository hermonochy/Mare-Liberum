from collections.abc import Callable
from dataclasses import dataclass

from ..common import *

LONGEST_SHIP_NAME = 24


@dataclass
class TextPrompt:
    """One question with a box to type the answer in."""

    title: str
    detail: str
    button: str
    on_done: Callable
    text: str = ""
    limit: int = LONGEST_SHIP_NAME


class PromptsMixin:
    """Small windows that ask the player to type something, such as a name for a ship."""

    def initialise_prompts(self):
        self.prompt = None
        self._prompt_buttons = {}

    def ask_for_text(self, title, detail, on_done, button="Done", text="", limit=LONGEST_SHIP_NAME):
        self.release_guns()
        self.prompt = TextPrompt(title, detail, button, on_done, text, limit)
        pygame.key.start_text_input()

    def close_prompt(self):
        prompt, self.prompt = self.prompt, None
        pygame.key.stop_text_input()
        return prompt

    def finish_prompt(self):
        prompt = self.close_prompt()
        prompt.on_done(" ".join(prompt.text.split()))

    def handle_prompt_event(self, event):
        prompt = self.prompt
        if event.type == pygame.TEXTINPUT:
            prompt.text = (prompt.text + "".join(character for character in event.text if character.isprintable()))[:prompt.limit]
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.close_prompt()
            elif event.key == pygame.K_BACKSPACE:
                prompt.text = "" if event.mod & pygame.KMOD_CTRL else prompt.text[:-1]
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.finish_prompt()
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            chosen = next((name for name, rect in self._prompt_buttons.items() if rect.collidepoint(event.pos)), None)
            if chosen == "done":
                self.finish_prompt()
            elif chosen == "cancel":
                self.close_prompt()

    def draw_prompt_window(self):
        prompt, ui = self.prompt, self.ui
        ui.draw_shade(self.screen, 120)
        width = min(560, self.screen.get_width() - 40)
        lines = wrap_text(self.small_font, prompt.detail, width - 90)
        step = self.small_font.get_linesize()
        sheet = pygame.Rect(0, 0, width, 206 + self.heading_font.get_linesize() + len(lines) * step)
        sheet.center = self.screen.get_rect().center
        ui.draw_parchment(self.screen, sheet)
        ui.draw_line(self.screen, prompt.title, self.heading_font, ui.RUBRIC, (sheet.centerx, sheet.y + 26), width - 70, "midtop")
        y = sheet.y + 36 + self.heading_font.get_linesize()
        for index, line in enumerate(lines):
            ui.draw_line(self.screen, line, self.small_font, ui.INK, (sheet.centerx, y + index * step), width - 80, "midtop")
        box = pygame.Rect(sheet.x + 50, y + len(lines) * step + 14, width - 100, 46)
        self.draw_answer_box(box, prompt.text)
        row = pygame.Rect(sheet.x + 50, box.bottom + 20, (width - 116) // 2, 40)
        self._prompt_buttons = {"done": row, "cancel": row.move(row.width + 16, 0)}
        ui.draw_button(self.screen, self._prompt_buttons["done"], prompt.button, self.small_font, selected=True)
        ui.draw_button(self.screen, self._prompt_buttons["cancel"], "Never mind", self.small_font)

    def draw_answer_box(self, box, text):
        """Somewhere to write, with a caret at the end of what is there."""
        self.ui.draw_well(self.screen, box)
        written = self.ui.draw_line(self.screen, text, self.dialogue_font, self.ui.INK, (box.x + 14, box.centery), box.width - 34, "midleft") if text else pygame.Rect(box.x + 14, box.y, 0, box.height)
        if pygame.time.get_ticks() // 500 % 2 == 0:
            pygame.draw.line(self.screen, self.ui.RUBRIC, (written.right + 3, box.y + 9), (written.right + 3, box.bottom - 10), 2)

    def ask_ship_name(self, title, on_named, button="Done", current="", detail="Leave the box empty to have a name chosen for her."):
        """Ask what a ship is to be called. An empty box means any good name that is not taken."""
        self.ask_for_text(title, detail, lambda name: on_named(self.ship_name_from(name, current)), button, current)

    def ship_name_from(self, wanted, current=""):
        """A name nobody else in sight is using: the one asked for, or one like it, or one picked from the list."""
        wanted = wanted.strip()[:LONGEST_SHIP_NAME]
        if not wanted:
            return generate_ship_name(self.rng, self.used_ship_names)
        taken = {self.player_ship_name, *(ship.name for ship in (*self.fleet, *self.pirates, *self.traffic_ships))} - {current}
        name, number = wanted, 2
        while name in taken:
            suffix = f" {number}"
            name, number = wanted[:LONGEST_SHIP_NAME - len(suffix)] + suffix, number + 1
        self.used_ship_names.add(name)
        return name
