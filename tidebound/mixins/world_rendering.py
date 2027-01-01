from ..common import *
from .. import world_data as world_data_module
from ..graphics import Scene, Survey, Town
from ..ship_sprites import ShipSprites

LABEL_OFFSETS = ((0, 0), (0, -26), (0, 26), (-45, 0), (45, 0), (0, -50), (0, 50), (-70, -25), (70, -25))
NEUTRAL_TIMBER = ((66, 55, 43), (125, 102, 76), (184, 151, 107))
WAYPOINT_CAPTIONS = {"battlefield": "Battle waters", "treasure": "Treasure beach", "waypoint": "Next call", "lead": "Your next lead"}


class WorldRenderingMixin:
    """The sea and everything standing in it."""

    def open_scene(self):
        self.close_scene()
        self.scene = Scene(self.textures, SEA_COLOUR, (WORLD_WIDTH, WORLD_HEIGHT), self.land, world_data_module.LAND_TINTS)
        self.ship_sprites = ShipSprites()
        self.survey_terrain()
        self.scene.terrain.trace_coasts()

    def survey_terrain(self):
        land = [*self.land, *(site.polygon for site in self.treasure_sites if site.revealed)]
        self.scene.terrain.survey(Survey(
            {id(polygon): polygon for polygon in land}, {id(reef.polygon): reef.polygon for reef in self.reefs},
            {id(town): town for town in self.charted_towns()}, [(port.shore_x, port.shore_y) for port in self.ports],
            [(*island.centre, island.volcano * WORLD_SCALE) for island in self.islands if island.volcano],
        ))

    def close_scene(self):
        if getattr(self, "scene", None) is not None:
            self.scene.close()

    def charted_towns(self):
        """Town painters, rebuilt only for ports whose buildings or harbour have changed."""
        towns = {}
        for port in self.ports:
            settlement, harbour = self.port_settlements.get(port.name), self.harbour_layouts.get(port.name)
            key = (port.name, id(settlement), id(harbour), port.faction)
            towns[key] = self.scene.towns.get(key) or Town(settlement, harbour, self.harbour_timber(port.faction))
        self.scene.towns = towns
        return list(towns.values())

    @staticmethod
    def harbour_timber(faction):
        palettes = FACTION_VISUALS.get("HARBOUR_WOOD", {})
        palette = palettes.get(faction, palettes.get("default", NEUTRAL_TIMBER))
        return tuple(tuple(colour) for colour in palette)

    def world_point_visible(self, x, y, margin=120.0):
        width, height = self.screen.get_size()
        half_width = width / (2.0 * self.camera_zoom) + margin
        half_height = height / (2.0 * self.camera_zoom) + margin
        return abs(x - self.camera_x) <= half_width and abs(y - self.camera_y) <= half_height

    def draw_world(self):
        self.update_camera()
        self.survey_terrain()
        scene = self.scene
        frame_seconds = min(0.1, self.clock.get_time() / 1000.0)
        seconds = pygame.time.get_ticks() / 1000.0
        sea = self.WEATHER_PROFILES[self.weather_name]["sea"]
        view = (self.camera_x, self.camera_y, self.camera_zoom)

        scene.ocean.advance(frame_seconds, self.wind_angle, sea)
        scene.ocean.draw(self.screen, *view)
        scene.terrain.draw(self.screen, *view, seconds, self.clock.get_rawtime() / 1000.0)
        self.draw_building_damage()
        self.draw_treasure_features()
        self.draw_shipwrecks()
        self.draw_harbour_life(seconds)
        self.draw_volcano_smoke(seconds)
        self.update_vessel_wakes(self._wake_simulation_dt)
        self._wake_simulation_dt = 0.0
        scene.wakes.draw(self.screen, *view)
        self.draw_floating_debris()
        self.draw_vessels()
        scene.wakes.draw_spray(self.screen, self.world_to_screen, self.camera_zoom)
        self.draw_cannon_smoke()
        self.draw_cannonballs()
        self.draw_cannon_impacts()

        scene.atmosphere.advance(self.hour_of_day(), self.weather_name, frame_seconds, self.daylight_cycle)
        scene.atmosphere.apply(self.screen, *view, seconds)
        self.draw_weather_effects(seconds)

        self.draw_port_labels()
        self.draw_vessel_markers()
        self.draw_day_job_target()
        self.draw_mission_sites()
        self.draw_mission_waypoint()
        self.draw_world_labels()

    def draw_world_label(self, value, centre, font=None, text_color=(245, 229, 185), max_width=240, pennant=None, priority=1):
        """Queue a label. They are placed together, most important first, so that they never overlap."""
        self.scene.labels.append((priority, str(value), centre, font or self.tiny_font, text_color, max_width, pennant))

    def draw_world_labels(self):
        occupied = []
        bounds = self.screen.get_rect().inflate(-8, -8)
        for _, value, (x, y), font, colour, max_width, pennant in sorted(self.scene.labels, key=lambda label: label[0]):
            text = self.ui.lettering(font, value, colour, max_width)
            flag_room = 16 if pennant else 0
            plate = pygame.Rect(0, 0, text.get_width() + 16 + flag_room, text.get_height() + 6)
            for offset_x, offset_y in LABEL_OFFSETS:
                plate.center = (x + offset_x, y + offset_y)
                plate.clamp_ip(bounds)
                if plate.collidelist(occupied) < 0:
                    break
            else:
                continue
            occupied.append(plate.copy())
            self.ui.draw_tag(self.screen, plate)
            self.screen.blit(text, (plate.x + 8 + flag_room, plate.y + 3))
            if pennant:
                hoist = plate.x + 8
                pygame.draw.polygon(self.screen, pennant, [(hoist, plate.centery - 6), (hoist + 13, plate.centery), (hoist, plate.centery + 6)])
                pygame.draw.aalines(self.screen, self.ui.CREAM, True, [(hoist, plate.centery - 6), (hoist + 13, plate.centery), (hoist, plate.centery + 6)])
        self.scene.labels.clear()

    def draw_building_damage(self):
        """Shot scars on buildings, which change too often to be painted into the terrain."""
        if self.camera_zoom < 0.4:
            return
        for settlement in self.port_settlements.values():
            if not self.world_point_visible(*settlement["center"], 600.0):
                continue
            for building in settlement["buildings"]:
                for mark in building.get("damage_marks", ()):
                    x, y = self.world_to_screen(mark["x"], mark["y"])
                    angle = float(mark.get("angle", 0.0))
                    reach = 6 * self.camera_zoom
                    pygame.draw.circle(self.screen, (34, 26, 20), (x, y), max(1, round(2.4 * self.camera_zoom)))
                    for turn in (0.0, 2.2, 4.1):
                        pygame.draw.aaline(self.screen, (44, 34, 26), (x, y), (x + math.cos(angle + turn) * reach, y + math.sin(angle + turn) * reach))

    def draw_volcano_smoke(self, seconds):
        wind = math.cos(math.radians(self.wind_angle)), math.sin(math.radians(self.wind_angle))
        for volcano in self.scene.terrain.painter.volcanoes:
            if not self.world_point_visible(volcano.x, volcano.y, volcano.radius * 3.0):
                continue
            for index, (x, y, size, thickness) in enumerate(volcano.plume(seconds, wind)):
                pixels = max(8, round(size * self.camera_zoom / 8) * 8)
                cloud = self.scene.smoke_puff(index % 4, pixels, max(1, round(5 * thickness)))
                self.screen.blit(cloud, cloud.get_rect(center=self.world_to_screen(x, y)))

    def draw_harbour_life(self, seconds):
        """Flags by day and lamps by night."""
        lamps_lit = self.scene.atmosphere.darkness > 0.1
        for port in self.ports:
            if not self.world_point_visible(port.shore_x, port.shore_y, 900.0):
                continue
            self.draw_harbour_flag(port, seconds)
            if lamps_lit and port.faction != "Derelict":
                self.light_harbour(port)

    def draw_harbour_flag(self, port, seconds):
        zoom = self.camera_zoom
        axis_x, axis_y = self.harbour_layouts[port.name].axis
        foot = self.world_to_screen(port.shore_x - axis_x * 34, port.shore_y - axis_y * 34)
        height = max(20, round(44 * zoom))
        top = (foot[0], foot[1] - height)
        pygame.draw.line(self.screen, (38, 26, 18), foot, top, max(2, round(3 * zoom)))
        colour = FACTION_COLOURS.get(port.faction, (35, 30, 28))
        length, depth = max(15, round(30 * zoom)), max(9, round(18 * zoom))
        steps = 6
        ripple = [math.sin(seconds * 4.2 - step * 1.0 + port.x) * step * 0.35 * max(1.0, zoom) for step in range(steps + 1)]
        upper = [(top[0] + length * step / steps, top[1] + ripple[step]) for step in range(steps + 1)]
        lower = [(x, y + depth) for x, y in upper]
        pygame.draw.polygon(self.screen, colour, upper + lower[::-1])
        for step in range(steps):
            if ripple[step + 1] > ripple[step]:
                pygame.draw.polygon(self.screen, tuple(round(channel * 0.8) for channel in colour),
                                    [upper[step], upper[step + 1], lower[step + 1], lower[step]])
        pygame.draw.aalines(self.screen, (232, 214, 174), True, upper + lower[::-1])

    def light_harbour(self, port):
        atmosphere = self.scene.atmosphere
        zoom = max(0.6, self.camera_zoom)
        for x, y in self.harbour_layouts[port.name].heads:
            atmosphere.add_lamp(self.world_to_screen(x, y), 95 * zoom)
        settlement = self.port_settlements.get(port.name)
        if settlement:
            for building in settlement["buildings"][::3]:
                atmosphere.add_lamp(self.world_to_screen(*building["center"]), 54 * zoom)

    def draw_port_labels(self):
        for port in self.ports:
            if self.world_point_visible(port.x, port.y, 60.0):
                x, y = self.world_to_screen(port.x, port.y)
                self.draw_world_label(port.name, (x, y + round(42 * self.camera_zoom)), self.label_font, (255, 238, 200),
                                      max_width=230, pennant=FACTION_COLOURS.get(port.faction, (35, 30, 28)), priority=0)
        if self.camera_zoom >= 0.55:
            for reef in self.reefs:
                if self.world_point_visible(reef.center_x, reef.center_y, 0.0):
                    self.draw_world_label("Reef", self.world_to_screen(reef.center_x, reef.center_y), text_color=(255, 190, 158), priority=2)

    def draw_treasure_features(self):
        zoom = self.camera_zoom
        for site in self.treasure_sites:
            if not site.map_found and self.world_point_visible(site.bottle_x, site.bottle_y, 40.0):
                self.draw_bottle(site)
            if site.revealed and self.world_point_visible(site.chest_x, site.chest_y, 60.0):
                x, y = self.world_to_screen(site.chest_x, site.chest_y)
                size = max(5, round(9 * zoom))
                if site.dug:
                    pit = pygame.Rect(0, 0, size * 4, size * 3)
                    pit.center = (x, y)
                    pygame.draw.ellipse(self.screen, (92, 70, 44), pit)
                    pygame.draw.ellipse(self.screen, (52, 38, 26), pit.inflate(-size, -size))
                    chest = pygame.Rect(0, 0, size * 2, round(size * 1.3))
                    chest.center = (x, y)
                    pygame.draw.rect(self.screen, (112, 66, 34), chest, border_radius=2)
                    pygame.draw.rect(self.screen, (226, 178, 84), chest, max(1, round(2 * zoom)), border_radius=2)
                else:
                    width = max(2, round(5 * zoom))
                    pygame.draw.line(self.screen, (92, 26, 18), (x - size, y - size), (x + size, y + size), width)
                    pygame.draw.line(self.screen, (92, 26, 18), (x + size, y - size), (x - size, y + size), width)

    def draw_bottle(self, site):
        x, y = self.world_to_screen(site.bottle_x, site.bottle_y)
        y += round(math.sin(pygame.time.get_ticks() / 420.0) * 2)
        pygame.draw.ellipse(self.screen, (150, 206, 204), (x - 14, y - 4, 28, 13), 1)
        pygame.draw.ellipse(self.screen, (40, 84, 58), (x - 9, y - 4, 16, 9))
        pygame.draw.ellipse(self.screen, (122, 178, 132), (x - 7, y - 3, 8, 3))
        pygame.draw.line(self.screen, (40, 84, 58), (x + 6, y), (x + 11, y - 2), 3)
        pygame.draw.circle(self.screen, (206, 170, 116), (x + 12, y - 2), 2)
        if self.camera_zoom > 0.72:
            self.draw_world_label("A bottle", (x, y - 24), text_color=(214, 240, 208))

    def draw_shipwrecks(self):
        zoom = self.camera_zoom
        for site in self.shipwrecks:
            if not self.world_point_visible(site.x, site.y, 90.0):
                continue
            angle = math.radians(site.heading)
            cosine, sine = math.cos(angle) * 1.4, math.sin(angle) * 1.4

            def place(along, across):
                return self.world_to_screen(site.x + along * cosine - across * sine, site.y + along * sine + across * cosine)
            timber, rib = ((52, 40, 30), (112, 82, 52)) if site.discovered else ((44, 78, 84), (70, 112, 112))
            hull = [place(*point) for point in ((-42, -3), (-30, -13), (-4, -15), (20, -12), (40, -2), (26, 11), (2, 14), (-26, 12))]
            pygame.draw.polygon(self.screen, timber, hull)
            for along in range(-30, 34, 8):
                lean = 12 - abs(along) * 0.18
                pygame.draw.line(self.screen, rib, place(along, -lean), place(along + 3, lean), max(1, round(2.6 * zoom)))
            pygame.draw.line(self.screen, rib, place(-40, 0), place(38, 0), max(1, round(3 * zoom)))
            pygame.draw.line(self.screen, rib, place(-6, 4), place(16, 40), max(1, round(3.4 * zoom)))
            pygame.draw.aalines(self.screen, rib, True, hull)
            seconds = pygame.time.get_ticks() / 1000.0
            for index in range(8):
                swell = 0.5 + 0.5 * math.sin(seconds * 1.4 + index * 1.9)
                size = max(6, round((16 + 12 * swell) * zoom))
                puff = self.scene.wakes.puff(index % 4, size, max(1, round(5 * swell)))
                self.screen.blit(puff, puff.get_rect(center=place(math.cos(index * 0.785) * 44, math.sin(index * 0.785) * 18)))
            if site.discovered and zoom >= 0.52:
                x, y = self.world_to_screen(site.x, site.y)
                self.draw_world_label("Salvaged wreck" if site.fully_salvaged else "Wreck", (x, y - round(39 * zoom)), text_color=(236, 210, 164))

    def draw_mission_waypoint(self):
        target = self.mission_navigation_target() or self.treasure_navigation_target() or self.lead_navigation_target()
        if not target:
            return
        name, world_x, world_y, kind = target
        if not self.world_point_visible(world_x, world_y, 100.0):
            return
        x, y = self.world_to_screen(world_x, world_y)
        pulse = math.sin(pygame.time.get_ticks() / 380.0)
        radius = max(24, round(46 * self.camera_zoom)) + round(pulse * 4)
        colour = (255, 196, 96) if kind == "battlefield" else self.ui.GOLD
        box = pygame.Rect(0, 0, radius * 2, radius * 2)
        box.center = (x, y)
        for quarter in range(4):
            start = quarter * math.pi / 2 + pygame.time.get_ticks() / 2600.0
            pygame.draw.arc(self.screen, (30, 20, 12), box.inflate(2, 2), start, start + 0.95, 5)
            pygame.draw.arc(self.screen, colour, box, start, start + 0.95, 3)
        caption = WAYPOINT_CAPTIONS.get(kind, "Make for")
        self.draw_world_label(f"{caption}: {name}", (x, y - radius - 16), text_color=(255, 226, 160), max_width=290, priority=-1)
