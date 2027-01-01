from ..common import *


class ReefsMixin:
    """Static navigational hazards with readable chart markings and NPC avoidance."""

    def reef_clear_at(self, x, y, clearance=75.0):
        for reef in getattr(self, "reefs", []):
            min_x, min_y, max_x, max_y = reef.bounds
            if x < min_x - clearance or x > max_x + clearance or y < min_y - clearance or y > max_y + clearance:
                continue
            if point_in_polygon((x, y), reef.polygon):
                return False
            _, edge_distance = nearest_polygon_edge(x, y, reef.polygon)
            if edge_distance < clearance:
                return False
        return True

    def find_safe_water_position(self, x, y, clearance=100.0, max_radius=1700.0):
        land_polygons = self.collision_land_polygons()

        def safe(px, py):
            if not (80.0 < px < WORLD_WIDTH - 80.0 and 80.0 < py < WORLD_HEIGHT - 80.0):
                return False
            if not self.reef_clear_at(px, py, clearance):
                return False
            for polygon in land_polygons:
                if point_in_polygon((px, py), polygon):
                    return False
                if is_near_polygon_edge(px, py, polygon, 65.0):
                    return False
            return True

        if safe(x, y):
            return x, y
        for radius in range(100, int(max_radius) + 1, 90):
            for step in range(32):
                angle = math.tau * step / 32.0
                px = x + math.cos(angle) * radius
                py = y + math.sin(angle) * radius
                if safe(px, py):
                    return px, py
        return None

    def reef_contact(self, x, y, ship_radius=30.0):
        for reef in getattr(self, "reefs", []):
            min_x, min_y, max_x, max_y = reef.bounds
            if x < min_x - ship_radius or x > max_x + ship_radius or y < min_y - ship_radius or y > max_y + ship_radius:
                continue
            if point_in_polygon((x, y), reef.polygon):
                return reef
            _, edge_distance = nearest_polygon_edge(x, y, reef.polygon)
            if edge_distance <= ship_radius:
                return reef
        return None

    def apply_reef_damage(self, vessel, dt, kind="npc", ship_radius=30.0):
        if kind == "player" and self.in_boat():
            return False
        x = self.ship_x if kind == "player" else vessel.x
        y = self.ship_y if kind == "player" else vessel.y
        reef = self.reef_contact(x, y, ship_radius)
        if reef is None:
            return False
        speed = (math.hypot(self.ship_vx, self.ship_vy) if kind == "player"
                 else math.hypot(getattr(vessel, "vx", 0.0), getattr(vessel, "vy", 0.0)))
        if kind == "player":
            damage_rate = 1.1 + min(speed, 210.0) * 0.010
            damage = damage_rate * dt
            self.player_hull = max(0.0, self.player_hull - damage)
            if damage >= 0.5:
                self.record_crew_casualties(None, damage, flagship=True)
            self.update_ship_disabled_state(self)
            self.player_hit_flash = max(getattr(self, "player_hit_flash", 0.0), 0.12)
            self.hear_grounding(0.55)
            self.reef_damage_notice_timer = max(0.0, self.reef_damage_notice_timer - dt)
            if self.reef_damage_notice_timer <= 0.0:
                self.toast_message(f"Coral under the keel. You are on {reef.name}.", 2.5)
                self.reef_damage_notice_timer = 2.2
                self.dispatch_mission_trigger("reef_struck", {"name": reef.name, "hull_percent": 100.0 * self.player_hull / max(1, self.player_max_hull)})
            if self.player_hull <= 0:
                self.player_sunk()
            return True

        max_hull = max(1.0, float(getattr(vessel, "max_hull", 1)))
        if max_hull <= 12:
            damage_rate = 0.10 + min(speed, 145.0) * 0.0015
        else:
            damage_rate = 0.55 + min(speed, 210.0) * 0.0045
        before = getattr(vessel, "hull", 0)
        vessel.hull = max(0.0, before - damage_rate * dt)
        self.update_ship_disabled_state(vessel)
        if before > 0 and vessel.hull <= 0:
            self.record_commander_ship_loss(vessel, f"the reef at {reef.name}")
            self.start_ship_sinking(vessel, f"the reef at {reef.name}")
            if isinstance(vessel, PirateShip):
                self.register_pirate_beaten(vessel, by_player=False)
                self.add_journal(f"{vessel.name} struck {reef.name} and is sinking.")
            elif vessel in getattr(self, "traffic_ships", []):
                self.add_journal(f"{vessel.name} struck {reef.name} and is sinking.")
            else:
                self.toast_message(f"{getattr(vessel, 'name', 'An escort')} has struck {reef.name} and is sinking.", 3.0)
        return True
