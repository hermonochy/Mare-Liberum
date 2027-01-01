from ..common import *

COMMANDER_ROWS = 7
JOB_KIND_LABELS = {
    "cargo": "cargo", "letter": "letter", "passenger": "passage", "rescue": "rescue", "bounty": "bounty",
    "smuggling": "smuggling", "survey": "survey", "salvage": "salvage",
}


class LedgersMixin:
    """Pages of figures and results, laid out on one common sheet."""

    def open_page(self, size, title, subtitle=""):
        return self.ui.draw_page(self.screen, size, title, self.title_font, subtitle, self.italic_font)

    def draw_paragraphs(self, area, paragraphs, font, colour, anchor="midtop"):
        """Wrapped paragraphs from the top of an area. Returns the y below the last line."""
        y = area.y
        for paragraph in paragraphs:
            for line in wrap_text(font, paragraph, area.width):
                self.ui.draw_line(self.screen, line, font, colour, (area.centerx if anchor == "midtop" else area.x, y), area.width, anchor)
                y += font.get_linesize()
            y += 8
        return y

    def draw_day_job_result_dialog(self):
        jobs = self.day_job_result_jobs
        shown = jobs[:4]
        sheet, area = self.open_page((720, 270 + 58 * len(shown)), self.day_job_result_heading.capitalize(), f"Settled at {self.day_job_result_port}")
        y = area.y
        for job in shown:
            self.ui.draw_line(self.screen, f"{job.get('title', 'Harbour contract')}  ·  {int(job.get('reward', 0)):,} gold", self.small_font, self.ui.INK, (area.centerx, y), area.width, "midtop")
            self.ui.draw_line(self.screen, str(job.get("detail", "")), self.tiny_font, self.ui.INK_FADED, (area.centerx, y + 27), area.width, "midtop")
            y += 58
        if len(jobs) > len(shown):
            self.ui.draw_line(self.screen, f"and {len(jobs) - len(shown)} more", self.tiny_font, self.ui.INK_FADED, (area.centerx, y - 4), area.width, "midtop")
        self.draw_payment(sheet, int(self.day_job_result_total))

    def draw_payment(self, sheet, amount):
        if amount > 0:
            place = self.ui.draw_line(self.screen, f"{amount:,} gold", self.font, self.ui.INK, (sheet.centerx + 14, sheet.bottom - 56), 300, "midbottom")
            self.ui.draw_coin(self.screen, (place.x - 18, place.centery), 11)
        self.ui.draw_footer(self.screen, sheet, "Any key to go on", self.tiny_font)

    def draw_mission_result_dialog(self):
        lead = self.next_story_mission()
        paragraphs = [self.mission_lead_text(lead)] if lead else ["The rest of it can wait for you. The logbook (J) keeps every loose thread."]
        lines = sum(len(wrap_text(self.dialogue_font, paragraph, 600)) for paragraph in paragraphs)
        paid = self.mission_result_reward > 0
        sheet, area = self.open_page((720, 250 + lines * self.dialogue_font.get_linesize() + (50 if paid else 0)), self.mission_result_title, "Entered in the log")
        if lead:
            self.ui.draw_line(self.screen, "What now", self.heading_font, self.ui.INK_FADED, (area.centerx, area.y), area.width, "midtop")
        self.draw_paragraphs(pygame.Rect(area.x + 16, area.y + (38 if lead else 12), area.width - 32, area.height), paragraphs, self.dialogue_font, self.ui.INK)
        self.draw_payment(sheet, self.mission_result_reward)

    def draw_commander_ledger(self):
        records = sorted(
            self.commander_records.values(),
            key=lambda record: (int(record.get("notoriety", 0)) + int(record.get("reputation", 50)), int(record.get("victories", 0))),
            reverse=True,
        )
        sheet, area = self.open_page((940, 700), "Admirals and Captains", "Reputation is how they are thought of. Notoriety is how far the name has travelled.")
        if not records:
            self.draw_paragraphs(area.move(0, 40), ["Nobody has made a name yet."], self.dialogue_font, self.ui.INK)
        self.commander_ledger_scroll = max(0, min(self.commander_ledger_scroll, len(records) - COMMANDER_ROWS))
        for index, record in enumerate(records[self.commander_ledger_scroll:self.commander_ledger_scroll + COMMANDER_ROWS]):
            row = pygame.Rect(area.x, area.y + index * 72, area.width, 68)
            self.ui.draw_row(self.screen, row, alternate=index % 2 == 0)
            name = record.get("commander", "Unknown")
            personal = int(self.commander_relations.get(name, 0))
            rows = (
                (f"{name}, {self.commander_rank(record)}", self.small_font, self.ui.INK, 4),
                (f"{self.commander_faction_label(record.get('faction', 'Unknown'))}  ·  reputation {int(record.get('reputation', 50))}  ·  "
                 f"notoriety {int(record.get('notoriety', 0))}  ·  towards you {self.relation_label(personal).lower()} ({personal:+d})", self.map_font, self.ui.INK_FADED, 32),
                (f"{int(record.get('victories', 0))} victories  ·  {int(record.get('ships_sunk', 0))} sunk, {int(record.get('ships_lost', 0))} lost  ·  "
                 f"{int(record.get('retreats', 0))} retreats", self.map_font, self.ui.INK_FADED, 49),
            )
            for text, font, colour, drop in rows:
                self.ui.draw_line(self.screen, text, font, colour, (row.x + 14, row.y + drop - 1), row.width - 28)
        self.ui.draw_footer(self.screen, sheet, f"{len(records)} known  ·  Up and Down turn the page  ·  N or Esc closes", self.tiny_font)

    def draw_diplomacy_ledger(self):
        factions, ports = self.known_factions(), self.known_ports()
        sheet, area = self.open_page((880, 330 + len(factions) * 54), "Flags and Treaties", "They remember what you do, and their harbours behave accordingly.")
        for index, faction in enumerate(factions):
            row = pygame.Rect(area.x, area.y + index * 54, area.width, 48)
            self.ui.draw_row(self.screen, row, selected=index == self.diplomacy_selection, alternate=index % 2 == 0)
            pygame.draw.polygon(self.screen, FACTION_COLOURS.get(faction, (89, 89, 89)), [(row.x + 14, row.y + 12), (row.x + 40, row.centery), (row.x + 14, row.bottom - 12)])
            score = self.faction_standing(faction)
            harbours = sum(port.faction == faction for port in ports)
            self.ui.draw_line(self.screen, faction, self.small_font, self.ui.INK, (row.x + 54, row.centery), 280, "midleft")
            self.ui.draw_line(self.screen, f"{harbours} harbour{'s' if harbours != 1 else ''}", self.tiny_font, self.ui.INK_FADED, (row.centerx + 40, row.centery), 140, "midleft")
            self.ui.draw_line(self.screen, f"{self.relation_label(score).lower()} ({score:+d})", self.small_font, self.ui.INK, (row.right - 14, row.centery), 220, "midright")
        chosen = factions[self.diplomacy_selection]
        economy = self.faction_economy_summary(chosen)
        notes = pygame.Rect(area.x, area.y + len(factions) * 54 + 12, area.width, 80)
        self.draw_paragraphs(notes, [
            f"{chosen}: treasury {economy['treasury']:,} gold, balance {economy['trade_balance']:+,}, prosperity {economy['prosperity']:.0f}, shortages {economy['shortage_pressure']:.0f}%.",
            self.diplomatic_action_hint(),
        ], self.tiny_font, self.ui.INK_FADED, "topleft")
        self.ui.draw_footer(self.screen, sheet, "Up and Down choose  ·  P asks for safe conduct  ·  G gives a gift  ·  I or Esc closes", self.tiny_font)


    def job_board_detail(self, job):
        errand = {
            "bounty": f"Find {job.target_name} and see her sunk",
            "rescue": f"Take {job.payload} off the water and bring them to {job.destination}",
            "survey": f"Sound {job.target_name}, then deliver the chart to {job.destination}",
            "convoy": f"See {job.payload} safely into {job.destination}",
            "race": f"Be first into {job.destination}, against {len(job.ship_classes)}",
            "salvage": f"Raise the dispatch case from {job.target_name} and take it to {job.destination}",
        }.get(job.kind, f"{job.payload} for {job.destination}")
        return f"{errand}  ·  {self.day_job_clock(self.day_job_time_limit(job))} allowed"
