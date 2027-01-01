from functools import partial

from ..common import *
from .. import world_data as world_data_module
from ..mission_expression import compiled_expression
from ..voyage_calendar import SIMULATION_SECONDS_PER_GAME_DAY

VERY_FAR = 1e12

VARIABLES = {
    "gold": lambda game: game.gold,
    "time": lambda game: game.world_time,
    "world_time": lambda game: game.world_time,
    "day": lambda game: int(game.world_time // SIMULATION_SECONDS_PER_GAME_DAY) + 1,
    "hour": lambda game: game.hour_of_day(),
    "weather": lambda game: game.weather_name.lower(),
    "at_sea": lambda game: game.docked_port is None,
    "docked": lambda game: game.docked_port is not None,
    "docked_port": lambda game: game.docked_port or "",
    "region": lambda game: game.current_player_region(),
    "player_name": lambda game: game.player_name,
    "ship_name": lambda game: game.player_ship_name,
    "original_ship": lambda game: game.original_ship_name,
    "ship_class": lambda game: game.current_ship,
    "in_boat": lambda game: bool(game.in_boat()),
    "boat": lambda game: game.boat_on_deck() or "",
    "crew": lambda game: game.player_crew,
    "total_crew": lambda game: game.total_personal_crew(),
    "max_crew": lambda game: game.player_ship_stats()["max_crew"],
    "morale": lambda game: float(game.player_crew_morale),
    "hull": lambda game: game.player_hull,
    "hull_percent": lambda game: 100.0 * game.player_hull / max(1, game.player_max_hull),
    "wind_strength": lambda game: float(game.wind_strength),
    "wind_angle": lambda game: float(game.wind_angle),
    "sail_setting": lambda game: float(game.sail_setting),
    "sail_percent": lambda game: float(game.sail_setting) * 100.0,
    "oars_deployed": lambda game: bool(game.oars_deployed),
    "speed": lambda game: math.hypot(game.ship_vx, game.ship_vy),
    "player_speed": lambda game: math.hypot(game.ship_vx, game.ship_vy),
    "escorts": lambda game: len(game.active_escorts()),
    "fleet": lambda game: len(game.active_escorts()),
    "ships": lambda game: len(game.personal_fleet_entries()) + 1,
    "fleet_power": lambda game: game.player_fleet_power(),
    "jobs": lambda game: game.completed_day_jobs,
    "relics": lambda game: len(game.relics),
    "unique_items": lambda game: len(game.unique_items),
    "cargo_load": lambda game: game.cargo_load(),
    "cargo_free_space": lambda game: game.cargo_free_space(),
    "nearby_ships": lambda game: game.ships_within(1200.0),
    "pursuers": lambda game: len(game.pursuers()),
    "missions_in_hand": lambda game: len(game.missions_in_hand),
    "combat_rating": lambda game: float(game.combat_rating),
    "combat_kills": lambda game: int(game.combat_kills),
    "disabled": lambda game: bool(game.player_disabled),
    "is_disabled": lambda game: bool(game.player_disabled),
    "boarding": lambda game: bool(game.boarding_open),
    "boarding_target": lambda game: str(getattr(game.boarding_target, "name", "")),
    "random": lambda game: game.rng.uniform(0.0, 100.0),
}
ABOUT_THE_PORT = {
    "current_port_faction": lambda port: str(port.faction),
    "current_port_prosperity": lambda port: float(port.local_prosperity),
    "current_port_services": lambda port: tuple(key for key, enabled in (port.services or {}).items() if enabled),
    "current_port_shipyards": lambda port: tuple(world_data_module.PORT_SERVICE_DATA.get(port.name, {}).get("shipyards", [])),
}
WITHOUT_A_PORT = {"current_port_faction": "", "current_port_prosperity": 0.0, "current_port_services": (), "current_port_shipyards": ()}
ABOUT_THE_MISSION = {
    "days_left": lambda game, mission, progress: progress.deadline_remaining / SIMULATION_SECONDS_PER_GAME_DAY,
    "enemies_left": lambda game, mission, progress: game.mission_enemies_left(mission),
    "ships_lost": lambda game, mission, progress: len(progress.lost_ships),
    "ships_arrived": lambda game, mission, progress: len(progress.arrivals),
    "race_place": lambda game, mission, progress: progress.race_place or (game.race_position(mission.mission_id) or (0,))[0],
    "stops_made": lambda game, mission, progress: progress.waypoint_index,
    "all_done": lambda game, mission, progress: progress.returning or game.tasks_are_done(mission, progress),
}
# Each of these is a detail of the event that set a scene off. The last part says what it is when there is none.
ABOUT_THE_EVENT = {
    "event_entity": ("name", ""), "event_ship": ("name", ""), "event_entity_kind": ("entity_kind", ""), "event_entity_id": ("entity_id", ""),
    "event_faction": ("faction", ""), "event_ship_class": ("ship_class", ""), "event_cause": ("cause", ""), "event_port": ("port", ""),
    "event_previous_faction": ("previous_faction", ""), "event_attacker": ("attacker", ""), "event_attacker_faction": ("attacker_faction", ""),
    "event_island": ("island", ""), "event_outfit": ("outfit", ""), "event_good": ("good", ""), "event_order": ("order", ""), "event_helper": ("helper", ""),
    "event_by_player": ("by_player", False), "event_first": ("first", False), "event_won": ("won", False), "event_flagship": ("flagship", False),
    "event_final": ("final", False), "event_prosperity": ("prosperity", 0.0), "event_hull_percent": ("hull_percent", 0.0),
    "event_x": ("x", 0.0), "event_y": ("y", 0.0), "event_amount": ("amount", 0.0), "event_count": ("count", 0.0),
    "event_services": ("services", ()), "event_shipyards": ("shipyards", ()),
}


class ScriptExpressionsMixin:
    """What the conditions in mission scripts can ask about. Everything is looked up only when a condition mentions it."""

    def evaluate_mission_script_expression(self, expression, mission=None):
        variables, functions = self.mission_expression_context()
        with self.speaking_for(mission):
            return bool(compiled_expression(expression).evaluate(variables, functions))

    def mission_expression_context(self):
        if getattr(self, "_expression_context", None) is None:
            variables = {name: partial(look_up, self) for name, look_up in VARIABLES.items()}
            variables.update({name: partial(self.ask_about_port, name) for name in ABOUT_THE_PORT})
            variables.update({name: partial(self.ask_about_mission, name) for name in ABOUT_THE_MISSION})
            variables.update({name: partial(self.ask_about_event, name) for name in ABOUT_THE_EVENT})
            variables["event_name"] = lambda: self.trigger_name()
            variables["event_combat_rating"] = lambda: float(self.trigger_payload().get("combat_rating", self.combat_rating))
            variables["event_previous_combat_rating"] = lambda: float(self.trigger_payload().get("previous", self.combat_rating))
            functions = {name.removeprefix("ask_"): getattr(self, name) for name in dir(type(self)) if name.startswith("ask_") and not name.startswith("ask_about_")}
            aliases = {"var": "variable", "faction_standing": "standing"}
            functions.update({alias: functions[name] for alias, name in aliases.items()})
            self._expression_context = variables, functions
        return self._expression_context

    def ask_about_port(self, name):
        port = self.ports_by_name.get(self.docked_port or "")
        return ABOUT_THE_PORT[name](port) if port else WITHOUT_A_PORT[name]

    def ask_about_mission(self, name):
        mission = self.find_event_mission(self.mission_context_id) if self.mission_context_id else self.tracked_mission()
        progress = self.mission_progress(mission)
        return ABOUT_THE_MISSION[name](self, mission, progress) if progress else 0

    def ask_about_event(self, name):
        key, default = ABOUT_THE_EVENT[name]
        value = self.trigger_payload().get(key, default)
        if isinstance(default, tuple):
            return tuple(str(item) for item in value) if isinstance(value, (list, tuple, set)) else default
        try:
            return type(default)(value)
        except (TypeError, ValueError, OverflowError):
            return default

    def active_escorts(self):
        """The captain's own ships that are in company, and not borrowed or laid up."""
        return [ship for ship in self.fleet if ship.hull > 0 and not ship.sinking and not ship.mission_support_for and not ship.parked_port and not self.is_moored(ship)]

    def ships_within(self, radius, faction=""):
        ships = [*(ship for ship in self.pirates if not ship.dead), *self.traffic_ships]
        return sum(ship.hull > 0 and math.hypot(ship.x - self.ship_x, ship.y - self.ship_y) <= radius and (not faction or ship.faction == faction) for ship in ships)

    def ask_flag(self, key):
        return self.world_flags.get(str(key), False)

    def ask_has_flag(self, key):
        return bool(self.ask_flag(key))

    def ask_variable(self, key, scope="world"):
        return self.script_variable(key, scope)

    def ask_visited(self, port):
        return bool(self.world_flags.get(f"visited_port:{port}", False))

    def ask_visits(self, port):
        return int(self.world_flags.get(f"port_visits:{port}", 0))

    def ask_landed(self, island):
        return bool(self.world_flags.get(f"landed_on:{island}", False))

    def ask_mission(self, title):
        mission = self.find_event_mission(title)
        return self.mission_state(mission) if mission else "missing"

    def ask_has_mission(self, title):
        return self.ask_mission(title) in {"active", "done"}

    def ask_since_mission(self, title):
        """Seconds since a mission was finished."""
        mission = self.find_event_mission(title)
        if mission is None:
            return 0.0
        finished = self.world_flags.get(f"mission_completed_at:{mission.mission_id}")
        if finished is None:
            return 1e9 if self.mission_state(mission) == "done" else 0.0
        return max(0.0, self.world_time - float(finished))

    def ask_objective_done(self, number):
        progress = self.missions_in_hand.get(self.mission_context_id)
        return bool(progress and 0 < int(number) <= len(progress.done) and progress.done[int(number) - 1])

    def ask_objective_count(self, number):
        progress = self.missions_in_hand.get(self.mission_context_id)
        mission, index = self.find_event_mission(self.mission_context_id or ""), int(number) - 1
        return self.objective_standing(mission, progress, index)[0] if progress and 0 <= index < len(mission.objectives) else 0

    def ask_event(self, event_id):
        return self.mission_event_states.get(str(event_id), {}).get("status", "missing")

    def ask_standing(self, faction):
        return self.faction_standing(str(faction))

    def ask_upgrade(self, key):
        return int(self.upgrades.get(str(key), 0))

    def ask_outfit(self, name):
        return self.outfit_is_fitted(str(name))

    def ask_cargo(self, good):
        return self.cargo_quantity(str(good))

    def ask_near_port(self, name, radius=1200.0):
        return self.ask_distance_to_port(name) <= float(radius)

    def ask_distance_to_port(self, name):
        port = self.ports_by_name.get(str(name))
        return math.hypot(port.x - self.ship_x, port.y - self.ship_y) if port else VERY_FAR

    def ask_near_island(self, name, reach=900.0):
        island = self.island_named(name)
        return bool(island and math.dist(island.centre, (self.ship_x, self.ship_y)) <= float(reach))

    def ask_island_known(self, name):
        island = self.island_named(name)
        return bool(self.world_flags.get(f"island_discovered:{name}", False) or island and island.discovered)

    def ask_island(self, name, key):
        island = self.island_named(name)
        return island.properties().get(str(key), False) if island else False

    def ask_near_wreck(self, name):
        wreck = self.wreck_named(str(name))
        return bool(wreck and math.hypot(wreck.x - self.ship_x, wreck.y - self.ship_y) <= 800.0)

    def ask_wreck_known(self, name):
        wreck = self.wreck_named(str(name))
        return bool(wreck and wreck.discovered)

    def ask_ships_nearby(self, radius=1200.0, faction=""):
        return self.ships_within(float(radius), str(faction))

    def ask_ship_afloat(self, name):
        return self.vessel_named(str(name)) is not None

    def ask_ship_disabled(self, name):
        ship = self.vessel_named(str(name))
        return bool(ship and self.ship_is_disabled(ship))

    def ask_ship_distance(self, name, other="player"):
        ship, other = self.vessel_named(str(name)), self.vessel_named(str(other))
        return math.dist(self._battle_target_position(ship), self._battle_target_position(other)) if ship and other else VERY_FAR

    def ask_ship_at(self, name, port, radius=420.0):
        ship, port = self.vessel_named(str(name)), self.ports_by_name.get(str(port))
        return bool(ship and port and math.dist(self._battle_target_position(ship), (port.x, port.y)) <= float(radius))

    def ask_ship_order(self, name):
        ship = self.vessel_named(str(name))
        return getattr(ship, "orders", {}).get("kind", "") if ship else ""

    def ask_arrived(self, name):
        progress = self.missions_in_hand.get(self.mission_context_id)
        return bool(progress and str(name) in progress.arrivals)

    def port_asked_about(self, name):
        return self.ports_by_name.get(str(name or self.docked_port or ""))

    def ask_port_faction(self, name):
        port = self.ports_by_name.get(str(name))
        return port.faction if port else ""

    def ask_port_prosperity(self, name=None):
        port = self.port_asked_about(name)
        return float(port.local_prosperity) if port else 0.0

    def ask_port_has_service(self, service, name=None):
        port = self.port_asked_about(name)
        return bool(port and (port.services or {}).get(str(service), False))

    def ask_port_has_shipyard(self, yard_id, name=None):
        port = self.port_asked_about(name)
        return bool(port) and str(yard_id) in world_data_module.PORT_SERVICE_DATA.get(port.name, {}).get("shipyards", [])

    def ask_shipyard_has_class(self, yard_id, ship_class):
        return str(ship_class) in world_data_module.SHIPYARD_DEFINITIONS.get(str(yard_id), {}).get("ship_classes", [])

    def ask_escort_count(self):
        return len(self.active_escorts())

    def ask_has_ship_class(self, ship_class):
        return self.current_ship == str(ship_class) or any(ship.ship_type == str(ship_class) for ship in self.fleet if ship.hull > 0)

    def ask_entity_exists(self, kind, name):
        return self.find_script_entity(str(kind), str(name)) is not None

    def ask_distance_to_entity(self, kind, name):
        place = self.script_entity_position(self.script_entity_kind(kind), str(name))
        return math.hypot(place[0] - self.ship_x, place[1] - self.ship_y) if place else VERY_FAR

    def script_entity_position(self, kind, name):
        entity = self.find_script_entity(kind, name)
        if kind == "fleet":
            ships = [ship for ship in (*self.pirates, *self.traffic_ships, *self.fleet) if getattr(ship, "fleet_id", "") == name and ship.hull > 0 and not ship.sinking]
            if ships:
                return sum(ship.x for ship in ships) / len(ships), sum(ship.y for ship in ships) / len(ships)
        if entity is None:
            return None
        if kind == "island":
            return entity.centre
        if kind == "reef":
            return float(entity.center_x), float(entity.center_y)
        if isinstance(entity, dict):
            return (float(entity["x"]), float(entity["y"])) if "x" in entity and "y" in entity else None
        return (float(entity.x), float(entity.y)) if hasattr(entity, "x") and hasattr(entity, "y") else None
