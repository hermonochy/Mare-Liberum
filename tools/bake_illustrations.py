"""Paint the story's illustrations in assets/dialogue/illustrations.

Each picture is a function decorated with @plate. The game only needs the images this writes:
    pip install numpy
    python tools/bake_illustrations.py [name ...]
"""
import math
import random
import sys
from pathlib import Path

import numpy as np
import pygame

from bake_textures import fractal_noise

OUTPUT = Path(__file__).resolve().parent.parent / "assets" / "dialogue" / "illustrations"
WIDTH, HEIGHT = 1280, 1040
FINISHED = (640, 520)
INK = (46, 32, 26)
PLATES = {}


def plate(paint):
    PLATES[paint.__name__] = paint
    return paint


def noise(seed, cells, octaves=5, stretch=(1, 1)):
    return fractal_noise(WIDTH, cells, octaves, seed, stretch=stretch)[:WIDTH, :HEIGHT]


def ramp(stops, positions):
    """Interpolate a list of (position, colour) stops."""
    where = [stop for stop, _ in stops]
    return np.stack([np.interp(positions, where, [colour[channel] for _, colour in stops]) for channel in range(3)], -1)


def tint(colour, factor):
    return tuple(max(0, min(255, round(channel * factor))) for channel in colour)


class Painting:
    def __init__(self, seed):
        self.seed = seed
        self.chance = random.Random(seed)
        self.colour = np.zeros((WIDTH, HEIGHT, 3))

    def sky(self, stops, horizon, cloud=(255, 250, 240), cover=0.5, sun=None, sun_colour=(255, 240, 200), glow=1.0):
        rows = np.arange(HEIGHT) / horizon
        self.colour[:] = ramp(stops, np.clip(rows, 0, 1))[None, :, :]
        depth = np.clip(1 - rows, 0.06, 1)[None, :]
        puffs = noise(self.seed, 3, 6, (1, 2))
        body = np.clip((puffs - (1 - cover) * 0.72) * 3.4, 0, 1) * np.clip(depth * 2.4, 0, 1)
        lit = np.clip((puffs - np.roll(puffs, (26, 30), (0, 1))) * 5 + 0.62, 0.25, 1)
        shade = np.asarray(cloud, float) * lit[..., None] + self.colour * 0.55 * (1 - lit[..., None])
        self.colour += (shade - self.colour) * (body * 0.82)[..., None]
        if sun:
            x, y = np.meshgrid(np.arange(WIDTH), np.arange(HEIGHT), indexing="ij")
            distance = np.hypot(x - sun[0], y - sun[1])
            halo = np.exp(-distance / 250) * glow
            self.colour += (np.asarray(sun_colour, float) - self.colour) * np.clip(halo, 0, 1)[..., None]
            self.colour += (np.asarray((255, 252, 236), float) - self.colour) * np.clip((44 - distance) / 5, 0, 1)[..., None]

    def sea(self, horizon, far, near, glint=None, glint_colour=(255, 232, 180), chop=1.0, bottom=HEIGHT):
        rows = np.arange(horizon, bottom)
        depth = (rows - horizon) / max(1, HEIGHT - horizon)
        x = np.arange(WIDTH)
        ripples = fractal_noise(1024, 16, 4, self.seed + 5, stretch=(1, 3))
        across = (x[:, None] - WIDTH / 2) / (depth[None, :] * 0.9 + 0.10) * 0.55 + 4096
        down = np.broadcast_to(900 / (depth + 0.16), across.shape)
        height = (ripples[across.astype(int) % 1024, down.astype(int) % 1024] - 0.5) * 3.4
        colour = ramp([(0, far), (1, near)], depth)[None, :, :] * (1 + 0.20 * chop * height)[..., None]
        crest = np.clip((height - 0.86 / max(0.6, chop)) * 4, 0, 1) * np.clip(depth * 5, 0.1, 1)[None, :]
        colour += (np.asarray((236, 244, 238), float) - colour) * (crest * 0.62)[..., None]
        if glint is not None:
            spread = 40 + depth * 250
            path = np.exp(-((x[:, None] - glint) / spread[None, :]) ** 2) * np.clip(height + 0.72, 0, 1)
            colour += (np.asarray(glint_colour, float) - colour) * np.clip(path * 0.92, 0, 1)[..., None]
        self.colour[:, horizon:bottom] = np.clip(colour, 0, 255)

    def land(self, base, height, colour, seed, cells=4, shape=None, relief=0.5, ruggedness=0.65):
        """A line of hills. shape(x in 0..1) scales the height, and ruggedness is how much of it varies."""
        ridge = noise(seed, cells, 6)[:, 0]
        x = np.arange(WIDTH) / WIDTH
        scale = np.array([shape(value) for value in x]) if shape else 1.0
        top = base - height * scale * (1 - ruggedness + ruggedness * ridge)
        rows = np.arange(HEIGHT)[None, :]
        mask = (rows >= top[:, None]) & (rows <= base)
        rough = noise(seed + 1, 9, 5)
        light = 0.72 + relief * (rough - np.roll(rough, (9, 7), (0, 1))) * 5 + 0.34 * np.clip(1 - (rows - top[:, None]) / max(1, height), 0, 1)
        body = np.asarray(colour, float) * np.clip(light, 0.35, 1.5)[..., None]
        self.colour[mask] = np.clip(body, 0, 255)[mask]
        return top

    def shade(self, colour, amount):
        """Glaze the picture with a colour. amount is a number or a (WIDTH, HEIGHT) array."""
        amount = np.asarray(amount, float)
        self.colour += (np.asarray(colour, float) - self.colour) * (amount[..., None] if amount.ndim else amount)

    def light(self, x, y, reach, colour=(255, 198, 110), strength=0.9, squash=1.0):
        columns, rows = np.meshgrid(np.arange(WIDTH), np.arange(HEIGHT), indexing="ij")
        glow = np.exp(-np.hypot(columns - x, (rows - y) * squash) / reach) * strength
        self.colour = np.clip(self.colour + np.asarray(colour, float) * glow[..., None], 0, 255)

    def mist(self, top, bottom, colour, strength, seed=9):
        rows = np.arange(HEIGHT)
        band = np.clip(1 - np.abs(rows - (top + bottom) / 2) / ((bottom - top) / 2), 0, 1) ** 0.7
        self.shade(colour, band[None, :] * strength * (0.45 + 0.75 * noise(self.seed + seed, 3, 5, (1, 3))))

    def begin(self):
        self.layer = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        return Pen(self.layer, self.chance)

    def commit(self, wash=0.22, haze=None, haze_amount=0.0):
        """Lay the current shapes down with uneven pigment that gathers at their edges."""
        rgb = pygame.surfarray.array3d(self.layer).astype(float)
        alpha = pygame.surfarray.array_alpha(self.layer).astype(float) / 255
        soft = pygame.surfarray.array_alpha(pygame.transform.gaussian_blur(self.layer, 7)).astype(float) / 255
        pigment = 1 + wash * (noise(self.chance.randrange(9999), 9, 5) - 0.5) * 2 - np.clip(alpha - soft, 0, 1) * wash * 0.8
        rgb = np.clip(rgb * pigment[..., None], 0, 255)
        if haze is not None:
            rgb += (np.asarray(haze, float) - rgb) * haze_amount
        self.colour += (rgb - self.colour) * alpha[..., None]

    def save(self, name):
        grain = noise(4242, 90, 3) * 0.6 + noise(77, 30, 3) * 0.4
        colour = self.colour * (0.93 + 0.14 * grain)[..., None]
        colour = colour * 0.94 + np.asarray((244, 224, 184), float) * 0.06
        x, y = np.meshgrid(np.linspace(-1, 1, WIDTH), np.linspace(-1, 1, HEIGHT), indexing="ij")
        edge = np.maximum(np.abs(x) ** 1.0, np.abs(y) ** 1.0) + (noise(99, 14, 4) - 0.5) * 0.10
        alpha = np.clip((0.955 - edge) / 0.03, 0, 1)
        colour *= (1 - 0.22 * np.clip((edge - 0.80) / 0.15, 0, 1))[..., None]
        surface = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        pygame.surfarray.pixels3d(surface)[:] = np.clip(colour, 0, 255).astype(np.uint8)
        pygame.surfarray.pixels_alpha(surface)[:] = (alpha * 255).astype(np.uint8)
        OUTPUT.mkdir(parents=True, exist_ok=True)
        pygame.image.save(pygame.transform.smoothscale(surface, FINISHED), str(OUTPUT / f"{name}.png"))


