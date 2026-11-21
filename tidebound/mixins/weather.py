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
        self.weather_name = "Clear"
        self.weather_elapsed = 0.0
        self.weather_change_timer = self.rng.uniform(90.0, 190.0)
        self.weather_wind_offset = 0.0
        self.weather_gust_timer = 0.0
        self.weather_gust = 0.0
        self.weather_damage_timer = self.rng.uniform(25.0, 55.0)
        self.sea_state = "calm"

    def update_weather(self, dt):
        self.weather_elapsed += dt
        self.weather_change_timer -= dt
        if self.weather_change_timer <= 0.0:
            choices = ["Clear", "Cloudy", "Rain", "Squall", "Storm", "Fog"]
            weights = [24, 28, 22, 13, 6, 7]
            if self.weather_name in ("Squall", "Storm"):
                weights = [30, 28, 20, 12, 3, 7]
            self.weather_name = self.rng.choices(choices, weights=weights, k=1)[0]
            self.weather_change_timer = self.rng.uniform(110.0, 260.0)
            self.toast_message(f"Weather changing: {self.weather_name}", 3.0)
        profile = self.WEATHER_PROFILES[self.weather_name]
        self.weather_gust_timer -= dt
        if self.weather_gust_timer <= 0.0:
            self.weather_gust_timer = self.rng.uniform(7.0, 18.0)
            self.weather_gust = self.rng.uniform(-0.16, 0.22) if self.weather_name in ("Squall", "Storm") else self.rng.uniform(-0.07, 0.09)
        self.wind_angle = (self.wind_angle + self.weather_wind_offset + math.sin(self.weather_elapsed * 0.018) * (5.0 + profile["wind"] * 8.0)) % 360.0
        self.wind_strength = clamp(self.wind_strength * profile["wind"] + self.weather_gust, 0.0, 1.5)
        self.sea_state = "storm" if self.weather_name == "Storm" else "rough" if self.weather_name == "Squall" else "swell" if profile["sea"] >= 0.30 else "calm"
        self.weather_damage_timer -= dt
        if self.weather_name in ("Squall", "Storm") and self.weather_damage_timer <= 0.0 and not self.docked_port and not self.player_sinking_active and not self.player_lost:
            self.weather_damage_timer = self.rng.uniform(35.0, 70.0) if self.weather_name == "Storm" else self.rng.uniform(70.0, 130.0)
            damage = self.rng.uniform(0.35, 1.0) if self.weather_name == "Storm" else self.rng.uniform(0.15, 0.45)
            self.player_hull = max(0.0, self.player_hull - damage)
            self.player_recent_damage_timer = max(self.player_recent_damage_timer, 2.0)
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
        if self.weather_name in ("Fog", "Rain", "Squall", "Storm"):
            overlay = pygame.Surface((width, height), pygame.SRCALPHA)
            alpha = int((1.0 - profile["visibility"]) * 92)
            overlay.fill((164, 176, 181, alpha))
            self.screen.blit(overlay, (0, 0))
        if profile["rain"] > 0.0:
            count = int(30 + profile["rain"] * 90)
            seed = int(self.world_time * 30)
            for i in range(count):
                x = (i * 137 + seed * 13) % max(1, width)
                y = (i * 83 + seed * 19) % max(1, height)
                length = 6 + int(profile["rain"] * 12)
                pygame.draw.line(self.screen, (143, 174, 190), (x, y), (x - 3, y + length), 1)
        label = f"{self.weather_name.upper()}  |  SEA: {self.sea_state.upper()}"
        surface = fit_text_surface(self.tiny_font, label, (236, 229, 207), width - 24, 20)
        self.screen.blit(surface, (width - surface.get_width() - 12, height - surface.get_height() - 12))
