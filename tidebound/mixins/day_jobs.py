from ..common import *


class DayJobsMixin:

    def initialise_day_jobs(self):
        self.day_job_offers = {}
        self.active_day_jobs = []
        self.day_job_serial = 1
        self.completed_day_jobs = 0
        self.job_board_open = False
        self.job_board_selected_index = 0
        self.job_board_selected_ids = set()
        self.day_job_result_open = False
        self.day_job_result_jobs = []
        self.day_job_result_total = 0
        self.day_job_result_port = ""
        self.day_job_result_heading = "DAY WORK COMPLETE"
        self.day_job_refresh_timer = self.rng.uniform(30.0, 48.0)
        self.day_job_pending_changes = {port.name: 0 for port in self.ports}
        for port in self.ports:
            if self.port_service_available("job_board", port):
                self.ensure_day_job_board(port.name)

    @property
    def active_day_job(self):
        return self.active_day_jobs[0] if self.active_day_jobs else None

    def day_job_expiry(self):
        return self.world_time + self.rng.uniform(180.0, 360.0)

    def day_job_route_distance(self, job):
        source = self.ports_by_name.get(job.source)
        destination = self.ports_by_name.get(job.destination)
        if source is None or destination is None:
            return 0.0
        if job.target_x is not None and job.target_y is not None:
            return math.hypot(job.target_x - source.x, job.target_y - source.y) + math.hypot(destination.x - job.target_x, destination.y - job.target_y)
        return math.hypot(destination.x - source.x, destination.y - source.y)

    def day_job_time_limit(self, job):
        distance = self.day_job_route_distance(job)
        stats = self.player_ship_stats()
        top_speed = max(70.0, float(stats.get("speed", 190.0)))
        expected_speed = max(55.0, top_speed * 0.43)
        sailing_time = distance / expected_speed
        if getattr(job, "express", False) and job.kind in {"cargo", "letter", "passenger", "smuggling"}:
            return max(45.0, sailing_time * 1.28 + 12.0)
        return max(75.0, sailing_time * 2.05 + 35.0)

    def day_job_clock(self, seconds):
        seconds = max(0, int(math.ceil(seconds)))
        minutes = seconds // 60
        hours, minutes = divmod(minutes, 60)
        if hours:
            return f"{hours}h {minutes:02d}m"
        return f"{max(1, minutes)}m"

    def update_active_day_job_deadlines(self):
        expired = [job for job in self.active_day_jobs if float(getattr(job, "deadline_at", 0.0) or 0.0) > 0.0 and self.world_time >= job.deadline_at]
        if not expired:
            return
        expired_ids = {job.job_id for job in expired}
        self.active_day_jobs = [job for job in self.active_day_jobs if job.job_id not in expired_ids]
        for job in expired:
            if job.target_event_id:
                self.pirates = [pirate for pirate in self.pirates if getattr(pirate, "event_id", "") != job.target_event_id]
            self.add_journal(f"Failed day work: {job.title}. The agreed delivery time was missed.")
            self.toast_message(f"CONTRACT EXPIRED: {job.title}. No payment was made.", 6.0)


    def make_day_job(self, source_name, kind=None, exclude_destinations=None):
        excluded = set(exclude_destinations or ())
        destinations = [
            port for port in self.ports
            if port.name != source_name and port.name not in excluded
        ]
        if not destinations:
            destinations = [port for port in self.ports if port.name != source_name]
        destination = self.rng.choice(destinations)
        source = self.ports_by_name[source_name]
        distance = math.hypot(destination.x - source.x, destination.y - source.y)
        if kind is None:
            kind = self.rng.choices(
                ["cargo", "letter", "passenger", "rescue", "bounty", "smuggling", "survey", "salvage"],
                weights=[16, 9, 16, 14, 12, 11, 11, 11],
                k=1,
            )[0]
        serial = self.day_job_serial
        self.day_job_serial += 1
        target_x = None
        target_y = None
        target_name = ""
        target_event_id = ""
        inspection_chance = 0.0
        payload = ""
        objective = ""

        if kind == "cargo":
            goods = self.rng.choice(["coffee sacks", "sugar barrels", "indigo crates", "lime casks", "sailcloth bales", "salted fish", "cocoa pods", "copper fittings"])
            amount = self.rng.randint(4, 11)
            reward = 38 + round(distance * 0.004) + self.rng.randint(0, 8)
            title = self.rng.choice(["A Few Honest Barrels", "The Merchant's Shortfall", "Stores Before Sundown", "A Cargo for the Tide"])
            speaker = self.rng.choice(["A merchant's factor", "The quay master", "A warehouse keeper"])
            offer_text = (
                f"{speaker} catches your eye beside the warehouse doors, a ledger tucked beneath one arm. "
                f"\"Captain, I have {amount} lots of {goods} that must reach {destination.name} before the next market. "
                f"Our regular coaster is laid up, and the buyers will not wait. No privateering and no hidden cargo— "
                f"just honest freight for a captain who can keep an appointment. The freight is yours to guard until delivery.\""
            )
            payload = f"{amount} lots of {goods}"
            objective = f"Carry {payload} from {source_name} to {destination.name}."
        elif kind == "letter":
            sender = self.rng.choice(["the parish clerk", "a ship's surgeon", "the harbour pilot", "a retired boatswain", "a merchant's widow", "the schoolmistress"])
            recipient = self.rng.choice(["the customs clerk", "the apothecary", "the parish priest", "the harbour master", "the schoolmistress", "the naval paymaster"])
            reward = 25 + round(distance * 0.003) + self.rng.randint(0, 7)
            title = self.rng.choice(["A Sealed Letter", "News for the Governor", "A Private Reckoning", "The Surgeon’s Packet"])
            speaker = "A local clerk"
            offer_text = (
                f"A local clerk checks the red wax on a small packet before offering it to you. "
                f"\"This is from {sender}, for {recipient} at {destination.name}. Put it directly into their hands, if you please. "
                f"It is not a dangerous letter, captain, but it is private; I would rather it did not take the grand tour "
                f"of every tavern between here and there.\""
            )
            payload = f"a sealed letter for {recipient}"
            objective = f"Deliver {payload} from {source_name} to {destination.name}."
        elif kind == "passenger":
            passenger, detail = self.rng.choice([
                ("a travelling midwife", "She carries a leather case of instruments and asks for a berth away from the powder store."),
                ("a schoolmaster", "He has a trunk of books and promises to keep the young hands occupied with sums and letters."),
                ("a retired boatswain", "His sea chest is small, but he insists on inspecting every line before he trusts a ship."),
                ("a cooper's apprentice", "He is travelling to join his aunt's workshop and has never crossed open water."),
                ("a quiet bookseller", "She carries several locked cases and asks that they remain dry and untouched."),
                ("a young fiddler", "He offers music at supper, provided the weather allows him to keep his instrument out of the spray."),
                ("an injured surveyor", "His leg is splinted, and the harbour surgeon asks you to keep the passage as steady as the sea permits."),
                ("a widowed aunt and her niece", "They have two small chests and request a cabin where the child can sleep undisturbed."),
            ])
            reward = 43 + round(distance * 0.004) + self.rng.randint(0, 9)
            title = self.rng.choice(["Passage for a Passenger", "A Quiet Berth", "The Long Way Home", "Fare Paid in Full"])
            speaker = "A tavern keeper"
            offer_text = (
                f"The tavern keeper brings {passenger} over from a quiet table near the window. {detail} "
                f"\"The fare is paid, and there is room for the luggage. {passenger.capitalize()} needs passage to "
                f"{destination.name}. They ask for a steady berth and a little privacy; I told them you were a captain "
                f"who can bring a passenger into port without making a story of it.\""
            )
            payload = passenger
            objective = f"Carry {passenger} and their belongings safely to {destination.name}."
        elif kind == "rescue":
            target_x, target_y = self.find_day_job_rescue_position(source_name, destination.name)
            people = self.rng.randint(2, 5)
            rescue_situation = self.rng.choice([
                ("a fishing boat stove in by a sudden squall", "The survivors have little water left, and one has a badly cut arm."),
                ("a coaster's longboat separated from its ship", "The crew have been rowing in circles and are close to exhaustion."),
                ("a family driven from a damaged coastal sloop", "A child is aboard, wrapped in a sail and suffering from the cold."),
                ("two deckhands clinging to a waterlogged launch", "Their vessel foundered on a reef, and the nearest harbour is beyond their rowing strength."),
            ])
            situation, detail = rescue_situation
            reward = 58 + round(distance * 0.004) + people * 5 + self.rng.randint(0, 8)
            title = self.rng.choice(["A Boat Adrift", "Help Beyond the Shoals", "The Living from the Wreck", "No Soul Left Behind"])
            speaker = "A fishing master"
            offer_text = (
                f"A fishing master comes ashore with salt dried white on his sleeves. \"I saw {situation} between "
                f"{source_name} and {destination.name}. There are {people} souls still afloat. {detail} Find them, "
                f"bring them aboard, and put them ashore at {destination.name}. They need a rescue, not a fight.\""
            )
            payload = f"{people} shipwreck survivors"
            objective = f"Find the survivors, bring them aboard with R, then deliver them safely to {destination.name}."
        elif kind == "bounty":
            target_x, target_y = self.find_day_job_rescue_position(source_name, destination.name)
            target_name = self.rng.choice([
                "The Red Morrow", "The Wasp of Nevis", "The Widow's Due", "The Salt Crow",
                "The Black Pennant", "The Mercy's End", "The Fox's Wake", "The Pale Jackal",
            ])
            target_event_id = f"day_job_bounty_{serial}"
            reward = 115 + round(distance * 0.007) + self.rng.randint(15, 55)
            title = self.rng.choice(["A Pirate's Price", "Wanted: No Quarter", "A Name on the Black List", "The Privateer's Due"])
            speaker = "A port magistrate"
            offer_text = (
                f"The magistrate lays a weather-stained broadside on the table. \"The vessel known as {target_name} "
                f"has been preying on coastal traffic. Her captain has ignored all warnings and taken several merchant crews. "
                f"The ship was last reported in the waters between {source_name} and {destination.name}. Sink her and "
                f"bring me proof from the wreck. The Crown will honour the posted bounty if she is destroyed, "
                f"whether by your guns, another captain, a patrol, or the hazards of the sea.\""
            )
            payload = f"the pirate vessel {target_name}"
            objective = f"Find {target_name} and ensure the vessel is sunk."
        elif kind == "survey":
            target_x, target_y = self.find_day_job_rescue_position(source_name, destination.name)
            target_name = self.rng.choice([
                "the outer shoals", "the deep-water passage", "the western soundings",
                "the channel beyond the reef", "the merchant anchorage",
            ])
            reward = 66 + round(distance * 0.0045) + self.rng.randint(8, 22)
            title = self.rng.choice(["Soundings for the Admiralty", "A Channel Uncharted", "The Shoals Must Be Marked", "A Chart Worth Trusting"])
            speaker = self.rng.choice(["A harbour pilot", "A chartmaker", "A naval surveyor"])
            offer_text = (
                f"{speaker} spreads a salt-stained chart across the table. Several soundings are missing from the waters "
                f"between {source_name} and {destination.name}. "
                f"\"I need a careful captain to take the lead line out to {target_name}. Keep clear of the reef marks, "
                f"take the readings, and bring the figures to {destination.name}. A good chart keeps more sailors alive "
                f"than a dozen warning bells.\""
            )
            payload = f"survey readings from {target_name}"
            objective = f"Sail to {target_name}, take the soundings with R, then deliver the chart to {destination.name}."
        elif kind == "salvage":
            available_wrecks = [site for site in self.shipwrecks if not site.fully_salvaged]
            if available_wrecks:
                wreck = self.rng.choice(available_wrecks)
                target_x, target_y = wreck.x, wreck.y
                target_name = wreck.name
            else:
                target_x, target_y = self.find_day_job_rescue_position(source_name, destination.name)
                target_name = "a drifting merchant hulk"
            reward = 82 + round(distance * 0.005) + self.rng.randint(12, 30)
            title = self.rng.choice(["A Dispatch in the Deep", "The Wreck's Last Secret", "A Case Beneath the Waves", "Salvage for a Living Heir"])
            speaker = "A shipowner's agent"
            offer_text = (
                f"An agent places a water-warped manifest before you. "
                f"\"The wreck of {target_name} went down with a sealed dispatch case aboard. Its owner is dead, "
                f"but the papers inside may settle several outstanding claims. Find the wreck, recover the case, "
                f"and bring it to {destination.name}. The sea has kept it long enough.\""
            )
            payload = f"the sealed dispatch case from {target_name}"
            objective = f"Locate the wreck of {target_name}, recover the dispatch case with R, and deliver it to {destination.name}."
        else:
            contraband = self.rng.choice([
                "untaxed molasses", "unregistered gun flints", "a crate of forbidden pamphlets",
                "counterfeit customs seals", "fine Dutch powder", "unlicensed medicinal spirits",
            ])
            reward = 92 + round(distance * 0.006) + self.rng.randint(12, 34)
            title = self.rng.choice(["A Cargo Best Left Uncounted", "The Quiet Manifest", "No Questions at the Quay", "A Favour in the Dark"])
            speaker = self.rng.choice(["A discreet warehouse factor", "A tavern broker", "A well-dressed stranger"])
            destination_faction = getattr(destination, "faction", FACTION_SETTINGS["DEFAULT_FACTION"])
            inspection = FACTION_SETTINGS["SMUGGLING_INSPECTION_CHANCES"]
            inspection_chance = inspection["pirate"] if destination_faction == FACTION_SETTINGS["PIRATE_FACTION"] else inspection["naval"] if destination_faction in FACTION_SETTINGS["NAVAL_FACTIONS"] else inspection["default"]
            offer_text = (
                f"\"I have {contraband} that must reach "
                f"{destination.name}. The manifest will call it ordinary stores. Do not open the sealed cases, do not "
                f"let them be searched, and do not volunteer your business to the harbour watch. The fee is generous "
                f"because an inspection would be expensive for us both.\""
            )
            payload = contraband
            objective = f"Carry the sealed {contraband} to {destination.name} without allowing the harbour watch to discover it."

        express = kind in {"cargo", "letter", "passenger", "smuggling"} and self.rng.random() < 0.34
        distance_factor = 0.84 + min(1.0, distance / 9000.0) * 0.52
        reward = round(reward * distance_factor * (1.32 if express else 1.0))
        if express:
            offer_text += " The client stresses that this is an express passage; the higher fee is for a direct voyage without unnecessary calls."

        job = DayJob(
            job_id=f"day_job_{serial}",
            kind=kind,
            title=title,
            source=source_name,
            destination=destination.name,
            reward=int(reward),
            speaker=speaker,
            offer_text=offer_text,
            payload=payload,
            objective=objective,
            target_x=target_x,
            target_y=target_y,
            expires_at=self.day_job_expiry(),
            target_name=target_name,
            target_event_id=target_event_id,
            inspection_chance=inspection_chance,
            express=express,
        )
        return job

    def ensure_day_job_board(self, source_name):
        port = self.ports_by_name.get(source_name)
        if port is None or not self.port_service_available("job_board", port):
            return []
        first_visit = source_name not in self.day_job_offers
        offers = self.day_job_offers.setdefault(source_name, [])
        if first_visit:
            initial_count = self.rng.randint(4, 8)
            kinds = ["cargo", "letter", "passenger", "rescue", "bounty", "smuggling", "survey", "salvage"]
            self.rng.shuffle(kinds)
            used_destinations = set()
            for index in range(initial_count):
                kind = kinds[index % len(kinds)]
                job = self.make_day_job(source_name, kind, used_destinations)
                offers.append(job)
                used_destinations.add(job.destination)
        return offers

    def expire_day_job_offers(self, source_name):
        offers = self.day_job_offers.get(source_name, [])
        retained = []
        for job in offers:
            if float(getattr(job, "expires_at", 0.0) or 0.0) <= 0.0:
                job.expires_at = self.day_job_expiry()
            if self.world_time < job.expires_at:
                retained.append(job)
            else:
                self.job_board_selected_ids.discard(job.job_id)
        offers[:] = retained
        self.day_job_offers[source_name] = offers
        return offers

    def update_day_job_boards(self, dt):
        if self.docked_port:
            return
        self.day_job_refresh_timer = max(0.0, self.day_job_refresh_timer - dt)
        while self.day_job_refresh_timer <= 0.0:
            self.day_job_refresh_timer += self.rng.uniform(35.0, 55.0)
            for port in self.ports:
                if not self.port_service_available("job_board", port):
                    continue
                port_name = port.name
                offers = self.day_job_offers.get(port_name, [])
                pending = int(self.day_job_pending_changes.get(port_name, 0))
                projected_count = len(offers) + pending
                if projected_count <= DAY_JOB_BOARD_MIN_SIZE:
                    pending += 1
                elif projected_count >= DAY_JOB_BOARD_MAX_SIZE:
                    pending -= 1
                else:
                    pending += 1 if self.rng.random() < 0.5 else -1
                self.day_job_pending_changes[port_name] = pending

    def refresh_day_job_board_on_docking(self, source_name):
        port = self.ports_by_name.get(source_name)
        if port is None or not self.port_service_available("job_board", port):
            return []
        offers = self.ensure_day_job_board(source_name)
        self.expire_day_job_offers(source_name)
        current_count = len(offers)
        pending = int(self.day_job_pending_changes.get(source_name, 0))
        target_count = max(DAY_JOB_BOARD_MIN_SIZE, min(DAY_JOB_BOARD_MAX_SIZE, current_count + pending))
        if target_count == current_count and current_count > 0:
            target_count = current_count
            remove_count = self.rng.randint(1, min(2, current_count))
        else:
            remove_count = max(0, current_count - target_count)
        if remove_count:
            removed = self.rng.sample(list(offers), min(remove_count, len(offers)))
            for job in removed:
                offers.remove(job)
                self.job_board_selected_ids.discard(job.job_id)
        add_count = max(0, target_count - len(offers))
        used_destinations = {job.destination for job in offers}
        kinds = ["cargo", "letter", "passenger", "rescue", "bounty", "smuggling", "survey", "salvage"]
        for _ in range(add_count):
            kind = self.rng.choices(kinds, weights=[16, 9, 16, 14, 12, 11, 11, 11], k=1)[0]
            job = self.make_day_job(source_name, kind, used_destinations)
            offers.append(job)
            used_destinations.add(job.destination)
        self.day_job_pending_changes[source_name] = 0
        valid_ids = {job.job_id for job in offers}
        self.job_board_selected_ids.intersection_update(valid_ids)
        self.job_board_selected_index = min(self.job_board_selected_index, max(0, len(offers) - 1))
        if getattr(self, "port_menu_page", None) == "jobs":
            self.port_menu_selection = min(self.port_menu_selection, max(0, len(offers) - 1))
        return offers

    def find_day_job_rescue_position(self, source_name, destination_name):
        source = self.ports_by_name[source_name]
        destination = self.ports_by_name[destination_name]
        dx = destination.x - source.x
        dy = destination.y - source.y
        length = max(1.0, math.hypot(dx, dy))
        perpendicular = (-dy / length, dx / length)
        candidates = []
        polygons = self.land + [site.polygon for site in self.treasure_sites]
        for fraction in (0.28, 0.38, 0.48, 0.58, 0.68, 0.76):
            base_x = source.x + dx * fraction
            base_y = source.y + dy * fraction
            for offset in (0, 170, -170, 330, -330, 500, -500, 720, -720):
                x = base_x + perpendicular[0] * offset
                y = base_y + perpendicular[1] * offset
                if not (80.0 < x < WORLD_WIDTH - 80.0 and 80.0 < y < WORLD_HEIGHT - 80.0):
                    continue
                if any(point_in_polygon((x, y), polygon) for polygon in polygons):
                    continue
                if any(math.hypot(x - port.x, y - port.y) < 330 for port in self.ports):
                    continue
                if hasattr(self, "reef_clear_at") and not self.reef_clear_at(x, y, 130.0):
                    continue
                candidates.append((x, y))
        if candidates:
            return self.rng.choice(candidates)
        fallback = (source.x + dx * 0.5, source.y + dy * 0.5)
        if hasattr(self, "find_safe_water_position"):
            safe = self.find_safe_water_position(*fallback, clearance=130.0)
            if safe:
                return safe
        return fallback

    def open_day_job_board(self):
        if not self.intro_mission_completed():
            self.toast_message("Complete the harbour introduction before taking other harbour work.", 4.5)
            return
        if not self.docked_port:
            self.toast_message("The harbour job board is ashore. Make fast at a port first.", 3.0)
            return
        if not self.port_service_available("job_board"):
            self.toast_message(f"There is no job board at {self.docked_port}.", 3.2)
            return
        offers = self.ensure_day_job_board(self.docked_port)
        if hasattr(self, "open_port_menu"):
            self.job_board_selected_ids.clear()
            self.open_port_menu("jobs")
            self.toast_message(f"{len(offers)} harbour jobs are currently posted at {self.docked_port}.", 3.0)
            return
        self.job_board_selected_ids.clear()
        self.job_board_selected_index = 0
        self.job_board_open = True
        self.toast_message(f"{len(offers)} harbour jobs are currently posted at {self.docked_port}. Select any number to take aboard.", 4.0)

    def job_board_layout(self):
        width, height = self.screen.get_size()
        panel_width = min(930, width - 48)
        panel_height = min(660, height - 40)
        panel = pygame.Rect((width - panel_width) // 2, (height - panel_height) // 2, panel_width, panel_height)
        offers = self.day_job_offers.get(self.docked_port, [])
        visible_count = max(1, min(DAY_JOB_BOARD_MAX_SIZE, len(offers)))
        row_stride = min(58, max(24, (panel_height - 247) // visible_count))
        row_height = max(20, row_stride - 4)
        rows_top = panel.y + 122
        rows = [pygame.Rect(panel.x + 28, rows_top + index * row_stride, panel.width - 56, row_height) for index in range(visible_count)]
        button_y = panel.bottom - 66
        accept = pygame.Rect(panel.right - 260, button_y, 224, 42)
        close = pygame.Rect(panel.x + 36, button_y, 170, 42)
        return panel, rows, accept, close

    def handle_day_job_board_click(self, position):
        offers = self.day_job_offers.get(self.docked_port, [])
        panel, rows, accept_rect, close_rect = self.job_board_layout()
        if accept_rect.collidepoint(position):
            self.accept_selected_day_jobs()
            return True
        if close_rect.collidepoint(position) or not panel.collidepoint(position):
            self.close_day_job_board()
            return True
        for index, row in enumerate(rows[:len(offers)]):
            if row.collidepoint(position):
                self.job_board_selected_index = index
                self.toggle_day_job_selection(index)
                return True
        return True

    def toggle_day_job_selection(self, index):
        offers = self.day_job_offers.get(self.docked_port, [])
        if not 0 <= index < len(offers):
            return
        job_id = offers[index].job_id
        if job_id in self.job_board_selected_ids:
            self.job_board_selected_ids.remove(job_id)
        else:
            self.job_board_selected_ids.add(job_id)

    def close_day_job_board(self):
        self.job_board_open = False
        self.job_board_selected_ids.clear()

    def spawn_day_job_bounty_target(self, job):
        if not job.target_event_id or any(getattr(pirate, "event_id", "") == job.target_event_id and not pirate.dead for pirate in self.pirates):
            return
        position = (job.target_x, job.target_y) if job.target_x is not None and job.target_y is not None else None
        if position and hasattr(self, "find_safe_water_position"):
            position = self.find_safe_water_position(*position, clearance=145.0) or position
        if position is None:
            position = self.find_day_job_rescue_position(job.source, job.destination)
        x, y = position
        dx = self.ship_x - x
        dy = self.ship_y - y
        heading = math.degrees(math.atan2(dy, dx))
        ship_type = self.rng.choice(SHIP_SPAWN_POOLS["day_job_bounty"])
        stats = SHIP_CLASSES[ship_type]
        quality = roll_ship_quality(self.rng)
        hull = max(6, int(round(stats["hull"] / 20.0 * ship_hull_quality(quality))))
        target = PirateShip(
            job.target_name or "The Wanted Vessel",
            x,
            y,
            heading,
            hull=hull,
            max_hull=hull,
            wander=self.rng.random() * 6.0,
            mission_id=job.job_id,
            objective_target=True,
            ship_type=ship_type,
            player_attitude="hostile",
            npc_target_name="__player__",
            event_id=job.target_event_id,
            gun_count=min(10, max_broadside_guns(ship_type)),
            reload_seconds=float(stats["reload"]),
            cannon_type=roll_npc_cannon_type(self.rng, ship_type, FACTION_SETTINGS["PIRATE_FACTION"]),
            quality=quality,
            faction=FACTION_SETTINGS["PIRATE_FACTION"],
        )
        target.player_attitude = "hostile"
        self.pirates.append(target)
        job.target_x = x
        job.target_y = y
        self.add_journal(f"Bounty accepted: find and sink {job.target_name}. The target is believed to be operating between {job.source} and {job.destination}.")
        self.toast_message(f"BOUNTY TARGET SIGHTED ON THE CHART: {job.target_name} is somewhere at sea.", 5.0)

    def accept_selected_day_jobs(self):
        if not self.docked_port or not self.port_service_available("job_board"):
            self.close_day_job_board()
            return
        offers = self.day_job_offers.get(self.docked_port, [])
        selected = [job for job in offers if job.job_id in self.job_board_selected_ids]
        if not selected:
            self.toast_message("Tick one or more jobs before accepting them.", 3.0)
            return
        for job in selected:
            if job.kind == "bounty":
                job.stage = "hunt"
                self.spawn_day_job_bounty_target(job)
            elif job.kind in {"rescue", "survey", "salvage"}:
                job.stage = job.kind
            else:
                job.stage = "deliver"
            job.deadline_at = self.world_time + self.day_job_time_limit(job)
            self.active_day_jobs.append(job)
            deadline_label = self.day_job_clock(job.deadline_at - self.world_time)
            urgency = " Express deadline" if job.express else " Deadline"
            self.add_journal(f"Accepted day work: {job.title}. {job.objective}{urgency}: {deadline_label}.")
        selected_ids = {job.job_id for job in selected}
        self.day_job_offers[self.docked_port] = [job for job in offers if job.job_id not in selected_ids]
        titles = ", ".join(job.title for job in selected[:3])
        if len(selected) > 3:
            titles += f", and {len(selected) - 3} more"
        self.close_day_job_board()
        self.toast_message(f"Accepted {len(selected)} job(s): {titles}.", 5.0)

    def accept_day_job(self):
        offers = self.day_job_offers.get(self.docked_port, []) if self.docked_port else []
        if offers and not self.job_board_selected_ids:
            self.job_board_selected_ids.add(offers[0].job_id)
        self.accept_selected_day_jobs()

    def day_job_objective(self, job=None):
        job = job or self.active_day_job
        if not job:
            return "No day work accepted."
        if job.kind == "rescue" and not job.rescued:
            return f"Find the stranded survivors; press R nearby, then sail to {job.destination}."
        if job.kind == "survey" and job.stage == "survey":
            return f"Reach {job.target_name}; press R to take the soundings, then deliver them to {job.destination}."
        if job.kind == "salvage" and job.stage == "salvage":
            return f"Locate {job.target_name}; press R to recover the dispatch case, then deliver it to {job.destination}."
        if job.kind == "bounty" and job.stage == "hunt":
            return f"Find {job.target_name} and ensure the vessel is sunk. The contract is complete even if another force destroys the target."
        if job.kind == "smuggling":
            return f"Deliver the sealed {job.payload} to {job.destination} and avoid a customs inspection."
        return f"Deliver {job.payload} to {job.destination}."

    def day_job_target_position(self, job):
        if job.kind == "bounty" and job.target_event_id:
            target = next((pirate for pirate in self.pirates
                           if getattr(pirate, "event_id", "") == job.target_event_id
                           and not pirate.dead and pirate.hull > 0), None)
            if target is not None:
                return target.x, target.y
        if job.target_x is not None and job.target_y is not None:
            return job.target_x, job.target_y
        return None

    def day_job_rescue_distance(self, job=None):
        if job is not None:
            if job.kind != "rescue" or job.rescued or job.target_x is None:
                return float("inf")
            return math.hypot(self.ship_x - job.target_x, self.ship_y - job.target_y)
        distances = [
            self.day_job_rescue_distance(active)
            for active in self.active_day_jobs
            if active.kind == "rescue" and not active.rescued
        ]
        return min(distances, default=float("inf"))

    def try_interact_day_job(self):
        candidates = [
            job for job in self.active_day_jobs
            if job.kind in {"rescue", "survey", "salvage"}
            and job.stage in {"rescue", "survey", "salvage"}
            and job.target_x is not None and job.target_y is not None
        ]
        candidates.sort(key=lambda job: math.hypot(self.ship_x - job.target_x, self.ship_y - job.target_y))
        for job in candidates:
            distance = math.hypot(self.ship_x - job.target_x, self.ship_y - job.target_y)
            interaction_range = 185.0 if job.kind == "salvage" else 145.0
            if distance > interaction_range:
                continue
            job.rescued = True
            job.stage = "deliver"
            if job.kind == "rescue":
                self.add_journal(f"Recovered {job.payload}. Take them safely to {job.destination}.")
                self.toast_message(f"The survivors for {job.destination} are aboard. Deliver them safely.", 4.2)
            elif job.kind == "survey":
                self.add_journal(f"Completed the soundings at {job.target_name}. Deliver the chart to {job.destination}.")
                self.toast_message(f"SURVEY COMPLETE: readings secured. Return to {job.destination}.", 4.5)
            else:
                self.add_journal(f"Recovered {job.payload}. Deliver the dispatch case to {job.destination}.")
                self.toast_message(f"SALVAGE RECOVERED: dispatch case secured. Return to {job.destination}.", 4.5)
            return True
        return False

    def draw_day_job_target(self):
        for job in self.active_day_jobs:
            target_position = self.day_job_target_position(job) if job.kind in {"rescue", "bounty", "survey", "salvage"} else None
            if target_position and job.stage in {"rescue", "hunt", "survey", "salvage"}:
                center = self.world_to_screen(*target_position)
                colour = {"rescue": (244, 211, 142), "bounty": (231, 100, 78), "survey": (105, 193, 211), "salvage": (196, 167, 118)}[job.kind]
                pygame.draw.circle(self.screen, colour, center, max(12, int(18 * self.camera_zoom)), 2)
                pygame.draw.line(self.screen, (246, 224, 180), (center[0] - 18, center[1] + 5), (center[0] + 18, center[1] + 5), max(2, int(3 * self.camera_zoom)))
                pygame.draw.line(self.screen, (225, 235, 226), (center[0], center[1] + 4), (center[0], center[1] - 19), max(2, int(2 * self.camera_zoom)))
                pygame.draw.polygon(self.screen, (173, 57, 42), [center, (center[0] + 15, center[1] - 15), (center[0], center[1] - 12)])
                if self.camera_zoom > 0.55:
                    marker_name = "RESCUE" if job.kind == "rescue" else "BOUNTY"
                    label = fit_text_surface(self.tiny_font, f"{marker_name}: {job.target_name or job.destination.upper()}", (255, 235, 191), 260, 20)
                    rect = label.get_rect(center=(center[0], center[1] - 34)).clamp(self.screen.get_rect())
                    pygame.draw.rect(self.screen, (40, 30, 22), rect.inflate(10, 5), border_radius=3)
                    self.screen.blit(label, rect)
            elif job.stage == "deliver":
                port = self.ports_by_name.get(job.destination)
                if port:
                    sx, sy = self.world_to_screen(port.x, port.y)
                    if -45 <= sx <= self.screen.get_width() + 45 and -45 <= sy <= self.screen.get_height() + 45:
                        pygame.draw.circle(self.screen, (238, 197, 119), (sx, sy), max(8, int(12 * self.camera_zoom)), 2)

    def show_day_job_results(self, results, total, location, heading="DAY WORK COMPLETE"):
        self.day_job_result_jobs = list(results)
        self.day_job_result_total = int(total)
        self.day_job_result_port = str(location)
        self.day_job_result_heading = heading
        self.day_job_result_open = True
        if total > 0:
            self.toast_message(f"{heading}: +{total:,} gold", 8.0)
        else:
            self.toast_message(f"{heading}: contract closed without payment.", 8.0)

    def settle_day_job_bounty(self, pirate, by_player):
        matched = next((job for job in self.active_day_jobs if job.kind == "bounty" and job.target_event_id and job.target_event_id == getattr(pirate, "event_id", "")), None)
        if matched is None:
            return False
        self.active_day_jobs.remove(matched)
        reward = matched.reward
        self.completed_day_jobs += 1
        self.gold += reward
        if by_player:
            outcome = f"{matched.target_name} was sunk by your forces. The contract is complete and the bounty has been paid."
            self.add_journal(f"Completed bounty: {matched.target_name}. Earned {reward} gold.")
            self.toast_message(f"BOUNTY PAID: {matched.target_name}  ·  +{reward:,} gold", 6.0)
        else:
            outcome = f"{matched.target_name} was destroyed by another force. The contract is complete and the posted bounty has been paid."
            self.add_journal(f"Completed bounty: {matched.target_name} was sunk by another force. Earned {reward} gold.")
            self.toast_message(f"BOUNTY COMPLETE: {matched.target_name} destroyed  ·  +{reward:,} gold", 6.0)
        self.show_day_job_results([{"title": matched.title, "reward": reward, "detail": outcome}], reward, "Open sea", "BOUNTY SETTLED")
        return True

    def complete_day_job_at_port(self, port):
        completed = [job for job in self.active_day_jobs if job.stage == "deliver" and job.destination == port.name]
        if not completed:
            return
        self.active_day_jobs = [job for job in self.active_day_jobs if job not in completed]
        total_reward = 0
        results = []
        for job in completed:
            reward = int(job.reward)
            detail = f"Delivered to {port.name}."
            if job.kind == "smuggling":
                if self.rng.random() < float(getattr(job, "inspection_chance", 0.18)):
                    reward = 0
                    detail = f"Customs discovered {job.payload} at {port.name}. The cargo was confiscated and no payment was made."
                    self.add_journal(f"Smuggling contract failed at {port.name}: customs confiscated {job.payload}.")
                    if hasattr(self, "adjust_faction_relation"):
                        self.adjust_faction_relation(getattr(port, "faction", FACTION_SETTINGS["DEFAULT_FACTION"]), -2, "A smuggling attempt was discovered in the harbour.", announce=False)
                else:
                    detail = f"The sealed cargo was delivered unnoticed at {port.name}."
                    self.add_journal(f"Completed smuggling contract: delivered {job.payload} to {port.name}. Earned {reward} gold.")
            else:
                self.add_journal(f"Completed day work: {job.title}. Earned {reward} gold at {port.name}.")
            if reward > 0:
                if job.kind != "smuggling":
                    self.reward_day_job_diplomacy(port)
                self.completed_day_jobs += 1
            total_reward += reward
            results.append({"title": job.title, "reward": reward, "detail": detail})
        self.gold += total_reward
        heading = "DAY WORK SETTLED" if any(result["reward"] <= 0 for result in results) else "DAY WORK COMPLETE"
        self.show_day_job_results(results, total_reward, port.name, heading)

    def day_job_hud_texts(self):
        lines = []
        for job in self.active_day_jobs[:3]:
            deadline_at = float(getattr(job, "deadline_at", 0.0) or 0.0)
            remaining = max(0.0, deadline_at - self.world_time) if deadline_at > 0.0 else 0.0
            deadline = self.day_job_clock(remaining) if deadline_at > 0.0 else ""
            if job.kind == "rescue" and job.stage == "rescue":
                label = f"RESCUE: FIND SURVIVORS → {job.destination.upper()}"
            elif job.kind == "bounty" and job.stage == "hunt":
                label = f"BOUNTY: {job.target_name.upper()}  |  {job.reward}g"
            elif job.kind == "survey" and job.stage == "survey":
                label = f"SURVEY: {job.target_name.upper()}  |  PRESS R NEARBY"
            elif job.kind == "salvage" and job.stage == "salvage":
                label = f"SALVAGE: {job.target_name.upper()}  |  PRESS R NEARBY"
            else:
                kind = {
                    "cargo": "CARGO", "letter": "LETTER", "passenger": "PASSENGER",
                    "rescue": "RESCUED CREW", "smuggling": "SMUGGLING",
                    "survey": "SURVEY CHART", "salvage": "SALVAGE CASE",
                }.get(job.kind, "DELIVERY")
                label = f"{kind} → {job.destination.upper()}  |  {job.reward}g"
            if deadline:
                urgency = "EXPRESS · " if getattr(job, "express", False) else ""
                label += f"  |  {urgency}{deadline} LEFT"
            lines.append(label)
        if len(self.active_day_jobs) > 3:
            lines.append(f"...and {len(self.active_day_jobs) - 3} more active jobs")
        return lines

    def day_job_hud_text(self):
        lines = self.day_job_hud_texts()
        return "  •  ".join(lines[:2]) if lines else None
