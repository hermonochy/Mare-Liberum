from ..common import *
from ..mission_expression import MissionExpressionError
from .charts import JOB_COLOURS

SITE_REACH = 160.0
EXPLORING_DISTANCE = 900.0


class ObjectivesMixin:
    """Keeps the tally of what each mission has asked for, and notices when it is all done."""

    def objective_standing(self, mission, progress, index):
        """(how much there is, how much is wanted) for one objective."""
        objective = mission.objectives[index]
        if progress.done[index]:
            return objective.count, objective.count
        look_up = getattr(self, f"look_up_{objective.kind}", None)
        if look_up is None:
            return progress.counts[index], objective.count
        return look_up(objective, mission, progress)

    def look_up_gold(self, objective, *_):
        return self.gold, objective.count

    def look_up_ships(self, objective, *_):
        return len(self.personal_fleet_entries()) + (not self.in_boat()), objective.count

    def look_up_own_ship(self, objective, *_):
        classes = [self.current_ship, *(ship.ship_type for _, ship in self.personal_fleet_entries())]
        return sum(name in objective.names for name in classes), objective.count

    def look_up_outfit(self, objective, *_):
        return int(any(self.outfit_is_fitted(name) for name in objective.names)), 1

    def outfit_is_fitted(self, name):
        """Whether the flagship has a fitting, by its name or, for refits such as cannons or rudder, by its key."""
        return name in self.ship_customisation.values() or name in self.cannon_loadout or self.upgrades.get(name.casefold(), 0) > 0

    def look_up_cargo(self, objective, *_):
        good = next((good["id"] for good in TRADE_GOODS if objective.target.casefold() in {good["id"].casefold(), good["name"].casefold()}), objective.target)
        return self.cargo_quantity(good), objective.count

    def look_up_crew(self, objective, *_):
        return self.player_crew, objective.count

    def look_up_combat_rating(self, objective, *_):
        return self.player_combat_rating(), objective.count

    def look_up_standing(self, objective, *_):
        return self.faction_standing(objective.target), objective.count

    def look_up_explore(self, objective, *_):
        island = self.island_named(objective.target)
        return int(bool(island and math.dist(island.centre, (self.ship_x, self.ship_y)) <= EXPLORING_DISTANCE and not self.docked_port)), 1

    def look_up_discover(self, objective, *_):
        island = self.island_named(objective.target)
        return int(bool(island and island.discovered)), 1

    def look_up_reach(self, objective, *_):
        return int(objective.x is not None and math.hypot(objective.x * WORLD_SCALE - self.ship_x, objective.y * WORLD_SCALE - self.ship_y) <= SITE_REACH * 2), 1

    def look_up_salvage(self, objective, *_):
        wreck = self.wreck_named(objective.target)
        return int(bool(wreck and wreck.fully_salvaged)), 1

    def look_up_discover_wreck(self, objective, *_):
        wreck = self.wreck_named(objective.target)
        return int(bool(wreck and wreck.discovered)), 1

    def look_up_world_event(self, objective, *_):
        return int(self.mission_event_states.get(objective.target, {}).get("status") == "completed"), 1

    def look_up_when(self, objective, mission, _):
        try:
            return int(self.evaluate_mission_script_expression(objective.target, mission)), 1
        except MissionExpressionError as error:
            self.add_journal(f"Mission '{mission.title}' has an invalid objective: {error}")
            return 0, 1

    def look_up_race(self, objective, mission, progress):
        return int(progress.race_place == 1), 1

    def wreck_named(self, name):
        return next((wreck for wreck in self.shipwrecks if name in {wreck.wreck_id, wreck.name}), None)

    def count_towards_objectives(self, event_name, payload):
        """Add an event to every tally it belongs to."""
        for mission in self.active_missions():
            progress = self.mission_progress(mission)
            for index, objective in enumerate(mission.objectives):
                if objective.event != event_name or progress.done[index] or not self.objective_is_next(mission, progress, index):
                    continue
                if objective.counts(payload):
                    progress.counts[index] += float(payload.get("amount", 1) or 1) if objective.kind in {"buy", "sell", "rescue"} else 1.0
            if event_name in {"destroyed", "boarding_captured"}:
                self.note_ship_lost(mission, progress, str(payload.get("name", "")))

    def note_ship_lost(self, mission, progress, name):
        """A ship that was to be seen safely in is gone. If too few are left, so is the contract."""
        charge = next((objective for objective in mission.objectives if objective.kind == "arrive" and name in objective.names), None)
        if charge is None or name in progress.lost_ships or name in progress.arrivals:
            return
        progress.lost_ships.append(name)
        self.play_scene(mission, "ship_lost", context={"name": "ship_lost", "payload": {"name": name}})
        afloat = len(charge.names) - sum(ship in progress.lost_ships for ship in charge.names)
        if afloat < charge.count and not charge.optional:
            self.fail_mission(mission, f"{name} was lost, and she was in your charge.")

    def objective_is_next(self, mission, progress, index):
        return not mission.ordered or all(progress.done[:index])

    def check_objectives(self, mission):
        """Tick off whatever has been done since last time. Once everything is, the captain reports or is paid."""
        progress = self.mission_progress(mission)
        if progress is None or progress.completion_started or not mission.objectives:
            return
        for index, objective in enumerate(mission.objectives):
            if progress.done[index] or not self.objective_is_next(mission, progress, index):
                continue
            have, wanted = self.objective_standing(mission, progress, index)
            if have >= wanted:
                self.finish_objective(mission, progress, index)
        if not progress.returning and self.tasks_are_done(mission, progress):
            self.finish_tasks(mission, progress)

    def finish_objective(self, mission, progress, index):
        progress.done[index] = True
        objective = mission.objectives[index]
        if len(mission.objectives) > 1 or objective.kind not in {"explore", "salvage", "kills"}:
            self.add_journal(f"{mission.name}: {objective.describe()}. Done.")
            if len(mission.objectives) > 1:
                self.toast_message(f"Done: {objective.describe()}.", 4.5)
        self.play_scene(mission, f"objective_{index + 1}")
        self.dispatch_mission_trigger("objective_done", {"mission": mission.title, "number": index + 1, "name": objective.describe()})

    def tasks_are_done(self, mission, progress):
        return all(done or objective.optional for done, objective in zip(progress.done, mission.objectives))

    def finish_tasks(self, mission, progress):
        self.play_scene(mission, "objectives_done")
        if mission.destination and (mission.is_battle or mission.sections.get("visit")):
            progress.returning = True
            if mission.is_battle and len(mission.objectives) == 1:
                self.toast_message(f"That is the last of them. Make for {mission.destination}.", 8.0)
            else:
                self.toast_message(f"{mission.name}: everything is done. Make for {mission.destination}.", 8.0)
            self.add_journal(f"{mission.name}: everything asked for is done. Report to {mission.destination}.")
            return
        progress.completion_started = True
        self.play_scene(mission, "complete", continuation={"action": "complete_mission", "mission_id": mission.mission_id})

    def objective_position(self, mission, progress, index):
        """(label, x, y, kind) of the place an objective has to be done, if it has one."""
        objective = mission.objectives[index]
        if objective.kind == "kills":
            if mission.battlefield_x is not None and mission.battlefield_y is not None:
                return mission.battlefield, mission.battlefield_x, mission.battlefield_y, "battlefield"
            return None
        if objective.kind in {"explore", "discover", "land"}:
            island = self.island_named(objective.target)
            return (island.name, *island.centre, "island") if island and (island.charted or objective.kind == "explore") else None
        if objective.kind in {"salvage", "discover_wreck"}:
            wreck = self.wreck_named(objective.target)
            return (wreck.name, wreck.x, wreck.y, "wreck") if wreck else None
        if objective.x is not None:
            return objective.target or "the place", objective.x * WORLD_SCALE, objective.y * WORLD_SCALE, "site"
        if objective.kind == "visit_port":
            port = self.ports_by_name.get(objective.target)
            return (port.name, port.x, port.y, "port") if port else None
        if objective.kind in {"destroy", "capture", "board", "disable", "hail", "repair"}:
            ship = next((ship for ship in (*self.pirates, *self.traffic_ships, *self.fleet) if ship.name in objective.names and ship.hull > 0), None)
            return (ship.name, ship.x, ship.y, "ship") if ship else None
        if objective.kind == "arrive":
            ship = next((ship for ship in (*self.traffic_ships, *self.fleet) if ship.name in objective.names and ship.name not in progress.arrivals and ship.hull > 0), None)
            return (ship.name, ship.x, ship.y, "ship") if ship else None
        return None

    def rescue_sites(self):
        """(mission, progress, index, objective) for everybody in the water that a mission wants picked up."""
        for mission in self.active_missions():
            progress = self.mission_progress(mission)
            for index, objective in enumerate(mission.objectives):
                if objective.kind == "rescue" and objective.x is not None and not progress.done[index] and self.objective_is_next(mission, progress, index):
                    yield mission, progress, index, objective

    def rescue_within_reach(self):
        return next((site for site in self.rescue_sites()
                     if math.hypot(site[3].x * WORLD_SCALE - self.ship_x, site[3].y * WORLD_SCALE - self.ship_y) <= SITE_REACH), None)

    def rescue_for_mission(self):
        site = self.rescue_within_reach()
        if site is None:
            return False
        mission, _, _, objective = site
        who = objective.target or "The survivors"
        self.toast_message(f"{sentence_case(who)}: all aboard.", 4.5)
        self.dispatch_mission_trigger("rescued", {"name": objective.target, "count": int(objective.count), "amount": objective.count, "mission": mission.title})
        self.check_objectives(mission)
        return True

    def draw_mission_sites(self):
        for _, _, _, objective in self.rescue_sites():
            self.draw_site_marker(objective.x * WORLD_SCALE, objective.y * WORLD_SCALE, JOB_COLOURS["rescue"], objective.target or "Survivors")

    def draw_site_marker(self, x, y, colour, label):
        """A flag on a bobbing buoy, with its name over it."""
        if not self.world_point_visible(x, y, 40.0):
            return
        x, y = self.world_to_screen(x, y)
        y += round(math.sin(pygame.time.get_ticks() / 420.0) * 3)
        pygame.draw.circle(self.screen, colour, (x, y), max(14, round(20 * self.camera_zoom)), 2)
        pygame.draw.line(self.screen, (60, 40, 24), (x, y + 6), (x, y - 24), 3)
        pygame.draw.polygon(self.screen, colour, [(x + 1, y - 24), (x + 20, y - 17), (x + 1, y - 10)])
        self.draw_world_label(label, (x, y - 44), text_color=(255, 230, 180), max_width=280, priority=0)
