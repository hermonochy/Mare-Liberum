import heapq
import random
import re
import threading
from collections import deque
from pathlib import Path

import pygame

MIXER = {"frequency": 44100, "size": -16, "channels": 2, "buffer": 1024}
CHANNELS = 40
LOOPS = ("sea", "heavy_sea", "bow_wash", "wind", "gale", "rain", "harbour")
EFFECTS = (
    "cannon_fire", "cannon_far", "hull_hit", "splash", "ground_hit", "hull_creak", "sail_luff", "sail_fill", "oar_stroke",
    "ship_bell", "swordplay", "ship_sinking", "grounding", "boat_away", "page_turn", "coins", "tap", "gull", "thunder",
)
CROWD_WINDOW = 0.35
CROWD_LIMITS = {"cannon_fire": 7, "cannon_far": 5, "hull_hit": 4, "splash": 4, "ground_hit": 2, "ship_sinking": 1, "grounding": 1}
DEFAULT_CROWD_LIMIT = 2
CROWD_SOFTENING = 0.22
SWELL_RATE = 0.55
SILENCE = 0.003


class AudioEngine:
    """Plays loops at levels that glide, and effects with a take, a side and a delay.

    A sound is every file in the folder with its name, numbered or not: splash.wav, splash_1.ogg, splash_2.ogg.
    Machines differ in what audio they have, and the game goes on without any.
    """

    def __init__(self, directory):
        self.enabled = False
        self.takes = {}
        self.effects_volume = 1.0
        self.ambience_volume = 1.0
        self.levels = dict.fromkeys(LOOPS, 0.0)
        self.targets = dict.fromkeys(LOOPS, 0.0)
        self._last_take = {}
        self._waiting = []
        self._recent = []
        self._now = 0.0
        self._serial = 0
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(**MIXER)
            pygame.mixer.set_num_channels(CHANNELS)
            channels = [pygame.mixer.Channel(index) for index in range(CHANNELS)]
        except pygame.error:
            return
        self.loop_channels = dict(zip(LOOPS, channels))
        self.effect_channels = deque(channels[len(LOOPS):])
        self.enabled = True
        threading.Thread(target=self._load, args=(Path(directory),), daemon=True).start()

    def _load(self, directory):
        wanted = {*LOOPS, *EFFECTS}
        for path in sorted(directory.glob("*.*")):
            name = re.sub(r"_\d+$", "", path.stem)
            if name not in wanted or path.suffix not in {".ogg", ".wav"}:
                continue
            try:
                self.takes.setdefault(name, []).append(pygame.mixer.Sound(str(path)))
            except pygame.error:
                continue

    def set_volumes(self, effects, ambience):
        self.effects_volume = max(0.0, min(1.0, float(effects)))
        self.ambience_volume = max(0.0, min(1.0, float(ambience)))

    def set_loop(self, name, level):
        self.targets[name] = max(0.0, min(1.0, level))

    def play(self, name, volume=0.7, pan=0.0, delay=0.0):
        """pan runs from -1, hard left, to 1, hard right."""
        if not self.enabled or volume <= SILENCE:
            return
        if delay > 0.0:
            self._serial += 1
            heapq.heappush(self._waiting, (self._now + delay, self._serial, name, volume, pan))
            return
        takes = self.takes.get(name)
        together = self._just_started(name)
        if not takes or together >= CROWD_LIMITS.get(name, DEFAULT_CROWD_LIMIT):
            return
        self._recent.append((self._now, name))
        choices = [take for take in takes if take is not self._last_take.get(name)] or takes
        take = self._last_take[name] = random.choice(choices)
        channel = next((channel for channel in self.effect_channels if not channel.get_busy()), self.effect_channels[0])
        self.effect_channels.remove(channel)
        self.effect_channels.append(channel)
        level = max(0.0, min(1.0, volume * random.uniform(0.88, 1.0) * self.effects_volume)) / (1.0 + CROWD_SOFTENING * together)
        pan = max(-0.85, min(0.85, pan))
        channel.play(take)
        channel.set_volume(level * min(1.0, 1.0 - pan), level * min(1.0, 1.0 + pan))

    def _just_started(self, name):
        """How many of these began a moment ago. Each makes the next one quieter, and past the limit only mud."""
        self._recent = [(at, other) for at, other in self._recent if at > self._now - CROWD_WINDOW]
        return sum(other == name for _, other in self._recent)

    def update(self, dt):
        if not self.enabled:
            return
        self._now += dt
        while self._waiting and self._waiting[0][0] <= self._now:
            _, _, name, volume, pan = heapq.heappop(self._waiting)
            self.play(name, volume, pan)
        for name, channel in self.loop_channels.items():
            level, target = self.levels[name], self.targets[name]
            step = SWELL_RATE * dt
            level = self.levels[name] = min(target, level + step) if target > level else max(target, level - step)
            heard = level * self.ambience_volume
            if heard <= SILENCE:
                if channel.get_busy():
                    channel.stop()
                continue
            if not channel.get_busy() and self.takes.get(name):
                channel.play(self.takes[name][0], loops=-1)
            channel.set_volume(heard)

    def close(self):
        if self.enabled:
            pygame.mixer.fadeout(300)
