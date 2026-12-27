import math
import random

from ..common import *


class BoardingMixin:
    def initialise_boarding(self):
        self.boarding_open = False
        self.boarding_mode = "choice"
        self.boarding_target = None
        self.boarding_captured = False
        self.boarding_selected_loot = 0
        self.boarding_loot_scroll = 0
        self.boarding_battle_timer = 0.0
        self.boarding_battle_round = 0
        self.boarding_battle_log = []
        self.boarding_round_report = {}
        self.boarding_message = ""
        self.boarding_crew_assignment = 0
        self.boarding_button_rects = {}
        self.boarding_loot_row_rects = []
        self.boarding_last_target_position = None

    def boarding_settings(self):
        values = BOARDING_CONFIG if isinstance(BOARDING_CONFIG, dict) else {}
        return values

    def ship_crew_efficiency(self, ship_type, crew, mode="movement"):
        minimum, _ = ship_crew_limits(ship_type)
        try:
            count = max(0, int(crew))
        except (TypeError, ValueError, OverflowError):
            count = 0
        if count >= minimum:
            return 1.0
        settings = self.boarding_settings()
        floor_key = "under_crew_fire_floor" if mode == "fire" else "under_crew_movement_floor"
        floor = max(0.05, min(0.95, float(settings.get(floor_key, 0.25))))
        curve = max(0.5, min(3.0, float(settings.get("under_crew_curve", 2.0))))
        ratio = max(0.0, min(1.0, count / max(1, minimum)))
        return floor + (1.0 - floor) * ratio ** curve

    def vessel_crew_instability(self, vessel):
        if vessel is self:
            ship_type, crew = self.current_ship, self.player_crew
        else:
            ship_type = getattr(vessel, "ship_type", DEFAULT_SHIP_CLASS)
            crew = getattr(vessel, "crew", 0)
        minimum = ship_crew_limits(ship_type)[0]
        return max(0.0, min(1.0, 1.0 - max(0, int(crew or 0)) / max(1, minimum)))

    def vessel_crew_steering_error(self, vessel):
        instability = self.vessel_crew_instability(vessel)
        if instability <= 0.0:
            return 0.0
        maximum = max(0.0, float(self.boarding_settings().get("under_crew_turn_error_degrees", 32.0)))
        return self.rng.uniform(-maximum, maximum) * instability ** 1.35

    def vessel_crew_misfires(self, vessel):
        instability = self.vessel_crew_instability(vessel)
        if instability <= 0.0:
            return False
        chance = max(0.0, min(0.9, float(self.boarding_settings().get("under_crew_misfire_chance", 0.42))))
        return self.rng.random() < chance * instability ** 1.25

    def vessel_crew_fire_error(self, vessel):
        instability = self.vessel_crew_instability(vessel)
        if instability <= 0.0:
            return 0.0
        maximum = max(0.0, float(self.boarding_settings().get("under_crew_fire_error_degrees", 24.0)))
        return self.rng.uniform(-maximum, maximum) * instability ** 1.3

    def vessel_crew_efficiency(self, vessel, mode="movement"):
        if vessel is self:
            return self.ship_crew_efficiency(self.current_ship, self.player_crew, mode)
        return self.ship_crew_efficiency(
            getattr(vessel, "ship_type", "Sloop"), getattr(vessel, "crew", 0), mode
        )

    def is_boardable_hostile_ship(self, target):
        if target is None or target is self or getattr(target, "hull", 0) <= 0:
            return False
        if getattr(target, "sinking", False) or getattr(target, "dead", False):
            return False
        if any(member is target for member in getattr(self, "fleet", ())):
            return False
        in_world = any(any(candidate is target for candidate in collection)
                       for collection in (getattr(self, "pirates", ()), getattr(self, "traffic_ships", ())))
        return bool(in_world and not self.vessel_is_non_hostile_to_player(target))

    def start_boarding_autopilot(self, target):
        if not self.is_boardable_hostile_ship(target):
            return False
        if self.ship_is_disabled(self) or self.docked_port or self.player_sinking_active or self.player_lost:
            return False
        self.cancel_port_autopilot(show_message=False)
        self.autopilot_boarding_target = target
        self.autopilot_repair_target = None
        self.autopilot_port_name = None
        self.autopilot_target_point = (float(target.x), float(target.y))
        self.autopilot_previous_oars = bool(self.oars_deployed)
        self.autopilot_course_heading = self.ship_heading
        self.autopilot_boarding_side = self._boarding_side_for_target(target)
        self.boarding_last_target_position = None
        self.camera_follow = True
        self.invalidate_navigation_route(self)
        self.toast_message(f"The first mate is bringing {self.player_ship_name} alongside {target.name} to board.", 4.2)
        return True

    def _boarding_side_for_target(self, target):
        angle = math.radians(float(getattr(target, "heading", 0.0)) + 90.0)
        side_x, side_y = math.cos(angle), math.sin(angle)
        relative_x = self.ship_x - float(target.x)
        relative_y = self.ship_y - float(target.y)
        return 1 if relative_x * side_x + relative_y * side_y >= 0.0 else -1

    def boarding_approach_point(self, target):
        side = int(getattr(self, "autopilot_boarding_side", 1) or 1)
        angle = math.radians(float(getattr(target, "heading", 0.0)) + 90.0 * side)
        target_radius = SHIP_COLLISION_RADII.get(getattr(target, "ship_type", "Sloop"), 28.0)
        player_radius = SHIP_COLLISION_RADII.get(self.current_ship, PLAYER_RADIUS)
        gap = max(34.0, float(self.boarding_settings().get("approach_side_offset", 76.0)))
        distance = target_radius + player_radius + gap
        return (float(target.x) + math.cos(angle) * distance,
                float(target.y) + math.sin(angle) * distance)

    def _boarding_manifest_seed(self, target):
        text = f"{getattr(target, 'name', '')}|{getattr(target, 'ship_type', '')}|{getattr(target, 'faction', '')}|{getattr(target, 'role', '')}"
        return sum((index + 1) * ord(character) for index, character in enumerate(text)) % (2 ** 32)

    def boarding_manifest_for(self, target):
        manifest = getattr(target, "boarding_loot", None)
        if not isinstance(manifest, list):
            manifest = []
            target.boarding_loot = manifest
        if getattr(target, "boarding_loot_generated", False):
            return manifest
        rng = random.Random(self._boarding_manifest_seed(target))
        settings = self.boarding_settings()
        ship_type = getattr(target, "ship_type", DEFAULT_SHIP_CLASS)
        if ship_type not in SHIP_CLASSES:
            ship_type = DEFAULT_SHIP_CLASS
        is_traffic = any(candidate is target for candidate in getattr(self, "traffic_ships", ()))
        is_pirate = any(candidate is target for candidate in getattr(self, "pirates", ()))
        cargo_quantity = 0
        if is_traffic and getattr(target, "trade_good", "") in TRADE_GOODS_BY_ID:
            cargo_quantity = max(0, int(getattr(target, "trade_cargo", 0)))
            if cargo_quantity:
                good_id = target.trade_good
                good = TRADE_GOODS_BY_ID[good_id]
                manifest.append({
                    "id": good_id, "name": good["name"], "kind": "commodity",
                    "category": "commodity", "option": good_id,
                    "quantity": cargo_quantity, "space": float(good["space"]),
                })
        if is_pirate:
            low = max(0, int(settings.get("pirate_cargo_minimum", 4)))
            high = max(low, int(settings.get("pirate_cargo_maximum", 16)))
            cargo_quantity = rng.randint(low, high) if high else 0
        elif is_traffic and cargo_quantity <= 0:
            capacity = float(SHIP_CLASSES[ship_type].get("cargo", 0.0))
            cargo_quantity = max(0, int(round(capacity * max(0.0, min(1.0, float(settings.get("merchant_cargo_fraction", 0.35)))))))
        if cargo_quantity and not (is_traffic and getattr(target, "trade_good", "") in TRADE_GOODS_BY_ID and getattr(target, "trade_cargo", 0) > 0):
            goods = [good for good in TRADE_GOODS if good.get("id") in TRADE_GOODS_BY_ID]
            rng.shuffle(goods)
            goods_count = min(len(goods), rng.randint(1, 3))
            remaining = cargo_quantity
            for index, good in enumerate(goods[:goods_count]):
                quantity = remaining if index == goods_count - 1 else rng.randint(1, max(1, remaining // (goods_count - index)))
                quantity = min(remaining, max(1, quantity))
                if quantity:
                    manifest.append({
                        "id": good["id"], "name": good["name"], "kind": "commodity",
                        "category": "commodity", "option": good["id"],
                        "quantity": quantity, "space": float(good["space"]),
                    })
                    remaining -= quantity
                if remaining <= 0:
                    break
        cannon_units = max(0, int(getattr(target, "gun_count", max_broadside_guns(ship_type))))
        if not is_pirate:
            cannon_units = max_broadside_guns(ship_type)
        cannon_units = min(24, cannon_units)
        if cannon_units:
            manifest.append({
                "id": "captured_cannon_pair", "name": getattr(target, "cannon_type", "Standard Culverins"),
                "kind": "fitting", "category": "cannon_type",
                "option": getattr(target, "cannon_type", "Standard Culverins"),
                "quantity": cannon_units,
                "space": max(0.0, float(settings.get("cannon_space_per_unit", 0.55))),
            })
        customisation = normalise_ship_customisation(getattr(target, "customisation", None))
        sail_type = customisation.get("sail_type", DEFAULT_SHIP_CUSTOMISATION.get("sail_type", "Trade Canvas"))
        if sail_type not in SAIL_TYPES:
            sail_type = next(iter(SAIL_TYPES), "Trade Canvas")
        manifest.append({
            "id": "captured_sail_set", "name": sail_type, "kind": "fitting",
            "category": "sail_type", "option": sail_type, "quantity": 1,
            "space": max(0.0, float(settings.get("sail_set_space", 4.0))),
        })
        for fitting_id, fitting_name in (("spare_rigging", "Spare Rigging"), ("hull_timber", "Hull Timber")):
            manifest.append({
                "id": fitting_id, "name": fitting_name, "kind": "fitting",
                "category": "ship_supply", "option": fitting_name, "quantity": 1,
                "space": max(0.0, float(settings.get("fitting_space", 1.5))),
            })
        target.boarding_loot = manifest
        target.boarding_loot_generated = True
        return target.boarding_loot

    def open_boarding_screen(self, target):
        if target is None or getattr(target, "hull", 0) <= 0:
            return False
        self.boarding_target = target
        self.boarding_open = True
        self.boarding_captured = False
        self.boarding_mode = "choice"
        self.boarding_selected_loot = 0
        self.boarding_loot_scroll = 0
        self.boarding_battle_timer = 0.0
        self.boarding_battle_round = 0
        self.boarding_battle_log = []
        self.boarding_round_report = {}
        self.boarding_message = "The ships lie side by side. What shall be done with the vessel?"
        self.boarding_manifest_for(target)
        self.cannon_held[-1] = False
        self.cannon_held[1] = False
        self.chaser_held["bow"] = False
        self.chaser_held["stern"] = False
        self.toast_message(f"Alongside {target.name}. The boarding party is ready.", 3.0)
        return True

    def boarding_return_to_choice(self, message=""):
        self.boarding_mode = "choice"
        self.boarding_message = message or "Choose what to do next."
        self.boarding_battle_timer = 0.0

    def close_boarding_screen(self, retreat=False):
        target = getattr(self, "boarding_target", None)
        self.boarding_open = False
        self.boarding_mode = "choice"
        self.boarding_target = None
        self.boarding_captured = False
        self.boarding_button_rects = {}
        self.boarding_loot_row_rects = []
        self.boarding_last_target_position = None
        if target is not None:
            dx = self.ship_x - float(getattr(target, "x", self.ship_x))
            dy = self.ship_y - float(getattr(target, "y", self.ship_y))
            length = max(1.0, math.hypot(dx, dy))
            setting = "retreat_separation_speed" if retreat else "departure_separation_speed"
            default_speed = 22.0 if retreat else 12.0
            separation_speed = max(0.0, float(self.boarding_settings().get(setting, default_speed)))
            self.ship_vx = float(getattr(target, "vx", 0.0)) + dx / length * separation_speed
            self.ship_vy = float(getattr(target, "vy", 0.0)) + dy / length * separation_speed
            if retreat:
                self.toast_message("The boarding party has pulled back. Both crews remain aboard their ships.", 4.0)
            else:
                self.toast_message("The ships part company. The first mate awaits your next command.", 3.2)

    def boarding_available_loot_entries(self, target=None):
        target = target or getattr(self, "boarding_target", None)
        if target is None:
            return []
        return [(index, item) for index, item in enumerate(getattr(target, "boarding_loot", []))
                if isinstance(item, dict) and int(item.get("quantity", 0)) > 0]

    def take_boarding_loot(self, take_all=False):
        target = getattr(self, "boarding_target", None)
        if target is None:
            return 0
        self.boarding_manifest_for(target)
        available_entries = self.boarding_available_loot_entries(target)
        if not available_entries:
            self.boarding_message = "There is nothing left aboard to recover."
            return 0
        self.boarding_selected_loot = max(0, min(len(available_entries) - 1, int(self.boarding_selected_loot)))
        manifest_index, item = available_entries[self.boarding_selected_loot]
        quantity = max(0, int(item.get("quantity", 0)))
        space = max(0.0001, float(item.get("space", 0.0)))
        free_space = self.cargo_free_space()
        maximum = min(quantity, int(math.floor((free_space + 0.000001) / space)))
        amount = maximum if take_all else min(1, maximum)
        if amount <= 0:
            self.boarding_message = "There is not enough free hold space for that item."
            return 0
        if item.get("kind") == "commodity":
            good_id = str(item.get("option", item.get("id", "")))
            if good_id not in TRADE_GOODS_BY_ID:
                self.boarding_message = "That commodity is not recognised by the ship's cargo ledger."
                return 0
            self.cargo_hold[good_id] = max(0, int(self.cargo_hold.get(good_id, 0))) + amount
        else:
            item_id = str(item.get("id", "recovered_fitting"))
            existing = next((row for row in self.salvage_hold
                             if row.get("id") == item_id and row.get("option") == item.get("option")), None)
            if existing is None:
                existing = {
                    "id": item_id, "name": str(item.get("name", "Recovered fitting")),
                    "category": str(item.get("category", "")),
                    "option": str(item.get("option", "")), "quantity": 0,
                    "space": float(item.get("space", 0.0)),
                }
                self.salvage_hold.append(existing)
            existing["quantity"] = max(0, int(existing.get("quantity", 0))) + amount
        item["quantity"] = quantity - amount
        remaining_entries = self.boarding_available_loot_entries(target)
        self.boarding_selected_loot = min(self.boarding_selected_loot, max(0, len(remaining_entries) - 1))
        self.boarding_message = f"Recovered {amount} × {item.get('name', 'item')}."
        self.add_journal(f"Recovered {amount} × {item.get('name', 'item')} from {target.name}.")
        return amount

    def start_boarding_attack(self):
        target = getattr(self, "boarding_target", None)
        if target is None:
            return False
        self.dispatch_mission_trigger("boarding", {
            "name": getattr(target, "name", "Unknown vessel"),
            "ship_class": getattr(target, "ship_type", ""),
            "faction": getattr(target, "faction", ""),
            "hull_percent": 100.0 * float(getattr(target, "hull", 0)) / max(1.0, float(getattr(target, "max_hull", 1))),
            "by_player": True,
        })
        if self.conversation is not None:
            return True
        if max(0, int(getattr(target, "crew", 0))) <= 0:
            self.capture_boarded_ship(target)
            return True
        if self.player_crew <= 0:
            self.boarding_message = "There are too few hands left aboard your ship to mount an attack."
            return False
        self.boarding_mode = "battle"
        self.boarding_battle_round = 0
        self.boarding_battle_log = []
        self.boarding_enemy_counter_pending = False
        self._boarding_battle_round("attack")
        return True

    def _boarding_battle_round(self, action="attack", enemy_initiative=False):
        target = getattr(self, "boarding_target", None)
        if target is None or not self.boarding_open:
            return
        player_count = max(0, int(self.player_crew))
        enemy_count = max(0, int(getattr(target, "crew", 0)))
        if player_count <= 0:
            self.player_lost = True
            self.player_sinking_active = False
            self.docked_port = None
            self.menu_mode = "game_over"
            self.menu_selection = 0
            self.boarding_open = False
            self.add_journal(f"Your crew was wiped out while attempting to board {getattr(target, 'name', 'the enemy vessel')}. The enemy has taken your flagship.")
            self.toast_message("Your boarding party has been defeated. You have been captured.", 8.0)
            return
        if enemy_count <= 0:
            self.capture_boarded_ship(target)
            return
        settings = self.boarding_settings()
        player_morale = max(0.0, min(100.0, float(getattr(self, "player_crew_morale", 65.0))))
        player_loyalty = max(0.0, min(100.0, float(getattr(self, "player_crew_loyalty", 65.0))))
        enemy_morale = max(0.0, min(100.0, float(getattr(target, "crew_morale", 65.0))))
        enemy_loyalty = max(0.0, min(100.0, float(getattr(target, "crew_loyalty", 65.0))))
        morale_influence = max(0.0, min(1.0, float(settings.get("morale_influence", 0.25))))
        player_quality = max(0.55, min(1.45, 1.0 + (((player_morale + player_loyalty) / 2.0) - 50.0) / 100.0 * morale_influence))
        enemy_quality = max(0.55, min(1.45, 1.0 + (((enemy_morale + enemy_loyalty) / 2.0) - 50.0) / 100.0 * morale_influence))
        player_rate = max(0.005, float(settings.get("player_casualty_rate", 0.055)))
        enemy_rate = max(0.005, float(settings.get("enemy_casualty_rate", 0.095)))
        defending = action == "defend" or enemy_initiative
        defender_advantage = max(1.0, float(settings.get("defender_advantage_multiplier", 1.18)))
        if enemy_initiative:
            player_losses = min(player_count, max(1, int(math.ceil(enemy_count * enemy_rate * enemy_quality / max(0.35, player_quality) / defender_advantage))))
            enemy_losses = min(enemy_count, max(1, int(math.ceil(player_count * player_rate * player_quality / max(0.35, enemy_quality) * defender_advantage))))
        elif defending:
            player_losses = min(player_count, max(1, int(math.ceil(enemy_count * player_rate * enemy_quality / max(0.35, player_quality) / defender_advantage))))
            enemy_losses = min(enemy_count, max(1, int(math.ceil(player_count * enemy_rate * player_quality / max(0.35, enemy_quality) * defender_advantage))))
        else:
            player_losses = min(player_count, max(1, int(math.ceil(enemy_count * player_rate * enemy_quality / max(0.35, player_quality) * defender_advantage))))
            enemy_losses = min(enemy_count, max(1, int(math.ceil(player_count * enemy_rate * player_quality / max(0.35, enemy_quality) / defender_advantage))))
        self.player_crew = max(0, player_count - player_losses)
        target.crew = max(0, enemy_count - enemy_losses)
        self.adjust_crew_state(-min(10.0, 1.0 + player_losses * 0.9), -min(7.0, 0.8 + player_losses * 0.5), reason="The boarding action has cost the crew dearly.")
        target.crew_morale = max(0.0, enemy_morale - min(12.0, 2.0 + enemy_losses * 0.8))
        target.crew_loyalty = max(0.0, enemy_loyalty - min(10.0, 1.5 + enemy_losses * 0.6))
        self.boarding_battle_round += 1
        self.boarding_round_report = {
            "round": self.boarding_battle_round,
            "player_losses": player_losses,
            "enemy_losses": enemy_losses,
            "player_remaining": self.player_crew,
            "enemy_remaining": target.crew,
            "action": "Enemy attack" if enemy_initiative else ("Defend" if defending else "Attack"),
        }
        self.boarding_battle_log.append(
            f"{self.boarding_round_report['action']} {self.boarding_battle_round}: your crew lost {player_losses}; {target.name} lost {enemy_losses}."
        )
        self.boarding_battle_log = self.boarding_battle_log[-7:]
        if self.player_crew <= 0:
            self.player_lost = True
            self.player_sinking_active = False
            self.docked_port = None
            self.menu_mode = "game_over"
            self.menu_selection = 0
            self.boarding_open = False
            self.add_journal(f"Your crew was wiped out aboard {self.player_ship_name} during the boarding action against {target.name}.")
            self.toast_message("Your crew has been defeated. The enemy has captured your flagship.", 8.0)
            return
        if target.crew <= 0:
            self.capture_boarded_ship(target)
            return
        enemy_may_counter = self.player_crew < target.crew and self.rng.random() < max(0.0, min(1.0, float(settings.get("enemy_counterattack_chance", 0.32))))
        self.boarding_mode = "report"
        if enemy_may_counter:
            self.boarding_message = "Your crew is weakening. The defenders are preparing a counterattack; you may defend, attack first, or retreat."
            self.boarding_enemy_counter_pending = True
        else:
            self.boarding_message = "Review the casualties, then choose your next move."
            self.boarding_enemy_counter_pending = False

    def update_boarding(self, dt):
        if not self.boarding_open:
            return
        target = self.boarding_target
        if target is None or getattr(target, "hull", 0) <= 0:
            self.close_boarding_screen(retreat=True)

    def _boarding_crew_sources(self, captured=None):
        sources = [{
            "kind": "flagship", "vessel": self, "ship_type": self.current_ship,
            "name": self.player_ship_name, "crew": max(0, int(self.player_crew)),
            "minimum": ship_crew_limits(self.current_ship)[0],
        }]
        for _, escort in self.personal_fleet_entries():
            if escort is captured:
                continue
            if (getattr(escort, "parked_port", "") or getattr(escort, "sinking", False)
                    or getattr(escort, "hull", 0) <= 0 or getattr(escort, "mission_support_for", "")):
                continue
            sources.append({
                "kind": "escort", "vessel": escort, "ship_type": escort.ship_type,
                "name": escort.name, "crew": max(0, int(getattr(escort, "crew", 0) or 0)),
                "minimum": ship_crew_limits(escort.ship_type)[0],
            })
        return sources

    def _boarding_auto_allocate_crew(self, captured):
        required = ship_crew_limits(captured.ship_type)[0]
        sources = self._boarding_crew_sources(captured)
        remaining = required
        transfers = []
        surplus_sources = sorted(
            sources,
            key=lambda source: (-(source["crew"] - source["minimum"]), 0 if source["kind"] == "flagship" else 1),
        )
        for source in surplus_sources:
            surplus = max(0, source["crew"] - source["minimum"])
            moved = min(remaining, surplus)
            if moved:
                source["crew"] -= moved
                remaining -= moved
                transfers.append((source, moved, "surplus"))
            if remaining <= 0:
                break
        if remaining > 0:
            necessary_sources = sorted(
                sources,
                key=lambda source: (0 if source["kind"] == "flagship" else 1,
                                    -source["crew"]),
            )
            for source in necessary_sources:
                moved = min(remaining, source["crew"])
                if moved:
                    source["crew"] -= moved
                    remaining -= moved
                    transfers.append((source, moved, "necessary"))
                if remaining <= 0:
                    break
        for source in sources:
            if source["kind"] == "flagship":
                self.player_crew = source["crew"]
            else:
                source["vessel"].crew = source["crew"]
        assigned = required - remaining
        captured.crew = assigned
        transfer_text = "; ".join(
            f"{moved} from {source['name']} ({kind} crew)" for source, moved, kind in transfers
        ) or "no crew could be spared"
        shortages = [
            f"{source['name']} {source['crew']}/{source['minimum']}"
            for source in sources if source["crew"] < source["minimum"]
        ]
        self.add_journal(
            f"The captured {captured.name} was crewed with {assigned} hands against a minimum complement of {required}. Crew drawn: {transfer_text}."
        )
        if shortages:
            self.add_journal(
                "Ships now below minimum complement: " + ", ".join(shortages)
                + ". Their handling and gunnery will become increasingly unreliable until replenished in port."
            )
        if assigned < required:
            self.toast_message(
                f"{captured.name} has only {assigned} of {required} required hands. The fleet has run short of crew.", 5.5
            )
        else:
            self.toast_message(
                f"{captured.name} captured and crewed. Surplus hands were used first; the flagship supplied any remaining crew.", 5.0
            )
        return assigned

    def _boarding_available_crew(self):
        return sum(source["crew"] for source in self._boarding_crew_sources(getattr(self, "boarding_target", None)))

    def capture_boarded_ship(self, target):
        if target is None:
            return False
        ship_type = getattr(target, "ship_type", DEFAULT_SHIP_CLASS)
        if ship_type not in SHIP_CLASSES:
            ship_type = DEFAULT_SHIP_CLASS
        customisation = normalise_ship_customisation(getattr(target, "customisation", None))
        cannon_type = getattr(target, "cannon_type", customisation.get("cannon_type", "Standard Culverins"))
        if cannon_type not in CANNON_TYPES:
            cannon_type = "Standard Culverins"
        loot = [dict(item) for item in getattr(target, "boarding_loot", []) if isinstance(item, dict)]
        captured = FleetShip(
            name=str(getattr(target, "name", "Captured Vessel"))[:24],
            ship_type=ship_type,
            x=float(target.x), y=float(target.y), heading=float(getattr(target, "heading", 0.0)),
            hull=max(1, int(getattr(target, "hull", 1))),
            max_hull=max(1, int(getattr(target, "max_hull", 1))),
            vx=float(getattr(target, "vx", 0.0)), vy=float(getattr(target, "vy", 0.0)),
            anchor_x=float(target.x), anchor_y=float(target.y),
            customisation=customisation,
            cannon_loadout=default_cannon_loadout(ship_type, cannon_type, 0),
            quality=normalise_ship_quality(getattr(target, "quality", None)),
            crew=0,
            crew_morale=max(0.0, min(100.0, float(getattr(target, "crew_morale", 45.0)))),
            crew_loyalty=max(0.0, min(100.0, float(getattr(target, "crew_loyalty", 35.0)))),
            fleet_order="follow",
            player_incident_recorded=True,
            boarding_loot=loot,
            boarding_loot_generated=bool(getattr(target, "boarding_loot_generated", True)),
        )
        self.pirates = [ship for ship in self.pirates if ship is not target]
        self.traffic_ships = [ship for ship in self.traffic_ships if ship is not target]
        if not any(member is target for member in self.fleet):
            self.fleet.append(captured)
        else:
            captured = target
        self.fleet_serial += 1
        self.selected_vessel = captured
        self.fleet_order = "follow"
        self.fleet_focus_target = None
        self.boarding_target = captured
        self.boarding_captured = True
        self.boarding_crew_assignment = 0
        assigned = self._boarding_auto_allocate_crew(captured)
        self.boarding_mode = "loot" if any(int(item.get("quantity", 0)) > 0 for item in loot) else "choice"
        self.boarding_selected_loot = 0
        self.boarding_loot_scroll = 0
        self.boarding_message = (
            f"{captured.name} has been captured. The fleet automatically assigned {assigned} hands to the prize."
        )
        self.add_journal(
            f"Captured {captured.name}, a {ship_type}, after defeating its entire crew. The prize was added to the fleet and crew was redistributed automatically."
        )
        self.dispatch_mission_trigger("boarding_captured", {
            "name": captured.name,
            "ship_class": ship_type,
            "faction": getattr(captured, "faction", ""),
            "by_player": True,
        })
        self.invalidate_navigation_route(captured)
        self.toast_message(f"SHIP CAPTURED: {captured.name} has struck her colours and joins your fleet.", 5.0)
        return True

    def commission_captured_ship(self):
        target = getattr(self, "boarding_target", None)
        if target is None or not self.boarding_captured:
            return
        self.boarding_mode = "loot" if self.boarding_available_loot_entries(target) else "choice"
        self.boarding_message = f"{target.name} has {target.crew} hands aboard. Crew allocation was completed automatically."

    def _npc_boarding_actor_is_hostile_to_player(self, actor):
        if any(ship is actor for ship in getattr(self, "pirates", ())):
            attitude = str(getattr(actor, "player_attitude", "neutral")).lower()
            return bool(attitude == "hostile" or getattr(actor, "player_provoked", False)
                        or getattr(actor, "objective_target", False))
        return bool(getattr(actor, "hostile_to_player", False)
                    or str(getattr(actor, "player_attitude", "neutral")).lower() == "hostile")

    def _npc_can_board_vessel(self, attacker, target):
        if target is attacker or target is None:
            return False
        if target is self or any(member is target for member in getattr(self, "fleet", ())):
            return self._npc_boarding_actor_is_hostile_to_player(attacker)
        attacker_is_pirate = any(ship is attacker for ship in getattr(self, "pirates", ()))
        target_is_pirate = any(ship is target for ship in getattr(self, "pirates", ()))
        attacker_is_traffic = any(ship is attacker for ship in getattr(self, "traffic_ships", ()))
        target_is_traffic = any(ship is target for ship in getattr(self, "traffic_ships", ()))
        if attacker_is_pirate and target_is_traffic:
            return str(getattr(attacker, "player_attitude", "neutral")).lower() != "friendly"
        if attacker_is_traffic and target_is_pirate:
            return (
                getattr(attacker, "role", "") in {"merchant", "naval patrol"}
                and (str(getattr(target, "player_attitude", "neutral")).lower() != "friendly"
                     or getattr(target, "player_provoked", False)
                     or getattr(target, "objective_target", False))
            )
        if attacker_is_pirate and target_is_pirate:
            return bool(
                getattr(attacker, "fleet_id", "") != getattr(target, "fleet_id", "")
                and str(getattr(attacker, "player_attitude", "neutral")).lower()
                != str(getattr(target, "player_attitude", "neutral")).lower()
                and (getattr(attacker, "event_id", "") or getattr(attacker, "mission_behavior", "standard") != "standard")
            )
        if attacker_is_traffic and target_is_traffic:
            return bool(getattr(attacker, "hostile_to_player", False) != getattr(target, "hostile_to_player", False))
        return False

    def _npc_rescue_can_help(self, helper, target):
        if target is self or any(member is target for member in getattr(self, "fleet", ())):
            return bool(self.vessel_is_friendly_to_player(helper))
        helper_fleet = str(getattr(helper, "fleet_id", "") or "")
        target_fleet = str(getattr(target, "fleet_id", "") or "")
        helper_faction = str(getattr(helper, "faction", "") or "")
        target_faction = str(getattr(target, "faction", "") or "")
        return bool((helper_fleet and helper_fleet == target_fleet)
                    or (helper_faction and helper_faction == target_faction))

    def _npc_vessel_by_name(self, name):
        if name == "__player__":
            return self
        for collection in (getattr(self, "fleet", ()), getattr(self, "pirates", ()), getattr(self, "traffic_ships", ())):
            for vessel in collection:
                if getattr(vessel, "name", "") == name:
                    return vessel
        return None

    def _npc_boarding_target_for(self, attacker):
        name = str(getattr(attacker, "npc_boarding_target_name", "") or "")
        target = self._npc_vessel_by_name(name) if name else None
        if target is None or getattr(target, "hull", 0) <= 0 or not self.ship_is_disabled(target):
            return None
        return target

    def _npc_rescue_target_for(self, helper):
        name = str(getattr(helper, "npc_rescue_target_name", "") or "")
        target = self._npc_vessel_by_name(name) if name else None
        if target is None or getattr(target, "hull", 0) <= 0 or not self.ship_is_disabled(target):
            return None
        return target

    def assign_npc_boarding_and_rescue_targets(self):
        attackers = [ship for ship in getattr(self, "pirates", ()) if not ship.dead]
        attackers.extend(ship for ship in getattr(self, "traffic_ships", ()) if ship.hull > 0)
        attackers.extend(ship for ship in getattr(self, "fleet", ()) if ship.hull > 0 and not getattr(ship, "parked_port", ""))
        disabled_targets = []
        if not self.player_lost and self.ship_is_disabled(self):
            disabled_targets.append(self)
        disabled_targets.extend(
            ship for ship in getattr(self, "fleet", ())
            if ship.hull > 0 and not getattr(ship, "sinking", False)
            and not getattr(ship, "parked_port", "") and self.ship_is_disabled(ship)
        )
        disabled_targets.extend(
            ship for ship in getattr(self, "pirates", ())
            if not ship.dead and ship.hull > 0 and not ship.sinking and self.ship_is_disabled(ship)
        )
        disabled_targets.extend(
            ship for ship in getattr(self, "traffic_ships", ())
            if ship.hull > 0 and not ship.sinking and self.ship_is_disabled(ship)
        )
        boarding_detection = max(250.0, float(self.boarding_settings().get("npc_boarding_detection_range", 1550.0)))
        rescue_detection = max(250.0, float(self.boarding_settings().get("npc_rescue_detection_range", 1300.0)))
        for attacker in attackers:
            if (getattr(attacker, "hull", 0) <= 0 or getattr(attacker, "sinking", False)
                    or self.ship_is_disabled(attacker) or int(getattr(attacker, "crew", 0) or 0) <= 0
                    or getattr(attacker, "retreating", False)):
                attacker.npc_boarding_target_name = ""
                attacker.npc_rescue_target_name = ""
                continue
            current = self._npc_boarding_target_for(attacker)
            if current is None:
                candidates = []
                for target in disabled_targets:
                    if not self._npc_can_board_vessel(attacker, target):
                        continue
                    tx = self.ship_x if target is self else float(getattr(target, "x", 0.0))
                    ty = self.ship_y if target is self else float(getattr(target, "y", 0.0))
                    distance = math.hypot(tx - attacker.x, ty - attacker.y)
                    if distance <= boarding_detection:
                        candidates.append((distance, target))
                target = min(candidates, key=lambda item: item[0])[1] if candidates else None
                old_name = str(getattr(attacker, "npc_boarding_target_name", "") or "")
                new_name = "__player__" if target is self else (getattr(target, "name", "") if target else "")
                if old_name != new_name:
                    attacker.npc_boarding_timer = max(0.0, float(self.boarding_settings().get("npc_boarding_round_seconds", 3.4)))
                    if target is not None:
                        self.dispatch_mission_trigger("boarding", {
                            "name": "Player Flagship" if target is self else getattr(target, "name", "Unknown vessel"),
                            "ship_class": self.current_ship if target is self else getattr(target, "ship_type", ""),
                            "faction": "Player" if target is self else getattr(target, "faction", ""),
                            "attacker": getattr(attacker, "name", "Unknown vessel"),
                            "attacker_faction": getattr(attacker, "faction", ""),
                            "by_player": False,
                        })
                attacker.npc_boarding_target_name = new_name
            else:
                target = current
            if target is not None:
                attacker.npc_rescue_target_name = ""
                continue
            rescue = self._npc_rescue_target_for(attacker)
            if rescue is None:
                helper_candidates = []
                for candidate in disabled_targets:
                    if candidate is attacker or not self._npc_rescue_can_help(attacker, candidate):
                        continue
                    tx = self.ship_x if candidate is self else float(getattr(candidate, "x", 0.0))
                    ty = self.ship_y if candidate is self else float(getattr(candidate, "y", 0.0))
                    distance = math.hypot(tx - attacker.x, ty - attacker.y)
                    if distance <= rescue_detection:
                        helper_candidates.append((distance, candidate))
                rescue = min(helper_candidates, key=lambda item: item[0])[1] if helper_candidates else None
                attacker.npc_rescue_target_name = (
                    "__player__" if rescue is self else (getattr(rescue, "name", "") if rescue else "")
                )

    def _npc_approach_target_position(self, target):
        if target is self:
            return self.ship_x, self.ship_y
        return float(target.x), float(target.y)

    def _npc_dock_distance(self, attacker, target):
        attacker_type = getattr(attacker, "ship_type", DEFAULT_SHIP_CLASS)
        target_type = self.current_ship if target is self else getattr(target, "ship_type", DEFAULT_SHIP_CLASS)
        return max(112.0, SHIP_COLLISION_RADII.get(attacker_type, 30.0)
                   + SHIP_COLLISION_RADII.get(target_type, 30.0) + 44.0)

    def _npc_boarding_round(self, attacker, target):
        attacker_count = max(0, int(getattr(attacker, "crew", 0) or 0))
        defender_count = max(0, int(self.player_crew if target is self else getattr(target, "crew", 0) or 0))
        if attacker_count <= 0 or defender_count <= 0:
            if defender_count <= 0:
                self._npc_capture_disabled_vessel(attacker, target)
            return
        settings = self.boarding_settings()
        player_rate = max(0.005, float(settings.get("player_casualty_rate", 0.055)))
        enemy_rate = max(0.005, float(settings.get("enemy_casualty_rate", 0.095)))
        attacker_quality = max(0.55, min(1.45, 0.65 + float(getattr(attacker, "crew_morale", 60.0)) / 250.0
                                          + float(getattr(attacker, "crew_loyalty", 60.0)) / 500.0))
        defender_morale = getattr(self, "player_crew_morale", 65.0) if target is self else getattr(target, "crew_morale", 65.0)
        defender_loyalty = getattr(self, "player_crew_loyalty", 65.0) if target is self else getattr(target, "crew_loyalty", 65.0)
        defender_quality = max(0.55, min(1.45, 0.65 + float(defender_morale) / 250.0 + float(defender_loyalty) / 500.0))
        defender_advantage = max(1.0, float(settings.get("defender_advantage_multiplier", 1.18)))
        attacker_losses = min(attacker_count, max(1, int(math.ceil(defender_count * player_rate * defender_quality / attacker_quality * defender_advantage))))
        defender_losses = min(defender_count, max(1, int(math.ceil(attacker_count * enemy_rate * attacker_quality / defender_quality / defender_advantage))))
        attacker.crew = attacker_count - attacker_losses
        if target is self:
            self.player_crew = defender_count - defender_losses
            self.adjust_crew_state(-min(10.0, 1.0 + defender_losses * 0.9), -min(7.0, 0.8 + defender_losses * 0.5), reason="Enemy boarders have killed members of the crew.")
        else:
            target.crew = defender_count - defender_losses
            target.crew_morale = max(0.0, float(getattr(target, "crew_morale", 65.0)) - 2.0 - defender_losses * 0.7)
            target.crew_loyalty = max(0.0, float(getattr(target, "crew_loyalty", 65.0)) - 1.5 - defender_losses * 0.5)
        attacker.crew_morale = max(0.0, float(getattr(attacker, "crew_morale", 65.0)) - 1.6 - attacker_losses * 0.7)
        attacker.crew_loyalty = max(0.0, float(getattr(attacker, "crew_loyalty", 65.0)) - 1.0 - attacker_losses * 0.5)
        defender_remaining = self.player_crew if target is self else max(0, int(getattr(target, "crew", 0)))
        target_name = "your flagship" if target is self else getattr(target, "name", "the vessel")
        self._last_npc_boarding_notice = max(0.0, float(getattr(self, "_last_npc_boarding_notice", 0.0)))
        if self._last_npc_boarding_notice <= 0.0:
            self.toast_message(
                f"Boarding action: {attacker.name} lost {attacker_losses}; {target_name} lost {defender_losses}. Crew remaining: {attacker.crew} against {defender_remaining}.",
                4.2,
            )
            self._last_npc_boarding_notice = 5.0
        if attacker.crew <= 0:
            attacker.npc_boarding_target_name = ""
            attacker.npc_rescue_target_name = ""
            attacker.retreating = True
            self.add_journal(f"{attacker.name}'s boarding party was wiped out while attacking {target_name}.")
            if target is self and defender_remaining <= 0:
                self.player_lost = True
                self.player_sinking_active = False
                self.docked_port = None
                self.menu_mode = "game_over"
                self.menu_selection = 0
                self.add_journal("The attackers were also wiped out, but no crew remained aboard the flagship to save her.")
                self.toast_message("Your crew has been lost. The flagship is abandoned.", 8.0)
            return
        if defender_remaining <= 0:
            self._npc_capture_disabled_vessel(attacker, target)

    def _npc_capture_disabled_vessel(self, attacker, target):
        if max(0, int(getattr(attacker, "crew", 0) or 0)) <= 0:
            attacker.npc_boarding_target_name = ""
            attacker.npc_rescue_target_name = ""
            return
        if target is self:
            self.player_crew = 0
            self.player_lost = True
            self.player_sinking_active = False
            self.docked_port = None
            self.menu_mode = "game_over"
            self.menu_selection = 0
            attacker.npc_boarding_target_name = ""
            self.dispatch_mission_trigger("boarding_captured", {
                "name": "Player Flagship", "ship_class": self.current_ship,
                "attacker": getattr(attacker, "name", "Unknown vessel"),
                "attacker_faction": getattr(attacker, "faction", ""), "by_player": False,
            })
            self.add_journal(f"Enemy boarders from {attacker.name} overwhelmed the flagship and captured her.")
            self.toast_message("Your crew has been defeated. The flagship has been captured.", 8.0)
            return
        attacker_is_pirate = any(ship is attacker for ship in getattr(self, "pirates", ()))
        target_is_pirate = any(ship is target for ship in getattr(self, "pirates", ()))
        target_is_traffic = any(ship is target for ship in getattr(self, "traffic_ships", ()))
        target_is_fleet = any(ship is target for ship in getattr(self, "fleet", ()))
        target_is_native_to_attacker = (attacker_is_pirate and target_is_pirate) or (not attacker_is_pirate and target_is_traffic)
        attacker.npc_boarding_target_name = ""
        if target_is_native_to_attacker:
            prize = target
        else:
            self.fleet = [ship for ship in self.fleet if ship is not target]
            self.pirates = [ship for ship in self.pirates if ship is not target]
            self.traffic_ships = [ship for ship in self.traffic_ships if ship is not target]
            crew = max(0, int(getattr(target, "crew", 0) or 0))
            morale = float(getattr(target, "crew_morale", 45.0))
            loyalty = float(getattr(target, "crew_loyalty", 35.0))
            if attacker_is_pirate:
                prize = PirateShip(
                    name=str(getattr(target, "name", "Captured Prize")),
                    x=float(getattr(target, "x", 0.0)), y=float(getattr(target, "y", 0.0)),
                    heading=float(getattr(target, "heading", 0.0)),
                    hull=max(1, int(getattr(target, "hull", 1))),
                    max_hull=max(1, int(getattr(target, "max_hull", 1))),
                    vx=float(getattr(target, "vx", 0.0)), vy=float(getattr(target, "vy", 0.0)),
                    ship_type=getattr(target, "ship_type", DEFAULT_SHIP_CLASS),
                    fleet_id=getattr(attacker, "fleet_id", ""),
                    commander_name=getattr(attacker, "commander_name", ""),
                    player_attitude=getattr(attacker, "player_attitude", "hostile"),
                    faction=getattr(attacker, "faction", ""),
                    crew=crew, crew_morale=morale, crew_loyalty=loyalty,
                    cannon_type=getattr(target, "cannon_type", "Standard Culverins"),
                    quality=normalise_ship_quality(getattr(target, "quality", None)),
                )
                prize.gun_count = max(1, int(getattr(target, "gun_count", 3)))
                self.pirates.append(prize)
            else:
                destination = getattr(attacker, "destination", "")
                if destination not in self.ports_by_name:
                    nearest = min(self.ports, key=lambda port: math.hypot(port.x - target.x, port.y - target.y)) if self.ports else None
                    destination = nearest.name if nearest else ""
                role = getattr(attacker, "role", "naval patrol")
                if role not in TRAFFIC_ROLES:
                    role = "naval patrol"
                prize = TrafficShip(
                    name=str(getattr(target, "name", "Captured Prize")), role=role,
                    ship_type=getattr(target, "ship_type", DEFAULT_SHIP_CLASS),
                    x=float(getattr(target, "x", 0.0)), y=float(getattr(target, "y", 0.0)),
                    heading=float(getattr(target, "heading", 0.0)), destination=destination,
                    hull=max(1, int(getattr(target, "hull", 1))),
                    max_hull=max(1, int(getattr(target, "max_hull", 1))),
                    vx=float(getattr(target, "vx", 0.0)), vy=float(getattr(target, "vy", 0.0)),
                    fleet_id=getattr(attacker, "fleet_id", ""),
                    commander_name=getattr(attacker, "commander_name", ""),
                    hostile_to_player=bool(getattr(attacker, "hostile_to_player", False)),
                    faction=getattr(attacker, "faction", ""),
                    player_attitude=getattr(attacker, "player_attitude", "hostile"),
                    crew=crew, crew_morale=morale, crew_loyalty=loyalty,
                    cannon_type=getattr(target, "cannon_type", "Standard Culverins"),
                    quality=normalise_ship_quality(getattr(target, "quality", None)),
                )
                self.traffic_ships.append(prize)
        prize.faction = getattr(attacker, "faction", getattr(prize, "faction", ""))
        prize.player_attitude = getattr(attacker, "player_attitude", "hostile")
        prize.fleet_id = getattr(attacker, "fleet_id", "")
        prize.commander_name = getattr(attacker, "commander_name", "")
        prize.retreating = False
        prize.npc_boarding_target_name = ""
        prize.npc_rescue_target_name = ""
        attacker.npc_boarding_target_name = ""
        target.npc_boarding_target_name = ""
        target.npc_rescue_target_name = ""
        target.npc_boarding_timer = 0.0
        self.dispatch_mission_trigger("boarding_captured", {
            "name": getattr(prize, "name", getattr(target, "name", "Unknown vessel")),
            "ship_class": getattr(prize, "ship_type", getattr(target, "ship_type", "")),
            "faction": getattr(prize, "faction", ""),
            "attacker": getattr(attacker, "name", "Unknown vessel"),
            "attacker_faction": getattr(attacker, "faction", ""),
            "by_player": False,
        })
        self.add_journal(f"{attacker.name} defeated the crew of {target.name} and captured the disabled vessel.")
        self.toast_message(f"{attacker.name} has captured {target.name} after defeating its crew.", 5.0)
        if hasattr(self, "rebuild_npc_target_lookup"):
            self.rebuild_npc_target_lookup(force=True)
        if hasattr(self, "rebuild_npc_fleet_index"):
            self.rebuild_npc_fleet_index(force=True)
        if hasattr(self, "rebuild_npc_spatial_index"):
            self.rebuild_npc_spatial_index()

    def update_npc_boarding_and_rescue_actions(self, dt):
        self._last_npc_boarding_notice = max(0.0, float(getattr(self, "_last_npc_boarding_notice", 0.0)) - max(0.0, float(dt)))
        actors = [ship for ship in getattr(self, "pirates", ()) if not ship.dead and ship.hull > 0]
        actors.extend(ship for ship in getattr(self, "traffic_ships", ()) if ship.hull > 0)
        actors.extend(ship for ship in getattr(self, "fleet", ()) if ship.hull > 0 and not getattr(ship, "parked_port", ""))
        for actor in actors:
            target = self._npc_boarding_target_for(actor)
            if target is not None:
                tx, ty = self._npc_approach_target_position(target)
                distance = math.hypot(tx - actor.x, ty - actor.y)
                target_vx = self.ship_vx if target is self else float(getattr(target, "vx", 0.0))
                target_vy = self.ship_vy if target is self else float(getattr(target, "vy", 0.0))
                relative_speed = math.hypot(actor.vx - target_vx, actor.vy - target_vy)
                if distance <= self._npc_dock_distance(actor, target) and relative_speed <= 58.0:
                    actor.x = tx + math.cos(math.radians((getattr(target, "heading", self.ship_heading) + 90.0))) * 66.0
                    actor.y = ty + math.sin(math.radians((getattr(target, "heading", self.ship_heading) + 90.0))) * 66.0
                    actor.vx, actor.vy = target_vx, target_vy
                    actor.heading = float(getattr(target, "heading", self.ship_heading)) % 360.0
                    actor.npc_boarding_timer = max(0.0, float(getattr(actor, "npc_boarding_timer", 0.0)) - dt)
                    if actor.npc_boarding_timer <= 0.0:
                        self._npc_boarding_round(actor, target)
                        actor.npc_boarding_timer = max(0.8, float(self.boarding_settings().get("npc_boarding_round_seconds", 3.4)))
                continue
            rescue = self._npc_rescue_target_for(actor)
            if rescue is None:
                continue
            tx, ty = self._npc_approach_target_position(rescue)
            distance = math.hypot(tx - actor.x, ty - actor.y)
            target_vx = self.ship_vx if rescue is self else float(getattr(rescue, "vx", 0.0))
            target_vy = self.ship_vy if rescue is self else float(getattr(rescue, "vy", 0.0))
            relative_speed = math.hypot(actor.vx - target_vx, actor.vy - target_vy)
            if distance <= self._npc_dock_distance(actor, rescue) and relative_speed <= 58.0:
                if rescue is self:
                    restored = max(1, int(math.ceil(self.player_max_hull * float(self.boarding_settings().get("npc_rescue_hull_fraction", 0.20)))))
                    self.player_hull = min(self.player_max_hull, max(self.player_hull, restored))
                    self.player_disabled = False
                    self.player_disabled_heading = None
                else:
                    restored = max(1, int(math.ceil(float(getattr(rescue, "max_hull", 1)) * float(self.boarding_settings().get("npc_rescue_hull_fraction", 0.20)))))
                    rescue.hull = min(rescue.max_hull, max(rescue.hull, restored))
                    rescue.disabled = False
                    rescue.disabled_heading = None
                actor.npc_rescue_target_name = ""
                if math.hypot(actor.x - self.ship_x, actor.y - self.ship_y) < 1900.0:
                    self.toast_message(f"{actor.name} has come alongside {getattr(rescue, 'name', self.player_ship_name)} and restored her manoeuvrability.", 4.6)

    def replenish_npc_ship_at_port(self, vessel):
        ship_type = getattr(vessel, "ship_type", DEFAULT_SHIP_CLASS)
        minimum = ship_crew_limits(ship_type)[0]
        crew = max(0, int(getattr(vessel, "crew", 0)))
        if crew < minimum:
            vessel.crew = minimum
            return minimum - crew
        return 0

    def replenish_undercrewed_ships_at_port(self, port_name):
        replenished = []
        flagship_minimum = ship_crew_limits(self.current_ship)[0]
        if self.player_crew < flagship_minimum:
            missing = flagship_minimum - int(self.player_crew)
            self.player_crew = flagship_minimum
            replenished.append(f"{missing} hands aboard {self.player_ship_name}")
        for _, escort in self.personal_fleet_entries():
            if getattr(escort, "hull", 0) <= 0 or getattr(escort, "sinking", False):
                continue
            parked_port = str(getattr(escort, "parked_port", "") or "")
            if parked_port and parked_port != port_name:
                continue
            minimum = ship_crew_limits(escort.ship_type)[0]
            crew = max(0, int(getattr(escort, "crew", 0)))
            if crew < minimum:
                missing = minimum - crew
                escort.crew = minimum
                replenished.append(f"{missing} hands aboard {escort.name}")
        if replenished:
            self.add_journal(f"At {port_name}, crews were replenished to minimum complement: " + "; ".join(replenished) + ".")
            total = sum(int(item.split()[0]) for item in replenished)
            self.toast_message(f"Crews replenished in port: {total} hands mustered to minimum complements.", 4.6)
        return replenished

    def handle_boarding_key(self, key):
        target = getattr(self, "boarding_target", None)
        if key in (pygame.K_ESCAPE, pygame.K_q):
            if self.boarding_mode in {"battle", "report"}:
                self.close_boarding_screen(retreat=True)
            else:
                self.close_boarding_screen(retreat=False)
            return
        if self.boarding_mode == "choice":
            if key in (pygame.K_1, pygame.K_l, pygame.K_RETURN, pygame.K_SPACE) and self.boarding_captured:
                self.boarding_mode = "loot"
                self.boarding_selected_loot = 0
                self.boarding_message = "Recover any stores that remain aboard the captured vessel."
            elif key in (pygame.K_1, pygame.K_l):
                self.boarding_mode = "loot"
                self.boarding_selected_loot = 0
                self.boarding_message = "Select a store or fitting to recover. Hold space or press Enter to take one; Shift+Enter takes as much as will fit."
            elif key in (pygame.K_2, pygame.K_a, pygame.K_RETURN, pygame.K_SPACE):
                if target is not None and self.is_boardable_hostile_ship(target):
                    self.start_boarding_attack()
                else:
                    self.close_boarding_screen()
            elif key in (pygame.K_3,):
                self.close_boarding_screen(retreat=True)
            return
        if self.boarding_mode == "loot":
            valid = self.boarding_available_loot_entries(target)
            if key in (pygame.K_BACKSPACE, pygame.K_TAB):
                if self.boarding_captured:
                    self.close_boarding_screen()
                else:
                    self.boarding_return_to_choice("You return to the boarding decision.")
            elif key in (pygame.K_UP, pygame.K_w):
                self.boarding_selected_loot = max(0, self.boarding_selected_loot - 1)
            elif key in (pygame.K_DOWN, pygame.K_s):
                self.boarding_selected_loot = min(max(0, len(valid) - 1), self.boarding_selected_loot + 1)
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.take_boarding_loot(take_all=bool(pygame.key.get_mods() & pygame.KMOD_SHIFT))
            elif key == pygame.K_RIGHT:
                self.take_boarding_loot(take_all=True)
            elif key == pygame.K_ESCAPE:
                self.close_boarding_screen()
            return
        if self.boarding_mode in {"battle", "report"}:
            if key in (pygame.K_SPACE, pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_c, pygame.K_a):
                pending = bool(getattr(self, "boarding_enemy_counter_pending", False))
                self.boarding_enemy_counter_pending = False
                self._boarding_battle_round("attack", enemy_initiative=pending)
            elif key in (pygame.K_d,):
                pending = bool(getattr(self, "boarding_enemy_counter_pending", False))
                self.boarding_enemy_counter_pending = False
                self._boarding_battle_round("defend", enemy_initiative=pending)
            elif key in (pygame.K_BACKSPACE, pygame.K_r):
                self.close_boarding_screen(retreat=True)
            return
        if self.boarding_mode == "capture":
            if key in (pygame.K_LEFT, pygame.K_a, pygame.K_MINUS):
                self.boarding_crew_assignment = max(0, self.boarding_crew_assignment - (5 if pygame.key.get_mods() & pygame.KMOD_SHIFT else 1))
            elif key in (pygame.K_RIGHT, pygame.K_d, pygame.K_EQUALS, pygame.K_PLUS):
                self.boarding_crew_assignment = min(self._boarding_available_crew(), ship_crew_limits(target.ship_type)[1], self.boarding_crew_assignment + (5 if pygame.key.get_mods() & pygame.KMOD_SHIFT else 1))
            elif key == pygame.K_HOME:
                self.boarding_crew_assignment = 0
            elif key == pygame.K_END:
                self.boarding_crew_assignment = min(self._boarding_available_crew(), ship_crew_limits(target.ship_type)[1])
            elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.commission_captured_ship()
            return

    def _boarding_button(self, name, label, rect, active=True):
        self.boarding_button_rects[name] = rect
        fill = (132, 83, 48) if active else (155, 145, 126)
        pygame.draw.rect(self.screen, fill, rect, border_radius=5)
        pygame.draw.rect(self.screen, (91, 56, 34), rect, 2, border_radius=5)
        colour = (255, 236, 198) if active else (220, 211, 190)
        surface = fit_text_surface(self.small_font, label, colour, rect.width - 12, rect.height - 8)
        self.screen.blit(surface, surface.get_rect(center=rect.center))

    def draw_boarding_screen(self):
        width, height = self.screen.get_size()
        veil = pygame.Surface((width, height), pygame.SRCALPHA)
        veil.fill((8, 14, 16, 190))
        self.screen.blit(veil, (0, 0))
        box_width = min(1040, width - 34)
        box_height = min(690, height - 34)
        box = pygame.Rect((width - box_width) // 2, (height - box_height) // 2, box_width, box_height)
        pygame.draw.rect(self.screen, (37, 23, 16), box.inflate(12, 12), border_radius=9)
        pygame.draw.rect(self.screen, (226, 208, 168), box, border_radius=7)
        pygame.draw.rect(self.screen, (145, 104, 66), box, 3, border_radius=7)
        pygame.draw.rect(self.screen, (241, 226, 192), box.inflate(-12, -12), 1, border_radius=5)
        self.boarding_button_rects = {}
        self.boarding_loot_row_rects = []
        target = self.boarding_target
        title = "THE PRIZE IS TAKEN" if self.boarding_captured else "BOARDING ACTION"
        heading = fit_text_surface(self.big_font, title, (74, 43, 27), box.width - 50, 48)
        self.screen.blit(heading, heading.get_rect(midtop=(box.centerx, box.y + 17)))
        target_line = f"{getattr(target, 'name', 'Unknown vessel')}  ·  {getattr(target, 'ship_type', 'Unknown class')}  ·  Hull {getattr(target, 'hull', 0)}/{getattr(target, 'max_hull', 0)}"
        target_surface = fit_text_surface(self.small_font, target_line, (91, 64, 40), box.width - 54, 28)
        self.screen.blit(target_surface, target_surface.get_rect(midtop=(box.centerx, box.y + 69)))
        divider_y = box.y + 106
        pygame.draw.line(self.screen, (166, 126, 78), (box.x + 28, divider_y), (box.right - 28, divider_y), 2)
        self.boarding_message = str(self.boarding_message or "")
        message = fit_text_surface(self.small_font, self.boarding_message, (80, 62, 43), box.width - 60, 44)
        self.screen.blit(message, message.get_rect(midtop=(box.centerx, divider_y + 10)))
        body_top = divider_y + 62
        footer_y = box.bottom - 78
        if self.boarding_mode == "choice":
            if self.boarding_captured:
                labels = [("loot", "Recover Remaining Loot"), ("finish", "Finish")]
            else:
                labels = [("loot", "Loot the Ship"), ("attack", "Attack the Crew"), ("leave", "Leave")]
            button_width = min(260, (box.width - 72) // max(1, len(labels)))
            total_width = button_width * len(labels) + 14 * (len(labels) - 1)
            x = box.centerx - total_width // 2
            for name, label in labels:
                self._boarding_button(name, label, pygame.Rect(x, body_top + 92, button_width, 54))
                x += button_width + 14
            description = "Take the stores that will fit aboard your ship, or send your crew across to fight." if not self.boarding_captured else "The vessel is under your command. Recover any remaining stores before returning to sea."
            desc = fit_text_surface(self.font, description, (88, 65, 42), box.width - 90, 78)
            self.screen.blit(desc, desc.get_rect(center=(box.centerx, body_top + 42)))
            footer = "1 / L: loot     2 / A / Enter: attack     Esc: leave" if not self.boarding_captured else "Enter: recover stores     Esc: finish"
        elif self.boarding_mode == "loot":
            items = self.boarding_available_loot_entries(target)
            heading_row = pygame.Rect(box.x + 35, body_top, box.width - 70, 34)
            pygame.draw.rect(self.screen, (195, 172, 132), heading_row, border_radius=3)
            columns = (heading_row.x + 14, heading_row.x + int(heading_row.width * 0.55), heading_row.right - 155)
            for text, x in zip(("STORE / FITTING", "TYPE", "AVAILABLE"), columns):
                surface = fit_text_surface(self.tiny_font, text, (75, 49, 30), 145, 24)
                self.screen.blit(surface, (x, heading_row.y + 6))
            list_top = heading_row.bottom + 7
            row_height = 39
            visible_rows = max(1, (footer_y - list_top - 14) // row_height)
            self.boarding_loot_scroll = max(0, min(self.boarding_loot_scroll, max(0, len(items) - visible_rows)))
            self.boarding_selected_loot = max(0, min(self.boarding_selected_loot, max(0, len(items) - 1)))
            clip = pygame.Rect(box.x + 32, list_top, box.width - 64, visible_rows * row_height)
            previous_clip = self.screen.get_clip()
            self.screen.set_clip(clip)
            for row_index, (index, item) in enumerate(items[self.boarding_loot_scroll:self.boarding_loot_scroll + visible_rows]):
                row = pygame.Rect(clip.x, list_top + row_index * row_height, clip.width, row_height - 3)
                row_ordinal = self.boarding_loot_scroll + row_index
                selected = row_ordinal == self.boarding_selected_loot
                pygame.draw.rect(self.screen, (218, 196, 157) if selected else (235, 220, 188), row, border_radius=3)
                if selected:
                    pygame.draw.rect(self.screen, (153, 104, 61), row, 2, border_radius=3)
                name = fit_text_surface(self.small_font, f"{item.get('name', 'Unknown')}", (74, 49, 31), int(row.width * 0.52), row.height - 6)
                kind = fit_text_surface(self.tiny_font, "Commodity" if item.get("kind") == "commodity" else str(item.get("category", "Fitting")).replace("_", " ").title(), (99, 72, 47), 155, row.height - 6)
                count = fit_text_surface(self.small_font, f"× {int(item.get('quantity', 0))}", (74, 49, 31), 100, row.height - 6)
                self.screen.blit(name, (row.x + 10, row.y + 4))
                self.screen.blit(kind, (row.x + int(row.width * 0.55), row.y + 6))
                self.screen.blit(count, (row.right - 105, row.y + 4))
                self.boarding_loot_row_rects.append((row.copy(), row_ordinal))
            self.screen.set_clip(previous_clip)
            button_y = footer_y - 54
            self._boarding_button("take_one", "Take One", pygame.Rect(box.x + 38, button_y, 160, 44), bool(items))
            self._boarding_button("take_all", "Take All That Fits", pygame.Rect(box.x + 210, button_y, 205, 44), bool(items))
            self._boarding_button("loot_done", "Done", pygame.Rect(box.right - 198, button_y, 160, 44))
            capacity_text = f"Hold space: {self.cargo_load():.1f} / {self.cargo_capacity():.1f}  ·  Free: {self.cargo_free_space():.1f}"
            capacity = fit_text_surface(self.small_font, capacity_text, (89, 64, 42), box.width - 66, 24)
            self.screen.blit(capacity, capacity.get_rect(midbottom=(box.centerx, footer_y - 60)))
            footer = "Up / Down: select     Enter: take one     Right / Shift+Enter: take all that fits     Backspace: return"
        elif self.boarding_mode in {"battle", "report"}:
            report = getattr(self, "boarding_round_report", {}) or {}
            player_line = f"YOUR CREW REMAINING: {self.player_crew}     ENEMY CREW REMAINING: {getattr(target, 'crew', 0)}"
            line = fit_text_surface(self.title_font, player_line, (81, 49, 29), box.width - 90, 34)
            self.screen.blit(line, line.get_rect(center=(box.centerx, body_top + 48)))
            if report:
                casualties = fit_text_surface(
                    self.font,
                    f"{report.get('action', 'ATTACK').upper()}: {report.get('player_losses', 0)} of your crew lost · {report.get('enemy_losses', 0)} enemy crew lost",
                    (111, 53, 34), box.width - 90, 32,
                )
                self.screen.blit(casualties, casualties.get_rect(center=(box.centerx, body_top + 94)))
                survivors = fit_text_surface(
                    self.small_font,
                    f"Your crew: {report.get('player_remaining', self.player_crew)} remaining · {target.name}: {report.get('enemy_remaining', getattr(target, 'crew', 0))} remaining",
                    (81, 58, 38), box.width - 90, 28,
                )
                self.screen.blit(survivors, survivors.get_rect(center=(box.centerx, body_top + 132)))
            y = body_top + 190
            for entry in self.boarding_battle_log[-5:]:
                text = fit_text_surface(self.small_font, entry, (91, 65, 43), box.width - 110, 26)
                self.screen.blit(text, text.get_rect(center=(box.centerx, y)))
                y += 32
            self._boarding_button("continue_attack", "Continue Attack", pygame.Rect(box.centerx - 390, footer_y - 54, 230, 48))
            self._boarding_button("defend", "Defend", pygame.Rect(box.centerx - 125, footer_y - 54, 150, 48))
            self._boarding_button("retreat", "Pull Back and Cut Losses", pygame.Rect(box.centerx + 55, footer_y - 54, 270, 48))
            footer = "A / Enter: attack     D: defend     R / Esc: retreat"
        elif self.boarding_mode == "capture":
            available = self._boarding_available_crew()
            minimum, maximum = ship_crew_limits(target.ship_type)
            assigned = max(0, min(maximum, available, int(self.boarding_crew_assignment)))
            self.boarding_crew_assignment = assigned
            preview = self._boarding_crew_transfer_plan(assigned)
            shortage_names = [f"{source['name']} ({source['after']}/{source['minimum']})" for source in preview
                              if source["after"] < source["minimum"]]
            line = fit_text_surface(self.title_font, f"CREW TO ASSIGN: {assigned}", (81, 49, 29), box.width - 90, 38)
            self.screen.blit(line, line.get_rect(center=(box.centerx, body_top + 57)))
            detail_lines = [
                f"Minimum complement: {minimum}     Maximum complement: {maximum}",
                f"Crew available to transfer from the flagship and active escorts: {available}",
                "Surplus hands are used first; further transfers come from the flagship, then active escorts.",
                ("Below minimum after transfer: " + ", ".join(shortage_names)) if shortage_names else "No other ship will fall below minimum with this allocation.",
            ]
            y = body_top + 112
            for entry in detail_lines:
                text = fit_text_surface(self.small_font, entry, (91, 65, 43), box.width - 90, 28)
                self.screen.blit(text, text.get_rect(center=(box.centerx, y)))
                y += 43
            controls_y = footer_y - 54
            self._boarding_button("crew_minus", "− 1", pygame.Rect(box.centerx - 265, controls_y, 90, 44))
            self._boarding_button("crew_plus", "+ 1", pygame.Rect(box.centerx - 165, controls_y, 90, 44), self.boarding_crew_assignment < min(available, maximum))
            self._boarding_button("crew_min", "Minimum", pygame.Rect(box.centerx - 65, controls_y, 120, 44))
            self._boarding_button("crew_max", "Use All", pygame.Rect(box.centerx + 65, controls_y, 120, 44), self.boarding_crew_assignment < min(available, maximum))
            self._boarding_button("commission", "Commission Ship", pygame.Rect(box.right - 240, controls_y, 200, 44))
            footer = "Left / Right: change by one     Shift+Left / Right: change by five     Home: none     End: use all"
        footer_surface = fit_text_surface(self.tiny_font, footer, (100, 76, 51), box.width - 50, 24)
        self.screen.blit(footer_surface, footer_surface.get_rect(midbottom=(box.centerx, box.bottom - 14)))

    def handle_boarding_click(self, position):
        for rect, index in getattr(self, "boarding_loot_row_rects", []):
            if rect.collidepoint(position):
                visible_items = self.boarding_available_loot_entries()
                self.boarding_selected_loot = min(index, max(0, len(visible_items) - 1))
                return
        for name, rect in getattr(self, "boarding_button_rects", {}).items():
            if not rect.collidepoint(position):
                continue
            if name == "loot":
                if self.boarding_captured:
                    self.boarding_mode = "loot"
                    self.boarding_selected_loot = 0
                    self.boarding_loot_scroll = 0
                else:
                    self.boarding_mode = "loot"
                    self.boarding_selected_loot = 0
                    self.boarding_loot_scroll = 0
                    self.boarding_message = "Select the stores and fittings you want to recover."
            elif name == "attack":
                self.start_boarding_attack()
            elif name in {"leave", "finish", "loot_done"}:
                if name == "loot_done" and not self.boarding_captured:
                    self.boarding_return_to_choice("You return to the boarding decision.")
                else:
                    self.close_boarding_screen(retreat=False)
            elif name == "take_one":
                self.take_boarding_loot(False)
            elif name == "take_all":
                self.take_boarding_loot(True)
            elif name in {"retreat", "pull_back"}:
                self.close_boarding_screen(retreat=True)
            elif name == "continue_attack":
                pending = bool(getattr(self, "boarding_enemy_counter_pending", False))
                self.boarding_enemy_counter_pending = False
                self._boarding_battle_round("attack", enemy_initiative=pending)
            elif name == "defend":
                pending = bool(getattr(self, "boarding_enemy_counter_pending", False))
                self.boarding_enemy_counter_pending = False
                self._boarding_battle_round("defend", enemy_initiative=pending)
            elif name == "crew_minus":
                self.boarding_crew_assignment = max(0, self.boarding_crew_assignment - 1)
            elif name == "crew_plus":
                self.boarding_crew_assignment = min(self._boarding_available_crew(), ship_crew_limits(self.boarding_target.ship_type)[1], self.boarding_crew_assignment + 1)
            elif name == "crew_min":
                minimum, _ = ship_crew_limits(self.boarding_target.ship_type)
                self.boarding_crew_assignment = min(minimum, self._boarding_available_crew())
            elif name == "crew_max":
                self.boarding_crew_assignment = min(self._boarding_available_crew(), ship_crew_limits(self.boarding_target.ship_type)[1])
            elif name == "commission":
                self.commission_captured_ship()
            return

    def handle_boarding_wheel(self, amount):
        if self.boarding_mode != "loot":
            return
        items = self.boarding_available_loot_entries()
        visible_rows = max(1, len(self.boarding_loot_row_rects))
        self.boarding_loot_scroll = max(0, min(max(0, len(items) - visible_rows), self.boarding_loot_scroll - int(amount)))
