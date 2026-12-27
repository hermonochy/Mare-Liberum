import copy
import json

from ..common import *
from ..mission_system import MissionParser
from ..mission_expression import MissionExpression, MissionExpressionError
from .. import world_data as world_data_module
from .. import ships as ships_module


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
        self.script_entities = {}
        self.script_entity_objects = {}
        self.script_deleted_entities = {}
        self.script_variables = {"world": {}, "mission": {}, "faction": {}, "port": {}}
        self.scheduled_script_actions = []
        self.mission_trigger_context = {}
        self.pending_mission_triggers = []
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

    def restore_mission_event_state(self, saved_states=None, saved_flags=None, saved_ambient=None, saved_islands=None,
                                    saved_entities=None, saved_variables=None, saved_scheduled_actions=None,
                                    saved_deleted_entities=None, saved_pending_triggers=None):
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
        if isinstance(saved_variables, dict):
            for scope in self.script_variables:
                values = saved_variables.get(scope, {})
                if isinstance(values, dict):
                    self.script_variables[scope].update(values)
        if isinstance(saved_entities, dict):
            restore_order = ("faction", "ship_class", "shipyard", "island", "reef", "wreck", "port", "entity")
            for kind in restore_order:
                entries = saved_entities.get(kind, {})
                if not isinstance(entries, dict):
                    continue
                for entity_id, properties in entries.items():
                    if isinstance(properties, dict):
                        self.create_script_entity(kind, entity_id, properties, restoring=True)
            self.script_entities = {
                str(kind): {str(key): copy.deepcopy(value) for key, value in values.items() if isinstance(value, dict)}
                for kind, values in saved_entities.items() if isinstance(values, dict)
            }
        if isinstance(saved_deleted_entities, dict):
            self.script_deleted_entities = {
                str(kind): [str(value) for value in values]
                for kind, values in saved_deleted_entities.items()
                if isinstance(values, list)
            }
            for kind, entity_ids in self.script_deleted_entities.items():
                for entity_id in entity_ids:
                    self.delete_script_entity(kind, entity_id, record=False)
        if isinstance(saved_scheduled_actions, list):
            self.scheduled_script_actions = [
                dict(item) for item in saved_scheduled_actions
                if isinstance(item, dict) and item.get("command")
            ]
        if isinstance(saved_pending_triggers, list):
            self.pending_mission_triggers = [
                {"event": str(item.get("event", "")), "payload": copy.deepcopy(item.get("payload", {}))}
                for item in saved_pending_triggers
                if isinstance(item, dict) and item.get("event")
            ]

    def restore_scripted_ship_metadata(self, saved_entities=None):
        records = saved_entities if isinstance(saved_entities, dict) else getattr(self, "script_entities", {})
        ship_records = records.get("ship", {}) if isinstance(records, dict) else {}
        if isinstance(ship_records, dict):
            for entity_id, properties in ship_records.items():
                if not isinstance(properties, dict):
                    continue
                entity = next(
                    (ship for group in (self.pirates, self.traffic_ships, self.fleet)
                     for ship in group if ship.name == str(entity_id)),
                    None,
                )
                if entity is None:
                    continue
                if "fleet_id" in properties:
                    entity.fleet_id = str(properties["fleet_id"])
                self.script_entity_objects[("ship", str(entity_id))] = entity
        fleet_records = records.get("fleet", {}) if isinstance(records, dict) else {}
        if isinstance(fleet_records, dict):
            for fleet_id, properties in fleet_records.items():
                if isinstance(properties, dict):
                    self.script_entity_objects[("fleet", str(fleet_id))] = copy.deepcopy(properties)

    def set_world_flag(self, key, value=True):
        key = str(key).strip()
        if key:
            self.world_flags[key] = value

    def script_variable(self, key, scope="world"):
        scope = str(scope or "world").lower()
        identity = self.script_scope_identity(scope)
        return self.script_variables.get(scope, {}).get(f"{identity}:{key}" if identity else str(key),
                                                        self.world_flags.get(str(key), False))

    def script_scope_identity(self, scope):
        if scope == "mission":
            return str(getattr(self, "active_mission_id", None) or "")
        if scope == "faction":
            port = self.ports_by_name.get(self.docked_port or "")
            return str(getattr(port, "faction", ""))
        if scope == "port":
            return str(self.docked_port or "")
        return ""

    def set_script_variable(self, key, value, scope="world", operation="set"):
        scope = str(scope or "world").lower()
        if scope not in self.script_variables:
            return False
        key = str(key).strip()
        if not key:
            return False
        identity = self.script_scope_identity(scope)
        storage_key = f"{identity}:{key}" if identity else key
        values = self.script_variables[scope]
        if operation == "remove":
            values.pop(storage_key, None)
        elif operation == "add":
            current = values.get(storage_key, self.world_flags.get(key, 0))
            try:
                values[storage_key] = current + value
            except TypeError:
                values[storage_key] = value
        else:
            values[storage_key] = value
        return True

    @staticmethod
    def script_entity_kind(kind):
        aliases = {
            "harbour": "port", "harbor": "port", "settlement": "port",
            "shipwreck": "wreck", "vessel": "ship", "class": "ship_class",
            "yard": "shipyard", "shoal": "reef", "isle": "island",
        }
        value = str(kind or "entity").strip().lower().replace("-", "_").replace(" ", "_")
        return aliases.get(value, value)

    def find_script_entity(self, kind, entity_id):
        kind = self.script_entity_kind(kind)
        target = str(entity_id)
        if kind == "port":
            return self.ports_by_name.get(target)
        if kind == "island":
            return next((item for item in self.dynamic_islands if item.get("name") == target), None)
        if kind == "reef":
            return next((item for item in getattr(self, "reefs", []) if item.name == target), None)
        if kind == "wreck":
            return next((item for item in self.shipwrecks if item.wreck_id == target or item.name == target), None)
        if kind == "ship":
            for collection in (self.pirates, self.traffic_ships, self.fleet):
                match = next((item for item in collection if item.name == target or getattr(item, "fleet_id", "") == target), None)
                if match is not None:
                    return match
            return None
        if kind == "faction":
            return target if target in world_data_module.FACTION_NAMES else None
        if kind == "ship_class":
            return SHIP_CLASSES.get(target)
        if kind == "shipyard":
            return world_data_module.SHIPYARD_DEFINITIONS.get(target)
        return self.script_entity_objects.get((kind, target))

    def capture_script_entity_properties(self, kind, entity_id, entity):
        kind = self.script_entity_kind(kind)
        if kind == "port":
            profile = world_data_module.PORT_SERVICE_DATA.get(entity.name, {})
            return {
                "x": float(entity.x), "y": float(entity.y),
                "shore_x": float(entity.shore_x), "shore_y": float(entity.shore_y),
                "exit_heading": float(entity.exit_heading), "description": str(entity.description),
                "region": str(entity.region), "faction": str(entity.faction),
                "cannon_count": int(entity.cannon_count), "prosperity": float(entity.local_prosperity),
                "services": copy.deepcopy(entity.services),
                "outfitter_categories": list(entity.outfitter_categories or []),
                "shipyards": list(profile.get("shipyards", [])),
            }
        if kind == "island":
            return {"polygon": [[float(x), float(y)] for x, y in entity.get("polygon", [])],
                    "revealed": bool(entity.get("revealed", True))}
        if kind == "reef":
            return {"polygon": [[float(x), float(y)] for x, y in entity.polygon],
                    "x": float(entity.center_x), "y": float(entity.center_y),
                    "radius_x": float(entity.radius_x), "radius_y": float(entity.radius_y)}
        if kind == "wreck":
            return {key: copy.deepcopy(value) for key, value in vars(entity).items() if isinstance(value, (str, int, float, bool, list, dict, type(None)))}
        if kind == "ship":
            keys = (
                "x", "y", "heading", "hull", "max_hull", "ship_type", "faction", "player_attitude",
                "player_provoked", "disabled", "crew", "crew_morale", "crew_loyalty", "fleet_id",
                "commander_name", "gun_count", "reload_seconds", "cannon_type", "quality", "mission_id",
                "objective_target", "mission_behavior", "mission_target", "bounty_reward", "temporary_seconds",
                "temporary_owner", "destination", "role", "upgrades", "customisation", "cannon_loadout", "fleet_order",
            )
            result = {}
            for key in keys:
                if hasattr(entity, key):
                    value = getattr(entity, key)
                    if isinstance(value, (str, int, float, bool, list, dict, type(None))):
                        result[key] = copy.deepcopy(value)
            result["attitude"] = result.get("player_attitude", "escort" if entity in getattr(self, "fleet", []) else "neutral")
            return result
        if kind == "shipyard":
            return copy.deepcopy(entity)
        if kind == "ship_class":
            return copy.deepcopy(entity)
        if kind == "faction":
            return {"colour": list(world_data_module.FACTION_COLOURS.get(str(entity_id), [100, 100, 100]))}
        if isinstance(entity, dict):
            return copy.deepcopy(entity)
        return {}

    def store_script_entity(self, kind, entity_id, properties):
        kind = self.script_entity_kind(kind)
        self.script_entities.setdefault(kind, {})[str(entity_id)] = copy.deepcopy(properties)

    def _sync_script_ship_class_memberships(self, ship_class, properties):
        groups = world_data_module.SHIP_CLASS_GROUPS
        pools = world_data_module.SHIP_SPAWN_POOLS
        requested_groups = properties.get("groups")
        requested_pools = properties.get("spawn_pools")
        if requested_groups is None:
            requested_groups = [name for name, values in groups.items() if DEFAULT_SHIP_CLASS in values]
        if requested_pools is None:
            requested_pools = [name for name, values in pools.items() if DEFAULT_SHIP_CLASS in values]
        if isinstance(requested_groups, str):
            requested_groups = [requested_groups]
        if isinstance(requested_pools, str):
            requested_pools = [requested_pools]
        if not isinstance(requested_groups, (list, tuple)) or not isinstance(requested_pools, (list, tuple)):
            raise ValueError(f"Ship class {ship_class} has invalid group or spawn-pool membership")
        unknown_groups = [str(value) for value in requested_groups if str(value) not in groups]
        unknown_pools = [str(value) for value in requested_pools if str(value) not in pools]
        if unknown_groups or unknown_pools:
            raise ValueError(f"Unknown ship class groups or spawn pools: {', '.join(unknown_groups + unknown_pools)}")
        for values in groups.values():
            if ship_class in values:
                values.remove(ship_class)
        for values in pools.values():
            if ship_class in values:
                values.remove(ship_class)
        for name in requested_groups:
            if ship_class not in groups[str(name)]:
                groups[str(name)].append(ship_class)
        for name in requested_pools:
            if ship_class not in pools[str(name)]:
                pools[str(name)].append(ship_class)

    def _sync_script_ship_class_derived_values(self, ship_class, stats):
        CARGO_CAPACITY_BY_SHIP[ship_class] = float(stats.get("cargo", 0.0))
        SHIP_COLLISION_RADII[ship_class] = float(stats.get("collision_radius", PLAYER_RADIUS)) * SHIP_COLLISION_SCALE

    def _register_script_faction(self, faction, properties):
        faction = str(faction)
        if not isinstance(world_data_module.FACTION_NAMES, list):
            world_data_module.FACTION_NAMES = list(world_data_module.FACTION_NAMES)
        if faction not in world_data_module.FACTION_NAMES:
            world_data_module.FACTION_NAMES.append(faction)
        colour = properties.get("colour", properties.get("color", [92, 116, 122]))
        if not isinstance(colour, (list, tuple)) or len(colour) != 3:
            colour = [92, 116, 122]
        colour = [max(0, min(255, int(value))) for value in colour]
        world_data_module.FACTION_COLOURS[faction] = colour
        settings = world_data_module.FACTION_SETTINGS
        initial_relations = settings.setdefault("INITIAL_RELATIONS", {})
        initial_relations.setdefault(faction, 0)
        if "initial_relation" in properties:
            initial_relations[faction] = int(properties["initial_relation"])
        for key in ("NAVAL_FACTIONS", "TRADE_FACTIONS", "CIVILIAN_FACTIONS", "CONTRABAND_RESTRICTED_FACTIONS"):
            values = settings.get(key, [])
            if not isinstance(values, list):
                values = list(values)
                settings[key] = values
            property_key = key.lower()
            if property_key in properties:
                if bool(properties[property_key]) and faction not in values:
                    values.append(faction)
                elif not bool(properties[property_key]) and faction in values:
                    values.remove(faction)
        if "produces" in properties:
            world_data_module.FACTION_PRODUCES[faction] = set(str(value) for value in properties["produces"])
        else:
            world_data_module.FACTION_PRODUCES.setdefault(faction, set())
        if "wants" in properties:
            world_data_module.FACTION_WANTS[faction] = set(str(value) for value in properties["wants"])
        else:
            world_data_module.FACTION_WANTS.setdefault(faction, set())
        visuals = world_data_module.WORLD_OBJECTS.get("FACTION_VISUALS", {})
        for palette_name, palettes in visuals.items():
            if isinstance(palettes, dict) and faction not in palettes:
                seed = next(iter(palettes.values()), None)
                if seed is not None:
                    palettes[faction] = copy.deepcopy(seed)
        relations = getattr(self, "faction_relations", None)
        if isinstance(relations, dict):
            relations.setdefault(faction, float(settings["INITIAL_RELATIONS"].get(faction, 0)))
        return faction

    def create_script_entity(self, kind, entity_id, properties, restoring=False):
        kind = self.script_entity_kind(kind)
        entity_id = str(entity_id).strip()
        if not entity_id or not isinstance(properties, dict):
            return False
        existing = self.find_script_entity(kind, entity_id)
        if existing is not None:
            if restoring:
                self.modify_script_entity(kind, entity_id, properties, replace=True, record=False)
                return True
            return False
        values = copy.deepcopy(properties)
        try:
            for field in ("x", "y", "shore_x", "shore_y", "heading", "radius", "radius_x", "radius_y"):
                if field in values and not math.isfinite(float(values[field])):
                    raise ValueError(f"{field} must be finite")
            polygon = values.get("polygon")
            if polygon is not None:
                if not isinstance(polygon, (list, tuple)) or len(polygon) < 3:
                    raise ValueError("A polygon requires at least three points")
                if any(not isinstance(point, (list, tuple)) or len(point) != 2 or not all(math.isfinite(float(value)) for value in point) for point in polygon):
                    raise ValueError("Polygon coordinates must be finite pairs")
            if kind == "faction":
                self._register_script_faction(entity_id, values)
                entity = entity_id
            elif kind == "ship_class":
                stats = copy.deepcopy(values.get("stats"))
                if stats is None:
                    stats = {key: copy.deepcopy(value) for key, value in values.items() if key not in {"groups", "spawn_pools"}}
                if not isinstance(stats, dict):
                    raise ValueError(f"Ship class {entity_id} stats must be an object")
                template = copy.deepcopy(SHIP_CLASSES[DEFAULT_SHIP_CLASS])
                template.update(stats)
                for key in ("hull_profile", "masts", "outfitting"):
                    if key in template and isinstance(template[key], list):
                        template[key] = tuple(template[key])
                template.setdefault("costs", 0.0)
                if not isinstance(template.get("outfitting"), (tuple, list)):
                    template["outfitting"] = tuple(SHIP_CLASSES[DEFAULT_SHIP_CLASS].get("outfitting", ()))
                SHIP_CLASSES[entity_id] = template
                if entity_id not in world_data_module.SHIP_CLASS_ORDER:
                    world_data_module.SHIP_CLASS_ORDER.append(entity_id)
                if entity_id not in ships_module.SHIP_CLASS_ORDER:
                    ships_module.SHIP_CLASS_ORDER.append(entity_id)
                self._sync_script_ship_class_memberships(entity_id, values)
                self._sync_script_ship_class_derived_values(entity_id, template)
                entity = template
            elif kind == "shipyard":
                ship_classes = [str(value) for value in values.get("ship_classes", [])]
                unknown = [value for value in ship_classes if value not in SHIP_CLASSES]
                if unknown:
                    raise ValueError(f"Unknown ship classes in shipyard {entity_id}: {', '.join(unknown)}")
                entity = {
                    "name": str(values.get("name", entity_id)),
                    "description": str(values.get("description", "A newly established shipyard.")),
                    "ship_classes": list(dict.fromkeys(ship_classes)),
                }
                world_data_module.SHIPYARD_DEFINITIONS[entity_id] = entity
            elif kind == "port":
                from ..harbour_geometry import harbour_layout, position_port_anchor
                from ..settlements import build_port_settlements
                x = float(values.get("x", self.ship_x + 600.0))
                y = float(values.get("y", self.ship_y + 600.0))
                shore_x = float(values.get("shore_x", x - 100.0))
                shore_y = float(values.get("shore_y", y))
                faction = str(values.get("faction", FACTION_SETTINGS["DEFAULT_FACTION"]))
                if faction not in world_data_module.FACTION_NAMES:
                    raise ValueError(f"Unknown faction {faction!r} for port {entity_id}")
                shipyards = [str(value) for value in values.get("shipyards", [])]
                unknown_yards = [value for value in shipyards if value not in world_data_module.SHIPYARD_DEFINITIONS]
                if unknown_yards:
                    raise ValueError(f"Unknown shipyards for port {entity_id}: {', '.join(unknown_yards)}")
                profile = {
                    "faction": faction,
                    "prosperity": max(0.0, min(100.0, float(values.get("prosperity", 25.0)))),
                    "cannon_count": max(0, min(15, int(values.get("cannon_count", 0)))),
                    "services": copy.deepcopy(values.get("services", {})),
                    "outfitter_categories": list(values.get("outfitter_categories", [])),
                    "shipyards": list(dict.fromkeys(shipyards)),
                }
                world_data_module.PORT_SERVICE_DATA[entity_id] = profile
                entity = Port(
                    entity_id, x, y, shore_x, shore_y,
                    float(values.get("exit_heading", 0.0)),
                    str(values.get("description", f"A new harbour in {values.get('region', 'uncharted waters')}.")),
                    str(values.get("region", "Uncharted Waters")), faction,
                    profile["cannon_count"], profile["services"], profile["prosperity"],
                    values.get("ship_stock"), profile["outfitter_categories"],
                )
                position_port_anchor(entity)
                self.ports.append(entity)
                self.ports_by_name[entity.name] = entity
                if hasattr(self, "harbour_layouts"):
                    from ..config import PORT_BERTH_COUNT, PORT_BERTH_SPACING
                    self.harbour_layouts[entity.name] = harbour_layout(entity, PORT_BERTH_COUNT, PORT_BERTH_SPACING, self.land)
                    self.harbour_wall_polygons.extend(self.harbour_layouts[entity.name]["collision_polygons"])
                if hasattr(self, "port_settlements"):
                    self.port_settlements = build_port_settlements(self.ports, self.land)
                if hasattr(self, "port_greetings"):
                    self.port_greetings[entity.name] = f"The harbour office at {entity.name} flies the colours of the {entity.faction}."
                if hasattr(self, "news_by_port") and entity.services.get("harbour_news", False):
                    self.news_by_port[entity.name] = f"News from {entity.region}: a new harbour has opened at {entity.name}."
                if hasattr(self, "port_defence_cooldowns"):
                    self.port_defence_cooldowns[entity.name] = 0.0
            elif kind == "island":
                polygon = values.get("polygon")
                if not isinstance(polygon, list) or len(polygon) < 3:
                    cx = float(values.get("x", self.ship_x + 1000.0))
                    cy = float(values.get("y", self.ship_y + 800.0))
                    rx = max(80.0, float(values.get("radius", values.get("radius_x", 300.0))))
                    ry = max(80.0, float(values.get("radius_y", rx * 0.72)))
                    polygon = [[cx + math.cos(math.tau * index / 18) * rx, cy + math.sin(math.tau * index / 18) * ry] for index in range(18)]
                polygon = [(float(point[0]), float(point[1])) for point in polygon]
                if len(polygon) < 3:
                    raise ValueError(f"Island {entity_id} requires at least three polygon points")
                entity = {"name": entity_id, "polygon": polygon, "revealed": bool(values.get("revealed", True))}
                self.dynamic_islands.append(entity)
                self.land.append(polygon)
                try:
                    from ..island_features import build_island_features
                    self.island_features.extend(build_island_features([polygon]))
                except (AttributeError, TypeError, ValueError):
                    pass
                self.set_world_flag(f"island_discovered:{entity_id}", entity["revealed"])
            elif kind == "reef":
                polygon = values.get("polygon")
                cx = float(values.get("x", self.ship_x + 850.0))
                cy = float(values.get("y", self.ship_y + 550.0))
                rx = max(35.0, float(values.get("radius_x", values.get("radius", 180.0))))
                ry = max(35.0, float(values.get("radius_y", rx * 0.65)))
                if not isinstance(polygon, list) or len(polygon) < 3:
                    polygon = [[cx + math.cos(math.tau * index / 14) * rx, cy + math.sin(math.tau * index / 14) * ry] for index in range(14)]
                polygon = [(float(point[0]), float(point[1])) for point in polygon]
                cx = sum(x for x, _ in polygon) / len(polygon)
                cy = sum(y for _, y in polygon) / len(polygon)
                bounds = (min(x for x, _ in polygon), min(y for _, y in polygon), max(x for x, _ in polygon), max(y for _, y in polygon))
                entity = Reef(entity_id, polygon, cx, cy, rx, ry, bounds)
                self.reefs.append(entity)
            elif kind == "wreck":
                entity = ShipwreckSite(
                    wreck_id=entity_id, name=str(values.get("name", entity_id)),
                    x=float(values.get("x", self.ship_x + 700.0)), y=float(values.get("y", self.ship_y + 600.0)),
                    heading=float(values.get("heading", 0.0)), vessel_name=str(values.get("vessel_name", "Unknown vessel")),
                    age_description=str(values.get("age_description", "Its age is uncertain.")),
                    description=str(values.get("description", "The remains lie below the surface.")),
                    hazard_description=str(values.get("hazard_description", "The wreck may be unstable.")),
                    risk_level=max(0, min(5, int(values.get("risk_level", 1)))),
                    surface_gold=max(0, int(values.get("surface_gold", 0))), deep_gold=max(0, int(values.get("deep_gold", 0))),
                    rare_discovery=str(values.get("rare_discovery", "")),
                    rare_chance=max(0.0, min(1.0, float(values.get("rare_chance", 0.0)))),
                    discovered=bool(values.get("discovered", False)),
                    surface_salvaged=bool(values.get("surface_salvaged", False)),
                    deep_attempted=bool(values.get("deep_attempted", False)),
                    rare_found=bool(values.get("rare_found", False)),
                )
                self.shipwrecks.append(entity)
            elif kind == "ship":
                ship_type = str(values.get("ship_type", DEFAULT_SHIP_CLASS))
                if ship_type not in SHIP_CLASSES:
                    raise ValueError(f"Unknown ship class {ship_type!r} for scripted ship {entity_id}")
                x = float(values.get("x", self.ship_x + 800.0))
                y = float(values.get("y", self.ship_y + 600.0))
                max_hull = max(1, int(values.get("max_hull", SHIP_CLASSES[ship_type]["hull"])))
                hull = max(1, min(max_hull, int(values.get("hull", max_hull))))
                attitude = str(values.get("attitude", values.get("player_attitude", "hostile"))).lower()
                if attitude not in {"hostile", "friendly", "neutral", "escort", "player", "fleet"}:
                    raise ValueError(f"Unknown attitude {attitude!r} for scripted ship {entity_id}")
                faction = str(values.get("faction", FACTION_SETTINGS["PIRATE_FACTION"] if attitude == "hostile" else FACTION_SETTINGS["DEFAULT_FACTION"]))
                if faction not in world_data_module.FACTION_NAMES:
                    raise ValueError(f"Unknown faction {faction!r} for scripted ship {entity_id}")
                crew = values.get("crew")
                morale = float(values.get("crew_morale", 65.0))
                loyalty = float(values.get("crew_loyalty", 65.0))
                quality = copy.deepcopy(values.get("quality", default_ship_quality()))
                cannon_type = str(values.get("cannon_type", "Standard Culverins"))
                if attitude in {"escort", "player", "fleet"}:
                    upgrades = copy.deepcopy(values.get("upgrades", {"cannons": 0, "hull": 0, "rigging": 0, "rudder": 0, "cargo": 0}))
                    customisation = normalise_ship_customisation(copy.deepcopy(values.get("customisation", default_ship_customisation())))
                    cannon_loadout = normalise_cannon_loadout(
                        values.get("cannon_loadout", default_cannon_loadout(ship_type, cannon_type, int(upgrades.get("cannons", 0)))),
                        ship_type, cannon_type, int(upgrades.get("cannons", 0)),
                    )
                    entity = FleetShip(
                        name=entity_id, ship_type=ship_type, x=x, y=y,
                        heading=float(values.get("heading", 0.0)), hull=hull, max_hull=max_hull,
                        anchor_x=x, anchor_y=y, upgrades=upgrades, customisation=customisation,
                        cannon_loadout=cannon_loadout, quality=quality, crew=crew,
                        crew_morale=morale, crew_loyalty=loyalty,
                        fleet_order=str(values.get("fleet_order", "follow")),
                    )
                    entity.fleet_id = str(values.get("fleet_id", f"script-{entity_id}"))
                    self.fleet.append(entity)
                elif attitude == "hostile":
                    entity = PirateShip(
                        name=entity_id, x=x, y=y, heading=float(values.get("heading", 0.0)),
                        hull=hull, max_hull=max_hull, ship_type=ship_type,
                        faction=faction, player_attitude=attitude, player_provoked=bool(values.get("provoked", False)),
                        fleet_id=str(values.get("fleet_id", f"script-{entity_id}")),
                        commander_name=str(values.get("commander", "")),
                        gun_count=max(0, int(values.get("gun_count", max_broadside_guns(ship_type)))),
                        event_id=str(values.get("event_id", "")), crew=crew,
                        crew_morale=morale, crew_loyalty=loyalty, cannon_type=cannon_type, quality=quality,
                    )
                    entity.disabled = bool(values.get("disabled", False))
                    entity.mission_id = str(values.get("mission_id", ""))
                    entity.objective_target = bool(values.get("objective_target", False))
                    entity.mission_behavior = str(values.get("mission_behavior", "standard"))
                    entity.mission_target = str(values.get("mission_target", ""))
                    entity.bounty_reward = max(0, int(values.get("bounty_reward", 0)))
                    entity.temporary_seconds = max(0.0, float(values.get("temporary_seconds", 0.0)))
                    entity.temporary_owner = str(values.get("temporary_owner", ""))
                    self.pirates.append(entity)
                else:
                    entity = TrafficShip(
                        name=entity_id, role=str(values.get("role", "merchant")), ship_type=ship_type,
                        x=x, y=y, heading=float(values.get("heading", 0.0)),
                        destination=str(values.get("destination", self.docked_port or "")),
                        hull=hull, max_hull=max_hull, faction=faction,
                        player_attitude=attitude, hostile_to_player=False,
                        fleet_id=str(values.get("fleet_id", f"script-{entity_id}")),
                        commander_name=str(values.get("commander", "")),
                        crew=crew, crew_morale=morale, crew_loyalty=loyalty,
                        cannon_type=cannon_type, quality=quality,
                    )
                    entity.disabled = bool(values.get("disabled", False))
                    self.traffic_ships.append(entity)
                self.used_ship_names.add(entity.name)
            elif kind == "fleet":
                entity = copy.deepcopy(values)
                for index, ship_values in enumerate(values.get("ships", [])):
                    if isinstance(ship_values, dict):
                        ship_name = str(ship_values.get("name", f"{entity_id} {index + 1}"))
                        self.create_script_entity(
                            "ship", ship_name,
                            {"attitude": values.get("attitude", "hostile"), **ship_values, "fleet_id": entity_id},
                            restoring=restoring,
                        )
            else:
                entity = copy.deepcopy(values)
            self.script_entity_objects[(kind, entity_id)] = entity
            self.script_deleted_entities.get(kind, [])[:] = [value for value in self.script_deleted_entities.get(kind, []) if value != entity_id]
            if not restoring:
                self.store_script_entity(kind, entity_id, values)
                self.dispatch_mission_trigger(f"{kind}_created", {"entity_kind": kind, "entity_id": entity_id, "name": entity_id})
                self.dispatch_mission_trigger("entity_created", {"entity_kind": kind, "entity_id": entity_id, "name": entity_id})
            return True
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            if not restoring:
                self.add_journal(f"The world script could not create {kind} '{entity_id}': {error}")
            return False

    def modify_script_entity(self, kind, entity_id, updates, replace=False, record=True):
        kind = self.script_entity_kind(kind)
        entity_id = str(entity_id)
        entity = self.find_script_entity(kind, entity_id)
        if entity is None:
            return False
        current = self.script_entities.setdefault(kind, {}).get(entity_id)
        if current is None:
            current = self.capture_script_entity_properties(kind, entity_id, entity)
        if replace:
            current = copy.deepcopy(updates)
        else:
            for key, value in updates.items():
                cursor = current
                segments = str(key).split(".")
                for segment in segments[:-1]:
                    cursor = cursor.setdefault(segment, {})
                cursor[segments[-1]] = copy.deepcopy(value)
        try:
            coordinate_fields = {
                "port": ("x", "y", "shore_x", "shore_y"),
                "wreck": ("x", "y", "heading"),
                "ship": ("x", "y", "heading"),
            }.get(kind, ())
            for field in coordinate_fields:
                if field in current and not math.isfinite(float(current[field])):
                    raise ValueError(f"{field} must be finite")
            if kind in {"island", "reef"} and "polygon" in current:
                polygon = current["polygon"]
                if not isinstance(polygon, (list, tuple)) or len(polygon) < 3:
                    raise ValueError("A polygon requires at least three points")
                if any(not isinstance(point, (list, tuple)) or len(point) != 2 or not all(math.isfinite(float(value)) for value in point) for point in polygon):
                    raise ValueError("Polygon coordinates must be finite pairs")
            if kind == "port":
                previous_faction = str(entity.faction)
                requested_faction = str(current.get("faction", entity.faction))
                if requested_faction not in world_data_module.FACTION_NAMES:
                    raise ValueError(f"Unknown faction {requested_faction!r} for port {entity_id}")
                requested_yards = current.get("shipyards", world_data_module.PORT_SERVICE_DATA.get(entity_id, {}).get("shipyards", []))
                if not isinstance(requested_yards, (list, tuple)) or any(str(value) not in world_data_module.SHIPYARD_DEFINITIONS for value in requested_yards):
                    raise ValueError(f"Port {entity_id} references an unknown shipyard")
                current["shipyards"] = list(dict.fromkeys(str(value) for value in requested_yards))
                profile = world_data_module.PORT_SERVICE_DATA.setdefault(entity_id, {})
                profile.update({key: copy.deepcopy(value) for key, value in current.items() if key in {"faction", "prosperity", "cannon_count", "services", "outfitter_categories", "shipyards"}})
                entity.faction = str(current.get("faction", entity.faction))
                entity.x = float(current.get("x", entity.x))
                entity.y = float(current.get("y", entity.y))
                entity.shore_x = float(current.get("shore_x", entity.shore_x))
                entity.shore_y = float(current.get("shore_y", entity.shore_y))
                entity.exit_heading = float(current.get("exit_heading", entity.exit_heading)) % 360.0
                entity.description = str(current.get("description", entity.description))
                entity.region = str(current.get("region", entity.region))
                entity.cannon_count = max(0, min(15, int(current.get("cannon_count", entity.cannon_count))))
                entity.local_prosperity = max(0.0, min(100.0, float(current.get("prosperity", entity.local_prosperity))))
                from ..port_services import normalise_services
                entity.services = normalise_services(current.get("services", entity.services))
                profile["services"] = copy.deepcopy(entity.services)
                entity.outfitter_categories = list(current.get("outfitter_categories", entity.outfitter_categories or []))
                entity.services_authored = entity.prosperity_authored = entity.outfitter_categories_authored = True
                entity.service_profile_faction = entity.faction
                if hasattr(self, "harbour_layouts"):
                    from ..harbour_geometry import harbour_layout
                    from ..config import PORT_BERTH_COUNT, PORT_BERTH_SPACING
                    self.harbour_layouts[entity.name] = harbour_layout(entity, PORT_BERTH_COUNT, PORT_BERTH_SPACING, self.land)
                    self.harbour_wall_polygons = [poly for layout in self.harbour_layouts.values() for poly in layout["collision_polygons"]]
                if hasattr(self, "port_greetings"):
                    self.port_greetings[entity.name] = f"The harbour office at {entity.name} flies the colours of the {entity.faction}."
                if hasattr(self, "news_by_port"):
                    if entity.services.get("harbour_news", False):
                        self.news_by_port[entity.name] = f"News from {entity.region}: reports are available at {entity.name}."
                    else:
                        self.news_by_port.pop(entity.name, None)
                if hasattr(self, "port_settlements"):
                    from ..settlements import build_port_settlements
                    self.port_settlements = build_port_settlements(self.ports, self.land)
            elif kind == "island":
                old_polygon = entity.get("polygon", [])
                new_polygon = current.get("polygon", old_polygon)
                if "x" in updates or "y" in updates:
                    old_x = sum(point[0] for point in old_polygon) / max(1, len(old_polygon))
                    old_y = sum(point[1] for point in old_polygon) / max(1, len(old_polygon))
                    target_x = float(current.get("x", old_x))
                    target_y = float(current.get("y", old_y))
                    dx, dy = target_x - old_x, target_y - old_y
                    new_polygon = [[float(px) + dx, float(py) + dy] for px, py in old_polygon]
                if old_polygon in self.land:
                    self.land.remove(old_polygon)
                entity["polygon"] = [(float(point[0]), float(point[1])) for point in new_polygon]
                entity["revealed"] = bool(current.get("revealed", entity.get("revealed", True)))
                self.land.append(entity["polygon"])
                try:
                    from ..island_features import build_island_features
                    self.island_features = [feature for feature in self.island_features if feature.get("island_name") != entity_id]
                    self.island_features.extend(build_island_features([entity["polygon"]]))
                except (AttributeError, TypeError, ValueError):
                    pass
            elif kind == "reef":
                old_x, old_y = float(entity.center_x), float(entity.center_y)
                polygon = [(float(point[0]), float(point[1])) for point in current.get("polygon", entity.polygon)]
                if "x" in updates or "y" in updates:
                    target_x = float(current.get("x", old_x))
                    target_y = float(current.get("y", old_y))
                    dx, dy = target_x - old_x, target_y - old_y
                    polygon = [(x + dx, y + dy) for x, y in polygon]
                entity.polygon = polygon
                entity.center_x = sum(x for x, _ in polygon) / len(polygon)
                entity.center_y = sum(y for _, y in polygon) / len(polygon)
                entity.radius_x = float(current.get("radius_x", entity.radius_x))
                entity.radius_y = float(current.get("radius_y", entity.radius_y))
                entity.bounds = (min(x for x, _ in polygon), min(y for _, y in polygon), max(x for x, _ in polygon), max(y for _, y in polygon))
            elif kind == "wreck":
                for key, value in current.items():
                    if hasattr(entity, key):
                        setattr(entity, key, copy.deepcopy(value))
            elif kind == "ship":
                if str(current.get("faction", getattr(entity, "faction", FACTION_SETTINGS["DEFAULT_FACTION"]))) not in world_data_module.FACTION_NAMES:
                    raise ValueError(f"Unknown faction for ship {entity_id}")
                if str(current.get("attitude", getattr(entity, "player_attitude", "neutral"))).lower() not in {"hostile", "friendly", "neutral", "escort", "player", "fleet"}:
                    raise ValueError(f"Unknown attitude for ship {entity_id}")
                for key, value in current.items():
                    if key == "ship_type" and value not in SHIP_CLASSES:
                        raise ValueError(f"Unknown ship class {value!r}")
                    if hasattr(entity, key) or key in {"fleet_id", "attitude"}:
                        if key == "attitude":
                            if hasattr(entity, "player_attitude"):
                                entity.player_attitude = str(value)
                            if hasattr(entity, "hostile_to_player"):
                                entity.hostile_to_player = str(value) == "hostile"
                        elif key == "fleet_id":
                            entity.fleet_id = str(value)
                        else:
                            setattr(entity, key, copy.deepcopy(value))
                if hasattr(entity, "anchor_x"):
                    entity.anchor_x, entity.anchor_y = float(entity.x), float(entity.y)
                if hasattr(entity, "max_hull"):
                    entity.hull = max(0, min(int(entity.max_hull), int(entity.hull)))
            elif kind == "shipyard":
                ship_classes = current.get("ship_classes", entity.get("ship_classes", []))
                if not isinstance(ship_classes, (list, tuple)) or any(str(value) not in SHIP_CLASSES for value in ship_classes):
                    raise ValueError(f"Shipyard {entity_id} contains an unknown ship class")
                current["ship_classes"] = list(dict.fromkeys(str(value) for value in ship_classes))
                entity.update(copy.deepcopy(current))
                world_data_module.SHIPYARD_DEFINITIONS[entity_id] = entity
            elif kind == "ship_class":
                metadata = {key: copy.deepcopy(value) for key, value in current.items() if key in {"groups", "spawn_pools"}}
                stats = current.get("stats", {})
                if not isinstance(stats, dict):
                    raise ValueError(f"Ship class {entity_id} stats must be an object")
                for key, value in current.items():
                    if key not in {"stats", "groups", "spawn_pools"}:
                        stats[key] = copy.deepcopy(value)
                entity.update(copy.deepcopy(stats))
                SHIP_CLASSES[entity_id] = entity
                self._sync_script_ship_class_memberships(entity_id, metadata)
                self._sync_script_ship_class_derived_values(entity_id, entity)
            elif kind == "faction":
                self._register_script_faction(entity_id, current)
            elif isinstance(entity, dict):
                entity.update(copy.deepcopy(current))
            else:
                for key, value in updates.items():
                    if hasattr(entity, key) and not key.startswith("_"):
                        setattr(entity, key, copy.deepcopy(value))
            self.script_deleted_entities.get(kind, [])[:] = [value for value in self.script_deleted_entities.get(kind, []) if value != entity_id]
            if record:
                self.store_script_entity(kind, entity_id, current)
            if record:
                if kind == "port" and "faction" in updates and previous_faction != entity.faction:
                    self.dispatch_mission_trigger("port_faction_changed", {
                        "port": entity.name, "name": entity.name, "faction": entity.faction,
                        "previous_faction": previous_faction,
                    })
                if kind == "port" and ("services" in updates or any(str(key).startswith("services.") for key in updates)):
                    self.dispatch_mission_trigger("port_services_changed", {
                        "port": entity.name, "name": entity.name,
                        "services": [key for key, enabled in entity.services.items() if enabled],
                    })
                if kind == "ship" and "faction" in updates:
                    self.dispatch_mission_trigger("ship_faction_changed", {
                        "name": entity.name, "faction": getattr(entity, "faction", ""),
                        "ship_class": getattr(entity, "ship_type", ""),
                    })
                self.dispatch_mission_trigger("entity_modified", {"entity_kind": kind, "entity_id": entity_id})
            return True
        except (TypeError, ValueError, OverflowError):
            return False

    def move_script_entity(self, kind, entity_id, x, y):
        kind = self.script_entity_kind(kind)
        entity = self.find_script_entity(kind, entity_id)
        if entity is None:
            return False
        x, y = float(x), float(y)
        if not math.isfinite(x) or not math.isfinite(y):
            return False
        if kind == "island":
            polygon = entity.get("polygon", [])
            cx = sum(point[0] for point in polygon) / len(polygon)
            cy = sum(point[1] for point in polygon) / len(polygon)
            dx, dy = x - cx, y - cy
            moved = [[px + dx, py + dy] for px, py in polygon]
            return self.modify_script_entity(kind, entity_id, {"polygon": moved})
        if kind == "reef":
            dx, dy = x - entity.center_x, y - entity.center_y
            moved = [[px + dx, py + dy] for px, py in entity.polygon]
            return self.modify_script_entity(kind, entity_id, {"polygon": moved})
        if kind == "port":
            dx, dy = x - entity.x, y - entity.y
            return self.modify_script_entity(kind, entity_id, {"x": x, "y": y, "shore_x": entity.shore_x + dx, "shore_y": entity.shore_y + dy})
        if kind == "wreck":
            return self.modify_script_entity(kind, entity_id, {"x": x, "y": y})
        if kind == "ship":
            return self.modify_script_entity(kind, entity_id, {"x": x, "y": y})
        if kind == "fleet":
            ships = [
                ship for group in (self.pirates, self.traffic_ships, self.fleet)
                for ship in group if getattr(ship, "fleet_id", "") == str(entity_id)
            ]
            if not ships:
                return False
            center_x = sum(float(ship.x) for ship in ships) / len(ships)
            center_y = sum(float(ship.y) for ship in ships) / len(ships)
            dx, dy = x - center_x, y - center_y
            for ship in ships:
                ship.x = float(ship.x) + dx
                ship.y = float(ship.y) + dy
                if hasattr(ship, "anchor_x"):
                    ship.anchor_x, ship.anchor_y = ship.x, ship.y
                self.store_script_entity("ship", ship.name, self.capture_script_entity_properties("ship", ship.name, ship))
            fleet_record = self.script_entity_objects.get(("fleet", str(entity_id)))
            if isinstance(fleet_record, dict):
                fleet_record["x"], fleet_record["y"] = x, y
                for ship_record in fleet_record.get("ships", []):
                    if not isinstance(ship_record, dict):
                        continue
                    member_name = str(ship_record.get("name", ""))
                    member = next((ship for ship in ships if ship.name == member_name), None)
                    if member is not None:
                        ship_record["x"], ship_record["y"] = member.x, member.y
                saved_record = copy.deepcopy(fleet_record)
                self.store_script_entity("fleet", entity_id, saved_record)
            self.dispatch_mission_trigger("entity_modified", {"entity_kind": "fleet", "entity_id": str(entity_id)})
            return True
        if kind == "entity" and isinstance(entity, dict):
            return self.modify_script_entity(kind, entity_id, {"x": x, "y": y})
        return False

    def delete_script_entity(self, kind, entity_id, record=True):
        kind = self.script_entity_kind(kind)
        entity_id = str(entity_id)
        entity = self.find_script_entity(kind, entity_id)
        if entity is None:
            return False
        if kind == "port":
            if self.docked_port == entity_id or len(self.ports) <= 1:
                return False
            self.ports = [item for item in self.ports if item is not entity]
            self.ports_by_name.pop(entity_id, None)
            world_data_module.PORT_SERVICE_DATA.pop(entity_id, None)
            for mapping_name in ("port_greetings", "news_by_port", "harbour_layouts", "port_defence_cooldowns"):
                mapping = getattr(self, mapping_name, None)
                if isinstance(mapping, dict):
                    mapping.pop(entity_id, None)
            if getattr(self, "last_docked_port", None) == entity_id:
                replacement = min(self.ports, key=lambda port: math.hypot(port.x - self.ship_x, port.y - self.ship_y), default=None)
                self.last_docked_port = replacement.name if replacement else None
            if hasattr(self, "port_settlements"):
                from ..settlements import build_port_settlements
                self.port_settlements = build_port_settlements(self.ports, self.land)
            if hasattr(self, "harbour_wall_polygons"):
                self.harbour_wall_polygons = [poly for layout in getattr(self, "harbour_layouts", {}).values() for poly in layout.get("collision_polygons", [])]
        elif kind == "island":
            self.dynamic_islands = [item for item in self.dynamic_islands if item is not entity]
            if entity.get("polygon") in self.land:
                self.land.remove(entity["polygon"])
        elif kind == "reef":
            self.reefs = [item for item in self.reefs if item is not entity]
        elif kind == "wreck":
            self.shipwrecks = [item for item in self.shipwrecks if item is not entity]
        elif kind == "ship":
            self.pirates = [item for item in self.pirates if item is not entity]
            self.traffic_ships = [item for item in self.traffic_ships if item is not entity]
            self.fleet = [item for item in self.fleet if item is not entity]
            if hasattr(self, "rebuild_npc_target_lookup"):
                self.rebuild_npc_target_lookup(force=True)
            if hasattr(self, "rebuild_npc_fleet_index"):
                self.rebuild_npc_fleet_index(force=True)
            if hasattr(self, "rebuild_npc_spatial_index"):
                self.rebuild_npc_spatial_index()
        elif kind == "fleet":
            fleet_id = str(getattr(entity, "fleet_id", entity_id) if not isinstance(entity, dict) else entity_id)
            ships = [ship for group in (self.pirates, self.traffic_ships, self.fleet) for ship in group if getattr(ship, "fleet_id", "") == fleet_id]
            self.pirates = [ship for ship in self.pirates if getattr(ship, "fleet_id", "") != fleet_id]
            self.traffic_ships = [ship for ship in self.traffic_ships if getattr(ship, "fleet_id", "") != fleet_id]
            self.fleet = [ship for ship in self.fleet if getattr(ship, "fleet_id", "") != fleet_id]
            for ship in ships:
                self.script_entities.get("ship", {}).pop(ship.name, None)
            if hasattr(self, "rebuild_npc_target_lookup"):
                self.rebuild_npc_target_lookup(force=True)
            if hasattr(self, "rebuild_npc_fleet_index"):
                self.rebuild_npc_fleet_index(force=True)
            if hasattr(self, "rebuild_npc_spatial_index"):
                self.rebuild_npc_spatial_index()
        elif kind == "shipyard":
            world_data_module.SHIPYARD_DEFINITIONS.pop(entity_id, None)
            for profile in world_data_module.PORT_SERVICE_DATA.values():
                if isinstance(profile, dict):
                    profile["shipyards"] = [value for value in profile.get("shipyards", []) if value != entity_id]
        elif kind == "ship_class":
            if entity_id == self.current_ship or any(getattr(ship, "ship_type", "") == entity_id for group in (self.fleet, self.pirates, self.traffic_ships) for ship in group):
                return False
            SHIP_CLASSES.pop(entity_id, None)
            if entity_id in world_data_module.SHIP_CLASS_ORDER:
                world_data_module.SHIP_CLASS_ORDER.remove(entity_id)
            if entity_id in ships_module.SHIP_CLASS_ORDER:
                ships_module.SHIP_CLASS_ORDER.remove(entity_id)
            for yard in world_data_module.SHIPYARD_DEFINITIONS.values():
                if isinstance(yard, dict):
                    yard["ship_classes"] = [value for value in yard.get("ship_classes", []) if value != entity_id]
            for values in world_data_module.SHIP_CLASS_GROUPS.values():
                if entity_id in values:
                    values.remove(entity_id)
            for values in world_data_module.SHIP_SPAWN_POOLS.values():
                if entity_id in values:
                    values.remove(entity_id)
            CARGO_CAPACITY_BY_SHIP.pop(entity_id, None)
            SHIP_COLLISION_RADII.pop(entity_id, None)
        elif kind == "faction":
            if any(port.faction == entity_id for port in self.ports) or any(
                getattr(ship, "faction", "") == entity_id
                for group in (self.fleet, self.pirates, self.traffic_ships) for ship in group
            ):
                return False
            if entity_id in world_data_module.FACTION_NAMES:
                world_data_module.FACTION_NAMES.remove(entity_id)
            world_data_module.FACTION_COLOURS.pop(entity_id, None)
            world_data_module.FACTION_PRODUCES.pop(entity_id, None)
            world_data_module.FACTION_WANTS.pop(entity_id, None)
            world_data_module.FACTION_SETTINGS.get("INITIAL_RELATIONS", {}).pop(entity_id, None)
            for key in ("NAVAL_FACTIONS", "TRADE_FACTIONS", "CIVILIAN_FACTIONS", "CONTRABAND_RESTRICTED_FACTIONS"):
                values = world_data_module.FACTION_SETTINGS.get(key, [])
                if isinstance(values, list):
                    world_data_module.FACTION_SETTINGS[key] = [value for value in values if value != entity_id]
            relations = getattr(self, "faction_relations", None)
            if isinstance(relations, dict):
                relations.pop(entity_id, None)
            for palettes in world_data_module.WORLD_OBJECTS.get("FACTION_VISUALS", {}).values():
                if isinstance(palettes, dict):
                    palettes.pop(entity_id, None)
        self.script_entities.get(kind, {}).pop(entity_id, None)
        self.script_entity_objects.pop((kind, entity_id), None)
        if record:
            deleted = self.script_deleted_entities.setdefault(kind, [])
            if entity_id not in deleted:
                deleted.append(entity_id)
            self.dispatch_mission_trigger(f"{kind}_deleted", {"entity_kind": kind, "entity_id": entity_id, "name": entity_id})
            self.dispatch_mission_trigger("entity_deleted", {"entity_kind": kind, "entity_id": entity_id, "name": entity_id})
        return True

    def dispatch_mission_trigger(self, event_name, payload=None):
        event_name = MissionParser.normalise_event_name(event_name)
        payload = copy.deepcopy(payload) if isinstance(payload, dict) else {}
        active = self.active_mission()
        has_active_listener = bool(active and (active.sections.get(event_name) or active.sections.get(f"on_{event_name}")))
        has_start_listener = any(
            event_name in getattr(mission, "start_events", [])
            and self.mission_state(mission) == "available"
            for mission in self.missions
        )
        if self.conversation is not None:
            if has_active_listener or has_start_listener:
                self.pending_mission_triggers.append({"event": event_name, "payload": payload})
            return False
        context = {"name": event_name, "payload": payload}
        previous_context = getattr(self, "mission_trigger_context", {})
        self.mission_trigger_context = context
        try:
            active = self.active_mission()
            if active is not None:
                section = active.sections.get(event_name) or active.sections.get(f"on_{event_name}")
                if section:
                    section_name = event_name if active.sections.get(event_name) else f"on_{event_name}"
                    self.start_conversation(active, section_name)
                    if self.conversation is not None:
                        self.conversation.trigger_context = copy.deepcopy(context)
                    return True
            if self.active_mission_id is not None:
                if has_start_listener:
                    self.pending_mission_triggers.append({"event": event_name, "payload": payload})
                return False
            candidates = sorted(
                (mission for mission in self.missions if event_name in getattr(mission, "start_events", [])),
                key=lambda mission: (-int(getattr(mission, "priority", 0)), mission.title.casefold()),
            )
            for mission in candidates:
                if self.mission_state(mission) != "available":
                    continue
                if mission.category == "intro" and getattr(self, "world_flags", {}).get("tutorial_complete", False):
                    continue
                if mission.category != "intro" and not self.intro_mission_completed():
                    continue
                if not self.requirements_met(mission) or not self.mission_is_visible(mission):
                    continue
                expression = getattr(mission, "start_expression", "")
                if expression and not self.evaluate_mission_script_expression(expression):
                    continue
                accepted = self.accept_mission(mission, start_accept_dialogue=False)
                if accepted:
                    section_name = event_name if mission.sections.get(event_name) else f"on_{event_name}"
                    if mission.sections.get(section_name):
                        self.start_conversation(mission, section_name)
                    elif mission.sections.get("accept"):
                        self.start_conversation(mission, "accept")
                    if self.conversation is not None:
                        self.conversation.trigger_context = copy.deepcopy(context)
                return accepted
            return False
        except MissionExpressionError as error:
            self.add_journal(f"A mission trigger for '{event_name}' could not be evaluated: {error}")
            return False
        finally:
            self.mission_trigger_context = previous_context

    def process_pending_mission_triggers(self):
        if self.conversation is not None or not self.pending_mission_triggers:
            return
        pending = list(self.pending_mission_triggers)
        self.pending_mission_triggers = []
        for index, item in enumerate(pending):
            self.dispatch_mission_trigger(item.get("event", ""), item.get("payload", {}))
            if self.conversation is not None:
                self.pending_mission_triggers = pending[index + 1:] + self.pending_mission_triggers
                return

    def update_scheduled_script_actions(self, dt):
        if not self.scheduled_script_actions:
            return
        now = float(self.world_time)
        pending = []
        due = []
        for item in self.scheduled_script_actions:
            if float(item.get("due", now + 1.0)) <= now:
                due.append(item)
            else:
                pending.append(item)
        self.scheduled_script_actions = pending
        for item in due:
            mission = next((entry for entry in self.missions if entry.mission_id == item.get("mission_id")), None)
            self.execute_mission_script_action(str(item.get("command", "")), str(item.get("payload", "")), mission)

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

        def selected_port(name=None):
            port_name = str(name or self.docked_port or "")
            return self.ports_by_name.get(port_name)

        def port_prosperity(name=None):
            port = selected_port(name)
            return float(getattr(port, "local_prosperity", 0.0)) if port else 0.0

        def port_has_service(service, name=None):
            port = selected_port(name)
            return bool(port and (getattr(port, "services", {}) or {}).get(str(service), False))

        def port_has_shipyard(yard_id, name=None):
            port = selected_port(name)
            if port is None:
                return False
            profile = world_data_module.PORT_SERVICE_DATA.get(port.name, {})
            return str(yard_id) in profile.get("shipyards", [])

        def shipyard_has_class(yard_id, ship_class):
            definition = world_data_module.SHIPYARD_DEFINITIONS.get(str(yard_id), {})
            return str(ship_class) in definition.get("ship_classes", [])

        def entity_position(kind, name):
            kind = self.script_entity_kind(kind)
            name = str(name)
            entity = self.find_script_entity(kind, name)
            if entity is None:
                return None
            if kind in {"island", "reef"}:
                if isinstance(entity, dict):
                    polygon = entity.get("polygon", [])
                    if polygon:
                        return sum(float(point[0]) for point in polygon) / len(polygon), sum(float(point[1]) for point in polygon) / len(polygon)
                    if "x" in entity and "y" in entity:
                        return float(entity["x"]), float(entity["y"])
                    return None
                return float(entity.center_x), float(entity.center_y)
            if kind == "fleet":
                ships = [
                    ship for group in (self.pirates, self.traffic_ships, self.fleet)
                    for ship in group
                    if getattr(ship, "fleet_id", "") == name
                    and float(getattr(ship, "hull", 0.0)) > 0.0
                    and not getattr(ship, "sinking", False)
                    and not getattr(ship, "dead", False)
                ]
                if ships:
                    return sum(float(ship.x) for ship in ships) / len(ships), sum(float(ship.y) for ship in ships) / len(ships)
            if isinstance(entity, dict):
                if "x" in entity and "y" in entity:
                    return float(entity["x"]), float(entity["y"])
                return None
            if hasattr(entity, "x") and hasattr(entity, "y"):
                return float(entity.x), float(entity.y)
            return None

        def distance_to_entity(kind, name):
            point = entity_position(kind, name)
            return math.hypot(point[0] - self.ship_x, point[1] - self.ship_y) if point else 1e12

        def entity_exists(kind, name):
            return self.find_script_entity(str(kind), str(name)) is not None

        current_port = selected_port()
        conversation_context = getattr(getattr(self, "conversation", None), "trigger_context", {})
        trigger_context = conversation_context or getattr(self, "mission_trigger_context", {}) or {}
        trigger_payload = trigger_context.get("payload", {}) if isinstance(trigger_context, dict) else {}

        def trigger_number(key, default=0.0):
            try:
                value = float(trigger_payload.get(key, default))
            except (TypeError, ValueError, OverflowError):
                return default
            return value if math.isfinite(value) else default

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
            "combat_rating": float(getattr(self, "combat_rating", 0.0)),
            "combat_kills": int(getattr(self, "combat_kills", 0)),
            "is_disabled": bool(getattr(self, "player_disabled", False)),
            "disabled": bool(getattr(self, "player_disabled", False)),
            "boarding": bool(getattr(self, "boarding_open", False)),
            "boarding_target": str(getattr(getattr(self, "boarding_target", None), "name", "")),
            "current_port_faction": str(getattr(current_port, "faction", "")),
            "current_port_prosperity": float(getattr(current_port, "local_prosperity", 0.0)) if current_port else 0.0,
            "current_port_services": tuple(key for key, enabled in (getattr(current_port, "services", {}) or {}).items() if enabled) if current_port else (),
            "current_port_shipyards": tuple(world_data_module.PORT_SERVICE_DATA.get(current_port.name, {}).get("shipyards", [])) if current_port else (),
            "event_name": str(trigger_context.get("name", "")) if isinstance(trigger_context, dict) else "",
            "event_entity": str(trigger_payload.get("name", trigger_payload.get("entity_id", ""))) if isinstance(trigger_payload, dict) else "",
            "event_entity_kind": str(trigger_payload.get("entity_kind", "")) if isinstance(trigger_payload, dict) else "",
            "event_entity_id": str(trigger_payload.get("entity_id", "")) if isinstance(trigger_payload, dict) else "",
            "event_faction": str(trigger_payload.get("faction", "")) if isinstance(trigger_payload, dict) else "",
            "event_ship_class": str(trigger_payload.get("ship_class", "")) if isinstance(trigger_payload, dict) else "",
            "event_prosperity": trigger_number("prosperity"),
            "event_hull_percent": trigger_number("hull_percent"),
            "event_by_player": bool(trigger_payload.get("by_player", False)) if isinstance(trigger_payload, dict) else False,
            "event_x": trigger_number("x"),
            "event_y": trigger_number("y"),
            "event_cause": str(trigger_payload.get("cause", "")) if isinstance(trigger_payload, dict) else "",
            "event_previous_faction": str(trigger_payload.get("previous_faction", "")) if isinstance(trigger_payload, dict) else "",
            "event_attacker": str(trigger_payload.get("attacker", "")) if isinstance(trigger_payload, dict) else "",
            "event_attacker_faction": str(trigger_payload.get("attacker_faction", "")) if isinstance(trigger_payload, dict) else "",
            "event_port": str(trigger_payload.get("port", "")) if isinstance(trigger_payload, dict) else "",
            "event_services": tuple(str(value) for value in trigger_payload.get("services", [])) if isinstance(trigger_payload, dict) and isinstance(trigger_payload.get("services", []), (list, tuple, set)) else (),
            "event_shipyards": tuple(str(value) for value in trigger_payload.get("shipyards", [])) if isinstance(trigger_payload, dict) and isinstance(trigger_payload.get("shipyards", []), (list, tuple, set)) else (),
            "event_amount": trigger_number("amount"),
            "event_combat_rating": trigger_number("combat_rating", float(getattr(self, "combat_rating", 0.0))),
            "event_previous_combat_rating": trigger_number("previous", float(getattr(self, "combat_rating", 0.0))),
            "random": lambda: self.rng.uniform(0.0, 100.0),
        }
        functions = {
            "flag": lambda key: self.world_flags.get(str(key), False),
            "variable": lambda key, scope="world": self.script_variable(key, scope),
            "var": lambda key, scope="world": self.script_variable(key, scope),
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
            "port_prosperity": port_prosperity,
            "port_has_service": port_has_service,
            "port_has_shipyard": port_has_shipyard,
            "shipyard_has_class": shipyard_has_class,
            "distance_to_entity": distance_to_entity,
            "entity_exists": entity_exists,
            "faction_standing": lambda faction: self.faction_standing(str(faction)),
            "escort_count": lambda: sum(1 for ship in self.fleet if ship.hull > 0 and not ship.sinking and not getattr(ship, "mission_support_for", "") and not getattr(ship, "parked_port", "")),
            "has_ship_class": lambda ship_class: self.current_ship == str(ship_class) or any(ship.ship_type == str(ship_class) for ship in self.fleet if ship.hull > 0),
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
        if kind == "current_port_prosperity":
            port = self.ports_by_name.get(self.docked_port or "")
            return float(getattr(port, "local_prosperity", 0.0)) if port else 0.0
        if kind == "current_port_service":
            port = self.ports_by_name.get(self.docked_port or "")
            return bool(port and (getattr(port, "services", {}) or {}).get(str(condition.get("service", "")), False))
        if kind == "current_port_shipyard":
            port = self.ports_by_name.get(self.docked_port or "")
            profile = world_data_module.PORT_SERVICE_DATA.get(port.name, {}) if port else {}
            return str(condition.get("shipyard", "")) in profile.get("shipyards", [])
        if kind == "script_variable":
            return self.script_variable(str(condition.get("key", "")), str(condition.get("scope", "world")))
        if kind == "combat_rating":
            return float(self.player_combat_rating())
        if kind == "combat_kills":
            return int(getattr(self, "combat_kills", 0))
        if kind == "disabled":
            return bool(getattr(self, "player_disabled", False))
        if kind == "boarding":
            return bool(getattr(self, "boarding_open", False))
        if kind == "boarding_target":
            return str(getattr(getattr(self, "boarding_target", None), "name", ""))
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
            elif kind == "create_entity":
                created = self.create_script_entity(action.get("entity_kind", "entity"), action.get("entity_id", ""), action.get("properties", {}))
                if not created:
                    self.add_journal(f"The world could not create {action.get('entity_kind', 'entity')} '{action.get('entity_id', '')}'.")
            elif kind == "modify_entity":
                changed = self.modify_script_entity(
                    action.get("entity_kind", "entity"), action.get("entity_id", ""),
                    {str(action.get("property", "")): action.get("value")},
                )
                if not changed:
                    self.add_journal(f"The world could not modify {action.get('entity_kind', 'entity')} '{action.get('entity_id', '')}'.")
            elif kind == "delete_entity":
                if not self.delete_script_entity(action.get("entity_kind", "entity"), action.get("entity_id", "")):
                    self.add_journal(f"The world could not remove {action.get('entity_kind', 'entity')} '{action.get('entity_id', '')}'.")
            elif kind == "move_entity":
                if not self.move_script_entity(action.get("entity_kind", "entity"), action.get("entity_id", ""), action.get("x", 0), action.get("y", 0)):
                    self.add_journal(f"The world could not move {action.get('entity_kind', 'entity')} '{action.get('entity_id', '')}'.")
            elif kind in {"add_port_service", "remove_port_service"}:
                port = self.ports_by_name.get(str(action.get("port", "")))
                if port:
                    services = dict(port.services or {})
                    services[str(action.get("service", ""))] = kind == "add_port_service"
                    self.modify_script_entity("port", port.name, {"services": services})
            elif kind in {"add_shipyard_ship", "remove_shipyard_ship"}:
                yard_id = str(action.get("shipyard", ""))
                ship_class = str(action.get("ship_class", ""))
                yard = world_data_module.SHIPYARD_DEFINITIONS.get(yard_id)
                if yard and (kind == "remove_shipyard_ship" or ship_class in SHIP_CLASSES):
                    ship_classes = list(yard.get("ship_classes", []))
                    if kind == "add_shipyard_ship" and ship_class not in ship_classes:
                        ship_classes.append(ship_class)
                    elif kind == "remove_shipyard_ship":
                        ship_classes = [value for value in ship_classes if value != ship_class]
                    self.modify_script_entity("shipyard", yard_id, {"ship_classes": ship_classes})
            elif kind in {"set_variable", "add_variable", "remove_variable"}:
                operation = {"set_variable": "set", "add_variable": "add", "remove_variable": "remove"}[kind]
                self.set_script_variable(action.get("key", ""), action.get("value"), action.get("scope", "world"), operation)
            elif kind == "schedule_action":
                self.scheduled_script_actions.append({
                    "due": float(self.world_time) + max(0.0, float(action.get("delay", 0.0))),
                    "command": str(action.get("command", "")),
                    "payload": str(action.get("payload", "")),
                    "mission_id": str(event.get("id", "")).removeprefix("mission-"),
                })
            elif kind == "emit_event":
                self.dispatch_mission_trigger(action.get("event", ""), action.get("payload", {}))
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
                    self.modify_script_entity("port", port.name, {"faction": str(action.get("faction", FACTION_SETTINGS["DEFAULT_FACTION"]))})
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
        self.process_pending_mission_triggers()
        self.update_scheduled_script_actions(dt)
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
