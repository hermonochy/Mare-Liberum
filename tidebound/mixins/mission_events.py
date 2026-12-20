from ..common import *
from ..mission_system import MissionParser
from ..mission_expression import MissionExpression, MissionExpressionError


class MissionEventsMixin:
    EVENT_STATUSES = {"waiting", "scheduled", "active", "cooldown", "completed", "disabled"}
    REPAIRED_MISSION_FILES = frozenset({
        "103_a_reef_of_burning_sails.mission",
        "104_the_mutiny_at_kings_sounding.mission",
        "105_a_captains_two_oaths.mission",
        "106_the_black_armadas_wake.mission",
        "107_the_price_of_the_crown.mission",
        "108_one_flag_for_the_dead.mission",
        "109_the_passage_of_no_return.mission",
        "122_a_governors_safe_conduct.mission",
        "123_the_crowns_muster.mission",
        "124_the_fort_of_quiet_guns.mission",
        "125_a_royal_debt.mission",
        "126_the_patrols_oath.mission",
        "127_the_free_captains_assembly.mission",
        "128_a_vote_in_saltwater.mission",
        "129_a_powder_kegs_price.mission",
        "130_no_flag_at_the_quay.mission",
        "131_a_harbours_word.mission",
        "132_the_crowns_hidden_squadron.mission",
        "133_the_garrison_of_the_drowned_key.mission",
        "134_the_kings_diver.mission",
        "135_a_war_beneath_the_flags.mission",
        "136_the_crowns_share.mission",
        "137_the_free_fleet_musters.mission",
        "138_the_captains_mutiny.mission",
        "139_powder_keg_at_crowns_fall.mission",
        "140_no_captains_chains.mission",
        "141_the_charter_of_three_harbours.mission",
        "142_the_kings_last_squadron.mission",
        "143_a_governors_choice.mission",
        "144_the_fleet_at_kings_sounding.mission",
        "145_the_admiraltys_reckoning.mission",
        "146_the_crowns_price.mission",
        "147_a_council_of_captains.mission",
        "148_the_gallows_key_mutiny.mission",
        "149_the_free_ports_trial.mission",
        "150_the_last_black_flag.mission",
        "151_a_fleet_without_masters.mission",
        "99_the_harbours_last_lantern.mission",
    })

    def initialise_mission_events(self):
        self.world_flags = {}
        self.mission_event_fleet_strength = {}
        self.ambient_mission_states = {
            mission.mission_id: {
                "status": "waiting",
                "trigger_count": 0,
                "cooldown_remaining": 0.0,
            }
            for mission in self.missions
            if getattr(mission, "ambient", False) or getattr(mission, "offer_at", "port") != "port" or getattr(mission, "offer_expression", "")
        }
        self.dynamic_islands = []
        self.mission_event_states = {
            event["id"]: {
                "status": "waiting",
                "trigger_count": 0,
                "remaining": None,
                "cooldown_remaining": 0.0,
                "active_fleets": [],
                "enabled": event["enabled"],
                "last_outcome": "",
                "conditions_met": False,
                "spawn_failed": False,
                "resolution_pending": False,
                "fleet_serial": 0,
                "random_rolls": {},
            }
            for event in self.mission_events
        }

    def restore_mission_event_state(self, saved_states=None, saved_flags=None, saved_ambient=None, saved_islands=None):
        self.initialise_mission_events()
        if isinstance(saved_flags, dict):
            self.world_flags.update(saved_flags)
        if not isinstance(saved_states, dict):
            saved_states = {}
        for event_id, saved in saved_states.items():
            if event_id not in self.mission_event_states or not isinstance(saved, dict):
                continue
            current = self.mission_event_states[event_id]
            status = str(saved.get("status", current["status"]))
            current["status"] = status if status in self.EVENT_STATUSES else "waiting"
            current["trigger_count"] = max(0, int(saved.get("trigger_count", 0)))
            remaining = saved.get("remaining")
            current["remaining"] = None if remaining is None else max(0.0, float(remaining))
            current["cooldown_remaining"] = max(0.0, float(saved.get("cooldown_remaining", 0.0)))
            fleets = saved.get("active_fleets", [])
            current["active_fleets"] = [str(value) for value in fleets if value] if isinstance(fleets, list) else []
            current["enabled"] = bool(saved.get("enabled", current["enabled"]))
            current["last_outcome"] = str(saved.get("last_outcome", ""))
            current["conditions_met"] = bool(saved.get("conditions_met", False))
            current["spawn_failed"] = False
            current["resolution_pending"] = bool(saved.get("resolution_pending", False))
            current["fleet_serial"] = max(0, int(saved.get("fleet_serial", 0)))
            rolls = saved.get("random_rolls", {})
            current["random_rolls"] = dict(rolls) if isinstance(rolls, dict) else {}
        if isinstance(saved_ambient, dict):
            for mission_id, saved in saved_ambient.items():
                if mission_id not in self.ambient_mission_states or not isinstance(saved, dict):
                    continue
                current = self.ambient_mission_states[mission_id]
                status = str(saved.get("status", "waiting"))
                current["status"] = status if status in {"waiting", "active", "completed"} else "waiting"
                current["trigger_count"] = max(0, int(saved.get("trigger_count", 0)))
                current["cooldown_remaining"] = max(0.0, float(saved.get("cooldown_remaining", 0.0)))
        mission_states = getattr(self, "mission_states", {})
        for mission in self.missions:
            state = self.ambient_mission_states.get(mission.mission_id)
            if (
                state is not None
                and state["status"] == "completed"
                and mission_states.get(mission.mission_id, "available") == "available"
                and mission.path.name in self.REPAIRED_MISSION_FILES
            ):
                state["status"] = "waiting"
                state["cooldown_remaining"] = 0.0
        if isinstance(saved_islands, list):
            for island in saved_islands:
                if not isinstance(island, dict) or not isinstance(island.get("polygon"), list):
                    continue
                polygon = [(float(point[0]), float(point[1])) for point in island["polygon"] if isinstance(point, (list, tuple)) and len(point) == 2]
                if len(polygon) < 3:
                    continue
                record = {"name": str(island.get("name", "Uncharted Cay")), "polygon": polygon, "revealed": bool(island.get("revealed", True))}
                if not any(item["name"] == record["name"] for item in self.dynamic_islands):
                    self.dynamic_islands.append(record)
                    self.land.append(polygon)

    def set_world_flag(self, key, value=True):
        key = str(key).strip()
        if key:
            self.world_flags[key] = value

    def mission_expression_context(self):
        def mission_state_value(target):
            mission = self.find_event_mission(target)
            return self.mission_state(mission) if mission else "missing"

        def time_since_mission(target):
            mission = self.find_event_mission(target)
            if mission is None:
                return 0.0
            completed_at = self.world_flags.get(f"mission_completed_at:{mission.mission_id}")
            if completed_at is None:
                return 1e9 if self.mission_state(mission) == "done" else 0.0
            try:
                return max(0.0, float(self.world_time) - float(completed_at))
            except (TypeError, ValueError):
                return 0.0

        def near_port(name, radius=1200.0):
            port = self.ports_by_name.get(str(name))
            return bool(port and math.hypot(port.x - self.ship_x, port.y - self.ship_y) <= float(radius))

        def distance_to_port(name):
            port = self.ports_by_name.get(str(name))
            return math.hypot(port.x - self.ship_x, port.y - self.ship_y) if port else 1e12

        def island_center(name):
            for island in self.dynamic_islands:
                if island["name"] == str(name):
                    polygon = island["polygon"]
                    return (sum(x for x, _ in polygon) / len(polygon), sum(y for _, y in polygon) / len(polygon))
            for site in self.treasure_sites:
                if site.island_name == str(name) or site.treasure_id == str(name):
                    return (sum(x for x, _ in site.polygon) / len(site.polygon), sum(y for _, y in site.polygon) / len(site.polygon))
            return None

        def near_island(name):
            center = island_center(name)
            return bool(center and math.hypot(center[0] - self.ship_x, center[1] - self.ship_y) <= 900.0)

        def island_known(name):
            return bool(self.world_flags.get(f"island_discovered:{name}", False) or any(item["name"] == str(name) for item in self.dynamic_islands))

        def wreck_named(name):
            return next((item for item in self.shipwrecks if item.wreck_id == str(name) or item.name == str(name)), None)

        def near_wreck(name):
            wreck = wreck_named(name)
            return bool(wreck and math.hypot(wreck.x - self.ship_x, wreck.y - self.ship_y) <= 800.0)

        def wreck_known(name):
            wreck = wreck_named(name)
            return bool(wreck and wreck.discovered)

        def ships_nearby(radius=1200.0, faction=""):
            ships = [ship for ship in self.pirates if not ship.dead and ship.hull > 0]
            ships.extend(ship for ship in self.traffic_ships if ship.hull > 0)
            return sum(1 for ship in ships if math.hypot(ship.x - self.ship_x, ship.y - self.ship_y) <= float(radius) and (not faction or getattr(ship, "faction", "") == str(faction)))

        variables = {
            "gold": self.gold,
            "time": self.world_time,
            "world_time": self.world_time,
            "at_sea": self.docked_port is None,
            "docked": self.docked_port is not None,
            "docked_port": self.docked_port or "",
            "region": self.current_player_region(),
            "ship_class": self.current_ship,
            "hull": self.player_hull,
            "hull_percent": 100.0 * self.player_hull / max(1, self.player_max_hull),
            "wind_strength": float(self.wind_strength),
            "wind_angle": float(self.wind_angle),
            "sail_setting": float(self.sail_setting),
            "sail_percent": float(self.sail_setting) * 100.0,
            "oars_deployed": bool(self.oars_deployed),
            "speed": math.hypot(self.ship_vx, self.ship_vy),
            "fleet": sum(1 for ship in self.fleet if ship.hull > 0 and not ship.sinking and not getattr(ship, "mission_support_for", "") and not getattr(ship, "parked_port", "")),
            "escorts": sum(1 for ship in self.fleet if ship.hull > 0 and not ship.sinking and not getattr(ship, "mission_support_for", "") and not getattr(ship, "parked_port", "")),
            "fleet_power": self.player_fleet_power(),
            "jobs": self.completed_day_jobs,
            "relics": len(self.relics),
            "unique_items": len(self.unique_items),
            "cargo_load": self.cargo_load(),
            "cargo_free_space": self.cargo_free_space(),
            "nearby_ships": ships_nearby(),
            "player_speed": math.hypot(self.ship_vx, self.ship_vy),
            "random": lambda: self.rng.uniform(0.0, 100.0),
        }
        functions = {
            "flag": lambda key: self.world_flags.get(str(key), False),
            "variable": lambda key: self.world_flags.get(str(key), False),
            "var": lambda key: self.world_flags.get(str(key), False),
            "visited": lambda name: bool(self.world_flags.get(f"visited_port:{name}", False)),
            "visits": lambda name: int(self.world_flags.get(f"port_visits:{name}", 0)),
            "mission": mission_state_value,
            "since_mission": time_since_mission,
            "event": lambda key: self.mission_event_states.get(str(key), {}).get("status", "missing"),
            "standing": lambda faction: self.faction_standing(str(faction)),
            "upgrade": lambda key: int(self.upgrades.get(str(key), 0)),
            "cargo": lambda good: self.cargo_quantity(str(good)),
            "near_port": near_port,
            "distance_to_port": distance_to_port,
            "near_island": near_island,
            "island_known": island_known,
            "near_wreck": near_wreck,
            "wreck_known": wreck_known,
            "ships_nearby": ships_nearby,
            "has_mission": lambda target: mission_state_value(target) in {"active", "done"},
            "has_flag": lambda key: bool(self.world_flags.get(str(key), False)),
            "port_faction": lambda name: getattr(self.ports_by_name.get(str(name)), "faction", "") if self.ports_by_name.get(str(name)) else "",
        }
        return variables, functions

    def evaluate_mission_script_expression(self, expression):
        variables, functions = self.mission_expression_context()
        return bool(MissionExpression(expression).evaluate(variables, functions))

    def update_active_mission_encounters(self):
        if self.conversation is not None:
            return
        mission = self.active_mission()
        if mission is None or not mission.sections.get("encounter"):
            return
        vessels = [ship for ship in self.traffic_ships if ship.hull > 0]
        vessels.extend(ship for ship in self.pirates if not ship.dead and ship.hull > 0)
        nearby = sorted(
            (ship for ship in vessels if math.hypot(ship.x - self.ship_x, ship.y - self.ship_y) <= 650.0),
            key=lambda ship: math.hypot(ship.x - self.ship_x, ship.y - self.ship_y),
        )
        for vessel in nearby:
            key = f"mission_encounter:{mission.mission_id}:{vessel.name}"
            if self.world_flags.get(key):
                continue
            self.set_world_flag(key, True)
            self.start_conversation(mission, "encounter")
            return

    def update_ambient_missions(self, dt):
        if self.conversation is not None or not self.intro_mission_completed():
            return
        cache_key = (id(self.missions), len(self.missions))
        if getattr(self, "_ambient_mission_candidates_key", None) != cache_key:
            self._ambient_mission_candidates = tuple(sorted(
                (mission for mission in self.missions
                 if getattr(mission, "ambient", False)
                 or getattr(mission, "offer_at", "port") not in {"port", "any_port", "any_harbour", "any_harbor"}
                 or getattr(mission, "offer_expression", "")),
                key=lambda item: (-int(getattr(item, "priority", 0)), item.name),
            ))
            self._ambient_mission_candidates_key = cache_key
        candidates = self._ambient_mission_candidates
        for mission in candidates:
            state = self.ambient_mission_states.setdefault(mission.mission_id, {
                "status": "waiting", "trigger_count": 0, "cooldown_remaining": 0.0
            })
            if self.mission_state(mission) != "available":
                state["status"] = "completed"
                continue
            if state["status"] == "active":
                state["status"] = "waiting"
            if state["cooldown_remaining"] > 0.0:
                state["cooldown_remaining"] = max(0.0, state["cooldown_remaining"] - dt)
                continue
            maximum = int(getattr(mission, "max_triggers", 0))
            repeatable = bool(getattr(mission, "repeatable", False))
            if state["status"] == "completed" and not repeatable:
                continue
            if maximum and state["trigger_count"] >= maximum:
                state["status"] = "completed"
                continue
            if not getattr(mission, "ambient", False) and self.active_mission_id is not None:
                continue
            if not self.mission_offer_location_matches(mission):
                continue
            if not self.mission_is_visible(mission) or not self.requirements_met(mission):
                continue
            if mission.source and self.docked_port and mission.source != self.docked_port and mission.offer_at == "port":
                continue
            expression = getattr(mission, "offer_expression", "")
            try:
                if expression and not self.evaluate_mission_script_expression(expression):
                    continue
            except MissionExpressionError as error:
                self.add_journal(f"Mission scene '{mission.title}' has an invalid condition: {error}")
                state["status"] = "completed"
                continue
            state["status"] = "active"

            self.start_conversation(
                mission, "offer",
                continuation={"action": "finish_ambient_scene", "mission_id": mission.mission_id},
            )
            if self.conversation is not None:
                return

    def finish_ambient_scene(self, mission_id):
        mission = next((item for item in self.missions if item.mission_id == mission_id), None)
        if mission is None:
            return
        current = self.ambient_mission_states.setdefault(mission_id, {
            "status": "active", "trigger_count": 0, "cooldown_remaining": 0.0,
        })
        deferred = bool(self.world_flags.pop(f"mission_deferred:{mission.mission_id}", False))
        if deferred:
            current["status"] = "waiting"
            current["cooldown_remaining"] = max(12.0, min(30.0, float(mission.cooldown_seconds)))
        else:
            current["trigger_count"] += 1
            if self.mission_state(mission) in {"declined", "active", "done"}:
                current["status"] = "completed"
            elif mission.repeatable and (not mission.max_triggers or current["trigger_count"] < mission.max_triggers):
                current["status"] = "waiting"
                current["cooldown_remaining"] = max(0.0, float(mission.cooldown_seconds))
            else:
                current["status"] = "completed"

    @staticmethod
    def compare_event_value(current, expected, operator):
        try:
            if operator == "==":
                return current == expected
            if operator == "!=":
                return current != expected
            if operator == ">":
                return current > expected
            if operator == ">=":
                return current >= expected
            if operator == "<":
                return current < expected
            if operator == "<=":
                return current <= expected
            if operator == "in":
                return current in expected
            if operator == "not_in":
                return current not in expected
            if operator == "contains":
                return expected in current
        except (TypeError, ValueError):
            return False
        return False

    def current_player_region(self):
        if self.docked_port and self.docked_port in self.ports_by_name:
            return self.ports_by_name[self.docked_port].region
        nearest = min(
            self.ports,
            key=lambda port: math.hypot(port.x - self.ship_x, port.y - self.ship_y),
            default=None,
        )
        if nearest and math.hypot(nearest.x - self.ship_x, nearest.y - self.ship_y) <= 1500.0:
            return nearest.region
        return "Open Sea"

    def find_event_mission(self, target):
        target = str(target)
        return next((
            mission for mission in self.missions
            if mission.mission_id == target or mission.title == target or mission.name == target
        ), None)

    def mission_event_condition_value(self, condition):
        kind = condition["type"]
        if kind == "escort_count":
            return sum(1 for ship in self.fleet if ship.hull > 0 and not ship.sinking and not getattr(ship, "mission_support_for", "") and not getattr(ship, "parked_port", ""))
        if kind == "fleet_ship_count":
            escorts = sum(1 for ship in self.fleet if ship.hull > 0 and not ship.sinking and not getattr(ship, "mission_support_for", "") and not getattr(ship, "parked_port", ""))
            return escorts + int(self.player_hull > 0)
        if kind == "fleet_power":
            return self.player_fleet_power()
        if kind == "gold":
            return self.gold
        if kind == "world_time":
            return self.world_time
        if kind == "mission_state":
            target = condition.get("mission", condition.get("key", ""))
            mission = self.find_event_mission(target)
            return self.mission_state(mission) if mission else "missing"
        if kind == "faction_standing":
            return self.faction_standing(str(condition.get("faction", "")))
        if kind == "flag":
            return self.world_flags.get(str(condition.get("key", "")), condition.get("default"))
        if kind == "ship_class":
            return self.current_ship
        if kind == "ship_upgrade":
            return int(self.upgrades.get(str(condition.get("key", "")), 0))
        if kind == "hull_percent":
            return 100.0 * self.player_hull / max(1, self.player_max_hull)
        if kind == "completed_day_jobs":
            return self.completed_day_jobs
        if kind == "relic_count":
            return len(self.relics)
        if kind == "unique_item_count":
            return len(self.unique_items)
        if kind == "region":
            return self.current_player_region()
        if kind == "docked_port":
            return self.docked_port or ""
        if kind == "at_sea":
            return not bool(self.docked_port)
        if kind == "port_visited":
            port_name = str(condition.get("port", condition.get("key", "")))
            return bool(self.world_flags.get(f"visited_port:{port_name}", False))
        if kind == "port_visit_count":
            port_name = str(condition.get("port", condition.get("key", "")))
            return int(self.world_flags.get(f"port_visits:{port_name}", 0))
        if kind == "event_state":
            event_id = str(condition.get("event", condition.get("key", "")))
            return self.mission_event_states.get(event_id, {}).get("status", "missing")
        if kind == "cargo_quantity":
            good_id = str(condition.get("good", condition.get("key", "")))
            return self.cargo_quantity(good_id)
        if kind == "cargo_load":
            return self.cargo_load()
        if kind == "cargo_free_space":
            return self.cargo_free_space()
        if kind == "wind_strength":
            return float(self.wind_strength)
        if kind == "sail_setting":
            return float(self.sail_setting)
        if kind == "speed":
            return math.hypot(self.ship_vx, self.ship_vy)
        if kind == "current_port_faction":
            port = self.ports_by_name.get(self.docked_port or "")
            return port.faction if port else ""
        if kind == "near_port":
            name = str(condition.get("port", ""))
            port = self.ports_by_name.get(name)
            return bool(port and math.hypot(port.x - self.ship_x, port.y - self.ship_y) <= 1200.0)
        if kind == "distance_to_port":
            port = self.ports_by_name.get(str(condition.get("port", "")))
            return math.hypot(port.x - self.ship_x, port.y - self.ship_y) if port else 1e12
        if kind in {"near_island", "island_known", "near_wreck", "wreck_known"}:
            variables, functions = self.mission_expression_context()
            function = {
                "near_island": functions["near_island"],
                "island_known": functions["island_known"],
                "near_wreck": functions["near_wreck"],
                "wreck_known": functions["wreck_known"],
            }[kind]
            return function(condition.get("name", condition.get("key", "")))
        if kind == "port_faction":
            port = self.ports_by_name.get(str(condition.get("port", "")))
            return port.faction if port else ""
        if kind == "nearby_ships":
            radius = float(condition.get("radius", 1200.0))
            ships = [ship for ship in self.pirates if not ship.dead and ship.hull > 0]
            ships.extend(ship for ship in self.traffic_ships if ship.hull > 0)
            return sum(1 for ship in ships if math.hypot(ship.x - self.ship_x, ship.y - self.ship_y) <= radius)
        return None

    def evaluate_mission_event_condition(self, condition, random_rolls=None, ignore_random=False):
        random_rolls = random_rolls if random_rolls is not None else {}
        if "all" in condition:
            if not all(self.evaluate_mission_event_condition(child, random_rolls, ignore_random) for child in condition["all"]):
                return False
        if "any" in condition:
            if not any(self.evaluate_mission_event_condition(child, random_rolls, ignore_random) for child in condition["any"]):
                return False
        if "not" in condition and self.evaluate_mission_event_condition(condition["not"], random_rolls, ignore_random):
            return False
        if "type" not in condition:
            return True
        kind = condition["type"]
        if kind == "constant":
            return bool(condition.get("value", False))
        if kind == "random":
            if ignore_random:
                return True
            roll_id = str(condition.get("roll_id", "random"))
            if roll_id not in random_rolls:
                random_rolls[roll_id] = self.rng.uniform(0.0, 100.0)
            current = random_rolls[roll_id]
        else:
            current = self.mission_event_condition_value(condition)
        expected = condition.get("value")
        operator = str(condition.get("op", condition.get("operator", "=="))).lower()
        return self.compare_event_value(current, expected, operator)

    @staticmethod
    def vessel_combat_power(max_hull, guns, health_ratio=1.0):
        hull_rating = math.sqrt(max(1.0, float(max_hull)) / 100.0)
        gun_rating = math.sqrt(max(1.0, float(guns)) / 3.0)
        condition = 0.25 + 0.75 * max(0.0, min(1.0, float(health_ratio)))
        return (hull_rating * 0.58 + gun_rating * 0.42) * condition

    def player_fleet_power(self):
        flagship_stats = SHIP_CLASSES.get(self.current_ship, SHIP_CLASSES["Sloop"])
        flagship_guns = min(max_broadside_guns(self.current_ship), flagship_stats["guns"] + max(0, self.upgrades.get("cannons", 0)))
        total = self.vessel_combat_power(
            self.player_max_hull,
            flagship_guns,
            self.player_hull / max(1, self.player_max_hull),
        )
        for escort in self.fleet:
            if getattr(escort, "mission_support_for", "") or getattr(escort, "parked_port", ""):
                continue
            if escort.hull <= 0 or escort.sinking:
                continue
            stats = SHIP_CLASSES.get(escort.ship_type, SHIP_CLASSES["Sloop"])
            upgrades = getattr(escort, "upgrades", {}) or {}
            guns = min(max_broadside_guns(escort.ship_type), max(2, (stats["guns"] + max(0, upgrades.get("cannons", 0)) * 2) // 2))
            total += self.vessel_combat_power(
                escort.max_hull,
                guns,
                escort.hull / max(1, escort.max_hull),
            )
        return round(total, 3)

    def event_spawn_position(self, index, count, spawn_distance, occupied, land_polygons):
        base_angle = math.tau * index / max(1, count) + self.rng.uniform(-0.1, 0.1)
        ring = index // 10
        for attempt in range(220):
            angle = base_angle + attempt * 0.23
            radius = spawn_distance + ring * 260.0 + self.rng.uniform(-210.0, 210.0)
            x = self.ship_x + math.cos(angle) * radius
            y = self.ship_y + math.sin(angle) * radius
            if not (100.0 < x < WORLD_WIDTH - 100.0 and 100.0 < y < WORLD_HEIGHT - 100.0):
                continue
            if math.hypot(x - self.ship_x, y - self.ship_y) < 700.0:
                continue
            if not self.reef_clear_at(x, y, 105.0):
                continue
            if any(
                point_in_polygon((x, y), polygon)
                or nearest_polygon_edge(x, y, polygon)[1] < 70.0
                for polygon in land_polygons
            ):
                continue
            if any(math.hypot(x - port.x, y - port.y) < 320.0 for port in self.ports):
                continue
            if any(math.hypot(x - ship.x, y - ship.y) < 125.0 for ship in occupied):
                continue
            return x, y
        return None

    def event_ship_power(self, ship):
        return self.vessel_combat_power(ship.max_hull, ship.gun_count)

    def spawn_event_fleet(self, action, event_id, trigger_count, action_index, fleet_serial):
        ship_types = [
            str(ship_type) for ship_type in action.get("ship_types", ["Schooner", "Brigantine", "Brig", "Corvette", "Frigate", "Ship of the Line"])
            if str(ship_type) in SHIP_CLASSES
        ] or ["Schooner", "Brigantine", "Brig"]
        commander = str(action.get("commander", "")) or self.rng.choice(ADMIRAL_NAMES["pirate"])
        fleet_name = str(action.get("name", "Pirate Squadron"))
        attitude = str(action.get("attitude") or "hostile").lower()
        faction = str(action.get("faction") or FACTION_SETTINGS["PIRATE_FACTION"])
        minimum_ships = max(1, int(action.get("minimum_ships", action.get("min_ships", 6))))
        maximum_ships = max(minimum_ships, int(action.get("maximum_ships", action.get("max_ships", 48))))
        hard_maximum = max(maximum_ships, int(action.get("hard_maximum_ships", 128)))
        strength_ratio = max(0.1, float(action.get("strength_ratio", 1.0)))
        target_power = self.player_fleet_power() * strength_ratio

        def type_power(ship_type):
            stats = SHIP_CLASSES[ship_type]
            return self.vessel_combat_power(stats["hull"], min(max_broadside_guns(ship_type), stats["guns"]))

        selected_types = [self.rng.choice(ship_types) for _ in range(minimum_ships)]
        selected_power = sum(type_power(ship_type) for ship_type in selected_types)
        strongest_type = max(ship_types, key=type_power)
        while selected_power < target_power and len(selected_types) < maximum_ships:
            selected_types.append(strongest_type)
            selected_power += type_power(strongest_type)
        while selected_power < target_power and len(selected_types) < hard_maximum:
            selected_types.append(strongest_type)
            selected_power += type_power(strongest_type)

        fleet_id = f"event-{event_id}-{trigger_count}-{action_index}-{fleet_serial}"
        spawn_distance = max(1000.0, float(action.get("spawn_distance", 2200.0)))
        occupied = [ship for ship in self.pirates if not ship.dead]
        occupied.extend(ship for ship in self.traffic_ships if ship.hull > 0)
        occupied.extend(ship for ship in self.fleet if ship.hull > 0 and not getattr(ship, "parked_port", ""))
        land_polygons = self.collision_land_polygons()
        spawned = []

        for index, ship_type in enumerate(selected_types):
            position = self.event_spawn_position(
                index,
                len(selected_types),
                spawn_distance,
                occupied,
                land_polygons,
            )
            if position is None:
                continue
            x, y = position
            stats = SHIP_CLASSES[ship_type]
            quality = roll_ship_quality(self.rng)
            hull = max(1, int(round(stats["hull"] * ship_hull_quality(quality))))
            gun_count = min(max_broadside_guns(ship_type), max(1, int(stats["guns"])))
            name_pool = action.get("ship_names", [])
            if index < len(name_pool):
                name = str(name_pool[index])
                self.used_ship_names.add(name)
            else:
                name = generate_ship_name(self.rng, self.used_ship_names)
            heading = math.degrees(math.atan2(self.ship_y - y, self.ship_x - x)) % 360.0
            pirate = PirateShip(
                name=name,
                x=x,
                y=y,
                heading=heading,
                hull=hull,
                max_hull=hull,
                side_choice=self.rng.choice([-1, 1]),
                wander=self.rng.random() * 6.0,
                objective_target=False,
                ship_type=ship_type,
                fleet_id=fleet_id,
                commander_name=commander,
                formation_slot=index,
                fleet_morale=1.0,
                retreating=False,
                fleet_size=len(selected_types),
                player_attitude=attitude,
                player_provoked=attitude == "hostile",
                event_id=event_id,
                gun_count=gun_count,
                reload_seconds=max(1.2, float(stats["reload"])),
                cannon_type=roll_npc_cannon_type(self.rng, ship_type, faction),
                quality=quality,
            )
            pirate.faction = faction
            pirate.mission_behavior = str(action.get("behavior", "standard")).lower()
            pirate.mission_target = str(action.get("target", ""))
            pirate.bounty_reward = max(0, int(float(action.get("bounty", 0))))
            pirate.temporary_seconds = max(0.0, float(action.get("temporary", 0)))
            pirate.temporary_owner = str(action.get("temporary_owner", ""))
            if action.get("aggressive"):
                pirate.mission_behavior = "aggressive"
            if action.get("cowardly"):
                pirate.mission_behavior = "cowardly"
            self.pirates.append(pirate)
            occupied.append(pirate)
            spawned.append(pirate)

        if len(spawned) < minimum_ships:
            self.pirates = [ship for ship in self.pirates if ship not in spawned]
            self.add_journal(
                f"The {fleet_name} was sighted, but the available water could not hold its minimum formation."
            )
            self.toast_message(
                f"A lookout reports sails in the distance, but the {fleet_name} cannot form up here.",
                5.0,
            )
            return None

        target_power = max(target_power, 0.001)
        actual_power = sum(self.event_ship_power(ship) for ship in spawned)
        if actual_power < target_power:
            scale = target_power / max(0.001, actual_power)
            stat_scale = scale * scale
            for pirate in spawned:
                pirate.max_hull = max(1, int(math.ceil(pirate.max_hull * stat_scale)))
                pirate.hull = pirate.max_hull
                pirate.gun_count = max(1, int(math.ceil(pirate.gun_count * stat_scale)))
                pirate.reload_seconds = max(1.2, pirate.reload_seconds / math.sqrt(scale))
            actual_power = sum(self.event_ship_power(ship) for ship in spawned)

        for pirate in spawned:
            pirate.fleet_size = len(spawned)
        faction = str(action.get("faction", FACTION_SETTINGS["PIRATE_FACTION"]))
        for ship in spawned:
            ship.player_attitude = attitude
            ship.player_provoked = attitude == "hostile"
        self.commander_fleet_state(fleet_id, commander, faction, len(spawned))
        self.ensure_commander_record(commander, faction)
        self.mission_event_fleet_strength[fleet_id] = {
            "target_power": round(target_power, 3),
            "spawned_power": round(actual_power, 3),
            "strength_ratio": round(actual_power / max(0.001, self.player_fleet_power()), 3),
            "ship_count": len(spawned),
        }
        return fleet_id

    def spawn_event_island(self, action, event_id, trigger_count, action_index):
        name = str(action.get("name", "Uncharted Cay"))
        if any(item["name"] == name for item in self.dynamic_islands):
            return False
        offset_x = float(action.get("offset_x", 1800.0))
        offset_y = float(action.get("offset_y", 900.0))
        radius = max(150.0, min(900.0, float(action.get("radius", 360.0))))
        center_x = self.ship_x + offset_x
        center_y = self.ship_y + offset_y
        if not (radius + 100.0 < center_x < WORLD_WIDTH - radius - 100.0 and radius + 100.0 < center_y < WORLD_HEIGHT - radius - 100.0):
            return False
        if any(math.hypot(port.x - center_x, port.y - center_y) < radius + 450.0 for port in self.ports):
            return False
        if not self.reef_clear_at(center_x, center_y, radius * 0.72):
            return False
        points = []
        count = 16
        phase = self.rng.random() * math.tau
        for index in range(count):
            angle = math.tau * index / count
            irregularity = 0.78 + 0.18 * math.sin(angle * 3.0 + phase) + self.rng.uniform(-0.06, 0.06)
            points.append((center_x + math.cos(angle) * radius * irregularity, center_y + math.sin(angle) * radius * irregularity * 0.72))
        existing_polygons = list(self.land) + [site.polygon for site in self.treasure_sites]
        for polygon in existing_polygons:
            if any(point_in_polygon(point, polygon) for point in points):
                return False
            if any(point_in_polygon(point, points) for point in polygon):
                return False
            if any(nearest_polygon_edge(point[0], point[1], polygon)[1] < 70.0 for point in points):
                return False
            if any(nearest_polygon_edge(point[0], point[1], points)[1] < 70.0 for point in polygon):
                return False
        record = {"name": name, "polygon": points}
        self.dynamic_islands.append(record)
        self.land.append(points)
        self.set_world_flag(f"island_discovered:{name}", True)
        self.add_journal(f"A previously uncharted island has appeared on the chart: {name}.")
        self.toast_message(f"UNCHARTED LAND SIGHTED · {name}", 6.0)
        return True

    def reveal_event_island(self, name):
        name = str(name)
        matched = False
        for site in self.treasure_sites:
            if site.island_name == name or site.treasure_id == name:
                site.revealed = True
                matched = True
        for island in self.dynamic_islands:
            if island["name"] == name:
                island["revealed"] = True
                matched = True
        if matched:
            self.set_world_flag(f"island_discovered:{name}", True)
            self.add_journal(f"The island of {name} has been marked on your chart.")
            self.toast_message(f"CHART UPDATED · {name}", 4.0)
        return matched

    def format_mission_event_text(self, value, values=None):
        try:
            return str(value).format(**(values or {}))
        except (KeyError, ValueError, IndexError):
            return str(value)

    def modify_event_cargo(self, good_id, amount):
        good = TRADE_GOODS_BY_ID.get(str(good_id))
        if good is None:
            return 0
        amount = int(amount)
        current = self.cargo_quantity(good["id"])
        if amount > 0:
            capacity = int(self.cargo_free_space() // good["space"])
            changed = min(amount, capacity)
            if changed:
                self.cargo_hold[good["id"]] = current + changed
                self.cargo_average_cost.setdefault(good["id"], 0.0)
        else:
            changed = min(current, abs(amount))
            remaining = current - changed
            if remaining:
                self.cargo_hold[good["id"]] = remaining
            else:
                self.cargo_hold.pop(good["id"], None)
                self.cargo_average_cost.pop(good["id"], None)
            changed = -changed
        return changed

    def execute_event_mission_state(self, action):
        mission = self.find_event_mission(action.get("mission", ""))
        new_state = str(action.get("state", "available"))
        if mission is None or new_state not in {"available", "active", "done", "failed"}:
            return
        if new_state == "active":
            if self.active_mission_id not in {None, mission.mission_id}:
                return
            self.active_mission_id = mission.mission_id
            self.mission_origin_port = self.resolve_mission_start_port(mission) if hasattr(self, "resolve_mission_start_port") else (self.docked_port or mission.source)
            self.mission_kills = 0
            self.mission_waypoint_index = 0
            self.mission_returning = False
            self.mission_completion_started = False
            self.mission_fleet_spawned = False
            if mission.objective_type == "kills":
                self.spawn_mission_fleet(mission)
        elif self.active_mission_id == mission.mission_id:
            self.active_mission_id = None
            self.mission_origin_port = ""
        self.mission_states[mission.mission_id] = new_state

    def execute_mission_script_action(self, command, payload, mission=None):
        action = MissionParser.parse_event_action(f"{command} {payload}".strip())
        if action["type"] == "spawn_fleet":
            serial = int(getattr(self, "mission_fleet_action_serial", 0)) + 1
            self.mission_fleet_action_serial = serial
            if not action.get("faction"):
                action["faction"] = FACTION_SETTINGS["DEFAULT_FACTION"]
            if action.get("attitude") == "friendly" and action.get("temporary", 0) > 0 and action.get("behavior") == "standard":
                action["behavior"] = "escort"
            fleet_id = self.spawn_event_fleet(
                action,
                f"mission-{mission.mission_id if mission else 'script'}",
                1,
                serial,
                serial,
            )
            if fleet_id:
                for ship in self.pirates:
                    if ship.fleet_id == fleet_id:
                        ship.mission_id = mission.mission_id if mission else ""
                        ship.temporary_owner = (
                            mission.mission_id
                            if mission and float(action.get("temporary", 0)) > 0
                            else ""
                        )
                self.toast_message(f"{action.get('name', 'A squadron')} has entered the area.", 5.0)
            return bool(fleet_id)
        if action["type"] in {"add_cargo", "remove_cargo"}:
            amount = int(action.get("amount", 0))
            signed = abs(amount) if action["type"] == "add_cargo" else -abs(amount)
            changed = self.modify_event_cargo(action.get("good", ""), signed)
            if changed:
                good = TRADE_GOODS_BY_ID[action["good"]]
                self.toast_message(f"{'Received' if changed > 0 else 'Delivered'} {abs(changed)} units of {good['name']}.", 4.0)
            return bool(changed)
        self.execute_mission_event_actions(
            [action],
            {"id": f"mission-{mission.mission_id if mission else 'script'}", "name": mission.name if mission else "Mission"},
            {"trigger_count": 1, "fleet_serial": 0, "active_fleets": [], "spawn_failed": False},
        )
        return True

    def execute_mission_event_actions(self, actions, event, state):
        for action_index, action in enumerate(actions):
            kind = action["type"]
            if kind == "spawn_fleet":
                state["fleet_serial"] += 1
                fleet_id = self.spawn_event_fleet(
                    action,
                    event["id"],
                    state["trigger_count"],
                    action_index,
                    state["fleet_serial"],
                )
                if not fleet_id:
                    state["spawn_failed"] = True
                    continue
                state["active_fleets"].append(fleet_id)
                info = self.mission_event_fleet_strength.get(fleet_id, {})
                values = {
                    "fleet": action.get("name", event["name"]),
                    "commander": action.get("commander", "the enemy commander"),
                    "ships": info.get("ship_count", 0),
                    "power_ratio": info.get("strength_ratio", 0.0),
                }
                announcement = action.get("announcement")
                if announcement:
                    message = self.format_mission_event_text(announcement, values)
                    self.toast_message(message, float(action.get("announcement_seconds", 8.0)))
                journal_entry = action.get("journal_entry")
                if journal_entry:
                    self.add_journal(self.format_mission_event_text(journal_entry, values))
            elif kind == "toast":
                self.toast_message(action.get("text", event["name"]), float(action.get("seconds", 4.0)))
            elif kind == "journal":
                self.add_journal(action.get("text", event["name"]))
            elif kind == "give_gold":
                requested = int(action.get("amount", 0))
                old_gold = self.gold
                self.gold = max(0, self.gold + requested)
                change = self.gold - old_gold
                if change:
                    label = "Received" if change > 0 else "Paid"
                    self.toast_message(f"{label} {abs(change)} gold.", 3.5)
            elif kind == "set_gold":
                self.gold = max(0, int(action.get("amount", 0)))
            elif kind == "set_flag":
                self.set_world_flag(action.get("key", ""), action.get("value", True))
            elif kind == "add_flag":
                key = str(action.get("key", ""))
                current = self.world_flags.get(key, 0)
                amount = action.get("amount", 0)
                updated = float(current) + float(amount)
                self.set_world_flag(key, int(updated) if updated.is_integer() else updated)
            elif kind == "remove_flag":
                self.world_flags.pop(str(action.get("key", "")), None)
            elif kind == "adjust_relation":
                self.adjust_faction_relation(
                    str(action.get("faction", FACTION_SETTINGS["DEFAULT_FACTION"])),
                    int(action.get("amount", 0)),
                    str(action.get("reason", event["name"])),
                )
            elif kind == "set_mission_state":
                self.execute_event_mission_state(action)
            elif kind == "schedule_event":
                self.schedule_mission_event(
                    str(action.get("event", "")),
                    action.get("delay"),
                    force=bool(action.get("force", False)),
                )
            elif kind == "enable_event":
                target = str(action.get("event", ""))
                target_state = self.mission_event_states.get(target)
                if target_state is not None:
                    target_state["enabled"] = True
                    if target_state["status"] in {"disabled", "completed"}:
                        target_state.update({
                            "status": "waiting",
                            "trigger_count": 0,
                            "active_fleets": [],
                            "remaining": None,
                            "cooldown_remaining": 0.0,
                            "conditions_met": False,
                            "resolution_pending": False,
                        })
            elif kind == "disable_event":
                target = str(action.get("event", ""))
                target_state = self.mission_event_states.get(target)
                if target_state is not None:
                    target_state["enabled"] = False
                    if target_state["status"] != "active":
                        target_state["status"] = "disabled"
            elif kind == "add_cargo":
                changed = self.modify_event_cargo(action.get("good", ""), abs(int(action.get("amount", 0))))
                if changed:
                    good = TRADE_GOODS_BY_ID[action["good"]]
                    self.toast_message(f"Recovered {changed} units of {good['name']}.", 3.5)
            elif kind == "remove_cargo":
                changed = self.modify_event_cargo(action.get("good", ""), -abs(int(action.get("amount", 0))))
                if changed:
                    good = TRADE_GOODS_BY_ID[action["good"]]
                    self.toast_message(f"Lost {abs(changed)} units of {good['name']}.", 3.5)
            elif kind == "retreat_fleet":
                target = str(action.get("event", event["id"]))
                for pirate in self.pirates:
                    if getattr(pirate, "event_id", "") == target and not pirate.dead:
                        pirate.retreating = True
                        if not self.ship_is_disabled(pirate):
                            heading = math.degrees(math.atan2(pirate.y - self.ship_y, pirate.x - self.ship_x))
                            pirate.heading = heading % 360.0
            elif kind == "repair_ship":
                amount = max(0.0, float(action.get("amount", 0)))
                repair = min(max(0.0, self.player_max_hull - self.player_hull), amount)
                self.player_hull += repair
                if repair:
                    self.toast_message(f"Flagship repaired by {repair:.0f} hull.", 4.0)
            elif kind == "grant_item":
                item = str(action.get("item", "")).strip()
                if item and item not in getattr(self, "unique_items", []):
                    self.unique_items.append(item)
                    if item not in self.relics:
                        self.relics.append(item)
                    self.add_journal(f"Received {item}. {action.get('description', '')}".strip())
            elif kind == "grant_upgrade":
                key = str(action.get("upgrade", ""))
                if key in self.upgrades and key in SHIP_CLASSES[self.current_ship]["outfitting"]:
                    requested = max(0, int(action.get("amount", 1)))
                    space = outfit_upgrade_space(key)
                    granted = ship_outfit_max_additional_upgrade_count(
                        self.current_ship, self.upgrades, self.ship_customisation,
                        self.cannon_loadout, key, requested=requested
                    )
                    if granted:
                        old_max = self.player_max_hull
                        self.upgrades[key] += granted
                        stats = self.player_ship_stats()
                        if key == "hull":
                            self.player_hull = min(stats["hull"], self.player_hull + stats["hull"] - old_max)
                        if key == "cannons":
                            self.cannon_loadout = normalise_cannon_loadout(
                                self.cannon_loadout, self.current_ship,
                                self.ship_customisation.get("cannon_type", "Standard Culverins"),
                                self.upgrades["cannons"]
                            )
                        self.toast_message(f"Ship fitting improved: {key.replace('_', ' ').title()} × {granted}.", 4.0)
                    elif requested:
                        self.toast_message(f"The granted {key} fitting could not be installed; there is not enough outfit space.", 4.0)
            elif kind == "set_bounty":
                amount = max(0, int(action.get("amount", 0)))
                self.set_world_flag("player_bounty", amount)
                self.toast_message(f"Your posted bounty is now {amount:,} gold.", 4.0)
            elif kind == "reveal_island":
                if not self.reveal_event_island(action.get("name", "")):
                    self.add_journal(f"The chart records no island named {action.get('name', 'unknown')}.")
            elif kind == "spawn_island":
                if not self.spawn_event_island(action, event["id"], state["trigger_count"], action_index):
                    self.add_journal(f"The new island '{action.get('name', 'Uncharted Cay')}' could not be placed safely on the chart.")
            elif kind == "reveal_wreck":
                target = str(action.get("name", ""))
                wreck = next((item for item in self.shipwrecks if item.wreck_id == target or item.name == target), None)
                if wreck:
                    wreck.discovered = True
                    self.add_journal(f"A shipwreck has been marked on the chart: {wreck.name}.")
                    self.toast_message(f"WRECK LOCATED · {wreck.name}", 4.0)
            elif kind == "set_port_faction":
                port = self.ports_by_name.get(str(action.get("port", "")))
                if port:
                    port.faction = str(action.get("faction", FACTION_SETTINGS["DEFAULT_FACTION"]))
                    self.port_greetings[port.name] = f"The harbour office at {port.name} flies the colours of the {port.faction}."
                    self.add_journal(f"Control of {port.name} has changed. The port now flies the colours of the {port.faction}.")
            elif kind == "set_wind":
                self.mission_wind_override = {
                    "angle": float(action.get("angle", self.wind_angle)) % 360.0,
                    "strength": max(0.0, min(1.0, float(action.get("strength", self.wind_strength)))),
                    "remaining": max(1.0, float(action.get("duration", 240.0))),
                }
                self.toast_message("The wind has shifted across the water.", 3.5)
            elif kind == "set_sea_state":
                state_name = str(action.get("state", "calm"))
                presets = {"calm": 0.16, "swell": 0.38, "rough": 0.68, "storm": 0.92}
                self.mission_wind_override = {
                    "angle": self.wind_angle,
                    "strength": presets[state_name],
                    "remaining": max(1.0, float(action.get("duration", 240.0))),
                }
                self.toast_message(f"The sea has turned {state_name}.", 4.0)
                self.set_world_flag("sea_state", state_name)

    def schedule_mission_event(self, event_id, delay=None, force=False):
        event = next((item for item in self.mission_events if item["id"] == event_id), None)
        state = self.mission_event_states.get(event_id)
        if event is None or state is None or not state.get("enabled", True):
            return False
        if state["status"] == "active":
            return False
        if state["status"] in {"completed", "disabled"} and not force:
            return False
        if force:
            state["trigger_count"] = 0
            state["active_fleets"] = []
            state["cooldown_remaining"] = 0.0
            state["resolution_pending"] = False
            state["conditions_met"] = False
        if isinstance(delay, dict):
            minimum = max(0.0, float(delay.get("minimum", delay.get("min", 0.0))))
            maximum = max(minimum, float(delay.get("maximum", delay.get("max", minimum))))
            remaining = self.rng.uniform(minimum, maximum)
        elif delay is None:
            remaining = self.rng.uniform(event["delay"]["minimum"], event["delay"]["maximum"])
        else:
            remaining = max(0.0, float(delay))
        state["status"] = "scheduled"
        state["remaining"] = remaining
        state["conditions_met"] = True
        state["spawn_failed"] = False
        return True

    def finalize_mission_event(self, event, state):
        state["resolution_pending"] = False
        if state["status"] == "scheduled":
            return
        if not state.get("enabled", event["enabled"]):
            state["status"] = "disabled"
        elif event["repeatable"] and (not event["max_triggers"] or state["trigger_count"] < event["max_triggers"]):
            state["status"] = "cooldown" if state["cooldown_remaining"] > 0 else "waiting"
        else:
            state["status"] = "completed"

    def finish_mission_event(self, event, state, outcome):
        state["active_fleets"] = []
        state["remaining"] = None
        state["cooldown_remaining"] = event["cooldown_seconds"]
        state["last_outcome"] = outcome
        state["conditions_met"] = False
        state["random_rolls"] = {}
        if state["resolution_pending"]:
            self.finalize_mission_event(event, state)
            return
        actions = event["on_repelled"] if outcome == "repelled" else event["on_complete"]
        self.execute_mission_event_actions(actions, event, state)
        if state["active_fleets"]:
            state["resolution_pending"] = True
            state["status"] = "active"
            return
        self.finalize_mission_event(event, state)

    def update_mission_event_encounters(self, event, state):
        fleet_ids = set(state.get("active_fleets", []))
        if not fleet_ids:
            self.finish_mission_event(event, state, "destroyed")
            return
        vessels = [ship for ship in self.pirates if getattr(ship, "fleet_id", "") in fleet_ids]
        living = [ship for ship in vessels if not ship.dead and ship.hull > 0]
        if living and not all(ship.retreating for ship in living):
            return
        outcome = "repelled" if living else "destroyed"
        if outcome == "repelled":
            self.add_journal(f"The surviving ships of {event['name']} have withdrawn from the battle.")
            self.toast_message(f"The {event['name']} has been driven off.", 5.0)
        else:
            self.add_journal(f"The {event['name']} has been destroyed.")
            self.toast_message(f"The {event['name']} has been destroyed.", 5.0)
        self.finish_mission_event(event, state, outcome)

    def update_mission_events(self, dt):
        if not self.intro_mission_completed():
            return
        for event in self.mission_events:
            state = self.mission_event_states[event["id"]]
            if state["status"] == "active":
                self.update_mission_event_encounters(event, state)
                continue
            if not state.get("enabled", event["enabled"]) or state["status"] in {"disabled", "completed"}:
                continue
            if state["status"] == "cooldown":
                state["cooldown_remaining"] = max(0.0, state["cooldown_remaining"] - dt)
                if state["cooldown_remaining"] <= 0.0:
                    state["status"] = "waiting"
                    state["conditions_met"] = False
                continue
            if state["status"] == "scheduled":
                cancel_if = event.get("cancel_if")
                if cancel_if and self.evaluate_mission_event_condition(cancel_if):
                    state["status"] = "waiting"
                    state["remaining"] = None
                    state["conditions_met"] = False
                    state["random_rolls"] = {}
                    continue
                if event["pause_while_docked"] and self.docked_port:
                    continue
                state["remaining"] = max(0.0, float(state.get("remaining") or 0.0) - dt)
                if state["remaining"] > 0.0:
                    continue
                state["trigger_count"] += 1
                state["spawn_failed"] = False
                self.execute_mission_event_actions(event["actions"], event, state)
                if state["active_fleets"]:
                    state["status"] = "active"
                    state["remaining"] = None
                elif state["spawn_failed"]:
                    state["trigger_count"] = max(0, state["trigger_count"] - 1)
                    state["status"] = "scheduled"
                    state["remaining"] = 20.0
                else:
                    self.finish_mission_event(event, state, "destroyed")
                continue
            if state["status"] == "waiting":
                maximum = event["max_triggers"]
                if maximum and state["trigger_count"] >= maximum:
                    state["status"] = "completed"
                    continue
                eligible = self.evaluate_mission_event_condition(event["trigger"], ignore_random=True)
                if not eligible:
                    state["conditions_met"] = False
                    state["random_rolls"] = {}
                    continue
                if state["conditions_met"]:
                    continue
                state["conditions_met"] = True
                state["random_rolls"] = {}
                if self.evaluate_mission_event_condition(event["trigger"], state["random_rolls"]):
                    self.schedule_mission_event(event["id"])
        self.update_ambient_missions(dt)
        self.update_active_mission_encounters()
