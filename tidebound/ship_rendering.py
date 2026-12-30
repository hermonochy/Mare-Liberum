import math
from typing import NamedTuple

import pygame

from .config import DEFAULT_SHIP_CLASS, FACTION_SETTINGS, FACTION_VISUALS, SHIP_CLASSES, SHIP_LIVERIES
from .graphics.canvas import Canvas, blend, bow_curve, shade, smooth_loop
from .graphics.emblems import draw_emblem
from .sail_rendering import SailPlan
from .ship_armament import cannon_loadout_sequence
from .ship_fittings import (
    CANNON_MOUNTS,
    FLAG_DESIGNS,
    HULL_FINISHES,
    HULL_FORMS,
    NO_BOAT,
    SAIL_DESIGNS,
    VISUAL_UPGRADES,
    normalise_ship_customisation,
    ship_customisation_effects,
)
from .ships import is_ships_boat, pulls_oars

SHIP_MARGIN = 30
DECK = (156, 116, 74)
IRON = {
    "Standard Culverins": (44, 40, 36),
    "Long Nines": (84, 88, 92),
    "Demi-cannons": (32, 30, 30),
    "Carronades": (98, 74, 50),
    "Swivel Guns": (178, 148, 90),
}
HULL_PROFILE_SCALES = {
    "fine": (0.94, 0.94, 0.91, 0.94, 0.92),
    "armoured": (1.04, 1.06, 1.08, 1.06, 1.04),
    "broad": (1.08, 1.12, 1.15, 1.12, 1.08),
    "shallow": (0.91, 0.93, 0.94, 0.93, 0.91),
}
CASTLE_RIGS = {"galleon", "carrack", "indiaman"}


def _valid_colour(colour):
    return isinstance(colour, (list, tuple)) and len(colour) == 3 and all(isinstance(value, (int, float)) for value in colour)


def _faction_palette(kind, key, fallback):
    palettes = FACTION_VISUALS.get(kind, {})
    if not isinstance(palettes, dict):
        return fallback
    for palette in (palettes.get(key), palettes.get("default")):
        if not isinstance(palette, (list, tuple)) or len(palette) != 3:
            continue
        colours, mark = (palette[:2], palette[2]) if kind == "FLAG_PALETTES" else (palette, None)
        if all(map(_valid_colour, colours)) and (mark is None or isinstance(mark, str)):
            return (*map(tuple, colours), mark) if mark else tuple(map(tuple, colours))
    return fallback


def ship_hull_geometry(ship_type, customisation=None):
    stats = SHIP_CLASSES.get(ship_type, SHIP_CLASSES[DEFAULT_SHIP_CLASS])
    selected = normalise_ship_customisation(customisation) if customisation else None
    effects = ship_customisation_effects(selected) if selected else None
    length = int(stats["length"] * effects["length"]) if effects else int(stats["length"])
    beam = int(stats["beam"] * effects["beam"]) if effects else int(stats["beam"])
    canvas_width = length + 46
    canvas_height = max(82, beam + 44)
    centre_y = canvas_height // 2
    start_x = 20
    end_x = start_x + length
    half_beam = beam / 2.0
    scales = HULL_PROFILE_SCALES.get(HULL_FORMS[selected["hull_form"]]["profile"], (1.0,) * 5) if selected else (1.0,) * 5
    breadths = [half_beam * width * scale for width, scale in zip(stats["hull_profile"], scales)]
    stations = [start_x + length * along for along in (0.10, 0.27, 0.57, 0.84, 0.96)]
    hull = [
        (start_x + length * 0.035, centre_y),
        *((x, centre_y - breadth) for x, breadth in zip(stations, breadths)),
        (end_x + min(7.0, length * 0.06), centre_y),
        *((x, centre_y + breadth) for x, breadth in reversed(list(zip(stations, breadths)))),
    ]
    return length, beam, canvas_width, canvas_height, centre_y, start_x, end_x, hull


def ship_hull_world_polygon(ship_type, x, y, heading, customisation=None, scale=0.5):
    _, _, canvas_width, canvas_height, _, _, _, hull = ship_hull_geometry(ship_type, customisation)
    centre_x = canvas_width * 0.5
    centre_y = canvas_height * 0.5
    angle = math.radians(float(heading))
    cosine = math.cos(angle)
    sine = math.sin(angle)
    return tuple(
        (
            float(x) + ((point_x - centre_x) * cosine - (point_y - centre_y) * sine) * scale,
            float(y) + ((point_x - centre_x) * sine + (point_y - centre_y) * cosine) * scale,
        )
        for point_x, point_y in hull
    )


