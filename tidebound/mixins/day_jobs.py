from ..common import *
from .charts import JOB_COLOURS
from ..voyage_calendar import SIMULATION_SECONDS_PER_GAME_DAY

AMBUSH_SPRUNG_AT = 1500.0
WORK_REACH = {"rescue": 145.0, "survey": 145.0, "salvage": 185.0}
FIRST_STAGE = {"bounty": "hunt", "convoy": "escort"}


class DayJobsMixin:
    """Ordinary work from the job boards, from taking it on to being paid for it."""

    def initialise_day_jobs(self):
        self.day_job_offers = {}
        self.active_day_jobs = []
        self.day_job_serial = 1
        self.completed_day_jobs = 0
        self.job_board_selected_ids = set()
        self.day_job_result_open = False
        self.day_job_result_jobs = []
        self.day_job_result_total = 0
        self.day_job_result_port = ""
        self.day_job_result_heading = "Work done"
        self.day_job_refresh_timer = self.rng.uniform(30.0, 48.0)
        self.day_job_pending_changes = {port.name: 0 for port in self.ports}
        for port in self.ports:
            if self.port_service_available("job_board", port):
                self.ensure_day_job_board(port.name)

    @staticmethod
    def day_job_clock(seconds):
        days = max(1, math.ceil(seconds / SIMULATION_SECONDS_PER_GAME_DAY))
        return f"{days} day{'s' if days != 1 else ''}"

    def update_active_day_job_deadlines(self):
        for job in [job for job in self.active_day_jobs if 0.0 < job.deadline_at <= self.world_time]:
            self.pirates = [pirate for pirate in self.pirates if not job.target_event_id or pirate.event_id != job.target_event_id]
            self.lose_day_job(job, "The time agreed has run out.")

    def lose_day_job(self, job, reason):
        self.active_day_jobs.remove(job)
        self.release_mission_company(job.job_id)
        self.add_journal(f"Failed day work: {job.title}. {reason}")
        self.toast_message(f"You have lost this job: {job.title}. {reason}", 6.0)
        self.dispatch_mission_trigger("job_failed", {"name": job.title, "kind": job.kind, "cause": reason})

    def forget_day_jobs_about(self, port_name):
        """A harbour has gone from the chart, and any work to do with it has gone as well."""
        self.day_job_offers.pop(port_name, None)
        for name, offers in self.day_job_offers.items():
            self.day_job_offers[name] = [job for job in offers if job.destination != port_name]
        for job in [job for job in self.active_day_jobs if job.destination == port_name]:
            self.lose_day_job(job, f"There is no such place as {port_name}.")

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
        self.job_board_selected_ids.clear()
        self.open_port_menu("jobs")
        self.toast_message(f"{len(offers)} jobs posted at {self.docked_port}.", 3.0)

    def toggle_day_job_selection(self, index):
        offers = self.day_job_offers.get(self.docked_port, [])
        if not 0 <= index < len(offers):
            return
        job_id = offers[index].job_id
        if job_id in self.job_board_selected_ids:
            self.job_board_selected_ids.remove(job_id)
        else:
            self.job_board_selected_ids.add(job_id)

    def spawn_day_job_bounty_target(self, job):
        if not job.target_event_id or any(getattr(pirate, "event_id", "") == job.target_event_id and not pirate.dead for pirate in self.pirates):
            return
        position = (job.target_x, job.target_y) if job.target_x is not None and job.target_y is not None else None
        if position:
            position = self.find_safe_water_position(*position, clearance=145.0) or position
        if position is None:
            position = self.find_day_job_rescue_position(job.source, job.destination)
        x, y = position
        dx = self.ship_x - x
        dy = self.ship_y - y
        heading = math.degrees(math.atan2(dy, dx))
        ship_type = job.ship_classes[0] if job.ship_classes else self.rng.choice(SHIP_SPAWN_POOLS["day_job_bounty"])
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
        target.give_attributes(attributes_for_role(self.rng, "wanted"))
        target.post = [x, y]
        self.pirates.append(target)
        job.target_x = x
        job.target_y = y
        self.add_journal(f"Bounty accepted: find and sink {job.target_name}. The target is believed to be operating between {job.source} and {job.destination}.")
        self.toast_message(f"{job.target_name} is marked on the chart.", 5.0)

    def accept_selected_day_jobs(self):
        if not self.docked_port or not self.port_service_available("job_board"):
            return
        offers = self.day_job_offers.get(self.docked_port, [])
        selected = [job for job in offers if job.job_id in self.job_board_selected_ids]
        if not selected:
            self.toast_message("Tick one or more jobs before accepting them.", 3.0)
            return
        self.day_job_offers[self.docked_port] = [job for job in offers if job not in selected]
        for job in selected:
            self.accept_day_job(job)
        titles = ", ".join(job.title for job in selected[:3])
        if len(selected) > 3:
            titles += f", and {len(selected) - 3} more"
        self.toast_message(f"Accepted {len(selected)} job(s): {titles}.", 5.0)

    def accept_day_job(self, job):
        allowed = self.day_job_time_limit(job)
        job.stage = FIRST_STAGE.get(job.kind) or (job.kind if job.kind in {*WORK_REACH, "race"} else "deliver")
        job.deadline_at = self.world_time + allowed
        self.active_day_jobs.append(job)
        if job.kind == "bounty":
            self.spawn_day_job_bounty_target(job)
        elif job.kind in {"convoy", "race"}:
            self.send_out_job_ships(job)
        self.add_journal(f"Accepted day work: {job.title}. {job.objective} {'Express deadline' if job.express else 'Deadline'}: {self.day_job_clock(allowed)}.")
        self.dispatch_mission_trigger("job_accepted", {"name": job.title, "kind": job.kind, "port": job.destination, "amount": job.reward})

    def send_out_job_ships(self, job):
        """The merchants who want company, or the captains you are racing. They find their own way."""
        racing = job.kind == "race"
        for ship_class in job.ship_classes:
            ship = self.launch_scripted_ship("", ship_class, "neutral" if racing else "friendly", ["fleeing"], stops=[{"port": job.destination}], role="mail packet" if racing else "merchant")
            ship.mission_id, ship.racing = job.job_id, racing
            job.ships.append(ship.name)
        names = ", ".join(job.ships)
        self.add_journal(f"{'Racing against' if racing else 'In company with'} {names}, for {job.destination}.")

    def convoy_standing(self, job):
        """(how many have arrived, how many are still on their way)."""
        afloat = sum(ship.name not in job.arrived for ship in self.mission_company(job.job_id))
        return len(job.arrived), afloat

    def note_job_ship_arrival(self, ship, final):
        job = next((job for job in self.active_day_jobs if final and job.job_id == getattr(ship, "mission_id", "")), None)
        if job is not None and ship.name not in job.arrived:
            job.arrived.append(ship.name)

    def tend_day_jobs(self):
        """Spring ambushes on convoys, and notice when everybody is in, or nobody is going to be."""
        for job in [job for job in self.active_day_jobs if job.kind == "convoy" and job.stage == "escort"]:
            company = self.mission_company(job.job_id)
            if job.raider_class and any(math.hypot(ship.x - job.target_x, ship.y - job.target_y) < AMBUSH_SPRUNG_AT for ship in company):
                raider = self.launch_scripted_ship("", job.raider_class, "hostile", ["aggressive"], near=(job.target_x, job.target_y))
                raider.scripted, job.raider_class = False, ""
                self.toast_message(f"A strange sail is standing out towards the convoy: {raider.name}.", 5.0)
            arrived, afloat = self.convoy_standing(job)
            if afloat:
                continue
            if arrived:
                job.stage = "deliver"
                self.toast_message(f"The convoy is in: {arrived} of {len(job.ships)}. Put in at {job.destination} to be paid.", 5.0)
            else:
                self.lose_day_job(job, "There is nobody left to escort.")

    def day_job_objective(self, job):
        if job.kind == "rescue" and not job.rescued:
            return f"Find the stranded survivors; press R nearby, then sail to {job.destination}."
        if job.kind == "survey" and job.stage == "survey":
            return f"Reach {job.target_name}; press R to take the soundings, then deliver them to {job.destination}."
        if job.kind == "salvage" and job.stage == "salvage":
            return f"Locate {job.target_name}; press R to recover the dispatch case, then deliver it to {job.destination}."
        if job.kind == "bounty" and job.stage == "hunt":
            return f"Find {job.target_name} and ensure the vessel is sunk. The contract is complete even if another force destroys the target."
        if job.kind == "convoy":
            arrived, afloat = self.convoy_standing(job)
            return f"See them into {job.destination}. {arrived} of {len(job.ships)} are in, and {afloat} {'is' if afloat == 1 else 'are'} still at sea." if job.stage == "escort" else f"They are all in that are coming. Put in at {job.destination} to be paid."
        if job.kind == "race":
            place = self.race_position(job.job_id)
            return f"Be the first to make fast at {job.destination}." + (f" You are {self.ordinal(place[0])} of {place[1]}." if place else "")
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

    def day_job_targets(self):
        """(label, x, y, kind) of wherever each job wants the captain to go next."""
        targets = []
        for job in self.active_day_jobs:
            place = self.day_job_target_position(job) if job.kind in JOB_COLOURS and job.stage != "deliver" else None
            company = self.mission_company(job.job_id) if job.kind == "convoy" and job.stage == "escort" else []
            sailing = next((ship for ship in company if ship.name not in job.arrived), None)
            port = self.ports_by_name.get(job.destination)
            if sailing is not None:
                targets.append((sailing.name, sailing.x, sailing.y, "convoy"))
            elif place:
                targets.append((f"{job.kind.title()} · {job.target_name or job.destination}", *place, job.kind))
            elif port is not None:
                targets.append((job.destination, port.x, port.y, "day_job"))
        return targets

    def day_job_within_reach(self):
        """The nearest job that could be worked from where the ship is lying."""
        near = [
            (distance, index, job) for index, job in enumerate(self.active_day_jobs)
            if job.kind in WORK_REACH and job.stage == job.kind and job.target_x is not None and job.target_y is not None
            and (distance := math.hypot(self.ship_x - job.target_x, self.ship_y - job.target_y)) <= WORK_REACH[job.kind]
        ]
        return min(near)[2] if near else None

    def try_interact_day_job(self):
        job = self.day_job_within_reach()
        if job is None:
            return False
        job.rescued = True
        job.stage = "deliver"
        if job.kind == "rescue":
            self.add_journal(f"Recovered {job.payload}. Take them safely to {job.destination}.")
            self.toast_message(f"The survivors for {job.destination} are aboard. Deliver them safely.", 4.2)
            self.dispatch_mission_trigger("rescued", {"name": job.payload, "count": job.passengers, "amount": job.passengers, "mission": job.title})
        elif job.kind == "survey":
            self.add_journal(f"Completed the soundings at {job.target_name}. Deliver the chart to {job.destination}.")
            self.toast_message(f"You have the soundings. They are wanted at {job.destination}.", 4.5)
        else:
            self.add_journal(f"Recovered {job.payload}. Deliver the dispatch case to {job.destination}.")
            self.toast_message(f"You have the dispatch case. It is wanted at {job.destination}.", 4.5)
        return True

    def draw_day_job_target(self):
        for job in self.active_day_jobs:
            target = self.day_job_target_position(job) if job.kind in JOB_COLOURS and job.stage != "deliver" else None
            if target:
                self.draw_site_marker(*target, JOB_COLOURS[job.kind], f"{job.kind.title()}: {job.target_name or job.destination}")

    def show_day_job_results(self, results, total, location, heading="Work done"):
        self.day_job_result_jobs = list(results)
        self.day_job_result_total = int(total)
        self.day_job_result_port = str(location)
        self.day_job_result_heading = heading
        self.day_job_result_open = True
        if total > 0:
            self.toast_message(f"{heading}: +{total:,} gold", 8.0)
        else:
            self.toast_message(f"{heading}: contract closed without payment.", 8.0)

    def settle_day_job_bounty(self, pirate, by_player, fate="sunk"):
        matched = next((job for job in self.active_day_jobs if job.kind == "bounty" and job.target_event_id and job.target_event_id == getattr(pirate, "event_id", "")), None)
        if matched is None:
            return False
        self.active_day_jobs.remove(matched)
        reward = matched.reward
        self.completed_day_jobs += 1
        self.gold += reward
        if by_player:
            outcome = f"{matched.target_name} was {fate} by your forces. The contract is complete and the bounty has been paid."
            self.add_journal(f"Completed bounty: {matched.target_name}. Earned {reward} gold.")
            self.toast_message(f"{matched.target_name} is {fate}, and {reward:,} gold is yours.", 6.0)
        else:
            outcome = f"{matched.target_name} was {fate} by another force. The contract is complete and the posted bounty has been paid."
            self.add_journal(f"Completed bounty: {matched.target_name} was {fate} by another force. Earned {reward} gold.")
            self.toast_message(f"{matched.target_name} was {fate} by somebody else. The {reward:,} gold is still yours.", 6.0)
        self.dispatch_mission_trigger("job_done", {"name": matched.title, "kind": matched.kind, "amount": reward})
        self.show_day_job_results([{"title": matched.title, "reward": reward, "detail": outcome}], reward, "Open sea", "Bounty settled")
        return True

    def complete_day_job_at_port(self, port):
        here = [job for job in self.active_day_jobs if job.destination == port.name]
        for job in here:
            if job.stage == "escort":
                arrived, afloat = self.convoy_standing(job)
                self.toast_message(f"{afloat} of the convoy {'is' if afloat == 1 else 'are'} still at sea. You will be paid when they are in.", 4.5)
        completed = [job for job in here if job.stage in {"deliver", "race"}]
        if not completed:
            return
        self.active_day_jobs = [job for job in self.active_day_jobs if job not in completed]
        results = []
        for job in completed:
            reward, detail = self.settle_day_job(job, port)
            self.release_mission_company(job.job_id)
            self.add_journal(f"Finished day work: {job.title}. {detail} Earned {reward:,} gold." if reward else f"Day work: {job.title}. {detail}")
            if reward > 0:
                if job.kind != "smuggling":
                    self.reward_day_job_diplomacy(port)
                self.completed_day_jobs += 1
            results.append({"title": job.title, "reward": reward, "detail": detail})
            self.dispatch_mission_trigger("job_done" if reward else "job_failed", {"name": job.title, "kind": job.kind, "port": port.name, "amount": reward})
        total = sum(result["reward"] for result in results)
        self.gold += total
        heading = "Work settled" if any(result["reward"] <= 0 for result in results) else "Work done"
        self.show_day_job_results(results, total, port.name, heading)

    def settle_day_job(self, job, port):
        """(what it pays, what happened) for a job that ends here."""
        if job.kind == "race":
            place = 1 + len(job.arrived)
            return (job.reward, f"First into {port.name}.") if place == 1 else (0, f"{self.ordinal(place).capitalize()} into {port.name}, and there was nothing for that.")
        if job.kind == "convoy":
            arrived = len(job.arrived)
            return round(job.reward * arrived / max(1, len(job.ships))), f"{arrived} of {len(job.ships)} ships came safely into {port.name}."
        if job.kind == "smuggling":
            if self.rng.random() < job.inspection_chance:
                self.adjust_faction_relation(port.faction, -2, "A smuggling attempt was discovered in the harbour.", announce=False)
                return 0, f"Customs discovered {job.payload} at {port.name}. The cargo was confiscated and no payment was made."
            return job.reward, f"The sealed cargo was delivered unnoticed at {port.name}."
        return job.reward, f"Delivered to {port.name}."

    def day_job_notices(self):
        """(what is to be done, how long is left) for each job in hand."""
        notices = []
        for job in self.active_day_jobs[:3]:
            deadline_at = float(job.deadline_at or 0.0)
            left = f"{self.day_job_clock(max(0.0, deadline_at - self.world_time))} left" if deadline_at > 0.0 else ""
            notices.append((self.day_job_label(job), left))
        if len(self.active_day_jobs) > 3:
            notices.append((f"{len(self.active_day_jobs) - 3} more in the log", ""))
        return notices

    def day_job_label(self, job):
        if job.stage == "rescue":
            return f"Survivors, for {job.destination}"
        if job.stage == "hunt":
            return f"Bounty on {job.target_name}"
        if job.stage in {"survey", "salvage"}:
            return f"{'Sound' if job.kind == 'survey' else 'Salvage'} {job.target_name}"
        if job.stage == "escort":
            return f"Convoy to {job.destination}: {len(job.arrived)} of {len(job.ships)} in"
        if job.stage == "race":
            place = self.race_position(job.job_id)
            return f"Race to {job.destination}" + (f": {self.ordinal(place[0])} of {place[1]}" if place else "")
        return f"{job.payload} for {job.destination}"
