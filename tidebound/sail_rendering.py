import math

from .graphics.canvas import blend, bow_curve, shade

FORE_AFT_RIGS = {"gaff", "sloop", "cutter", "gunboat", "schooner", "yawl"}
MIXED_RIGS = {"brigantine", "barque", "merchant", "indiaman"}
LATEEN_RIGS = {"xebec"}
TALL_RIGS = {"frigate", "ship_of_line", "galleon", "corvette", "indiaman"}

SAIL_CUTS = {
    "Heavy Weather Canvas": (0.94, 0.88),
    "Racing Cut": (1.06, 1.14),
    "Fine-weave Canvas": (1.02, 1.05),
}
ARC_STEPS = tuple(step / 6 for step in range(-6, 7))
SPAR_DARK = (54, 37, 25)
SPAR_LIGHT = (176, 134, 86)


def direction(degrees):
    angle = math.radians(degrees)
    return math.cos(angle), math.sin(angle)


class SailPlan:
    """Draws one ship's canvas as seen from above, bow towards +x, set to the wind."""

    def __init__(self, canvas, stats, centre_y, half_beam, colour, stripe, pattern, sail_type, emblem, deployment, trim, flutter):
        self.canvas = canvas
        self.stats = stats
        self.centre_y = centre_y
        self.half_beam = half_beam
        self.colour = colour
        self.pattern = pattern
        self.sail_type = sail_type
        self.emblem = emblem
        self.deployment = max(0.0, min(1.0, float(deployment)))
        self.trim = trim
        self.flutter = flutter
        self.seam = stripe or blend(colour, (83, 61, 42), 0.42)
        self.span_cut, self.depth_cut = SAIL_CUTS.get(sail_type, (1.0, 1.0))
        self.shadow = canvas.layer()
        self.sails = canvas.layer()

    def draw(self, masts, rig):
        if not masts:
            return
        spacing = self.stats["length"] / max(2, len(masts) + 0.4)
        middle = (len(masts) - 1) / 2
        main_mast = (len(masts) - 1) // 2
        for index, mast_x in enumerate(masts):
            height = 1.0 - 0.14 * abs(index - middle)
            phase = self.flutter + index * 1.31
            emblem = self.emblem and index == main_mast
            if rig in LATEEN_RIGS:
                self.lateen(mast_x, spacing * 0.98, height, phase, emblem)
            elif rig in FORE_AFT_RIGS or (rig in MIXED_RIGS and index == 0):
                boom = spacing * (0.98 if len(masts) == 1 else 0.86)
                self.gaff(mast_x, boom, height, phase, emblem)
            else:
                self.square_stack(mast_x, spacing * 0.50, height, phase, emblem, rig in TALL_RIGS)
        self.headsails(max(masts), phase=self.flutter + 2.7)
        self.canvas.composite(self.shadow)
        self.canvas.composite(self.sails)

    def belly(self, depth, phase):
        """How far a sail bags out: full when drawing, slack and shaking when the wind is ahead."""
        shiver = math.sin(phase) * (0.7 + 2.2 * (1.0 - self.trim.fill))
        return (depth * (0.30 + 0.70 * self.trim.fill) + shiver) * self.deployment

    def cloth(self, points, spine):
        """A sail outline, shaded lighter along its belly (the spine) so that it looks full of wind."""
        cast = max(1.5, self.half_beam * 0.13)
        self.canvas.polygon((18, 12, 8, 92), [(x - cast, y + cast * 0.6) for x, y in points], self.shadow)
        self.canvas.polygon(shade(self.colour, 0.80), points, self.sails)
        for amount, light in ((0.84, 0.90), (0.64, 0.97), (0.42, 1.03), (0.20, 1.08)):
            inner = [(sx + (x - sx) * amount, sy + (y - sy) * amount) for (x, y), (sx, sy) in zip(points, spine)]
            self.canvas.polygon(shade(self.colour, light), inner, self.sails)

    def spar(self, start, end, width=2.0):
        self.canvas.line(SPAR_DARK, start, end, width + 0.9, self.sails)
        self.canvas.line(SPAR_LIGHT, start, end, max(0.6, width * 0.42), self.sails)

    def square_stack(self, mast_x, depth, height, phase, emblem, tall):
        span = self.half_beam * 1.30 * height * self.span_cut
        ahead_x, ahead_y = direction(self.trim.brace)
        self.square((mast_x, self.centre_y), depth, span, phase, False)
        self.square((mast_x + ahead_x * depth * 0.16, self.centre_y + ahead_y * depth * 0.16), depth * 0.78, span * 0.76, phase + 0.6, emblem)
        if tall and not emblem:
            self.square((mast_x + ahead_x * depth * 0.28, self.centre_y + ahead_y * depth * 0.28), depth * 0.50, span * 0.50, phase + 1.2, False)

    def square(self, slings, depth, half_span, phase, emblem):
        """A sail hung across the mast, its yard braced round so that it faces between the bow and the wind."""
        ahead_x, ahead_y = direction(self.trim.brace)

        def place(forward, across):
            return slings[0] + ahead_x * forward - ahead_y * across, slings[1] + ahead_y * forward + ahead_x * across

        def arc(sag):
            return [place(sag * math.cos(step * math.pi / 2), half_span * step) for step in ARC_STEPS]
        port, starboard = place(0, -half_span), place(0, half_span)
        if self.deployment > 0.015:
            belly = self.belly(depth * self.depth_cut, phase)
            outline = arc(belly) + arc(belly * 0.14)[::-1]
            spine_edge = arc(belly * 0.62)
            self.cloth(outline, spine_edge + spine_edge[::-1])
            self.square_pattern(place, arc, belly, half_span)
            self.canvas.outline(shade(self.colour, 0.58), outline, 0.55, target=self.sails)
            if emblem:
                self.jolly_roger(place(belly * 0.60, 0), min(belly * 0.62, half_span * 0.42), self.trim.brace)
        else:
            self.furled(port, starboard)
        self.spar(port, starboard, max(1.4, self.half_beam * 0.055))

    def square_pattern(self, place, arc, belly, half_span):
        def cloth_line(fraction, colour, width):
            sag = belly * math.cos(fraction * math.pi / 2)
            self.canvas.line(colour, place(sag * 0.15, half_span * fraction), place(sag * 0.95, half_span * fraction), width, self.sails)
        for fraction in (-0.5, 0.0, 0.5):
            cloth_line(fraction, shade(self.colour, 0.86), 0.4)
        if self.pattern in {"stripes", "sunburst"}:
            for fraction in (-0.72, -0.36, 0.0, 0.36, 0.72):
                cloth_line(fraction, self.seam, half_span * 0.10)
        elif self.pattern in {"panels", "checks"}:
            self.canvas.outline(self.seam, arc(belly * 0.58), 1.1, False, self.sails)
            if self.pattern == "checks":
                cloth_line(0.0, self.seam, 1.1)
        if self.sail_type == "Heavy Weather Canvas":
            self.canvas.outline(shade(self.colour, 0.66), arc(belly * 0.34), 0.8, False, self.sails)

    def fore_and_aft(self, luff, leech, depth, phase, emblem, spar_width):
        """A sail along a spar that has swung out to leeward, bellying on the side away from the wind."""
        swing = math.radians(self.trim.boom)
        lee_x, lee_y = abs(math.sin(swing)), math.copysign(math.cos(swing), self.trim.boom)
        length = math.dist(luff, leech)
        if self.deployment > 0.015:
            belly = self.belly(depth, phase)
            lee = bow_curve(luff, leech, (lee_x * belly, lee_y * belly))
            weather = bow_curve(leech, luff, (-lee_x * length * 0.03, -lee_y * length * 0.03))
            spine = bow_curve(luff, leech, (lee_x * belly * 0.5, lee_y * belly * 0.5))
            outline = lee + weather
            self.cloth(outline, spine + spine[::-1])
            striped = self.pattern in {"stripes", "checks", "panels", "sunburst"}
            for t in (0.28, 0.5, 0.72):
                index = round(t * (len(lee) - 1))
                self.canvas.line(self.seam if striped else shade(self.colour, 0.84), weather[len(weather) - 1 - index], lee[index],
                                 1.6 if striped else 0.45, self.sails)
            self.canvas.outline(shade(self.colour, 0.58), outline, 0.55, target=self.sails)
            if emblem:
                centre = ((luff[0] + leech[0]) / 2 + lee_x * belly * 0.44, (luff[1] + leech[1]) / 2 + lee_y * belly * 0.44)
                self.jolly_roger(centre, min(belly * 0.50, length * 0.24), math.degrees(math.atan2(lee_y, lee_x)))
        else:
            self.furled(luff, leech)
        self.spar(luff, leech, spar_width)

    def gaff(self, mast_x, boom, height, phase, emblem):
        """A sail on a boom aft of the mast, under a small square topsail."""
        swing = math.radians(self.trim.boom + math.sin(phase) * (1.2 + 5.0 * (1.0 - self.trim.fill)))
        tack = (mast_x - 1.0, self.centre_y)
        clew = (tack[0] - boom * math.cos(swing), tack[1] + boom * math.sin(swing))
        peak = (tack[0] - boom * 0.74 * math.cos(swing * 0.86), tack[1] + boom * 0.74 * math.sin(swing * 0.86))
        self.fore_and_aft(tack, clew, self.half_beam * 1.05 * height * self.depth_cut, phase, emblem, max(1.2, self.half_beam * 0.06))
        self.canvas.line(SPAR_LIGHT, tack, peak, 0.6, self.sails)
        self.square((mast_x + 1.0, self.centre_y), boom * 0.23, self.half_beam * 1.02 * height * self.span_cut, phase + 0.8, False)

    def lateen(self, mast_x, spacing, height, phase, emblem):
        """A long slanting yard slung from the mast, its foot forward."""
        reach = spacing * 0.80 * height
        swing = math.radians(max(-62.0, min(62.0, self.trim.boom * 0.8 + math.copysign(8.0, self.trim.boom))))
        aft_x, aft_y = -math.cos(swing), math.sin(swing)
        fore = (mast_x - aft_x * reach * 0.62, self.centre_y - aft_y * reach * 0.62)
        aft = (mast_x + aft_x * reach, self.centre_y + aft_y * reach)
        self.fore_and_aft(fore, aft, self.half_beam * 1.05 * self.depth_cut, phase, emblem, max(1.4, self.half_beam * 0.07))

    def headsails(self, foremast_x, phase):
        if self.deployment <= 0.035:
            return
        reach = 20 + self.stats["length"] * 1.10 - foremast_x
        side = math.copysign(1.0, self.trim.boom)
        slack = 0.45 + 0.55 * min(1.0, abs(self.trim.boom) / 45.0)
        for order, (start, end) in enumerate(((0.36, 0.86), (0.66, 1.12))):
            tack = (foremast_x + reach * end, self.centre_y)
            head = (foremast_x + reach * start, self.centre_y - side)
            belly = self.belly(self.half_beam * (0.74 - order * 0.16) * slack, phase + order) * side
            clew = (head[0] - reach * 0.05, self.centre_y + belly)
            outline = [head, *bow_curve(tack, clew, (abs(belly) * 0.12, belly * 0.26), 8), *bow_curve(clew, head, (reach * 0.03, 0), 4)]
            middle = tuple(sum(axis) / 3 for axis in zip(tack, head, clew))
            self.cloth(outline, [middle] * len(outline))
            self.canvas.outline(shade(self.colour, 0.58), outline, 0.5, target=self.sails)

    def furled(self, start, end):
        bundle = max(2.8, self.half_beam * 0.13)
        start, end = (start[0] + bundle * 0.6, start[1]), (end[0] + bundle * 0.6, end[1])
        self.canvas.line(shade(self.colour, 0.55), start, end, bundle, self.sails)
        self.canvas.line(shade(self.colour, 0.96), start, end, bundle * 0.6, self.sails)
        for t in (0.15, 0.32, 0.5, 0.68, 0.85):
            x, y = start[0] + (end[0] - start[0]) * t, start[1] + (end[1] - start[1]) * t
            self.canvas.circle(self.seam, (x, y), bundle * 0.42, target=self.sails)

    def jolly_roger(self, centre, size, facing):
        if size < 3.0:
            return
        ahead_x, ahead_y = direction(facing)
        ink = (30, 25, 22) if sum(self.colour) > 330 else (238, 228, 198)
        cloth = shade(self.colour, 1.03)

        def place(forward, across):
            return (centre[0] + (ahead_x * forward - ahead_y * across) * size, centre[1] + (ahead_y * forward + ahead_x * across) * size)
        for slope in (-1, 1):
            start, end = place(-0.52, -slope * 0.85), place(0.02, slope * 0.85)
            bone = max(0.9, size * 0.20)
            self.canvas.line(ink, start, end, bone, self.sails)
            for tip in (start, end):
                self.canvas.circle(ink, tip, bone * 0.85, target=self.sails)
        self.canvas.circle(ink, place(0.22, 0), size * 0.52, target=self.sails)
        self.canvas.polygon(ink, [place(-0.48, -0.25), place(0.02, -0.29), place(0.02, 0.29), place(-0.48, 0.25)], self.sails)
        for side in (-1, 1):
            self.canvas.circle(cloth, place(0.12, side * 0.20), size * 0.14, target=self.sails)
