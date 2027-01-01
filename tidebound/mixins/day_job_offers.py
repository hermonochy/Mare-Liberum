from ..common import *
from ..contracts import UNITS_PER_LEAGUE, Terms, danger_of, days_allowed, fair_price, rate
from ..voyage_calendar import SIMULATION_SECONDS_PER_GAME_DAY

# How often each kind of work turns up on a board. There is an offer_<kind> method for each.
JOB_KINDS = {"cargo": 16, "letter": 9, "passenger": 16, "rescue": 14, "bounty": 12, "smuggling": 11, "survey": 11, "salvage": 11, "convoy": 9, "race": 6}
CAN_BE_EXPRESS = {"cargo", "letter", "passenger", "smuggling"}
EXPRESS_SHARE = 0.34
AMBUSH_LIKELIHOOD = 0.6
SMUGGLERS_FINE = 1.6


class DayJobOffersMixin:
    """Writes the cards on the job boards, and prices them."""

    def day_job_expiry(self):
        return self.world_time + self.rng.uniform(180.0, 360.0)

    def day_job_terms(self, job):
        """What a job involves, for working out its price and its deadline."""
        source, destination = self.ports_by_name.get(job.source), self.ports_by_name.get(job.destination)
        route = [(port.x, port.y) for port in (source, destination) if port]
        if job.target_x is not None and job.target_y is not None and job.kind != "convoy":
            route.insert(1, (job.target_x, job.target_y))
            if job.kind == "bounty":
                route.pop()
        fights = [(ship_class, ()) for ship_class in job.ship_classes] if job.kind == "bounty" else []
        danger = danger_of(fights) if fights else danger_of([(job.raider_class, ())]) * AMBUSH_LIKELIHOOD if job.raider_class else 0.0
        return Terms(
            leagues=sum(math.dist(start, end) for start, end in zip(route, route[1:])) / UNITS_PER_LEAGUE,
            passengers=job.passengers, tons=job.tons, danger=danger, risk=job.inspection_chance * SMUGGLERS_FINE, fights=len(fights),
            tasks=int(job.kind in {"rescue", "survey", "salvage", "convoy"}), express=job.express or job.kind == "race",
        )

    def day_job_time_limit(self, job):
        """Seconds allowed from the moment a job is taken. Nobody is thrown out of a race for being slow."""
        terms = self.day_job_terms(job)
        if job.kind == "race":
            terms.express = False
        return days_allowed(terms, self.player_ship_stats()["speed"]) * SIMULATION_SECONDS_PER_GAME_DAY

    def make_day_job(self, source_name, kind=None, exclude_destinations=None):
        excluded = {source_name, *(exclude_destinations or ())}
        elsewhere = [port for port in self.known_ports() if port.name != source_name]
        destinations = [port for port in elsewhere if port.name not in excluded] or elsewhere
        source, destination = self.ports_by_name[source_name], self.rng.choice(destinations)
        kind = kind or self.rng.choices(list(JOB_KINDS), weights=list(JOB_KINDS.values()))[0]
        if kind in {"convoy", "race"}:
            destination = min(self.rng.sample(destinations, min(4, len(destinations))), key=lambda port: math.hypot(port.x - source.x, port.y - source.y))
        serial = self.day_job_serial
        self.day_job_serial += 1
        job = DayJob(job_id=f"day_job_{serial}", kind=kind, source=source_name, destination=destination.name, reward=0,
                     expires_at=self.day_job_expiry(), **getattr(self, f"offer_{kind}")(source, destination))
        if kind == "bounty":
            job.target_event_id = f"day_job_bounty_{serial}"
        if kind in CAN_BE_EXPRESS and self.rng.random() < EXPRESS_SHARE:
            job.express = True
            job.offer_text += " The client stresses that this is an express passage; the higher fee is for a direct voyage without unnecessary calls."
        job.reward = fair_price(self.day_job_terms(job), rate("job_share") * self.rng.uniform(0.92, 1.12))
        return job

    def offer_cargo(self, source, destination):
        goods = self.rng.choice(["coffee sacks", "sugar barrels", "indigo crates", "lime casks", "sailcloth bales", "salted fish", "cocoa pods", "copper fittings"])
        amount = self.rng.randint(4, 11)
        title = self.rng.choice(["A Few Honest Barrels", "The Merchant's Shortfall", "Stores Before Sundown", "A Cargo for the Tide"])
        speaker = self.rng.choice(["A merchant's factor", "The quay master", "A warehouse keeper"])
        offer_text = (
            f"{speaker} catches your eye beside the warehouse doors, a ledger tucked beneath one arm. "
            f"\"Captain, I have {amount} lots of {goods} that must reach {destination.name} before the next market. "
            f"Our regular coaster is laid up, and the buyers will not wait. No privateering and no hidden cargo— "
            f"just honest freight for a captain who can keep an appointment. The freight is yours to guard until delivery.\""
        )
        payload = f"{amount} lots of {goods}"
        objective = f"Carry {payload} from {source.name} to {destination.name}."
        return {"title": title, "speaker": speaker, "offer_text": offer_text, "payload": payload, "objective": objective, "tons": amount * 1.5}

    def offer_letter(self, source, destination):
        sender = self.rng.choice(["the parish clerk", "a ship's surgeon", "the harbour pilot", "a retired boatswain", "a merchant's widow", "the schoolmistress"])
        recipient = self.rng.choice(["the customs clerk", "the apothecary", "the parish priest", "the harbour master", "the schoolmistress", "the naval paymaster"])
        title = self.rng.choice(["A Sealed Letter", "News for the Governor", "A Private Reckoning", "The Surgeon’s Packet"])
        speaker = "A local clerk"
        offer_text = (
            f"A local clerk checks the red wax on a small packet before offering it to you. "
            f"\"This is from {sender}, for {recipient} at {destination.name}. Put it directly into their hands, if you please. "
            f"It is not a dangerous letter, captain, but it is private; I would rather it did not take the grand tour "
            f"of every tavern between here and there.\""
        )
        payload = f"a sealed letter for {recipient}"
        objective = f"Deliver {payload} from {source.name} to {destination.name}."
        return {"title": title, "speaker": speaker, "offer_text": offer_text, "payload": payload, "objective": objective}

    def offer_passenger(self, source, destination):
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
        title = self.rng.choice(["Passage for a Passenger", "A Quiet Berth", "The Long Way Home", "Fare Paid in Full"])
        speaker = "A tavern keeper"
        offer_text = (
            f"The tavern keeper brings {passenger} over from a quiet table near the window. {detail} "
            f"\"The fare is paid, and there is room for the luggage. {passenger.capitalize()} needs passage to "
            f"{destination.name}. They ask for a steady berth and a little privacy; I told them you were a captain "
            f"who can bring a passenger into port without making a story of it.\""
        )
        people = 2 if " and " in passenger else 1
        payload = passenger
        objective = f"Carry {passenger} and their belongings safely to {destination.name}."
        return {"title": title, "speaker": speaker, "offer_text": offer_text, "payload": payload, "objective": objective, "passengers": people}

    def offer_rescue(self, source, destination):
        target_x, target_y = self.find_day_job_rescue_position(source.name, destination.name)
        people = self.rng.randint(2, 5)
        rescue_situation = self.rng.choice([
            ("a fishing boat stove in by a sudden squall", "The survivors have little water left, and one has a badly cut arm."),
            ("a coaster's longboat separated from its ship", "The crew have been rowing in circles and are close to exhaustion."),
            ("a family driven from a damaged coastal sloop", "A child is aboard, wrapped in a sail and suffering from the cold."),
            ("two deckhands clinging to a waterlogged launch", "Their vessel foundered on a reef, and the nearest harbour is beyond their rowing strength."),
        ])
        situation, detail = rescue_situation
        title = self.rng.choice(["A Boat Adrift", "Help Beyond the Shoals", "The Living from the Wreck", "No Soul Left Behind"])
        speaker = "A fishing master"
        offer_text = (
            f"A fishing master comes ashore with salt dried white on his sleeves. \"I saw {situation} between "
            f"{source.name} and {destination.name}. There are {people} souls still afloat. {detail} Find them, "
            f"bring them aboard, and put them ashore at {destination.name}. They need a rescue, not a fight.\""
        )
        payload = f"{people} shipwreck survivors"
        objective = f"Find the survivors, bring them aboard with R, then deliver them safely to {destination.name}."
        return {"title": title, "speaker": speaker, "offer_text": offer_text, "payload": payload, "objective": objective, "target_x": target_x, "target_y": target_y, "passengers": people}

    def offer_bounty(self, source, destination):
        target_x, target_y = self.find_day_job_rescue_position(source.name, destination.name)
        target_name = self.rng.choice([
            "The Red Morrow", "The Wasp of Nevis", "The Widow's Due", "The Salt Crow",
            "The Black Pennant", "The Mercy's End", "The Fox's Wake", "The Pale Jackal",
        ])
        ship_class = self.rng.choice(SHIP_SPAWN_POOLS["day_job_bounty"])
        title = self.rng.choice(["A Pirate's Price", "Wanted: No Quarter", "A Name on the Black List", "The Privateer's Due"])
        speaker = "A port magistrate"
        offer_text = (
            f"The magistrate lays a weather-stained broadside on the table. \"The vessel known as {target_name} "
            f"has been preying on coastal traffic. Her captain has ignored all warnings and taken several merchant crews. "
            f"The ship was last reported in the waters between {source.name} and {destination.name}. Sink her and "
            f"bring me proof from the wreck. The Crown will honour the posted bounty if she is destroyed, "
            f"whether by your guns, another captain, a patrol, or the hazards of the sea.\""
        )
        payload = f"the pirate vessel {target_name}"
        objective = f"Find {target_name} and ensure the vessel is sunk."
        return {"title": title, "speaker": speaker, "offer_text": offer_text, "payload": payload, "objective": objective, "target_x": target_x, "target_y": target_y, "target_name": target_name, "ship_classes": [ship_class]}

    def offer_smuggling(self, source, destination):
        contraband = self.rng.choice([
            "untaxed molasses", "unregistered gun flints", "a crate of forbidden pamphlets",
            "counterfeit customs seals", "fine Dutch powder", "unlicensed medicinal spirits",
        ])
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
        return {"title": title, "speaker": speaker, "offer_text": offer_text, "payload": payload, "objective": objective, "inspection_chance": inspection_chance, "tons": 4.0}

    def offer_survey(self, source, destination):
        target_x, target_y = self.find_day_job_rescue_position(source.name, destination.name)
        target_name = self.rng.choice([
            "the outer shoals", "the deep-water passage", "the western soundings",
            "the channel beyond the reef", "the merchant anchorage",
        ])
        title = self.rng.choice(["Soundings for the Admiralty", "A Channel Uncharted", "The Shoals Must Be Marked", "A Chart Worth Trusting"])
        speaker = self.rng.choice(["A harbour pilot", "A chartmaker", "A naval surveyor"])
        offer_text = (
            f"{speaker} spreads a salt-stained chart across the table. Several soundings are missing from the waters "
            f"between {source.name} and {destination.name}. "
            f"\"I need a careful captain to take the lead line out to {target_name}. Keep clear of the reef marks, "
            f"take the readings, and bring the figures to {destination.name}. A good chart keeps more sailors alive "
            f"than a dozen warning bells.\""
        )
        payload = f"survey readings from {target_name}"
        objective = f"Sail to {target_name}, take the soundings with R, then deliver the chart to {destination.name}."
        return {"title": title, "speaker": speaker, "offer_text": offer_text, "payload": payload, "objective": objective, "target_x": target_x, "target_y": target_y, "target_name": target_name}

    def offer_salvage(self, source, destination):
        available_wrecks = [site for site in self.shipwrecks if not site.fully_salvaged]
        if available_wrecks:
            wreck = self.rng.choice(available_wrecks)
            target_x, target_y = wreck.x, wreck.y
            target_name = wreck.name
        else:
            target_x, target_y = self.find_day_job_rescue_position(source.name, destination.name)
            target_name = "a drifting merchant hulk"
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
        return {"title": title, "speaker": speaker, "offer_text": offer_text, "payload": payload, "objective": objective, "target_x": target_x, "target_y": target_y, "target_name": target_name}

    def offer_convoy(self, source, destination):
        classes = [name for name in TRAFFIC_ROLES["merchant"]["types"] if SHIP_CLASSES[name]["cost"] <= 60000] or TRAFFIC_ROLES["merchant"]["types"]
        ship_classes = [self.rng.choice(classes) for _ in range(self.rng.randint(2, 3))]
        target_x, target_y = self.find_day_job_rescue_position(source.name, destination.name)
        raider_class = self.rng.choice(SHIP_SPAWN_POOLS["day_job_bounty"]) if self.rng.random() < AMBUSH_LIKELIHOOD else ""
        count = {2: "two", 3: "three"}[len(ship_classes)]
        title = self.rng.choice(["Company for the Crossing", "The Slow Ships", "Three Masts and No Guns", "Somebody to Hide Behind"])
        speaker = self.rng.choice(["A merchant captain", "An underwriter's clerk", "The master of the convoy"])
        offer_text = (
            f"{speaker} has {count} hats on the table, and moves them about to show you. \"These are my {count} ships. That is {destination.name}. "
            f"This,\" and a saltcellar comes down hard, \"is whoever has been waiting in between. You sail when we sail. "
            f"We know the way, so all you need do is stay near us, and be seen to have guns. You'll be paid at {destination.name} for every ship that gets there.\""
        )
        payload = f"{count} merchantmen"
        objective = f"Stay with the {payload} until they reach {destination.name}, and then put in there to be paid."
        return {"title": title, "speaker": speaker, "offer_text": offer_text, "payload": payload, "objective": objective,
                "target_x": target_x, "target_y": target_y, "ship_classes": ship_classes, "raider_class": raider_class}

    def offer_race(self, source, destination):
        rivals = [self.rng.choice(TRAFFIC_ROLES["mail packet"]["types"]) for _ in range(self.rng.randint(1, 3))]
        entered = {1: "one other captain has", 2: "two other captains have", 3: "three other captains have"}[len(rivals)]
        title = self.rng.choice(["A Wager at the Quay", "First One There", "Nothing for Second", "A Difference of Opinion"])
        speaker = self.rng.choice(["A sailmaker with a grudge", "The landlord of the nearest tavern", "A retired captain"])
        offer_text = (
            f"{speaker} bangs a tin mug on the bar. \"{destination.name}! First captain to tie up at {destination.name} takes the purse, and "
            f"I'm holding the purse. So far {entered} put a name down. Any rig, any course. "
            f"The start is when you leave the harbour. There's nothing for second place except the conversation.\""
        )
        payload = "a wager"
        objective = f"Be the first to make fast at {destination.name}."
        return {"title": title, "speaker": speaker, "offer_text": offer_text, "payload": payload, "objective": objective, "ship_classes": rivals}

    def has_work_to_offer(self, port):
        """A job board is no use without somewhere else to go."""
        return port is not None and len(self.known_ports()) > 1 and self.port_service_available("job_board", port)

    def ensure_day_job_board(self, source_name):
        port = self.ports_by_name.get(source_name)
        if not self.has_work_to_offer(port):
            return []
        first_visit = source_name not in self.day_job_offers
        offers = self.day_job_offers.setdefault(source_name, [])
        if first_visit:
            kinds = list(JOB_KINDS)
            self.rng.shuffle(kinds)
            used_destinations = set()
            for kind in kinds[:self.rng.randint(4, 8)]:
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
                if not self.has_work_to_offer(port):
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
        if not self.has_work_to_offer(port):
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
        for _ in range(add_count):
            job = self.make_day_job(source_name, None, used_destinations)
            offers.append(job)
            used_destinations.add(job.destination)
        self.day_job_pending_changes[source_name] = 0
        valid_ids = {job.job_id for job in offers}
        self.job_board_selected_ids.intersection_update(valid_ids)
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
                if not self.reef_clear_at(x, y, 130.0):
                    continue
                candidates.append((x, y))
        if candidates:
            return self.rng.choice(candidates)
        fallback = (source.x + dx * 0.5, source.y + dy * 0.5)
        return self.find_safe_water_position(*fallback, clearance=130.0) or fallback
