from ..common import *


VOYAGE_LOG_LIMIT = 200
LOGBOOK_PAGES = (("voyage", "Voyage"), ("threads", "Loose threads"), ("people", "People"))


class LogbookMixin:
    """The captain's journal: what happened, what is unfinished, and who is who."""

    def add_journal(self, entry):
        if entry and entry not in self.journal:
            self.journal.append(entry)
            self.journal = self.journal[-VOYAGE_LOG_LIMIT:]

    def record_person(self, name, note):
        notes = self.people_notes.setdefault(name, [])
        if note and note not in notes:
            notes.append(note)

    def next_story_mission(self):
        """The first unfinished main mission whose predecessors are all complete."""
        if not self.intro_mission_completed():
            return None
        return next((
            mission for mission in self.missions
            if mission.category == "main"
            and self.mission_state(mission) == "available"
            and self.prerequisites_met(mission)
        ), None)

    def prerequisites_met(self, mission):
        _, by_label = self._mission_lookup_maps()
        for requirement in mission.requires_done:
            required = by_label.get(requirement.removesuffix(": done").strip())
            if required is None or self.mission_state(required) != "done":
                return False
        return True

    def mission_lead_text(self, mission):
        return mission.lead or f"{mission.name}: put in at {mission.source}. {mission.description}"

    def open_story_threads(self):
        threads = []
        story = self.next_story_mission()
        if story is not None:
            threads.append((story, True))
        threads.extend(
            (mission, False) for mission in self.missions
            if mission.category == "side"
            and mission.requires_done
            and mission.source in self.ports_by_name
            and self.mission_state(mission) == "available"
            and self.prerequisites_met(mission)
        )
        return threads

    def cycle_logbook_page(self, step):
        keys = [key for key, _ in LOGBOOK_PAGES]
        self.logbook_page = keys[(keys.index(self.logbook_page) + step) % len(keys)]
        self.logbook_scroll = 0

    def scroll_logbook(self, amount):
        self.logbook_scroll = max(0, self.logbook_scroll + amount)

    def handle_logbook_key(self, key):
        if key in (pygame.K_TAB, pygame.K_RIGHT, pygame.K_d):
            self.cycle_logbook_page(1)
        elif key in (pygame.K_LEFT, pygame.K_a):
            self.cycle_logbook_page(-1)
        elif key in (pygame.K_UP, pygame.K_w):
            self.scroll_logbook(-1)
        elif key in (pygame.K_DOWN, pygame.K_s):
            self.scroll_logbook(1)
        elif key == pygame.K_PAGEUP:
            self.scroll_logbook(-10)
        elif key == pygame.K_PAGEDOWN:
            self.scroll_logbook(10)
        elif key == pygame.K_x:
            self.ask_what_to_give_up()
        else:
            return False
        return True

    def handle_logbook_click(self, position):
        for key, rect in getattr(self, "_logbook_tab_rects", {}).items():
            if rect.collidepoint(position):
                self.logbook_page = key
                self.logbook_scroll = 0
                return True
        return False

    def logbook_lines(self, width):
        builder = {
            "voyage": self.voyage_page_entries,
            "threads": self.thread_page_entries,
            "people": self.people_page_entries,
        }[self.logbook_page]
        lines = []
        for heading, body in builder():
            if lines and lines[-1][1] != "heading":
                lines.append(("", "body"))
            if heading:
                lines.extend((line, "heading") for line in wrap_text(self.heading_font, heading, width))
            for paragraph in body:
                lines.extend((line, "body") for line in wrap_text(self.small_font, paragraph, width))
        return lines

    def voyage_page_entries(self):
        entries = []
        missions = self.active_missions()
        for mission in missions:
            entries.append((f"Under way: {mission.name}", [mission.description, self.mission_guidance_text(mission), *self.objective_list(mission)]))
        if not missions:
            entries.append(("Under way: nothing just now", ["Look under Loose threads for somewhere to go."]))
        for job in self.active_day_jobs:
            entries.append((f"Day work: {job.title}", [self.day_job_objective(job)]))
        entries.append(("Log", []))
        entries.extend(("", [entry]) for entry in reversed(self.journal))
        return entries

    def objective_list(self, mission):
        """Each thing a mission has asked for, once there is more than one of them."""
        progress = self.mission_progress(mission)
        if len(mission.objectives) < 2:
            return []
        return [f"{'Done' if progress.done[index] else 'If you can' if objective.optional else 'To do'}: {objective.describe(None if progress.done[index] else self.objective_standing(mission, progress, index)[0])}."
                for index, objective in enumerate(mission.objectives)]

    def thread_page_entries(self):
        threads = self.open_story_threads()
        if not threads:
            return [("Nothing outstanding", ["Every thread you have picked up is tied off, or you are in the middle of one. Ask about in the harbours, and look in on the empty ones."])]
        return [
            (f"{mission.source}{'  (main story)' if is_story else ''}", [self.mission_lead_text(mission)])
            for mission, is_story in threads
        ]

    def people_page_entries(self):
        if not self.people_notes:
            return [("Nobody yet", ["People worth remembering will be written down here."])]
        return [(name, notes) for name, notes in sorted(self.people_notes.items())]

    def draw_journal(self):
        sheet, page = self.ui.draw_page(self.screen, (900, 720), "The Captain's Log", self.title_font)
        tab_width = page.width // len(LOGBOOK_PAGES)
        self._logbook_tab_rects = {
            key: pygame.Rect(page.x + index * tab_width + 5, page.y, tab_width - 10, 34) for index, (key, _) in enumerate(LOGBOOK_PAGES)
        }
        for key, label in LOGBOOK_PAGES:
            self.ui.draw_button(self.screen, self._logbook_tab_rects[key], label, self.label_font, selected=key == self.logbook_page)
        area = pygame.Rect(page.x + 14, page.y + 52, page.width - 28, page.height - 52)
        lines = self.logbook_lines(area.width)
        step = self.small_font.get_linesize() + 1
        visible = max(1, area.height // step)
        self.logbook_scroll = min(self.logbook_scroll, max(0, len(lines) - visible))
        for row, (text, style) in enumerate(lines[self.logbook_scroll:self.logbook_scroll + visible]):
            font, colour = (self.heading_font, self.ui.RUBRIC) if style == "heading" else (self.small_font, self.ui.INK)
            self.ui.draw_line(self.screen, text, font, colour, (area.x, area.y + row * step), area.width)
        self.ui.draw_footer(self.screen, sheet, "Tab turns the page  ·  Up and Down scroll  ·  X gives up a mission  ·  J or Esc closes", self.tiny_font)
