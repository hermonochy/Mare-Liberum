import math

import pygame

from .canvas import smooth_path

SURF_WAVES = 3
REFRESH_FRAMES = 6
CLOSE_REFRESH_FRAMES = 2
CLOSE_ZOOM = 1.8
MARGIN = 220.0
FOAM = (240, 250, 244)


def between(first, second, amount):
    return tuple(round(low + (high - low) * amount) for low, high in zip(first, second))


class Surf:
    """Lines of foam that run up the beaches and fade, and broken water over the reefs.

    The curves are worked out in world coordinates, a few each frame, and only moved with the camera in between.
    """

    def __init__(self):
        self.runs = {}
        self.frame = 0

    def forget(self):
        self.runs.clear()

    def draw(self, screen, islands, shoals, view, zoom, seconds):
        self.frame += 1
        left, top, right, bottom = view
        fine = zoom > 0.8
        refresh = CLOSE_REFRESH_FRAMES if zoom > CLOSE_ZOOM else REFRESH_FRAMES
        shapes = [(shoal, 0, self.trace_breakers) for shoal in shoals if shoal.touches(*view)]
        shapes += [(island, wave, self.trace_wave) for island in islands if island.touches(*view) for wave in range(SURF_WAVES)]
        for order, (shape, wave, trace) in enumerate(shapes):
            key = (id(shape), wave)
            window, detailed, runs = self.runs.get(key, (None, None, ()))
            if (window is None or detailed != fine or (self.frame + order) % refresh == 0
                    or left < window[0] or top < window[1] or right > window[2] or bottom > window[3]):
                window = (left - MARGIN, top - MARGIN, right + MARGIN, bottom + MARGIN)
                runs = trace(shape, wave, window, fine, seconds)
                self.runs[key] = (window, fine, runs)
            for points, shade, strength in runs:
                placed = [((x - left) * zoom, (y - top) * zoom) for x, y in points]
                pygame.draw.aalines(screen, shade, False, placed)
                if strength > 0.6 and fine:
                    trim = len(placed) // 5
                    pygame.draw.lines(screen, shade, False, placed[trim:-trim or None], max(1, round(1.5 * zoom)))

    @staticmethod
    def trace_wave(island, wave, window, fine, seconds):
        progress = (seconds * 0.11 + wave / SURF_WAVES + island.seed * 0.37) % 1.0
        strength = math.sin(progress * math.pi) ** 0.8
        if strength <= 0.12:
            return []
        reach = 34.0 * (1.0 - progress) + 1.0
        shade = between(island.bright_shallow, FOAM, strength)
        left, top, right, bottom = window
        shore, normals = island.coast.shore, island.coast.normals
        count, sheltered = len(shore), island.sheltered
        runs, run = [], []
        for index in range(count + 1):
            slot = index % count
            x, y = shore[slot]
            if left < x < right and top < y < bottom and slot not in sheltered:
                ragged = math.sin(slot * 0.9 + wave * 2.1 + seconds * 0.5)
                if ragged > -0.55:
                    distance = reach + ragged * 3.4 + math.sin(slot * 0.41 + wave * 1.7) * 6.0
                    run.append((x - normals[slot][0] * distance, y - normals[slot][1] * distance))
                    continue
            if len(run) > 1:
                runs.append(run)
            run = []
        if len(run) > 1:
            runs.append(run)
        return [(smooth_path(run, 4) if fine and len(run) > 2 else run, shade, strength) for run in runs]

    @staticmethod
    def trace_breakers(shoal, _, window, fine, seconds):
        """Broken water over a reef, which is how a lookout would spot it."""
        crest, count = shoal.crest.points, len(shoal.crest.points)
        runs = []
        for index in range(0, count, 6):
            swell = math.sin(seconds * 1.3 + index * 0.83 + shoal.seed) * 0.5 + 0.5
            if swell >= 0.35:
                run = [crest[(index + step) % count] for step in range(5)]
                runs.append((smooth_path(run, 4) if fine else run, between(shoal.bright_shallow, FOAM, swell), swell))
        return runs