class ShipPainter:
    """Paints one ship from above, bow towards +x."""

    def __init__(self, ship_type, customisation, detail):
        self.stats = SHIP_CLASSES.get(ship_type, SHIP_CLASSES[DEFAULT_SHIP_CLASS])
        self.rig = self.stats["rig"]
        self.is_boat = is_ships_boat(ship_type)
        (self.length, self.beam, width, height, self.centre_y,
         self.start_x, self.end_x, hull) = ship_hull_geometry(ship_type, customisation)
        self.half_beam = self.beam / 2.0
        self.canvas = Canvas(width, height, detail, SHIP_MARGIN)
        self.hull = smooth_loop(hull)
        self.masts = [self.start_x + self.length * position for position in self.stats["masts"]]

    def inset(self, along, across):
        """The hull outline drawn in towards its centreline."""
        middle = self.start_x + self.length * 0.52
        return [(middle + (x - middle) * along, self.centre_y + (y - self.centre_y) * across) for x, y in self.hull]

    def breadth_at(self, x):
        """Half the hull's width at a point along its length."""
        return max((abs(py - self.centre_y) for px, py in self.hull if abs(px - x) < self.length * 0.06), default=0.0)

    def at(self, along):
        return self.start_x + self.length * along

    def draw_hull(self, colour, trim):
        canvas = self.canvas
        canvas.polygon((20, 15, 13), self.inset(1.012, 1.05))
        canvas.polygon(shade(colour, 0.78), self.hull)
        canvas.polygon(shade(colour, 1.28), self.inset(0.985, 0.95))
        canvas.outline(trim, self.inset(0.968, 0.80), max(1.0, self.beam * 0.034))
        canvas.polygon(shade(colour, 0.46), self.inset(0.955, 0.76))
        canvas.polygon(DECK, self.inset(0.94, 0.70))

    def draw_planking(self):
        canvas = self.canvas
        layer = canvas.layer()
        rows = max(5, round(self.beam / 5.5))
        for row in range(-rows, rows + 1):
            y = self.centre_y + row * self.half_beam * 0.70 / rows
            canvas.line((92, 62, 38, 120), (self.start_x, y), (self.end_x, y), 0.4, layer)
            for seam in range(6):
                x = self.at(0.06 + ((seam * 0.17 + (row % 3) * 0.06) % 0.92))
                canvas.line((92, 62, 38, 150), (x, y), (x, y + self.half_beam * 0.70 / rows), 0.4, layer)
        canvas.line((96, 66, 40, 200), (self.start_x + self.length * 0.08, self.centre_y), (self.end_x, self.centre_y), 1.1, layer)
        mask = canvas.layer()
        canvas.polygon((255, 255, 255, 255), self.inset(0.94, 0.70), mask)
        layer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        canvas.composite(layer)
        canvas.outline((78, 52, 33), self.inset(0.94, 0.70), 0.7)

    def draw_deck_fittings(self):
        canvas = self.canvas
        hatch = max(5.0, self.beam * 0.20)
        for along in (0.44, 0.60) if self.length > 140 else (0.46,):
            x, y = self.at(along) - hatch * 0.6, self.centre_y - hatch / 2
            canvas.rect((50, 33, 21), (x, y, hatch * 1.2, hatch), 0.8)
            for bar in range(1, 4):
                canvas.line((134, 99, 62), (x + hatch * 0.3 * bar, y + 0.6), (x + hatch * 0.3 * bar, y + hatch - 0.6), 0.6)
            for bar in range(1, 3):
                canvas.line((134, 99, 62), (x + 0.6, y + hatch * bar / 3), (x + hatch * 1.2 - 0.6, y + hatch * bar / 3), 0.6)
        if self.length > 170:
            x = self.at(0.53)
            canvas.circle((66, 44, 28), (x, self.centre_y), self.beam * 0.07)
            canvas.circle((150, 108, 66), (x, self.centre_y), self.beam * 0.045)
        canvas.outline((70, 47, 30), bow_curve((self.end_x - self.length * 0.02, self.centre_y),
                                              (self.end_x + self.length * 0.13, self.centre_y), (0, 0), 2),
                       max(1.6, self.beam * 0.045), False)

    def draw_boat_on_deck(self, boat):
        """Her boat, on its chocks amidships and a little to one side."""
        stats = SHIP_CLASSES[boat]
        x = self.at(0.60)
        reach = self.breadth_at(x) or self.half_beam * 0.8
        length = min(stats["length"], self.length * 0.36) / 2
        beam = min(stats["beam"] / 2, reach * 0.50)
        y = self.centre_y + reach * 0.16
        self.canvas.ellipse((52, 35, 22), (x + 1.2, y + 1.2), (length * 1.04, beam * 1.08))
        if stats["rig"] == "raft":
            for log in range(-2, 3):
                self.canvas.line((152, 112, 70), (x - length, y + log * beam * 0.38), (x + length, y + log * beam * 0.38), beam * 0.30)
            return
        self.canvas.ellipse((214, 200, 170), (x, y), (length, beam))
        self.canvas.ellipse((104, 72, 44), (x, y), (length * 0.88, beam * 0.72))
        for thwart in (-0.45, 0.0, 0.45):
            self.canvas.line((186, 146, 96), (x + length * thwart, y - beam * 0.66), (x + length * thwart, y + beam * 0.66), 1.4)

    def draw_open_boat(self, colour, trim):
        """A boat with no deck: planks, ribs, thwarts to sit on and a tiller."""
        canvas = self.canvas
        canvas.polygon((20, 15, 13), self.inset(1.02, 1.08))
        canvas.polygon(shade(colour, 1.10), self.hull)
        canvas.outline(trim, self.inset(0.985, 0.92), 1.4)
        canvas.polygon((84, 57, 35), self.inset(0.95, 0.78))
        canvas.polygon((122, 87, 54), self.inset(0.88, 0.56))
        for rib in range(1, 10):
            x = self.at(rib * 0.1)
            reach = self.breadth_at(x) * 0.76
            canvas.line((66, 44, 28), (x, self.centre_y - reach), (x, self.centre_y + reach), 0.6)
        canvas.line((74, 50, 31), (self.at(0.06), self.centre_y), (self.at(0.95), self.centre_y), 1.2)
        for along in (0.24, 0.40, 0.56, 0.72):
            x = self.at(along)
            reach = self.breadth_at(x) * 0.84
            canvas.line((58, 38, 24), (x + 0.8, self.centre_y - reach), (x + 0.8, self.centre_y + reach), 3.6)
            canvas.line((190, 148, 98), (x, self.centre_y - reach), (x, self.centre_y + reach), 2.8)
        canvas.line((60, 40, 25), (self.at(0.01), self.centre_y), (self.at(0.15), self.centre_y), 1.6)
        canvas.outline((92, 66, 42), self.hull, 0.8)

    def draw_raft(self):
        """Logs, crosspieces, a good deal of rope, and a barrel."""
        canvas = self.canvas
        logs = 6
        for log in range(logs):
            y = self.centre_y + (log - (logs - 1) / 2) * self.beam / logs
            short = self.length * (0.02 + 0.035 * ((log * 5) % 3))
            for thickness, tone in ((self.beam / logs * 1.04, (48, 33, 21)), (self.beam / logs * 0.86, (134, 97, 60)), (self.beam / logs * 0.34, (176, 134, 88))):
                canvas.line(tone, (self.start_x + short, y), (self.end_x - short * 0.7, y), thickness)
            canvas.circle((198, 160, 112), (self.end_x - short * 0.7, y), self.beam / logs * 0.36)
        for along in (0.16, 0.50, 0.84):
            x = self.at(along)
            canvas.line((52, 35, 22), (x + 0.8, self.centre_y - self.half_beam), (x + 0.8, self.centre_y + self.half_beam), 4.4)
            canvas.line((164, 122, 78), (x, self.centre_y - self.half_beam), (x, self.centre_y + self.half_beam), 3.2)
            for log in range(logs):
                y = self.centre_y + (log - (logs - 1) / 2) * self.beam / logs
                canvas.line((214, 196, 156), (x - 2.4, y - 1.4), (x + 2.4, y + 1.4), 0.9)
        barrel = (self.at(0.30), self.centre_y - self.beam * 0.16)
        canvas.circle((44, 30, 19), barrel, 4.4)
        canvas.circle((158, 114, 70), barrel, 3.6)
        canvas.circle((96, 90, 84), barrel, 3.6, 0.7)

    def draw_quarterdeck(self, trim):
        """Raised decks at the stern, each lighter than the one below it."""
        castles = [(0.055, 0.30, 0.66)]
        if self.rig in CASTLE_RIGS or self.rig == "ship_of_line":
            castles = [(0.05, 0.34, 0.70), (0.05, 0.20, 0.62), (0.86, 0.10, 0.56)]
        elif self.length < 100:
            castles = [(0.07, 0.18, 0.60)]
        for level, (start, extent, across) in enumerate(castles):
            x0, x1 = self.at(start), self.at(start + extent)
            edge = [(x, y) for x, y in self.inset(0.945, across) if x0 <= x <= x1]
            upper = sorted((point for point in edge if point[1] <= self.centre_y), key=lambda point: point[0])
            lower = sorted((point for point in edge if point[1] > self.centre_y), key=lambda point: -point[0])
            if len(upper) < 2 or len(lower) < 2:
                continue
            forward = max(upper[-1][0], lower[0][0])
            platform = [*upper, (forward, upper[-1][1]), (forward, lower[0][1]), *lower]
            self.canvas.polygon((34, 23, 16), [(x + 1.6, y + 0.6) for x, y in platform])
            self.canvas.polygon(shade(DECK, 1.06 + level * 0.09), platform)
            for row in range(-3, 4):
                y = self.centre_y + row * self.half_beam * across / 4.2
                aft = next((x for x, edge_y in upper if self.centre_y - edge_y > abs(y - self.centre_y)), None)
                if aft is not None and aft < forward - 2:
                    self.canvas.line(shade(DECK, 0.84 + level * 0.05), (aft + 0.8, y), (forward - 0.8, y), 0.4)
            self.canvas.outline(shade(trim, 0.82), platform, max(0.8, self.beam * 0.018))
            self.canvas.line(trim, (forward, upper[-1][1]), (forward, lower[0][1]), 1.2)
        wheel = self.at(castles[0][0] + castles[0][1] * 0.78)
        self.canvas.circle((62, 40, 25), (wheel, self.centre_y), self.beam * 0.055, 0.9)
        self.canvas.line((62, 40, 25), (wheel, self.centre_y - self.beam * 0.075), (wheel, self.centre_y + self.beam * 0.075), 0.6)

    def draw_guns(self, sequence, default_type, chasers):
        guns = max(1, len(sequence) if sequence else int(self.stats["guns"]))
        broadside = min(guns, max(2, int(self.length / 9)))
        barrel = max(3.6, self.beam * 0.13)
        for index in range(broadside):
            x = self.at(0.25) + (self.length * 0.58) * index / max(1, broadside - 1)
            kind = sequence[min(index, len(sequence) - 1)] if sequence else default_type
            iron = IRON.get(kind, IRON["Standard Culverins"])
            reach = self.breadth_at(x)
            for side in (-1, 1):
                breech = (x, self.centre_y + side * (reach * 0.98 - barrel))
                muzzle = (x, self.centre_y + side * (reach + barrel * 0.42))
                self.canvas.rect((92, 58, 36), (x - 1.6, breech[1] - 1.3, 3.2, 2.6), 0.5)
                self.canvas.line((16, 14, 13), breech, muzzle, 2.2)
                self.canvas.line(iron, breech, muzzle, 1.5)
                self.canvas.circle((150, 134, 108), muzzle, 0.6)
        if chasers:
            kind = sequence[-1] if sequence else default_type
            for x, facing in ((self.end_x - 4, 1), (self.start_x + 8, -1)):
                self.canvas.line((16, 14, 13), (x, self.centre_y), (x + facing * barrel * 1.9, self.centre_y), 2.8)
                self.canvas.line(IRON.get(kind, IRON["Standard Culverins"]), (x, self.centre_y), (x + facing * barrel * 1.9, self.centre_y), 1.8)

    def draw_shrouds(self):
        layer = self.canvas.layer()
        for mast in self.masts:
            for spread in (-0.055, -0.02, 0.015):
                foot = mast + self.length * spread
                reach = self.breadth_at(foot) * 0.94
                for side in (-1, 1):
                    self.canvas.line((38, 28, 20, 150), (mast, self.centre_y), (foot, self.centre_y + side * reach), 0.4, layer)
        self.canvas.composite(layer)

    def draw_masts(self):
        for mast in self.masts:
            self.canvas.circle((40, 27, 18), (mast, self.centre_y), max(2.2, self.beam * 0.062))
            self.canvas.circle((134, 98, 62), (mast, self.centre_y), max(1.6, self.beam * 0.042))
        for mast, following in zip(self.masts, [*self.masts[1:], self.end_x + self.length * 0.12]):
            self.canvas.line((60, 46, 34), (mast, self.centre_y), (following, self.centre_y), 0.4)

    def draw_oars(self, rowers, stroke):
        stroke = math.sin(stroke * math.tau) * 5.0
        count = (rowers + 1) // 2 if self.is_boat else max(4, min(24, rowers // 3))
        for index in range(count):
            x = self.at(0.27 + 0.52 * index / max(1, count - 1))
            reach = self.breadth_at(x)
            for side in (-1, 1):
                blade = (x + stroke, self.centre_y + side * (reach + self.half_beam * 0.5 + 9))
                self.canvas.line((92, 62, 38), (x, self.centre_y + side * reach * 0.8), blade, 1.1)
                self.canvas.ellipse((176, 134, 84), blade, (1.6, 3.2))

    def draw_ornament(self, style, trim):
        canvas = self.canvas
        gold = (232, 194, 112)
        if style == "figurehead":
            canvas.polygon((92, 62, 34), [(self.end_x + 1, self.centre_y - 3.4), (self.end_x + 14, self.centre_y), (self.end_x + 1, self.centre_y + 3.4)])
            canvas.polygon(gold, [(self.end_x + 2, self.centre_y - 2.4), (self.end_x + 12, self.centre_y), (self.end_x + 2, self.centre_y + 2.4)])
            canvas.circle((250, 224, 160), (self.end_x + 11, self.centre_y), 2.0)
        elif style == "gilded":
            canvas.outline(gold, self.inset(0.975, 0.88), 1.5)
            canvas.outline(gold, self.inset(1.0, 0.99), 0.7)
        elif style == "gallery":
            x = self.at(0.045)
            canvas.rect((62, 40, 27), (x, self.centre_y - self.beam * 0.24, self.beam * 0.16, self.beam * 0.48), 1.5)
            canvas.rect(gold, (x, self.centre_y - self.beam * 0.24, self.beam * 0.16, self.beam * 0.48), 1.5, 0.8)
            for pane in range(-2, 3):
                canvas.rect((248, 214, 138), (x + 1.4, self.centre_y + pane * self.beam * 0.09 - 1.2, self.beam * 0.09, 2.4), 0.4)
        elif style == "lanterns":
            for side in (-1, 1):
                lamp = (self.at(0.055), self.centre_y + side * self.beam * 0.17)
                canvas.circle((70, 48, 26), lamp, 2.6)
                canvas.circle((255, 224, 140), lamp, 1.8)
        elif style == "bulwarks":
            canvas.outline(shade(trim, 0.52), self.inset(0.97, 0.84), max(1.6, self.beam * 0.06))
            canvas.outline((120, 118, 112), self.inset(0.97, 0.84), 0.6)

    def draw_ensign(self, faction, design_name, streaming, phase):
        """The flag at the stern, blown out along the wind."""
        design = FLAG_DESIGNS.get(design_name)
        if design:
            field, symbol, mark = design["field"], design["symbol"], design["mark"]
        else:
            field, symbol, mark = _faction_palette("FLAG_PALETTES", faction, ((100, 100, 91), (235, 226, 196), "stripe"))
        if mark == "none":
            return
        staff = (self.start_x + self.length * 0.05, self.centre_y)
        reach = max(15.0, self.beam * 0.36)
        depth = reach * 0.62
        angle = math.radians(streaming)
        fly_x, fly_y = math.cos(angle), math.sin(angle)

        def place(along, across):
            return staff[0] + fly_x * along + fly_y * across, staff[1] + fly_y * along - fly_x * across
        ripple = [math.sin(phase * 1.3 + step * 1.5) * 1.3 * step / 2 for step in range(4)]
        top = [place(reach * step / 3, -depth / 2 + ripple[step]) for step in range(4)]
        bottom = [place(reach * step / 3, depth / 2 + ripple[step]) for step in range(4)]
        self.canvas.polygon(field, top + bottom[::-1])
        for step in range(3):
            if ripple[step + 1] < ripple[step]:
                self.canvas.polygon(shade(field, 0.80), [top[step], top[step + 1], bottom[step + 1], bottom[step]])
        draw_emblem(self.canvas, mark, symbol, field, lambda along, across: place(reach / 2 + along, (ripple[1] + ripple[2]) / 2 + across), depth)
        self.canvas.outline(blend(field, (20, 14, 10), 0.6), top + bottom[::-1], 0.5)
        self.canvas.circle((224, 186, 108), staff, 1.4)


