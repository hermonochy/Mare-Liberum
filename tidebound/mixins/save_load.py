import json
import os
import re
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from .. import world_data
from ..common import *
from ..port_services import DERELICT_FACTION, is_derelict_name
from ..user_paths import legacy_save_files_for_world, legacy_settings_path, user_saves_root, user_settings_path


class SaveLoadMixin:
    def settings_path(self):
        return user_settings_path()

    def load_user_settings(self):
        self.text_scale = DEFAULT_TEXT_SCALE
        self.effects_volume = DEFAULT_EFFECTS_VOLUME
        self.ambience_volume = DEFAULT_AMBIENCE_VOLUME
        self.auto_slowdown_under_attack = True
        self.show_help = DEFAULT_SHOW_HELP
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
        self.font = pygame.font.SysFont(FONT_FAMILY, max(FONT_MIN_SIZES["normal"], round(FONT_BASE_SIZES["normal"] * scale)))
        self.small_font = pygame.font.SysFont(FONT_FAMILY, max(FONT_MIN_SIZES["small"], round(FONT_BASE_SIZES["small"] * scale)))
        self.tiny_font = pygame.font.SysFont(FONT_FAMILY, max(FONT_MIN_SIZES["tiny"], round(FONT_BASE_SIZES["tiny"] * scale)))
        self.title_font = pygame.font.SysFont(FONT_FAMILY, max(FONT_MIN_SIZES["title"], round(FONT_BASE_SIZES["title"] * scale)), bold=True)
        self.big_font = pygame.font.SysFont(FONT_FAMILY, max(FONT_MIN_SIZES["big"], round(FONT_BASE_SIZES["big"] * scale)), bold=True)
        self.map_font = pygame.font.SysFont(FONT_FAMILY, max(FONT_MIN_SIZES["map"], round(FONT_BASE_SIZES["map"] * scale)))
        self.map_heading_font = pygame.font.SysFont(FONT_FAMILY, max(FONT_MIN_SIZES["map_heading"], round(FONT_BASE_SIZES["map_heading"] * scale)), bold=True)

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
            },
            "last_berth": {
                "port": port.name,
                "region": port.region,
                "slot": int(getattr(self, "player_berth_slot", getattr(self, "last_docked_port_slot", PORT_BERTH_CENTER_SLOT)))
                        if self.docked_port == port.name else int(getattr(self, "last_docked_port_slot", PORT_BERTH_CENTER_SLOT)),
                "note": "Loading this save places the flagship in its last occupied harbour slot, even if it was saved while sailing.",
            },
            "story": {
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
        self.journal = list(captain.get("journal", []))[-24:]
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
        free_council_mission = next(
            (mission for mission in self.missions if mission.mission_id == "the_boom_at_cormorant_quay"),
            None,
        )
        if (
            free_council_mission is not None
            and self.mission_states.get(free_council_mission.mission_id) == "done"
            and not self.world_flags.get("free_council_salary_granted", False)
        ):
            if "Free Council" not in self.player_salaries:
                self.player_salaries["Free Council"] = 100
                self.add_journal("The Free Council's 100-gold monthly service allowance was added to your account after the council's harbour compact was secured.")
                self.toast_message("FREE COUNCIL RETAINER: 100 gold per month established.", 4.0)
            self.world_flags["free_council_salary_granted"] = True
        intro = self.intro_mission_record() if hasattr(self, "intro_mission_record") else None
        if (
            world_data.ACTIVE_WORLD_ID == "caribbean"
            and intro is not None
            and self.mission_states.get(intro.mission_id) in {"done", "declined", "active"}
            and not self.world_flags.get("ward_aboard", False)
            and not self.world_flags.get("tutorial_complete", False)
        ):
            if self.active_mission_id == intro.mission_id:
                self.active_mission_id = None
                self.mission_states[intro.mission_id] = "done"
                self.mission_waypoint_index = 0
                self.mission_returning = False
                self.mission_completion_started = False
                self.mission_fleet_spawned = False
                self.mission_deadline_remaining = 0.0
                self.mission_origin_port = ""
            for tutorial_mission in self.missions:
                if tutorial_mission.category == "intro":
                    self.mission_states[tutorial_mission.mission_id] = "done"
            self.world_flags["tutorial_complete"] = True
            self.add_journal("Captain Ward's introduction was updated after this voyage was begun. The earlier opening passage has been treated as complete so the existing voyage can continue.")
        elif (
            world_data.ACTIVE_WORLD_ID in {"isles_of_ember", "the_mirror_tide"}
            and intro is not None
            and intro.mission_id not in story.get("mission_states", {})
            and not self.world_flags.get("tutorial_complete", False)
        ):
            for tutorial_mission in self.missions:
                if tutorial_mission.category == "intro":
                    self.mission_states[tutorial_mission.mission_id] = "done"
            self.world_flags["tutorial_complete"] = True
            self.add_journal("The harbour introduction was added after this voyage had begun. It has been marked complete so your existing expedition can continue without interruption.")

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
            fleet_entries.append(FleetShip(**entry))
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
            pirate = PirateShip(**entry)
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
            self.traffic_ships.append(TrafficShip(**entry))
        if hasattr(self, "restore_scripted_ship_metadata"):
            self.restore_scripted_ship_metadata(story.get("script_entities", {}))
        self.used_ship_names.update(ship.name for ship in self.pirates)
        self.used_ship_names.update(ship.name for ship in self.traffic_ships)
        # Re-seat traffic ships using the current quay geometry and keep the
        # player's actual saved slot clear without reserving a fixed quay position.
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

        # Keep saved traffic clear of reefs if a save was made during a close pass.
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
        self.day_job_result_heading = "DAY WORK COMPLETE"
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

        self.projectiles = []
        self.cannon_smoke = []
        self.cannon_held = {-1: False, 1: False}
        self.cannon_first_volley_fired = {-1: False, 1: False}
        self.cannon_battery_timers = {-1: [], 1: []}
        self.cannon_battery_rates = {-1: [], 1: []}
        self.chaser_cooldowns = {"bow": 0.0, "stern": 0.0}
        self.chaser_held = {"bow": False, "stern": False}
        self.ship_surface_cache = {}
        self.conversation = None
        self.shipyard_open = False
        self.job_board_open = False
        self.market_open = False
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

    def open_world_selection(self, action="new"):
        self.world_selection_worlds = world_data.discover_worlds()
        self.world_selection_action = action
        self.pending_load_world_record = None
        self.menu_selection = 0
        self.menu_scroll = 0
        self.menu_mode = "world_select"

    def select_world_for_menu(self, record):
        action = getattr(self, "world_selection_action", "new")
        selected_world_id = record["id"]
        if action == "load":
            self.load_return_selection = self.menu_selection
            self.pending_load_world_record = record
            self.open_load_menu("world_select", world_record=record)
            return
        if selected_world_id != world_data.ACTIVE_WORLD_ID:
            world_data.activate_world(selected_world_id)
        self.world_id = selected_world_id
        self.world_name = record["name"]
        if not self._initialise_selected_world():
            return
        self.start_new_voyage()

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

    def menu_visible_count(self, option_count):
        width, height = self.screen.get_size()
        panel_height = min(max(410, 230 + option_count * 58), height - 40)
        return max(1, min(option_count, (panel_height - 200) // 56))

    def update_menu_scroll(self, option_count):
        visible = self.menu_visible_count(option_count)
        if self.menu_selection < self.menu_scroll:
            self.menu_scroll = self.menu_selection
        elif self.menu_selection >= self.menu_scroll + visible:
            self.menu_scroll = self.menu_selection - visible + 1
        self.menu_scroll = max(0, min(self.menu_scroll, max(0, option_count - visible)))

    def menu_option_rects(self, option_count):
        width, height = self.screen.get_size()
        panel_width = min(860, width - 50)
        panel_height = min(max(410, 230 + option_count * 58), height - 40)
        panel = pygame.Rect((width - panel_width) // 2, (height - panel_height) // 2, panel_width, panel_height)
        visible = self.menu_visible_count(option_count)
        start = max(0, min(self.menu_scroll, max(0, option_count - visible)))
        return [pygame.Rect(panel.x + 42, panel.y + 150 + row * 54, panel.width - 84, 48)
                for row in range(min(visible, option_count - start))], start

    def handle_menu_click(self, position):
        if self.save_dialog_open:
            return False
        if self.menu_mode == "world_select":
            options = [record["name"] for record in getattr(self, "world_selection_worlds", [])]
        elif self.menu_mode == "main":
            options = ["New Voyage", "Load Voyage", "Captain's Guide", "Game Settings", "Quit"]
        elif self.menu_mode == "settings":
            options = self.settings_menu_options()
        elif self.menu_mode == "pause":
            options = ["Resume Sailing", "Save Voyage", "Load Voyage", "Captain's Guide", "Game Settings", "Main Menu", "Quit"]
        elif self.menu_mode == "game_over":
            options = ["Load Last Save", "Choose a Save", "Return to Main Menu", "Quit"]
        elif self.menu_mode == "load":
            options = self.load_menu_save_files()
        else:
            return False
        rects, start = self.menu_option_rects(len(options))
        for offset, rect in enumerate(rects):
            if rect.collidepoint(position):
                self.menu_selection = start + offset
                if self.menu_mode == "settings" and self.menu_selection in (0, 1, 2):
                    direction = -0.05 if position[0] < rect.centerx else 0.05
                    self.adjust_selected_setting(direction)
                else:
                    self.handle_menu_key(pygame.K_RETURN)
                return True
        return True

    def open_load_menu(self, return_mode="main", world_record=None):
        cannon_held = getattr(self, "cannon_held", None)
        if isinstance(cannon_held, dict):
            cannon_held[-1] = False
            cannon_held[1] = False
        self.load_return_mode = return_mode
        self.pending_load_world_record = world_record
        self.menu_mode = "load"
        self.menu_selection = 0
        self.menu_scroll = 0
        self.load_scroll = 0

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

    def handle_menu_key(self, key):
        if self.save_dialog_open:
            if key == pygame.K_ESCAPE:
                self.cancel_save_dialog()
            elif key == pygame.K_BACKSPACE:
                self.save_name_input = self.save_name_input[:-1]
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.finish_save_dialog()
            return

        if self.menu_mode == "game_over":
            options = ["Load Last Save", "Choose a Save", "Return to Main Menu", "Quit"]
            if key in (pygame.K_UP, pygame.K_w):
                self.menu_selection = (self.menu_selection - 1) % len(options)
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.menu_selection = (self.menu_selection + 1) % len(options)
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                choice = options[self.menu_selection]
                if choice == "Load Last Save":
                    self.load_last_save()
                elif choice == "Choose a Save":
                    self.open_load_menu("game_over")
                elif choice == "Return to Main Menu":
                    self.menu_mode = "main"
                    self.menu_selection = 0
                    self.menu_scroll = 0
                else:
                    self.running = False
            return

        if self.menu_mode == "pause" and key in (pygame.K_ESCAPE, pygame.K_F9, pygame.K_p):
            self.menu_mode = None
            return

        if self.menu_mode == "guide":
            if key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_g):
                self.menu_mode = self.guide_return_mode or "main"
                return
            if key in (pygame.K_LEFT, pygame.K_a):
                self.guide_page_index = (self.guide_page_index - 1) % len(self.guide_pages())
            elif key in (pygame.K_RIGHT, pygame.K_d):
                self.guide_page_index = (self.guide_page_index + 1) % len(self.guide_pages())
            elif key in (pygame.K_UP, pygame.K_w):
                self.guide_scroll = max(0, self.guide_scroll - 1)
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.guide_scroll += 1
            return

        if self.menu_mode == "world_select":
            worlds = getattr(self, "world_selection_worlds", [])
            if key == pygame.K_ESCAPE:
                self.menu_mode = "main"
                self.menu_selection = 0
            elif worlds and key in (pygame.K_UP, pygame.K_w):
                self.menu_selection = (self.menu_selection - 1) % len(worlds)
                self.update_menu_scroll(len(worlds))
            elif worlds and key in (pygame.K_DOWN, pygame.K_s):
                self.menu_selection = (self.menu_selection + 1) % len(worlds)
                self.update_menu_scroll(len(worlds))
            elif worlds and key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.select_world_for_menu(worlds[self.menu_selection])
            return

        if self.menu_mode == "main":
            options = ["New Voyage", "Load Voyage", "Captain's Guide", "Game Settings", "Quit"]
        elif self.menu_mode == "settings":
            options = self.settings_menu_options()
        elif self.menu_mode == "pause":
            options = ["Resume Sailing", "Save Voyage", "Load Voyage", "Captain's Guide", "Game Settings", "Main Menu", "Quit"]
        elif self.menu_mode == "load":
            options = self.load_menu_save_files()
            if key == pygame.K_ESCAPE:
                self.menu_mode = self.load_return_mode or "main"
                self.pending_load_world_record = None
                if self.menu_mode == "world_select":
                    worlds = getattr(self, "world_selection_worlds", [])
                    self.menu_selection = max(0, min(getattr(self, "load_return_selection", 0), max(0, len(worlds) - 1)))
                    self.menu_scroll = 0
                    self.update_menu_scroll(len(worlds))
                return
            if not options:
                if key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.menu_mode = self.load_return_mode or "main"
                    self.pending_load_world_record = None
                    if self.menu_mode == "world_select":
                        worlds = getattr(self, "world_selection_worlds", [])
                        self.menu_selection = max(0, min(getattr(self, "load_return_selection", 0), max(0, len(worlds) - 1)))
                        self.menu_scroll = 0
                        self.update_menu_scroll(len(worlds))
                return
            if key in (pygame.K_UP, pygame.K_w):
                self.menu_selection = (self.menu_selection - 1) % len(options)
                self.update_menu_scroll(len(options))
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.menu_selection = (self.menu_selection + 1) % len(options)
                self.update_menu_scroll(len(options))
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.load_selected_save()
            return
        else:
            return

        if self.menu_mode == "settings":
            if key in (pygame.K_UP, pygame.K_w):
                self.menu_selection = (self.menu_selection - 1) % len(options)
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.menu_selection = (self.menu_selection + 1) % len(options)
            elif key in (pygame.K_LEFT, pygame.K_a):
                self.adjust_selected_setting(-0.05)
            elif key in (pygame.K_RIGHT, pygame.K_d):
                self.adjust_selected_setting(0.05)
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                choice = options[self.menu_selection]
                if self.menu_selection in (0, 1, 2):
                    self.adjust_selected_setting(0.05)
                elif self.menu_selection == 3:
                    self.set_auto_combat_slowdown(not self.auto_slowdown_under_attack)
                elif self.menu_selection == 4:
                    self.set_show_help(not self.show_help)
                elif choice == "Reset defaults":
                    self.reset_user_settings()
                elif choice == "Back":
                    self.close_settings_menu()
            elif key == pygame.K_ESCAPE:
                self.close_settings_menu()
            return

        if key in (pygame.K_UP, pygame.K_w):
            self.menu_selection = (self.menu_selection - 1) % len(options)
            self.update_menu_scroll(len(options))
        elif key in (pygame.K_DOWN, pygame.K_s):
            self.menu_selection = (self.menu_selection + 1) % len(options)
            self.update_menu_scroll(len(options))
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            choice = options[self.menu_selection]
            if self.menu_mode == "main":
                if choice == "New Voyage":
                    self.open_world_selection("new")
                elif choice == "Load Voyage":
                    self.open_world_selection("load")
                elif choice == "Captain's Guide":
                    self.open_guide("main")
                elif choice == "Game Settings":
                    self.open_settings("main")
                else:
                    self.running = False
            elif self.menu_mode == "pause":
                if choice == "Resume Sailing":
                    self.menu_mode = None
                elif choice == "Save Voyage":
                    self.begin_save_dialog(return_to_pause=True)
                elif choice == "Load Voyage":
                    self.open_load_menu("pause")
                elif choice == "Captain's Guide":
                    self.open_guide("pause")
                elif choice == "Game Settings":
                    self.open_settings("pause")
                elif choice == "Main Menu":
                    self.menu_mode = "main"
                    self.menu_selection = 0
                else:
                    self.running = False

    def settings_menu_options(self):
        return [
            f"Text size: {round(self.text_scale * 100)}%",
            f"Sound effects: {round(self.effects_volume * 100)}%",
            f"Sea ambience: {round(self.ambience_volume * 100)}%",
            f"Automatically reduce speed under attack: {'On' if self.auto_slowdown_under_attack else 'Off'}",
            f"Bottom-right controls cheatsheet: {'On' if self.show_help else 'Off'}",
            "Reset defaults",
            "Back",
        ]

    def adjust_selected_setting(self, amount):
        if self.menu_selection == 0:
            self.adjust_text_scale(amount)
        elif self.menu_selection == 1:
            self.adjust_audio_volume("effects", amount)
        elif self.menu_selection == 2:
            self.adjust_audio_volume("ambience", amount)
        elif self.menu_selection == 3:
            self.set_auto_combat_slowdown(amount > 0)
        elif self.menu_selection == 4:
            self.set_show_help(amount > 0)

    def set_show_help(self, enabled):
        self.show_help = bool(enabled)
        self.save_user_settings()

    def set_auto_combat_slowdown(self, enabled):
        self.auto_slowdown_under_attack = bool(enabled)
        if getattr(self, "_world_state_ready", False):
            if not self.auto_slowdown_under_attack:
                self.combat_speed_override_timer = 0.0
                self.simulation_speed = float(self.requested_simulation_speed)
                self.toast_message("Automatic combat slow-down disabled.", 2.8)
            else:
                if self.player_under_attack():
                    self.combat_speed_override_timer = 3.0
                    self.simulation_speed = 1.0
                self.toast_message("Automatic combat slow-down enabled.", 2.8)
        self.save_user_settings()

    def open_settings(self, return_mode="main"):
        self.settings_return_mode = return_mode
        self.menu_mode = "settings"
        self.menu_selection = 0

    def close_settings_menu(self):
        return_mode = getattr(self, "settings_return_mode", "main") or "main"
        self.menu_mode = return_mode
        self.menu_selection = 3 if return_mode == "main" else 4

    def open_guide(self, return_mode="main"):
        self.guide_return_mode = return_mode
        self.guide_page_index = 0
        self.guide_scroll = 0
        self.menu_mode = "guide"

    def guide_pages(self):
        return [
            ("GETTING UNDER WAY", [
                "Your first voyage begins at the principal harbour of the world you selected. Visit the harbour office and speak with the local harbourmaster; there may be a passage or a useful introduction waiting for you.",
                "Up sets more sail; Down reefs it. Left and Right steer. O deploys oars when the wind is unhelpful. Momentum matters, so slow down before entering a harbour.",
                "L takes the nearest available harbour berth or casts off. When close to a pier, the prompt tells you when docking is possible. E reopens port services while berthed.",
                "Use the mouse wheel to zoom around the pointer, drag the chart to look around, and press C to centre the view on your ship.",
                "Double-click any open-water position in the sailing view or atlas to send the first mate there; double-click a port to navigate into its harbour. The first mate plots around islands and reefs and refuses a destination on land or reef. Any arrow key takes the helm back.",
            ]),
            ("COMBAT & YOUR FLEET", [
                "Hold A to fire the port-side guns; hold D for starboard. Keep the enemy on the correct side of your ship and allow each gun time to reload.",
                "A bow-and-stern chaser refit fires forward with W and aft with S while at sea. Traditional broadsides fire to port with A and starboard with D.",
                "Long Nines travel farther, Demi-cannons hit harder, Carronades devastate at close range and Swivel Guns reload rapidly. Each cannon type trades range, damage and reload speed.",
                "Powder smoke, recoil and impact sounds help show when a broadside has fired or landed. Watch your hull indicator and repair at a shipyard.",
                "Your escorts obey F (fight), H (hold fire), G (gather) and V (follow). In a port, open Fleet Orders and hold Shift while selecting ship rows to select a range; Park Selected Escorts lays up the selected escorts, and Unpark Selected Escorts recommissions those at the current port.",
                f"Pirate bands actively attack nearby flagships and escorts, manoeuvre to bring their broadsides to bear, and lead moving targets. Hitting one pirate provokes its surviving band; a friendly standing with the {FACTION_SETTINGS['PIRATE_FACTION']} can discourage ordinary crews.",
                "Hostile merchant or naval vessels can return fire when you enter their gun range. A stray cannonball can turn a friendly ship hostile, so check your target before firing.",
            ]),
            ("CHARTS & DISCOVERIES", [
                "M opens the full atlas. Use the wheel or +/- to zoom, drag to pan, and Home to reset the chart. The bottom selector groups and colours ports by faction or hostility; blue diamonds mark your living escorts.",
                "Gold route markers show your active story objective; discovered wrecks and reefs are marked on the chart.",
                "Some voyages require several port calls. Dock at each marked waypoint in order; the compass and gold marker advance after every completed stop. Reaching the final port too early will not complete the contract.",
                "Red shaded water marks reefs. Give them room: crossing a reef damages hull, and NPC captains try to steer clear of them.",
                "Approach a shipwreck and press R to inspect it. Surface cargo is safer; deep salvage can be more rewarding but may damage your ship.",
                "Bottles, treasure charts and riddles can lead to hidden cays. Press T to review charts you have recovered; use R at the marked beach.",
            ]),
            ("PEOPLE, PORTS & SAVES", [
                "Q opens local conversations. Not every conversation is a job: people may offer rumours, introductions, unusual goods, secrets or dishonest bargains.",
                "The harbour office has authored stories and an ordinary job board. Several routine jobs can be active together; the main story is tracked separately.",
                "B opens the shipyard. Y opens the port market: compare changing prices, buy and sell cargo, and plan profitable routes. Your hold has a fixed capacity, improved by cargo refits.",
                "I opens faction diplomacy; N follows named admirals, pirate captains and merchant commanders. Supplying scarce goods can help a faction, while contraband may anger customs officers.",
                "J opens your journal. F5 saves a named voyage at your last docked port, even while at sea. P, Esc or F9 opens the pause menu; press P again to resume.",
            ]),
        ]

    def draw_main_menu(self):
        self.draw_menu_panel("MARE LIBERUM", f"A captain's life under sail in {ACTIVE_WORLD_NAME}", 
                             ["New Voyage", "Load Voyage", "Captain's Guide", "Game Settings", "Quit"],
                             selected=self.menu_selection, footer="Up / Down: choose    Enter: select")

    def draw_settings_menu(self):
        self.draw_menu_panel("GAME SETTINGS", "Adjust gameplay, text and sound preferences. Changes are saved automatically.",
                             self.settings_menu_options(), selected=self.menu_selection,
                             footer="Left / Right adjusts settings and toggles options    Enter: toggle    Esc: back")

    def draw_pause_menu(self):
        self.draw_menu_panel("PAUSED", "The sea can wait a moment, captain.",
                             ["Resume Sailing", "Save Voyage", "Load Voyage", "Captain's Guide", "Game Settings", "Main Menu", "Quit"],
                             selected=self.menu_selection, footer="P / Esc / F9: resume    Enter: select")

    def draw_guide_menu(self):
        width, height = self.screen.get_size()
        shade = pygame.Surface((width, height), pygame.SRCALPHA)
        shade.fill((8, 17, 21, 220))
        self.screen.blit(shade, (0, 0))
        panel_width = min(980, width - 48)
        panel_height = min(690, height - 44)
        panel = pygame.Rect((width - panel_width) // 2, (height - panel_height) // 2, panel_width, panel_height)
        pygame.draw.rect(self.screen, (35, 24, 18), panel.inflate(12, 12), border_radius=12)
        pygame.draw.rect(self.screen, (111, 72, 41), panel, border_radius=9)
        pygame.draw.rect(self.screen, (229, 199, 145), panel.inflate(-8, -8), 2, border_radius=7)
        pages = self.guide_pages()
        page_index = max(0, min(self.guide_page_index, len(pages) - 1))
        title, paragraphs = pages[page_index]
        heading = fit_text_surface(self.big_font, "CAPTAIN'S GUIDE", (248, 220, 169), panel.width - 70, 58)
        self.screen.blit(heading, heading.get_rect(center=(panel.centerx, panel.y + 52)))
        subtitle = fit_text_surface(self.small_font, title, (246, 210, 151), panel.width - 70, 32)
        self.screen.blit(subtitle, subtitle.get_rect(center=(panel.centerx, panel.y + 105)))
        pygame.draw.line(self.screen, (151, 111, 69), (panel.x + 32, panel.y + 132), (panel.right - 32, panel.y + 132), 2)
        content = pygame.Rect(panel.x + 38, panel.y + 154, panel.width - 76, panel.height - 215)
        previous_clip = self.screen.get_clip()
        self.screen.set_clip(content)
        font = self.small_font
        line_step = max(24, font.get_linesize() + 6)
        rows = []
        for paragraph in paragraphs:
            rows.extend(wrap_text(font, paragraph, content.width - 18))
            rows.append("")
        max_rows = max(1, content.height // line_step)
        self.guide_scroll = max(0, min(self.guide_scroll, max(0, len(rows) - max_rows)))
        for row_index, line in enumerate(rows[self.guide_scroll:self.guide_scroll + max_rows]):
            y = content.y + row_index * line_step
            if line:
                surf = fit_text_surface(font, line, (245, 232, 202), content.width - 18, line_step - 2)
                self.screen.blit(surf, (content.x + 8, y))
        self.screen.set_clip(previous_clip)
        footer = f"Page {page_index + 1} of {len(pages)}    Left / Right: sections    Up / Down: scroll    Esc / Enter: back"
        foot = fit_text_surface(self.tiny_font, footer, (225, 205, 169), panel.width - 50, 25)
        self.screen.blit(foot, foot.get_rect(center=(panel.centerx, panel.bottom - 28)))

    def draw_load_menu(self):
        saves = self.load_menu_save_files()
        labels = []
        for save in saves:
            try:
                data = json.loads(save.read_text(encoding="utf-8"))
                port = data.get("last_berth", {}).get("port", "Unknown harbour")
                captain = data.get("captain", {})
                gold = format_gold(captain.get("gold", 0))
                labels.append(f"{save.stem}   —   {port}   —   {gold} gold")
            except Exception:
                labels.append(f"{save.stem}   —   unreadable save")
        if not labels:
            labels = ["No saved voyages found"]
        record = getattr(self, "pending_load_world_record", None)
        world_name = record["name"] if record is not None else getattr(self, "world_name", "")
        subtitle = f"{world_name}: choose a saved captain's log." if world_name else "Choose a saved captain's log."
        self.draw_menu_panel("LOAD A VOYAGE", subtitle, labels,
                             selected=self.menu_selection, footer="Up / Down: choose    Enter: load    Esc: back")

    def draw_save_dialog(self):
        self.draw_menu_panel("SAVE VOYAGE", "Choose a name for this captain's log.",
                             [f"Name: {self.save_name_input}_", "Press Enter to save    Esc to cancel"],
                             selected=0, footer=f"Your ship will be berthed at {self.last_docked_port} when loaded.")

    def draw_menu_panel(self, title_text, subtitle, options, selected=0, footer=""):
        width, height = self.screen.get_size()
        shade = pygame.Surface((width, height), pygame.SRCALPHA)
        shade.fill((8, 17, 21, 205))
        self.screen.blit(shade, (0, 0))
        panel_width = min(860, width - 50)
        panel_height = min(max(410, 230 + len(options) * 58), height - 40)
        panel = pygame.Rect((width - panel_width) // 2, (height - panel_height) // 2, panel_width, panel_height)
        pygame.draw.rect(self.screen, (35, 24, 18), panel.inflate(12, 12), border_radius=12)
        pygame.draw.rect(self.screen, (111, 72, 41), panel, border_radius=9)
        pygame.draw.rect(self.screen, (229, 199, 145), panel.inflate(-8, -8), 2, border_radius=7)
        previous_clip = self.screen.get_clip()
        self.screen.set_clip(panel)
        title = fit_text_surface(self.big_font, title_text, (248, 220, 169), panel.width - 70, 58)
        self.screen.blit(title, title.get_rect(center=(panel.centerx, panel.y + 57)))
        sub = fit_text_surface(self.small_font, subtitle, (234, 215, 182), panel.width - 70, 34)
        self.screen.blit(sub, sub.get_rect(center=(panel.centerx, panel.y + 112)))
        row_height = 48
        visible_count = max(1, min(len(options), (panel.height - 200) // 56))
        start = max(0, min(getattr(self, "menu_scroll", 0), max(0, len(options) - visible_count)))
        for row in range(visible_count):
            index = start + row
            if index >= len(options):
                break
            y = panel.y + 150 + row * 54
            rect = pygame.Rect(panel.x + 42, y, panel.width - 84, row_height)
            if index == selected:
                pygame.draw.rect(self.screen, (219, 185, 126), rect, border_radius=5)
                color = (43, 29, 20)
            else:
                pygame.draw.rect(self.screen, (69, 48, 33), rect, border_radius=5)
                color = (246, 227, 190)
            label = fit_text_surface(self.small_font, str(options[index]), color, rect.width - 32, rect.height - 8)
            self.screen.blit(label, label.get_rect(midleft=(rect.x + 16, rect.centery)))
        foot = fit_text_surface(self.tiny_font, footer, (225, 205, 169), panel.width - 60, 25)
        self.screen.blit(foot, foot.get_rect(center=(panel.centerx, panel.bottom - 29)))
        self.screen.set_clip(previous_clip)
