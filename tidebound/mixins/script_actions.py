from ..common import *
from ..voyage_calendar import SIMULATION_SECONDS_PER_GAME_DAY


class ScriptActionsMixin:
    """Carries out the commands in script_actions.py. Each method is named after its command, and says whether it worked."""

    def perform_script_action(self, action, mission=None):
        if getattr(self, f"script_{action['type']}")(action, mission):
            return True
        self.add_journal(f"A mission asked for something that could not be done: {action['type']} {' '.join(str(value) for key, value in action.items() if key != 'type' and value)}.")
        return False

    def script_mission(self, title, mission):
        return self.find_event_mission(title) if title else mission

    def script_order(self, action, mission):
        ships = self.ships_answering_to(action["who"], mission)
        return any([self.give_orders(ship, action["order"], stops=self.scaled_stops(action.get("stops", ())), other=action.get("ship", ""), pace=action["pace"])
                    for ship in ships])

    @staticmethod
    def scaled_stops(stops):
        """Places in scripts use the same units as world.mare."""
        return [stop if "port" in stop else {"x": stop["x"] * WORLD_SCALE, "y": stop["y"] * WORLD_SCALE} for stop in stops]

    def script_set_pace(self, action, mission):
        ships = self.ships_answering_to(action["who"], mission)
        for ship in ships:
            ship.attributes = [attribute for attribute in ship.attributes if attribute not in {"urgent", "leisurely"}]
            if action["pace"] != "steady":
                ship.attributes.append(action["pace"])
            ship.orders.pop("pace", None)
        return bool(ships)

    def script_set_attitude(self, action, mission):
        ships = self.ships_answering_to(action["who"], mission)
        for ship in ships:
            self.change_attitude(ship, action["attitude"])
        return bool(ships)

    def change_attitude(self, ship, attitude):
        """Make a ship friendly, neutral or hostile, and have her forget anything that says otherwise."""
        if ship in self.fleet:
            return
        ship.player_attitude = attitude
        ship.player_provoked = attitude == "hostile"
        if isinstance(ship, TrafficShip):
            ship.hostile_to_player = attitude == "hostile"
            ship.combat_target_name = ""
        else:
            ship.npc_target_name = ""
            ship.attributes = [attribute for attribute in ship.attributes if attribute != "hunting" or attitude == "hostile"]
        ship.attitude_settled = attitude != "hostile"

    def script_spawn_ship(self, action, mission):
        near = None
        if action.get("at"):
            near = tuple(value * WORLD_SCALE for value in action["at"])
        elif action["near"] in self.ports_by_name:
            layout = self.harbour_layouts[action["near"]]
            port = self.ports_by_name[action["near"]]
            near = (port.shore_x + layout.axis[0] * (layout.end_distance + 260.0), port.shore_y + layout.axis[1] * (layout.end_distance + 260.0))
        vessel = self.launch_scripted_ship(action["name"], action["ship_class"], action["attitude"], action["attributes"],
                                           stops=self.scaled_stops(action["stops"]), near=near, faction=action["faction"])
        if mission is not None and mission.mission_id in self.missions_in_hand:
            vessel.mission_id = mission.mission_id
        return True

    def script_disable_ship(self, action, mission):
        ship = self.vessel_named(action["ship"])
        if ship is self:
            self.player_hull = self.crippled_hull(self.player_max_hull)
        elif ship is not None:
            ship.hull = self.crippled_hull(ship.max_hull)
        if ship is None:
            return False
        self.update_ship_disabled_state(ship)
        return True

    def script_sink_ship(self, action, mission):
        ship = self.vessel_named(action["ship"])
        if ship is None or ship is self:
            return False
        return self.start_ship_sinking(ship, "the story")

    def script_restore_ship(self, action, mission):
        ship = self.vessel_named(action["ship"])
        if ship is not None:
            self.repair_in_yard(ship)
        return ship is not None

    def script_give_ship(self, action, mission):
        self.add_ship_to_fleet(action["ship_class"], self.unused_ship_name(action["name"]))
        return True

    def script_take_ship(self, action, mission):
        before = len(self.fleet)
        self.fleet = [ship for ship in self.fleet if ship.name != action["ship"]]
        return len(self.fleet) < before

    def script_rename_ship(self, action, mission):
        ship = self.vessel_named(action["ship"])
        if ship is not None:
            self.rename_vessel(ship, action["name"])
        return ship is not None

    def script_fit_outfit(self, action, mission):
        """Fit something to the flagship, whatever it costs and whether or not there is room."""
        name = action["outfit"]
        category = next((key for key, _, options in CUSTOMISATION_CATEGORIES if name in options), None)
        if category is None:
            return False
        self.ship_customisation = normalise_ship_customisation({**self.ship_customisation, category: name})
        if category == "cannon_type":
            self.cannon_loadout = default_cannon_loadout(self.current_ship, name, self.upgrades["cannons"])
        self.player_hull = min(self.player_ship_stats()["hull"], self.player_hull)
        self.note_outfit(name, self.player_ship_name)
        return True

    def script_start_mission(self, action, mission):
        wanted = self.find_event_mission(action["mission"])
        if wanted is None or wanted.mission_id in self.missions_in_hand:
            return False
        self.take_on_mission(wanted)
        self.play_scene(wanted, "accept")
        return True

    def script_complete_mission(self, action, mission):
        wanted = self.script_mission(action["mission"], mission)
        progress = self.mission_progress(wanted)
        if progress is None or progress.completion_started:
            return False
        progress.completion_started = True
        self.play_scene(wanted, "complete", continuation={"action": "complete_mission", "mission_id": wanted.mission_id})
        return True

    def script_fail_mission(self, action, mission):
        wanted = self.script_mission(action["mission"], mission)
        return self.fail_mission(wanted, "It went wrong.")

    def script_complete_objective(self, action, mission):
        progress, index = self.mission_progress(mission), int(action["amount"]) - 1
        if progress is None or not 0 <= index < len(progress.done):
            return False
        if not progress.done[index]:
            self.finish_objective(mission, progress, index)
        return True

    def script_set_deadline(self, action, mission):
        progress = self.mission_progress(mission)
        if progress is not None:
            progress.deadline_remaining = progress.deadline_total = max(0.0, float(action["amount"])) * SIMULATION_SECONDS_PER_GAME_DAY
            progress.warnings_given = 0
        return progress is not None

    def script_extend_deadline(self, action, mission):
        progress = self.mission_progress(mission)
        if progress is None or progress.deadline_remaining <= 0.0:
            return False
        progress.deadline_remaining = max(1.0, progress.deadline_remaining + float(action["amount"]) * SIMULATION_SECONDS_PER_GAME_DAY)
        progress.warnings_given = 0
        return True

    def script_hide_island(self, action, mission):
        island = self.island_named(action["island"])
        if island is not None:
            island.hidden, island.discovered = True, False
            self.world_flags.pop(f"island_discovered:{island.name}", None)
        return island is not None

    def script_discover_island(self, action, mission):
        island = self.island_named(action["island"])
        return island is not None and (self.discover_island(island) or True)

    def script_pass_days(self, action, mission):
        """Let time go by: the calendar moves on, and so does every deadline."""
        seconds = max(0.0, float(action["amount"])) * SIMULATION_SECONDS_PER_GAME_DAY
        self.world_time += seconds
        for other in self.active_missions():
            progress = self.mission_progress(other)
            if progress.deadline_remaining > 0.0:
                progress.deadline_remaining = max(1.0, progress.deadline_remaining - seconds)
        return True

    def script_damage_ship(self, action, mission):
        """Take this many parts in a hundred off the flagship's hull, though never the last of it."""
        self.player_hull = max(1.0, self.player_hull - self.player_max_hull * float(action["amount"]) / 100.0)
        self.update_ship_disabled_state(self)
        return True

    def script_move_flagship(self, action, mission):
        place = self.find_safe_water_position(action["x"] * WORLD_SCALE, action["y"] * WORLD_SCALE)
        if place is None or self.docked_port:
            return False
        dx, dy = place[0] - self.ship_x, place[1] - self.ship_y
        self.ship_x, self.ship_y = place
        self.ship_vx = self.ship_vy = 0.0
        for escort in self.active_escorts():
            escort.x, escort.y = self.find_safe_water_position(escort.x + dx, escort.y + dy) or place
        self.recenter_camera()
        return True

    def script_set_weather(self, action, mission):
        self.weather_name, self.weather_change_timer = action["weather"], float(action["seconds"])
        return True

    def script_set_player_name(self, action, mission):
        self.player_name = self.clean_player_name(action["name"])
        return True

    def script_play_scene(self, action, mission):
        return mission is not None and self.play_scene(mission, action["scene"])
