from ..common import *
from ..ship_sprites import OAR_SECONDS

SPEED_OF_SOUND = 3000.0
EARSHOT = 3200.0
GUNS_DULL_BEYOND = 1500.0
STEREO_WIDTH = 1300.0
MOST_GUNS_HEARD = 5
QUIET_PAGES = frozenset({"game_over"})


class SoundMixin:
    """What the captain can hear, and from which side."""

    def initialise_sound(self):
        self._sound_timers = {"creak": 4.0, "luff": 2.0, "gull": 5.0, "oar": 0.0, "ground": 0.0}
        self._sound_last_page = self._sound_last_choice = None
        self._sound_last_gold = self.gold
        self._sound_last_canvas = self.sail_setting
        self._sound_last_flash = 0.0
        self._sound_last_port = self.docked_port

    def hear(self, name, x, y, volume=0.6, reach=EARSHOT, delay=0.0):
        """Play something that happened at a point on the sea, as it reaches the flagship."""
        dx, distance = x - self.ship_x, math.hypot(x - self.ship_x, y - self.ship_y)
        if self.audio is None or distance >= reach:
            return
        self.audio.play(name, volume * (1.0 - distance / reach) ** 1.5, clamp(dx / STEREO_WIDTH, -0.8, 0.8), delay + distance / SPEED_OF_SOUND)

    def hear_guns(self, x, y, count=1, volume=0.4):
        """A broadside is heard as the guns in it, a little apart. Distant ones lose their crack."""
        distance = math.hypot(x - self.ship_x, y - self.ship_y)
        heard = min(MOST_GUNS_HEARD, max(1, count))
        sharpness = clamp(1.0 - distance / GUNS_DULL_BEYOND, 0.0, 1.0)
        at = 0.0
        for _ in range(heard):
            each = volume / heard ** 0.35
            if sharpness > 0.0:
                self.hear("cannon_fire", x, y, each * (0.35 + 0.65 * sharpness), GUNS_DULL_BEYOND, at)
            if sharpness < 0.8:
                self.hear("cannon_far", x, y, each * (1.0 - sharpness), EARSHOT * 1.6, at)
            at += random.uniform(0.025, 0.11)

    def hear_grounding(self, volume):
        if self._sound_timers["ground"] <= 0.0:
            self._sound_timers["ground"] = 1.6
            self.audio.play("grounding", volume)

    def update_soundscape(self, dt):
        if self.audio is None:
            return
        for name in self._sound_timers:
            self._sound_timers[name] = max(0.0, self._sound_timers[name] - dt)
        self.set_the_scene_in_sound()
        self.listen_to_the_ship()
        self.listen_to_the_captain()
        self.audio.update(dt)

    def set_the_scene_in_sound(self):
        """The loops: sea, wind and rain by the weather, wash by speed, and the quay by distance."""
        profile = self.WEATHER_PROFILES[self.weather_name]
        ashore = bool(self.docked_port)
        rough = clamp((profile["sea"] - 0.3) / 0.5, 0.0, 1.0)
        indoors = 0.4 if ashore else 1.0
        speed = 0.0 if ashore or self.menu_mode == "game_over" else math.hypot(self.ship_vx, self.ship_vy)
        nearness = clamp(0.55 + self.camera_zoom * 0.45, 0.6, 1.15)
        breeze = clamp(self.wind_strength, 0.0, 1.5)
        harbour = min((math.hypot(self.ship_x - port.x, self.ship_y - port.y) for port in self.ports), default=math.inf)
        for name, level in {
            "sea": (0.42 - 0.30 * rough) * indoors,
            "heavy_sea": 0.50 * rough * indoors,
            "wind": (0.08 + 0.20 * breeze) * (1.0 - 0.8 * rough) * indoors,
            "gale": 0.42 * rough * indoors,
            "rain": 0.42 * profile["rain"] ** 0.7 * (0.6 if ashore else 1.0),
            "bow_wash": 0.46 * clamp(speed / 190.0, 0.0, 1.0) ** 0.8 * nearness,
            "harbour": 0.55 if ashore else 0.40 * clamp(1.0 - harbour / 1700.0, 0.0, 1.0),
        }.items():
            self.audio.set_loop(name, level)
        if self.weather_lightning_flash > self._sound_last_flash + 0.3:
            closeness = random.random()
            self.audio.play("thunder", 0.35 + 0.5 * closeness, random.uniform(-0.6, 0.6), 0.25 + 2.6 * (1.0 - closeness))
        self._sound_last_flash = self.weather_lightning_flash
        if self._sound_timers["gull"] <= 0.0:
            self._sound_timers["gull"] = random.uniform(5.0, 19.0)
            if harbour < 3000.0 and rough < 0.4 and 5.5 <= self.hour_of_day() <= 18.5:
                self.audio.play("gull", random.uniform(0.08, 0.26), random.uniform(-0.8, 0.8))

    def listen_to_the_ship(self):
        if self.docked_port or self.menu_mode or self.player_lost or self.conversation:
            return
        speed = math.hypot(self.ship_vx, self.ship_vy)
        rough = self.WEATHER_PROFILES[self.weather_name]["sea"]
        if self._sound_timers["creak"] <= 0.0:
            self._sound_timers["creak"] = random.uniform(3.5, 11.0) / (0.7 + rough)
            self.audio.play("hull_creak", random.uniform(0.07, 0.16) + 0.14 * rough, random.uniform(-0.5, 0.5))
        into_the_wind = abs(angle_difference(self.ship_heading, self.wind_angle)) > 128.0
        if self.sail_setting > 0.2 and self._sound_timers["luff"] <= 0.0:
            self._sound_timers["luff"] = random.uniform(1.3, 2.8) if into_the_wind else random.uniform(9.0, 22.0)
            self.audio.play("sail_luff", (0.34 if into_the_wind else 0.10) * clamp(self.wind_strength, 0.3, 1.2), random.uniform(-0.3, 0.3))
        if self.sail_setting > self._sound_last_canvas + 0.3:
            self.audio.play("sail_fill", 0.42)
            self._sound_last_canvas = self.sail_setting
        self._sound_last_canvas = min(self._sound_last_canvas, self.sail_setting)
        if self.oars_deployed and self._sound_timers["oar"] <= 0.0:
            self._sound_timers["oar"] = OAR_SECONDS
            self.audio.play("oar_stroke", 0.30 + 0.12 * clamp(speed / 60.0, 0.0, 1.0))

    def listen_to_the_captain(self):
        """Paper, money and the ship's bell."""
        if self.docked_port != self._sound_last_port:
            if self.docked_port:
                self.audio.play("ship_bell", 0.30)
            self._sound_last_port = self.docked_port
        page = (self.menu_mode, self.port_menu_open, self.port_menu_page, self.conversation is not None, self.boarding_open, self.page_is_open())
        choice = (self.menu_selection, self.port_menu_selection)
        if page != self._sound_last_page:
            if self._sound_last_page is not None and self.menu_mode not in QUIET_PAGES:
                self.audio.play("page_turn", 0.34)
        elif choice != self._sound_last_choice:
            self.audio.play("tap", 0.22)
        self._sound_last_page, self._sound_last_choice = page, choice
        if self.gold != self._sound_last_gold:
            if self._world_state_ready and not self.menu_mode:
                self.audio.play("coins", 0.42)
            self._sound_last_gold = self.gold
