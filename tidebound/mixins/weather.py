import math

from ..common import *


class WeatherMixin:
    WEATHER_PROFILES = {
        "Clear": {"wind": 0.82, "sea": 0.12, "visibility": 1.0, "rain": 0.0},
        "Cloudy": {"wind": 0.90, "sea": 0.22, "visibility": 0.92, "rain": 0.0},
        "Rain": {"wind": 1.04, "sea": 0.36, "visibility": 0.76, "rain": 0.45},
        "Squall": {"wind": 1.28, "sea": 0.62, "visibility": 0.58, "rain": 0.75},
        "Storm": {"wind": 1.52, "sea": 0.92, "visibility": 0.40, "rain": 1.0},
        "Fog": {"wind": 0.76, "sea": 0.18, "visibility": 0.34, "rain": 0.0},
    }

    def initialise_weather(self):
        self.weather_name = self.rng.choices(("Clear", "Cloudy", "Rain", "Squall", "Storm", "Fog"), weights=(20, 24, 24, 15, 8, 9), k=1)[0]
        self.weather_elapsed = 0.0
        self.weather_change_timer = self.rng.uniform(45.0, 85.0)
        self.weather_wind_offset = 0.0
        self.weather_gust_timer = 0.0
        self.weather_gust = 0.0
        self.weather_damage_timer = self.rng.uniform(25.0, 55.0)
        self.weather_visual_elapsed = 0.0
        self._weather_rain_surface = None
        self._weather_base_wind = 1.0
        self.weather_lightning_timer = self.rng.uniform(4.0, 12.0)
        self.weather_lightning_flash = 0.0
        self.sea_state = "calm"

    def update_weather(self, dt):
        self.weather_elapsed += dt
        self.weather_visual_elapsed += dt
        self.weather_change_timer -= dt
        if self.weather_change_timer <= 0.0:
            choices = ["Clear", "Cloudy", "Rain", "Squall", "Storm", "Fog"]
            weights = [24, 28, 22, 13, 6, 7]
            if self.weather_name in ("Squall", "Storm"):
                weights = [30, 28, 20, 12, 3, 7]
            self.weather_name = self.rng.choices(choices, weights=weights, k=1)[0]
            self.weather_change_timer = self.rng.uniform(65.0, 150.0)
            self.toast_message(f"Weather changing: {self.weather_name}", 3.0)
        profile = self.WEATHER_PROFILES[self.weather_name]
        self.weather_gust_timer -= dt
        if self.weather_gust_timer <= 0.0:
            self.weather_gust_timer = self.rng.uniform(7.0, 18.0)
            self.weather_gust = self.rng.uniform(-0.16, 0.22) if self.weather_name in ("Squall", "Storm") else self.rng.uniform(-0.07, 0.09)
        base_wind_strength = float(getattr(self, "_weather_base_wind", self.wind_strength))
        self.wind_angle = (self.wind_angle + self.weather_wind_offset + math.sin(self.weather_elapsed * 0.018) * (5.0 + profile["wind"] * 8.0)) % 360.0
        gust_scale = 1.0 if self.weather_name in ("Squall", "Storm") else 0.45
        wind_variation = math.sin(self.weather_elapsed * 0.11) * (0.04 if self.weather_name in ("Squall", "Storm") else 0.018)
        self.wind_strength = clamp(base_wind_strength * profile["wind"] + self.weather_gust * gust_scale + wind_variation, 0.05, 1.5)
        self.sea_state = "storm" if self.weather_name == "Storm" else "rough" if self.weather_name == "Squall" else "swell" if profile["sea"] >= 0.30 else "calm"
        self.weather_lightning_timer -= dt
        self.weather_lightning_flash = max(0.0, self.weather_lightning_flash - dt * 3.5)
        if self.weather_name == "Storm" and self.weather_lightning_timer <= 0.0:
            self.weather_lightning_timer = self.rng.uniform(5.0, 16.0)
            self.weather_lightning_flash = self.rng.uniform(0.55, 1.0)
        elif self.weather_name != "Storm":
            self.weather_lightning_flash = 0.0
        self.weather_damage_timer -= dt
        if self.weather_name in ("Squall", "Storm") and self.weather_damage_timer <= 0.0 and not self.docked_port and not self.player_sinking_active and not self.player_lost:
            self.weather_damage_timer = self.rng.uniform(35.0, 70.0) if self.weather_name == "Storm" else self.rng.uniform(70.0, 130.0)
            damage = self.rng.uniform(0.35, 1.0) if self.weather_name == "Storm" else self.rng.uniform(0.15, 0.45)
            self.player_hull = max(0.0, self.player_hull - damage)
            self.record_crew_casualties(None, damage, flagship=True)
            self.update_ship_disabled_state(self)
            if self.player_hull <= 0.0:
                self.player_sunk()
                return
            self.toast_message("A heavy sea strikes the hull!", 2.5)

    def weather_sailing_factor(self):
        return {"Clear": 1.0, "Cloudy": 0.99, "Rain": 0.95, "Squall": 0.84, "Storm": 0.72, "Fog": 0.97}.get(self.weather_name, 1.0)

    def weather_turn_factor(self):
        return {"Clear": 1.0, "Cloudy": 0.98, "Rain": 0.92, "Squall": 0.78, "Storm": 0.65, "Fog": 0.96}.get(self.weather_name, 1.0)

    def weather_cannon_factor(self):
        return {"Clear": 1.0, "Cloudy": 1.02, "Rain": 1.10, "Squall": 1.28, "Storm": 1.55, "Fog": 1.20}.get(self.weather_name, 1.0)

    def draw_weather_effects(self):
        width, height = self.screen.get_size()
        profile = self.WEATHER_PROFILES[self.weather_name]
        elapsed = self.weather_visual_elapsed
        if profile["rain"] > 0.0:
            rain_layer = getattr(self, "_weather_rain_surface", None)
            if rain_layer is None or rain_layer.get_size() != (width, height):
                rain_layer = pygame.Surface((width, height), pygame.SRCALPHA)
                self._weather_rain_surface = rain_layer
            rain_layer.fill((0, 0, 0, 0))
            count = int(45 + profile["rain"] * 145)
            seed = int(elapsed * (70 if self.weather_name == "Storm" else 42))
            rain_color = (145, 178, 197, 110 if self.weather_name != "Storm" else 155)
            for i in range(count):
                x = (i * 137 + seed * 13) % max(1, width)
                y = (i * 83 + seed * 19) % max(1, height)
                length = 8 + int(profile["rain"] * (24 if self.weather_name == "Storm" else 16))
                pygame.draw.line(rain_layer, rain_color, (x, y), (x - 5, y + length), 1)
            self.screen.blit(rain_layer, (0, 0))
        flash = getattr(self, "weather_lightning_flash", 0.0)
        if flash > 0.0:
            lightning = pygame.Surface((width, height), pygame.SRCALPHA)
            lightning.fill((225, 232, 245, int(145 * flash)))
            self.screen.blit(lightning, (0, 0))
        label = f"{self.weather_name.upper()}  |  SEA: {self.sea_state.upper()}  |  WIND: {int(self.wind_strength * 100)}%"
        surface = fit_text_surface(self.small_font, label, (236, 229, 207), width - 24, 24)
        panel = surface.get_rect(bottomright=(width - 12, height - 12)).inflate(16, 10)
        pygame.draw.rect(self.screen, (35, 27, 20, 230), panel)
        pygame.draw.rect(self.screen, (151, 113, 70), panel, 1)
        self.screen.blit(surface, surface.get_rect(center=panel.center))
