from ..common import *
from ..graphics.wakes import Hull
from ..ship_rendering import ShipLook

SCORCH_MARKS = (
    (0.90, (-13.0, -5.0)),
    (0.70, (7.0, 6.0)),
    (0.70, (20.0, -2.0)),
    (0.43, (-3.0, 9.0)),
    (0.43, (25.0, 5.0)),
)


class VesselRenderingMixin:
    """Ships, their wakes and the mess they make of one another."""

    def ship_look(self, ship_type, faction="", player=False, allied=False, customisation=None, cannon_loadout=None, cannon_upgrade=0):
        """How a ship is painted. Only the player's ships and escorts show their fittings."""
        if player or allied:
            faction = "player" if player else "allied"
        else:
            faction, customisation, cannon_loadout, cannon_upgrade = faction or "pirate", None, None, 0
        return ShipLook.of(ship_type, faction, self.player_livery if player else 0, customisation, cannon_loadout, cannon_upgrade)

    def draw_ship(self, owner, look, x, y, heading, sail_setting=1.0, rowers=0, hull_ratio=1.0, hit_flash=0.0, sinking=None, damage_marks=()):
        """owner is whatever identifies the ship from one frame to the next."""
        sprites, scale = self.ship_sprites, WORLD_SHIP_RENDER_SCALE * self.camera_zoom
        seconds = pygame.time.get_ticks() / 1000.0
        trim = sprites.trim(owner, heading, self.wind_angle, min(0.1, self.clock.get_time() / 1000.0))
        key, sprite = sprites.dress(owner, look, trim, sail_setting, rowers, scale, seconds)
        if sinking:
            self.draw_foundering_ship(sprite, x, y, heading, sinking, look.ship_type)
        else:
            picture, shadow = sprites.turn(key, sprite, heading)
            centre = self.world_to_screen(x, y)
            drop = max(1, round(7 * self.camera_zoom))
            self.screen.blit(shadow, shadow.get_rect(center=(centre[0] + drop, centre[1] + round(drop * 1.25))))
            self.screen.blit(picture, picture.get_rect(center=centre))
        if not sinking or sinking["progress"] < 0.58:
            self.draw_ship_damage(x, y, heading, hull_ratio, damage_marks)
        if hit_flash > 0.0:
            glow = self.scene.atmosphere.glow(max(12, round(34 * self.camera_zoom)), (255, 190, 104), 6)
            self.screen.blit(glow, glow.get_rect(center=self.world_to_screen(x, y)), special_flags=pygame.BLEND_RGB_ADD)

    def draw_foundering_ship(self, sprite, x, y, heading, sinking, ship_type):
        sprite, x, y, heading = self.founder(sprite, x, y, heading, sinking, ship_type)
        picture = pygame.transform.rotozoom(sprite, -heading, 1.0)
        picture.set_alpha(max(0, round(255 * min(1.0, 1.0 - max(0.0, sinking["progress"] - 0.72) * 2.6))))
        self.screen.blit(picture, picture.get_rect(center=self.world_to_screen(x, y)))

    def founder(self, sprite, x, y, heading, sinking, ship_type):
        """Shrink, list and flood a ship on her way to the bottom."""
        progress, elapsed, direction = sinking["progress"], sinking["elapsed"], sinking["direction"]
        sprite = pygame.transform.smoothscale(sprite, (
            max(6, round(sprite.get_width() * (1.0 - 0.43 * progress))),
            max(6, round(sprite.get_height() * (1.0 - 0.29 * progress))),
        ))
        flooded = max(0.0, min(1.0, (progress - 0.10) / 0.82))
        if flooded:
            width, height = sprite.get_size()
            waterline = [
                (flooded * width + math.sin(elapsed * 2.4 + step * 1.17) * height * 0.05, height * step / 6)
                for step in range(7)
            ]
            flood = pygame.Surface(sprite.get_size(), pygame.SRCALPHA)
            flood.fill((255, 255, 255, 255))
            pygame.draw.polygon(flood, (70, 120, 140, round(255 - 215 * flooded)), [(0, 0), *waterline, (0, height)])
            sprite.blit(flood, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        list_amount = min(1.0, progress / 0.78)
        wobble = math.sin(elapsed * 3.1) * 7.0 * (1.0 - progress * 0.72)
        heading += direction * (5.0 + 67.0 * list_amount + wobble) + sinking["spin"] * elapsed * 0.32 * progress
        drift = elapsed * (0.10 + progress * 0.12)
        x += sinking["drift"][0] * drift + direction * progress * 5.0
        y += sinking["drift"][1] * drift + progress * 7.0
        self.draw_sinking_water(x, y, elapsed, progress, ship_type)
        return sprite, x, y, heading

    def draw_sinking_water(self, x, y, elapsed, progress, ship_type):
        length = SHIP_CLASSES.get(ship_type, SHIP_CLASSES["Sloop"])["length"]
        reach = max(9.0, length * self.camera_zoom * WORLD_SHIP_RENDER_SCALE * 0.42)
        sx, sy = self.world_to_screen(x, y)
        for index in range(14):
            angle = elapsed * 0.7 + index * 2.399
            distance = reach * (0.35 + 0.65 * ((index * 0.37 + elapsed * 0.22) % 1.0)) * (0.7 + progress)
            size = max(4, round(reach * (0.30 + 0.24 * math.sin(elapsed * 1.7 + index))))
            puff = self.scene.wakes.puff(index % 4, size, max(1, round(7 * min(1.0, progress * 3.0))))
            self.screen.blit(puff, (sx + math.cos(angle) * distance - size / 2, sy + math.sin(angle) * distance * 0.7 - size / 2))

    def draw_ship_damage(self, x, y, heading, hull_ratio, damage_marks):
        """Shot holes stay where they struck; scorching spreads as the hull fails."""
        if hull_ratio >= 0.90 and not damage_marks:
            return
        angle = math.radians(heading)
        cosine, sine = math.cos(angle), math.sin(angle)
        scale = WORLD_SHIP_RENDER_SCALE

        def place(local_x, local_y):
            return self.world_to_screen(x + (cosine * local_x - sine * local_y) * scale,
                                        y + (sine * local_x + cosine * local_y) * scale)
        for threshold, spot in SCORCH_MARKS:
            if hull_ratio < threshold:
                radius = max(1, round(3.4 * self.camera_zoom * scale))
                pygame.draw.circle(self.screen, (66, 40, 28), place(*spot), radius + 1)
                pygame.draw.circle(self.screen, (24, 18, 16), place(*spot), radius)
        for mark in (damage_marks or ())[-18:]:
            local_x, local_y = float(mark.get("x", 0.0)), float(mark.get("y", 0.0))
            crack, length = float(mark.get("angle", 0.0)), float(mark.get("length", 10.0))
            hole = place(local_x, local_y)
            pygame.draw.line(self.screen, (44, 28, 20), hole,
                             place(local_x + math.cos(crack) * length, local_y + math.sin(crack) * length),
                             max(1, round(1.4 * self.camera_zoom)))
            pygame.draw.circle(self.screen, (20, 15, 13), hole,
                               max(1, round(float(mark.get("size", 3.0)) * self.camera_zoom * scale)))

    def draw_vessel(self, vessel, allied=False, faction=""):
        sinking = None
        if getattr(vessel, "sinking", False):
            sinking = self.sinking_state(vessel.sink_elapsed / NPC_SINK_DURATION, vessel.sink_elapsed, vessel, "sink", vessel.vx, vessel.vy)
        disabled = self.ship_is_disabled(vessel)
        rowing = getattr(vessel, "npc_oars_deployed", False) and not disabled
        self.draw_ship(
            id(vessel), self.vessel_look(vessel, faction, allied), vessel.x, vessel.y, vessel.heading,
            sail_setting=0.0 if getattr(vessel, "berth_port", "") or getattr(vessel, "left_at_anchor", False) else 0.4 if disabled else 1.0,
            rowers=ship_rower_count(vessel.ship_type, getattr(vessel, "crew", None)) if rowing else 0,
            hull_ratio=vessel.hull / max(1.0, vessel.max_hull), hit_flash=getattr(vessel, "hit_flash", 0.0),
            sinking=sinking, damage_marks=getattr(vessel, "damage_marks", ()),
        )

    def vessel_look(self, vessel, faction="", allied=False):
        return self.ship_look(
            vessel.ship_type, faction, allied=allied, customisation=getattr(vessel, "customisation", None),
            cannon_loadout=getattr(vessel, "cannon_loadout", None), cannon_upgrade=(getattr(vessel, "upgrades", None) or {}).get("cannons", 0),
        )

    @staticmethod
    def sinking_state(progress, elapsed, owner, prefix, vx, vy):
        return {
            "progress": max(0.0, min(1.0, progress)),
            "elapsed": elapsed,
            "direction": getattr(owner, f"{prefix}_list_direction", getattr(owner, f"{prefix}_direction", 1.0)),
            "spin": getattr(owner, f"{prefix}_spin", 0.0),
            "drift": (getattr(owner, f"{prefix}_drift_x", vx), getattr(owner, f"{prefix}_drift_y", vy)),
        }

    def draw_flagship(self):
        if self.player_lost and not self.player_sinking_active:
            return
        sinking = None
        if self.player_sinking_active:
            sinking = self.sinking_state(self.player_sink_elapsed / PLAYER_SINK_DURATION, self.player_sink_elapsed,
                                         self, "player_sink", self.ship_vx, self.ship_vy)
        rowing = self.oars_deployed and not sinking and not self.ship_is_disabled(self)
        self.draw_ship(
            "flagship", self.flagship_look(), self.ship_x, self.ship_y, self.ship_heading,
            sail_setting=0.0 if self.docked_port else self.sail_setting,
            rowers=self.player_ship_stats()["rowers"] if rowing else 0,
            hull_ratio=self.player_hull / max(1.0, self.player_max_hull), hit_flash=self.player_hit_flash, sinking=sinking,
            damage_marks=self.player_damage_marks,
        )

    def flagship_look(self, **changes):
        appearance = {"ship_type": self.current_ship, "customisation": self.ship_customisation, "cannon_loadout": self.cannon_loadout,
                      "cannon_upgrade": self.upgrades.get("cannons", 0)}
        return self.ship_look(player=True, **{**appearance, **changes})

    def vessels_in_view(self):
        """Yield (vessel, kind) for every ship but the player's that needs drawing."""
        groups = (("fleet", self.fleet), ("traffic", self.traffic_ships), ("pirate", self.pirates))
        for kind, vessels in groups:
            for vessel in vessels:
                if kind == "fleet" and getattr(vessel, "parked_port", ""):
                    continue
                afloat = vessel.hull > 0 and not getattr(vessel, "dead", False)
                if (afloat or getattr(vessel, "sinking", False)) and self.world_point_visible(vessel.x, vessel.y, 240.0):
                    yield vessel, kind

    def draw_vessels(self):
        self.ship_sprites.begin_frame(self.camera_zoom)
        for vessel, kind in self.vessels_in_view():
            faction = vessel.role if kind == "traffic" else getattr(vessel, "faction", "") if kind == "pirate" else ""
            self.draw_vessel(vessel, allied=kind == "fleet", faction=faction)
            if self.scene.atmosphere.darkness > 0.1 and not getattr(vessel, "sinking", False):
                self.light_stern_lantern(vessel.x, vessel.y, vessel.heading, vessel.ship_type)
        self.draw_flagship()
        if not self.player_sinking_active and not self.player_lost:
            self.light_stern_lantern(self.ship_x, self.ship_y, self.ship_heading, self.current_ship)

    def light_stern_lantern(self, x, y, heading, ship_type):
        angle = math.radians(heading)
        reach = SHIP_CLASSES[ship_type]["length"] * WORLD_SHIP_RENDER_SCALE * 0.44
        stern = self.world_to_screen(x - math.cos(angle) * reach, y - math.sin(angle) * reach)
        self.scene.atmosphere.add_lamp(stern, 38 * max(0.6, self.camera_zoom))

    def draw_vessel_markers(self):
        """Names, hull bars and warnings, drawn over the lighting so they always read."""
        for vessel, kind in self.vessels_in_view():
            if getattr(vessel, "sinking", False):
                continue
            sx, sy = self.world_to_screen(vessel.x, vessel.y)
            disabled = self.ship_is_disabled(vessel)
            hunted = kind == "pirate" and bool(vessel.objective_target)
            clearance = max(22, round(34 * self.camera_zoom))
            if disabled:
                self.draw_disabled_marker(sx, sy)
            elif hunted:
                self.draw_quarry_marker((sx, sy), max(20, round(34 * self.camera_zoom)))
            if kind != "traffic" or vessel.hull < vessel.max_hull:
                self.draw_hull_bar(sx, sy - clearance, vessel.hull / max(1.0, vessel.max_hull), kind)
            if vessel.has("bounty"):
                self.draw_bounty_marker((sx, sy - clearance - 34))
            if kind != "fleet" and not hunted and not vessel.has("bounty") and self.camera_zoom <= (0.72 if kind == "pirate" else 0.82):
                continue
            name = vessel.name
            if disabled:
                name += " · disabled"
            elif kind == "traffic":
                name += f" · {vessel.role}"
            elif getattr(vessel, "bounty_reward", 0):
                name += f" · {vessel.bounty_reward:,} gold"
            elif getattr(vessel, "mission_support_for", ""):
                name += " · sailing with you"
            colour = (255, 200, 170) if disabled else {"fleet": (208, 238, 216), "traffic": (236, 228, 200), "pirate": (255, 196, 148)}[kind]
            self.draw_world_label(name, (sx, sy - clearance - 15), text_color=colour)
        if self.ship_is_disabled(self) and not self.player_lost:
            self.draw_disabled_marker(*self.world_to_screen(self.ship_x, self.ship_y))
        selected = self.selected_vessel_is_available()
        if selected is not None:
            outline = self.polygon_to_screen(self.vessel_hull_polygon(selected))
            pygame.draw.aalines(self.screen, self.ui.GOLD, True, outline)

    def draw_hull_bar(self, x, y, fraction, kind):
        width = max(24, round(42 * self.camera_zoom * WORLD_SHIP_RENDER_SCALE))
        bar = pygame.Rect(x - width // 2, y, width, 5)
        pygame.draw.rect(self.screen, (24, 16, 12), bar, border_radius=2)
        filled = pygame.Rect(bar.x + 1, bar.y + 1, round((width - 2) * max(0.0, min(1.0, fraction))), 3)
        pygame.draw.rect(self.screen, (178, 54, 40) if kind == "pirate" else (104, 170, 118), filled, border_radius=1)

    def draw_bounty_marker(self, centre):
        """A gold piece with a skull on it, over any ship with a price on her."""
        x, y = centre
        pygame.draw.circle(self.screen, (38, 24, 12), (x, y), 12)
        pygame.draw.circle(self.screen, (222, 176, 82), (x, y), 11)
        pygame.draw.circle(self.screen, (152, 106, 40), (x, y), 9, 1)
        pygame.draw.circle(self.screen, (54, 34, 18), (x, y - 1), 5)
        pygame.draw.rect(self.screen, (54, 34, 18), (x - 3, y + 2, 7, 4))
        for side in (-2, 2):
            pygame.draw.circle(self.screen, (222, 176, 82), (x + side, y - 1), 1)
        for tooth in (-1, 1):
            pygame.draw.line(self.screen, (222, 176, 82), (x + tooth, y + 3), (x + tooth, y + 5))

    def draw_quarry_marker(self, centre, radius):
        for quarter in range(4):
            start = quarter * math.pi / 2 + math.pi / 4 - 0.38
            box = pygame.Rect(0, 0, radius * 2, radius * 2)
            box.center = centre
            pygame.draw.arc(self.screen, (246, 178, 84), box, start, start + 0.76, 3)

    def draw_disabled_marker(self, x, y):
        centre = (x + max(13, round(18 * self.camera_zoom)), y - max(10, round(16 * self.camera_zoom)))
        pygame.draw.circle(self.screen, (33, 22, 20), centre, 11)
        pygame.draw.circle(self.screen, (170, 49, 36), centre, 9)
        mark = self.tiny_font.render("!", True, (255, 236, 208))
        self.screen.blit(mark, mark.get_rect(center=centre))

    def update_vessel_wakes(self, elapsed):
        afloat = not self.docked_port and not self.player_sinking_active and not self.player_lost
        hulls = [self.hull_in_water("flagship", self.ship_x, self.ship_y, self.ship_heading, self.ship_vx, self.ship_vy, self.current_ship, afloat)]
        hulls += [
            self.hull_in_water(id(vessel), vessel.x, vessel.y, vessel.heading, vessel.vx, vessel.vy, vessel.ship_type, not getattr(vessel, "berth_port", ""))
            for vessel, _ in self.vessels_in_view() if not getattr(vessel, "sinking", False)
        ]
        self.scene.wakes.advance(hulls, elapsed, min(0.1, self.clock.get_time() / 1000.0))

    @staticmethod
    def hull_in_water(key, x, y, heading, vx, vy, ship_type, under_way):
        stats = SHIP_CLASSES.get(ship_type, SHIP_CLASSES["Sloop"])
        return Hull(key, x, y, heading, math.hypot(vx, vy), stats["length"] * WORLD_SHIP_RENDER_SCALE,
                    stats["beam"] * WORLD_SHIP_RENDER_SCALE, stats.get("speed", 180.0), under_way)

    def draw_floating_debris(self):
        for piece in self.floating_debris:
            if not self.world_point_visible(piece["x"], piece["y"], 60.0):
                continue
            centre = pygame.Vector2(self.world_to_screen(piece["x"], piece["y"]))
            fade = min(1.0, max(0.0, piece.get("life", 0.0) / 12.0))
            angle = float(piece.get("angle", 0.0))
            along = pygame.Vector2(math.cos(angle), math.sin(angle)) * max(3.0, float(piece.get("length", 15.0)) * self.camera_zoom) * 0.5
            across = pygame.Vector2(-math.sin(angle), math.cos(angle)) * max(2.0, float(piece.get("width", 5.0)) * self.camera_zoom) * 0.4
            shape = piece.get("shape", "sail" if piece.get("cloth") else "plank")
            face, edge = {
                "sail": ((196, 188, 162), (126, 118, 98)), "mast": ((116, 80, 50), (60, 42, 28)),
            }.get(shape, ((150, 106, 66), (84, 58, 38)))
            sea = (38, 92, 108)
            face, edge = (tuple(round(water + (tone - water) * fade) for water, tone in zip(sea, colour)) for colour in (face, edge))
            if shape == "sail":
                outline = [centre - along, centre + along * 0.9 - across, centre + along * 0.6 + across * 1.3, centre - along * 0.6 + across * 0.5]
            else:
                outline = [centre - along - across, centre + along - across * 0.7, centre + along + across, centre - along + across * 0.7]
            pygame.draw.polygon(self.screen, face, outline)
            pygame.draw.aalines(self.screen, edge, True, outline)

    def draw_cannon_smoke(self):
        for puff in self.cannon_smoke:
            if not self.world_point_visible(puff["x"], puff["y"], 80.0):
                continue
            life = max(0.0, min(1.0, puff["life"] / max(0.01, puff["max_life"])))
            centre = self.world_to_screen(puff["x"], puff["y"])
            size = max(10, round(puff["radius"] * (3.1 + 1.6 * (1.0 - life)) * self.camera_zoom)) // 4 * 4
            strength = round(8 * life)
            if strength:
                cloud = self.scene.smoke_puff(int(puff["max_life"] * 1000) % 4, size, strength)
                self.screen.blit(cloud, cloud.get_rect(center=centre))
            if life > 0.86:
                flash = self.scene.atmosphere.glow(max(8, size // 4 * 4), (255, 170, 72), 7)
                self.screen.blit(flash, flash.get_rect(center=centre), special_flags=pygame.BLEND_RGB_ADD)

    def draw_cannonballs(self):
        for ball in self.projectiles:
            if not self.world_point_visible(ball.x, ball.y, 40.0):
                continue
            x, y = self.world_to_screen(ball.x, ball.y)
            radius = max(2, round(3.4 * self.camera_zoom))
            tail = self.world_to_screen(ball.x - ball.vx * 0.05, ball.y - ball.vy * 0.05)
            pygame.draw.aaline(self.screen, (190, 196, 190), tail, (x, y))
            pygame.draw.circle(self.screen, (8, 40, 52), (x + radius * 2, y + radius * 3), radius)
            pygame.draw.circle(self.screen, (24, 22, 22), (x, y), radius)
            pygame.draw.circle(self.screen, (122, 116, 106), (x - radius // 3, y - radius // 3), max(1, radius // 3))

    def draw_cannon_impacts(self):
        for mark in self.ground_damage_marks:
            if self.world_point_visible(mark["x"], mark["y"], 35.0):
                centre, radius = self.world_to_screen(mark["x"], mark["y"]), max(2, round(mark["size"] * self.camera_zoom))
                pygame.draw.circle(self.screen, (72, 58, 42), centre, radius)
                pygame.draw.circle(self.screen, (40, 32, 26), centre, max(1, round(radius * 0.6)))
        for impact in self.cannon_impacts:
            if not self.world_point_visible(impact["x"], impact["y"], 70.0):
                continue
            life = max(0.0, min(1.0, impact["life"] / max(0.01, impact["max_life"])))
            centre = self.world_to_screen(impact["x"], impact["y"])
            radius = max(3, round(impact["radius"] * self.camera_zoom))
            if impact["kind"] == "splash":
                plume = self.scene.wakes.puff(int(impact["x"]) % 4, max(6, radius * 2), max(1, round(10 * life)))
                self.screen.blit(plume, plume.get_rect(center=centre))
                continue
            splinter = (226, 188, 126) if impact["kind"] == "ship" else (176, 152, 110)
            for shard in range(9):
                angle = shard * 2.399 + impact["x"]
                reach = radius * (0.6 + (shard % 3) * 0.4)
                tip = (centre[0] + math.cos(angle) * reach, centre[1] + math.sin(angle) * reach)
                root = (centre[0] + math.cos(angle) * reach * (1.0 - 0.45 * life), centre[1] + math.sin(angle) * reach * (1.0 - 0.45 * life))
                pygame.draw.line(self.screen, splinter, root, tip, max(1, round(1.6 * self.camera_zoom)))
            if impact["kind"] == "ship" and life > 0.55:
                flash = self.scene.atmosphere.glow(max(10, radius * 2 // 4 * 4), (255, 176, 84), 6)
                self.screen.blit(flash, flash.get_rect(center=centre), special_flags=pygame.BLEND_RGB_ADD)
