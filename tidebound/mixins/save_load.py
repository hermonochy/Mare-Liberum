import json
import os
import re
from dataclasses import asdict, fields
from datetime import datetime
from pathlib import Path

from .. import world_data
from ..common import *
from ..port_services import DERELICT_FACTION, is_derelict_name
from ..user_paths import legacy_save_files_for_world, legacy_settings_path, user_saves_root, user_settings_path


# Saves made before ships had attributes described mission ships in these words instead.
OLD_BEHAVIOURS = {
    "aggressive": ["aggressive", "hunting"], "cowardly": ["fighting", "fleeing"],
    "escort": ["fighting", "escort"], "bounty": ["aggressive", "bounty"],
}


def known_fields(kind, entry):
    names = {item.name for item in fields(kind)}
    return {key: value for key, value in entry.items() if key in names}


class SaveLoadMixin:
    def settings_path(self):
        return user_settings_path()

    def load_user_settings(self):
        self.text_scale = DEFAULT_TEXT_SCALE
        self.effects_volume = DEFAULT_EFFECTS_VOLUME
        self.ambience_volume = DEFAULT_AMBIENCE_VOLUME
        self.auto_slowdown_under_attack = True
        self.show_help = DEFAULT_SHOW_HELP
        self.daylight_cycle = DEFAULT_DAYLIGHT_CYCLE
        for path in (self.settings_path(), legacy_settings_path()):
            try:
                if not path.is_file():
                    continue
                settings = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(settings, dict):
                    continue
                self.text_scale = max(MIN_TEXT_SCALE, min(MAX_TEXT_SCALE, float(settings.get("text_scale", DEFAULT_TEXT_SCALE))))
                self.effects_volume = max(0.0, min(1.0, float(settings.get("effects_volume", DEFAULT_EFFECTS_VOLUME))))
                self.ambience_volume = max(0.0, min(1.0, float(settings.get("ambience_volume", DEFAULT_AMBIENCE_VOLUME))))
                self.auto_slowdown_under_attack = bool(settings.get("auto_slowdown_under_attack", True))
                self.show_help = bool(settings.get("show_help", DEFAULT_SHOW_HELP))
                self.daylight_cycle = bool(settings.get("daylight_cycle", DEFAULT_DAYLIGHT_CYCLE))
                break
            except (OSError, ValueError, TypeError, json.JSONDecodeError):
                continue

    def save_user_settings(self):
        path = self.settings_path()
        data = {
            "text_scale": round(self.text_scale, 2),
            "effects_volume": round(self.effects_volume, 2),
            "ambience_volume": round(self.ambience_volume, 2),
            "auto_slowdown_under_attack": bool(self.auto_slowdown_under_attack),
            "show_help": bool(self.show_help),
            "daylight_cycle": bool(self.daylight_cycle),
        }
        try:
            temporary = path.with_suffix(path.suffix + ".tmp")
            temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            if os.name != "nt":
                try:
                    temporary.chmod(0o600)
                except OSError:
                    pass
            temporary.replace(path)
            return True
        except OSError:
            # Read-only installs or restricted folders should not interrupt play.
            return False

    def apply_text_scale(self):
        scale = max(MIN_TEXT_SCALE, min(MAX_TEXT_SCALE, float(getattr(self, "text_scale", DEFAULT_TEXT_SCALE))))
        self.text_scale = scale
        for name in FONT_FACES:
            setattr(self, name, load_font(name, scale if name in READING_FONTS else min(scale, MAX_LABEL_SCALE)))

    def adjust_text_scale(self, amount):
        self.text_scale = max(MIN_TEXT_SCALE, min(MAX_TEXT_SCALE, round(self.text_scale + amount, 2)))
        self.apply_text_scale()
        self.save_user_settings()

    def apply_audio_settings(self):
        audio = getattr(self, "audio", None)
        if audio is not None:
            audio.set_volumes(self.effects_volume, self.ambience_volume)

    def adjust_audio_volume(self, setting, amount):
        attribute = "effects_volume" if setting == "effects" else "ambience_volume"
        value = max(0.0, min(1.0, round(getattr(self, attribute, DEFAULT_EFFECTS_VOLUME) + amount, 2)))
        setattr(self, attribute, value)
        self.apply_audio_settings()
        self.save_user_settings()

    def reset_user_settings(self):
        self.text_scale = DEFAULT_TEXT_SCALE
        self.effects_volume = DEFAULT_EFFECTS_VOLUME
        self.ambience_volume = DEFAULT_AMBIENCE_VOLUME
        self.auto_slowdown_under_attack = True
        self.show_help = DEFAULT_SHOW_HELP
        self.daylight_cycle = DEFAULT_DAYLIGHT_CYCLE
        if getattr(self, "_world_state_ready", False):
            self.combat_speed_override_timer = 3.0 if self.player_under_attack() else 0.0
            self.simulation_speed = 1.0 if self.combat_speed_override_timer > 0.0 else self.requested_simulation_speed
        self.apply_text_scale()
        self.apply_audio_settings()
        self.save_user_settings()
        self.toast_message("Display and sound settings restored to their defaults.", 3.5)

    def save_directory(self):
        root = user_saves_root(DEFAULT_WORLD_ID)
        directory = root / ACTIVE_WORLD_ID
        try:
            directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        except OSError:
            pass
        if directory.is_dir() and os.name != "nt":
            try:
                directory.chmod(0o700)
            except OSError:
                pass
        return directory

    def save_files(self):
        directory = self.save_directory()
        files = list(directory.glob(f"*{SAVE_FILE_EXTENSION}")) if directory.is_dir() else []
        files.extend(legacy_save_files_for_world(ACTIVE_WORLD_ID, DEFAULT_WORLD_ID))
        unique = {path.resolve(): path for path in files}
        return sorted(unique.values(), key=lambda path: path.stat().st_mtime, reverse=True)

    def save_files_for_world(self, record):
        world_id = str(record["id"])
        root = user_saves_root(DEFAULT_WORLD_ID)
        directory = root / world_id
        files = list(directory.glob(f"*{SAVE_FILE_EXTENSION}")) if directory.is_dir() else []
        files.extend(legacy_save_files_for_world(world_id, DEFAULT_WORLD_ID))
        unique = {path.resolve(): path for path in files}
        return sorted(unique.values(), key=lambda path: path.stat().st_mtime, reverse=True)

    def load_menu_save_files(self):
        record = getattr(self, "pending_load_world_record", None)
        return self.save_files_for_world(record) if record is not None else self.save_files()

    def default_save_name(self):
        existing = {path.stem for path in self.save_files()}
        number = 1
        while f"Voyage {number}" in existing:
            number += 1
        return f"Voyage {number}"

    @staticmethod
    def clean_save_name(name):
        cleaned = re.sub(r"[^A-Za-z0-9 _-]", "", name).strip()
        return cleaned[:36] or "Unnamed Voyage"

    @staticmethod
    def migrate_saved_faction(faction):
        value = str(faction or "")
        aliases = FACTION_SETTINGS.get("FACTION_ALIASES", {})
        return str(aliases.get(value, value))

    def save_game(self, slot_name, notify=True):
        if getattr(self, "player_sinking_active", False) or getattr(self, "player_lost", False):
            raise ValueError("A sinking or lost flagship cannot create a new save. Load a previous voyage instead.")
        last_port_name = getattr(self, "last_docked_port", None) or self.docked_port
        port = self.ports_by_name.get(last_port_name)
        if port is None:
            raise ValueError("No previous harbour is recorded. Dock at a port before saving.")

        safe_name = self.clean_save_name(slot_name)
        path = self.save_directory() / f"{safe_name}{SAVE_FILE_EXTENSION}"
        timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
        data = {
            "format": SAVE_FORMAT_IDENTIFIER,
            "world_id": ACTIVE_WORLD_ID,
            "world_name": ACTIVE_WORLD_NAME,
            "description": "Mare Liberum voyage record.",
            "saved_at": timestamp,
            "captain": {
                "gold": self.gold,
                "crew_wage_debt": int(getattr(self, "crew_wage_debt", 0)),
                "outfit_cost_debt": int(getattr(self, "outfit_cost_debt", 0)),
                "player_salaries": {str(name): int(value) for name, value in getattr(self, "player_salaries", {}).items()},
                "player_salary_debt": {str(name): max(0, int(value)) for name, value in getattr(self, "player_salary_debt", {}).items()},
                "last_salary_month": int(getattr(self, "last_salary_month", self.salary_month_index(self.world_time))),
                "combat_kills": int(getattr(self, "combat_kills", 0)),
                "combat_rating": round(self.player_combat_rating(), 2),
                "journal": list(self.journal),
                "people_notes": {name: list(notes) for name, notes in self.people_notes.items()},
                "relics": list(self.relics),
                "unique_items": list(getattr(self, "unique_items", [])),
                "world_time": self.world_time,
                "completed_day_jobs": self.completed_day_jobs,
            },
            "ship": {
                "name": self.player_ship_name,
                "class": self.current_ship,
                "livery": self.player_livery,
                "customisation": dict(self.ship_customisation),
                "quality": normalise_ship_quality(getattr(self, "ship_quality", None)),
                "cannon_loadout": dict(self.cannon_loadout),
                "upgrades": dict(self.upgrades),
                "crew": int(getattr(self, "player_crew", ship_crew_limits(self.current_ship)[0])),
                "crew_morale": float(getattr(self, "player_crew_morale", 65.0)),
                "crew_loyalty": float(getattr(self, "player_crew_loyalty", 65.0)),
                "hull": self.player_hull,
                "maximum_hull": self.player_max_hull,
                "damage_marks": list(getattr(self, "player_damage_marks", [])),
                "sail_setting": self.sail_setting,
                "oars_deployed": self.oars_deployed,
                "fleet_order": self.fleet_order,
                "fleet_serial": self.fleet_serial,
                "used_names": sorted(getattr(self, "used_ship_names", set())),
                "hold_left_aboard": self.hold_left_aboard,
                "in_harbour": bool(self.docked_port),
            },
            "last_berth": {
                "port": port.name,
                "region": port.region,
                "slot": int(getattr(self, "player_berth_slot", getattr(self, "last_docked_port_slot", PORT_BERTH_CENTER_SLOT)))
                        if self.docked_port == port.name else int(getattr(self, "last_docked_port_slot", PORT_BERTH_CENTER_SLOT)),
                "note": "Loading this save places the flagship in its last occupied harbour slot, even if it was saved while sailing.",
            },
            "story": {
                "landfalls": dict(self.landfalls),
                "landfalls_seen": list(self.landfalls_seen),
                "mission_states": dict(self.mission_states),
                "active_mission_id": self.active_mission_id,
                "mission_origin_port": getattr(self, "mission_origin_port", ""),
                "mission_fleet_action_serial": int(getattr(self, "mission_fleet_action_serial", 0)),
                "mission_kills": self.mission_kills,
                "mission_waypoint_index": int(getattr(self, "mission_waypoint_index", 0)),
                "mission_returning": self.mission_returning,
                "mission_fleet_spawned": self.mission_fleet_spawned,
                "mission_completion_started": self.mission_completion_started,
                "conversation": self.conversation.to_save_data() if getattr(self, "conversation", None) else None,
                "dialogue_speaker": str(getattr(self, "dialogue_speaker", "Harbourmaster")),
                "mission_result_title": self.mission_result_title,
                "mission_result_reward": self.mission_result_reward,
                "mission_script_reward_mission_id": getattr(self, "mission_script_reward_mission_id", None),
                "mission_script_reward_total": int(getattr(self, "mission_script_reward_total", 0)),
                "mission_deadline_remaining": float(getattr(self, "mission_deadline_remaining", 0.0)),
                "mission_event_states": getattr(self, "mission_event_states", {}),
                "ambient_mission_states": getattr(self, "ambient_mission_states", {}),
                "world_flags": getattr(self, "world_flags", {}),
                "script_entities": getattr(self, "script_entities", {}),
                "script_variables": getattr(self, "script_variables", {}),
                "scheduled_script_actions": getattr(self, "scheduled_script_actions", []),
                "script_deleted_entities": getattr(self, "script_deleted_entities", {}),
                "pending_mission_triggers": getattr(self, "pending_mission_triggers", []),
            },
            "treasure": [
                {
                    "id": site.treasure_id,
                    "map_found": site.map_found,
                    "island_revealed": site.revealed,
                    "chest_claimed": site.dug,
                }
                for site in self.treasure_sites
            ],
            "shipwrecks": [
                {
                    "id": site.wreck_id,
                    "discovered": site.discovered,
                    "surface_salvaged": site.surface_salvaged,
                    "deep_attempted": site.deep_attempted,
                    "rare_found": site.rare_found,
                }
                for site in self.shipwrecks
            ],
            "fleet": [asdict(ship) for ship in self.fleet],
            "pirate_ships": [asdict(ship) for ship in self.pirates],
            "other_ships": [asdict(ship) for ship in self.traffic_ships],
            "trade": self.trade_state_for_save(),
            "day_work": {
                "serial": self.day_job_serial,
                "active_jobs": [asdict(job) for job in self.active_day_jobs],
                "port_boards": {
                    port_name: [asdict(job) for job in jobs]
                    for port_name, jobs in self.day_job_offers.items()
                },
                "refresh_timer": float(getattr(self, "day_job_refresh_timer", 38.0)),
                "pending_changes": dict(getattr(self, "day_job_pending_changes", {})),
            },
            "world": {
                "reinforcement_number": self.reinforcement_number,
                "reinforcement_timer": self.reinforcement_timer,
                "traffic_spawn_timer": self.traffic_spawn_timer,
                "traffic_serial": self.traffic_serial,
                "port_defence_cooldowns": dict(getattr(self, "port_defence_cooldowns", {})),
                "camera_zoom": self.camera_zoom,
                "random_state": json.loads(json.dumps(self.rng.getstate())),
                "commander_records": getattr(self, "commander_records", {}),
                "commander_fleets": getattr(self, "commander_fleets", {}),
                "floating_debris": list(getattr(self, "floating_debris", [])),
                "mission_wind_override": getattr(self, "mission_wind_override", None),
                "dynamic_islands": [
                    {"name": island["name"], "polygon": [[float(x), float(y)] for x, y in island["polygon"]], "revealed": bool(island.get("revealed", True))}
                    for island in getattr(self, "dynamic_islands", [])
                ],
                "port_factions": {port.name: port.faction for port in self.ports},
                "diplomacy": {
                    "faction_relations": dict(getattr(self, "faction_relations", {})),
                    "port_standings": dict(getattr(self, "port_standings", {})),
                    "commander_relations": dict(getattr(self, "commander_relations", {})),
                },
            },
        }
        text = json.dumps(data, ensure_ascii=False, indent=2)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(text + "\n", encoding="utf-8")
        if os.name != "nt":
            try:
                temporary.chmod(0o600)
            except OSError:
                pass
        temporary.replace(path)
        if notify:
            self.toast_message(f"Voyage saved as '{safe_name}' at {port.name}.", 4.5)
        return path

    def load_game_file(self, path):
        path = Path(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("format") != SAVE_FORMAT_IDENTIFIER:
            raise ValueError("This file is not a Mare Liberum voyage save.")
        saved_world_id = str(data.get("world_id") or DEFAULT_WORLD_ID)
        if saved_world_id != ACTIVE_WORLD_ID:
            raise ValueError(f"This voyage belongs to {data.get('world_name') or saved_world_id}, not {ACTIVE_WORLD_NAME}.")
        required_sections = (
            "captain", "ship", "last_berth", "story", "treasure", "shipwrecks",
            "fleet", "pirate_ships", "other_ships", "trade", "day_work", "world",
        )
        missing = [section for section in required_sections if section not in data]
        if missing:
            raise ValueError("The voyage save is incomplete: " + ", ".join(missing))

        captain = data["captain"]
        ship = data["ship"]
        story = data["story"]
        world = data["world"]
        berth = data["last_berth"]
        if "port" not in berth or "slot" not in berth:
            raise ValueError("The voyage save does not record a valid harbour berth.")
        saved_berth_port = self.ports_by_name.get(berth["port"])
        if saved_berth_port is None:
            raise ValueError(f"The saved harbour '{berth['port']}' is not present on this chart.")

        saved_player_slot = int(berth["slot"])
        if saved_player_slot not in range(PORT_BERTH_COUNT):
            raise ValueError("The saved harbour berth is outside the available quay slots.")
        self.player_berth_slot = saved_player_slot
        self.last_docked_port_slot = saved_player_slot
        self.last_docked_port = saved_berth_port.name
        self.docked_port = saved_berth_port.name
        self.near_port = saved_berth_port
        self.ship_x, self.ship_y = self.harbour_berth_position(saved_berth_port, self.player_berth_slot)
        self.ship_heading = float(saved_berth_port.exit_heading)
        self.ship_vx = self.ship_vy = 0.0
        self.gold = max(0, int(captain.get("gold", 0)))
        self.crew_wage_debt = max(0, int(captain.get("crew_wage_debt", 0)))
        self.outfit_cost_debt = max(0, int(captain.get("outfit_cost_debt", 0)))
        raw_salaries = captain.get("player_salaries", {})
        self.player_salaries = {str(name): int(value) for name, value in raw_salaries.items() if str(name).strip()} if isinstance(raw_salaries, dict) else {}
        raw_salary_debt = captain.get("player_salary_debt", {})
        self.player_salary_debt = {str(name): max(0, int(value)) for name, value in raw_salary_debt.items() if str(name).strip() and int(value) > 0} if isinstance(raw_salary_debt, dict) else {}
        self.combat_kills = max(0, int(captain.get("combat_kills", 0)))
        saved_combat_rating = captain.get("combat_rating")
        try:
            saved_combat_rating = float(saved_combat_rating) if saved_combat_rating is not None else None
        except (TypeError, ValueError, OverflowError):
            saved_combat_rating = None
        if saved_combat_rating is not None and not math.isfinite(saved_combat_rating):
            saved_combat_rating = None
        self.combat_rating = max(0.0, saved_combat_rating) if saved_combat_rating is not None else 0.0
        self.journal = list(captain.get("journal", []))
        self.people_notes = {str(name): [str(note) for note in notes] for name, notes in captain.get("people_notes", {}).items()}
        self.relics = list(captain.get("relics", []))
        self.unique_items = list(captain.get("unique_items", []))
        self.world_time = max(0.0, float(captain.get("world_time", 0.0)))
        self.last_salary_month = int(captain.get("last_salary_month", self.salary_month_index(self.world_time)))
        self.completed_day_jobs = max(0, int(captain.get("completed_day_jobs", 0)))

        self.player_ship_name = str(ship.get("name", DEFAULT_PLAYER_SHIP_NAME))[:24]
        self.current_ship = ship.get("class", "Sloop")
        self.used_ship_names = set(str(name) for name in ship.get("used_names", []) if name)
        self.used_ship_names.add(self.player_ship_name)
        if self.current_ship not in SHIP_CLASSES:
            self.current_ship = "Sloop"
        self.player_livery = max(0, min(len(SHIP_LIVERIES) - 1, int(ship.get("livery", 0))))
        self.ship_customisation = normalise_ship_customisation(ship.get("customisation"))
        self.ship_quality = normalise_ship_quality(ship.get("quality"))
        saved_upgrades = ship.get("upgrades", {}) if isinstance(ship.get("upgrades", {}), dict) else {}
        minimum_crew, maximum_crew = ship_crew_limits(self.current_ship)
        legacy_rower_level = max(0, int(saved_upgrades.get("rowers", 0)))
        saved_crew = ship.get("crew")
        if saved_crew is None:
            saved_crew = minimum_crew + legacy_rower_level * 8
        self.player_crew = normalise_ship_crew(self.current_ship, saved_crew)
        self.player_crew_morale = max(0.0, min(100.0, float(ship.get("crew_morale", 65.0))))
        self.player_crew_loyalty = max(0.0, min(100.0, float(ship.get("crew_loyalty", 65.0))))
        self.upgrades = {key: max(0, int(saved_upgrades.get(key, 0)))
                         for key in ("cannons", "hull", "rigging", "rudder", "cargo")}
        self.cannon_loadout = normalise_cannon_loadout(
            ship.get("cannon_loadout"), self.current_ship,
            self.ship_customisation.get("cannon_type", "Standard Culverins"), self.upgrades.get("cannons", 0),
        )
        saved_max_hull = max(1, int(ship.get("maximum_hull", PLAYER_HULL)))
        saved_hull = max(1.0, min(float(saved_max_hull), float(ship.get("hull", saved_max_hull))))
        saved_hull_ratio = saved_hull / saved_max_hull
        self.player_max_hull = self.player_ship_stats()["hull"]
        self.player_hull = max(1.0, min(float(self.player_max_hull), self.player_max_hull * saved_hull_ratio))
        self.player_disabled = saved_hull_ratio <= 0.15
        self.player_disabled_heading = None
        self.autopilot_repair_target = None
        self.sail_setting = max(0.0, min(1.0, float(ship.get("sail_setting", 0.72))))
        self.oars_deployed = False
        self.fleet_order = ship.get("fleet_order", "follow")
        if self.fleet_order not in {"fight", "hold_fire", "gather", "follow"}:
            self.fleet_order = "follow"
        self.fleet_serial = max(1, int(ship.get("fleet_serial", 1)))

        self.mission_states = {mission.mission_id: "available" for mission in self.missions}
        self.mission_states.update({key: value for key, value in story.get("mission_states", {}).items() if key in self.mission_states})
        self.active_mission_id = story.get("active_mission_id")
        if self.active_mission_id not in self.mission_states:
            self.active_mission_id = None
        self.mission_origin_port = str(story.get("mission_origin_port", "") or "")
        if self.active_mission_id is None:
            self.mission_origin_port = ""
        self.mission_fleet_action_serial = max(0, int(story.get("mission_fleet_action_serial", 0)))
        self.mission_kills = max(0, int(story.get("mission_kills", 0)))
        active_record = next((item for item in self.missions if item.mission_id == self.active_mission_id), None)
        maximum_waypoint = len(getattr(active_record, "waypoints", [])) if active_record else 0
        self.mission_waypoint_index = max(0, min(maximum_waypoint, int(story.get("mission_waypoint_index", 0))))
        self.mission_returning = bool(story.get("mission_returning", False))
        self.mission_fleet_spawned = bool(story.get("mission_fleet_spawned", False))
        self.mission_completion_started = bool(story.get("mission_completion_started", False))
        self.mission_result_title = str(story.get("mission_result_title", ""))
        self.mission_result_reward = max(0, int(story.get("mission_result_reward", 0)))
        saved_reward_mission_id = story.get("mission_script_reward_mission_id")
        self.mission_script_reward_mission_id = saved_reward_mission_id if saved_reward_mission_id in self.mission_states else None
        self.mission_script_reward_total = max(0, int(story.get("mission_script_reward_total", 0))) if self.mission_script_reward_mission_id else 0
        self.mission_deadline_remaining = max(0.0, float(story.get("mission_deadline_remaining", 0.0)))
        self.mission_wind_override = world.get("mission_wind_override")
        for port_name, faction in world.get("port_factions", {}).items():
            if port_name in self.ports_by_name:
                port = self.ports_by_name[port_name]
                port.faction = DERELICT_FACTION if is_derelict_name(port.name) else self.migrate_saved_faction(faction)
                port.refresh_service_profile()
        self.landfalls = dict(story.get("landfalls", {}))
        self.landfalls_seen = [int(index) for index in story.get("landfalls_seen", [])]
        self.mission_result_timer = 0.0
        self.mission_result_open = False
        if hasattr(self, "restore_mission_event_state"):
            self.restore_mission_event_state(
                story.get("mission_event_states", {}),
                story.get("world_flags", {}),
                story.get("ambient_mission_states", {}),
                world.get("dynamic_islands", []),
                story.get("script_entities", {}),
                story.get("script_variables", {}),
                story.get("scheduled_script_actions", []),
                story.get("script_deleted_entities", {}),
                story.get("pending_mission_triggers", []),
            )
        intro = self.intro_mission_record()
        if (
            intro is not None
            and intro.mission_id not in story.get("mission_states", {})
            and not self.world_flags.get("tutorial_complete", False)
        ):
            for tutorial_mission in self.missions:
                if tutorial_mission.category == "intro":
                    self.mission_states[tutorial_mission.mission_id] = "done"
            self.world_flags["tutorial_complete"] = True
        self.credit_earlier_missions()

        treasure_flags = {entry.get("id"): entry for entry in data["treasure"]}
        for site in self.treasure_sites:
            flags = treasure_flags.get(site.treasure_id, {})
            site.map_found = bool(flags.get("map_found", False))
            site.revealed = bool(flags.get("island_revealed", False))
            site.dug = bool(flags.get("chest_claimed", False))

        wreck_flags = {entry["id"]: entry for entry in data["shipwrecks"]}
        for site in self.shipwrecks:
            flags = wreck_flags.get(site.wreck_id, {})
            site.discovered = bool(flags.get("discovered", False))
            site.surface_salvaged = bool(flags.get("surface_salvaged", False))
            site.deep_attempted = bool(flags.get("deep_attempted", False))
            site.rare_found = bool(flags.get("rare_found", False))

        self.player_hit_flash = 0.0
        self.player_damage_marks = []
        for mark in ship.get("damage_marks", [])[-18:]:
            try:
                self.player_damage_marks.append({
                    "x": max(-48.0, min(48.0, float(mark.get("x", 0.0)))),
                    "y": max(-27.0, min(27.0, float(mark.get("y", 0.0)))),
                    "angle": float(mark.get("angle", 0.0)),
                    "length": max(3.0, min(20.0, float(mark.get("length", 10.0)))),
                    "size": max(1.5, min(6.0, float(mark.get("size", 3.0)))),
                })
            except (AttributeError, TypeError, ValueError):
                continue
        self.player_sinking_active = False
        self.player_sink_elapsed = 0.0
        self.player_lost = False
        self.floating_debris = []
        for piece in world.get("floating_debris", []):
            try:
                self.floating_debris.append({
                    "x": float(piece["x"]), "y": float(piece["y"]),
                    "vx": float(piece.get("vx", 0.0)), "vy": float(piece.get("vy", 0.0)),
                    "angle": float(piece.get("angle", 0.0)), "spin": float(piece.get("spin", 0.0)),
                    "length": max(3.0, float(piece.get("length", 15.0))),
                    "width": max(2.0, float(piece.get("width", 5.0))),
                    "cloth": bool(piece.get("cloth", False)),
                    "life": max(0.0, float(piece.get("life", 0.0))),
                    "max_life": max(1.0, float(piece.get("max_life", 58.0))),
                })
            except (KeyError, TypeError, ValueError):
                continue
        fleet_entries = []
        for entry in data["fleet"]:
            entry = dict(entry)
            if entry.get("faction"):
                entry["faction"] = self.migrate_saved_faction(entry["faction"])
            entry.setdefault("upgrades", {"cannons": 0, "hull": 0, "rigging": 0, "rudder": 0, "cargo": 0})
            entry["upgrades"] = dict(entry.get("upgrades", {}) or {})
            for upgrade_name in ("cannons", "hull", "rigging", "rudder", "cargo"):
                entry["upgrades"][upgrade_name] = max(0, int(entry["upgrades"].get(upgrade_name, 0)))
            legacy_rower_level = max(0, int(entry["upgrades"].pop("rowers", 0)))
            if entry.get("crew") is None:
                minimum_crew, _ = ship_crew_limits(entry.get("ship_type", "Sloop"))
                entry["crew"] = normalise_ship_crew(entry.get("ship_type", "Sloop"), minimum_crew + legacy_rower_level * 8)
            entry["crew_morale"] = max(0.0, min(100.0, float(entry.get("crew_morale", 65.0))))
            entry["crew_loyalty"] = max(0.0, min(100.0, float(entry.get("crew_loyalty", 65.0))))
            entry["parked_port"] = str(entry.get("parked_port", "") or "")
            entry["fleet_order"] = str(entry.get("fleet_order", "") or "")
            if entry["fleet_order"] not in {"", "fight", "hold_fire", "gather", "follow"}:
                entry["fleet_order"] = ""
            entry["player_incident_recorded"] = bool(entry.get("player_incident_recorded", False))
            entry["customisation"] = normalise_ship_customisation(entry.get("customisation"))
            entry["quality"] = normalise_ship_quality(entry.get("quality"))
            entry["cannon_loadout"] = normalise_cannon_loadout(
                entry.get("cannon_loadout"), entry.get("ship_type", "Sloop"),
                entry["customisation"].get("cannon_type", "Standard Culverins"),
                (entry.get("upgrades") or {}).get("cannons", 0),
            )
            fleet_entries.append(FleetShip(**known_fields(FleetShip, entry)))
        self.fleet = fleet_entries
        self.selected_vessel = None
        self.fleet_focus_target = None
        if saved_combat_rating is None:
            legacy_fleet_power = float(self.player_fleet_power()) if hasattr(self, "player_fleet_power") else 1.0
            self.combat_rating = round(self.combat_kills * 2.5 + legacy_fleet_power * 7.5, 1)
        self.used_ship_names.update(ship.name for ship in self.fleet)
        for escort in self.fleet:
            for upgrade_key in ("cannons", "hull", "rigging", "rudder", "cargo"):
                escort.upgrades[upgrade_key] = max(0, int(escort.upgrades.get(upgrade_key, 0)))
        formation = "gather" if self.fleet_order == "gather" else "follow"
        active_entries = self.active_fleet_entries()
        for index, escort in enumerate(self.fleet):
            if escort.left_at_anchor:
                continue
            if getattr(escort, "parked_port", ""):
                parked = self.ports_by_name.get(escort.parked_port)
                if parked is not None:
                    escort.x, escort.y = self.harbour_berth_position(parked, PORT_BERTH_CENTER_SLOT)
                escort.vx = escort.vy = 0.0
                escort.anchor_x, escort.anchor_y = escort.x, escort.y
                continue
            active_index = next((slot for slot, (_, active) in enumerate(active_entries) if active is escort), index)
            escort.x, escort.y = self.fleet_formation_target(active_index, max(1, len(active_entries)), formation)
            escort.vx = escort.vy = 0.0
            escort.anchor_x, escort.anchor_y = escort.x, escort.y
        self.pirates = []
        for entry in data["pirate_ships"]:
            entry = dict(entry)
            if entry.get("faction"):
                entry["faction"] = self.migrate_saved_faction(entry["faction"])
            entry["quality"] = normalise_ship_quality(entry.get("quality"))
            if entry.get("cannon_type") not in CANNON_TYPES:
                entry["cannon_type"] = "Standard Culverins"
            entry.setdefault(
                "scripted_mission_target",
                bool(entry.get("mission_id") and entry.get("objective_target") and not entry.get("event_id")),
            )
            entry.setdefault("attributes", OLD_BEHAVIOURS.get(entry.get("mission_behavior")) or attributes_for_role(self.rng, "mission enemy" if entry.get("objective_target") else "pirate"))
            pirate = PirateShip(**known_fields(PirateShip, entry))
            if not pirate.faction:
                pirate.faction = FACTION_SETTINGS["PIRATE_FACTION"]
            self.pirates.append(pirate)
        self.traffic_ships = []
        for entry in data["other_ships"]:
            entry = dict(entry)
            if entry.get("faction"):
                entry["faction"] = self.migrate_saved_faction(entry["faction"])
            entry["quality"] = normalise_ship_quality(entry.get("quality"))
            if entry.get("cannon_type") not in CANNON_TYPES:
                entry["cannon_type"] = "Standard Culverins"
            entry.setdefault("attributes", attributes_for_role(self.rng, entry.get("role")))
            self.traffic_ships.append(TrafficShip(**known_fields(TrafficShip, entry)))
        if hasattr(self, "restore_scripted_ship_metadata"):
            self.restore_scripted_ship_metadata(story.get("script_entities", {}))
        self.used_ship_names.update(ship.name for ship in self.pirates)
        self.used_ship_names.update(ship.name for ship in self.traffic_ships)
        occupied_saved_berths = {}
        for npc_ship in self.traffic_ships:
            if npc_ship.hull <= 0 or npc_ship.port_dwell <= 0.0 or not npc_ship.berth_port:
                continue
            berth_port = self.ports_by_name.get(npc_ship.berth_port)
            if berth_port is None:
                npc_ship.berth_port = ""
                npc_ship.berth_slot = -1
                npc_ship.port_dwell = 0.0
                continue
            used_slots = occupied_saved_berths.setdefault(berth_port.name, set())
            requested_slot = int(getattr(npc_ship, "berth_slot", -1))
            player_reserved = (berth_port.name == saved_berth_port.name and requested_slot == self.player_berth_slot)
            if requested_slot not in range(PORT_BERTH_COUNT) or requested_slot in used_slots or player_reserved:
                alternatives = [slot for slot in range(PORT_BERTH_COUNT)
                                if slot not in used_slots
                                and not (berth_port.name == saved_berth_port.name and slot == self.player_berth_slot)]
                if not alternatives:
                    npc_ship.berth_port = ""
                    npc_ship.berth_slot = -1
                    npc_ship.port_dwell = 0.0
                    continue
                requested_slot = min(alternatives, key=lambda slot: abs(slot - PORT_BERTH_CENTER_SLOT))
                npc_ship.berth_slot = requested_slot
            used_slots.add(requested_slot)
            npc_ship.x, npc_ship.y = self.harbour_berth_position(berth_port, requested_slot)
            npc_ship.vx = npc_ship.vy = 0.0

        for npc in self.pirates:
            if npc.dead:
                continue
            if not self.reef_clear_at(npc.x, npc.y, 90.0):
                safe = self.find_safe_water_position(npc.x, npc.y, clearance=105.0)
                if safe:
                    npc.x, npc.y = safe
                    npc.vx = npc.vy = 0.0
                else:
                    npc.dead = True
                    npc.hull = 0
        for npc in self.traffic_ships:
            if npc.hull <= 0 or (npc.port_dwell > 0.0 and npc.berth_port):
                continue
            if not self.reef_clear_at(npc.x, npc.y, 90.0):
                safe = self.find_safe_water_position(npc.x, npc.y, clearance=105.0)
                if safe:
                    npc.x, npc.y = safe
                    npc.vx = npc.vy = 0.0
                else:
                    npc.hull = 0
        self.commander_records = dict(world["commander_records"])
        self.commander_fleets = dict(world["commander_fleets"])
        saved_diplomacy = world["diplomacy"]
        saved_relations = saved_diplomacy.get("faction_relations", {})
        aliases = FACTION_SETTINGS.get("FACTION_ALIASES", {})
        self.faction_relations = {}
        for faction in FACTION_NAMES:
            if faction in saved_relations:
                value = saved_relations[faction]
            else:
                legacy_values = [saved_relations[old_name] for old_name, new_name in aliases.items()
                                 if new_name == faction and old_name in saved_relations]
                value = sum(float(item) for item in legacy_values) / len(legacy_values) if legacy_values else FACTION_SETTINGS["INITIAL_RELATIONS"].get(faction, 0)
            self.faction_relations[faction] = self.clamp_relation(value)
        self.commander_relations = {
            str(name): self.clamp_relation(value)
            for name, value in saved_diplomacy["commander_relations"].items()
        }
        self.port_standings = dict(saved_diplomacy["port_standings"])
        self.refresh_port_standings()
        self.restore_trade_state(data["trade"])
        self.commander_ledger_open = False
        self.commander_ledger_scroll = 0
        self.diplomacy_open = False

        day_work = data["day_work"]
        self.day_job_serial = max(1, int(day_work["serial"]))
        self.active_day_jobs = [DayJob(**entry) for entry in day_work["active_jobs"]]
        self.day_job_offers = {
            port_name: [DayJob(**entry) for entry in jobs]
            for port_name, jobs in day_work["port_boards"].items()
            if port_name in self.ports_by_name
        }
        self.day_job_refresh_timer = max(0.0, float(day_work.get("refresh_timer", 38.0)))
        saved_pending = day_work.get("pending_changes", {})
        self.day_job_pending_changes = {
            port.name: max(-DAY_JOB_BOARD_MAX_SIZE, min(DAY_JOB_BOARD_MAX_SIZE, int(saved_pending.get(port.name, 0))))
            for port in self.ports
        } if isinstance(saved_pending, dict) else {port.name: 0 for port in self.ports}
        self.day_job_result_open = False
        self.day_job_result_jobs = []
        self.day_job_result_total = 0
        self.day_job_result_port = ""
        self.day_job_result_heading = "Work done"
        self.reinforcement_number = max(1, int(world["reinforcement_number"]))
        self.reinforcement_timer = max(1.0, float(world["reinforcement_timer"]))
        self.traffic_spawn_timer = max(1.0, float(world["traffic_spawn_timer"]))
        self.traffic_serial = max(1, int(world["traffic_serial"]))
        saved_defence = world["port_defence_cooldowns"]
        self.port_defence_cooldowns = {
            port.name: max(0.0, float(saved_defence.get(port.name, 0.25)))
            for port in self.ports
        }
        self.port_defence_notice_timer = 0.0
        self.camera_zoom = max(CAMERA_ZOOM_MIN, min(CAMERA_ZOOM_MAX, float(world.get("camera_zoom", 1.0))))
        def restore_tuple(value):
            if isinstance(value, list):
                return tuple(restore_tuple(item) for item in value)
            return value
        self.rng.setstate(restore_tuple(world["random_state"]))
        self.refresh_npc_attitudes()
        self.hold_left_aboard = ship.get("hold_left_aboard")
        waiting = self.ship_left_at_anchor()
        if waiting is not None and not ship.get("in_harbour", True):
            self.board_from_boat(waiting)

        self.projectiles = []
        self.cannon_smoke = []
        self.cannon_held = {-1: False, 1: False}
        self.cannon_first_volley_fired = {-1: False, 1: False}
        self.cannon_battery_timers = {-1: [], 1: []}
        self.cannon_battery_rates = {-1: [], 1: []}
        self.chaser_cooldowns = {"bow": 0.0, "stern": 0.0}
        self.chaser_held = {"bow": False, "stern": False}
        self.conversation = None
        self.diplomacy_open = False
        if hasattr(self, "open_port_menu"):
            self.open_port_menu("overview")
        saved_conversation = story.get("conversation")
        self.dialogue_speaker = str(story.get("dialogue_speaker", "Harbourmaster"))
        if isinstance(saved_conversation, dict):
            saved_mission_id = saved_conversation.get("mission_id")
            saved_mission = next((item for item in self.missions if item.mission_id == saved_mission_id), None)
            try:
                self.conversation = Conversation.from_save_data(self, saved_mission, saved_conversation)
            except (TypeError, ValueError, KeyError):
                self.conversation = None
        if self.conversation is None:
            active = self.active_mission()
            if active is not None and self.mission_completion_started:
                continuation = {"action": "start_completion", "mission_id": active.mission_id}
                if self.docked_port == active.destination and active.sections.get("visit"):
                    self.start_conversation(active, "visit", continuation=continuation)
                else:
                    self.start_completion_conversation(
                        active,
                        continuation={"action": "complete_mission", "mission_id": active.mission_id},
                    )
            elif active is not None and self.mission_objective_met(active):
                self.mission_completion_started = True
                self.start_completion_conversation(
                    active,
                    continuation={"action": "complete_mission", "mission_id": active.mission_id},
                )
        self.journal_open = False
        self.treasure_chart_open = False
        self.treasure_chart_selected_id = None
        self.treasure_chart_scroll = 0
        self.treasure_navigation_id = None
        self.treasure_navigation_point = None
        self.world_map_open = False
        self.camera_follow = True
        self.recenter_camera()
        self.toast_message(f"Welcome back, captain. Your ship is berthed at {saved_berth_port.name}.", 5.0)
        self._new_voyage_preinitialised = False
        return saved_berth_port

    def begin_save_dialog(self, return_to_pause=False):
        self.cannon_held[-1] = False
        self.cannon_held[1] = False
        self.save_dialog_open = True
        self.save_dialog_return_to_pause = return_to_pause
        self.save_name_input = self.default_save_name()
        pygame.key.start_text_input()

    def finish_save_dialog(self):
        name = self.clean_save_name(self.save_name_input)
        try:
            self.save_game(name)
        except (OSError, ValueError) as error:
            self.toast_message(f"Could not save this voyage: {error}", 5.0)
            return
        self.save_dialog_open = False
        pygame.key.stop_text_input()
        self.menu_mode = "pause" if self.save_dialog_return_to_pause else None

    def cancel_save_dialog(self):
        self.save_dialog_open = False
        pygame.key.stop_text_input()
        self.menu_mode = "pause" if self.save_dialog_return_to_pause else None


    def start_new_voyage(self):
        if not getattr(self, "_new_voyage_preinitialised", False):
            self.open_world_selection("new")
            return
        self._new_voyage_preinitialised = False
        self.menu_mode = None
        self.show_help = bool(getattr(self, "show_help", DEFAULT_SHOW_HELP))
        self.open_port_menu("overview")
        self.close_port_menu()
        intro = self.intro_mission_record()
        if intro is not None and self.mission_state(intro) == "available":
            self.start_conversation(intro, "offer")


    def load_selected_save(self):
        saves = self.load_menu_save_files()
        if not saves:
            self.toast_message("No saved voyages were found for that world.", 4.0)
            return
        index = max(0, min(self.menu_selection, len(saves) - 1))
        selected_save = saves[index]
        record = getattr(self, "pending_load_world_record", None)
        try:
            if record is not None:
                save_data = json.loads(selected_save.read_text(encoding="utf-8"))
                if not isinstance(save_data, dict) or save_data.get("format") != SAVE_FORMAT_IDENTIFIER:
                    raise ValueError("This file is not a Mare Liberum voyage save.")
                saved_world_id = str(save_data.get("world_id") or DEFAULT_WORLD_ID)
                if saved_world_id != record["id"]:
                    raise ValueError("This voyage belongs to a different world.")
                if record["id"] != world_data.ACTIVE_WORLD_ID:
                    world_data.activate_world(record["id"])
                self.world_id = record["id"]
                self.world_name = record["name"]
                if not self._initialise_selected_world():
                    self.pending_load_world_record = None
                    return
            self.load_game_file(selected_save)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
            self.toast_message(f"Could not load that voyage: {error}", 6.0)
            return
        self.menu_mode = None
        self.save_dialog_open = False
        self._new_voyage_preinitialised = False
        self.pending_load_world_record = None
        self.add_journal(f"Loaded voyage '{selected_save.stem}' from {self.last_docked_port}.")

    def load_last_save(self):
        saves = self.save_files()
        if not saves:
            self.toast_message("There is no saved voyage to return to. Choose New Voyage or return to the main menu.", 5.0)
            return False
        latest = saves[0]
        try:
            self.load_game_file(latest)
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as error:
            self.toast_message(f"Could not load your last saved voyage: {error}", 6.0)
            return False
        self.menu_mode = None
        self.save_dialog_open = False
        self.add_journal(f"After losing the flagship, you returned to the last saved voyage '{latest.stem}' at {self.last_docked_port}.")
        self.toast_message(f"Last saved voyage restored: {latest.stem}.", 5.0)
        return True