class ShipLook(NamedTuple):
    """Everything that decides how a ship is painted, apart from the set of her sails."""

    ship_type: str = DEFAULT_SHIP_CLASS
    faction: str = "player"
    livery: int = 0
    customisation: tuple = ()
    cannon_loadout: tuple = ()
    cannon_upgrade: int = 0

    @classmethod
    def of(cls, ship_type, faction, livery=0, customisation=None, cannon_loadout=None, cannon_upgrade=0):
        return cls(ship_type, faction, livery, tuple(sorted((customisation or {}).items())),
                   tuple(sorted((cannon_loadout or {}).items())), int(cannon_upgrade))

    @property
    def fittings(self):
        """Her chosen fittings, or None for a ship that was never refitted."""
        return normalise_ship_customisation(dict(self.customisation)) if self.faction in {"player", "allied"} else None


def _paintwork(look, fittings):
    if look.faction == "player":
        _, hull, trim, sails = SHIP_LIVERIES[max(0, min(len(SHIP_LIVERIES) - 1, int(look.livery)))]
    else:
        hull, trim, sails = _faction_palette("SHIP_PALETTES", look.faction, ((69, 39, 34), (165, 92, 65), (201, 188, 158)))
    if fittings:
        finish = HULL_FINISHES[fittings["hull_finish"]]
        if finish["hull"] is not None:
            hull, trim = finish["hull"], finish["trim"]
        sails = SAIL_DESIGNS[fittings["sail_design"]]["primary"]
    return tuple(hull), tuple(trim), tuple(sails)


