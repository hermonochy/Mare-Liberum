from ..common import *
from ..rich_text import draw_styled_line, wrap_styled_text

ILLUSTRATION_FOLDER = PROJECT_ROOT / "assets" / "dialogue" / "illustrations"
ILLUSTRATION_TYPES = (".png", ".jpg")
CHOSEN_REPLY = "› "
OPTION_GAP = 7


class DialogueRenderingMixin:
    """Conversations, set like a printed page with the captain's replies in red italic."""

    def illustration(self, name):
        """A picture from the illustrations folder, or None if there is none by that name."""
        if name and name not in self.illustrations:
            path = next((path for suffix in ILLUSTRATION_TYPES if (path := ILLUSTRATION_FOLDER / f"{name}{suffix}").is_file()), None)
            self.illustrations[name] = pygame.image.load(str(path)).convert_alpha() if path else None
        return self.illustrations.get(name)

    def dialogue_illustration(self):
        mission, vessel = self.conversation.mission, self.conversation.vessel
        if vessel is not None and vessel.hull > 0:
            return self.vessel_picture(vessel)
        return self.illustration(getattr(mission, "illustration", "")) or self.illustration(getattr(mission, "mission_id", ""))

    def vessel_picture(self, vessel):
        """A ship under sail on a painted sea, framed like a print."""
        look = self.selected_ship_details(vessel)["look"]

        def paint():
            picture = pygame.Surface((380, 250))
            for row in range(250):
                picture.fill((30 + row // 12, 78 + row // 6, 96 + row // 7), (0, row, 380, 1))
            ship = self.ship_sprites.portrait(look, (350, 210))
            picture.blit(ship, ship.get_rect(center=(190, 125)))
            pygame.draw.rect(picture, self.ui.BRASS_DARK, picture.get_rect(), 3)
            return picture
        return self.scene.pictures.get(("hailed", look), paint)

    def dialogue_lines(self, width, art_width, art_rows):
        """The conversation so far as (runs, was it the captain speaking) lines, flowed around the picture."""
        paragraphs = list(self.conversation.read_history)
        current = self.conversation.current
        if isinstance(current, (TextNode, AskNode)):
            paragraphs.append(current.prompt if isinstance(current, AskNode) else current.text)
        lines = []
        for paragraph in paragraphs:
            if lines:
                lines.append(([], False))
            chosen = paragraph.startswith(CHOSEN_REPLY)
            start = len(lines)

            def room(row):
                return width - (art_width if start + row < art_rows else 0) - (26 if chosen else 0)
            text = paragraph.removeprefix(CHOSEN_REPLY)
            lines.extend((line, chosen) for line in wrap_styled_text(text, self.dialogue_font, self.dialogue_italic_font, width, chosen, room))
        return lines

    def draw_conversation_history(self, area):
        step = self.dialogue_font.get_linesize() + 2
        art = self.dialogue_illustration()
        picture = None
        art_width = art_rows = 0
        if art:
            width = min(round(area.width * 0.40), round(area.height * 0.92 * art.get_width() / art.get_height()))
            size = (width, round(width * art.get_height() / art.get_width()))
            picture = self.scene.pictures.get(("illustration", id(art), size), lambda: pygame.transform.smoothscale(art, size))
            art_width = width + 28
            art_rows = math.ceil((size[1] + 14) / step)
        lines = self.dialogue_lines(area.width, art_width, art_rows)
        visible = max(1, area.height // step)
        conversation = self.conversation
        conversation.scroll_offset = max(0, min(max(len(lines), art_rows) - visible, int(conversation.scroll_offset)))
        first = conversation.scroll_offset
        previous = self.screen.get_clip()
        self.screen.set_clip(area)
        if picture:
            frame = picture.get_rect(topleft=(area.x, area.y + 6 - first * step))
            self.screen.blit(picture, frame)
        for row, (line, chosen) in enumerate(lines[first:first + visible]):
            x = area.x + (art_width if first + row < art_rows else 0) + (26 if chosen else 0)
            draw_styled_line(self.screen, line, (x, area.y + row * step), self.dialogue_font, self.dialogue_italic_font,
                             self.ui.RUBRIC if chosen else self.ui.INK)
        self.screen.set_clip(previous)
        if first:
            self.draw_scroll_mark((area.right + 16, area.y + 10), -1)
        if first + visible < len(lines):
            self.draw_scroll_mark((area.right + 16, area.bottom - 10), 1)

    def draw_scroll_mark(self, centre, direction):
        x, y = centre
        pygame.draw.polygon(self.screen, self.ui.INK_FADED, [(x - 6, y - 3 * direction), (x + 6, y - 3 * direction), (x, y + 5 * direction)])

    def option_lines(self, text, width):
        return wrap_styled_text(text, self.dialogue_font, self.dialogue_italic_font, width - 60)

    def draw_dialogue_option(self, rect, text, selected):
        self.ui.draw_row(self.screen, rect, selected=selected)
        colour = self.ui.RUBRIC if selected else self.ui.INK
        if selected:
            x, y = rect.x + 18, rect.centery
            pygame.draw.polygon(self.screen, colour, [(x - 7, y), (x, y - 5), (x + 7, y), (x, y + 5)])
        lines = self.option_lines(text, rect.width)
        step = self.dialogue_font.get_linesize()
        y = rect.centery - len(lines) * step // 2
        for line in lines:
            draw_styled_line(self.screen, line, (rect.x + 38, y), self.dialogue_font, self.dialogue_italic_font, colour)
            y += step

    def visible_options(self, heights, budget):
        """The range of options that fits, always including the selected one."""
        first, last = self.conversation.selected, self.conversation.selected + 1
        used = heights[first]
        while last < len(heights) and used + heights[last] + OPTION_GAP <= budget:
            used += heights[last] + OPTION_GAP
            last += 1
        while first > 0 and used + heights[first - 1] + OPTION_GAP <= budget:
            first -= 1
            used += heights[first] + OPTION_GAP
        return first, last, used

    def draw_conversation(self):
        current = self.conversation.current
        if not current:
            return
        self.ui.draw_shade(self.screen, 110)
        sheet = self.dialogue_sheet()
        self.ui.draw_parchment(self.screen, sheet)
        mission = self.conversation.mission
        heading = getattr(mission, "title", "") or getattr(mission, "name", "") or self.dialogue_speaker
        self.ui.draw_line(self.screen, heading, self.big_font, self.ui.RUBRIC, (sheet.centerx, sheet.y + 26), sheet.width - 120, "midtop")
        rule = sheet.y + 36 + self.big_font.get_linesize()
        self.ui.draw_rule(self.screen, sheet.x + 90, sheet.right - 90, rule)
        area = pygame.Rect(sheet.x + 62, rule + 18, sheet.width - 124, sheet.bottom - rule - 58)
        self._dialogue_click_targets = []
        self._dialogue_click_owner = (self.conversation, current)
        if isinstance(current, ChoiceNode) and current.options:
            self.draw_dialogue_choice(area, current)
        elif isinstance(current, AskNode):
            box = pygame.Rect(area.x + area.width // 8, area.bottom - 50, area.width * 3 // 4 - 130, 48)
            done = pygame.Rect(box.right + 12, box.y + 3, 118, 42)
            self.draw_conversation_history(pygame.Rect(area.x, area.y, area.width, box.top - area.y - 18))
            self.draw_answer_box(box, self.conversation.answer)
            self.ui.draw_button(self.screen, done, "Write it", self.small_font, selected=True)
            self._dialogue_click_targets.append((done, None))
        elif isinstance(current, TextNode):
            row = pygame.Rect(0, 0, 220, 42)
            row.midbottom = (area.centerx, area.bottom)
            last = self.conversation.is_last_line()
            self.draw_conversation_history(pygame.Rect(area.x, area.y, area.width, row.top - area.y - (30 if last else 14)))
            if last:
                self.ui.draw_rule(self.screen, area.x + 40, area.right - 40, row.top - 14)
            self.ui.draw_button(self.screen, row, "Finish" if last else "Go on", self.small_font, selected=not last, closing=last)
            self._dialogue_click_targets.append((row, None))

    def dialogue_sheet(self):
        """A page that lengthens as the conversation goes on, and is wider when there is a picture to fit."""
        width, height = self.screen.get_size()
        pictured = bool(self.dialogue_illustration())
        sheet = pygame.Rect(0, 22, min(1120 if pictured else 900, width - 60), height - 44)
        sheet.centerx = width // 2
        if not pictured:
            step = self.dialogue_font.get_linesize() + 2
            current = self.conversation.current
            body = len(self.dialogue_lines(sheet.width - 124, 0, 0)) * step
            replies = sum(max(47, len(self.option_lines(option.text, sheet.width - 124)) * step + 22) for option in current.options) if isinstance(current, ChoiceNode) else 60
            sheet.height = min(sheet.height, max(360, self.big_font.get_linesize() + body + replies + 150))
            sheet.y = max(22, round((height - sheet.height) * 0.4))
        return sheet

    def draw_dialogue_choice(self, area, choice):
        step = self.dialogue_font.get_linesize()
        heights = [max(40, len(self.option_lines(option.text, area.width)) * step + 14) for option in choice.options]
        first, last, used = self.visible_options(heights, max(heights[self.conversation.selected], round(area.height * 0.5)))
        options_top = area.bottom - used
        self.draw_conversation_history(pygame.Rect(area.x, area.y, area.width, options_top - area.y - 30))
        self.ui.draw_rule(self.screen, area.x + 40, area.right - 40, options_top - 14)
        y = options_top
        for index in range(first, last):
            row = pygame.Rect(area.x, y, area.width, heights[index])
            self.draw_dialogue_option(row, choice.options[index].text, index == self.conversation.selected)
            self._dialogue_click_targets.append((row, index))
            y += heights[index] + OPTION_GAP
        if first:
            self.draw_scroll_mark((area.right + 16, options_top + 12), -1)
        if last < len(heights):
            self.draw_scroll_mark((area.right + 16, area.bottom - 12), 1)