class Pen:
    """Shapes in ink and flat colour, drawn on a painting's current layer."""

    def __init__(self, surface, chance):
        self.surface = surface
        self.chance = chance

    def shape(self, colour, points, outline=3, ink=INK):
        pygame.draw.polygon(self.surface, colour, points)
        if outline:
            pygame.draw.lines(self.surface, ink, True, points, outline)

    def line(self, colour, start, end, width=3):
        pygame.draw.line(self.surface, colour, start, end, width)

    def curve(self, colour, points, width=3):
        pygame.draw.lines(self.surface, colour, False, points, width)
        for point in points if width > 5 else ():
            pygame.draw.circle(self.surface, colour, point, width // 2)

    def oval(self, colour, centre, radii, outline=0, ink=INK):
        box = pygame.Rect(0, 0, radii[0] * 2, radii[1] * 2)
        box.center = (round(centre[0]), round(centre[1]))
        pygame.draw.ellipse(self.surface, colour, box)
        if outline:
            pygame.draw.ellipse(self.surface, ink, box, outline)

    def box(self, colour, x, y, width, height, outline=3, ink=INK):
        self.shape(colour, [(x, y), (x + width, y), (x + width, y + height), (x, y + height)], outline, ink)

    def masonry(self, x, y, width, height, colour, courses=8):
        step = height / courses
        for row in range(courses):
            offset = (row % 2) * step
            for column in range(int(width / (step * 2)) + 2):
                left = x + column * step * 2 - offset
                if self.chance.random() < 0.42 and x < left and left + step * 1.6 < x + width:
                    self.box(tint(colour, self.chance.uniform(0.82, 1.12)), left, y + row * step + 2, step * 1.7, step - 4, 0)

    def house(self, x, base, width, height, wall=(226, 206, 172), roof=(176, 92, 62), lit=False, ruined=False):
        roof_height = width * 0.34
        top = base - height
        self.box(wall, x, top, width, height)
        self.shape(tint(wall, 0.72), [(x + width * 0.66, top), (x + width, top), (x + width, base), (x + width * 0.66, base)], 0)
        pane = (255, 206, 112) if lit else (74, 66, 66)
        columns = max(2, round(width / 58))
        for column in range(columns):
            for row in range(max(1, round(height / 78))):
                left = x + width * (column + 0.5) / columns - 9
                self.box(pane, left, top + 22 + row * 74, 18, 30, 2)
        self.box((92, 60, 42), x + width * 0.42, base - 46, 26, 46, 2)
        if ruined:
            ragged = [(x + width * step / 7, top - self.chance.uniform(-34, 40)) for step in range(8)]
            self.shape(tint(wall, 0.9), [(x, top + 40), *ragged, (x + width, top + 40)])
            return
        self.shape(roof, [(x - 10, top), (x + width * 0.14, top - roof_height), (x + width * 0.86, top - roof_height), (x + width + 10, top)])
        for step in range(1, 7):
            across = step / 7
            self.line(tint(roof, 0.74), (x + width * across, top - 2), (x + width * (0.14 + 0.72 * across), top - roof_height + 3), 2)
        self.box(tint(wall, 0.8), x + width * 0.70, top - roof_height - 22, 16, 30, 2)

    def palm(self, x, base, height, colour=(70, 104, 58), lean=0.2):
        trunk = [(x + lean * height * (step / 9) ** 2, base - height * step / 9) for step in range(10)]
        self.curve((104, 78, 54), trunk, max(6, round(height * 0.045)))
        crown = trunk[-1]
        for frond in range(11):
            angle = -math.pi * (0.02 + 0.96 * frond / 10)
            reach = height * self.chance.uniform(0.34, 0.46)
            spine = [
                (crown[0] + math.cos(angle) * reach * step / 8, crown[1] + math.sin(angle) * reach * 0.62 * step / 8 + (step / 8) ** 2 * reach * 0.66)
                for step in range(9)
            ]
            shade = tint(colour, self.chance.uniform(0.62, 1.25))
            for step in range(1, 9):
                px, py = spine[step]
                droop = reach * 0.24 * (1.15 - step / 9)
                self.line(shade, (px, py), (px - droop * 0.35, py + droop), 5)
                self.line(shade, (px, py), (px + droop * 0.35, py + droop * 0.8), 5)
            self.curve(tint(shade, 0.7), spine, 3)

    def ship(self, x, water, size, hull=(92, 62, 44), sails=(232, 218, 186), flag=(160, 50, 40), crosses=False, facing=1, lit=False, furled=False, tilt=0.0):
        """A three-masted ship seen from the side. size is her length."""
        cosine, sine = math.cos(tilt), math.sin(tilt)

        def at(along, up):
            px, py = (along - 0.5) * size * facing, -up * size
            return x + px * cosine - py * sine, water + px * sine + py * cosine
        outline = [(0.00, 0.20), (0.03, 0.20), (0.16, 0.17), (0.18, 0.13), (0.66, 0.105), (0.68, 0.14), (0.86, 0.15), (0.98, 0.155), (0.94, 0.06), (0.88, 0.0), (0.10, 0.0), (0.045, 0.06)]
        self.line(INK, at(0.94, 0.14), at(1.20, 0.25), max(3, round(size * 0.010)))
        for mast, height in ((0.22, 0.62), (0.50, 0.80), (0.76, 0.68)):
            self.line(INK, at(mast, 0.1), at(mast, height), max(3, round(size * 0.012)))
            for foot in (-0.09, 0.09):
                self.line(tint(INK, 1.3), at(mast, height * 0.86), at(mast + foot, 0.13), max(1, round(size * 0.003)))
        for mast, height in ((0.22, 0.62), (0.50, 0.80), (0.76, 0.68)):
            for tier, (low, high, span) in enumerate(((0.21, 0.42, 0.125), (0.44, 0.62, 0.10), (0.64, 0.78, 0.072))):
                bottom, top = low * height / 0.8 + 0.02, high * height / 0.8 + 0.02
                self.line(INK, at(mast - span, top + 0.004), at(mast + span, top + 0.004), max(2, round(size * 0.008)))
                if furled:
                    self.line(sails, at(mast - span * 0.95, top - 0.008), at(mast + span * 0.95, top - 0.008), max(3, round(size * 0.014)))
                    continue
                belly = 0.045
                sail = [at(mast - span, top), at(mast + span * 0.9, top)]
                sail += [at(mast + span * 1.05 + belly * math.sin(math.pi * step / 5) , top + (bottom - top) * step / 5) for step in range(1, 6)]
                sail += [at(mast - span * 1.12 + belly * 0.9 * math.sin(math.pi * step / 5), bottom + (top - bottom) * step / 5) for step in range(6)]
                self.shape(tint(sails, 1.0 - tier * 0.05), sail, max(1, round(size * 0.004)))
                fold = [at(mast + span * 0.45 + belly * math.sin(math.pi * step / 5), top + (bottom - top) * step / 5) for step in range(6)]
                self.curve(tint(sails, 0.80), fold, max(1, round(size * 0.007)))
        if not furled:
            self.shape(tint(sails, 0.92), [at(1.16, 0.24), at(0.80, 0.56), at(0.90, 0.22)], max(1, round(size * 0.004)))
        self.shape(hull, [at(*point) for point in outline], max(2, round(size * 0.006)))
        self.curve(tint(hull, 1.7), [at(along, 0.078 + 0.05 * abs(along - 0.5) ** 1.6) for along in (0.05, 0.2, 0.35, 0.5, 0.65, 0.8, 0.95)], max(2, round(size * 0.008)))
        for port in range(9):
            pane = (255, 204, 110) if lit and port < 3 else tint(hull, 0.42)
            left = at(0.14 + port * 0.085, 0.075)
            pygame.draw.circle(self.surface, pane, left, max(2, round(size * 0.010)))
        hoist = at(0.50, 0.83)
        waves = [(step / 6, math.sin(step * 1.1) * 0.010) for step in range(7)]
        upper = [(hoist[0] - facing * size * 0.17 * along, hoist[1] + size * wave) for along, wave in waves]
        self.shape(flag, upper + [(px, py + size * 0.075) for px, py in reversed(upper)], max(1, round(size * 0.003)))
        if crosses:
            for index in range(3):
                cx, cy = hoist[0] - facing * size * (0.04 + 0.045 * index), hoist[1] + size * 0.036
                arm = size * 0.013
                self.line((240, 234, 216), (cx, cy - arm * 1.4), (cx, cy + arm * 1.4), max(2, round(size * 0.007)))
                self.line((240, 234, 216), (cx - arm, cy - arm * 0.4), (cx + arm, cy - arm * 0.4), max(2, round(size * 0.007)))

    def person(self, x, base, height, coat=(58, 48, 48), hat=False, skin=(178, 132, 102), arms=None):
        head = height * 0.075
        shoulder, hip = base - height * 0.80, base - height * 0.46
        self.shape(tint(coat, 0.7), [(x - height * 0.07, hip), (x + height * 0.07, hip), (x + height * 0.075, base), (x + height * 0.01, base), (x, hip + height * 0.1), (x - height * 0.01, base), (x - height * 0.075, base)], 2)
        self.shape(coat, [(x - height * 0.10, shoulder), (x + height * 0.10, shoulder), (x + height * 0.135, base - height * 0.26), (x - height * 0.135, base - height * 0.26)], 3)
        for side in (-1, 1):
            elbow = arms[(side + 1) // 2] if arms else (side * 0.155, 0.56)
            hand = (x + elbow[0] * height, base - elbow[1] * height)
            self.curve(tint(coat, 0.85), [(x + side * height * 0.09, shoulder + height * 0.03), hand], max(4, round(height * 0.055)))
            self.oval(skin, hand, (height * 0.024, height * 0.024))
        centre = (x, shoulder - head * 0.9)
        self.oval(skin, centre, (head * 0.82, head), 2)
        if hat:
            self.shape((34, 28, 28), [(x - head * 2.3, centre[1] - head * 0.45), (x - head * 0.9, centre[1] - head * 1.7), (x + head * 0.9, centre[1] - head * 1.7), (x + head * 2.3, centre[1] - head * 0.45), (x, centre[1] - head * 0.15)], 2)

    def cross(self, x, base, height, colour=(206, 200, 184)):
        thickness = height * 0.16
        self.box(colour, x - thickness / 2, base - height, thickness, height)
        self.box(colour, x - height * 0.30, base - height * 0.78, height * 0.60, thickness)

    def headstone(self, x, base, height, colour=(178, 172, 158)):
        width = height * 0.62
        arch = [(x + math.cos(angle) * width / 2, base - height + width / 2 - math.sin(angle) * width / 2) for angle in (math.pi * step / 10 for step in range(11))]
        self.shape(tint(colour, 0.6), [(px + height * 0.10, py + 3) for px, py in arch] + [(x - width / 2 + height * 0.1, base), (x + width / 2 + height * 0.1, base)], 2)
        self.shape(colour, arch + [(x - width / 2, base), (x + width / 2, base)])
        for row in range(3):
            self.line(tint(colour, 0.62), (x - width * 0.28, base - height * (0.62 - row * 0.14)), (x + width * 0.28, base - height * (0.62 - row * 0.14)), 3)

    def grass(self, left, right, base, height, colour, count):
        for _ in range(count):
            x = self.chance.uniform(left, right)
            y = base(x) if callable(base) else base
            tip = self.chance.uniform(0.4, 1.0) * height
            self.line(tint(colour, self.chance.uniform(0.6, 1.4)), (x, y + 6), (x + self.chance.uniform(-0.4, 0.5) * tip, y - tip), 3)

    def gull(self, x, y, span):
        self.curve((58, 56, 62), [(x - span, y - span * 0.18), (x - span * 0.45, y - span * 0.40), (x, y), (x + span * 0.45, y - span * 0.40), (x + span, y - span * 0.18)], max(3, round(span * 0.12)))

    def candle(self, x, base, height):
        self.box((236, 226, 196), x - 8, base - height, 16, height, 2)
        self.oval((255, 214, 120), (x, base - height - 15), (7, 16))
        self.oval((255, 250, 222), (x, base - height - 11), (4, 9))
        self.oval((150, 116, 62), (x, base), (26, 8), 2)


DAWN = [(0, (92, 112, 152)), (0.45, (176, 150, 160)), (0.75, (240, 178, 134)), (1, (255, 218, 160))]
DAY = [(0, (70, 128, 178)), (0.6, (142, 188, 208)), (1, (222, 230, 218))]
DUSK = [(0, (48, 44, 70)), (0.5, (122, 72, 84)), (0.8, (204, 104, 70)), (1, (244, 164, 92))]
NIGHT = [(0, (16, 24, 48)), (0.6, (32, 48, 80)), (1, (66, 84, 112))]
GREY = [(0, (120, 130, 138)), (0.6, (166, 172, 172)), (1, (206, 206, 198))]


@plate
def harbour_dawn():
    p = Painting(11)
    p.sky(DAWN, 560, (255, 214, 184), 0.55, (820, 500), (255, 206, 130))
    p.land(562, 130, (112, 102, 124), 3, shape=lambda x: max(0.0, 1 - x * 1.7))
    p.sea(560, (214, 164, 134), (46, 74, 98), 820)
    p.land(640, 210, (70, 78, 70), 8, shape=lambda x: max(0.0, 1 - x * 2.5))
    pen = p.begin()
    for x, width, height, roof in ((20, 120, 96, (150, 84, 66)), (128, 96, 128, (132, 72, 60)), (216, 130, 88, (160, 94, 70)), (332, 88, 78, (140, 80, 64))):
        pen.house(x, 640, width, height, (196, 168, 146), roof, lit=True)
    pen.shape((72, 54, 44), [(0, 640), (560, 640), (600, 662), (0, 700)])
    for x in range(40, 600, 62):
        pen.box((56, 42, 34), x, 656, 12, 70, 0)
    pen.ship(850, 700, 330, sails=(238, 210, 176), flag=(150, 62, 50))
    pen.ship(420, 634, 170, furled=True)
    for x, y, span in ((980, 260, 34), (1060, 300, 24), (640, 220, 20)):
        pen.gull(x, y, span)
    pen.palm(76, 800, 330, (52, 74, 52))
    p.commit()
    p.light(820, 520, 220, (120, 70, 30), 0.35)
    return p


@plate
def harbour_day():
    p = Painting(12)
    p.sky(DAY, 520, cover=0.62)
    p.land(522, 190, (92, 124, 100), 21, shape=lambda x: 0.35 + 0.65 * x)
    p.sea(520, (104, 168, 176), (24, 98, 116), chop=0.8)
    pen = p.begin()
    palette = ((236, 220, 186), (228, 196, 160), (214, 210, 196), (240, 206, 170), (222, 190, 176))
    x = 500
    for index, width in enumerate((120, 104, 136, 96, 126, 150, 110)):
        pen.house(x, 612, width, 90 + (index * 37) % 70, palette[index % 5], ((184, 92, 60), (166, 78, 56), (190, 106, 70))[index % 3])
        x += width - 4
    pen.box((206, 188, 150), 1010, 372, 60, 240)
    pen.shape((170, 84, 58), [(1000, 372), (1040, 300), (1080, 372)])
    pen.box((74, 60, 56), 1028, 412, 24, 40, 2)
    pen.shape((150, 122, 88), [(440, 612), (1280, 612), (1280, 690), (470, 672)])
    pen.masonry(470, 622, 800, 54, (150, 122, 88), 3)
    p.commit()
    pen = p.begin()
    pen.ship(300, 760, 470, (112, 72, 46), (244, 232, 202), (52, 100, 120))
    pen.palm(1130, 690, 250)
    pen.palm(1220, 700, 200, lean=-0.2)
    for px, py, span in ((180, 170, 36), (560, 120, 28), (700, 210, 20)):
        pen.gull(px, py, span)
    for px, size in ((610, 74), (690, 66), (900, 72)):
        pen.person(px, 672, size, ((70, 88, 110), (130, 70, 60), (96, 90, 64))[int(px) % 3])
    p.commit()
    return p


@plate
def chart_table():
    p = Painting(13)
    p.colour[:] = np.asarray((44, 30, 24), float)
    p.shade((66, 46, 36), noise(5, 4, 5, (1, 7)) * 0.7)
    pen = p.begin()
    for x in (150, 430, 710, 990):
        pen.box((92, 62, 42), x - 14, 60, 228, 330)
        for column in range(3):
            for row in range(4):
                pen.box((38, 54, 84), x + 4 + column * 64, 78 + row * 74, 56, 66, 2)
    p.commit()
    p.shade((60, 80, 118), 0.05)
    pen = p.begin()
    pen.shape((120, 78, 48), [(40, 560), (1240, 560), (1280, 1040), (0, 1040)])
    for row in range(6):
        pen.line((88, 56, 36), (40 - row * 8, 600 + row * 80), (1240 + row * 8, 600 + row * 80), 4)
    sheet = [(250, 610), (1000, 590), (1100, 960), (190, 980)]
    pen.shape((70, 44, 30), [(px + 14, py + 18) for px, py in sheet], 0)
    pen.shape((226, 202, 152), sheet)
    for seed, (cx, cy, radius) in enumerate(((470, 740, 86), (760, 700, 64), (860, 850, 92), (420, 890, 54), (640, 860, 36))):
        rough = random.Random(seed)
        coast = [(cx + math.cos(step * 0.419) * radius * rough.uniform(0.75, 1.2) * 1.3, cy + math.sin(step * 0.419) * radius * rough.uniform(0.7, 1.1) * 0.7) for step in range(15)]
        pen.shape((198, 164, 108), coast, 3)
    for cx, cy in ((400, 720), (560, 770), (700, 730), (820, 800), (930, 880), (470, 900), (640, 880), (800, 660)):
        pen.line((158, 36, 26), (cx - 13, cy - 11), (cx + 13, cy + 11), 6)
        pen.line((158, 36, 26), (cx + 13, cy - 11), (cx - 13, cy + 11), 6)
    pen.line((196, 160, 88), (700, 960), (770, 640), 9)
    pen.line((196, 160, 88), (838, 948), (770, 640), 9)
    pen.oval((214, 176, 98), (770, 640), (15, 15), 3)
    pen.box((74, 52, 34), 1080, 480, 96, 26)
    pen.box((250, 214, 134), 1092, 506, 72, 116)
    pen.box((74, 52, 34), 1080, 622, 96, 24)
    pen.curve((74, 52, 34), [(1092, 482), (1100, 430), (1128, 412), (1156, 430), (1164, 482)], 7)
    pen.oval((255, 248, 216), (1128, 572), (13, 30))
    pen.oval((176, 134, 70), (150, 800), (76, 60), 4)
    pen.oval((238, 224, 190), (150, 796), (58, 44), 3)
    pen.shape((150, 40, 28), [(118, 812), (150, 788), (182, 780), (150, 804)], 0)
    p.commit()
    p.light(1128, 560, 300, (190, 128, 60), 0.75)
    p.light(1128, 560, 40, (255, 220, 150), 0.8)
    return p


@plate
def black_fleet():
    p = Painting(14)
    p.sky(DUSK, 600, (214, 122, 92), 0.6, (420, 560), (255, 150, 80))
    p.sea(600, (190, 100, 70), (30, 30, 44), 420, (255, 170, 100))
    p.mist(470, 720, (196, 130, 110), 0.45)
    pen = p.begin()
    pen.ship(230, 640, 230, (40, 34, 38), (62, 54, 58), (20, 18, 20), True)
    pen.ship(1060, 650, 270, (40, 34, 38), (62, 54, 58), (20, 18, 20), True)
    p.commit(haze=(170, 96, 80), haze_amount=0.35)
    pen = p.begin()
    pen.ship(660, 780, 620, (28, 24, 28), (44, 38, 42), (16, 14, 16), True, lit=True)
    p.commit(0.16)
    p.mist(730, 900, (120, 80, 82), 0.5, 4)
    return p


@plate
def havana():
    p = Painting(15)
    p.sky([(0, (86, 120, 156)), (0.6, (206, 190, 164)), (1, (252, 222, 168))], 540, (255, 236, 200), 0.55, (1060, 420), (255, 224, 150), 0.8)
    p.land(542, 120, (150, 142, 140), 31, shape=lambda x: 0.3 + 0.5 * x)
    p.sea(540, (196, 184, 156), (38, 96, 112), 1060)
    pen = p.begin()
    x = 470
    for index, width in enumerate((92, 110, 84, 120, 96, 104, 130, 100)):
        pen.house(x, 580, width, 70 + (index * 41) % 84, (232, 212, 176) if index % 2 else (222, 192, 158), (186, 104, 72))
        x += width - 6
    for cx, radius in ((760, 54), (1010, 40)):
        pen.box((226, 206, 170), cx - radius, 400, radius * 2, 120)
        pen.oval((178, 116, 84), (cx, 400), (radius, radius * 0.9), 3)
        pen.line(INK, (cx, 400 - radius * 0.9), (cx, 400 - radius * 1.5), 4)
    p.commit(haze=(240, 214, 170), haze_amount=0.18)
    p.land(760, 190, (150, 128, 96), 36, shape=lambda x: max(0.0, 1 - max(0.0, x - 0.36) * 6), relief=0.8, ruggedness=0.25)
    pen = p.begin()
    pen.shape((208, 184, 144), [(-10, 420), (330, 420), (420, 480), (470, 620), (-10, 620)])
    pen.masonry(0, 432, 330, 180, (208, 184, 144), 7)
    for px in range(0, 330, 44):
        pen.box((208, 184, 144), px, 398, 26, 26)
    pen.box((216, 192, 150), 120, 250, 92, 172)
    pen.box((216, 192, 150), 108, 232, 116, 24)
    pen.line(INK, (166, 232), (166, 120), 6)
    pen.shape((42, 92, 112), [(166, 122), (270, 134), (262, 184), (166, 180)])
    pen.shape((226, 190, 118), [(214, 138), (232, 154), (214, 172), (196, 154)], 0)
    pen.ship(850, 790, 330, (120, 78, 50), (246, 232, 198), (42, 92, 112), facing=-1)
    p.commit()
    return p


@plate
def lighthouse():
    p = Painting(16)
    p.sky(NIGHT, 640, (92, 104, 132), 0.62)
    p.sea(640, (54, 72, 98), (14, 28, 46), 640, (170, 170, 150), 1.2)
    beam = p.begin()
    beam.shape((255, 236, 170, 86), [(716, 290), (1290, 130), (1290, 420)], 0)
    beam.shape((255, 236, 170, 60), [(660, 290), (-10, 200), (-10, 400)], 0)
    p.commit(0)
    p.land(860, 290, (74, 74, 84), 44, 5, lambda x: max(0.0, 1 - max(0.0, abs(x - 0.50) - 0.08) * 3.0), 0.9, 0.3)
    pen = p.begin()
    pen.shape((206, 200, 188), [(636, 640), (650, 340), (726, 340), (742, 640)])
    pen.shape((150, 146, 142), [(694, 640), (694, 340), (726, 340), (742, 640)], 0)
    for band in (420, 540):
        pen.shape((150, 62, 52), [(646, band), (732, band), (735, band + 46), (642, band + 46)], 2)
    pen.box((70, 58, 54), 636, 326, 104, 18)
    pen.box((255, 232, 150), 656, 262, 64, 64)
    for bar in (672, 688, 704):
        pen.line(INK, (bar, 262), (bar, 326), 4)
    pen.shape((92, 50, 44), [(646, 264), (688, 216), (730, 264)])
    pen.box((56, 40, 36), 676, 580, 28, 60, 2)
    pen.house(480, 668, 130, 76, (176, 168, 158), (98, 62, 56), lit=True)
    p.commit()
    p.light(688, 294, 90, (255, 220, 140), 0.9)
    p.light(545, 640, 60, (190, 130, 60), 0.4)
    return p


@plate
def dead_harbour():
    p = Painting(17)
    p.sky(GREY, 560, (226, 226, 218), 0.7)
    p.land(562, 170, (150, 156, 152), 51, shape=lambda x: 0.4 + 0.6 * abs(x - 0.4))
    p.sea(560, (172, 180, 176), (74, 92, 96), chop=0.5)
    p.mist(430, 640, (214, 216, 208), 0.8)
    p.land(700, 120, (112, 112, 94), 56, shape=lambda x: 0.55 + 0.3 * x)
    pen = p.begin()
    for x, width, height in ((640, 140, 120), (810, 110, 90), (950, 170, 150), (1140, 120, 100)):
        pen.house(x, 690, width, height, (168, 160, 144), ruined=True)
    pen.box((160, 152, 136), 420, 540, 70, 150)
    pen.shape((160, 152, 136), [(420, 540), (455, 480), (478, 520), (490, 540)])
    p.commit(haze=(206, 206, 198), haze_amount=0.28)
    pen = p.begin()
    for index, x in enumerate(range(60, 760, 84)):
        height = 110 + (index * 53) % 90
        pen.shape((82, 72, 62), [(x, 900), (x + 4, 900 - height), (x + 22, 892 - height), (x + 26, 900)])
    pen.shape((104, 92, 76), [(40, 800), (330, 794), (318, 824), (40, 830)])
    pen.shape((104, 92, 76), [(396, 806), (560, 830), (552, 856), (400, 832)])
    pen.shape((92, 80, 68), [(820, 880), (1120, 850), (1160, 890), (1100, 930), (860, 930)])
    for rib in range(6):
        pen.line((64, 54, 46), (850 + rib * 50, 888), (862 + rib * 50, 930), 6)
    trunk = (1180, 760)
    pen.curve((72, 62, 56), [trunk, (1176, 640), (1190, 560)], 16)
    for start, end in (((1178, 650), (1110, 560)), ((1184, 600), (1250, 520)), ((1190, 565), (1160, 480)), ((1140, 600), (1090, 590))):
        pen.line((72, 62, 56), start, end, 7)
    p.commit()
    p.mist(780, 1000, (196, 200, 194), 0.6, 3)
    return p


def kitchen(seed):
    p = Painting(seed)
    p.colour[:] = np.asarray((96, 66, 46), float)
    p.shade((140, 98, 66), noise(seed, 5, 5) * 0.6)
    pen = p.begin()
    pen.masonry(0, 0, WIDTH, 620, (112, 78, 56), 12)
    pen.shape((70, 48, 36), [(0, 0), (WIDTH, 0), (WIDTH, 44), (0, 60)])
    pen.box((116, 90, 72), 870, 190, 350, 440)
    pen.masonry(876, 196, 340, 430, (126, 100, 80), 9)
    pen.shape((34, 22, 18), [(920, 630), (920, 380), (960, 330), (1130, 330), (1170, 380), (1170, 630)])
    for x, height, colour in ((990, 120, (238, 120, 40)), (1040, 170, (250, 150, 50)), (1090, 130, (240, 126, 44)), (1040, 100, (255, 226, 130))):
        pen.shape(colour, [(x - 34, 624), (x - 14, 624 - height * 0.6), (x, 624 - height), (x + 16, 624 - height * 0.55), (x + 34, 624)], 0)
    pen.oval((30, 26, 26), (1045, 500), (62, 50), 4)
    pen.line((30, 26, 26), (1045, 336), (1045, 452), 6)
    p.commit()
    return p


@plate
def supper_table():
    p = kitchen(18)
    pen = p.begin()
    pen.box((60, 44, 36), 150, 130, 210, 270)
    for column in range(2):
        for row in range(3):
            pen.box((34, 48, 78), 162 + column * 98, 142 + row * 86, 90, 78, 2)
    for x in (130, 330, 530, 730):
        pen.box((104, 70, 46), x, 520, 14, 150, 2)
        pen.box((104, 70, 46), x + 86, 520, 14, 150, 2)
        for rail in (530, 572):
            pen.box((122, 84, 54), x, rail, 100, 18, 2)
    pen.shape((156, 104, 64), [(70, 640), (1000, 640), (1180, 940), (-40, 940)])
    for row in range(4):
        pen.line((112, 74, 48), (46 - row * 24, 700 + row * 62), (1036 + row * 38, 700 + row * 62), 4)
    pen.box((92, 60, 40), -40, 940, 1260, 60)
    for x, y in ((190, 700), (390, 700), (590, 700), (790, 700), (170, 860), (430, 866), (690, 866), (950, 860)):
        pen.oval((226, 218, 200), (x, y), (58, 21), 3)
        pen.oval((178, 122, 72), (x, y - 2), (40, 13), 2)
        pen.line((190, 186, 178), (x + 70, y - 14), (x + 82, y + 16), 5)
    pen.oval((86, 66, 56), (500, 780), (96, 38), 4)
    pen.oval((196, 146, 84), (500, 768), (80, 27), 3)
    pen.oval((206, 160, 96), (800, 784), (70, 26), 3)
    for x in (310, 660):
        pen.candle(x, 780, 70)
    p.commit()
    p.light(1045, 560, 280, (190, 100, 40), 0.6)
    for x in (310, 660):
        p.light(x, 696, 110, (190, 130, 60), 0.5)
    return p


@plate
def hearing():
    p = kitchen(19)
    pen = p.begin()
    pen.shape((156, 104, 64), [(-20, 620), (1300, 620), (1300, 1040), (-20, 1040)])
    for row in range(5):
        pen.line((112, 74, 48), (-20, 690 + row * 80), (1300, 694 + row * 80), 4)
    sheet = [(330, 690), (830, 676), (900, 1010), (290, 1020)]
    pen.shape((84, 54, 36), [(x + 14, y + 14) for x, y in sheet], 0)
    pen.shape((238, 222, 184), sheet)
    for row in range(6):
        y = 722 + row * 27
        pen.line((104, 78, 56), (380 - row * 3, y), (620 + (row * 67) % 170, y - 5), 4)
    pen.line((150, 36, 28), (362, 808), (770, 794), 7)
    for x, colour in ((440, (52, 76, 128)), (730, (156, 40, 32))):
        pen.shape(tint(colour, 0.8), [(x - 14, 936), (x - 30, 990), (x + 4, 982), (x + 30, 990), (x + 14, 936)], 2)
        pen.oval(colour, (x, 918), (44, 34), 4)
        pen.oval(tint(colour, 1.35), (x - 5, 913), (26, 20), 3)
    pen.oval((222, 214, 196), (1040, 800), (128, 54), 4)
    pen.oval((188, 128, 74), (1040, 788), (100, 36), 3)
    for x, y in ((1000, 780), (1060, 796), (1090, 776), (1030, 800)):
        pen.oval((226, 178, 112), (x, y), (13, 8))
    pen.line((196, 190, 180), (1130, 760), (1220, 680), 9)
    pen.line((206, 164, 74), (870, 730), (1000, 690), 10)
    pen.line((60, 44, 36), (860, 733), (872, 729), 9)
    pen.oval((62, 46, 40), (150, 730), (190, 64), 4)
    pen.shape((74, 54, 46), [(50, 730), (70, 560), (120, 530), (190, 530), (240, 560), (256, 730)])
    pen.shape((150, 112, 62), [(54, 700), (252, 700), (256, 730), (50, 730)], 2)
    p.commit()
    p.light(1045, 540, 340, (190, 104, 44), 0.6)
    return p


@plate
def vane():
    p = Painting(20)
    p.colour[:] = np.asarray((36, 24, 24), float)
    p.shade((70, 44, 34), noise(20, 4, 5, (1, 5)) * 0.6)
    pen = p.begin()
    for column in range(5):
        x = 170 + column * 192
        pen.box((86, 56, 38), x - 12, 90, 180, 470)
        for row in range(5):
            for pane in range(2):
                pen.box((150 - row * 6, 72 + row * 16, 70 + row * 4), x + 4 + pane * 78, 104 + row * 90, 70, 82, 2)
    pen.box((86, 56, 38), 130, 560, 1020, 30)
    p.commit()
    p.light(640, 470, 420, (190, 80, 44), 0.42)
    pen = p.begin()
    pen.shape((58, 36, 28), [(-10, 800), (1290, 800), (1290, 1040), (-10, 1040)])
    pen.person(640, 900, 640, (26, 22, 26), True, (150, 104, 80), arms=((-0.19, 0.50), (0.24, 0.62)))
    for side in (-1, 1):
        pen.shape((150, 36, 34), [(640 + side * 20, 400), (640 + side * 60, 396), (640 + side * 46, 560), (640 + side * 16, 560)], 2)
    for button in range(4):
        pen.oval((214, 170, 86), (640, 440 + button * 44), (8, 8), 2)
    pen.shape((226, 218, 202), [(612, 372), (668, 372), (640, 428)], 2)
    pen.shape((190, 44, 40), [(676, 300), (742, 262), (758, 300), (700, 322)], 2)
    pen.box((96, 62, 42), 180, 760, 260, 26)
    pen.candle(250, 762, 96)
    pen.oval((226, 214, 188), (350, 738), (34, 30), 3)
    pen.oval((40, 28, 26), (338, 736), (8, 9))
    pen.oval((40, 28, 26), (362, 736), (8, 9))
    pen.box((96, 62, 42), 850, 760, 260, 26)
    pen.candle(1040, 762, 80)
    p.commit(0.16)
    p.light(250, 640, 130, (200, 128, 56), 0.7)
    p.light(1040, 660, 120, (200, 128, 56), 0.6)
    return p


@plate
def blackwater():
    p = Painting(21)
    p.sky(NIGHT, 580, (70, 84, 112), 0.55)
    p.land(582, 170, (32, 42, 60), 61, shape=lambda x: 0.5 + 0.5 * x)
    p.sea(580, (50, 66, 90), (10, 18, 30), 860, (214, 132, 62), 0.6)
    p.land(690, 110, (38, 40, 46), 66, shape=lambda x: min(1.0, x * 1.4))
    pen = p.begin()
    for x, width, height in ((560, 120, 90), (700, 90, 130), (782, 160, 104), (960, 130, 110), (1100, 130, 150)):
        pen.house(x, 676, width, height, (74, 74, 82), ruined=True)
    pen.shape((60, 54, 52), [(480, 676), (1290, 676), (1290, 740), (520, 726)])
    pen.masonry(520, 684, 760, 46, (66, 60, 58), 3)
    for x, height, colour in ((848, 46, (236, 116, 40)), (866, 70, (250, 160, 62)), (884, 44, (240, 126, 44))):
        pen.shape(colour, [(x - 13, 676), (x, 676 - height), (x + 13, 676)], 0)
    pen.person(806, 678, 84, (26, 26, 30))
    pen.person(930, 678, 78, (30, 28, 32), True)
    pen.ship(270, 830, 330, (30, 26, 28), (86, 86, 92), (44, 40, 42), furled=True)
    p.commit()
    p.light(866, 650, 90, (230, 130, 56), 0.95)
    p.light(866, 650, 260, (120, 60, 24), 0.4)
    return p


@plate
def grave():
    p = Painting(22)
    p.sky([(0, (104, 124, 158)), (0.6, (212, 180, 160)), (1, (250, 214, 162))], 520, (255, 226, 196), 0.5, (300, 440), (255, 220, 160), 0.8)
    p.sea(520, (212, 180, 150), (70, 104, 122), 300)
    top = p.land(1040, 420, (128, 134, 84), 71, 3, lambda x: 0.72 + 0.28 * x, 0.6)
    pen = p.begin()

    def slope(x):
        return top[max(0, min(WIDTH - 1, int(x)))]
    for index in range(8):
        x = 90 + index * 150
        pen.headstone(x, slope(x) + 52 + index * 9, 92 + index * 11)
    pen.cross(1200, slope(1200) + 160, 230)
    pen.grass(0, WIDTH, lambda x: slope(x) + pen.chance.uniform(10, 330), 34, (138, 146, 84), 900)
    for index, colour in enumerate(((198, 66, 60), (238, 206, 110), (226, 226, 220), (188, 92, 130), (238, 206, 110))):
        x = 1130 + index * 22
        pen.line((82, 110, 62), (x, slope(1200) + 176), (x + 5, slope(1200) + 140), 4)
        pen.oval(colour, (x + 5, slope(1200) + 134), (12, 11), 2)
    for x, y, span in ((620, 190, 30), (720, 240, 22)):
        pen.gull(x, y, span)
    pen.ship(420, 556, 96, sails=(250, 232, 200))
    p.commit()
    return p


@plate
def storm():
    p = Painting(23)
    p.sky([(0, (28, 34, 46)), (0.6, (62, 74, 86)), (1, (120, 132, 134))], 560, (112, 120, 128), 0.85)
    pen = p.begin()
    bolt = [(930, 0), (900, 110), (950, 180), (890, 300), (930, 350), (880, 520)]
    pen.curve((250, 250, 236), bolt, 8)
    pen.curve((250, 250, 236), [(950, 180), (1010, 260), (1000, 330)], 5)
    p.commit(0)
    p.light(920, 240, 130, (190, 200, 220), 0.7)
    p.sea(560, (84, 102, 108), (26, 48, 58), chop=1.5)
    for order, (base, height, shade) in enumerate(((760, 190, (52, 82, 90)), (900, 230, (38, 66, 76)), (1040, 250, (26, 48, 60)))):
        if order == 1:
            pen = p.begin()
            pen.ship(560, 730, 440, (76, 52, 40), (206, 200, 186), (120, 50, 44), tilt=-0.24)
            p.commit()
        pen = p.begin()
        crest = [(x, base - height * (0.30 + 0.5 * abs(math.sin(x / (250 - order * 26) + order * 1.9)) ** 0.8)) for x in range(-20, WIDTH + 40, 20)]
        pen.shape(shade, [(-20, HEIGHT + 10), *crest, (WIDTH + 20, HEIGHT + 10)], 0)
        for lift, width, colour in ((0, 13, (232, 240, 236)), (20, 7, (170, 192, 194)), (50, 5, tint(shade, 1.4)), (90, 4, tint(shade, 1.25))):
            pen.curve(colour, [(x, y + lift + pen.chance.uniform(-5, 5)) for x, y in crest], width)
        for x, y in crest[::2]:
            for _ in range(5):
                pen.oval((230, 238, 234), (x + pen.chance.uniform(-20, 20), y - pen.chance.uniform(0, 34)), (3, 3))
        p.commit()
    rain = p.begin()
    for _ in range(330):
        x, y = rain.chance.uniform(0, WIDTH + 200), rain.chance.uniform(-60, HEIGHT)
        rain.line((206, 216, 220, 86), (x, y), (x - 26, y + 74), 2)
    p.commit(0)
    return p


@plate
def fort():
    p = Painting(24)
    p.sky(DAY, 600, cover=0.6)
    p.sea(600, (110, 170, 176), (40, 104, 118), chop=0.7)
    p.land(1040, 380, (150, 138, 92), 81, 4, relief=0.7, ruggedness=0.2)
    pen = p.begin()
    wall = (188, 170, 134)
    pen.shape(wall, [(140, 720), (170, 440), (470, 440), (500, 500), (800, 500), (830, 420), (1120, 420), (1160, 720)])
    pen.shape(tint(wall, 0.74), [(500, 500), (800, 500), (800, 720), (500, 720)])
    pen.masonry(180, 450, 280, 260, wall, 9)
    pen.masonry(840, 432, 270, 280, wall, 9)
    pen.masonry(510, 510, 280, 200, tint(wall, 0.74), 7)
    for left, right, y in ((170, 470, 440), (500, 800, 500), (830, 1120, 420)):
        for x in range(left, right - 30, 62):
            if pen.chance.random() < 0.8:
                pen.box(wall, x, y - 34, 40, 36)
    pen.shape((44, 32, 28), [(610, 720), (610, 610), (650, 566), (690, 610), (690, 720)])
    for bar in range(620, 690, 16):
        pen.line((96, 82, 66), (bar, 590), (bar, 720), 5)
    pen.curve((86, 64, 46), [(980, 386), (984, 250), (1010, 160)], 10)
    pen.shape((172, 60, 50), [(1006, 164), (1080, 190), (1040, 206), (1076, 232), (1000, 226)])
    pen.person(330, 408, 82, (178, 52, 44), True)
    pen.line((72, 52, 38), (344, 366), (396, 330), 5)
    for x, y, size in ((250, 800, 1.0), (560, 806, 1.2), (930, 810, 1.1), (1040, 770, 0.8)):
        pen.oval((228, 220, 204), (x, y), (34 * size, 20 * size), 3)
        pen.oval((228, 220, 204), (x + 36 * size, y - 20 * size), (13 * size, 11 * size), 3)
        pen.line(INK, (x + 34 * size, y - 30 * size), (x + 24 * size, y - 46 * size), 4)
        for leg in (-20, -10, 14, 24):
            pen.line(INK, (x + leg * size, y + 14 * size), (x + leg * size, y + 42 * size), 5)
    pen.grass(0, WIDTH, lambda x: pen.chance.uniform(760, 1000), 30, (142, 140, 82), 600)
    p.commit()
    return p


@plate
def folly():
    p = Painting(25)
    p.sky([(0, (88, 144, 184)), (0.7, (196, 212, 204)), (1, (244, 226, 184))], 600, cover=0.4, sun=(1050, 190), sun_colour=(255, 246, 212), glow=0.7)
    p.sea(600, (132, 192, 188), (60, 150, 154), chop=0.5)
    p.land(1040, 380, (224, 200, 148), 91, 3, relief=0.35, ruggedness=0.25)
    pen = p.begin()
    marble = (232, 226, 212)
    for x in (120, 250, 380, 1060, 1180):
        height = 300 if x != 250 else 170
        pen.box(marble, x, 760 - height, 46, height)
        pen.box(tint(marble, 0.7), x + 30, 760 - height, 16, height, 0)
        pen.box(marble, x - 12, 744, 70, 20)
        if height == 300:
            pen.box(marble, x - 12, 760 - height - 16, 70, 18)
    pen.box(marble, 100, 420, 90, 26)
    steps = 13
    for step in range(steps):
        left, y = 470 + step * 38, 800 - step * 38
        pen.box(tint(marble, 0.80), left, y - 38, 1000 - left, 40, 2)
        pen.box(marble, left - 8, y - 46, 1008 - left, 13, 2)
    pen.shape(tint(marble, 0.62), [(964, 800), (1000, 800), (1000, 306), (964, 306)], 2)
    pen.curve(tint(marble, 0.7), [(470, 690), (956, 204)], 11)
    for step in range(0, steps, 2):
        pen.line(tint(marble, 0.7), (474 + step * 38, 760 - step * 38), (474 + step * 38, 688 - step * 38), 7)
    pen.box((150, 108, 68), 120, 820, 210, 140)
    for row in range(3):
        pen.line((104, 72, 46), (120, 866 + row * 34), (330, 866 + row * 34), 4)
    for x, y, size in ((180, 806, 34), (262, 802, 36), (400, 930, 44)):
        pen.shape((244, 240, 230), [(x - size, y - size * 0.6), (x + size, y - size * 0.6), (x + size * 0.75, y + size * 0.6), (x - size * 0.75, y + size * 0.6)])
        pen.oval((250, 246, 238), (x, y - size * 0.6), (size, size * 0.26), 3)
        pen.oval((206, 160, 74), (x, y), (size * 0.24, size * 0.2), 2)
        pen.curve((206, 160, 74), [(x + size, y - size * 0.4), (x + size * 1.5, y - size * 0.1), (x + size * 0.86, y + size * 0.3)], 6)
    pen.curve((96, 128, 72), [(640, 906), (690, 890), (740, 896), (790, 884), (850, 900), (900, 892)], 14)
    pen.oval((96, 128, 72), (632, 902), (20, 12), 2)
    for x, y in ((690, 892), (760, 890)):
        pen.line((96, 128, 72), (x, y), (x - 18, y + 26), 6)
        pen.line((96, 128, 72), (x, y), (x + 16, y - 24), 6)
    pen.palm(1240, 860, 300, lean=-0.25)
    p.commit()
    return p


@plate
def chapel():
    p = Painting(26)
    p.sky([(0, (120, 140, 150)), (0.7, (200, 200, 180)), (1, (232, 222, 188))], 620, (240, 234, 214), 0.65)
    p.land(640, 220, (128, 144, 120), 101, 4, lambda x: 0.6 + 0.4 * x)
    p.land(1040, 430, (120, 134, 84), 104, 3, relief=0.5, ruggedness=0.12)
    pen = p.begin()
    stone = (204, 194, 170)
    pen.box(stone, 520, 420, 440, 330)
    pen.masonry(526, 426, 428, 318, stone, 9)
    pen.shape((124, 84, 68), [(494, 424), (560, 280), (920, 280), (986, 424)])
    for step in range(1, 9):
        pen.line((92, 60, 50), (494 + step * 54, 420), (560 + step * 40, 284), 3)
    pen.box(stone, 360, 250, 170, 500)
    pen.masonry(366, 256, 158, 488, stone, 13)
    pen.shape((124, 84, 68), [(340, 252), (445, 70), (550, 252)])
    pen.line(INK, (445, 72), (445, 14), 6)
    pen.line(INK, (426, 34), (464, 34), 6)
    pen.shape((56, 48, 46), [(412, 340), (412, 300), (445, 270), (478, 300), (478, 340)])
    pen.shape((74, 50, 38), [(398, 750), (398, 610), (445, 556), (492, 610), (492, 750)])
    pen.line(INK, (445, 560), (445, 750), 4)
    for x in (600, 730, 860):
        pen.shape((66, 72, 86), [(x, 640), (x, 540), (x + 27, 506), (x + 54, 540), (x + 54, 640)])
    pen.shape(tint(stone, 0.9), [(380, 750), (510, 750), (534, 784), (356, 784)])
    for index, colour in enumerate(((206, 62, 58), (240, 206, 104), (236, 232, 222), (196, 92, 134), (240, 206, 104), (206, 62, 58))):
        pen.oval(colour, (410 + index * 13, 754 - (index % 2) * 9), (12, 11), 2)
    for x, base, height in ((120, 850, 110), (260, 900, 100), (660, 880, 104), (800, 930, 122), (960, 860, 96), (1100, 910, 118), (1210, 850, 92)):
        pen.headstone(x, base, height)
    pen.grass(0, WIDTH, lambda x: pen.chance.uniform(800, 1020), 74, (116, 134, 74), 1500)
    p.commit()
    return p


def main():
    pygame.init()
    pygame.display.set_mode((1, 1))
    for name in sys.argv[1:] or PLATES:
        PLATES[name]().save(name)
        print(name)


if __name__ == "__main__":
    main()