def paint_hull(look, detail, rowers=0, stroke=0.0):
    """The ship without her canvas, at detail pixels to the design unit. stroke runs 0..1 through one pull of the oars."""
    fittings = look.fittings
    painter = ShipPainter(look.ship_type, fittings, detail)
    colour, trim, _ = _paintwork(look, fittings)
    if rowers and pulls_oars(look.ship_type, rowers):
        painter.draw_oars(rowers, stroke)
    if painter.is_boat:
        if painter.rig == "raft":
            painter.draw_raft()
        else:
            painter.draw_open_boat(colour, trim)
            painter.draw_masts()
        return painter.canvas.surface
    painter.draw_hull(colour, trim)
    painter.draw_planking()
    painter.draw_deck_fittings()
    boat = fittings["ships_boat"] if fittings else "Longboat" if painter.length > 170 else NO_BOAT
    if boat != NO_BOAT:
        painter.draw_boat_on_deck(boat)
    painter.draw_quarterdeck(trim)
    cannon = fittings["cannon_type"] if fittings else "Standard Culverins"
    sequence = cannon_loadout_sequence(dict(look.cannon_loadout) or None, look.ship_type, cannon, look.cannon_upgrade)
    painter.draw_guns(sequence, cannon, fittings is not None and CANNON_MOUNTS[fittings["cannon_mount"]]["mode"] != "broadside")
    if fittings:
        painter.draw_ornament(VISUAL_UPGRADES[fittings["visual_upgrade"]]["style"], trim)
    painter.draw_shrouds()
    painter.draw_masts()
    return painter.canvas.surface


def paint_canvas(look, detail, trim, deployment, flutter=0.0):
    """The sails and ensign alone, to lay over paint_hull. flutter runs 0..1 through one ripple of the cloth."""
    fittings = look.fittings
    painter = ShipPainter(look.ship_type, fittings, detail)
    _, _, colour = _paintwork(look, fittings)
    design = SAIL_DESIGNS[fittings["sail_design"]] if fittings else {"pattern": "plain", "secondary": None}
    pattern = design["pattern"]
    flag_design = fittings["flag_design"] if fittings else None
    pirate = (
        look.faction in {"pirate", FACTION_SETTINGS["PIRATE_FACTION"]}
        or FLAG_DESIGNS.get(flag_design, {}).get("mark") in {"skull", "crossbones"}
        or pattern == "corsair"
    )
    sail_type = fittings["sail_type"] if fittings else "Standard Canvas"
    phase = flutter * math.tau
    SailPlan(painter.canvas, painter.stats, painter.centre_y, painter.half_beam, colour, design["secondary"], pattern, sail_type,
             pirate, deployment, trim, phase).draw(painter.masts, painter.rig)
    if painter.rig != "raft":
        painter.draw_ensign(look.faction, flag_design, trim.flag, phase)
    return painter.canvas.surface
