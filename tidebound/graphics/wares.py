"""Pictures of the things a shipyard sells, drawn to be recognised at a glance."""
import math
import random

import pygame

from .canvas import Canvas, blend, shade, smooth_path
from .emblems import draw_emblem

WIDTH, HEIGHT = 128, 92
OAK, DARK_OAK = (138, 92, 54), (84, 54, 32)
IRON, BRASS, ROPE = (62, 60, 60), (204, 160, 82), (196, 164, 112)
SHADOW = (30, 18, 8, 70)

# length, bore radius, metal, carriage
GUNS = {
    "Standard Culverins": (78, 6.4, (70, 66, 62), "truck"),
    "Long Nines": (98, 5.2, (104, 110, 116), "truck"),
    "Demi-cannons": (82, 9.4, (56, 54, 56), "truck"),
    "Carronades": (52, 10.4, (150, 108, 58), "slide"),
    "Swivel Guns": (54, 4.2, (200, 160, 88), "swivel"),
    "Pursuit Guns": (90, 4.2, (168, 122, 66), "truck"),
    "Salvaged Guns": (64, 6.6, (128, 84, 54), "patched"),
}
# half-width of the head and foot, drop, tint, how it is made
SAIL_CUTS = {
    "Standard Canvas": (36, 44, 62, 1.0, "square"),
    "Racing Cut": (25, 40, 70, 1.06, "square"),
    "Reefed Racing Cut": (27, 39, 56, 1.04, "reefed"),
    "Fine-weave Canvas": (36, 46, 62, 1.12, "fine"),
    "Heavy Weather Canvas": (38, 44, 52, 0.84, "banded"),
    "Storm Canvas": (30, 34, 38, 0.72, "storm"),
    "Trade Canvas": (46, 52, 56, 0.94, "square"),
    "Corsair Canvas": (33, 47, 60, 0.80, "ragged"),
    "Patchwork Canvas": (36, 44, 60, 0.92, "patched"),
    "Lateen Cut": (0, 0, 0, 1.0, "lateen"),
    "Brailed Lateen": (0, 0, 0, 1.04, "brailed"),
}
# length, depth, rake of the bow, what sets it apart
HULL_FORMS = {
    "Balanced Keel": (92, 25, 15, ""),
    "Racing Keel": (104, 18, 26, "fine"),
    "Raider’s Hull": (98, 21, 24, "ram"),
    "Merchant's Hull": (92, 34, 8, "round"),
    "Armoured Keel": (94, 28, 12, "iron"),
    "Shallow-draught Hull": (98, 14, 16, "flat"),
    "Salvaged Framing": (90, 26, 12, "patched"),
}


