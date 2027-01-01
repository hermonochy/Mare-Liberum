"""Words in angle brackets that are filled in when a line is shown, such as <player_name> or <days_left>."""
import math
import re

from .voyage_calendar import SIMULATION_SECONDS_PER_GAME_DAY, format_voyage_day, format_watch

PATTERN = re.compile(r"<([a-z_]+)(?::([^<>]+))?>")


def nearest_port(game):
    port = min(game.known_ports(), key=lambda port: math.hypot(port.x - game.ship_x, port.y - game.ship_y), default=None)
    return port.name if port else "the nearest harbour"


def nearest_island(game):
    found = game.nearest_island(game.ship_x, game.ship_y)
    return found[0].name if found else "the nearest island"


def days_left(game, mission):
    progress = game.mission_progress(mission)
    if progress is None or progress.deadline_remaining <= 0.0:
        return "no"
    return str(math.ceil(progress.deadline_remaining / SIMULATION_SECONDS_PER_GAME_DAY))


def next_stop(game, mission):
    progress = game.mission_progress(mission)
    if mission is None:
        return "the next harbour"
    index = progress.waypoint_index if progress else 0
    return mission.waypoints[index].port if index < len(mission.waypoints) else mission.destination or "the open sea"


def event_detail(game, key):
    return str(game.trigger_payload().get(key, "")) or "somebody"


PLAIN = {
    "player_name": lambda game: game.player_name,
    "captain": lambda game: f"Captain {game.player_name}" if game.player_name != game.DEFAULT_PLAYER_NAME else "Captain",
    "ship": lambda game: game.player_ship_name,
    "flagship": lambda game: game.player_ship_name,
    "original_ship": lambda game: game.original_ship_name,
    "ship_class": lambda game: game.current_ship.lower(),
    "hull_percent": lambda game: f"{100 * game.player_hull / max(1, game.player_max_hull):.0f}",
    "crew_count": lambda game: f"{game.player_crew:,}",
    "max_crew": lambda game: f"{game.player_ship_stats()['max_crew']:,}",
    "total_crew": lambda game: f"{game.total_personal_crew():,}",
    "escort_count": lambda game: str(len(game.personal_fleet_entries())),
    "fleet_count": lambda game: str(len(game.personal_fleet_entries()) + 1),
    "escort_name": lambda game: next((ship.name for _, ship in game.personal_fleet_entries()), "nobody"),
    "boat": lambda game: (game.boat_on_deck() or "boat").lower(),
    "gold": lambda game: f"{game.gold:,}",
    "cargo_load": lambda game: f"{game.cargo_load():.0f}",
    "cargo_space": lambda game: f"{game.cargo_free_space():.0f}",
    "morale": lambda game: f"{game.player_crew_morale:.0f}",
    "combat_rating": lambda game: f"{game.player_combat_rating():.0f}",
    "ships_sunk": lambda game: str(game.combat_kills),
    "jobs_done": lambda game: str(game.completed_day_jobs),
    "current_port": lambda game: game.docked_port or game.last_docked_port or "harbour",
    "last_port": lambda game: game.last_docked_port or "harbour",
    "port_faction": lambda game: getattr(game.ports_by_name.get(game.docked_port or game.last_docked_port), "faction", "nobody"),
    "nearest_port": nearest_port,
    "nearest_island": nearest_island,
    "region": lambda game: game.current_player_region(),
    "date": lambda game: format_voyage_day(game.world_time),
    "hour": lambda game: format_watch(game.hour_of_day()),
    "weather": lambda game: game.weather_name.lower(),
}
ABOUT_A_MISSION = {
    "mission": lambda game, mission: mission.name,
    "source": lambda game, mission: game.mission_origin(mission),
    "destination": lambda game, mission: mission.destination or "wherever it ends",
    "next_stop": next_stop,
    "reward": lambda game, mission: f"{game.mission_reward(mission):,}",
    "days_left": days_left,
    "days_allowed": lambda game, mission: str(game.mission_days_allowed(mission) or "any number of"),
    "passengers": lambda game, mission: str(mission.passengers),
    "battlefield": lambda game, mission: mission.battlefield or "open water",
    "enemy": lambda game, mission: next((ship.name for ship in mission.enemies), "the enemy"),
    "enemies_left": lambda game, mission: str(game.mission_enemies_left(mission)),
    "race_place": lambda game, mission: game.race_place_text(mission),
    "race_leader": lambda game, mission: game.race_leader_name(mission),
}
ABOUT_AN_EVENT = {
    "event_ship": "name", "event_class": "ship_class", "event_port": "port", "event_faction": "faction", "event_island": "island",
    "event_outfit": "outfit", "event_count": "count", "event_good": "good", "event_amount": "amount",
}
WITH_ARGUMENT = {
    "flag": lambda game, key: game.world_flags.get(key, ""),
    "var": lambda game, key: game.script_variable(key),
    "standing": lambda game, key: f"{game.faction_standing(key):+d}",
    "cargo": lambda game, key: game.cargo_quantity(key),
}


def unknown_tokens(text):
    known = PLAIN.keys() | ABOUT_A_MISSION.keys() | ABOUT_AN_EVENT.keys()
    return [match[0] for match in PATTERN.finditer(text) if (match[1] not in WITH_ARGUMENT if match[2] else match[1] not in known)]


def fill_in(text, game, mission=None):
    """Replace every token that means something here, and leave the rest of the line alone."""
    def value(match):
        name, argument = match[1], match[2]
        if argument:
            return str(WITH_ARGUMENT[name](game, argument)) if name in WITH_ARGUMENT else match[0]
        if name in PLAIN:
            return str(PLAIN[name](game))
        if name in ABOUT_AN_EVENT:
            return event_detail(game, ABOUT_AN_EVENT[name])
        if name in ABOUT_A_MISSION and mission is not None:
            return str(ABOUT_A_MISSION[name](game, mission))
        return match[0]
    return PATTERN.sub(value, text) if "<" in text else text
