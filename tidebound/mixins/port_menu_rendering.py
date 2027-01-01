from ..common import *
from ..graphics.wares import paint_ware
from ..port_menu_helpers import REFIT_EFFECTS, boat_qualities, fitting_effects, ship_statistics
from ..port_services import PORT_FACILITY_KEYS, PORT_SERVICE_LABELS
from ..rich_text import curl_quotes

PAGE_TITLES = {
    "overview": "The Harbour", "trade": "Trade and Cargo", "jobs": "Work Going", "shipyard": "Shipyard",
    "outfitter": "Outfitter", "repairs": "Repairs", "fleet": "Fleet Orders", "crew": "The Crew",
    "diplomacy": "Flags and Treaties", "harbourmaster": "Special Jobs", "captain": "Captain's Affairs",
}
CONDITION_LABELS = ((80, "excellent"), (60, "steady"), (40, "uneasy"), (20, "poor"), (0, "mutinous"))


def crew_condition(value):
    return next(label for threshold, label in CONDITION_LABELS if value >= threshold)


class PortMenuRenderingMixin:
    """The harbour's services, laid out as an open ledger."""

    def draw_port_menu(self):
        if not self.port_menu_open or not self.docked_port:
            return
        self.port_menu_sync_ship_selection()
        self.ui.draw_shade(self.screen, 120)
        layout = self.port_menu_layout()
        self.ui.draw_parchment(self.screen, layout["panel"])
        self.draw_port_menu_header(layout)
        for x in (layout["nav"].right + 12, layout["fleet"].x - 12):
            pygame.draw.line(self.screen, self.ui.INK_FADED, (x, layout["nav"].y), (x, layout["nav"].bottom))
        self.draw_port_menu_navigation(layout["nav"])
        self.draw_port_menu_content(layout)
        self.draw_port_menu_fleet(layout["fleet"])
        labels = dict(self.port_menu_actions())
        for action, rect in layout["actions"].items():
            enabled = action != "sell_fitting" or bool(self.port_menu_outfit_sale_plan())
            self.ui.draw_button(self.screen, rect, labels[action], self.tiny_font, enabled=enabled)

    def draw_port_menu_header(self, layout):
        ui, header = self.ui, layout["header"]
        port = self.ports_by_name[self.docked_port]
        standing = self.faction_standing(port.faction)
        name = ui.draw_line(self.screen, port.name, self.title_font, ui.RUBRIC, (header.x + 8, header.y + 2), header.width * 0.52)
        colour = FACTION_COLOURS.get(port.faction, ui.INK)
        flag = (name.right + 16, name.centery - 9)
        pygame.draw.polygon(self.screen, colour, [flag, (flag[0] + 26, flag[1] + 9), (flag[0], flag[1] + 18)])
        ui.draw_line(self.screen, f"{port.region}  ·  {port.faction}, {self.relation_label(standing).lower()} ({standing:+d})", self.italic_font,
                     ui.INK_FADED, (header.x + 10, header.y + 52), header.width * 0.55)
        purse = ui.draw_line(self.screen, format_gold(self.gold), self.font, ui.INK, (header.right - 8, header.y + 8), 200, "topright")
        ui.draw_coin(self.screen, (purse.x - 18, purse.centery + 1), 11)
        escorts = [ship for _, ship in self.personal_fleet_entries() if ship.hull > 0]
        laid_up = sum(1 for ship in escorts if getattr(ship, "parked_port", ""))
        company = f"  ·  {len(escorts) - laid_up} escorts" + (f", {laid_up} laid up" if laid_up else "") if escorts else ""
        ui.draw_line(self.screen, f"Hold {self.cargo_load():.0f}/{self.cargo_capacity():.0f}  ·  Hull {self.player_hull:.0f}/{self.player_max_hull:.0f}{company}",
                     self.tiny_font, ui.INK_FADED, (header.right - 8, header.y + 53), header.width * 0.42, "topright")
        ui.draw_rule(self.screen, header.x, header.right, header.bottom + 6)

    def draw_port_menu_navigation(self, nav):
        ui = self.ui
        ui.draw_line(self.screen, "Ashore", self.heading_font, ui.INK, (nav.x + 5, nav.y + 6), nav.width - 12)
        y = nav.y + 55
        for index, (group, entries) in enumerate(self.port_menu_groups()):
            expanded = index == self.port_menu_nav_group
            centre = (nav.x + 14, y + 16)
            arrow = [(-4, -3), (4, -3), (0, 4)] if expanded else [(-3, -4), (4, 0), (-3, 4)]
            pygame.draw.polygon(self.screen, ui.RUBRIC if expanded else ui.INK_FADED, [(centre[0] + dx, centre[1] + dy) for dx, dy in arrow])
            ui.draw_line(self.screen, group.title(), self.label_font, ui.RUBRIC if expanded else ui.INK_FADED, (nav.x + 27, y + 15), nav.width - 36, "midleft")
            y += 34
            if expanded:
                for page, label in entries:
                    waiting = len(self.special_jobs_here()) if page == "harbourmaster" else 0
                    row = pygame.Rect(nav.x + 12, y, nav.width - 22, 31)
                    self.ui.draw_row(self.screen, row, selected=page == self.port_menu_page)
                    ui.draw_line(self.screen, label, self.tiny_font, ui.INK, (row.x + 10, row.centery), row.width - 48, "midleft")
                    if waiting:
                        ui.draw_line(self.screen, str(waiting), self.tiny_font, ui.RUBRIC, (row.right - 10, row.centery), 30, "midright")
                    y += 34
            y += 6
        ui.draw_line(self.screen, "Esc closes  ·  L casts off", self.map_font, ui.INK_FADED, (nav.centerx, nav.bottom - 6), nav.width - 12, "midbottom")

    def draw_scrolled_lines(self, area, entries, scroll):
        """Draw (text, colour) lines, scrolled by pixels. Returns the furthest scroll and the scroll in use."""
        step = self.small_font.get_linesize() + 1
        maximum = max(0, sum(step if line else step // 2 for line, _ in entries) - area.height)
        scroll = max(0, min(maximum, int(scroll)))
        previous_clip = self.screen.get_clip()
        self.screen.set_clip(area)
        y = area.y - scroll
        for line, colour in entries:
            if line and area.y - step < y < area.bottom:
                font = self.label_font if colour == self.ui.RUBRIC else self.small_font
                self.screen.blit(self.ui.lettering(font, line, colour), (area.x, y))
            y += step if line else step // 2
        self.screen.set_clip(previous_clip)
        if maximum:
            track = pygame.Rect(area.right + 5, area.y, 4, area.height)
            thumb = pygame.Rect(track.x, 0, 4, max(26, round(track.height * area.height / (area.height + maximum))))
            thumb.y = track.y + round((track.height - thumb.height) * scroll / maximum)
            pygame.draw.rect(self.screen, (190, 160, 116), track, border_radius=2)
            pygame.draw.rect(self.screen, self.ui.INK_FADED, thumb, border_radius=2)
        return maximum, scroll

    def port_menu_detail_scroll_step(self):
        return max(32, self.small_font.get_linesize() * 3)

    def wrapped_entries(self, paragraphs, width):
        """Wrap (text, colour) paragraphs, with a gap after each."""
        entries = []
        for text, colour in paragraphs:
            entries.extend((line, colour) for line in wrap_text(self.small_font, curl_quotes(text), width))
            if colour != self.ui.RUBRIC:
                entries.append(("", colour))
        return entries

    def draw_page_text(self, content, paragraphs, bottom):
        area = pygame.Rect(content.x + 10, content.y + 58, content.width - 30, bottom - content.y - 68)
        entries = self.wrapped_entries(paragraphs, area.width - 12)
        self.port_menu_content_scroll_max, self.port_menu_content_scroll = self.draw_scrolled_lines(area, entries, self.port_menu_content_scroll)

    def draw_port_menu_content(self, layout):
        content, page = layout["content"], self.port_menu_page
        self.ui.draw_line(self.screen, PAGE_TITLES.get(page, page.title()), self.heading_font, self.ui.INK, (content.x + 7, content.y + 6), content.width - 18)
        pygame.draw.line(self.screen, self.ui.INK_FADED, (content.x + 6, content.y + 45), (content.right - 6, content.y + 45))
        pages = {
            "overview": self.harbour_overview_paragraphs, "crew": self.crew_page_paragraphs,
            "captain": self.captain_page_paragraphs,
        }
        if page == "overview":
            content = self.draw_port_vista(content)
        if page in pages:
            self.draw_page_text(content, pages[page](), min((rect.top for rect in layout["actions"].values()), default=content.bottom))
        else:
            self.draw_port_menu_catalogue(layout)

    def draw_port_vista(self, content):
        """The whole picture of the place at the head of the page. Returns the space left beneath it."""
        port = self.ports_by_name[self.docked_port]
        names = (port.name, port.faction, "default")
        picture = self.illustration(next((PORT_VISTAS[name] for name in names if name in PORT_VISTAS), ""))
        if picture is None or content.height < 460:
            return content
        scale = min((content.width - 24) / picture.get_width(), content.height * 0.52 / picture.get_height())
        size = (round(picture.get_width() * scale), round(picture.get_height() * scale))
        fitted = self.scene.pictures.get(("vista", id(picture), size), lambda: pygame.transform.smoothscale(picture, size))
        self.screen.blit(fitted, fitted.get_rect(midtop=(content.centerx, content.y + 50)))
        return pygame.Rect(content.x, content.y + size[1] - 2, content.width, content.height - size[1] + 2)

    def harbour_overview_paragraphs(self):
        ink, rubric = self.ui.INK, self.ui.RUBRIC
        port = self.ports_by_name[self.docked_port]
        paragraphs = [(port.description, ink)]
        news = self.news_by_port.get(port.name) if self.port_service_available("harbour_news", port) else None
        if news:
            paragraphs += [("The talk on the quay", rubric), (news, ink)]
        lead = self.next_story_mission()
        if lead:
            here = lead.source == port.name
            paragraphs += [("Your business here" if here else "Your next lead", rubric), (self.mission_lead_text(lead), ink)]
        facilities = [PORT_SERVICE_LABELS[service].lower() for service in PORT_FACILITY_KEYS if self.port_service_available(service, port)]
        battery = f" A battery of {port.cannon_count} guns covers the entrance." if port.cannon_count > 0 else ""
        paragraphs += [
            ("What there is", rubric),
            ((f"You will find {', '.join(facilities)}." if facilities else "Nothing is kept up here. A ship may shelter, and that is all.") + battery, ink),
            (f"Prosperity stands at {self.port_local_prosperity(port):.0f} in the hundred.", self.ui.INK_FADED),
        ]
        return paragraphs

    def crew_page_paragraphs(self):
        ink, faded = self.ui.INK, self.ui.INK_FADED
        ship = self.port_menu_selected_ship()
        owner = None if ship["kind"] == "flagship" else self.fleet[ship["index"]]
        morale = float(self.player_crew_morale if owner is None else getattr(owner, "crew_morale", 65.0))
        loyalty = float(self.player_crew_loyalty if owner is None else getattr(owner, "crew_loyalty", 65.0))
        stats = SHIP_CLASSES[ship["type"]]
        debt = int(self.crew_wage_debt)
        return [
            (f"{ship['name']}, {ship['type']}", self.ui.RUBRIC),
            (f"{ship['crew']:,} hands aboard of a possible {ship['max_crew']:,}. She needs {ship['min_crew']:,} to be worked properly.", ink),
            (f"{ship_rower_count(ship['type'], ship['crew']):,} can row, of {int(stats.get('maximum_rowers', 0)):,} places at the oars.", ink),
            (f"Morale is {crew_condition(morale)} ({morale:.0f}) and loyalty {crew_condition(loyalty)} ({loyalty:.0f}).", ink),
            (f"Wages come to {ship['crew']:,} gold a week for this ship, {self.total_personal_crew():,} for the whole company.", ink),
            (f"You owe {debt:,} gold in back wages, and they know it to the penny.", self.ui.BLOOD) if debt else ("Nobody is owed anything.", faded),
            ("Unpaid wages and heavy losses sour a crew. A voyage that ends well sets them right again.", faded),
            ("Choose another ship on the right to see to her people instead.", faded),
        ]

    def captain_page_paragraphs(self):
        ink, faded = self.ui.INK, self.ui.INK_FADED
        missions = self.active_missions()
        salaries = {name: int(value) for name, value in self.player_salaries.items()}
        paragraphs = [
            *(part for mission in missions for part in ((mission.name, self.ui.RUBRIC), (self.mission_guidance_text(mission), ink))),
            *([] if missions else [("No voyage in hand", self.ui.RUBRIC), ("Your logbook has the loose threads.", ink)]),
            (self.player_ship_name, self.ui.RUBRIC),
            (f"A {self.current_ship.lower()}, {ship_quality_description(self.ship_quality).lower()}, carrying {self.ship_customisation.get('cannon_type', 'Standard Culverins').lower()}.", ink),
            ("The books", self.ui.RUBRIC),
            (f"{self.total_personal_crew():,} gold a week in wages" + (f", with {int(self.crew_wage_debt):,} owing." if self.crew_wage_debt >= 1 else "."), ink),
        ]
        paragraphs += [(f"{name}: {value:+,} gold a month.", ink) for name, value in salaries.items() if value]
        owed = sum(max(0, int(value)) for value in self.player_salary_debt.values())
        if owed:
            paragraphs.append((f"{owed:,} gold in salaries is overdue.", self.ui.BLOOD))
        paragraphs.append((f"Day jobs seen through: {self.completed_day_jobs}. Ships sunk: {self.combat_kills}.", faded))
        return paragraphs

    def draw_port_menu_catalogue(self, layout):
        """Pages made of a list on the left and the details of one entry on the right."""
        page, shelf, detail = self.port_menu_page, layout["list"], layout["detail"]
        items = self.port_menu_current_items()
        if page in {"shipyard", "outfitter"}:
            active = self.port_menu_shipyard_category if page == "shipyard" else self.port_menu_outfitter_category
            for category, rect in self.port_menu_category_rects(layout):
                self.ui.draw_button(self.screen, rect, category, self.map_font, selected=category == active)
        self.ui.draw_well(self.screen, shelf)
        rows = self.port_menu_item_row_rects(shelf, len(items))
        start = max(0, min(self.port_menu_list_scroll, len(items) - len(rows)))
        offers = self.day_job_offers.get(self.docked_port, []) if page == "jobs" else []
        for index, (row, item) in enumerate(zip(rows, items[start:]), start):
            self.ui.draw_row(self.screen, row, selected=index == self.port_menu_selection, alternate=index % 2 == 0)
            if self.port_menu_is_illustrated():
                self.draw_illustrated_row(row, item)
                continue
            marked = page == "jobs" and offers[index].job_id in self.job_board_selected_ids
            name, _, note = item["label"].partition("  ·  ")
            right = row.right - (30 if marked else 9)
            if note:
                right = self.ui.draw_line(self.screen, note, self.map_font, self.ui.INK_FADED, (right, row.centery), row.width * 0.4, "midright").x - 8
            self.ui.draw_line(self.screen, name, self.tiny_font, self.ui.INK, (row.x + 9, row.centery), right - row.x - 9, "midleft")
            if marked:
                self.ui.draw_tick(self.screen, (row.right - 16, row.centery), 14)
        if not items:
            reason = "One promise to a visit is the custom here, and you have made yours. Put to sea, and ask again next time." if page == "harbourmaster" and self.mission_taken_this_call else "There is nothing on this page today."
            self.draw_paragraphs(detail.inflate(-24, -30), [reason], self.italic_font, self.ui.INK_FADED, "topleft")
            return
        index = max(0, min(len(items) - 1, self.port_menu_selection))
        item = items[index]
        self.ui.draw_line(self.screen, item["label"].split("  ·  ")[0], self.heading_font, self.ui.RUBRIC, (detail.x + 10, detail.y + 4), detail.width - 22)
        top = detail.y + 46
        if page == "outfitter":
            top = self.draw_outfit_space(detail, top)
        bottom = min((rect.top for rect in layout["actions"].values()), default=detail.bottom) - 10
        if page == "shipyard":
            top = self.draw_ship_preview(detail, top, item)
        elif page == "outfitter":
            top = self.draw_fitting_preview(detail, top, bottom, item)
        if bottom - top < self.small_font.get_linesize():
            return
        area = pygame.Rect(detail.x + 12, top, detail.width - 30, bottom - top)
        entries = self.wrapped_entries(self.catalogue_paragraphs(page, item, index), area.width - 8)
        self.port_menu_detail_scroll_max, self.port_menu_detail_scroll = self.draw_scrolled_lines(area, entries, self.port_menu_detail_scroll)

    def draw_illustrated_row(self, row, item):
        ui = self.ui
        frame = pygame.Rect(row.x + 5, row.y + 5, 88, row.height - 10)
        self.draw_item_picture(frame, item)
        name, _, price = item["label"].partition("  ·  ")
        left, right = frame.right + 9, row.right - 8
        ui.draw_line(self.screen, name, self.tiny_font, ui.INK, (left, row.y + 3), right - left)
        ui.draw_line(self.screen, item["caption"], self.map_font, ui.INK_FADED, (left, row.y + self.tiny_font.get_linesize()), right - left)
        colour = ui.BLOOD if item.get("cost", 0) > self.gold and price != "fitted" else ui.INK
        tag = ui.draw_line(self.screen, price or "no room", self.tiny_font, colour if price else ui.INK_FADED, (right, row.bottom - 2), 100, "bottomright")
        if price == "fitted":
            ui.draw_tick(self.screen, (tag.x - 12, tag.centery), 12)

    def draw_item_picture(self, frame, item):
        """Whatever a row on the shipyard or outfitter page is selling, fitted to a frame."""
        afloat = item["key"] if item["kind"] == "ship" else item["option"] if item.get("category") == "ships_boat" else None
        if afloat:
            self.ui.draw_water(self.screen, frame)
            self.draw_ship_portrait(frame.inflate(-10, -10), self.ship_look(afloat, allied=True))
            return
        kind, name, details = item["kind"], item.get("key", ""), None
        if kind == "cannon_pair":
            kind, name = "cannon_type", item["cannon_type"]
        elif kind == "customisation":
            kind, name = item["category"], item["option"]
            details = next(options for key, _, options in CUSTOMISATION_CATEGORIES if key == kind)[name]
            if kind == "hull_finish" and details["hull"] is None:
                _, hull, trim, _ = SHIP_LIVERIES[self.player_livery]
                details = {"hull": hull, "trim": trim}
        size = frame.inflate(-8, -6).size
        picture = self.scene.pictures.get((kind, name, size, self.player_livery), lambda: paint_ware(kind, name, details, size))
        self.ui.draw_well(self.screen, frame)
        self.screen.blit(picture, picture.get_rect(center=frame.center))

    def draw_ship_preview(self, detail, top, item):
        """The ship herself, and how she measures up to the one chosen on the right."""
        ui, ship = self.ui, self.port_menu_selected_ship()
        frame = pygame.Rect(detail.x + 12, top, detail.width - 24, max(96, min(210, round(detail.height * 0.27))))
        ui.draw_water(self.screen, frame)
        self.draw_ship_portrait(frame.inflate(-24, -16), self.ship_look(item["key"], allied=True))
        y = frame.bottom + 9
        for name, fraction, other in ship_statistics(item["key"], ship["type"]):
            ui.draw_line(self.screen, name, self.map_font, ui.INK, (frame.x, y + 6), 60, "midleft")
            ui.draw_comparison(self.screen, (frame.x + 66, y, frame.width - 68, 12), fraction, other)
            y += 21
        ui.draw_line(self.screen, f"The notch is your {ship['type'].lower()}", self.map_font, ui.INK_FADED, (frame.right, y - 4), frame.width, "topright")
        return y + 18

    def draw_fitting_preview(self, detail, top, bottom, item):
        """The fitting, your ship as she would look with it, and what it changes."""
        ui, ship = self.ui, self.port_menu_selected_ship()
        fittings = normalise_ship_customisation(ship["customisation"])
        look = {"customisation": fittings, "cannon_upgrade": int(ship["upgrades"].get("cannons", 0)),
                "cannon_loadout": normalise_cannon_loadout(ship.get("cannon_loadout"), ship["type"], fittings["cannon_type"], ship["upgrades"].get("cannons", 0))}
        chips, wearable = [], True
        if item["kind"] == "customisation":
            options = next(options for key, _, options in CUSTOMISATION_CATEGORIES if key == item["category"])
            chips = fitting_effects(item["category"], options[item["option"]], options[fittings[item["category"]]])
            look["customisation"] = {**fittings, item["category"]: item["option"]}
            if item["category"] == "ships_boat":
                chips = [(text, True) for text in boat_qualities(item["option"])]
            elif not chips:
                chips = [("Fitted now" if item["installed"] else "Changes her looks only" if item["category"] != "cannon_mount" else "Guns fore and aft", None)]
        elif item["kind"] == "cannon_pair":
            replaced = CANNON_TYPES[item["source_type"] or fittings["cannon_type"]]
            chips = fitting_effects("cannon_type", CANNON_TYPES[item["cannon_type"]], replaced)
            look["cannon_loadout"] = item["loadout"]
        else:
            chips, wearable = [(REFIT_EFFECTS[item["key"]], True)], item["key"] == "cannons"
            look["cannon_upgrade"] += wearable
        height = max(84, min(200, round((bottom - top) * 0.44)))
        width = detail.width - 24
        frame = pygame.Rect(detail.x + 12, top, round(width * 0.40) if wearable else width, height)
        self.draw_item_picture(frame, item)
        if wearable:
            berth = pygame.Rect(frame.right + 8, top, width - frame.width - 8, height)
            ui.draw_water(self.screen, berth)
            flagship = ship["kind"] == "flagship"
            self.draw_ship_portrait(berth.inflate(-12, -12), self.ship_look(ship["type"], player=flagship, allied=not flagship, **look))
        return ui.draw_chips(self.screen, pygame.Rect(frame.x, frame.bottom + 8, width, bottom - frame.bottom - 8), chips, self.map_font) + 2

    def draw_outfit_space(self, detail, top):
        ship = self.port_menu_selected_ship()
        customisation = normalise_ship_customisation(ship.get("customisation"))
        loadout = normalise_cannon_loadout(ship.get("cannon_loadout"), ship["type"], customisation["cannon_type"], ship["upgrades"].get("cannons", 0))
        capacity = ship_outfit_capacity(ship["type"])
        used = ship_outfit_usage(ship["type"], ship["upgrades"], customisation, loadout)
        cost = ship_weekly_running_cost(ship["type"], ship["upgrades"], customisation, loadout)
        self.ui.draw_gauge(self.screen, (detail.x + 12, top, detail.width - 24, 13), used / max(1.0, capacity), (178, 92, 48) if used > capacity * 0.94 else self.ui.VERDIGRIS)
        self.ui.draw_line(self.screen, f"{used:.1f} of {capacity:.1f} outfit space used  ·  {round(cost):+,} gold a week", self.tiny_font, self.ui.INK_FADED,
                          (detail.x + 12, top + 17), detail.width - 24)
        return top + 48

    def catalogue_paragraphs(self, page, item, index):
        ink, faded = self.ui.INK, self.ui.INK_FADED
        paragraphs = [(item["detail"], ink)] if item.get("detail") and page != "jobs" else []
        if page == "trade":
            good = TRADE_GOODS_BY_ID[item["key"]]
            port, good_id = self.docked_port, item["key"]
            stock = (self.market_record(port, good_id) or {}).get("stock", 0)
            paragraphs += [
                (f"They sell at {self.market_buy_price(port, good_id):,} gold and buy at {self.market_sell_price(port, good_id):,}.", ink),
                (f"{self.market_status(port, good_id)}.", ink),
                (f"{stock:.0f} in the warehouses. You carry {self.cargo_quantity(good_id)}. Each takes {good['space']:.1f} of your hold.", ink),
            ]
            market = self.best_market_for(port, good_id)
            paragraphs.append((f"The factors reckon {market[0]} would pay best: about {market[1]} gold clear on each." if market else "Nowhere would pay you to carry it from here.", faded))
        elif page == "jobs":
            job = self.day_job_offers[self.docked_port][index]
            paragraphs = [(job.offer_text, ink), ("The terms", self.ui.RUBRIC), (f"{self.job_board_detail(job)}.", ink), (f"{job.reward:,} gold on completion.", ink)]
            if job.kind == "smuggling":
                paragraphs.append((f"About {int(job.inspection_chance * 100)} in a hundred that customs will look.", self.ui.BLOOD))
        elif page == "harbourmaster":
            mission = item["mission"]
            paragraphs += [("The voyage", self.ui.RUBRIC), (f"{self.docked_port} {self.mission_route_label(mission)}.", ink)]
            days = self.mission_days_allowed(mission)
            paragraphs.append((f"It pays {self.mission_reward_label(mission)}.", ink))
            if mission.is_battle:
                paragraphs.append(("There will be fighting.", self.ui.BLOOD))
            if mission.passengers:
                paragraphs.append((f"{mission.passengers:.0f} passenger{'s' if mission.passengers != 1 else ''} to find berths for.", ink))
            if days:
                paragraphs.append((f"To be done within {days} days." + (" There is no time to lose." if mission.deadline_mode == "express" else ""), self.ui.BLOOD if mission.deadline_mode == "express" else ink))
            paragraphs += [(f"{'If you can: ' if objective.optional else ''}{objective.describe()}.", faded) for objective in mission.objectives if objective.kind != "kills"]
        elif page == "shipyard":
            paragraphs += [
                ("She joins you as an escort. To take her yourself, drag her to the top of your ships.", faded),
            ]
        elif page == "outfitter":
            plan = self.port_menu_outfit_sale_plan()
            if plan:
                paragraphs.append((f"What is fitted now would fetch {sum(entry['value'] for entry in plan):,} gold.", faded))
            if len(self.port_menu_selected_ships()) > 1:
                paragraphs.append((f"This applies to all {len(self.port_menu_selected_ships())} ships you have chosen, where it fits.", faded))
        elif page == "repairs":
            paragraphs.append((f"The yard asks {item['cost']:,} gold.", ink))
        elif page == "diplomacy":
            economy = self.faction_economy_summary(item["key"])
            paragraphs += [
                (f"They are {self.faction_attitude(item['key']).lower()} towards you ({self.faction_standing(item['key']):+d}).", ink),
                (f"{sum(port.faction == item['key'] for port in self.ports)} harbours, {economy['treasury']:,} gold in the treasury, prosperity {economy['prosperity']:.0f}.", ink),
            ]
        elif page == "fleet":
            ship = self.port_menu_selected_ship()
            berth = ship.get("parked_port")
            state = "This is your flagship." if ship["kind"] == "flagship" else f"She is laid up at {berth} and must be fetched from there." if berth else "She is in commission and sailing with you."
            paragraphs += [
                (f"Standing order: {self.fleet_order.replace('_', ' ')}. Colours: {SHIP_LIVERIES[self.player_livery][0]}.", ink), (state, ink),
                ("Hold Shift and click to choose several ships at once. Laying up and fetching out apply to all of them.", faded),
                ("Sell your flagship and the next ship takes her place.", faded),
            ]
        return paragraphs

    def draw_port_menu_fleet(self, rect):
        ui = self.ui
        records = self.port_menu_ship_records()
        ui.draw_line(self.screen, "Your Ships", self.heading_font, ui.INK, (rect.x + 5, rect.y + 6), rect.width - 100)
        ui.draw_line(self.screen, f"{len(self.port_menu_selected_ships())} of {len(records)} chosen", self.map_font, ui.INK_FADED, (rect.right - 5, rect.y + 16), 110, "topright")
        pygame.draw.line(self.screen, ui.INK_FADED, (rect.x + 4, rect.y + 45), (rect.right - 4, rect.y + 45))
        rows = self.port_menu_ship_row_rects(rect)
        start = max(0, min(self.port_menu_fleet_scroll, len(records) - len(rows)))
        for index, (row, ship) in enumerate(zip(rows, records[start:]), start):
            self.draw_port_menu_ship(row, ship, index)
        selected = self.port_menu_selected_ship()
        actions = self.port_menu_sidebar_action_rects(rect)
        note = f"{selected['name']}: crew {selected['crew']:,} of {selected['max_crew']:,}"
        ui.draw_line(self.screen, note, self.tiny_font, ui.INK_FADED, (rect.x + 10, actions["rename"].y - 28), rect.width - 20)
        for key, label in (("rename", "Rename"), ("refit", "Refit"), ("flagship", "Make flagship"), ("sell", "Sell")):
            enabled = key != "flagship" or (selected["kind"] == "escort" and selected["hull"] > 0)
            ui.draw_button(self.screen, actions[key], label, self.tiny_font, enabled=enabled)
        if self.port_menu_dragging:
            ui.draw_line(self.screen, "Drop her at the top to make her your flagship", self.map_font, ui.RUBRIC, (rect.centerx, rect.y + 38), rect.width - 20, "midtop")

    def draw_port_menu_ship(self, row, ship, index):
        ui, flagship = self.ui, ship["kind"] == "flagship"
        chosen = ship["selection_key"] in self.port_menu_selected_ship_keys
        ui.draw_row(self.screen, row, selected=chosen, alternate=index % 2 == 0, focused=chosen and index - 1 == self.port_menu_ship_selection)
        customisation = normalise_ship_customisation(ship.get("customisation"))
        note_top = row.bottom - 3 - self.map_font.get_linesize()
        name_top = note_top - self.tiny_font.get_linesize() + 6
        portrait = pygame.Rect(row.x + 6, row.y + 5, row.width - 12, name_top - row.y - 4)
        self.draw_ship_portrait(portrait, self.ship_look(
            ship["type"], player=flagship, allied=not flagship, customisation=customisation,
            cannon_loadout=normalise_cannon_loadout(ship.get("cannon_loadout"), ship["type"], customisation["cannon_type"], ship["upgrades"].get("cannons", 0)),
            cannon_upgrade=int(ship["upgrades"].get("cannons", 0)),
        ))
        role = "flagship" if flagship else f"laid up at {ship['parked_port']}" if ship.get("parked_port") else "escort"
        ui.draw_line(self.screen, ship["name"], self.tiny_font, ui.INK, (row.x + 10, name_top), row.width - 20)
        ui.draw_line(self.screen, f"{ship['type']}, {role}", self.map_font, ui.INK_FADED, (row.x + 10, note_top), row.width - 110)
        ui.draw_gauge(self.screen, (row.right - 90, row.y + 68, 80, 10), ship["hull"] / max(1.0, ship["max_hull"]), ui.VERDIGRIS)