class WarePainter:
    def __init__(self, detail):
        self.canvas = Canvas(WIDTH, HEIGHT, detail)

    def cannon(self, name, dx=0.0, dy=0.0):
        length, bore, metal, carriage = GUNS.get(name, GUNS["Standard Culverins"])
        canvas = self.canvas
        breech, axis = (WIDTH - length) / 2 - 2 + dx, 40 + dy
        ground = 78 + dy
        canvas.ellipse(SHADOW, (WIDTH / 2 + dx, ground), (length * 0.52, 5))
        if carriage == "swivel":
            canvas.line(DARK_OAK, (62 + dx, 50 + dy), (62 + dx, ground), 9)
            canvas.line(OAK, (60.5 + dx, 50 + dy), (60.5 + dx, ground), 4)
            canvas.outline(IRON, [(54 + dx, axis), (57 + dx, 51 + dy), (67 + dx, 51 + dy), (70 + dx, axis)], 2.6, False)
            canvas.line(DARK_OAK, (breech - 4, axis), (breech - 21, axis + 7), 3)
        elif carriage == "slide":
            canvas.polygon(DARK_OAK, [(24 + dx, 62 + dy), (104 + dx, 62 + dy), (104 + dx, 73 + dy), (24 + dx, 73 + dy)])
            canvas.polygon(OAK, [(26 + dx, 63 + dy), (102 + dx, 63 + dy), (102 + dx, 67 + dy), (26 + dx, 67 + dy)])
            canvas.polygon(shade(OAK, 0.86), [(40 + dx, 48 + dy), (84 + dx, 48 + dy), (90 + dx, 62 + dy), (34 + dx, 62 + dy)])
            for x in (30, 98):
                canvas.circle(IRON, (x + dx, 75 + dy), 4)
        else:
            wood = shade(OAK, 0.82) if carriage == "patched" else OAK
            steps = [(breech + 2, 50 + dy), (breech + 14, 50 + dy), (breech + 14, 46 + dy), (breech + 28, 46 + dy), (breech + 28, axis + 1),
                     (breech + 46, axis + 1), (breech + 50, 68 + dy), (breech - 2, 68 + dy)]
            canvas.polygon(DARK_OAK, [(x + 1.4, y + 1.6) for x, y in steps])
            canvas.polygon(wood, steps)
            canvas.outline(DARK_OAK, steps, 0.9)
            if carriage == "patched":
                canvas.polygon(shade(OAK, 1.12), [(breech + 8, 54 + dy), (breech + 30, 52 + dy), (breech + 31, 59 + dy), (breech + 9, 61 + dy)])
            for x, radius in ((breech + 7, 8), (breech + 40, 9)):
                canvas.circle(DARK_OAK, (x, ground - radius), radius)
                canvas.circle(shade(wood, 0.92), (x, ground - radius), radius - 1.6)
                canvas.circle(IRON, (x, ground - radius), 2.2)
        self.barrel(breech, axis, length, bore, metal, patched=carriage == "patched")

    def barrel(self, breech, axis, length, bore, metal, patched=False):
        canvas = self.canvas
        muzzle = breech + length

        def half(along):
            return bore * (1.32 - 0.42 * along)
        profile = [(0.0, half(0.0)), (0.30, half(0.26)), (0.34, half(0.40)), (0.60, half(0.62)), (0.64, half(0.74)), (0.92, half(1.0)), (0.955, half(0.55)), (1.0, half(0.6))]
        upper = [(breech + length * along, axis - radius) for along, radius in profile]
        lower = [(breech + length * along, axis + radius) for along, radius in profile]
        canvas.circle(shade(metal, 0.7), (breech - 5, axis), bore * 0.56)
        canvas.line(shade(metal, 0.7), (breech - 5, axis), (breech + 2, axis), bore * 0.62)
        canvas.polygon(shade(metal, 0.62), upper + lower[::-1])
        canvas.polygon(metal, [(x, y * 0.92 + axis * 0.08) for x, y in upper] + [(x, axis + (y - axis) * 0.42) for x, y in lower[::-1]])
        canvas.polygon(shade(metal, 1.5), [(x, axis - (axis - y) * 0.76) for x, y in upper] + [(x, axis - (axis - y) * 0.44) for x, y in upper[::-1]])
        for along in (0.02, 0.32, 0.62, 0.95):
            x, radius = breech + length * along, bore * (1.38 - 0.42 * along)
            canvas.line(shade(metal, 0.5), (x + 1.2, axis - radius), (x + 1.2, axis + radius), 1.6)
            canvas.line(shade(metal, 1.25), (x, axis - radius), (x, axis + radius), 1.4)
        canvas.ellipse((18, 15, 14), (muzzle, axis), (1.8, bore * 0.62))
        canvas.circle(shade(metal, 0.55), (breech + length * 0.45, axis + bore * 0.3), bore * 0.46)
        canvas.circle(shade(metal, 1.2), (breech + length * 0.45 - 0.5, axis + bore * 0.3 - 0.5), bore * 0.28)
        if patched:
            for along, tone in ((0.2, 0.75), (0.52, 1.25), (0.78, 0.7)):
                canvas.circle(shade(metal, tone), (breech + length * along, axis - bore * 0.2), bore * 0.5)
            canvas.line(ROPE, (breech + length * 0.72, axis - bore * 1.1), (breech + length * 0.70, axis + bore * 1.1), 2.2)

    def flag(self, field, symbol, mark):
        canvas = self.canvas
        left, middle, fly, drop = 26, 42, 84, 50
        canvas.line(DARK_OAK, (left - 3, 6), (left - 3, 88), 4)
        canvas.line(shade(OAK, 1.2), (left - 3.8, 6), (left - 3.8, 88), 1.4)
        canvas.circle(BRASS, (left - 3, 6), 3.4)
        if mark == "none":
            canvas.outline(ROPE, smooth_path([(left, 14), (left + 9, 40), (left + 2, 66), (left - 1, 80)]), 1.6, False)
            return

        def place(along, across):
            wave = math.sin(along / fly * 7.0) * 4.6 * (along / fly) ** 0.6
            return left + along, middle + across + wave
        steps = 28
        for step in range(steps):
            near, far = fly * step / steps, fly * (step + 1) / steps + 0.4
            light = 1.0 + 0.24 * math.cos((near + far) / 2 / fly * 7.0)
            canvas.polygon(shade(field, light) if sum(field) > 120 else blend(field, (120, 116, 110), max(0.0, light - 1.0) * 0.8),
                           [place(near, -drop / 2), place(far, -drop / 2), place(far, drop / 2), place(near, drop / 2)])
        upright = {"skull": 1, "crossbones": 1, "anchor": 1, "star": -1}.get(mark)
        draw_emblem(canvas, mark, symbol, field, (lambda along, across: place(fly * 0.48 + across, along * upright)) if upright
                    else (lambda along, across: place(fly * 0.48 + along, across)), drop)
        edge = [place(fly * step / steps, -drop / 2) for step in range(steps + 1)] + [place(fly * step / steps, drop / 2) for step in range(steps, -1, -1)]
        canvas.outline(shade(field, 0.5), edge, 0.9)

    def sail(self, colour, stripe=None, pattern="plain", cut="Standard Canvas"):
        head, foot, drop, tint, make = SAIL_CUTS.get(cut, SAIL_CUTS["Standard Canvas"])
        colour = shade(colour, tint)
        if make in {"lateen", "brailed"}:
            self.lateen_sail(colour, make == "brailed")
            return
        canvas, top, centre = self.canvas, 13, WIDTH / 2
        drop = min(drop, 68)

        def place(across, down):
            """across runs -1..1 and down 0..1 over a cloth that bellies towards the viewer."""
            half = head + (foot - head) * down + 3.0 * math.sin(down * math.pi)
            return centre + across * half, top + drop * down - 7.0 * down * (1 - across * across)
        slices = 26
        for index in range(slices):
            near, far = -1 + 2 * index / slices, -1 + 2 * (index + 1) / slices + 0.02
            light = 0.80 + 0.32 * math.cos((near + 0.25) * 1.25)
            rows = [step / 8 for step in range(9)]
            canvas.polygon(shade(colour, light), [place(near, row) for row in rows] + [place(min(1.0, far), row) for row in reversed(rows)])
        self.sail_pattern(place, colour, stripe, pattern, drop)
        for seam in (-0.6, -0.2, 0.2, 0.6):
            canvas.outline(shade(colour, 0.80), [place(seam, step / 8) for step in range(9)], 0.45, False)
        self.sail_make(place, colour, make, drop)
        border = [place(-1 + step / 6, 0) for step in range(13)] + [place(1, step / 8) for step in range(9)]
        border += [place(1 - step / 6, 1) for step in range(13)] + [place(-1, 1 - step / 8) for step in range(9)]
        canvas.outline(shade(colour, 0.52), border, 1.0)
        for side in (-1, 1):
            corner = place(side, 1)
            canvas.line(ROPE, corner, (corner[0] + side * 7, 90), 1.1)
        canvas.line(DARK_OAK, (centre - head - 9, top), (centre + head + 9, top), 5)
        canvas.line(shade(OAK, 1.2), (centre - head - 9, top - 1), (centre + head + 9, top - 1), 1.8)

    def sail_pattern(self, place, colour, stripe, pattern, drop):
        canvas, stripe = self.canvas, stripe or shade(colour, 0.7)

        def band(first, last, start=0.0, end=1.0):
            rows = [start + (end - start) * step / 8 for step in range(9)]
            light = 0.86 + 0.26 * math.cos(((first + last) / 2 + 0.25) * 1.25)
            canvas.polygon(shade(stripe, light), [place(first, row) for row in rows] + [place(last, row) for row in reversed(rows)])
        if pattern == "stripes":
            for centre in (-0.8, -0.4, 0.0, 0.4, 0.8):
                band(centre - 0.11, centre + 0.11)
        elif pattern == "panels":
            for index in range(3):
                band(-1 + index * 0.8, -1 + index * 0.8 + 0.4)
        elif pattern == "checks":
            for column in range(6):
                for row in range(4):
                    if (column + row) % 2 == 0:
                        band(-1 + column / 3, -1 + (column + 1) / 3, row / 4, (row + 1) / 4)
        elif pattern == "sunburst":
            middle = place(0, 0.56)
            for ray in range(16):
                angle = ray * math.tau / 16
                reach = 0.86
                tips = [place(max(-1, min(1, math.cos(angle + turn) * reach)), max(0, min(1, 0.56 + math.sin(angle + turn) * reach * 0.62))) for turn in (-0.085, 0.085)]
                canvas.polygon(stripe, [middle, *tips])
            canvas.circle(stripe, middle, drop * 0.19)
            canvas.circle(shade(stripe, 1.3), middle, drop * 0.13)
        elif pattern == "corsair":
            middle = place(0, 0.5)
            draw_emblem(canvas, "crossbones", stripe, shade(colour, 1.0), lambda along, across: (middle[0] + across, middle[1] + along), drop * 1.15)

    def sail_make(self, place, colour, make, drop):
        canvas = self.canvas
        dark, light = shade(colour, 0.62), shade(colour, 1.18)

        def across(down, tone, width):
            canvas.outline(tone, [place(-1 + step / 8, down) for step in range(17)], width, False)
        if make == "reefed":
            for down, tone, width in ((0.05, dark, 7.5), (0.03, light, 4.0)):
                across(down, tone, width)
            for step in range(9):
                x, y = place(-0.9 + step * 0.225, 0.05)
                canvas.line(ROPE, (x, y - 4), (x, y + 5), 1.2)
        elif make in {"banded", "storm"}:
            for down in (0.24, 0.5) if make == "banded" else (0.3, 0.6):
                across(down, dark, 3.6)
                across(down - 0.015, light, 1.0)
                for step in range(9):
                    x, y = place(-0.88 + step * 0.22, down)
                    canvas.line(ROPE, (x, y), (x, y + 6), 0.9)
            if make == "storm":
                canvas.outline(dark, [place(-1, 0), place(1, 1)], 1.6, False)
                canvas.outline(dark, [place(1, 0), place(-1, 1)], 1.6, False)
        elif make == "fine":
            for step in range(1, 12):
                across(step / 12, shade(colour, 1.10 if step % 2 else 0.94), 0.5)
        elif make == "patched":
            chance = random.Random(4)
            for _ in range(9):
                x, y = chance.uniform(-0.8, 0.45), chance.uniform(0.06, 0.66)
                wide, tall = chance.uniform(0.25, 0.42), chance.uniform(0.16, 0.28)
                corners = [place(x, y), place(x + wide, y + 0.03), place(x + wide * 0.94, y + tall), place(x + 0.03, y + tall * 0.92)]
                canvas.polygon(chance.choice(((176, 146, 100), (150, 118, 84), (204, 188, 150), (134, 132, 120))), corners)
                canvas.outline(dark, corners, 0.9)
        elif make == "ragged":
            for start in (-0.7, -0.15, 0.5):
                canvas.polygon((0, 0, 0, 0), [place(start, 1.02), place(start + 0.09, 0.76), place(start + 0.18, 1.02)])

    def lateen_sail(self, colour, brailed):
        canvas = self.canvas
        fore, peak, clew = (18, 74), (92, 8), (108, 78)
        steps = 24
        for index in range(steps):
            near, far = index / steps, (index + 1.05) / steps
            light = 0.80 + 0.32 * math.sin((near * 0.9 + 0.08) * math.pi)
            canvas.polygon(shade(colour, light), [self.lateen_point(fore, peak, clew, near, 0), self.lateen_point(fore, peak, clew, far, 0),
                                                  self.lateen_point(fore, peak, clew, far, 1), self.lateen_point(fore, peak, clew, near, 1)])
        for t in (0.25, 0.45, 0.65, 0.82):
            canvas.line(shade(colour, 0.78), self.lateen_point(fore, peak, clew, t, 0), self.lateen_point(fore, peak, clew, t, 1), 0.6)
        foot = [self.lateen_point(fore, peak, clew, step / 12, 1) for step in range(13)]
        canvas.outline(shade(colour, 0.5), [fore, *foot, peak], 1.0)
        if brailed:
            for t, reach in ((0.40, 0.74), (0.62, 0.74), (0.84, 0.76)):
                start, end = self.lateen_point(fore, peak, clew, t, 0), self.lateen_point(fore, peak, clew, t * 0.96, reach)
                canvas.line(ROPE, start, end, 1.5)
                canvas.circle(shade(colour, 0.55), end, 1.8)
        canvas.line(DARK_OAK, (62, 24), (62, 90), 5)
        canvas.line(DARK_OAK, (10, 82), (98, 3), 4.4)
        canvas.line(shade(OAK, 1.2), (9.6, 81), (97.6, 2.2), 1.6)

    @staticmethod
    def lateen_point(fore, peak, clew, along, down):
        """A point on a three-cornered sail: along the yard from its foot, and down from the yard to the leech."""
        yard = (fore[0] + (peak[0] - fore[0]) * along, fore[1] + (peak[1] - fore[1]) * along)
        edge = (fore[0] + (clew[0] - fore[0]) * along + 6 * math.sin(along * math.pi), fore[1] + (clew[1] - fore[1]) * along + 7 * math.sin(along * math.pi))
        return yard[0] + (edge[0] - yard[0]) * down, yard[1] + (edge[1] - yard[1]) * down

    def hull_side(self, colour, trim, make=""):
        """A stretch of a ship's side, to show paint."""
        canvas = self.canvas

        def sheer(x, y):
            return x, y + ((x - 60) / 60) ** 2 * -9 + 6
        rows = 11
        chance = random.Random(2)
        for row in range(rows):
            upper, lower = 14 + row * 5.6, 14 + (row + 1) * 5.6 + 0.6
            tone = shade(colour, 1.22 - row * 0.062)
            for board in range(5):
                start, end = 6 + board * 29 - (row % 2) * 12, 6 + (board + 1) * 29 - (row % 2) * 12
                start, end = max(6, start), min(122, end)
                if make == "patched":
                    tone = shade(chance.choice(((103, 76, 49), (126, 92, 60), (84, 62, 44), (112, 96, 74))), 1.18 - row * 0.05)
                if end > start:
                    middle = (start + end) / 2
                    canvas.polygon(tone, [sheer(start, upper), sheer(middle, upper), sheer(end, upper), sheer(end, lower), sheer(middle, lower), sheer(start, lower)])
                    canvas.line(shade(tone, 0.72), sheer(end, upper), sheer(end, lower), 0.6)
            canvas.outline(shade(colour, 0.62), [sheer(x, lower - 0.4) for x in range(6, 123, 6)], 0.6, False)
        if make == "copper":
            for row in range(4):
                for plate in range(9):
                    x, y = 6 + plate * 13 - (row % 2) * 6, 51 + row * 6.4
                    corners = [sheer(max(6, x), y), sheer(min(122, x + 12.4), y), sheer(min(122, x + 12.4), y + 6), sheer(max(6, x), y + 6)]
                    canvas.polygon(shade((190, 112, 66) if (plate + row) % 3 else (120, 146, 118), 1.05 - row * 0.05), corners)
                    canvas.outline((96, 56, 36), corners, 0.5)
        for y, width in ((14, 4.2), (43, 3.2)):
            canvas.outline(shade(trim, 0.55), [sheer(x, y + 1) for x in range(6, 123, 6)], width + 1.2, False)
            canvas.outline(trim, [sheer(x, y) for x in range(6, 123, 6)], width, False)
        for x in (24, 54, 84):
            port = [sheer(x, 23), sheer(x + 14, 23), sheer(x + 14, 35), sheer(x, 35)]
            canvas.polygon((22, 15, 12), port)
            canvas.outline(trim, port, 1.6)
            muzzle = sheer(x + 7, 29.5)
            canvas.circle(shade(IRON, 1.2), muzzle, 3.6)
            canvas.circle((12, 10, 10), muzzle, 2.0)

    def hull_form(self, name):
        length, depth, rake, make = HULL_FORMS.get(name, HULL_FORMS["Balanced Keel"])
        canvas = self.canvas
        left, right, deck, water = (WIDTH - length) / 2 - 4, (WIDTH + length) / 2 - 4, 40, 56
        keel = deck + 12 + depth
        belly = {"round": 1.0, "flat": 1.0, "fine": 0.45}.get(make, 0.7)
        bottom = [(left + 6, keel - 3), (left + 16, keel), (right - rake * 1.2, keel), (right - rake * 0.35, keel - depth * 0.5 * belly - 3)]
        stem = [(right + 2, deck + 6), (right + 9, deck - 8)]
        outline = [(left - 4, deck - 14), (left + 12, deck - 14), (left + 18, deck - 3), (right - 22, deck), (right - 6, deck - 5), *stem[::-1], *bottom[::-1], (left, deck + 8)]
        colour = OAK if make != "patched" else (120, 94, 66)
        canvas.polygon(shade(colour, 0.62), outline)
        canvas.polygon(colour, [(x, min(y, water + 2)) for x, y in outline])
        chance = random.Random(6)
        for row in range(1, 9):
            y = deck - 4 + row * (keel - deck + 4) / 9
            inset = max(0.0, (y - deck - 8) / max(1.0, keel - deck - 8))
            start, end = left + 1 + inset * 5, right + 3 - inset ** 1.6 * rake * 1.25
            canvas.line(shade(colour, 0.52), (start, y), (end, y), 0.7)
            if make == "patched":
                x = chance.uniform(start, end - 26)
                canvas.line(chance.choice(((164, 128, 84), (92, 70, 50), (138, 128, 108))), (x, y + 1.8), (x + chance.uniform(12, 24), y + 1.8), 3.2)
        if make == "iron":
            for x in range(round(left) + 10, round(right) - 6, 13):
                canvas.line(shade(IRON, 0.7), (x + 1, deck), (x + 1, keel - 1), 3.4)
                canvas.line(shade(IRON, 1.5), (x, deck), (x, keel - 1), 2.4)
                for y in range(round(deck) + 4, round(keel), 7):
                    canvas.circle((170, 170, 170), (x, y), 0.8)
        if make == "ram":
            canvas.polygon(shade(IRON, 1.2), [(right - 4, water - 6), (right + 15, water - 1), (right - 6, water + 5)])
        canvas.outline(BRASS, [(left - 4, deck - 12), (left + 12, deck - 12), (left + 18, deck - 1), (right - 22, deck + 2), (right - 6, deck - 3), (right + 8, deck - 7)], 1.8, False)
        canvas.outline(DARK_OAK, outline, 1.1)
        for along, tall in ((0.25, 24), (0.55, 31), (0.82, 24)):
            x = left + (right - left) * along
            canvas.line(DARK_OAK, (x, deck - 2), (x, deck - tall), 2.4)
        canvas.line(DARK_OAK, (right + 6, deck - 7), (right + 21, deck - 15), 2.2)
        wave = [(4 + step * 4, water + math.sin(step * 0.9) * 1.6) for step in range(31)]
        sea = canvas.layer()
        canvas.polygon((48, 118, 140, 118), [*wave, (124, 90), (4, 90)], sea)
        canvas.outline((232, 246, 242, 230), wave, 1.1, False, sea)
        canvas.composite(sea)

    def figurehead(self):
        canvas = self.canvas
        canvas.polygon(DARK_OAK, [(4, 40), (40, 34), (66, 62), (30, 90), (4, 90)])
        canvas.polygon(OAK, [(4, 44), (38, 38), (60, 62), (27, 88), (4, 88)])
        body = smooth_path([(34, 72), (52, 66), (66, 52), (76, 36), (90, 26), (98, 30), (94, 42), (84, 58), (66, 76), (40, 84)], 5)
        canvas.polygon(shade(BRASS, 0.6), [(x + 1.6, y + 2) for x, y in body])
        canvas.polygon(BRASS, body)
        canvas.outline(shade(BRASS, 1.3), smooth_path([(46, 74), (66, 60), (80, 42), (92, 32)], 5), 2.4, False)
        for reach, y in ((26, 40), (22, 50), (16, 60)):
            canvas.outline(shade(BRASS, 1.12), smooth_path([(78 - y * 0.2, y), (78 - y * 0.2 - reach * 0.6, y - 14), (78 - y * 0.2 - reach, y - 10)], 4), 4.0, False)
            canvas.outline(shade(BRASS, 0.62), smooth_path([(78 - y * 0.2, y + 2), (78 - y * 0.2 - reach * 0.6, y - 11), (78 - y * 0.2 - reach, y - 7)], 4), 1.0, False)
        canvas.circle(BRASS, (98, 24), 8.4)
        canvas.circle(shade(BRASS, 1.28), (96.6, 22), 5.2)
        canvas.polygon(shade(BRASS, 1.1), [(104, 21), (112, 26), (103, 29)])
        canvas.circle((40, 24, 12), (100, 22.4), 1.2)
        for spike in range(5):
            angle = math.pi * (1.02 + spike * 0.18)
            canvas.line(shade(BRASS, 1.2), (98 + math.cos(angle) * 7, 24 + math.sin(angle) * 7), (98 + math.cos(angle) * 14, 24 + math.sin(angle) * 14), 1.8)

    def rail(self, gilded):
        canvas = self.canvas
        metal = BRASS if gilded else shade(OAK, 1.05)
        canvas.polygon(shade(OAK, 0.8), [(4, 66), (124, 66), (124, 90), (4, 90)])
        for row in range(4):
            canvas.line(DARK_OAK, (4, 66 + row * 7), (124, 66 + row * 7), 0.8)
        for post in range(7):
            x = 14 + post * 17
            for y, radius in ((30, 2.6), (38, 4.0), (46, 5.0), (54, 3.6), (61, 2.8)):
                canvas.circle(shade(metal, 0.6), (x + 1, y + 0.8), radius)
                canvas.circle(metal, (x, y), radius)
                canvas.circle(shade(metal, 1.35), (x - radius * 0.3, y - radius * 0.3), radius * 0.35)
            canvas.line(metal, (x, 26), (x, 66), 2.2)
        for y, width in ((24, 7), (65, 5)):
            canvas.line(shade(metal, 0.55), (4, y + 1.6), (124, y + 1.6), width)
            canvas.line(metal, (4, y), (124, y), width)
            canvas.line(shade(metal, 1.35), (4, y - width * 0.25), (124, y - width * 0.25), 1.2)

    def gallery(self):
        canvas = self.canvas
        frame = [(20, 10), (108, 10), (114, 74), (100, 88), (28, 88), (14, 74)]
        canvas.polygon(DARK_OAK, [(x + 1.5, y + 2) for x, y in frame])
        canvas.polygon(shade(OAK, 0.92), frame)
        for row, count in ((20, 5), (50, 6)):
            wide = 78 / count
            for pane in range(count):
                x = 25 + pane * wide
                canvas.rect(shade(BRASS, 0.7), (x, row, wide - 3, 22), 2)
                canvas.rect((250, 214, 130), (x + 1.6, row + 1.8, wide - 6.2, 18.4), 1.4)
                canvas.line(DARK_OAK, (x + (wide - 3) / 2, row + 2), (x + (wide - 3) / 2, row + 20), 0.9)
                canvas.line(DARK_OAK, (x + 1.6, row + 11), (x + wide - 4.6, row + 11), 0.9)
        for y in (14, 46, 78):
            canvas.line(shade(BRASS, 0.6), (17, y + 1), (111, y + 1), 3.4)
            canvas.line(BRASS, (17, y), (111, y), 2.4)
        canvas.outline(BRASS, frame, 1.6)

    def lantern(self):
        canvas = self.canvas
        glow = canvas.layer()
        for ring in range(12, 0, -1):
            canvas.circle((255, 206, 110, 9 + (12 - ring) * 3), (64, 44), ring * 3.6, target=glow)
        canvas.composite(glow)
        body = [(50, 28), (78, 28), (84, 62), (44, 62)]
        canvas.polygon((255, 220, 134), body)
        canvas.ellipse((255, 246, 206), (64, 48), (6, 10))
        for start, end in ((0, 3), (1, 2)):
            canvas.line(shade(BRASS, 0.7), body[start], body[end], 3)
        canvas.line(shade(BRASS, 0.8), (64, 28), (64, 62), 1.6)
        canvas.polygon(BRASS, [(46, 29), (82, 29), (74, 18), (54, 18)])
        canvas.polygon(shade(BRASS, 1.25), [(52, 27), (62, 27), (62, 19), (57, 19)])
        canvas.rect(BRASS, (41, 61, 46, 7), 1.5)
        canvas.rect(shade(BRASS, 0.7), (48, 68, 32, 5), 1.5)
        canvas.circle(shade(BRASS, 0.9), (64, 13), 5.5, 2)
        canvas.line(DARK_OAK, (64, 73), (64, 92), 5)

    def bulwark(self):
        self.hull_side((112, 78, 48), (150, 150, 148))
        canvas = self.canvas
        for x in range(12, 122, 18):
            y = 12 + ((x - 60) / 60) ** 2 * -9
            canvas.line(shade(IRON, 0.6), (x + 1, y), (x + 1, y + 62), 5.4)
            canvas.line(shade(IRON, 1.35), (x, y), (x, y + 62), 4)
            for rivet in range(6):
                canvas.circle((186, 186, 182), (x, y + 5 + rivet * 11), 1.2)

    def mount(self, chasers):
        """A ship from above, with the water her guns can reach."""
        canvas = self.canvas
        fans = [(-math.pi / 2, 42, 26), (math.pi / 2, 42, 26)]
        if chasers:
            fans += [(0.0, 60, 9), (math.pi, 58, 9)]
        water = canvas.layer()
        for angle, reach, breadth in fans:
            ahead, side = (math.cos(angle), math.sin(angle)), (-math.sin(angle), math.cos(angle))
            for step, alpha in ((1.0, 70), (0.78, 80), (0.55, 95)):
                near, far = breadth * 0.8, breadth * (0.8 + 0.45 * step)
                canvas.polygon((204, 84, 44, alpha), [
                    (64 + side[0] * near, 46 + side[1] * near), (64 + ahead[0] * reach * step + side[0] * far, 46 + ahead[1] * reach * step + side[1] * far),
                    (64 + ahead[0] * reach * step - side[0] * far, 46 + ahead[1] * reach * step - side[1] * far), (64 - side[0] * near, 46 - side[1] * near)], water)
        canvas.composite(water)
        hull = smooth_path([(24, 46), (30, 38), (52, 35), (80, 36), (98, 41), (108, 46), (98, 51), (80, 56), (52, 57), (30, 54), (24, 46)], 5)
        canvas.polygon(DARK_OAK, [(64 + (x - 64) * 1.05, 46 + (y - 46) * 1.18) for x, y in hull])
        canvas.polygon(shade(OAK, 1.2), hull)
        canvas.line(shade(OAK, 0.8), (28, 46), (104, 46), 1.0)
        for x in (40, 52, 64, 76, 88):
            for side in (-1, 1):
                canvas.line(IRON, (x, 46 + side * 7), (x, 46 + side * 15), 2.8)
        if chasers:
            canvas.line(IRON, (96, 46), (116, 46), 3.4)
            canvas.line(IRON, (34, 46), (14, 46), 3.4)
        for x in (44, 66, 86):
            canvas.circle(DARK_OAK, (x, 46), 2.6)

    def rudder(self):
        canvas = self.canvas
        canvas.polygon(shade(OAK, 0.75), [(8, 8), (56, 8), (50, 90), (8, 90)])
        for x in range(14, 54, 8):
            canvas.line(DARK_OAK, (x, 8), (x - 2, 90), 0.8)
        blade = [(60, 12), (72, 12), (76, 44), (102, 60), (104, 88), (56, 88)]
        canvas.polygon(DARK_OAK, [(x + 1.6, y + 1.6) for x, y in blade])
        canvas.polygon(shade(OAK, 1.12), blade)
        for start, end in (((68, 14), (68, 88)), ((80, 48), (80, 88)), ((92, 56), (92, 88))):
            canvas.line(DARK_OAK, start, end, 0.8)
        for y in (26, 48, 72):
            canvas.line(shade(IRON, 0.7), (40, y + 1), (84, y + 1), 4.4)
            canvas.line(shade(IRON, 1.5), (40, y), (84, y), 3)
            canvas.circle(shade(IRON, 1.9), (57, y), 2.6)
        canvas.outline(DARK_OAK, blade, 1.0)

    def cargo(self):
        canvas = self.canvas
        canvas.ellipse(SHADOW, (64, 84), (58, 6))
        for x, y, size in ((10, 50, 32), (44, 56, 27)):
            canvas.rect(DARK_OAK, (x, y, size, size), 1.5)
            canvas.rect(shade(OAK, 1.18), (x + 2, y + 2, size - 4, size - 4), 1)
            canvas.line(DARK_OAK, (x + 3, y + 3), (x + size - 3, y + size - 3), 2.4)
            canvas.outline(DARK_OAK, [(x + 6, y + 6), (x + size - 6, y + 6), (x + size - 6, y + size - 6), (x + 6, y + size - 6)], 1.2)
        canvas.rect(DARK_OAK, (22, 24, 28, 27), 1.5)
        canvas.rect(shade(OAK, 1.05), (24, 26, 24, 23), 1)
        canvas.line(DARK_OAK, (24, 37), (48, 37), 1.4)
        for x, y in ((92, 60), (80, 30)):
            barrel = smooth_path([(x - 11, y - 20), (x - 15, y), (x - 11, y + 22), (x + 11, y + 22), (x + 15, y), (x + 11, y - 20), (x - 11, y - 20)], 5)
            canvas.polygon(shade(OAK, 0.95), barrel)
            canvas.polygon(shade(OAK, 1.3), [(px * 0.45 + (x - 3) * 0.55, py) for px, py in barrel])
            canvas.ellipse(shade(OAK, 1.35), (x, y - 20), (11, 3.4))
            for band in (-14, -5, 8, 16):
                canvas.line(shade(IRON, 1.1), (x - 14 + abs(band) * 0.1, y + band), (x + 14 - abs(band) * 0.1, y + band), 2.0)
            canvas.outline(DARK_OAK, barrel, 0.9)

    def rigging(self):
        canvas = self.canvas
        for x in (18, 40, 88, 110):
            canvas.line(shade(ROPE, 0.7), (x, 2), (64 + (x - 64) * 0.55, 90), 1.8)
        for y in range(12, 88, 13):
            canvas.line(shade(ROPE, 0.75), (20 + y * 0.18, y), (108 - y * 0.18, y), 1.2)
        for x, y in ((64, 24), (64, 66)):
            canvas.ellipse(DARK_OAK, (x + 1, y + 1), (15, 17))
            canvas.ellipse(shade(OAK, 1.1), (x, y), (14, 16))
            canvas.ellipse(shade(OAK, 0.7), (x, y), (5, 11))
            canvas.circle(shade(IRON, 1.5), (x, y), 3.2)
            canvas.outline(shade(IRON, 1.2), [(x - 14, y), (x - 9, y - 12), (x, y - 16), (x + 9, y - 12), (x + 14, y)], 2.2, False)
        for offset in (-6, 0, 6):
            canvas.line(shade(ROPE, 0.7), (64 + offset + 0.8, 26), (64 + offset + 0.8, 64), 3.0)
            canvas.line(ROPE, (64 + offset, 26), (64 + offset, 64), 2.2)

    def planking(self):
        canvas = self.canvas
        for row in range(6):
            for board in range(3):
                x = 4 + board * 42 - (row % 2) * 20
                start, end = max(4, x), min(124, x + 41)
                if end > start:
                    canvas.rect(shade(OAK, 0.84 + ((row * 3 + board) % 4) * 0.09), (start, 6 + row * 14, end - start, 13), 0.8)
        for x in (22, 64, 106):
            canvas.rect(shade(IRON, 0.7), (x - 5, 4, 12, 86), 1)
            canvas.rect(shade(IRON, 1.4), (x - 6, 3, 11, 85), 1)
            for y in range(11, 88, 14):
                canvas.circle(shade(IRON, 0.7), (x + 0.5, y + 0.8), 2.4)
                canvas.circle((190, 190, 186), (x, y), 1.9)


