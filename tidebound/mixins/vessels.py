from ..common import *
from ..voyage_calendar import SIMULATION_SECONDS_PER_GAME_DAY
from ..ship_rendering import ship_hull_world_polygon


PLAYER_PROJECTILE_OWNERS = frozenset({"player", "fleet"})
PIRATE_TARGET_PROJECTILE_OWNERS = frozenset({"player", "fleet", "mission_support", "port", "npc_navy", "npc_merchant", "event_friendly"})
TRAFFIC_TARGET_PROJECTILE_OWNERS = frozenset({"player", "fleet", "npc_pirate", "event_pirate", "event_friendly"})
ENEMY_PROJECTILE_OWNERS = frozenset({"npc_pirate", "event_pirate", "npc_traffic_hostile", "npc_navy", "npc_merchant", "hostile_port"})
NPC_PIRATE_PROJECTILE_OWNERS = frozenset({"npc_pirate", "event_pirate", "event_friendly"})


BOAT_TURNS_ON_THE_SPOT = 26.0
MOST_PIRATES = 24
MOST_PIRATES_NEARBY = 10
PIRATE_FORGOTTEN_AT = 5000.0


class VesselsMixin:
    DISABLED_HULL_THRESHOLD = 0.15
    CRIPPLED_GRACE = 1.5
    JURY_RIG_SECONDS = 75.0

    def vessel_hull_polygon(self, vessel):
        if vessel is self:
            ship_type = self.current_ship
            x, y, heading = self.ship_x, self.ship_y, self.ship_heading
            customisation = self.ship_customisation
        else:
            ship_type = getattr(vessel, "ship_type", DEFAULT_SHIP_CLASS)
            x, y, heading = vessel.x, vessel.y, vessel.heading
            customisation = getattr(vessel, "customisation", None) if any(member is vessel for member in self.fleet) else None
        return ship_hull_world_polygon(
            ship_type, x, y, heading, customisation, WORLD_SHIP_RENDER_SCALE,
        )

    def projectile_intersects_vessel_hull(self, start, end, vessel, projectile_radius=4.5):
        polygon = self.vessel_hull_polygon(vessel)
        return segment_intersects_polygon_with_radius(start, end, polygon, projectile_radius)

    def crippled_hull(self, maximum):
        """The hull at which a ship stops answering her helm: the last sixth of it, or the last point in a small one."""
        return max(maximum * self.DISABLED_HULL_THRESHOLD, min(1.0, maximum * 0.5))

    def hull_after_shot(self, hull, maximum, damage):
        """(hull left, whether this shot crippled her). No single broadside takes a ship from fighting to sunk."""
        limit = self.crippled_hull(maximum)
        if hull > limit >= hull - damage:
            return limit, True
        return max(0.0, hull - damage), False

    def land_shot(self, vessel, ball, scale=1.0):
        """Everything a ball does to the ship it strikes, short of sending her down."""
        damage = max(0.25, float(ball.damage)) * scale
        if vessel.crippled_grace <= 0.0:
            vessel.hull, crippled = self.hull_after_shot(vessel.hull, vessel.max_hull, damage)
            if crippled:
                vessel.crippled_grace = self.CRIPPLED_GRACE
            self.record_crew_casualties(vessel, damage)
        self.update_ship_disabled_state(vessel, by_player=ball.owner in PLAYER_PROJECTILE_OWNERS)
        vessel.hit_flash = 0.34
        self.record_ship_damage_mark(vessel, ball.x, ball.y)
        self.spawn_cannon_impact(ball.x, ball.y, "ship")

    def ship_is_disabled(self, vessel):
        if vessel is self:
            disabled = bool(getattr(self, "player_disabled", False) or self.player_hull <= self.crippled_hull(self.player_max_hull))
            if disabled and self.player_hull > 0:
                if getattr(self, "player_disabled_heading", None) is None:
                    self.player_disabled_heading = float(self.ship_heading)
                self.player_disabled = True
                self.ship_heading = float(self.player_disabled_heading) % 360.0
                self.ship_vx = self.ship_vy = 0.0
                self.oars_deployed = False
                self.sail_setting = 0.0
                self.cannon_held[-1] = self.cannon_held[1] = False
                if self.autopilot_active():
                    self.cancel_port_autopilot(show_message=False, restore_oars=False)
            return disabled
        if getattr(vessel, "hull", 0) <= 0:
            return False
        disabled = bool(vessel.disabled or vessel.hull <= self.crippled_hull(vessel.max_hull))
        if disabled:
            if getattr(vessel, "disabled_heading", None) is None:
                vessel.disabled_heading = float(vessel.heading)
            vessel.disabled = True
            vessel.heading = float(vessel.disabled_heading) % 360.0
            vessel.vx = vessel.vy = 0.0
            vessel.npc_oars_deployed = False
        return disabled

    def report_crippled_ship(self, vessel):
        if any(escort is vessel for escort in self.fleet):
            self.toast_message(f"{vessel.name} is crippled and drifting. Another of your ships must come alongside her.", 4.5)
        elif math.hypot(vessel.x - self.ship_x, vessel.y - self.ship_y) > 2200.0:
            return
        elif self.vessel_is_non_hostile_to_player(vessel):
            self.toast_message(f"{vessel.name} is crippled and drifting.", 3.4)
        elif vessel.has("yielding"):
            self.toast_message(f"{vessel.name} has struck her colours. Double-click her to take possession.", 5.5)
        else:
            self.toast_message(f"{vessel.name} is crippled. Double-click her to board, or finish her with your guns.", 5.5)

    def update_ship_disabled_state(self, vessel, by_player=False):
        if vessel is self:
            if 0 < self.player_hull <= self.crippled_hull(self.player_max_hull):
                newly_disabled = not bool(getattr(self, "player_disabled", False))
                if newly_disabled:
                    self.player_disabled_heading = float(self.ship_heading)
                self.player_disabled = True
                self.ship_heading = float(getattr(self, "player_disabled_heading", self.ship_heading)) % 360.0
                self.ship_vx = self.ship_vy = 0.0
                self.oars_deployed = False
                self.sail_setting = 0.0
                if self.autopilot_active():
                    self.cancel_port_autopilot(show_message=False, restore_oars=False)
                if newly_disabled:
                    self.toast_message("Your ship is crippled. She can't steer or fire. A friend alongside could help her, or the crew will, if they're left in peace.", 5.0)
                    self.dispatch_mission_trigger("disabled", {
                        "name": "Player Flagship",
                        "ship_class": self.current_ship,
                        "hull_percent": 100.0 * self.player_hull / max(1.0, self.player_max_hull),
                        "faction": "Player",
                        "flagship": True,
                    })
                self.cannon_held[-1] = self.cannon_held[1] = False
            return bool(getattr(self, "player_disabled", False))
        if 0 < vessel.hull <= self.crippled_hull(vessel.max_hull):
            newly_disabled = not bool(getattr(vessel, "disabled", False))
            if newly_disabled:
                vessel.disabled_heading = float(vessel.heading)
            vessel.disabled = True
            vessel.heading = float(getattr(vessel, "disabled_heading", vessel.heading)) % 360.0
            vessel.vx = vessel.vy = 0.0
            vessel.npc_oars_deployed = False
            if newly_disabled:
                self.report_crippled_ship(vessel)
                self.dispatch_mission_trigger("disabled", {
                    "name": getattr(vessel, "name", "Unknown vessel"),
                    "ship_class": getattr(vessel, "ship_type", ""),
                    "hull_percent": 100.0 * vessel.hull / max(1.0, float(vessel.max_hull)),
                    "faction": getattr(vessel, "faction", ""),
                    "by_player": by_player,
                })
        return bool(getattr(vessel, "disabled", False))

    def work_on_jury_rig(self, dt):
        """Left in peace, a crippled crew will get some sail on her in the end, so that no ship drifts for ever."""
        beset = any(ship.npc_boarding_target_name == "__player__" for ship in (*self.pirates, *self.traffic_ships))
        if beset or not self.ship_is_disabled(self):
            self.jury_rig_progress = 0.0
            return
        self.jury_rig_progress += dt
        if self.jury_rig_progress >= self.JURY_RIG_SECONDS:
            self.jury_rig_progress = 0.0
            self.player_hull = max(self.player_hull, math.ceil(self.crippled_hull(self.player_max_hull) * 1.2))
            self.player_disabled = False
            self.player_disabled_heading = None
            self.dispatch_mission_trigger("repaired", {"name": self.player_ship_name, "flagship": True, "where": "at sea"})
            self.toast_message("The crew have rigged a spar and a spare topsail. She'll steer, after a fashion. Get her to a harbour.", 6.0)

    def cannon_volley_error_radians(self, dispersion):
        return math.radians(self.rng.gauss(0.0, float(dispersion) * 0.40))

    def cannon_shot_error_radians(self, dispersion):
        return math.radians(self.rng.gauss(0.0, float(dispersion) * 0.66)
                            + self.rng.uniform(-0.7, 0.7))

    def cannon_dispersion_degrees(self, attacker, target, profile, quality=None):
        projectile_speed = float(profile["speed"])
        projectile_life = float(profile["life"])
        range_limit = min(1080.0, max(300.0, projectile_speed * projectile_life))
        if target is None:
            distance = range_limit * 0.58
            target_speed = 0.0
        else:
            target_x, target_y = self._battle_target_position(target)
            attacker_x = self.ship_x if attacker is self else float(attacker.x)
            attacker_y = self.ship_y if attacker is self else float(attacker.y)
            distance = math.hypot(target_x - attacker_x, target_y - attacker_y)
            target_vx = self.ship_vx if target is self else float(getattr(target, "vx", 0.0))
            target_vy = self.ship_vy if target is self else float(getattr(target, "vy", 0.0))
            target_speed = math.hypot(target_vx, target_vy)
        attacker_vx = self.ship_vx if attacker is self else float(getattr(attacker, "vx", 0.0))
        attacker_vy = self.ship_vy if attacker is self else float(getattr(attacker, "vy", 0.0))
        attacker_speed = math.hypot(attacker_vx, attacker_vy)
        sea_penalty = float(self.WEATHER_PROFILES.get(getattr(self, "weather_name", "Clear"), {}).get("sea", 0.12)) * 1.7
        range_penalty = clamp(distance / max(1.0, range_limit), 0.0, 1.0) * 3.8
        motion_penalty = clamp((target_speed + attacker_speed * 0.35) / 100.0, 0.0, 1.5) * 1.25
        crew_variation = self.rng.uniform(0.84, 1.16)
        return (3.5 + range_penalty + motion_penalty + sea_penalty) * crew_variation / max(
            0.78, ship_aim_quality(quality)
        ) * float(profile.get("accuracy_multiplier", 1.0))

    def trigger_combat_speed_override(self, seconds=3.0):
        if not getattr(self, "auto_slowdown_under_attack", True):
            self.combat_speed_override_timer = 0.0
            self.simulation_speed = float(getattr(self, "requested_simulation_speed", 1.0))
            return
        self.combat_speed_override_timer = max(float(getattr(self, "combat_speed_override_timer", 0.0)), float(seconds))
        self.simulation_speed = 1.0

    def player_under_attack(self):
        if getattr(self, "player_sinking_active", False) or getattr(self, "player_lost", False):
            return False
        if getattr(self, "player_recent_damage_timer", 0.0) > 0.0:
            return True
        nearby = self.nearby_npc_spatial_entries(self.ship_x, self.ship_y, 1850.0)
        if nearby is None:
            candidates = (
                (group_name, vessel)
                for group_name, collection in (("pirate", getattr(self, "pirates", ())),
                                               ("traffic", getattr(self, "traffic_ships", ())))
                for vessel in collection
            )
        else:
            candidates = nearby
        for group_name, vessel in candidates:
            if group_name == "pirate":
                if vessel.dead or vessel.hull <= 0 or vessel.retreating:
                    continue
                if getattr(vessel, "npc_target_name", "") == "__player__":
                    if math.hypot(vessel.x - self.ship_x, vessel.y - self.ship_y) <= 1850.0:
                        return True
                elif (vessel.objective_target or vessel.player_provoked
                      or getattr(vessel, "player_attitude", "neutral") == "hostile"):
                    if math.hypot(vessel.x - self.ship_x, vessel.y - self.ship_y) <= 1350.0:
                        return True
            else:
                if vessel.hull <= 0 or vessel.retreating:
                    continue
                hostile = bool(getattr(vessel, "hostile_to_player", False)
                               or getattr(vessel, "combat_target_name", "") == "__player__")
                if hostile and math.hypot(vessel.x - self.ship_x, vessel.y - self.ship_y) <= 1450.0:
                    return True
        for ball in getattr(self, "projectiles", []):
            if ball.owner not in ENEMY_PROJECTILE_OWNERS or ball.life <= 0.0:
                continue
            travel = min(float(ball.life), 2.4)
            end_x = ball.x + ball.vx * travel
            end_y = ball.y + ball.vy * travel
            if segment_point_distance_squared(ball.x, ball.y, end_x, end_y, self.ship_x, self.ship_y) <= 190.0 * 190.0:
                return True
        return False

    def spawn_cannon_smoke(self, x, y, direction_x, direction_y, amount=1):
        if not hasattr(self, "cannon_smoke"):
            self.cannon_smoke = []
        for _ in range(max(1, int(amount))):
            life = self.rng.uniform(*CANNON_SMOKE_LIFE_RANGE)
            self.cannon_smoke.append({
                "x": float(x),
                "y": float(y),
                "vx": direction_x * self.rng.uniform(*CANNON_SMOKE_DRIFT_RANGE) + self.rng.uniform(-3.5, 3.5),
                "vy": direction_y * self.rng.uniform(*CANNON_SMOKE_DRIFT_RANGE) + self.rng.uniform(-3.5, 3.5),
                "life": life, "max_life": life,
                "radius": self.rng.uniform(*CANNON_SMOKE_RADIUS_RANGE),
                "growth": self.rng.uniform(*CANNON_SMOKE_GROWTH_RANGE),
            })

    def update_cannon_smoke(self, dt):
        remaining = []
        for puff in getattr(self, "cannon_smoke", []):
            puff["life"] -= dt
            if puff["life"] <= 0.0:
                continue
            puff["x"] += puff["vx"] * dt
            puff["y"] += puff["vy"] * dt
            puff["vx"] *= math.exp(-1.7 * dt)
            puff["vy"] *= math.exp(-1.7 * dt)
            puff["radius"] += puff["growth"] * dt
            remaining.append(puff)
        self.cannon_smoke = remaining[-140:]

    def apply_cannon_recoil(self, vessel, broadside_x, broadside_y, impulse):
        # The flagship stores velocity with ship_ prefixes; NPC hull records
        # use ordinary vx/vy fields.
        if vessel is self:
            self.ship_vx -= broadside_x * impulse
            self.ship_vy -= broadside_y * impulse
        else:
            vessel.vx -= broadside_x * impulse
            vessel.vy -= broadside_y * impulse

    def set_cannon_held(self, side, held):
        if held:
            if self.in_boat():
                self.toast_message("There isn't a gun in the boat. There's a boathook.", 2.6)
                return
            if self.ship_is_disabled(self):
                return
            if self.docked_port or self.conversation or self.page_is_open():
                return
            if not self.cannon_held[side]:
                self.cannon_held[side] = True
                if not self.cannon_first_volley_fired[side]:
                    self.fire_broadside(side)
                else:
                    self.ensure_cannon_battery(side)
                    timers = self.cannon_battery_timers[side]
                    rates = self.cannon_battery_rates[side]
                    for index, timer in enumerate(timers):
                        if timer <= 0.0:
                            timers[index] = rates[index] * self.rng.uniform(0.08, 0.58)
        else:
            self.cannon_held[side] = False

    def ensure_cannon_battery(self, side):
        stats = self.player_ship_stats()
        customisation = normalise_ship_customisation(getattr(self, "ship_customisation", None))
        mount_mode = CANNON_MOUNTS[customisation["cannon_mount"]]["mode"]
        fitted_guns = stats["guns"] + self.upgrades["cannons"]
        if mount_mode in {"chasers", "combined"}:
            fitted_guns = max(0, fitted_guns - (2 if mount_mode == "combined" else 1))
        gun_count = min(max_broadside_guns(self.current_ship), fitted_guns)
        crew_efficiency = self.vessel_crew_efficiency(self, "fire")
        if gun_count > 0 and crew_efficiency < 0.999:
            gun_count = max(1, int(round(gun_count * crew_efficiency)))
        timers = self.cannon_battery_timers[side]
        rates = self.cannon_battery_rates[side]
        sequence = cannon_loadout_sequence(
            self.player_cannon_loadout(), self.current_ship,
            customisation["cannon_type"], self.upgrades["cannons"],
        )
        while len(timers) < gun_count:
            gun_index = len(timers)
            profile = CANNON_TYPES[sequence[min(gun_index, len(sequence) - 1)]]
            base_reload = stats["reload"] * profile["reload"] * max(0.72, 1.0 - self.upgrades["cannons"] * 0.07)
            rate = base_reload * ship_reload_quality(getattr(self, "ship_quality", None)) / max(0.20, crew_efficiency) * self.rng.uniform(0.90, 1.10)
            rates.append(rate)
            timers.append(self.rng.uniform(0.4, 1.2) * rate if self.cannon_first_volley_fired[side] else 0.0)
        if len(timers) > gun_count:
            del timers[gun_count:]
            del rates[gun_count:]
        return gun_count

    def player_cannon_loadout(self):
        selected = normalise_ship_customisation(getattr(self, "ship_customisation", None))
        self.cannon_loadout = normalise_cannon_loadout(
            getattr(self, "cannon_loadout", None), self.current_ship,
            selected["cannon_type"], self.upgrades.get("cannons", 0),
        )
        return self.cannon_loadout


    def fire_single_cannon(self, side, gun_index, gun_count, show_effect=False):
        if self.ship_is_disabled(self) or self.vessel_crew_misfires(self):
            return
        heading = math.radians(self.ship_heading)
        forward = (math.cos(heading), math.sin(heading))
        selected = normalise_ship_customisation(getattr(self, "ship_customisation", None))
        cannon_type = cannon_type_for_gun(
            self.player_cannon_loadout(), self.current_ship, gun_index,
            selected["cannon_type"], self.upgrades.get("cannons", 0),
        )
        cannon_profile = CANNON_TYPES[cannon_type]
        firing_angle = heading + side * math.pi / 2
        firing_direction = (math.cos(firing_angle), math.sin(firing_angle))
        offsets = cannon_deck_offsets(self.current_ship, gun_count, self.ship_customisation)
        offset = offsets[gun_index]
        x = self.ship_x + forward[0] * offset + firing_direction[0] * CANNON_MUZZLE_OFFSET
        y = self.ship_y + forward[1] * offset + firing_direction[1] * CANNON_MUZZLE_OFFSET
        quality = normalise_ship_quality(getattr(self, "ship_quality", None))
        dispersion = self.cannon_dispersion_degrees(self, None, cannon_profile, quality)
        spread = self.cannon_shot_error_radians(dispersion)
        shot_angle = firing_angle + spread + math.radians(self.vessel_crew_fire_error(self))
        wind_drift = self.wind_strength * (self.weather_cannon_factor() - 0.85) * 18.0
        vx = math.cos(shot_angle) * cannon_profile["speed"] + self.ship_vx * 0.18 + math.sin(shot_angle) * wind_drift
        vy = math.sin(shot_angle) * cannon_profile["speed"] + self.ship_vy * 0.18 - math.cos(shot_angle) * wind_drift
        damage = cannon_profile["damage"] * ship_damage_quality(quality) * self.vessel_crew_efficiency(self, "fire")
        self.projectiles.append(Cannonball(x, y, vx, vy, cannon_profile["life"], "player", damage=damage, friendly_target=self.selected_friendly_fire_target()))
        self.apply_cannon_recoil(self, firing_direction[0], firing_direction[1], 12.0 / max(1, gun_count))
        self.spawn_cannon_smoke(x, y, firing_direction[0], firing_direction[1], amount=1)
        self.hear_guns(x, y)
        if show_effect:
            self.toast_message("The broadside fires.", 1.2)

    def fire_chaser_battery(self, end):
        if self.ship_is_disabled(self):
            return
        if self.docked_port or self.player_sinking_active or self.player_lost or self.conversation or self.page_is_open():
            return
        if self.vessel_crew_misfires(self):
            return
        selected = normalise_ship_customisation(getattr(self, "ship_customisation", None))
        mount_profile = CANNON_MOUNTS[selected["cannon_mount"]]
        if mount_profile["mode"] not in {"chasers", "combined"}:
            if hasattr(self, "chaser_held"):
                self.chaser_held[end] = False
            self.toast_message("Bow and stern chasers are not fitted to this vessel.", 2.4)
            return
        if self.chaser_cooldowns.get(end, 0.0) > 0.0:
            return
        stats = self.player_ship_stats()
        sequence = cannon_loadout_sequence(
            self.player_cannon_loadout(), self.current_ship,
            selected["cannon_type"], self.upgrades.get("cannons", 0),
        )
        cannon_type = sequence[-1]
        cannon_profile = CANNON_TYPES[cannon_type]
        angle = math.radians(self.ship_heading + (180.0 if end == "stern" else 0.0))
        direction = (math.cos(angle), math.sin(angle))
        hull_length = SHIP_CLASSES[self.current_ship]["length"] * ship_customisation_effects(self.ship_customisation)["length"] * WORLD_SHIP_RENDER_SCALE
        offset = max(CANNON_MUZZLE_OFFSET + 8.0, hull_length * 0.45)
        x = self.ship_x + direction[0] * offset
        y = self.ship_y + direction[1] * offset
        quality = normalise_ship_quality(getattr(self, "ship_quality", None))
        dispersion = self.cannon_dispersion_degrees(self, None, cannon_profile, quality)
        shot_angle = angle + self.cannon_shot_error_radians(dispersion) + math.radians(self.vessel_crew_fire_error(self))
        shot_direction = (math.cos(shot_angle), math.sin(shot_angle))
        vx = shot_direction[0] * cannon_profile["speed"] + self.ship_vx * 0.18
        vy = shot_direction[1] * cannon_profile["speed"] + self.ship_vy * 0.18
        fire_efficiency = self.vessel_crew_efficiency(self, "fire")
        damage = cannon_profile["damage"] * ship_damage_quality(quality) * fire_efficiency
        self.projectiles.append(Cannonball(x, y, vx, vy, cannon_profile["life"], "player", damage=damage, friendly_target=self.selected_friendly_fire_target()))
        self.apply_cannon_recoil(self, direction[0], direction[1], 8.0)
        self.spawn_cannon_smoke(x, y, direction[0], direction[1], amount=1)
        self.hear_guns(x, y)
        reload_multiplier = float(mount_profile.get("reload_time_multiplier", 1.0))
        self.chaser_cooldowns[end] = max(
            float(mount_profile.get("minimum_reload_time", 0.65)),
            stats["reload"] * cannon_profile["reload"] * ship_reload_quality(getattr(self, "ship_quality", None)) * reload_multiplier / max(0.20, fire_efficiency),
        )
        self.toast_message("The bow chaser fires." if end == "bow" else "The stern chaser fires.", 1.4)

    def fire_broadside(self, side):
        if self.ship_is_disabled(self):
            return
        if self.docked_port or self.conversation or self.page_is_open():
            return
        gun_count = self.ensure_cannon_battery(side)
        for index in range(gun_count):
            self.fire_single_cannon(side, index, gun_count, show_effect=False)
            self.cannon_battery_timers[side][index] = self.cannon_battery_rates[side][index] * self.rng.uniform(0.72, 1.28)
        self.cannon_first_volley_fired[side] = True
        self.toast_message("The whole port battery fires." if side < 0 else "The whole starboard battery fires.", 1.3)

    def update_player_cannons(self, dt):
        if self.player_sinking_active or self.player_lost or self.ship_is_disabled(self):
            return
        held_chasers = getattr(self, "chaser_held", {})
        for end in ("bow", "stern"):
            self.chaser_cooldowns[end] = max(0.0, self.chaser_cooldowns.get(end, 0.0) - dt)
            if held_chasers.get(end, False) and self.chaser_cooldowns[end] <= 0.0:
                self.fire_chaser_battery(end)
        for side in (-1, 1):
            gun_count = self.ensure_cannon_battery(side)
            timers = self.cannon_battery_timers[side]
            rates = self.cannon_battery_rates[side]
            for index in range(gun_count):
                timers[index] = max(0.0, timers[index] - dt)
                if self.cannon_held[side] and timers[index] <= 0.0:
                    self.fire_single_cannon(side, index, gun_count)
                    timers[index] = rates[index] * self.rng.uniform(0.88, 1.16)

    def update_player_sailing(self, dt):
        if self.docked_port or self.player_sinking_active or self.player_lost or self.ship_is_disabled(self):
            return
        autopilot_controls = self.autopilot_control_inputs(dt) if self.autopilot_active() else None
        if self.docked_port:
            return
        keys = pygame.key.get_pressed() if autopilot_controls is None else None
        if autopilot_controls is None:
            if keys[pygame.K_UP]:
                self.sail_setting = clamp(self.sail_setting + 0.58 * dt, 0.0, 1.0)
            if keys[pygame.K_DOWN]:
                self.sail_setting = clamp(self.sail_setting - 0.75 * dt, 0.0, 1.0)
            rudder = 0.0
            if keys[pygame.K_LEFT]:
                rudder -= 1.0
            if keys[pygame.K_RIGHT]:
                rudder += 1.0
        else:
            if autopilot_controls.get("docked"):
                return
            rudder = autopilot_controls["rudder"]
        instability = self.vessel_crew_instability(self)
        if instability > 0.0:
            rudder = clamp(rudder + self.vessel_crew_steering_error(self) / 90.0, -1.0, 1.0)
            if self.rng.random() < instability * max(0.0, dt) * 0.18:
                rudder *= -0.35
        speed = math.hypot(self.ship_vx, self.ship_vy)
        stats = self.player_ship_stats()
        turn_rate = (7.0 + min(speed, 170.0) * 0.19) * stats["turn"] * (1.0 + self.upgrades["rudder"] * 0.12) * self.weather_turn_factor()
        if self.in_boat():
            turn_rate += BOAT_TURNS_ON_THE_SPOT
        oars_only = stats.get("base_sail_force", 1.0) <= 0.0
        if oars_only:
            self.oars_deployed = self.sail_setting > 0.02
        self.ship_heading = (self.ship_heading + rudder * turn_rate * dt) % 360.0
        angle = math.radians(self.ship_heading)
        forward = (math.cos(angle), math.sin(angle))
        side = (-forward[1], forward[0])
        thrust, wind_power, sail_thrust, oar_thrust = calculate_propulsion(
            self.ship_heading,
            self.wind_angle,
            self.sail_setting,
            self.wind_strength,
            self.upgrades["rigging"],
            self.oars_deployed,
            stats.get("oar_power", 34.0),
            self.world_time,
        )
        if oars_only:
            oar_thrust *= self.sail_setting
        thrust = oar_thrust + sail_thrust * stats.get("sail_force", 1.0) * self.weather_sailing_factor()
        self.ship_vx += forward[0] * thrust * dt
        self.ship_vy += forward[1] * thrust * dt
        forward_speed = self.ship_vx * forward[0] + self.ship_vy * forward[1]
        lateral_speed = self.ship_vx * side[0] + self.ship_vy * side[1]
        lateral_speed *= math.exp(-(0.92 + self.WEATHER_PROFILES[self.weather_name]["sea"] * 1.1) * dt)
        forward_speed *= math.exp(-(0.115 + self.WEATHER_PROFILES[self.weather_name]["sea"] * 0.24) * dt)
        if autopilot_controls is not None:
            current_speed = math.hypot(self.ship_vx, self.ship_vy)
            target_speed = autopilot_controls["target_speed"]
            if current_speed > target_speed:
                damping = math.exp(-autopilot_controls["extra_drag"] * dt)
                forward_speed *= damping
                lateral_speed *= damping
        self.ship_vx = forward[0] * forward_speed + side[0] * lateral_speed
        self.ship_vy = forward[1] * forward_speed + side[1] * lateral_speed
        current_speed = math.hypot(self.ship_vx, self.ship_vy)
        max_speed = stats["speed"] * (1.0 + self.upgrades["rigging"] * 0.08)
        if current_speed > max_speed:
            factor = max_speed / current_speed
            self.ship_vx *= factor
            self.ship_vy *= factor
        self.ship_x += self.ship_vx * dt
        self.ship_y += self.ship_vy * dt
        ship_radius = SHIP_COLLISION_RADII.get(self.current_ship, PLAYER_RADIUS)
        self.ship_x, self.ship_y, self.ship_vx, self.ship_vy, collided = self.resolve_ship_land_collision(
            self.ship_x, self.ship_y, self.ship_vx, self.ship_vy, ship_radius
        )
        if collided and self.autopilot_active():
            self.invalidate_navigation_route(self)
            self.autopilot_collision_brake_timer = max(
                float(getattr(self, "autopilot_collision_brake_timer", 0.0)), 2.2
            )
            self.ship_vx *= 0.72
            self.ship_vy *= 0.72
        if collided and not getattr(self, "shore_warning", False):
            self.toast_message("You are scraping the shallows.", 1.7)
            self.hear_grounding(0.4)
            self.shore_warning = True
        if not collided:
            self.shore_warning = False
        self.apply_reef_damage(self, dt, kind="player", ship_radius=ship_radius)
        self.note_loss_of_anchored_ship()
        self.near_port = None
        nearest_distance = math.inf
        for port in self.ports:
            distance = math.hypot(self.ship_x - port.x, self.ship_y - port.y)
            if distance < min(nearest_distance, self.harbour_layouts[port.name].reach):
                nearest_distance = distance
                self.near_port = port

    def estimated_player_wealth(self):
        flagship_value = SHIP_CLASSES.get(self.current_ship, {}).get("cost", 0)
        escort_value = sum(
            SHIP_CLASSES.get(ship.ship_type, {}).get("cost", 0)
            for ship in self.fleet
            if not getattr(ship, "mission_support_for", "")
        )
        upgrade_value = sum(self.upgrades.values()) * 220
        relic_value = len(self.relics) * 350
        return int(self.gold + flagship_value + escort_value * 0.65 + upgrade_value + relic_value)

    def player_combat_rating(self):
        try:
            rating = float(getattr(self, "combat_rating", 0.0))
        except (TypeError, ValueError, OverflowError):
            return 0.0
        return max(0.0, rating) if math.isfinite(rating) else 0.0

    def increase_combat_rating(self, amount=2.5):
        increment = float(amount)
        if not math.isfinite(increment) or increment <= 0.0:
            return self.player_combat_rating()
        previous = self.player_combat_rating()
        self.combat_rating = previous + increment
        self.dispatch_mission_trigger("combat_rating_changed", {
            "previous": previous,
            "combat_rating": self.combat_rating,
            "amount": increment,
        })
        return self.combat_rating

    def pirate_attraction(self):
        wealth = self.estimated_player_wealth()
        wealth_pressure = max(0.0, wealth - 10000.0) / 2500.0
        deterrence = self.player_combat_rating()
        return max(0.0, wealth_pressure - deterrence)

    def pirate_reinforcement_interval(self):
        attraction = self.pirate_attraction()
        return max(32.0, min(210.0, 112.0 - min(80.0, attraction)))

    def pirate_reinforcement_group_size(self):
        attraction = self.pirate_attraction()
        if attraction <= 0.0:
            return 0
        return 1 + int(attraction >= 22.0) + int(attraction >= 58.0)

    def thin_out_pirates(self):
        """Let ordinary pirates the player has long since left behind sail off the chart."""
        ordinary = [ship for ship in self.pirates if not ship.mission_id and not ship.event_id and not ship.scripted and not ship.sinking]
        surplus = sorted(ordinary, key=lambda ship: -self.distance_between(ship, self))[:max(0, len(ordinary) - MOST_PIRATES)]
        gone = {id(ship) for ship in surplus if self.distance_between(ship, self) > PIRATE_FORGOTTEN_AT}
        if gone:
            self.pirates = [ship for ship in self.pirates if id(ship) not in gone]

    def spawn_pirate_reinforcement(self):
        self.thin_out_pirates()
        close_by = sum(1 for ship in self.pirates if not ship.dead and self.distance_between(ship, self) < PIRATE_FORGOTTEN_AT)
        spawned = 0
        group_size = min(self.pirate_reinforcement_group_size(), MOST_PIRATES_NEARBY - close_by)
        land_polygons = self.collision_land_polygons()
        for group_index in range(group_size):
            position = None
            for _ in range(300):
                angle = self.rng.uniform(0.0, math.tau)
                distance = self.rng.uniform(1180.0, 2480.0)
                x = self.ship_x + math.cos(angle) * distance
                y = self.ship_y + math.sin(angle) * distance
                if any(point_in_polygon((x, y), polygon) for polygon in land_polygons):
                    continue
                if not self.reef_clear_at(x, y, 110.0):
                    continue
                if math.hypot(x - self.ship_x, y - self.ship_y) < 850:
                    continue
                if any(math.hypot(x - port.x, y - port.y) < 300 for port in self.ports):
                    continue
                occupied = [pirate for pirate in self.pirates if not pirate.dead]
                occupied.extend(self.fleet)
                occupied.extend(getattr(self, "traffic_ships", []))
                if any(math.hypot(x - ship.x, y - ship.y) < 155 for ship in occupied):
                    continue
                if math.hypot(x - self.ship_x, y - self.ship_y) < 720:
                    continue
                position = (x, y)
                break
            if position is None:
                continue
            x, y = position
            heading = math.degrees(math.atan2(self.ship_y - y, self.ship_x - x))
            name = generate_ship_name(self.rng, self.used_ship_names)
            ship_type = self.rng.choice(["Cutter", "Sloop", "Xebec", "Schooner", "Brigantine", "Brig", "Corvette"])
            stats = SHIP_CLASSES[ship_type]
            quality = roll_ship_quality(self.rng)
            hull = max(5, int(round(stats["hull"] / 20.0 * ship_hull_quality(quality))))
            new_pirate = PirateShip(
                name,
                x,
                y,
                heading,
                hull=hull,
                max_hull=hull,
                side_choice=self.rng.choice([-1, 1]),
                wander=self.rng.random() * 6.0,
                ship_type=ship_type,
                gun_count=min(10, max_broadside_guns(ship_type)),
                reload_seconds=float(stats["reload"]),
                cannon_type=roll_npc_cannon_type(self.rng, ship_type, FACTION_SETTINGS["PIRATE_FACTION"]),
                quality=quality,
                faction=FACTION_SETTINGS["PIRATE_FACTION"],
            )
            new_pirate.give_attributes(attributes_for_role(self.rng, "pirate"))
            new_pirate.player_attitude = self.npc_relation_label(new_pirate).lower()
            self.pirates.append(new_pirate)
            self.reinforcement_number += 1
            spawned += 1
        if spawned:
            wealth = self.estimated_player_wealth()
            rating = self.player_combat_rating()
            self.toast_message(
                f"{spawned} pirate sail{'s' if spawned != 1 else ''} spotted. Your fortune ({wealth:,} gold in assets) has drawn their attention despite a combat rating of {rating:.0f}.",
                3.8,
            )
        return spawned

    def npc_propulsion_thrust(self, vessel, base_thrust):
        stats = SHIP_CLASSES.get(getattr(vessel, "ship_type", "Sloop"), SHIP_CLASSES["Sloop"])
        heading = math.radians(float(getattr(vessel, "heading", 0.0)))
        wind_power = max(0.075, 0.5 + 0.5 * math.cos(heading - math.radians(self.wind_angle)))
        wind_strength = max(0.0, float(self.wind_strength))
        sail_factor = float(stats.get("base_sail_force", 1.0))
        sail_thrust = base_thrust * wind_power * wind_strength * self.weather_sailing_factor() * sail_factor
        rowers = ship_rower_count(vessel.ship_type, getattr(vessel, "crew", None))
        minimum_rowers = max(1, int(stats.get("minimum_rowers", rowers or 1)))
        oar_power = float(stats.get("oar_power", 0.0)) * math.sqrt(max(0.0, rowers) / minimum_rowers)
        rowing = pulls_oars(vessel.ship_type, rowers) and (sail_factor < 0.6 or wind_power < 0.32 or wind_strength < 0.22)
        sail_thrust *= self.vessel_crew_efficiency(vessel, "movement")
        oar_thrust = 0.0
        if rowing:
            stroke_power = 0.90 + 0.10 * (0.5 + 0.5 * math.sin(self.world_time * 8.0))
            oar_thrust = oar_power * 0.30 * stroke_power
            if sail_factor >= 0.6:
                oar_thrust = min(oar_thrust, max(4.0, base_thrust * 0.48))
        vessel.npc_oars_deployed = rowing
        return sail_thrust + oar_thrust

    def update_pirates(self, dt):
        if not self.battle_in_hand() and not self.docked_port:
            self.reinforcement_timer -= dt
            if self.reinforcement_timer <= 0.0:
                self.spawn_pirate_reinforcement()
                self.reinforcement_timer = self.pirate_reinforcement_interval()
        for pirate in self.pirates:
            if pirate.dead or self.ship_is_disabled(pirate):
                continue
            pirate.cooldown = max(0.0, pirate.cooldown - dt)
            if not pirate.retreating and self.carry_out_orders(pirate, dt):
                continue
            if getattr(pirate, "temporary_seconds", 0.0) > 0.0:
                pirate.temporary_seconds = max(0.0, pirate.temporary_seconds - dt)
                if pirate.temporary_seconds <= 0.0:
                    pirate.temporary_seconds = -1.0
                    pirate.retreating = True
            desired, thrust = self.pirate_course(pirate, dt)
            desired = self.npc_yielding_heading(pirate, desired, target_player=pirate.npc_target_name == "__player__")
            desired = self.navigation_heading_for_course(
                pirate, desired, dt,
                clearance=SHIP_COLLISION_RADII.get(getattr(pirate, "ship_type", "Sloop"), 21.0) + 120.0,
                horizon=1900.0, repath_interval=1.55,
            )
            desired += self.vessel_crew_steering_error(pirate)
            difference = angle_difference(desired, pirate.heading)
            pirate_stats = SHIP_CLASSES.get(getattr(pirate, "ship_type", "Sloop"), SHIP_CLASSES["Sloop"])
            pirate_speed = math.hypot(pirate.vx, pirate.vy)
            turn_rate = (7.0 + min(pirate_speed, 170.0) * 0.19) * float(pirate_stats.get("turn", 1.0))
            turn_rate *= ship_customisation_effects(getattr(pirate, "customisation", None))["turn"]
            turn_rate *= 0.96 + normalise_ship_quality(getattr(pirate, "quality", None))["crew"] * 0.04
            turn_rate *= self.vessel_crew_efficiency(pirate, "movement")
            turn_rate *= self.weather_turn_factor()
            pirate.heading = (pirate.heading + clamp(difference, -turn_rate * dt, turn_rate * dt)) % 360.0
            no_safe_heading = bool(getattr(pirate, "_navigation_no_safe_heading", False))
            if no_safe_heading:
                thrust = 0.0
                pirate.npc_oars_deployed = False
            else:
                thrust = self.npc_propulsion_thrust(pirate, thrust)
            angle = math.radians(pirate.heading)
            pirate.vx += math.cos(angle) * thrust * dt
            pirate.vy += math.sin(angle) * thrust * dt
            drag = 0.72 if no_safe_heading else 0.11
            pirate.vx *= math.exp(-drag * dt)
            pirate.vy *= math.exp(-drag * dt)
            speed = math.hypot(pirate.vx, pirate.vy)
            maximum_speed = min(135.0 * self.vessel_crew_efficiency(pirate, "movement"), self.quarry_speed_limit(pirate))
            approach = self.ship_to_come_alongside(pirate)
            if approach is not None:
                maximum_speed = min(maximum_speed, self.closing_speed_limit(pirate, approach))
            if speed > maximum_speed:
                pirate.vx *= maximum_speed / speed
                pirate.vy *= maximum_speed / speed
            pirate.x += pirate.vx * dt
            pirate.y += pirate.vy * dt
            pirate_radius = SHIP_COLLISION_RADII.get(getattr(pirate, "ship_type", "Sloop"), 21.0)
            pirate.x, pirate.y, pirate.vx, pirate.vy, collided = self.resolve_ship_land_collision(
                pirate.x, pirate.y, pirate.vx, pirate.vy, pirate_radius
            )
            if collided:
                self.invalidate_navigation_route(pirate)
                setattr(pirate, "_navigation_course_heading", None)
            self.apply_reef_damage(pirate, dt, kind="npc", ship_radius=SHIP_COLLISION_RADII.get(getattr(pirate, "ship_type", "Sloop"), 21.0))

    def update_port_defences(self, dt):
        """Harbour guns defend against pirates and captains who have made an enemy of the port."""
        gun_range = 1450.0
        reload_seconds = 1.55
        projectile_speed = 525.0
        cooldowns = getattr(self, "port_defence_cooldowns", None)
        if cooldowns is None:
            cooldowns = self.port_defence_cooldowns = {port.name: 0.0 for port in self.ports}
        self.port_defence_notice_timer = max(0.0, getattr(self, "port_defence_notice_timer", 0.0) - dt)
        spatial_query = getattr(self, "nearby_npc_spatial_entries", None)

        for port in self.ports:
            if int(getattr(port, "cannon_count", 0)) <= 0:
                continue
            cooldown = max(0.0, cooldowns.get(port.name, 0.0) - dt)
            cooldowns[port.name] = cooldown
            if cooldown > 0.0:
                continue
            target = None
            target_x = target_y = None
            owner = "port"
            if port.faction != FACTION_SETTINGS["PIRATE_FACTION"]:
                nearby = spatial_query(port.x, port.y, gun_range) if spatial_query is not None else None
                order_map = (getattr(self, "_npc_spatial_index_orders", {}).get("pirate", {})
                             if nearby is not None else {})
                candidates = (self.pirates if nearby is None else
                              (vessel for group_name, vessel in nearby if group_name == "pirate"))
                best_key = (float("inf"), float("inf"))
                for fallback_order, pirate in enumerate(candidates):
                    if pirate.dead or self.ship_is_disabled(pirate):
                        continue
                    distance = math.hypot(pirate.x - port.x, pirate.y - port.y)
                    if distance > gun_range:
                        continue
                    original_order = order_map.get(id(pirate), fallback_order)
                    candidate_key = (distance, original_order)
                    if candidate_key < best_key:
                        best_key = candidate_key
                        target = pirate
                if target is not None:
                    target_x, target_y = target.x, target.y
            elif not self.docked_port and self.port_attitude(port) == "HOSTILE":
                player_distance = math.hypot(self.ship_x - port.x, self.ship_y - port.y)
                if player_distance <= gun_range:
                    target = self
                    target_x, target_y = self.ship_x, self.ship_y
                    owner = "hostile_port"
                    self.trigger_combat_speed_override()
            if target is None:
                continue

            aim = math.atan2(target_y - port.y, target_x - port.x)
            gun_count = max(0, min(15, int(getattr(port, "cannon_count", 0))))
            perpendicular_x = -math.sin(aim)
            perpendicular_y = math.cos(aim)
            for gun_index in range(gun_count):
                centred_index = gun_index - (gun_count - 1) / 2.0
                angle = aim + centred_index * 0.006 + self.rng.uniform(-0.012, 0.012)
                vx = math.cos(angle) * projectile_speed
                vy = math.sin(angle) * projectile_speed
                lateral_offset = centred_index * 4.5
                muzzle_x = port.x + math.cos(aim) * 17.0 + perpendicular_x * lateral_offset
                muzzle_y = port.y + math.sin(aim) * 17.0 + perpendicular_y * lateral_offset
                self.projectiles.append(Cannonball(muzzle_x, muzzle_y, vx, vy, 1.45, owner))
                self.spawn_cannon_smoke(muzzle_x, muzzle_y, math.cos(angle), math.sin(angle), amount=1)
            cooldowns[port.name] = reload_seconds
            self.hear_guns(port.x, port.y, gun_count)
            if self.port_defence_notice_timer <= 0.0 and (port.name == self.docked_port or owner == "hostile_port"):
                if owner == "hostile_port":
                    self.toast_message(f"The guns of {port.name} warn you off.", 2.7)
                else:
                    self.toast_message(f"The guns of {port.name} fire on {target.name}.", 2.2)
                self.port_defence_notice_timer = 4.0

    def spawn_cannon_impact(self, x, y, kind="ground", building=None):
        self.hear({"ship": "hull_hit", "splash": "splash"}.get(kind, "ground_hit"), x, y, 0.6 if kind == "ship" else 0.42, 2400.0)
        life = 0.72 if kind == "ship" else 1.05
        self.cannon_impacts.append({
            "x": float(x), "y": float(y), "kind": kind,
            "life": life, "max_life": life,
            "radius": 8.0 if kind == "ship" else 13.0,
            "building": building is not None,
        })
        if building is not None:
            marks = building.setdefault("damage_marks", [])
            marks.append({"x": float(x), "y": float(y), "angle": self.rng.uniform(-math.pi, math.pi)})
            del marks[:-8]
        elif kind == "ground":
            self.ground_damage_marks.append({"x": float(x), "y": float(y), "size": self.rng.uniform(5.0, 10.0)})
            del self.ground_damage_marks[:-80]

    def update_cannon_impacts(self, dt):
        remaining = []
        for impact in self.cannon_impacts:
            impact["life"] -= dt
            impact["radius"] += (24.0 if impact["kind"] == "ground" else 17.0) * dt
            if impact["life"] > 0.0:
                remaining.append(impact)
        self.cannon_impacts = remaining[-100:]

    def record_ship_damage_mark(self, vessel, hit_x, hit_y, player=False):
        if player:
            ship_x, ship_y, heading = self.ship_x, self.ship_y, self.ship_heading
            marks = self.player_damage_marks
        else:
            ship_x, ship_y = vessel.x, vessel.y
            heading = vessel.heading
            marks = getattr(vessel, "damage_marks", None)
            if marks is None:
                marks = []
                vessel.damage_marks = marks
        angle = math.radians(heading)
        dx, dy = float(hit_x) - float(ship_x), float(hit_y) - float(ship_y)
        local_x = clamp(dx * math.cos(angle) + dy * math.sin(angle), -48.0, 48.0)
        local_y = clamp(-dx * math.sin(angle) + dy * math.cos(angle), -27.0, 27.0)
        ship_type = self.current_ship if player else getattr(vessel, "ship_type", "Sloop")
        length_limit = SHIP_CLASSES.get(ship_type, SHIP_CLASSES["Sloop"])["length"] * 0.48
        beam_limit = SHIP_CLASSES.get(ship_type, SHIP_CLASSES["Sloop"])["beam"] * 0.44
        local_x = clamp(local_x, -length_limit, length_limit)
        local_y = clamp(local_y, -beam_limit, beam_limit)
        marks.append({
            "x": round(local_x, 2),
            "y": round(local_y, 2),
            "angle": round(self.rng.uniform(-math.pi, math.pi), 3),
            "length": round(self.rng.uniform(7.0, 15.0), 2),
            "size": round(self.rng.uniform(2.4, 4.0), 2),
        })
        del marks[:-18]

    def start_ship_sinking(self, vessel, cause="combat", by_player=False):
        if vessel is None or getattr(vessel, "sinking", False):
            return False
        self.dispatch_mission_trigger("destroyed", {
            "name": getattr(vessel, "name", "Unknown vessel"),
            "faction": getattr(vessel, "faction", ""),
            "ship_class": getattr(vessel, "ship_type", ""),
            "cause": str(cause),
            "by_player": bool(by_player),
            "x": float(getattr(vessel, "x", 0.0)),
            "y": float(getattr(vessel, "y", 0.0)),
        })
        self.hear("ship_sinking", vessel.x, vessel.y, 0.7)
        vessel.hull = 0
        vessel.sinking = True
        vessel.sink_elapsed = 0.0
        vessel.sink_cause = str(cause)
        vessel.hit_flash = 0.0
        vessel.sink_list_direction = self.rng.choice((-1.0, 1.0))
        vessel.sink_spin = self.rng.uniform(-3.8, 3.8)
        vessel.sink_debris_spawned = False
        vessel.sink_drift_x = float(getattr(vessel, "vx", 0.0))
        vessel.sink_drift_y = float(getattr(vessel, "vy", 0.0))
        vessel.vx = float(getattr(vessel, "vx", 0.0)) * 0.48
        vessel.vy = float(getattr(vessel, "vy", 0.0)) * 0.48
        if isinstance(vessel, PirateShip):
            vessel.dead = True
        return True

    def spawn_floating_debris(self, x, y, heading=0.0, vx=0.0, vy=0.0, ship_type="Sloop"):
        count = self.rng.randint(13, 18)
        ship_length = SHIP_CLASSES.get(ship_type, SHIP_CLASSES["Sloop"]).get("length", 90.0) * WORLD_SHIP_RENDER_SCALE
        for index in range(count):
            angle = self.rng.uniform(0.0, math.tau)
            speed = self.rng.uniform(7.0, 25.0)
            if index < 2:
                shape = "mast"
                length = ship_length * self.rng.uniform(0.25, 0.46)
                width = self.rng.uniform(3.0, 5.5)
                life = self.rng.uniform(48.0, 76.0)
            elif index < 5:
                shape = "sail"
                length = self.rng.uniform(16.0, 32.0)
                width = self.rng.uniform(13.0, 25.0)
                life = self.rng.uniform(34.0, 58.0)
            else:
                shape = "plank"
                length = self.rng.uniform(10.0, 29.0)
                width = self.rng.uniform(3.0, 7.0)
                life = self.rng.uniform(38.0, 64.0)
            self.floating_debris.append({
                "x": float(x) + self.rng.uniform(-24.0, 24.0),
                "y": float(y) + self.rng.uniform(-24.0, 24.0),
                "vx": float(vx) * 0.18 + math.cos(angle) * speed,
                "vy": float(vy) * 0.18 + math.sin(angle) * speed,
                "angle": self.rng.uniform(0.0, math.tau),
                "spin": self.rng.uniform(-0.55, 0.55),
                "length": length,
                "width": width,
                "shape": shape,
                "cloth": shape == "sail",
                "life": life,
                "max_life": life,
                "bob_phase": self.rng.uniform(0.0, math.tau),
            })
        self.floating_debris = self.floating_debris[-320:]

    def update_floating_debris(self, dt):
        remaining = []
        for piece in self.floating_debris:
            piece["life"] = max(0.0, float(piece.get("life", 0.0)) - dt)
            if piece["life"] <= 0.0:
                continue
            piece["x"] += float(piece.get("vx", 0.0)) * dt
            piece["y"] += float(piece.get("vy", 0.0)) * dt
            piece["angle"] = (float(piece.get("angle", 0.0)) + float(piece.get("spin", 0.0)) * dt) % math.tau
            piece["bob_phase"] = float(piece.get("bob_phase", 0.0)) + dt * 1.6
            piece["y"] += math.sin(piece["bob_phase"]) * 0.22 * dt
            piece["vx"] *= math.exp(-0.045 * dt)
            piece["vy"] *= math.exp(-0.045 * dt)
            remaining.append(piece)
        self.floating_debris = remaining

    def update_sinking_visuals(self, dt):
        self.player_crippled_grace = max(0.0, self.player_crippled_grace - dt)
        for collection in (self.pirates, self.traffic_ships, self.fleet):
            expired_indices = []
            for index, vessel in enumerate(collection):
                vessel.crippled_grace = max(0.0, vessel.crippled_grace - dt)
                if not getattr(vessel, "sinking", False):
                    vessel.hit_flash = max(0.0, float(getattr(vessel, "hit_flash", 0.0)) - dt)
                    continue
                vessel.sink_elapsed = float(getattr(vessel, "sink_elapsed", 0.0)) + dt
                if vessel.sink_elapsed >= SINK_DEBRIS_DELAY and not getattr(vessel, "sink_debris_spawned", False):
                    self.spawn_floating_debris(
                        vessel.x, vessel.y, vessel.heading,
                        getattr(vessel, "sink_drift_x", getattr(vessel, "vx", 0.0)),
                        getattr(vessel, "sink_drift_y", getattr(vessel, "vy", 0.0)),
                        getattr(vessel, "ship_type", "Sloop"),
                    )
                    vessel.sink_debris_spawned = True
                if vessel.sink_elapsed >= NPC_SINK_DURATION:
                    expired_indices.append(index)
            for index in reversed(expired_indices):
                del collection[index]

        self.player_hit_flash = max(0.0, float(getattr(self, "player_hit_flash", 0.0)) - dt)
        if self.player_sinking_active:
            self.player_sink_elapsed += dt
            if self.player_sink_elapsed >= SINK_DEBRIS_DELAY and not getattr(self, "player_sink_debris_spawned", False):
                self.spawn_floating_debris(
                    self.ship_x, self.ship_y, self.ship_heading,
                    getattr(self, "player_sink_drift_x", self.ship_vx),
                    getattr(self, "player_sink_drift_y", self.ship_vy),
                    self.current_ship,
                )
                self.player_sink_debris_spawned = True
            if self.player_sink_elapsed + 1e-6 >= PLAYER_SINK_DURATION:
                self.end_voyage(
                    "The flagship was lost at sea. This voyage ended; only a previous saved log can restore it.",
                    "Your flagship has gone beneath the waves. The last saved voyage remains untouched.",
                )

    def apply_enemy_projectile_to_player_fleet(self, ball, previous_position=None):
        if self.docked_port or self.player_sinking_active or self.player_lost:
            return False
        previous_x, previous_y = previous_position if previous_position is not None else (ball.x, ball.y)
        if self.projectile_intersects_vessel_hull(
                (previous_x, previous_y), (ball.x, ball.y), self):
            damage = max(0.25, float(ball.damage)) * NPC_TO_PLAYER_DAMAGE_SCALE
            if self.player_crippled_grace <= 0.0:
                self.player_hull, crippled = self.hull_after_shot(self.player_hull, self.player_max_hull, damage)
                if crippled:
                    self.player_crippled_grace = self.CRIPPLED_GRACE
                self.record_crew_casualties(None, damage, flagship=True)
            self.update_ship_disabled_state(self)
            if self.player_recent_damage_timer <= 0.0:
                self.dispatch_mission_trigger("under_attack", {"name": ball.source_commander, "faction": ball.source_faction, "hull_percent": 100.0 * self.player_hull / max(1, self.player_max_hull)})
            self.player_recent_damage_timer = 4.0
            self.trigger_combat_speed_override(4.0)
            self.player_hit_flash = 0.38
            self.record_ship_damage_mark(None, ball.x, ball.y, player=True)
            self.spawn_cannon_impact(ball.x, ball.y, "ship")
            self.toast_message(f"You are hit. Hull at {int(100 * self.player_hull / max(1, self.player_max_hull))}%.", 1.4)
            if self.player_hull <= 0:
                self.player_sunk()
            return True
        escort_hit = next((escort for escort in self.fleet if escort.hull > 0 and not escort.sinking
                           and not getattr(escort, "parked_port", "")
                           and self.projectile_intersects_vessel_hull(
                               (previous_x, previous_y), (ball.x, ball.y), escort)), None)
        if escort_hit:
            self.land_shot(escort_hit, ball, NPC_TO_PLAYER_DAMAGE_SCALE)
            if escort_hit.hull == 0:
                self.start_ship_sinking(escort_hit, "enemy cannon fire")
                self.toast_message(f"{escort_hit.name} is holed below the waterline and going down.", 3.2)
            else:
                self.toast_message(f"{escort_hit.name} takes a hit. Hull: {int(round(escort_hit.hull))}/{int(round(escort_hit.max_hull))}.", 2.0)
            return True
        return False


    def apply_player_projectile_to_selected_friendly(self, ball, previous_position):
        if ball.owner not in PLAYER_PROJECTILE_OWNERS:
            return False
        target = getattr(ball, "friendly_target", None)
        if target is None:
            return False
        is_fleet_ship = any(vessel is target for vessel in self.fleet)
        is_traffic_ship = any(vessel is target for vessel in self.traffic_ships)
        is_pirate_ship = any(vessel is target for vessel in self.pirates)
        if not (is_fleet_ship or is_traffic_ship or is_pirate_ship):
            return False
        if not is_fleet_ship and not self.vessel_is_non_hostile_to_player(target):
            return False
        previous_x, previous_y = previous_position
        if not self.projectile_intersects_vessel_hull(
                (previous_x, previous_y), (ball.x, ball.y), target):
            return False
        source = "Your broadside" if ball.owner == "player" else "Your escort fleet"
        if is_traffic_ship:
            self.provoke_traffic_ship(target, source)
        elif is_pirate_ship:
            self.record_player_attack_on_pirate(target, source)
        elif not getattr(target, "player_incident_recorded", False):
            target.player_incident_recorded = True
            for escort in self.fleet:
                escort.crew_morale = max(0.0, float(getattr(escort, "crew_morale", 65.0)) - 4.0)
                escort.crew_loyalty = max(0.0, float(getattr(escort, "crew_loyalty", 65.0)) - 7.0)
            source_name = "flagship" if ball.owner == "player" else "escort fleet"
            self.add_journal(f"Your fleet is angered after the {source_name} guns strike your own escort {target.name}.")
        self.land_shot(target, ball)
        if target.hull <= 0:
            if is_pirate_ship:
                source_name = "the captain's guns" if ball.owner == "player" else "the escort fleet's guns"
                self.record_commander_ship_loss(target, source_name)
                self.start_ship_sinking(target, source_name, by_player=True)
                self.register_pirate_beaten(target, by_player=True)
                self.toast_message(f"{target.name} is going down.", 3.0)
            elif is_traffic_ship:
                self.combat_kills = max(0, int(getattr(self, "combat_kills", 0))) + 1
                self.increase_combat_rating(2.5)
                self.record_player_sunk_npc(target)
                source_name = "the player's guns" if ball.owner == "player" else "the player's escort fleet"
                self.record_commander_ship_loss(target, source_name)
                self.start_ship_sinking(target, source_name, by_player=True)
                self.toast_message(f"{target.name} is going down.", 3.2)
            else:
                source_name = "the flagship" if ball.owner == "player" else "the escort fleet"
                self.start_ship_sinking(target, f"friendly fire from {source_name}", by_player=True)
                self.toast_message(f"{target.name} is going down. She was one of yours, and so were the guns.", 3.2)
        else:
            source_name = "Your broadside" if ball.owner == "player" else "Your escort fleet"
            self.toast_message(f"{source_name} struck {target.name}. Hull: {int(round(target.hull))}/{int(round(target.max_hull))}.", 2.2)
        return True

    def update_projectiles(self, dt):
        remaining = []
        wall_ids = {id(polygon) for polygon in self.harbour_wall_polygons} if self.projectiles else ()
        for ball in self.projectiles:
            previous_x, previous_y = ball.x, ball.y
            ball.x += ball.vx * dt
            ball.y += ball.vy * dt
            ball.life -= dt
            if ball.life <= 0:
                self.spawn_cannon_impact(ball.x, ball.y, "splash")
                continue
            check_pirates = ball.owner in PIRATE_TARGET_PROJECTILE_OWNERS
            check_traffic = ball.owner in TRAFFIC_TARGET_PROJECTILE_OWNERS
            if check_pirates or check_traffic:
                pirate_candidates, traffic_candidates = self.nearby_npc_projectile_targets(
                    previous_x, previous_y, ball.x, ball.y,
                    include_pirates=check_pirates, include_traffic=check_traffic,
                )
            else:
                pirate_candidates, traffic_candidates = (), ()
            middle_x = (previous_x + ball.x) * 0.5
            middle_y = (previous_y + ball.y) * 0.5
            land_radius = math.hypot(ball.x - previous_x, ball.y - previous_y) * 0.5 + 24.0
            land_candidates = [
                entry for entry in self.collision_land_candidates(middle_x, middle_y, land_radius)
                if id(entry[0]) not in wall_ids
            ]
            segment_min_x = min(previous_x, ball.x)
            segment_max_x = max(previous_x, ball.x)
            segment_min_y = min(previous_y, ball.y)
            segment_max_y = max(previous_y, ball.y)
            blocked = False
            for polygon, bounds in land_candidates:
                if (segment_max_x < bounds[0] or segment_min_x > bounds[2]
                        or segment_max_y < bounds[1] or segment_min_y > bounds[3]):
                    continue
                if segment_intersects_polygon((previous_x, previous_y), (ball.x, ball.y), polygon):
                    blocked = True
                    hit_building = None
                    for settlement in getattr(self, "port_settlements", {}).values():
                        for building in settlement.get("buildings", []):
                            footprint = building.get("footprint", [])
                            if len(footprint) >= 3 and segment_intersects_polygon((previous_x, previous_y), (ball.x, ball.y), footprint):
                                hit_building = building
                                break
                        if hit_building is not None:
                            break
                    self.spawn_cannon_impact(ball.x, ball.y, "ground", hit_building)
                    blocked = True
                    break
            if blocked:
                continue
            if ball.owner in PIRATE_TARGET_PROJECTILE_OWNERS:
                hit = False
                for pirate in pirate_candidates:
                    if pirate.dead or pirate.hull <= 0 or pirate.sinking:
                        continue
                    if (ball.owner in PLAYER_PROJECTILE_OWNERS
                            and self.vessel_is_non_hostile_to_player(pirate)
                            and getattr(ball, "friendly_target", None) is not pirate):
                        continue
                    if ball.owner == "event_friendly" and pirate.player_attitude == "friendly" and not pirate.player_provoked:
                        continue
                    if self.projectile_intersects_vessel_hull(
                            (previous_x, previous_y), (ball.x, ball.y), pirate):
                        if ball.owner in PLAYER_PROJECTILE_OWNERS:
                            source = "your flagship" if ball.owner == "player" else "your escort fleet"
                            self.record_player_attack_on_pirate(pirate, source)
                        self.land_shot(pirate, ball)
                        hit = True
                        if pirate.hull <= 0:
                            self.start_ship_sinking(pirate, "cannon fire", by_player=ball.owner in PLAYER_PROJECTILE_OWNERS)
                            if ball.owner == "port":
                                self.record_commander_ship_loss(pirate, "harbour guns")
                                self.add_journal(f"{pirate.name} was sunk by the harbour guns.")
                                if pirate.name and self.port_defence_notice_timer <= 0.0:
                                    self.toast_message(f"The harbour guns sink {pirate.name}.", 3.0)
                                    self.port_defence_notice_timer = 2.5
                            elif ball.owner in {"npc_navy", "npc_merchant"}:
                                source = "a naval patrol" if ball.owner == "npc_navy" else "an armed merchant"
                                self.record_commander_ship_loss(pirate, source, ball)
                                self.add_journal(f"{pirate.name} was sunk by {source} in an independent sea battle.")
                                self.toast_message(f"{pirate.name} is sinking after a broadside from {source}.", 3.0)
                            elif ball.owner == "mission_support":
                                self.record_commander_ship_loss(pirate, "the allied mission squadron", ball)
                                self.add_journal(f"{pirate.name} was sunk by the allied squadron supporting the mission.")
                            else:
                                source_name = "the escort fleet's guns" if ball.owner == "fleet" else "the captain's guns"
                                self.record_commander_ship_loss(pirate, source_name)
                            self.register_pirate_beaten(pirate, by_player=ball.owner in PLAYER_PROJECTILE_OWNERS)
                        elif ball.owner not in {"port", "npc_navy", "npc_merchant", "mission_support"}:
                            self.toast_message(f"You hit {pirate.name}. Her hull is at {int(100 * pirate.hull / max(1, pirate.max_hull))}%.", 1.3)
                        break
                if hit:
                    continue
                if ball.owner in PLAYER_PROJECTILE_OWNERS:
                    traffic_hit = next((ship for ship in traffic_candidates
                                        if ship.hull > 0 and not ship.sinking
                                        and (not self.vessel_is_non_hostile_to_player(ship)
                                             or (ball.owner in PLAYER_PROJECTILE_OWNERS
                                                 and getattr(ball, "friendly_target", None) is ship))
                                        and self.projectile_intersects_vessel_hull(
                                            (previous_x, previous_y), (ball.x, ball.y), ship)), None)
                    if traffic_hit:
                        source = "Your broadside" if ball.owner == "player" else "Your escort fleet"
                        self.provoke_traffic_ship(traffic_hit, source)
                        self.land_shot(traffic_hit, ball)
                        if traffic_hit.hull <= 0:
                            self.combat_kills = max(0, int(getattr(self, "combat_kills", 0))) + 1
                            self.increase_combat_rating(2.5)
                            self.record_player_sunk_npc(traffic_hit)
                            source_name = "the player's guns" if ball.owner == "player" else "the player's escort fleet"
                            self.record_commander_ship_loss(traffic_hit, source_name)
                            self.start_ship_sinking(traffic_hit, source_name, by_player=True)
                            self.toast_message(f"{traffic_hit.name} is going down.", 3.2)
                        elif ball.owner != "player":
                            self.toast_message(f"{traffic_hit.name} is hit.", 1.3)
                        continue
            elif ball.owner in NPC_PIRATE_PROJECTILE_OWNERS:
                traffic_hit = next((ship for ship in traffic_candidates if ship.hull > 0 and not ship.sinking
                                    and self.projectile_intersects_vessel_hull(
                                        (previous_x, previous_y), (ball.x, ball.y), ship)), None)
                if traffic_hit:
                    self.land_shot(traffic_hit, ball)
                    if traffic_hit.hull <= 0:
                        self.record_commander_ship_loss(traffic_hit, "pirate guns", ball)
                        self.start_ship_sinking(traffic_hit, "pirate guns")
                        self.add_journal(f"{traffic_hit.name} is sinking after being struck by pirate guns in open water.")
                        if self.npc_battle_notice_timer <= 0.0:
                            self.toast_message(f"Pirates have sunk {traffic_hit.name}.", 3.0)
                            self.npc_battle_notice_timer = 3.0
                    continue
                if self.apply_enemy_projectile_to_player_fleet(ball, (previous_x, previous_y)):
                    continue
            elif self.apply_enemy_projectile_to_player_fleet(ball, (previous_x, previous_y)):
                continue
            if self.apply_player_projectile_to_selected_friendly(ball, (previous_x, previous_y)):
                continue
            remaining.append(ball)
        self.projectiles = remaining

    def player_sunk(self):
        if self.player_sinking_active or self.player_lost or self.take_to_the_boat():
            return
        self.audio.play("ship_sinking", 0.85)
        self.player_hull = 0
        self.player_sinking_active = True
        self.player_sink_elapsed = 0.0
        self.player_sink_direction = self.rng.choice((-1.0, 1.0))
        self.player_sink_spin = self.rng.uniform(-3.8, 3.8)
        self.player_sink_debris_spawned = False
        self.player_sink_drift_x = self.ship_vx
        self.player_sink_drift_y = self.ship_vy
        self.player_hit_flash = 0.0
        self.ship_vx *= 0.48
        self.ship_vy *= 0.48
        self.sail_setting = 0.0
        self.oars_deployed = False
        self.cannon_held[-1] = False
        self.cannon_held[1] = False
        self.projectiles = [ball for ball in self.projectiles if ball.owner in PLAYER_PROJECTILE_OWNERS]
        self.add_journal("The flagship has taken fatal damage. The crew abandon ship as the hull begins to settle beneath the waves.")
        self.toast_message("The sea is coming in faster than the pumps can answer. She is going down.", 6.0)

    def crew_state_for(self, vessel=None):
        if vessel is None:
            return float(getattr(self, "player_crew_morale", 65.0)), float(getattr(self, "player_crew_loyalty", 65.0))
        return float(getattr(vessel, "crew_morale", 65.0)), float(getattr(vessel, "crew_loyalty", 65.0))

    def adjust_crew_state(self, morale=0.0, loyalty=0.0, vessel=None, reason=""):
        if vessel is None:
            self.player_crew_morale = max(0.0, min(100.0, self.crew_state_for()[0] + float(morale)))
            self.player_crew_loyalty = max(0.0, min(100.0, self.crew_state_for()[1] + float(loyalty)))
            current_morale, current_loyalty = self.crew_state_for()
        else:
            vessel.crew_morale = max(0.0, min(100.0, float(getattr(vessel, "crew_morale", 65.0)) + float(morale)))
            vessel.crew_loyalty = max(0.0, min(100.0, float(getattr(vessel, "crew_loyalty", 65.0)) + float(loyalty)))
            current_morale, current_loyalty = self.crew_state_for(vessel)
        if reason:
            self.add_journal(f"Crew aboard {getattr(vessel, 'name', self.player_ship_name)}: {reason} Morale {current_morale:.0f}/100; loyalty {current_loyalty:.0f}/100.")

    def record_crew_casualties(self, vessel, damage, flagship=False):
        crew = int(getattr(self, "player_crew", 0) if flagship else getattr(vessel, "crew", 0))
        maximum_hull = max(1.0, float(self.player_max_hull if flagship else getattr(vessel, "max_hull", 1)))
        severity = max(0.0, float(damage)) / maximum_hull
        if crew <= 0 or severity < 0.045:
            return 0
        expected = severity * crew * 0.18
        casualties = min(max(0, crew - 1), int(expected + (self.rng.random() < expected % 1)))
        if casualties <= 0:
            return 0
        if flagship:
            self.player_crew = max(1, self.player_crew - casualties)
            self.adjust_crew_state(-min(12.0, 2.0 + casualties * 1.5), -min(8.0, 1.0 + casualties), reason=f"{casualties} hands were lost in the fighting.")
        else:
            vessel.crew = max(1, crew - casualties)
            if not any(vessel is escort for escort in self.fleet):
                return casualties
            self.adjust_crew_state(-min(12.0, 2.0 + casualties * 1.5), -min(8.0, 1.0 + casualties), vessel=vessel, reason=f"{casualties} hands were lost in the fighting.")
        self.toast_message(f"{casualties} lost aboard {getattr(vessel, 'name', self.player_ship_name)}.", 3.5)
        return casualties

    def reward_crew_for_successful_voyage(self, mission):
        name = getattr(mission, "name", "the voyage")
        self.adjust_crew_state(5.0, 2.0, reason=f"A successful voyage — {name} — has lifted spirits.")
        for _, escort in self.personal_fleet_entries():
            if getattr(escort, "hull", 0) > 0 and not getattr(escort, "sinking", False):
                self.adjust_crew_state(3.0, 1.0, vessel=escort, reason=f"The fleet returned from {name} with success.")

    def total_personal_crew(self):
        total = int(getattr(self, "player_crew", 0))
        for _, ship in self.personal_fleet_entries():
            if getattr(ship, "hull", 0) > 0 and not getattr(ship, "sinking", False):
                total += max(0, int(getattr(ship, "crew", 0)))
        return total

    def total_personal_fleet_weekly_costs(self):
        total = ship_weekly_running_cost(
            self.current_ship, self.upgrades, self.ship_customisation, self.cannon_loadout
        )
        for _, ship in self.personal_fleet_entries():
            if getattr(ship, "hull", 0) <= 0 or getattr(ship, "sinking", False):
                continue
            total += ship_weekly_running_cost(
                ship.ship_type,
                getattr(ship, "upgrades", {}) or {},
                getattr(ship, "customisation", None),
                getattr(ship, "cannon_loadout", {}) or {},
            )
        return int(round(total))

    def process_weekly_outfit_costs(self):
        weekly_costs = self.total_personal_fleet_weekly_costs()
        previous_debt = max(0, int(getattr(self, "outfit_cost_debt", 0)))
        net_due = previous_debt + weekly_costs
        if net_due < 0:
            income = -net_due
            self.gold += income
            self.outfit_cost_debt = 0
            self.toast_message(f"Your ships earned {income:,} gold this week.", 4.0)
            self.add_journal(f"Ship and outfit operating income: {income:,} gold this week.")
            return
        if net_due == 0:
            self.outfit_cost_debt = 0
            return
        paid = min(max(0, int(self.gold)), net_due)
        self.gold -= paid
        self.outfit_cost_debt = net_due - paid
        if self.outfit_cost_debt:
            self.toast_message(
                f"Paid {paid:,} gold towards the upkeep of your ships. You still owe {self.outfit_cost_debt:,}.", 4.5
            )
            self.add_journal(
                f"Weekly ship and outfit costs of {weekly_costs:,} gold fell due. "
                f"{paid:,} gold was paid and {self.outfit_cost_debt:,} gold remains owed."
            )
        elif weekly_costs > 0 or previous_debt > 0:
            self.toast_message(f"Paid {net_due:,} gold for the upkeep of your ships.", 3.5)
            self.add_journal(f"Paid {net_due:,} gold in weekly ship and outfit costs, including arrears.")

    def process_crew_weekly_wages(self):
        weekly_wages = self.total_personal_crew()
        due = max(0, int(getattr(self, "crew_wage_debt", 0))) + weekly_wages
        paid = min(max(0, int(self.gold)), due)
        self.gold -= paid
        self.crew_wage_debt = due - paid
        if self.crew_wage_debt:
            self.adjust_crew_state(-7.0, -4.0, reason="Wages have gone unpaid; confidence in the captain is slipping.")
            for _, escort in self.personal_fleet_entries():
                self.adjust_crew_state(-5.0, -3.0, vessel=escort, reason="Wages have gone unpaid.")
            self.toast_message(
                f"You could pay only {paid:,} gold in wages. The crew are owed {self.crew_wage_debt:,}.", 4.5
            )
            self.add_journal(
                f"Crew wages of {weekly_wages:,} gold fell due this week. {paid:,} gold was paid and {self.crew_wage_debt:,} gold remains owed."
            )
        else:
            self.adjust_crew_state(1.5, 1.0, reason="The weekly wages were paid in full.")
            for _, escort in self.personal_fleet_entries():
                self.adjust_crew_state(1.0, 0.5, vessel=escort, reason="The weekly wages were paid in full.")
            self.toast_message(f"Paid the crew {due:,} gold. Nobody is owed anything.", 3.2)
            self.add_journal(f"Paid {due:,} gold in crew wages and outstanding arrears.")

    @staticmethod
    def salary_month_index(world_time):
        from ..voyage_calendar import voyage_datetime
        current = voyage_datetime(world_time)
        return current.year * 12 + current.month - 1

    def process_player_monthly_salary(self, month_index=None):
        salaries = getattr(self, "player_salaries", {})
        income = sum(max(0, int(value)) for value in salaries.values())
        obligations = {
            str(name): max(0, int(value))
            for name, value in getattr(self, "player_salary_debt", {}).items()
            if str(name).strip() and int(value) > 0
        }
        for name, value in salaries.items():
            amount = int(value)
            if amount < 0:
                key = str(name)
                obligations[key] = obligations.get(key, 0) + abs(amount)
        self.gold = max(0, int(self.gold)) + income
        total_due = sum(obligations.values())
        paid_total = min(self.gold, total_due)
        funds = self.gold
        remaining = {}
        for name, due in obligations.items():
            paid = min(funds, due)
            funds -= paid
            unpaid = due - paid
            if unpaid > 0:
                remaining[name] = unpaid
        self.gold = funds
        self.player_salary_debt = remaining
        unpaid_total = sum(remaining.values())
        entries = []
        entries.extend(f"{name}: +{int(value):,}" for name, value in salaries.items() if int(value) > 0)
        entries.extend(f"{name}: -{abs(int(value)):,}" for name, value in salaries.items() if int(value) < 0)
        if income or total_due or paid_total:
            summary = f"Monthly salary income: {income:,} gold; salary payments and arrears paid: {paid_total:,} gold."
            if unpaid_total:
                summary += f" Outstanding salary debt: {unpaid_total:,} gold."
            if entries:
                summary += " Arrangements: " + "; ".join(entries) + "."
            self.add_journal(summary)
            if unpaid_total:
                self.toast_message(f"Paid {paid_total:,} gold in salaries. You still owe {unpaid_total:,}.", 4.5)
            elif total_due:
                self.toast_message(f"Salaries this month: {income:,} gold in, {paid_total:,} out.", 4.0)
            elif income:
                self.toast_message(f"Your salary has come: {income:,} gold.", 4.0)
        self.last_salary_month = month_index if month_index is not None else self.salary_month_index(self.world_time)

    def update(self, dt):
        if getattr(self, "boarding_open", False):
            self.update_boarding(dt)
            self.cannon_held[-1] = False
            self.cannon_held[1] = False
            return
        if (getattr(self, "mission_result_open", False) or getattr(self, "day_job_result_open", False)) and self.conversation is None:
            return
        if getattr(self, "menu_mode", None) == "game_over":
            self.update_sinking_visuals(dt)
            self.update_floating_debris(dt)
            return
        if self.docked_port or self.conversation:
            self.cannon_held[-1] = False
            self.cannon_held[1] = False
            return
        if getattr(self, "menu_mode", None) or getattr(self, "save_dialog_open", False):
            return
        self.play_next_scene()
        if self.conversation:
            return
        previous_game_day = int(self.world_time // SIMULATION_SECONDS_PER_GAME_DAY)
        previous_month = self.salary_month_index(self.world_time)
        self.world_time += dt
        current_game_day = int(self.world_time // SIMULATION_SECONDS_PER_GAME_DAY)
        if current_game_day > previous_game_day:
            self.dispatch_mission_trigger("day_passed", {"amount": current_game_day + 1})
        previous_week = previous_game_day // 7
        current_week = current_game_day // 7
        for _ in range(max(0, current_week - previous_week)):
            self.process_crew_weekly_wages()
            self.process_weekly_outfit_costs()
        current_month = self.salary_month_index(self.world_time)
        last_paid_month = int(getattr(self, "last_salary_month", previous_month))
        for month_index in range(last_paid_month + 1, current_month + 1):
            self.process_player_monthly_salary(month_index)
        self.update_active_day_job_deadlines()
        self.tend_day_jobs()
        self.update_day_job_boards(dt)
        self.player_recent_damage_timer = max(0.0, getattr(self, "player_recent_damage_timer", 0.0) - dt)
        self._mission_event_elapsed = getattr(self, "_mission_event_elapsed", 0.0) + dt
        if self._mission_event_elapsed >= 0.20:
            elapsed = self._mission_event_elapsed
            self._mission_event_elapsed = 0.0
            self.update_mission_events(elapsed)
            if self.conversation:
                self.cannon_held[-1] = False
                self.cannon_held[1] = False
                return
        self.update_sinking_visuals(dt)
        self.update_floating_debris(dt)
        self.update_trade_economy(dt)
        self.toast_time = max(0.0, self.toast_time - dt)
        self.mission_result_timer = max(0.0, self.mission_result_timer - dt)
        self.wind_angle = 24.0 + math.sin(self.world_time * 0.035) * 11.0
        self.wind_strength = 0.92 + math.sin(self.world_time * 0.06) * 0.08
        self._weather_base_wind = self.wind_strength
        self.update_weather(dt)
        wind_override = getattr(self, "mission_wind_override", None)
        if wind_override:
            wind_override["remaining"] = max(0.0, float(wind_override.get("remaining", 0.0)) - dt)
            if wind_override["remaining"] > 0.0:
                self.wind_angle = float(wind_override.get("angle", self.wind_angle)) % 360.0
                self.wind_strength = max(0.0, min(1.0, float(wind_override.get("strength", self.wind_strength))))
            else:
                self.mission_wind_override = None
        self._mission_script_elapsed = getattr(self, "_mission_script_elapsed", 0.0) + dt
        if self._mission_script_elapsed >= 0.20:
            elapsed = self._mission_script_elapsed
            self._mission_script_elapsed = 0.0
            self.watch_pursuit(elapsed)
            self.update_mission_script_conditions(elapsed)
            if self.conversation:
                self.cannon_held[-1] = False
                self.cannon_held[1] = False
                return

        self._npc_fleet_elapsed = getattr(self, "_npc_fleet_elapsed", 0.0) + dt
        if self._npc_fleet_elapsed >= 8.0:
            self._npc_fleet_elapsed = 0.0
            self.organise_npc_fleets()
            self.rebuild_npc_fleet_index(force=True)

        self._npc_attitude_elapsed = getattr(self, "_npc_attitude_elapsed", 0.0) + dt
        if self._npc_attitude_elapsed >= 1.0:
            self._npc_attitude_elapsed = 0.0
            self.refresh_npc_attitudes()

        self.rebuild_npc_fleet_index()

        self._fleet_command_elapsed = getattr(self, "_fleet_command_elapsed", 0.0) + dt
        if self._fleet_command_elapsed >= 0.20:
            elapsed = self._fleet_command_elapsed
            self._fleet_command_elapsed = 0.0
            self.update_fleet_commanders(elapsed)

        self.rebuild_npc_spatial_index()

        self._npc_target_elapsed = getattr(self, "_npc_target_elapsed", 0.0) + dt
        if self._npc_target_elapsed >= 0.20:
            self._npc_target_elapsed = 0.0
            self.assign_npc_battle_targets()
            self.assign_npc_boarding_and_rescue_targets()
        self._npc_search_elapsed = getattr(self, "_npc_search_elapsed", 0.0) + dt
        if self._npc_search_elapsed >= 6.0:
            self._npc_search_elapsed = 0.0
            self.send_out_searchers()

        self.rebuild_npc_target_lookup()
        self.update_pirates(dt)
        self.rebuild_npc_spatial_index()
        self.update_traffic_ships(dt)
        self.rebuild_npc_spatial_index()
        self.update_npc_battles(dt)
        self.update_port_defences(dt)
        self.resolve_ship_collisions(dt)
        self.update_projectiles(dt)
        if self.conversation:
            self.cannon_held[-1] = False
            self.cannon_held[1] = False
            return
        self.update_cannon_smoke(dt)
        self.update_cannon_impacts(dt)

        if self.conversation or self.page_is_open():
            self.cannon_held[-1] = False
            self.cannon_held[1] = False
            return
        if not self.player_sinking_active and not self.player_lost:
            self.update_player_cannons(dt)
            self.update_player_sailing(dt)
            self.work_on_jury_rig(dt)
        else:
            self.cannon_held[-1] = False
            self.cannon_held[1] = False
        self.update_fleet(dt)
        if not self.player_sinking_active and not self.player_lost:
            self.update_treasure_discovery()
            self.keep_lookout(dt)
            self.update_shipwreck_discovery()
