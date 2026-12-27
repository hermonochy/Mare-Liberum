import threading

from .common import *
from .audio import AudioEngine
from .harbour_geometry import harbour_layout, position_port_anchor
from .settlements import build_port_settlements
from .island_features import build_island_features
from .mixins import (
    BoardingMixin, AutopilotMixin, NavigationMixin, TreasureMixin, MissionMixin, MissionEventsMixin, DayJobsMixin, ShipyardFleetMixin, ControlsMixin,
    VesselsMixin, CameraMixin, RenderingMixin, TrafficRoutesMixin, TrafficMixin, SaveLoadMixin, DiplomacyMixin, ReefsMixin, ShipwreckMixin, TradeMixin, PortMenuMixin, WeatherMixin,
)


class Game(
    BoardingMixin, AutopilotMixin, NavigationMixin, TreasureMixin, MissionMixin, MissionEventsMixin, DayJobsMixin, ShipyardFleetMixin, ControlsMixin,
    VesselsMixin, CameraMixin, RenderingMixin, TrafficRoutesMixin, TrafficMixin, SaveLoadMixin, DiplomacyMixin, ReefsMixin, ShipwreckMixin, TradeMixin, PortMenuMixin, WeatherMixin,
):
    @property
    def gold(self):
        return self._gold

    @gold.setter
    def gold(self, value):
        try:
            self._gold = max(0, int(round(float(value))))
        except (TypeError, ValueError, OverflowError):
            self._gold = 0

    def _draw_loading_screen(self):
        width, height = self.screen.get_size()
        size = (width, height)
        if getattr(self, "_loading_background_source", None) is not None:
            if getattr(self, "_loading_background_size", None) != size:
                self._loading_background_scaled = pygame.transform.smoothscale(self._loading_background_source, size)
                self._loading_background_size = size
            self.screen.blit(self._loading_background_scaled, (0, 0))
            if getattr(self, "_loading_overlay_size", None) != size:
                self._loading_overlay = pygame.Surface(size, pygame.SRCALPHA)
                self._loading_overlay.fill((5, 20, 27, 112))
                self._loading_overlay_size = size
            self.screen.blit(self._loading_overlay, (0, 0))
        else:
            self.screen.fill(SEA_COLOUR)
        panel_width = min(760, max(300, width - 44))
        panel_height = min(286, max(220, height - 44))
        panel = pygame.Rect((width - panel_width) // 2, (height - panel_height) // 2,
                            panel_width, panel_height)
        frame = panel.inflate(16, 16)
        pygame.draw.rect(self.screen, (25, 20, 16), frame, border_radius=10)
        pygame.draw.rect(self.screen, (76, 49, 29), frame, 3, border_radius=10)
        pygame.draw.rect(self.screen, (224, 207, 163), panel, border_radius=7)
        pygame.draw.rect(self.screen, (145, 104, 66), panel, 3, border_radius=7)
        inset = panel.inflate(-12, -12)
        pygame.draw.rect(self.screen, (239, 224, 188), inset, 1, border_radius=5)
        heading = fit_text_surface(self.big_font, "MARE LIBERUM", (75, 43, 27), panel.width - 50, 60)
        self.screen.blit(heading, heading.get_rect(center=(panel.centerx, panel.y + 62)))
        motto = fit_text_surface(self.small_font, f"A CAPTAIN'S CHRONICLE OF {getattr(self, 'world_name', '') or ACTIVE_WORLD_NAME}".upper(),
                                 (111, 77, 47), panel.width - 70, 25)
        self.screen.blit(motto, motto.get_rect(center=(panel.centerx, panel.y + 99)))
        pygame.draw.line(self.screen, (154, 116, 74), (panel.x + 34, panel.y + 124),
                         (panel.right - 34, panel.y + 124), 2)
        status_text = getattr(self, "_startup_status", "Preparing your voyage...")
        status = fit_text_surface(self.small_font, status_text, (72, 53, 36), panel.width - 70, 30)
        self.screen.blit(status, status.get_rect(center=(panel.centerx, panel.y + 157)))
        bar_width = min(480, panel.width - 86)
        bar_rect = pygame.Rect(panel.centerx - bar_width // 2, panel.y + 197, bar_width, 12)
        pygame.draw.rect(self.screen, (190, 171, 134), bar_rect, border_radius=6)
        pygame.draw.rect(self.screen, (139, 102, 66), bar_rect, 1, border_radius=6)
        segment_width = max(48, bar_width // 4)
        travel = bar_width + segment_width
        offset = (pygame.time.get_ticks() // 9) % travel - segment_width
        segment = pygame.Rect(bar_rect.x + offset, bar_rect.y + 2,
                              segment_width, bar_rect.height - 4).clip(bar_rect)
        if segment.width > 0:
            pygame.draw.rect(self.screen, (116, 75, 43), segment, border_radius=4)
        footer = fit_text_surface(self.tiny_font, "THE CHARTS ARE BEING LAID AND THE FLEET MUSTERED",
                                  (117, 88, 57), panel.width - 70, 20)
        self.screen.blit(footer, footer.get_rect(center=(panel.centerx, panel.bottom - 27)))
        pygame.display.flip()

    def __init__(self):
        if not pygame.get_init():
            pygame.init()
        display_surface = pygame.display.get_surface() if pygame.display.get_init() else None
        pygame.display.set_caption("Mare Liberum")
        if display_surface is None:
            self.screen = pygame.display.set_mode(GAME_WINDOW_SIZE, pygame.RESIZABLE)
        else:
            self.screen = display_surface
        self.clock = getattr(self, "clock", None) or pygame.time.Clock()
        self.audio = getattr(self, "audio", None)
        self._loading_background_source = None
        self._loading_background_scaled = None
        self._loading_background_size = None
        self._loading_overlay = None
        self._loading_overlay_size = None
        self._menu_overlay = None
        self._menu_overlay_size = None
        menu_art = PROJECT_ROOT / "assets" / "loading_caribbean.jpg"
        if menu_art.exists():
            try:
                self._loading_background_source = pygame.image.load(str(menu_art)).convert()
            except pygame.error:
                self._loading_background_source = None
        self.load_user_settings()
        self.apply_text_scale()
        self.running = True
        self._startup_status = "Preparing your voyage..."
        self._startup_error = None
        self._world_state_ready = False
        self._new_voyage_preinitialised = False
        self.world_id = ""
        self.world_name = ""
        self.menu_mode = "main"
        self.menu_selection = 0
        self.menu_scroll = 0
        self.load_return_mode = "main"
        self.save_dialog_open = False
        self.save_dialog_return_to_pause = False
        self.save_name_input = ""
        self.world_selection_worlds = []
        self.world_selection_action = "new"
        self.pending_load_world_record = None
        self.load_return_selection = 0
        self.menu_error = ""
        self.settings_return_mode = "main"
        self.guide_return_mode = "main"
        self.guide_page_index = 0
        self.guide_scroll = 0

    def _initialise_selected_world(self):
        self._world_state_ready = False
        self._startup_error = None
        self.menu_error = ""
        self._startup_status = "Opening the admiralty charts..."
        self._loading_background_scaled = None
        self._loading_background_size = None
        self._loading_overlay = None
        self._loading_overlay_size = None
        self._draw_loading_screen()
        worker = threading.Thread(target=self._initialise_world_state, name="MareLiberumInitialisation", daemon=True)
        worker.start()
        while worker.is_alive():
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                elif event.type == getattr(pygame, "VIDEORESIZE", -1):
                    current_surface = pygame.display.get_surface()
                    if current_surface is not None:
                        self.screen = current_surface
            if self.running:
                self._draw_loading_screen()
            self.clock.tick(GAME_TARGET_FPS)
        worker.join()
        pygame.event.pump()
        if self._startup_error is not None:
            self.menu_mode = "main"
            self.menu_selection = 0
            self.menu_error = f"Unable to prepare {self.world_name}: {self._startup_error}"
            self._world_state_ready = False
            self._new_voyage_preinitialised = False
            return False
        self._world_state_ready = True
        self._new_voyage_preinitialised = True
        return self.running

    def _draw_menu_background(self):
        width, height = self.screen.get_size()
        if self._loading_background_source is not None:
            size = (width, height)
            if self._loading_background_size != size:
                self._loading_background_scaled = pygame.transform.smoothscale(self._loading_background_source, size)
                self._loading_background_size = size
            self.screen.blit(self._loading_background_scaled, (0, 0))
            if self._menu_overlay_size != size:
                self._menu_overlay = pygame.Surface(size, pygame.SRCALPHA)
                self._menu_overlay.fill((5, 18, 23, 135))
                self._menu_overlay_size = size
            self.screen.blit(self._menu_overlay, (0, 0))
        else:
            self.screen.fill((28, 48, 55))

    def _initialise_world_state(self):
        try:
            if self.audio is None:
                self.audio = AudioEngine(PROJECT_ROOT / "assets" / "audio")
            self.apply_audio_settings()
            self._startup_status = "Preparing the winds and fitting out your ship..."
            self.rng = random.Random(STARTING_RANDOM_SEED)
            self.initialise_weather()
            self.world_time = 0.0
            self.simulation_speed = 1.0
            self.requested_simulation_speed = 1.0
            self.combat_speed_override_timer = 0.0
            self.player_recent_damage_timer = 0.0
            self.camera_zoom = STARTING_CAMERA_ZOOM
            self.camera_x = STARTING_SHIP_POSITION[0]
            self.camera_y = STARTING_SHIP_POSITION[1]
            self.camera_follow = True
            self.world_map_open = False
            self.world_map_zoom = 1.0
            self.world_map_pan_x = 0.0
            self.world_map_pan_y = 0.0
            self.world_map_dragging = False
            self.world_map_drag_last = (0, 0)
            self.world_map_sort_mode = "faction"
            self.world_map_sort_menu_open = False
            self.world_map_chart_rect = None
            self.world_map_sort_selector_rect = None
            self.world_map_sort_option_rects = {}
            self.world_map_sort_menu_rect = None
            self.world_map_port_list_rects = {}
            self.camera_dragging = False
            self.camera_drag_last = (0, 0)
            self.autopilot_port_name = None
            self.autopilot_target_point = None
            self.autopilot_previous_oars = None
            self.autopilot_course_heading = STARTING_SHIP_HEADING
            self.autopilot_last_port_click = None
            self.toast = STARTING_TOAST
            self.toast_time = 6.0
            self.message_log = [STARTING_TOAST] if STARTING_TOAST else []
            self.message_log_scroll = 0
            self.show_help = bool(getattr(self, "show_help", DEFAULT_SHOW_HELP))
            self.journal_open = False
            self.treasure_chart_open = False
            self.treasure_chart_selected_id = None
            self.treasure_chart_scroll = 0
            self.treasure_chart_visible_rows = 5
            self.treasure_chart_row_rects = []
            self.treasure_chart_plot_rect = None
            self.treasure_chart_clear_rect = None
            self.treasure_chart_close_rect = None
            self.treasure_navigation_id = None
            self.treasure_navigation_point = None
            self.relics = []
            self.unique_items = []
            self.conversation = None
            self.dialogue_speaker = "Harbourmaster"
            self.docked_port = STARTING_PORT_NAME
            self.player_berth_slot = PORT_BERTH_CENTER_SLOT
            self.last_docked_port_slot = PORT_BERTH_CENTER_SLOT
            self.near_port = None
            self.ship_x, self.ship_y = STARTING_SHIP_POSITION
            self.ship_heading = STARTING_SHIP_HEADING
            self.ship_vx = 0.0
            self.ship_vy = 0.0
            self.sail_setting = STARTING_SAIL_SETTING
            self.oars_deployed = False
            self.wind_angle = STARTING_WIND[0]
            self.wind_strength = STARTING_WIND[1]
            self.current_ship = STARTING_SHIP_CLASS
            self.player_crew = normalise_ship_crew(self.current_ship, None)
            self.player_crew_morale = 65.0
            self.player_crew_loyalty = 65.0
            self.crew_wage_debt = 0
            self.outfit_cost_debt = 0
            self.player_salaries = {}
            self.player_salary_debt = {}
            self.last_salary_month = self.salary_month_index(self.world_time)
            self.ship_quality = roll_ship_quality(self.rng)
            self.player_ship_name = STARTING_SHIP_NAME
            self.used_ship_names = {STARTING_SHIP_NAME}
            self.player_livery = STARTING_SHIP_LIVERY
            self.ship_customisation = default_ship_customisation()
            self.ship_surface_cache = {}
            self.upgrades = dict(STARTING_SHIP_UPGRADES)
            self.cannon_loadout = default_cannon_loadout(self.current_ship, self.ship_customisation["cannon_type"], self.upgrades["cannons"])
            self.player_max_hull = self.player_ship_stats()["hull"]
            self.player_hull = self.player_max_hull
            self.player_disabled = False
            self.player_disabled_heading = None
            self.autopilot_repair_target = None
            self.autopilot_boarding_target = None
            self.player_hit_flash = 0.0
            self.player_damage_marks = []
            self.player_sinking_active = False
            self.player_sink_elapsed = 0.0
            self.player_lost = False
            self.floating_debris = []
            self.fleet = []
            self.selected_vessel = None
            self.fleet_serial = 1
            self.fleet_order = STARTING_FLEET_ORDER
            self.fleet_focus_target = None
            self.shipyard_open = False
            self.shipyard_tab = 0
            self.shipyard_selection = 0
            self.ship_rename_mode = False
            self.ship_name_input = ""
            self.shipyard_tabs = list(SHIPYARD_TABS)
            self.gold = STARTING_GOLD
            self.combat_kills = 0
            self.combat_rating = 0.0
            self.cannon_held = {-1: False, 1: False}
            self.cannon_first_volley_fired = {-1: False, 1: False}
            self.cannon_battery_timers = {-1: [], 1: []}
            self.cannon_battery_rates = {-1: [], 1: []}
            self.chaser_cooldowns = {"bow": 0.0, "stern": 0.0}
            self.chaser_held = {"bow": False, "stern": False}
            self.projectiles = []
            self.cannon_smoke = []
            self.journal = list(STARTING_JOURNAL)
            self._startup_status = f"Charting {ACTIVE_WORLD_NAME} coastlines..."
            self.land = [list(map(tuple, polygon)) for polygon in BASE_LAND_POLYGONS]
            self.ports = [Port(*data) for data in STARTING_PORT_DATA]
            self.add_regional_islands_and_ports()
            self.treasure_sites = [TreasureSite(*data) for data in STARTING_TREASURE_DATA]
            self.add_scattered_cays()
            self.add_faction_ports()
            self.add_reefs()
            self.expand_world_layout(WORLD_SCALE)
            self._startup_status = "Preparing islands, shoals and anchorages..."
            self.island_features = build_island_features(self.land)
            for port in self.ports:
                position_port_anchor(port)
                if any(point_in_polygon((port.x, port.y), polygon) for polygon in self.land):
                    raise ValueError(f"Port {port.name} was placed on land.")
            self._startup_status = "Laying out harbours and settlements..."
            self.harbour_layouts = {port.name: harbour_layout(port, PORT_BERTH_COUNT, PORT_BERTH_SPACING, self.land) for port in self.ports}
            self.harbour_wall_polygons = [polygon for layout in self.harbour_layouts.values() for polygon in layout["collision_polygons"]]
            self.position_treasure_bottles()
            self.port_settlements = build_port_settlements(self.ports, self.land)
            self.shipwrecks = self.create_shipwreck_sites()
            for site in self.treasure_sites:
                site.trees = self.make_tree_positions_for_polygon(site.polygon, 7)
            self.ports_by_name = {port.name: port for port in self.ports}
            self.port_greetings = dict(PORT_GREETING_TEXT)
            for port in self.ports:
                self.port_greetings.setdefault(port.name, f"The harbour office at {port.name} smells of tar, salt, and damp ledgers. A clerk looks up as you enter.")
                self.port_greetings[port.name] += f" The harbour flies the colours of the {port.faction}."
            self.news_by_port = {}
            for port in self.ports:
                if bool((getattr(port, "services", {}) or {}).get("harbour_news", False)):
                    self.news_by_port[port.name] = PORT_NEWS_TEXT.get(
                        port.name,
                        f"Word from {port.region}: merchant captains report strange sails, missing cargoes, and unfamiliar agents asking after old charts.",
                    )
            self._startup_status = "Loading voyages and world events..."
            self.missions = load_missions(MISSION_DIR)
            self.mission_events = load_mission_events(MISSION_DIR)
            for mission in self.missions:
                if mission.battlefield_x is not None:
                    mission.battlefield_x *= WORLD_SCALE
                if mission.battlefield_y is not None:
                    mission.battlefield_y *= WORLD_SCALE
            self.mission_states = {mission.mission_id: "available" for mission in self.missions}
            self.active_mission_id = None
            self.mission_origin_port = ""
            self.mission_fleet_action_serial = 0
            self.mission_kills = 0
            self.mission_waypoint_index = 0
            self.mission_returning = False
            self.mission_completion_started = False
            self.mission_fleet_spawned = False
            self.mission_result_title = ""
            self.mission_result_reward = 0
            self.mission_script_reward_mission_id = None
            self.mission_script_reward_total = 0
            self.mission_result_timer = 0.0
            self.mission_result_open = False
            self.initialise_mission_events()
            self.initialise_day_jobs()
            self._startup_status = "Mustering ships and crews..."
            self.pirates = [PirateShip(*args, **kwargs) for args, kwargs in INITIAL_PIRATE_DATA]
            for pirate in self.pirates:
                if not pirate.faction:
                    pirate.faction = FACTION_SETTINGS["PIRATE_FACTION"]
                pirate.quality = roll_ship_quality(self.rng)
                pirate.cannon_type = roll_npc_cannon_type(self.rng, pirate.ship_type, FACTION_SETTINGS["PIRATE_FACTION"])
                pirate.max_hull = max(1, int(round(pirate.max_hull * ship_hull_quality(pirate.quality))))
                pirate.hull = min(pirate.max_hull, max(1, int(round(pirate.hull * ship_hull_quality(pirate.quality)))))
            self.reinforcement_number = 1
            self.reinforcement_timer = self.pirate_reinforcement_interval()
            self.pirate_collision_notice_timer = 0.0
            self.ship_collision_notice_timer = 0.0
            self.port_defence_cooldowns = {port.name: self.rng.uniform(0.0, 0.8) for port in self.ports}
            self.port_defence_notice_timer = 0.0
            self.npc_battle_notice_timer = 0.0
            self.commander_records = {}
            self.commander_fleets = {}
            self.commander_ledger_open = False
            self.commander_ledger_scroll = 0
            self.initialise_diplomacy()
            self.traffic_ships = []
            self.traffic_spawn_timer = INITIAL_TRAFFIC_SPAWN_INTERVAL
            self.traffic_serial = 1
            self.initialise_traffic_ships(INITIAL_TRAFFIC_COUNT)
            self.last_docked_port = self.docked_port or DEFAULT_STARTING_PORT
            self.menu_mode = "main"
            self.menu_selection = 0
            self.menu_scroll = 0
            self.load_return_mode = "main"
            self.save_dialog_open = False
            self.save_dialog_return_to_pause = False
            self.save_name_input = ""
            self._startup_status = "Stocking the harbours and preparing the ledgers..."
            self.initialise_trade_economy()
            self.initialise_boarding()
            self.initialise_port_menu()

        except BaseException as error:
            self._startup_error = error

    def expand_world_layout(self, factor):
        factor = float(factor)
        self.land = [[(x * factor, y * factor) for x, y in polygon] for polygon in self.land]
        for port in self.ports:
            port.x *= factor
            port.y *= factor
            port.shore_x *= factor
            port.shore_y *= factor
        for reef in getattr(self, "reefs", []):
            reef.polygon = [(x * factor, y * factor) for x, y in reef.polygon]
            reef.center_x *= factor
            reef.center_y *= factor
            reef.radius_x *= factor
            reef.radius_y *= factor
            reef.bounds = (min(x for x, _ in reef.polygon), min(y for _, y in reef.polygon),
                           max(x for x, _ in reef.polygon), max(y for _, y in reef.polygon))
        for site in self.treasure_sites:
            site.polygon = [(x * factor, y * factor) for x, y in site.polygon]
            site.chest_x *= factor
            site.chest_y *= factor
            site.bottle_x *= factor
            site.bottle_y *= factor
        self.ship_x *= factor
        self.ship_y *= factor
        self.camera_x *= factor
        self.camera_y *= factor
        starting_port_name = str(STARTING_PORT_NAME or DEFAULT_STARTING_PORT)
        starting_port = next((port for port in self.ports if port.name == starting_port_name), None)
        if starting_port is not None:
            self.ship_x, self.ship_y = self.harbour_berth_position(starting_port, self.player_berth_slot)
            self.ship_heading = float(starting_port.exit_heading) % 360.0
            self.autopilot_course_heading = self.ship_heading
            self.camera_x, self.camera_y = self.ship_x, self.ship_y

    def make_regional_island_polygon(self, cx, cy, index, size_profile=None, size_scale=1.0):
        settings = WORLD_GENERATION["regional_island"]
        shape_rng = random.Random(int(settings["seed"]) + index * int(settings["seed_stride"]))
        vertex_count = shape_rng.randint(*settings["vertex_count"])
        rotation = shape_rng.uniform(*settings["rotation"])
        profile = size_profile or settings["size_classes"][index % len(settings["size_classes"])]
        rx = shape_rng.uniform(profile[0], profile[1]) * float(size_scale)
        ry = shape_rng.uniform(profile[2], profile[3]) * float(size_scale)
        points = []
        for point_index in range(vertex_count):
            angle = rotation + math.tau * point_index / vertex_count
            broad_coast = 1.0 + settings["broad_coast_amplitude"] * math.sin(
                angle * settings["broad_coast_frequency"] + shape_rng.uniform(*settings["rotation_jitter"])
            )
            small_bays = 1.0 + shape_rng.uniform(*settings["small_bays_range"])
            spur = settings["spur_amplitude"] * math.sin(
                angle * settings["spur_frequency"] + index * settings["spur_index_phase"]
            )
            cove_angle = rotation + math.tau * ((index * settings["cove_index_stride"]) % vertex_count) / vertex_count
            angle_delta = abs((angle - cove_angle + math.pi) % math.tau - math.pi)
            cove_notch = settings["cove_notch_amplitude"] * math.exp(
                -0.5 * (angle_delta / settings["cove_notch_width"]) ** 2
            )
            variation = max(settings["minimum_variation"], broad_coast * small_bays + spur - cove_notch)
            points.append((cx + math.cos(angle) * rx * variation, cy + math.sin(angle) * ry * variation))
        return points

    def make_megaisland_polygon(self, cx, cy, rx, ry, index):
        shape_rng = random.Random(8419 + index * 187)
        vertex_count = shape_rng.randint(22, 30)
        rotation = shape_rng.uniform(-0.12, 0.12)
        points = []
        for point_index in range(vertex_count):
            angle = rotation + math.tau * point_index / vertex_count
            broad_coast = 1.0 + 0.10 * math.sin(angle * 2.0 + index * 0.7)
            bays = 1.0 + shape_rng.uniform(-0.09, 0.09)
            long_inlets = 0.06 * math.sin(angle * 5.0 + index)
            cove_angle = rotation + math.tau * ((index * 11) % vertex_count) / vertex_count
            angle_delta = abs((angle - cove_angle + math.pi) % math.tau - math.pi)
            cove_notch = 0.25 * math.exp(-0.5 * (angle_delta / 0.19) ** 2)
            factor = max(0.70, broad_coast * bays + long_inlets - cove_notch)
            points.append((cx + math.cos(angle) * rx * factor,
                           cy + math.sin(angle) * ry * factor))
        return points

    @staticmethod
    def port_coast_point(polygon, cx, cy, bearing_degrees):
        angle = math.radians(bearing_degrees)
        dx, dy = math.cos(angle), math.sin(angle)
        nearest_distance = None
        shoreline = None
        for index, (edge_x, edge_y) in enumerate(polygon):
            next_x, next_y = polygon[(index + 1) % len(polygon)]
            edge_dx = next_x - edge_x
            edge_dy = next_y - edge_y
            denominator = dx * edge_dy - dy * edge_dx
            if abs(denominator) < 1e-9:
                continue
            offset_x = edge_x - cx
            offset_y = edge_y - cy
            distance = (offset_x * edge_dy - offset_y * edge_dx) / denominator
            edge_amount = (offset_x * dy - offset_y * dx) / denominator
            if distance < 0.0 or edge_amount < -1e-8 or edge_amount > 1.0 + 1e-8:
                continue
            if nearest_distance is None or distance < nearest_distance:
                nearest_distance = distance
                shoreline = (cx + dx * distance, cy + dy * distance)
        if shoreline is None:
            shoreline = max(
                polygon,
                key=lambda point: (point[0] - cx) * dx + (point[1] - cy) * dy,
            )
        return shoreline[0], shoreline[1], dx, dy

    def add_regional_islands_and_ports(self):
        """Create a varied archipelago: giant, medium and substantial single-port islands."""
        regional_rows = {row[0]: row for row in REGIONAL_PORT_DATA}
        faction_rows = {row[0]: row for row in FACTION_PORT_DATA}
        grouped_names = set()

        for index, group in enumerate(MULTI_PORT_ISLAND_GROUPS):
            cx, cy = group["center"]
            rx, ry = group["radius"]
            polygon = group.get("outline") or self.make_megaisland_polygon(cx, cy, rx, ry, index)
            self.land.append(polygon)
            for port_name, bearing in group["ports"]:
                if port_name in regional_rows:
                    _, _, _, region, description = regional_rows[port_name]
                    faction = REGIONAL_PORT_FACTIONS.get(port_name, FACTION_SETTINGS["DEFAULT_FACTION"])
                elif port_name in faction_rows:
                    _, _, _, region, description, faction = faction_rows[port_name]
                else:
                    continue
                shore_x, shore_y, dx, dy = self.port_coast_point(polygon, cx, cy, bearing)
                harbour_length = float(WORLD_GENERATION["regional_port_harbour_length"])
                berth_x = shore_x + dx * harbour_length
                berth_y = shore_y + dy * harbour_length
                self.ports.append(Port(
                    port_name, berth_x, berth_y, shore_x, shore_y,
                    float(bearing) % 360.0, description, region, faction,
                ))
                grouped_names.add(port_name)

        for index, (name, cx, cy, region, description) in enumerate(REGIONAL_PORT_DATA):
            if name in grouped_names:
                continue
            layout = SINGLE_PORT_LAYOUT.get(name, {})
            size_profile = WORLD_GENERATION["abandoned_islands"]["size_profile"] if layout.get("abandoned") else None
            polygon = layout.get("outline") or self.make_regional_island_polygon(
                cx, cy, index, size_profile=size_profile, size_scale=layout.get("size_scale", 1.0)
            )
            self.land.append(polygon)
            bearing = float(layout.get("bearing", (index * 137.508) % 360.0))
            shore_x, shore_y, dx, dy = self.port_coast_point(polygon, cx, cy, bearing)
            harbour_length = float(WORLD_GENERATION["regional_port_harbour_length"])
            berth_x = shore_x + dx * harbour_length
            berth_y = shore_y + dy * harbour_length
            faction = REGIONAL_PORT_FACTIONS.get(name, FACTION_SETTINGS["DEFAULT_FACTION"])
            self.ports.append(
                Port(name, berth_x, berth_y, shore_x, shore_y, bearing % 360.0, description, region, faction)
            )

    def make_scattered_cay_polygon(self, cx, cy, index):
        shape_rng = random.Random(42137 + index * 613)
        vertex_count = shape_rng.randint(7, 11)
        rotation = shape_rng.uniform(0.0, math.tau)
        rx = shape_rng.uniform(62.0, 118.0)
        ry = shape_rng.uniform(48.0, 91.0)
        points = []
        for point_index in range(vertex_count):
            angle = rotation + math.tau * point_index / vertex_count
            variation = shape_rng.uniform(0.76, 1.22)
            variation += 0.08 * math.sin(angle * 3.0 + index)
            points.append((cx + math.cos(angle) * rx * variation, cy + math.sin(angle) * ry * variation))
        return points

    def add_faction_ports(self):
        """Place extra faction strongholds without obstructing existing port approaches."""
        anchor_offset = float(HARBOUR_GEOMETRY["HARBOUR_BERTH_ANCHOR_DISTANCE"]) / WORLD_SCALE
        anchor_clearance = 35.0
        generation = WORLD_GENERATION["faction_ports"]
        grouped_names = {
            str(port_ref[0])
            for group in MULTI_PORT_ISLAND_GROUPS
            for port_ref in group.get("ports", [])
            if isinstance(port_ref, (list, tuple)) and port_ref
        }
        skip_grouped = set(generation.get("skip_grouped_ports", [])) | grouped_names
        for index, (name, anchor_x, anchor_y, region, description, faction) in enumerate(FACTION_PORT_DATA):
            if name in skip_grouped:
                continue
            layout = SINGLE_PORT_LAYOUT.get(name, {})
            bearing = float(layout.get("bearing", ((100 + index) * 137.508) % 360.0))
            placement_rng = random.Random(9900 + index * 137)
            accepted = None
            for attempt in range(900):
                cx = anchor_x + placement_rng.uniform(-650.0, 650.0)
                cy = anchor_y + placement_rng.uniform(-500.0, 500.0)
                base_width = WORLD_WIDTH / WORLD_SCALE
                base_height = WORLD_HEIGHT / WORLD_SCALE
                if not (350.0 < cx < base_width - 350.0 and 350.0 < cy < base_height - 350.0):
                    continue
                polygon = self.make_regional_island_polygon(cx, cy, 100 + index)
                if any(point_in_polygon((cx, cy), existing) or nearest_polygon_edge(cx, cy, existing)[1] < 520.0 for existing in self.land):
                    continue
                if any(math.hypot(cx - port.x, cy - port.y) < 900.0 for port in self.ports):
                    continue
                if any(point_in_polygon((cx, cy), site.polygon) or nearest_polygon_edge(cx, cy, site.polygon)[1] < 420.0 for site in self.treasure_sites):
                    continue
                obstructs_existing_port = False
                for port in self.ports:
                    dx = float(port.x) - float(port.shore_x)
                    dy = float(port.y) - float(port.shore_y)
                    length = max(1.0, math.hypot(dx, dy))
                    anchor = (
                        float(port.shore_x) + dx / length * anchor_offset,
                        float(port.shore_y) + dy / length * anchor_offset,
                    )
                    if (point_in_polygon(anchor, polygon)
                            or nearest_polygon_edge(anchor[0], anchor[1], polygon)[1] < anchor_clearance):
                        obstructs_existing_port = True
                        break
                if obstructs_existing_port:
                    continue
                shore_x, shore_y, dx, dy = self.port_coast_point(polygon, cx, cy, bearing)
                new_anchor = (shore_x + dx * anchor_offset, shore_y + dy * anchor_offset)
                if any(
                    point_in_polygon(new_anchor, existing)
                    or nearest_polygon_edge(new_anchor[0], new_anchor[1], existing)[1] < anchor_clearance
                    for existing in self.land
                ):
                    continue
                if (point_in_polygon(new_anchor, polygon)
                        or nearest_polygon_edge(new_anchor[0], new_anchor[1], polygon)[1] < anchor_clearance):
                    continue
                accepted = (polygon, cx, cy, shore_x, shore_y, dx, dy)
                break
            if accepted is None:
                continue
            polygon, cx, cy, shore_x, shore_y, dx, dy = accepted
            self.land.append(polygon)
            harbour_length = float(WORLD_GENERATION["faction_ports"]["harbour_length"])
            berth_x = shore_x + dx * harbour_length
            berth_y = shore_y + dy * harbour_length
            self.ports.append(Port(name, berth_x, berth_y, shore_x, shore_y, bearing % 360.0, description, region, faction))

    def add_scattered_cays(self):
        cay_rng = random.Random(86420)
        placed = 0
        for anchor_index, (anchor_x, anchor_y) in enumerate(SCATTERED_CAY_ANCHORS):
            accepted = None
            authored_outline = SCATTERED_CAY_OUTLINES.get(str(anchor_index))
            if authored_outline:
                accepted = authored_outline
                if any(point_in_polygon((anchor_x, anchor_y), existing) for existing in self.land):
                    accepted = None
                if accepted is not None:
                    self.land.append(accepted)
                    placed += 1
                    continue
            for attempt in range(80):
                cx = anchor_x + cay_rng.uniform(-340.0, 340.0)
                cy = anchor_y + cay_rng.uniform(-300.0, 300.0)
                polygon = SCATTERED_CAY_OUTLINES.get(str(anchor_index)) or self.make_scattered_cay_polygon(cx, cy, anchor_index)
                if any(point_in_polygon((cx, cy), existing) for existing in self.land):
                    continue
                clear_of_land = True
                for existing in self.land:
                    _, edge_distance = nearest_polygon_edge(cx, cy, existing)
                    if edge_distance < 360.0:
                        clear_of_land = False
                        break
                if not clear_of_land:
                    continue
                if any(math.hypot(cx - port.x, cy - port.y) < 720.0 for port in self.ports):
                    continue
                if any(point_in_polygon((cx, cy), site.polygon) or nearest_polygon_edge(cx, cy, site.polygon)[1] < 340.0 for site in self.treasure_sites):
                    continue
                accepted = polygon
                break
            if accepted is not None:
                self.land.append(accepted)
                placed += 1
        self.scattered_cay_count = placed

    def make_tree_positions_for_polygon(self, polygon, count):
        positions = []
        min_x = min(point[0] for point in polygon)
        max_x = max(point[0] for point in polygon)
        min_y = min(point[1] for point in polygon)
        max_y = max(point[1] for point in polygon)
        attempts = 0
        while len(positions) < count and attempts < count * 40:
            attempts += 1
            point = (self.rng.uniform(min_x, max_x), self.rng.uniform(min_y, max_y))
            if point_in_polygon(point, polygon):
                positions.append(point)
        return positions

    def collision_land_polygons(self):
        revealed = tuple(id(site.polygon) for site in self.treasure_sites if site.revealed)
        walls = getattr(self, "harbour_wall_polygons", [])
        key = (id(self.land), len(self.land), revealed, id(walls), len(walls))
        if getattr(self, "_collision_land_cache_key", None) != key:
            self._collision_land_cache_key = key
            self._collision_land_cache = list(self.land) + [site.polygon for site in self.treasure_sites if site.revealed] + list(walls)
            entries = [(polygon, polygon_bounds(polygon)) for polygon in self._collision_land_cache]
            cell_size = 1000.0
            grid = {}
            for entry in entries:
                min_x, min_y, max_x, max_y = entry[1]
                for cell_x in range(math.floor(min_x / cell_size), math.floor(max_x / cell_size) + 1):
                    for cell_y in range(math.floor(min_y / cell_size), math.floor(max_y / cell_size) + 1):
                        grid.setdefault((cell_x, cell_y), []).append(entry)
            self._collision_land_entries = entries
            self._collision_land_entry_order = {id(entry[0]): index for index, entry in enumerate(entries)}
            self._collision_land_grid = grid
            self._collision_land_grid_size = cell_size
        return self._collision_land_cache

    def collision_land_candidates(self, x, y, radius):
        self.collision_land_polygons()
        grid = getattr(self, "_collision_land_grid", {})
        cell_size = getattr(self, "_collision_land_grid_size", 1000.0)
        min_x = math.floor((x - radius) / cell_size)
        max_x = math.floor((x + radius) / cell_size)
        min_y = math.floor((y - radius) / cell_size)
        max_y = math.floor((y + radius) / cell_size)
        seen = set()
        candidates = []
        for cell_x in range(min_x, max_x + 1):
            for cell_y in range(min_y, max_y + 1):
                for entry in grid.get((cell_x, cell_y), ()):
                    identity = id(entry[0])
                    if identity not in seen:
                        seen.add(identity)
                        candidates.append(entry)
        order = getattr(self, "_collision_land_entry_order", {})
        candidates.sort(key=lambda entry: order.get(id(entry[0]), 0))
        return candidates

    def resolve_ship_land_collision(self, x, y, vx, vy, radius):
        return resolve_land_collision(x, y, vx, vy, radius, self.collision_land_candidates(x, y, radius))

    def update_audio_frame(self, frame_dt):
        if getattr(self, "menu_mode", None) == "game_over":
            docked = False
            speed = 0.0
        else:
            docked = bool(self.docked_port)
            speed = math.hypot(self.ship_vx, self.ship_vy)
        nearest_harbour = min((math.hypot(self.ship_x - port.x, self.ship_y - port.y) for port in self.ports), default=None)
        self.audio.update(
            max(0.0, float(frame_dt)), docked=docked, near_port_distance=nearest_harbour,
            speed=speed, wind_strength=self.wind_strength,
        )

    def advance_simulation(self, frame_dt):
        if not getattr(self, "_world_state_ready", False):
            self._wake_simulation_dt = 0.0
            return
        frame_dt = max(0.0, float(frame_dt))
        simulation_elapsed = 0.0
        if self.menu_mode == "game_over":
            self.update(frame_dt)
            simulation_elapsed += frame_dt
        elif (
            not self.menu_mode
            and not getattr(self, "save_dialog_open", False)
            and self.docked_port
            and not self.conversation
            and not getattr(self, "mission_result_open", False)
            and not getattr(self, "day_job_result_open", False)
        ):
            self._docked_mission_check_elapsed = getattr(self, "_docked_mission_check_elapsed", 0.0) + frame_dt
            if self._docked_mission_check_elapsed >= 0.20:
                self._docked_mission_check_elapsed = 0.0
                self.update_ambient_missions(0.0)
                if not self.conversation and hasattr(self, "update_mission_script_conditions"):
                    self.update_mission_script_conditions(0.0)
        elif not self.menu_mode and not getattr(self, "save_dialog_open", False) and not self.docked_port and not self.conversation:
            self._docked_mission_check_elapsed = 0.0
            remaining_real = frame_dt
            while remaining_real > 1e-9:
                auto_combat_slowdown = bool(getattr(self, "auto_slowdown_under_attack", True))
                under_attack = auto_combat_slowdown and self.player_under_attack()
                if under_attack:
                    self.combat_speed_override_timer = 3.0
                elif not auto_combat_slowdown:
                    self.combat_speed_override_timer = 0.0
                active_speed = 1.0 if auto_combat_slowdown and self.combat_speed_override_timer > 0.0 else max(
                    1.0, min(16.0, float(self.requested_simulation_speed))
                )
                self.simulation_speed = active_speed
                max_step = GAME_FRAME_TIME_LIMIT * min(4.0, math.sqrt(active_speed))
                simulation_step = min(remaining_real * active_speed, max_step)
                self.update(simulation_step)
                simulation_elapsed += simulation_step
                consumed_real = simulation_step / active_speed
                remaining_real = max(0.0, remaining_real - consumed_real)
                if auto_combat_slowdown and self.player_under_attack():
                    self.combat_speed_override_timer = 3.0
                    self.simulation_speed = 1.0
                elif auto_combat_slowdown and self.combat_speed_override_timer > 0.0:
                    self.combat_speed_override_timer = max(0.0, self.combat_speed_override_timer - consumed_real)
                    self.simulation_speed = 1.0 if self.combat_speed_override_timer > 0.0 else self.requested_simulation_speed
                elif not auto_combat_slowdown:
                    self.combat_speed_override_timer = 0.0
                    self.simulation_speed = self.requested_simulation_speed
        self._wake_simulation_dt = simulation_elapsed
        if not self.docked_port and not self.menu_mode and not self.conversation:
            self.process_navigation_tasks()
        self.update_audio_frame(frame_dt)

    def run(self):
        while self.running:
            dt = min(self.clock.tick(GAME_TARGET_FPS) / 1000.0, GAME_FRAME_TIME_LIMIT)
            for event in pygame.event.get():
                self.handle_event(event)
            self.advance_simulation(dt)
            self.draw()
        if self.audio is not None:
            self.audio.close()
        pygame.quit()
        sys.exit()