ORNAMENTS = {
    "figurehead": WarePainter.figurehead, "gilded": lambda painter: painter.rail(True), "gallery": WarePainter.gallery,
    "lanterns": WarePainter.lantern, "bulwarks": WarePainter.bulwark, "plain": lambda painter: painter.rail(False),
}
REFITS = {
    "rudder": WarePainter.rudder, "cargo": WarePainter.cargo, "rigging": WarePainter.rigging, "hull": WarePainter.planking,
}


def paint_ware(kind, name, details, size, detail=5):
    """A picture of one item for sale, no larger than size. details holds whatever colours or style the item is defined by."""
    painter = WarePainter(detail)
    if kind == "cannon_type":
        painter.cannon(name)
    elif kind == "flag_design":
        painter.flag(details["field"], details["symbol"], details["mark"])
    elif kind == "sail_design":
        painter.sail(details["primary"], details["secondary"], details["pattern"])
    elif kind == "sail_type":
        painter.sail((222, 210, 178), cut=name)
    elif kind == "hull_finish":
        make = {"Copper Sheathing": "copper", "Mismatched Oak": "patched"}.get(name, "")
        painter.hull_side(details["hull"], details["trim"], make)
    elif kind == "hull_form":
        painter.hull_form(name)
    elif kind == "cannon_mount":
        painter.mount(details["mode"] != "broadside")
    elif kind == "visual_upgrade":
        ORNAMENTS.get(details["style"], ORNAMENTS["plain"])(painter)
    elif kind == "upgrade" and name == "cannons":
        painter.cannon("Standard Culverins", 7, -9)
        painter.cannon("Standard Culverins", -8, 9)
    else:
        REFITS.get(name, WarePainter.planking)(painter)
    picture = painter.canvas.surface
    scale = min(size[0] / picture.get_width(), size[1] / picture.get_height())
    return pygame.transform.smoothscale(picture, [max(1, round(side * scale)) for side in picture.get_size()])
