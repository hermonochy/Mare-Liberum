from typing import NamedTuple

from ..common import *
from ..voyage_calendar import format_voyage_day, format_watch
from .hailing import HAILING_DISTANCE

SHIP_PANEL_HEIGHT = 282
NOTICE_REFRESH_MILLISECONDS = 200
NOTICE_LINES = 4
ROOMY_WINDOW = (1120, 700)
MINIMUM_HUD_SCALE = 0.7
MESSAGE_LOG_LIMIT = 250
UNITS_PER_LEAGUE = 300.0
WIND_NAMES = ((0.35, "light airs"), (0.65, "a gentle breeze"), (0.95, "a fair wind"), (1.2, "a strong wind"), (9.0, "a gale"))
ORDER_NAMES = {"fight": "fighting", "hold_fire": "holding fire", "gather": "gathering", "follow": "following"}
KEY_HELP = (
    ("Up, Down", "set or reef sail"), ("Left, Right", "steer"), ("A, D", "broadsides"), ("W, S", "chase guns"),
    ("F H G V", "fleet orders"), ("X, Z", "scatter, flee"), ("Shift+click", "send escorts"), ("+, -", "speed up time"),
    ("L", "dock or cast off"), ("R", "hail, or search"), ("B", "boat, or shipyard"), ("O", "oars"),
    ("Q", "special jobs"), ("Y", "market"), ("Tab", "next mission"), ("J", "logbook"), ("M", "chart"), ("T", "treasure charts"),
    ("I, N", "who is who"), ("C", "centre the view"), ("F5", "save"), ("P", "pause"), ("F1", "hide this"),
)


class Notice(NamedTuple):
    """A slip of paper about something the captain has undertaken. Only one is unfolded at a time."""

    kind: str
    heading: str
    text: str = ""
    mission_id: str = ""
    folded: bool = True


class HudKit:
    """Fonts and measurements for the sailing view, all at one scale."""

    def __init__(self, scale):
        self.scale = scale
        self.heading, self.small, self.tiny, self.fine = (
            load_font(name, scale) for name in ("heading_font", "small_font", "tiny_font", "map_font")
        )

    def px(self, *lengths):
        scaled = tuple(round(length * self.scale) for length in lengths)
        return scaled if len(scaled) > 1 else scaled[0]


