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
        self.toast_message(f"{captured.name} has struck her colours. She sails with you now.", 5.0)
        return True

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

    def draw_boarding_buttons(self, y, buttons):
        """A centred row of (name, label, width, enabled) buttons."""
        x = self.screen.get_width() // 2 - (sum(width for _, _, width, _ in buttons) + 12 * (len(buttons) - 1)) // 2
        for name, label, width, enabled in buttons:
            rect = pygame.Rect(x, y, width, 46)
            self.boarding_button_rects[name] = rect
            self.ui.draw_button(self.screen, rect, label, self.small_font, enabled=enabled)
            x += width + 12

    def draw_boarding_screen(self):
        self.boarding_button_rects = {}
        self.boarding_loot_row_rects = []
        target = self.boarding_target
        title = "The Prize Is Taken" if self.boarding_captured else "Alongside"
        subtitle = f"{target.name}, {target.ship_type.lower()}, hull {target.hull:.0f} of {target.max_hull:.0f}"
        sheet, area = self.ui.draw_page(self.screen, (1000, 680), title, self.title_font, subtitle, self.italic_font)
        bottom = self.draw_paragraphs(area, [str(self.boarding_message or "")], self.dialogue_font, self.ui.INK)
        body = pygame.Rect(area.x, bottom + 8, area.width, area.bottom - bottom - 8)
        footer = {
            "choice": self.draw_boarding_choice, "loot": self.draw_boarding_loot,
            "battle": self.draw_boarding_battle, "report": self.draw_boarding_battle,
        }[self.boarding_mode](body)
        self.ui.draw_footer(self.screen, sheet, footer, self.tiny_font)

    def draw_boarding_choice(self, body):
        if self.boarding_captured:
            text = "She is yours. There may still be something worth carrying off before you put to sea."
            buttons = [("loot", "Search her", 200, True), ("finish", "Put to sea", 200, True)]
            footer = "Enter searches her  ·  Esc puts to sea"
        else:
            text = "You can take what will fit in your hold and be gone, or send your people over the rail for the whole ship."
            buttons = [("loot", "Take her cargo", 220, True), ("attack", "Board her", 220, True), ("leave", "Leave her be", 220, True)]
            footer = "1 takes her cargo  ·  2 boards her  ·  Esc leaves her be"
        self.draw_paragraphs(body.move(0, 30), [text], self.dialogue_italic_font, self.ui.INK_FADED)
        self.draw_boarding_buttons(body.y + 150, buttons)
        return footer

    def draw_boarding_loot(self, body):
        items = self.boarding_available_loot_entries(self.boarding_target)
        shelf = pygame.Rect(body.x, body.y, body.width, body.height - 96)
        self.ui.draw_well(self.screen, shelf)
        visible = max(1, (shelf.height - 12) // 38)
        self.boarding_selected_loot = max(0, min(self.boarding_selected_loot, len(items) - 1))
        self.boarding_loot_scroll = max(0, min(self.boarding_loot_scroll, len(items) - visible))
        for index, (_, item) in enumerate(items[self.boarding_loot_scroll:self.boarding_loot_scroll + visible], self.boarding_loot_scroll):
            row = pygame.Rect(shelf.x + 6, shelf.y + 6 + (index - self.boarding_loot_scroll) * 38, shelf.width - 12, 35)
            self.ui.draw_row(self.screen, row, selected=index == self.boarding_selected_loot, alternate=index % 2 == 0)
            kind = "cargo" if item.get("kind") == "commodity" else str(item.get("category", "fitting")).replace("_", " ")
            self.ui.draw_line(self.screen, item.get("name", "Something"), self.small_font, self.ui.INK, (row.x + 12, row.centery), row.width * 0.5, "midleft")
            self.ui.draw_line(self.screen, kind, self.tiny_font, self.ui.INK_FADED, (row.x + row.width * 0.58, row.centery), 180, "midleft")
            self.ui.draw_line(self.screen, f"{int(item.get('quantity', 0))}", self.small_font, self.ui.INK, (row.right - 14, row.centery), 90, "midright")
            self.boarding_loot_row_rects.append((row, index))
        self.ui.draw_line(self.screen, f"Your hold has room for {self.cargo_free_space():.0f} more", self.tiny_font, self.ui.INK_FADED, (body.centerx, shelf.bottom + 8), body.width, "midtop")
        self.draw_boarding_buttons(body.bottom - 54, [("take_one", "Take one", 170, bool(items)), ("take_all", "Take all that fits", 220, bool(items)), ("loot_done", "Done", 150, True)])
        return "Up and Down choose  ·  Enter takes one  ·  Right takes all that fits  ·  Backspace goes back"

    def draw_boarding_battle(self, body):
        ui, target = self.ui, self.boarding_target
        half = body.width // 2
        for name, crew, x, colour in ((self.player_ship_name, self.player_crew, body.x, ui.INK), (target.name, int(target.crew or 0), body.x + half, ui.RUBRIC)):
            well = pygame.Rect(x + 6, body.y + 4, half - 12, 92)
            ui.draw_well(self.screen, well)
            ui.draw_line(self.screen, name, self.label_font, colour, (well.centerx, well.y + 8), well.width - 20, "midtop")
            ui.draw_line(self.screen, f"{crew} standing", self.font, ui.INK, (well.centerx, well.y + 42), well.width - 20, "midtop")
        report = self.boarding_round_report or {}
        lines = [f"That cost you {report.get('player_losses', 0)}, and them {report.get('enemy_losses', 0)}."] if report else []
        self.draw_paragraphs(pygame.Rect(body.x, body.y + 114, body.width, 10), lines + self.boarding_battle_log[-4:], self.small_font, ui.INK_FADED)
        self.draw_boarding_buttons(body.bottom - 54, [("continue_attack", "Press on", 180, True), ("defend", "Hold the rail", 180, True), ("retreat", "Cut loose", 180, True)])
        return "A presses on  ·  D holds the rail  ·  Esc cuts loose"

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
                self.boarding_mode = "loot"
                self.boarding_selected_loot = 0
                self.boarding_loot_scroll = 0
                if not self.boarding_captured:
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
            return

    def handle_boarding_wheel(self, amount):
        if self.boarding_mode != "loot":
            return
        items = self.boarding_available_loot_entries()
        visible_rows = max(1, len(self.boarding_loot_row_rects))
        self.boarding_loot_scroll = max(0, min(max(0, len(items) - visible_rows), self.boarding_loot_scroll - int(amount)))