class HudMixin:
    """What a captain can see from the quarterdeck."""

    @property
    def hud(self):
        """The kit for the chosen text size, or the largest that leaves room to see the sea."""
        room = min(size / roomy for size, roomy in zip(self.screen.get_size(), ROOMY_WINDOW))
        scale = round(max(MINIMUM_HUD_SCALE, min(self.text_scale, room)), 2)
        if self._hud_kit is None or self._hud_kit.scale != scale:
            self._hud_kit = HudKit(scale)
        return self._hud_kit

    def toast_message(self, message, duration=3.0):
        text = str(message).strip()
        if text:
            self.message_log.append(text)
            del self.message_log[:-MESSAGE_LOG_LIMIT]
            self.message_log_scroll = 0
            self.toast = text
            self.toast_time = duration

    def draw_hud(self):
        self.draw_status_panel()
        self.draw_selected_ship_panel()
        self.draw_calendar()
        self.draw_course()
        self.draw_wind_rose()
        self.draw_mini_map()
        slips = self.notice_layout()
        self.draw_notices(slips)
        self.draw_prompt(slips)

    def status_panel_rect(self):
        return pygame.Rect(self.hud.px(16, 14, 336, 212))

    def simulation_speed_buttons(self):
        px, panel = self.hud.px, self.status_panel_rect()
        return [
            (multiplier, pygame.Rect(panel.x + px(18 + index * 61), panel.bottom - px(40), *px(55, 26)))
            for index, multiplier in enumerate((1, 2, 4, 8, 16))
        ]

    def draw_status_panel(self):
        ui, screen, hud, px = self.ui, self.screen, self.hud, self.hud.px
        panel = self.status_panel_rect()
        ui.draw_wood(screen, panel)
        left, right = panel.x + px(20), panel.right - px(20)
        span = right - left

        def write(text, font, colour, x, y, limit, anchor="topleft"):
            ui.draw_line(screen, text, font, colour, (x, panel.y + px(y)), limit, anchor)
        write(self.player_ship_name, hud.heading, ui.GOLD, left, 11, span)
        write(self.current_ship, hud.tiny, ui.CREAM, left, 43, span)

        hull = self.player_hull / max(1, self.player_max_hull)
        write("Hull", hud.tiny, ui.CREAM, left, 70, px(60))
        ui.draw_gauge(screen, (left + px(44), panel.y + px(75), span - px(96), px(15)), hull,
                      ui.VERDIGRIS if hull > 0.6 else (206, 150, 62) if hull > 0.3 else ui.BLOOD)
        write(f"{hull * 100:.0f}%", hud.tiny, ui.CREAM, right, 70, px(50), "topright")

        ui.draw_coin(screen, (left + px(9), panel.y + px(109)), px(9))
        write(format_gold(self.gold), hud.small, ui.GOLD, left + px(25), 95, px(120))
        disabled = self.ship_is_disabled(self)
        crew_only_rows = SHIP_CLASSES[self.current_ship].get("base_sail_force", 1.0) <= 0.0
        way = "disabled" if disabled else f"{math.hypot(self.ship_vx, self.ship_vy) / 10:.0f} knots"
        sails = f"{self.sail_setting * 100:.0f}% oars" if crew_only_rows else "oars out" if self.oars_deployed else "sails furled" if self.sail_setting < 0.02 else f"{self.sail_setting * 100:.0f}% sail"
        write(f"{way}  ·  {sails}", hud.tiny, (255, 176, 146) if disabled else ui.CREAM, right, 98, px(180), "topright")

        crew = self.player_ship_stats()
        write(f"Crew {crew['crew']:,}/{crew['max_crew']:,}  ·  Hold {self.cargo_load():.0f}/{self.cargo_capacity():.0f}  ·  Morale {self.player_crew_morale:.0f}",
              hud.tiny, ui.CREAM, left, 123, span)
        write(self.company_summary(), hud.tiny, ui.BRASS, left, 146, span)
        for multiplier, button in self.simulation_speed_buttons():
            ui.draw_button(screen, button, f"{multiplier}x", hud.tiny, selected=multiplier == self.simulation_speed)

    def company_summary(self):
        if self.combat_speed_override_timer > 0.0 and self.auto_slowdown_under_attack:
            return "Under attack: time slowed"
        support = sum(1 for escort in self.fleet if getattr(escort, "mission_support_for", ""))
        waiting = self.ship_left_at_anchor()
        if self.in_boat() and waiting is not None:
            leagues = math.hypot(waiting.x - self.ship_x, waiting.y - self.ship_y) / UNITS_PER_LEAGUE
            return f"{waiting.name} is waiting, {leagues:.1f} leagues {cardinal(math.degrees(math.atan2(waiting.y - self.ship_y, waiting.x - self.ship_x)))}"
        escorts = len(self.personal_fleet_entries())
        if not escorts and not support:
            return "Sailing alone"
        company = [f"{escorts} escort{'s' if escorts != 1 else ''}"] if escorts else []
        company += [f"{support} sailing with you"] if support else []
        return f"{', '.join(company)}, {ORDER_NAMES.get(self.fleet_order, self.fleet_order)}"

    def calendar_rect(self):
        width, height = self.hud.px(264, 62)
        left, right = self.status_panel_rect().right + self.hud.px(16), self.wind_plate_rect().left - self.hud.px(16)
        plate = pygame.Rect(0, self.hud.px(14), min(width, right - left), height)
        plate.centerx = max(left + plate.width // 2, min(right - plate.width // 2, self.screen.get_width() // 2))
        return plate

    def draw_calendar(self):
        """The date, the hour, and where the sun or moon stands."""
        ui, hud, px, plate = self.ui, self.hud, self.hud.px, self.calendar_rect()
        ui.draw_parchment(self.screen, plate, border=False)
        radius = plate.height // 2 - px(7)
        ui.draw_sky_dial(self.screen, (plate.x + radius + px(10), plate.centery), radius, self.hour_of_day())
        left = plate.x + radius * 2 + px(20)
        span = plate.right - left - px(10)
        ui.draw_line(self.screen, format_voyage_day(self.world_time), hud.small, ui.INK, (left, plate.y + px(5)), span)
        ui.draw_line(self.screen, format_watch(self.hour_of_day()), hud.tiny, ui.RUBRIC, (left, plate.y + px(32)), span)

    def wind_plate_rect(self):
        width, height = self.hud.px(112, 62)
        return pygame.Rect(self.screen.get_width() - self.hud.px(144) - width, self.hud.px(20), width, height)

    def draw_wind_rose(self):
        """The needle flies with the wind, the pointer on the rim is your heading, and gold marks your course."""
        ui, screen, hud, px = self.ui, self.screen, self.hud, self.hud.px
        radius = px(54)
        centre = (screen.get_width() - radius - px(24), radius + px(20))
        ui.draw_compass(screen, centre, radius, self.wind_angle)
        self.draw_rim_pointer(centre, radius, self.ship_heading, ui.CREAM, px(9))
        target = self.navigation_target()
        if target:
            bearing = math.degrees(math.atan2(target[2] - self.ship_y, target[1] - self.ship_x))
            self.draw_rim_pointer(centre, radius, bearing, ui.GOLD, px(12))
        strength = next(name for limit, name in WIND_NAMES if self.wind_strength <= limit)
        plate = self.wind_plate_rect()
        ui.draw_tag(screen, plate)
        ui.draw_line(screen, self.weather_name, hud.small, ui.CREAM, (plate.centerx, plate.y + px(4)), plate.width - px(12), "midtop")
        ui.draw_line(screen, strength, hud.tiny, ui.BRASS, (plate.centerx, plate.y + px(32)), plate.width - px(12), "midtop")

    def draw_rim_pointer(self, centre, radius, bearing, colour, size):
        angle = math.radians(bearing)
        ahead = pygame.Vector2(math.cos(angle), math.sin(angle))
        across = pygame.Vector2(-ahead.y, ahead.x)
        root = pygame.Vector2(centre) + ahead * (radius - size * 0.4)
        shape = [root + ahead * size, root + across * size * 0.55, root - across * size * 0.55]
        pygame.draw.polygon(self.screen, colour, shape)
        pygame.draw.aalines(self.screen, self.ui.INK, True, shape)

    def draw_course(self):
        target = self.navigation_target()
        if not target and not self.autopilot_active():
            return
        lines = []
        if target:
            name, x, y, _ = target
            name = sentence_case(name)
            dx, dy = x - self.ship_x, y - self.ship_y
            leagues = math.hypot(dx, dy) / UNITS_PER_LEAGUE
            lines.append(f"{name}: {leagues:.0f} leagues {cardinal(math.degrees(math.atan2(dy, dx)))}" if leagues >= 1.5 else f"{name}: close by")
        if self.autopilot_active():
            lines.append(f"First mate steering for {self.autopilot_port_name or 'the marked water'}")
        hud, px, calendar = self.hud, self.hud.px, self.calendar_rect()
        longest = max(hud.tiny.size(line)[0] for line in lines) + px(24)
        plate = pygame.Rect(0, calendar.bottom + px(10), max(calendar.width, min(longest, px(420))), px(12 + 24 * len(lines)))
        plate.centerx = calendar.centerx
        self.ui.draw_tag(self.screen, plate)
        for index, line in enumerate(lines):
            self.ui.draw_line(self.screen, line, hud.tiny, self.ui.CREAM if index else self.ui.GOLD,
                              (plate.centerx, plate.y + px(6 + index * 24)), plate.width - px(20), "midtop")

    def mission_notices(self):
        """What the captain has undertaken: the mission being followed or the next lead, then the others, then any jobs."""
        now = pygame.time.get_ticks()
        if now >= self._notices_expire:
            self._notices_expire = now + NOTICE_REFRESH_MILLISECONDS
            tracked = self.tracked_mission()
            lead = None if tracked else self.next_story_mission()
            notices = []
            if tracked:
                kind = "The story so far" if tracked.category == "main" else "Special mission"
                notices.append(Notice(kind, tracked.name, self.mission_guidance_text(tracked), tracked.mission_id, False))
            elif lead:
                notices.append(Notice("Special mission", "Your next lead", self.mission_lead_text(lead), folded=False))
            for mission in self.active_missions():
                if mission is not tracked:
                    days = self.mission_days_left(mission)
                    left = f"{days} day{'s' if days != 1 else ''} left" if days else ""
                    notices.append(Notice("Story" if mission.category == "main" else "Mission", mission.name, left, mission.mission_id))
            self._notices = [*notices, *(Notice("Job", *job) for job in self.day_job_notices())]
        return self._notices

    def handle_notice_click(self, position):
        """Clicking a folded slip unfolds it, and steers by that mission from now on."""
        for rect, notice, _ in self.notice_layout():
            if rect.collidepoint(position):
                mission = self.find_event_mission(notice.mission_id) if notice.folded and notice.mission_id else None
                if mission is not None:
                    self.track_mission(mission)
                return True
        return False

    def click_lands_on_hud(self, position):
        panels = [self.status_panel_rect(), self.calendar_rect(), self.selected_ship_panel_rect(), *(rect for rect, _, _ in self.notice_layout())]
        return any(panel is not None and panel.collidepoint(position) for panel in panels)

    def notice_layout(self):
        """(rect, notice, lines) for every slip, stacked upwards from the bottom right corner."""
        hud, px = self.hud, self.hud.px
        width = min(px(404), self.screen.get_width() // 2)
        right, bottom = self.screen.get_width() - px(16), self.screen.get_height() - px(16)
        layout, ceiling = [], self.screen.get_height() // 3
        for notice in self.mission_notices():
            lines = [] if notice.folded else wrap_text(hud.tiny, notice.text, width - px(36))
            if len(lines) > NOTICE_LINES:
                lines = [*lines[:NOTICE_LINES - 1], f"{lines[NOTICE_LINES - 1]} ... (J)"]
            height = px(50) if notice.folded else px(68 + 22 * len(lines))
            if layout and bottom - height < ceiling:
                break
            layout.append((pygame.Rect(right - width, bottom - height, width, height), notice, lines))
            bottom -= height + px(9)
        return layout

    def draw_notices(self, layout):
        ui, screen, hud, px = self.ui, self.screen, self.hud, self.hud.px
        for slip, notice, lines in layout:
            left, span = slip.x + px(18), slip.width - px(36)
            ui.draw_parchment(screen, slip, border=False)
            if notice.folded:
                ui.draw_line(screen, notice.heading, hud.tiny, ui.INK, (left, slip.y + px(4)), span)
                ui.draw_line(screen, notice.kind, hud.fine, ui.RUBRIC, (left, slip.y + px(26)), span)
                ui.draw_line(screen, notice.text, hud.fine, ui.INK_FADED, (slip.right - px(18), slip.y + px(26)), span, "topright")
                continue
            ui.draw_line(screen, notice.kind, hud.fine, ui.INK_FADED, (left, slip.y + px(5)), span)
            ui.draw_line(screen, notice.heading, hud.heading, ui.RUBRIC, (left, slip.y + px(23)), span)
            for index, line in enumerate(lines):
                ui.draw_line(screen, line, hud.tiny, ui.INK, (left, slip.y + px(55 + index * 22)), span)

    def draw_prompt(self, slips):
        """What the ship can do here, at the foot of the screen, or above the slips if there is no room beside them."""
        prompt = self.prompt_text()
        if not prompt:
            return
        key, text = prompt
        hud, px, ui = self.hud, self.hud.px, self.ui
        words = ui.lettering(hud.small, text, ui.CREAM)
        letter = ui.lettering(hud.small, key, ui.INK) if key else None
        cap = letter.get_width() + px(16) if letter else 0
        plate = pygame.Rect(0, 0, words.get_width() + cap + px(34), px(40))
        plate.midbottom = (self.screen.get_width() // 2, self.screen.get_height() - px(18))
        obstacles = [rect for rect, _, _ in slips] + [self.message_log_rect()] + ([self.help_rect()] if self.show_help else [])
        while (index := plate.collidelist(obstacles)) >= 0:
            plate.bottom = obstacles.pop(index).top - px(10)
        ui.draw_tag(self.screen, plate)
        if letter:
            face = pygame.Rect(plate.x + px(9), plate.y + px(6), cap, px(28))
            pygame.draw.rect(self.screen, ui.BRASS_DARK, face.move(0, 2), border_radius=5)
            pygame.draw.rect(self.screen, ui.GOLD, face, border_radius=5)
            self.screen.blit(letter, letter.get_rect(center=face.center))
        self.screen.blit(words, words.get_rect(midright=(plate.right - px(14), plate.centery)))

    def prompt_text(self):
        """(key, words) for whatever is within reach, or None."""
        if self.docked_port:
            return "L", f"cast off from {self.docked_port}   ·   E  harbour services"
        rescue = self.rescue_within_reach()
        if rescue:
            return "R", f"bring {rescue[3].target or 'them'} aboard"
        job = self.day_job_within_reach()
        if job:
            return "R", {"rescue": "bring the stranded crew aboard", "survey": "take the soundings", "salvage": "recover the dispatch case"}[job.kind]
        wreck = self.nearest_shipwreck(230.0)
        if wreck:
            return (None, f"The {wreck.name} has nothing more to give") if wreck.fully_salvaged else ("R", f"look over the wreck of the {wreck.name}")
        if self.nearest_unfound_bottle(175.0):
            return "R", "fish the bottle out"
        site = self.nearest_treasure_shore(230.0)
        if site:
            if site.dug:
                return None, f"{site.island_name}: you have had what was buried here"
            return ("R", f"search the beach of {site.island_name}") if site.map_found else (None, f"{site.island_name} is on no chart you own")
        if self.near_port:
            return "L", f"take a berth at {self.near_port.name}"
        selected = self.selected_vessel_is_available()
        if selected is not None and selected is not self and selected.hull > 0 and (selected in self.fleet or self.distance_between(selected, self) <= HAILING_DISTANCE):
            return "R", f"{'signal' if selected in self.fleet else 'hail'} {selected.name}"
        return self.boat_prompt()

    def boat_prompt(self):
        if self.in_boat():
            ship = self.ship_within_hail()
            beach = "run her up the beach" if self.shore_within_reach() else ""
            if ship is not None:
                return "B", f"go aboard {ship.name}" + (f"   ·   L  {beach}" if beach else "")
            return ("L", beach) if beach else None
        boat = self.boat_on_deck()
        if not boat:
            return None
        if self.ship_is_disabled(self):
            return "B", f"take to the {self.boat_name(boat)}"
        near_reef = self.reef_contact(self.ship_x, self.ship_y, 170.0) is not None
        return ("B", f"lower the {self.boat_name(boat)}") if near_reef or self.lying_off_a_beach() else None

    def help_rect(self):
        px = self.hud.px
        rows = (len(KEY_HELP) + 1) // 2
        box = pygame.Rect(0, 0, *px(452, rows * 23 + 24))
        box.bottomleft = (px(16), self.screen.get_height() - px(16))
        return box

    def draw_help(self):
        hud, px, box = self.hud, self.hud.px, self.help_rect()
        rows = (len(KEY_HELP) + 1) // 2
        self.ui.draw_tag(self.screen, box)
        for index, (key, meaning) in enumerate(KEY_HELP):
            x = box.x + px(14 + (index // rows) * 236)
            y = box.y + px(11 + (index % rows) * 23)
            self.ui.draw_line(self.screen, key, hud.tiny, self.ui.GOLD, (x, y), px(84))
            self.ui.draw_line(self.screen, meaning, hud.tiny, self.ui.CREAM, (x + px(90 if index < rows else 60), y), px(142))

    def message_log_rect(self):
        px = self.hud.px
        bottom = self.help_rect().top - px(12) if self.show_help else self.screen.get_height() - px(18)
        above = self.selected_ship_panel_rect() or self.status_panel_rect()
        top = max(bottom - px(150), above.bottom + px(14))
        return pygame.Rect(px(18), top, min(px(440), self.screen.get_width() // 2 - px(40)), max(0, bottom - top))

    def message_log_lines(self, width):
        return [line for message in self.message_log for line in wrap_text(self.hud.tiny, message, width)]

    def message_log_view(self):
        """(lines, first visible index, index after the last, line height)"""
        area = self.message_log_rect()
        step = self.hud.tiny.get_linesize()
        lines = self.message_log_lines(area.width)
        visible = max(1, area.height // step)
        self.message_log_scroll = max(0, min(self.message_log_scroll, len(lines) - visible))
        last = len(lines) - self.message_log_scroll
        return lines, max(0, last - visible), last, step

    def scroll_message_log(self, amount):
        self.message_log_scroll += int(amount)
        self.message_log_view()

    def draw_message_log(self):
        area = self.message_log_rect()
        if area.height < self.hud.tiny.get_linesize() or not self.message_log:
            return
        lines, first, last, step = self.message_log_view()
        y = area.bottom - (last - first) * step
        for index in range(first, last):
            age = last - 1 - index
            for offset, colour in ((1, (12, 18, 20)), (0, self.ui.CREAM)):
                fade = 255 if self.message_log_scroll else max(90, 255 - age * 32)
                line = self.ui.lettering(self.hud.tiny, lines[index], colour, alpha=fade)
                self.screen.blit(line, (area.x + offset, y + offset))
            y += step

    def draw_toast(self):
        """The latest message, for screens that hide the log."""
        if self.toast_time <= 0.0 or not self.toast:
            return
        text = fit_text_surface(self.small_font, self.toast, self.ui.CREAM, self.screen.get_width() - 80, 30)
        plate = text.get_rect(midbottom=(self.screen.get_width() // 2, self.screen.get_height() - 14)).inflate(32, 14)
        plate.bottom = self.screen.get_height() - 6
        self.ui.draw_tag(self.screen, plate)
        self.screen.blit(text, text.get_rect(center=plate.center))

    def selected_ship_panel_rect(self):
        if self.selected_vessel_is_available() is None:
            return None
        status, px = self.status_panel_rect(), self.hud.px
        return pygame.Rect(status.x, status.bottom + px(14), status.width, px(SHIP_PANEL_HEIGHT))

    def selected_ship_order_buttons(self):
        panel = self.selected_ship_panel_rect()
        if panel is None or self.selected_personal_escort() is None:
            return []
        px = self.hud.px
        orders = (("fight", "Fight"), ("hold_fire", "Hold"), ("gather", "Gather"), ("follow", "Follow"))
        return [
            (order, label, pygame.Rect(panel.x + px(16 + index * 77), panel.bottom - px(38), *px(72, 25)))
            for index, (order, label) in enumerate(orders)
        ]

    def handle_selected_ship_panel_click(self, position):
        panel = self.selected_ship_panel_rect()
        if panel is None or not panel.collidepoint(position):
            return False
        for order, _, rect in self.selected_ship_order_buttons():
            if rect.collidepoint(position):
                self.set_selected_escort_order(order)
                break
        return True

    def selected_ship_details(self, vessel):
        """Everything the ship panel shows, whichever kind of vessel is selected."""
        if vessel is self:
            morale, loyalty = self.crew_state_for()
            return {
                "name": self.player_ship_name, "class": self.current_ship, "heading": self.ship_heading,
                "hull": (self.player_hull, self.player_max_hull), "crew": self.player_crew, "morale": morale, "loyalty": loyalty,
                "allegiance": "Your flagship", "standing": "", "nature": "", "place": "", "order": None,
                "look": self.flagship_look(),
            }
        in_fleet = any(member is vessel for member in self.fleet)
        in_traffic = any(member is vessel for member in self.traffic_ships)
        supporting = bool(getattr(vessel, "mission_support_for", ""))
        role = str(getattr(vessel, "role", "")).replace("_", " ")
        faction = str(getattr(vessel, "faction", "") or FACTION_SETTINGS["DEFAULT_FACTION"])
        dx, dy = vessel.x - self.ship_x, vessel.y - self.ship_y
        standing = "" if in_fleet else "friendly" if self.vessel_is_friendly_to_player(vessel) else (
            "neutral" if self.vessel_is_non_hostile_to_player(vessel) else "hostile")
        return {
            "name": vessel.name, "class": vessel.ship_type, "heading": vessel.heading, "hull": (vessel.hull, vessel.max_hull),
            "crew": int(getattr(vessel, "crew", 0) or ship_crew_limits(vessel.ship_type)[0]),
            "morale": float(getattr(vessel, "crew_morale", 65.0)), "loyalty": float(getattr(vessel, "crew_loyalty", 65.0)),
            "allegiance": ("Sailing with you for now" if supporting else "One of yours") if in_fleet else f"{faction}, {role}" if in_traffic and role else faction,
            "standing": standing, "place": f"{math.hypot(dx, dy) / UNITS_PER_LEAGUE:.1f} leagues {cardinal(math.degrees(math.atan2(dy, dx)))}",
            "nature": "" if in_fleet else describe_attributes(vessel.attributes),
            "order": self.escort_order(vessel) if in_fleet and not supporting else None, "errand": self.order_words(vessel),
            "look": self.vessel_look(vessel, role if in_traffic else faction, in_fleet),
        }

    def draw_selected_ship_panel(self):
        vessel = self.selected_vessel_is_available()
        if vessel is None:
            return
        ui, screen, hud, px = self.ui, self.screen, self.hud, self.hud.px
        details = self.selected_ship_details(vessel)
        panel = self.selected_ship_panel_rect()
        ui.draw_wood(screen, panel)
        left, span = panel.x + px(20), panel.width - px(40)
        ui.draw_line(screen, details["name"], hud.heading, ui.GOLD, (left, panel.y + px(10)), span)
        portrait = pygame.Rect(left, panel.y + px(44), span, px(76))
        pygame.draw.rect(screen, (22, 62, 78), portrait, border_radius=4)
        self.draw_ship_portrait(portrait.inflate(-8, -6), details["look"])
        pygame.draw.rect(screen, ui.BRASS_DARK, portrait, 1, border_radius=4)
        hull, maximum = details["hull"]
        ui.draw_gauge(screen, (left, portrait.bottom + px(7), span, px(12)), hull / max(1.0, maximum),
                      ui.VERDIGRIS if details["standing"] != "hostile" else ui.BLOOD)
        rows = [
            f"{details['class']}  ·  hull {hull:,.0f}/{maximum:,.0f}",
            details["allegiance"] + (f"  ·  {details['standing']}" if details["standing"] else ""),
            sentence_case(details.get("errand", "")) or details["nature"],
            f"Crew {details['crew']:,}  ·  morale {details['morale']:.0f}  ·  loyalty {details['loyalty']:.0f}",
            details["place"],
        ]
        for index, row in enumerate(filter(None, rows)):
            ui.draw_line(screen, row, hud.tiny, ui.CREAM, (left, portrait.bottom + px(23 + index * 21)), span)
        if details["order"] is not None:
            for order, label, rect in self.selected_ship_order_buttons():
                ui.draw_button(screen, rect, label, hud.tiny, selected=order == details["order"])
        elif details["standing"]:
            hint = "R: hail her"
            if details["standing"] == "hostile":
                hint = "Your escorts are on her" if self.fleet_focus_target is vessel else "R: hail her   ·   F: attack her"
            ui.draw_line(screen, hint, hud.tiny, ui.BRASS, (panel.centerx, panel.bottom - px(34)), span, "midtop")

    def draw_ship_portrait(self, area, look):
        """A whole ship under sail, fitted to an area."""
        picture = self.ship_sprites.portrait(look, area.size)
        self.screen.blit(picture, picture.get_rect(center=area.center))
