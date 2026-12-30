import math
import random
from operator import itemgetter
from typing import NamedTuple

import pygame

from .textures import SurfaceCache, tile_across

LIFETIME = 4.2
SAMPLE_LIMIT = 70
MINIMUM_SPEED = 9.0
KELVIN_SPREAD = 0.23
ALPHA_STEPS = 10
LATHER_WORLD_SIZE = 430.0
FROTH = (244, 252, 250)
AERATED = (118, 204, 204)
TROUGH = (4, 38, 58)
SPRAY_LIMIT = 70
SOFTNESS = 3
CLOSE_ZOOM = 1.3
STRENGTH = itemgetter(0)


class Hull(NamedTuple):
    """What the water needs to know about a ship: where she is and how hard she is driving through it."""

    key: object
    x: float
    y: float
    heading: float
    speed: float
    length: float
    beam: float
    top_speed: float
    under_way: bool

    @property
    def effort(self):
        """0 lying still, 1 at full speed."""
        if not self.under_way or self.speed < MINIMUM_SPEED:
            return 0.0
        return min(1.0, max(0.18, (self.speed / max(60.0, self.top_speed) * 1.25) ** 0.7))


class Wash(NamedTuple):
    """Churned water left at the stern a moment ago."""

    x: float
    y: float
    side_x: float
    side_y: float
    laid: float
    effort: float


class Trail:
    def __init__(self):
        self.washes = []
        self.clock = 0.0
        self.spray = []
        self.pitch = random.random() * math.tau


class WakeRenderer:
    """Bow waves, spray and the long lane of froth behind a moving hull."""

    def __init__(self, textures):
        self.textures = textures
        self.trails = {}
        self.hulls = []
        self.froth = self.water = self.canvas = None
        self.puffs = SurfaceCache(260, megabytes=20)

    def advance(self, hulls, elapsed, real_seconds):
        self.hulls = hulls
        for hull in hulls:
            trail = self.trails.setdefault(hull.key, Trail())
            trail.clock += elapsed
            trail.pitch += real_seconds * (2.6 + hull.effort * 1.6)
            self.lay_wash(trail, hull)
            self.throw_spray(trail, hull, real_seconds)
        for key in self.trails.keys() - {hull.key for hull in hulls}:
            del self.trails[key]

    @staticmethod
    def lay_wash(trail, hull):
        washes = trail.washes
        while washes and trail.clock - washes[0].laid > LIFETIME:
            washes.pop(0)
        angle = math.radians(hull.heading)
        ahead_x, ahead_y = math.cos(angle), math.sin(angle)
        x, y = hull.x - ahead_x * hull.length * 0.40, hull.y - ahead_y * hull.length * 0.40
        spacing = max(12.0, hull.beam * 0.80)
        travelled = math.dist((x, y), washes[-1][:2]) if washes else math.inf
        if travelled < spacing:
            return
        if hull.effort <= 0.0:
            return
        if washes and travelled < 520.0:
            last, steps = washes[-1], int(travelled / spacing)
            for step in range(1, steps + 1):
                blend = step / steps
                washes.append(Wash(
                    last.x + (x - last.x) * blend, last.y + (y - last.y) * blend, -ahead_y, ahead_x,
                    last.laid + (trail.clock - last.laid) * blend, hull.effort,
                ))
        else:
            washes[:] = [Wash(x, y, -ahead_y, ahead_x, trail.clock, hull.effort)]
        del washes[:-SAMPLE_LIMIT]

    @staticmethod
    def throw_spray(trail, hull, seconds):
        """Droplets flung from the stem, kept as offsets from it: [along, across, drift, lift, age, life, size]."""
        for drop in trail.spray:
            drop[0] += drop[2] * seconds
            drop[1] += drop[3] * seconds
            drop[3] *= 1.0 - 1.8 * seconds
            drop[4] += seconds
        trail.spray = [drop for drop in trail.spray if drop[4] < drop[5]]
        effort = hull.effort
        if effort < 0.3 or seconds <= 0.0:
            return
        plunge = max(0.0, math.sin(trail.pitch)) ** 3
        wanted = seconds * effort * (16.0 + 170.0 * plunge * effort) * min(2.0, hull.beam / 18.0)
        count = int(wanted) + (random.random() < wanted % 1.0)
        for _ in range(min(count, SPRAY_LIMIT - len(trail.spray))):
            side = random.choice((-1.0, 1.0))
            trail.spray.append([
                random.uniform(-0.10, 0.02) * hull.length, side * random.uniform(0.02, 0.26) * hull.beam,
                -hull.length * random.uniform(0.05, 0.55), side * hull.beam * random.uniform(0.5, 1.7) * (0.6 + effort),
                0.0, random.uniform(0.35, 0.85), random.uniform(0.7, 1.9),
            ])

    def draw(self, screen, camera_x, camera_y, zoom):
        """All the foam goes on one small layer, the strongest last, and is enlarged over the sea where there is any.

        The layer is laid out from a fixed grid on the sea, so foam keeps its shape while the camera slides over it.
        """
        width, height = screen.get_size()
        reduction = 2 if zoom < CLOSE_ZOOM else 3
        scale = zoom / reduction
        size = (width // reduction + SOFTNESS + 2, height // reduction + SOFTNESS + 2)
        corner = [middle * scale - side / (2 * reduction) for middle, side in ((camera_x, width), (camera_y, height))]
        column, row = (math.floor(edge / SOFTNESS) * SOFTNESS for edge in corner)
        slide_x, slide_y = round((column - corner[0]) * reduction), round((row - corner[1]) * reduction)
        left, top = column / scale, row / scale
        window = pygame.Rect((0, 0), size)
        collars = []
        water, froth, areas = [], [], []
        for hull in self.hulls:
            foam = Foam(hull, self.trails[hull.key], left, top, scale)
            area = foam.area.clip(window)
            if area.width > 1 and area.height > 1:
                foam.gather(water, froth)
                areas.append(area)
                collars.append(foam)
        if not areas:
            return
        self.fit_layers(size, reduction)
        areas = self.merged(areas)
        self.paint_shapes(self.water, AERATED, water, [self.coarser(area) for area in areas], 1 / SOFTNESS)
        self.paint_shapes(self.froth, FROTH, froth, areas, 1.0)
        lather = self.lather(scale)
        for area in areas:
            froth_part = self.froth.subsurface(area)
            tile_across(froth_part, lather, column + area.x, row + area.y, pygame.BLEND_RGBA_SUB)
            soft = self.coarser(area)
            foam = pygame.transform.smoothscale(self.water.subsurface(soft), (soft.width * SOFTNESS, soft.height * SOFTNESS))
            foam.blit(froth_part, (area.x - soft.x * SOFTNESS, area.y - soft.y * SOFTNESS))
            if self.foam_is_close(reduction):
                foam = pygame.transform.box_blur(foam, 1)
            full_size = (foam.get_width() * reduction, foam.get_height() * reduction)
            enlarged = pygame.transform.smoothscale(foam, full_size, self.canvas.subsurface((0, 0), full_size))
            screen.blit(enlarged, (soft.x * SOFTNESS * reduction + slide_x, soft.y * SOFTNESS * reduction + slide_y))
        for foam in collars:
            self.draw_collar(screen, foam, lather, (column, row), (slide_x, slide_y), reduction)

    @staticmethod
    def foam_is_close(reduction):
        """Close to, the edges of the small layer would show if they were not blurred."""
        return reduction > 2

    def draw_collar(self, screen, foam, lather, corner, slide, reduction):
        """The foam that a hull carries along with her, painted apart so that it never slips against her sides."""
        reach = math.ceil(foam.reach) + 1
        area = self.froth.subsurface((0, 0, min(self.froth.get_width(), reach * 2), min(self.froth.get_height(), reach * 2)))
        shapes = [(strength, colour, [(x - foam.x + reach, y - foam.y + reach) for x, y in points]) for strength, colour, points in foam.collar()]
        self.paint_shapes(area, FROTH, shapes, [area.get_rect()], 1.0)
        tile_across(area, lather, corner[0] + foam.x - reach, corner[1] + foam.y - reach, pygame.BLEND_RGBA_SUB)
        softened = pygame.transform.box_blur(area, 1) if self.foam_is_close(reduction) else area
        size = [side * reduction for side in area.get_size()]
        enlarged = pygame.transform.smoothscale(softened, size, self.canvas.subsurface((0, 0), size))
        screen.blit(enlarged, [round((place - reach) * reduction + shift) for place, shift in zip((foam.x, foam.y), slide)])

    def fit_layers(self, size, reduction):
        """The froth keeps its detail. The stirred water under it is painted smaller still, to blur its edges."""
        if self.froth is None or self.froth.get_size() != size:
            self.froth = pygame.Surface(size, pygame.SRCALPHA)
            self.water = pygame.Surface([side // SOFTNESS + 2 for side in size], pygame.SRCALPHA)
            self.canvas = pygame.Surface([(side + SOFTNESS * 3) * reduction for side in size], pygame.SRCALPHA)

    @staticmethod
    def coarser(area):
        """The same area on the smaller layer, rounded outwards."""
        left, top = area.x // SOFTNESS, area.y // SOFTNESS
        return pygame.Rect(left, top, (area.right - 1) // SOFTNESS + 1 - left, (area.bottom - 1) // SOFTNESS + 1 - top)

    @staticmethod
    def paint_shapes(layer, clear_colour, shapes, areas, scale):
        for area in areas:
            layer.fill((*clear_colour, 0), area)
        shapes.sort(key=STRENGTH)
        for strength, colour, points in shapes:
            if scale != 1.0:
                points = [(x * scale, y * scale) for x, y in points]
            pygame.draw.polygon(layer, (*colour, min(255, int(strength))), points)

    @staticmethod
    def merged(areas):
        """Join overlapping areas until none overlap, so that no foam is laid down twice."""
        apart = []
        for area in areas:
            area = area.copy()
            while (index := area.collidelist(apart)) >= 0:
                area.union_ip(apart.pop(index))
            apart.append(area)
        return apart

    def lather(self, scale):
        """The froth texture, repeated often enough that its bubbles never become boulders."""
        size = LATHER_WORLD_SIZE * scale
        while size < 130:
            size *= 2
        while size > 460:
            size /= 2
        return self.textures.scaled("lather", round(size / 8) * 8)

    def draw_spray(self, screen, to_screen, zoom):
        """The spray stands above the water, so it goes on after the ships."""
        blits = []
        for hull in self.hulls:
            spray = self.trails[hull.key].spray
            if not spray:
                continue
            angle = math.radians(hull.heading)
            ahead_x, ahead_y = math.cos(angle), math.sin(angle)
            stem = (hull.x + ahead_x * hull.length * 0.50, hull.y + ahead_y * hull.length * 0.50)
            for index, (along, across, _, _, age, life, size) in enumerate(spray):
                x, y = to_screen(stem[0] + ahead_x * along - ahead_y * across, stem[1] + ahead_y * along + ahead_x * across)
                fade = 1.0 - age / life
                pixels = max(3, round((3.0 + size * (2.2 + 5.2 * age / life)) * zoom))
                puff = self.puff(index % 4, pixels, max(1, round(ALPHA_STEPS * fade)))
                blits.append((puff, (x - pixels // 2, y - pixels // 2)))
        screen.fblits(blits)

    def puff(self, variant, size, alpha):
        size = size if size < 12 else size // 3 * 3

        def build():
            puff = pygame.transform.smoothscale(self.textures.image(f"spray_{variant}"), (size, size))
            puff.fill((255, 255, 255, round((235 if size < 12 else 200) * alpha / ALPHA_STEPS)), special_flags=pygame.BLEND_RGBA_MULT)
            return puff
        return self.puffs.get((variant, size, alpha), build)


class Foam:
    """One ship's disturbed water, as (strength, colour, outline) shapes for the renderer to paint."""

    def __init__(self, hull, trail, left, top, scale):
        self.scale = scale
        self.effort = hull.effort
        self.pitch = trail.pitch
        angle = math.radians(hull.heading)
        self.ahead_x, self.ahead_y = math.cos(angle), math.sin(angle)
        self.x, self.y = (hull.x - left) * scale, (hull.y - top) * scale
        self.length, self.beam = hull.length * scale, hull.beam * scale
        self.lane = []
        travelled = self.length * 0.90
        previous = self.beside(-0.40)
        for wash in reversed(trail.washes):
            point = ((wash.x - left) * scale, (wash.y - top) * scale)
            travelled += math.dist(point, previous)
            previous = point
            self.lane.append((point, (wash.side_x, wash.side_y), travelled, (trail.clock - wash.laid) / LIFETIME, wash.effort, wash.laid))
        reach = self.reach = self.length * 0.56 + self.beam * 0.6
        xs, ys = [self.x - reach, self.x + reach], [self.y - reach, self.y + reach]
        for (x, y), _, distance, *_ in self.lane:
            spread = self.wave_spread(distance) + self.beam
            xs += (x - spread, x + spread)
            ys += (y - spread, y + spread)
        self.area = pygame.Rect(int(min(xs)), int(min(ys)), int(max(xs) - min(xs)) + 2, int(max(ys) - min(ys)) + 2)

    def beside(self, along, across=0.0):
        """A point beside the hull: along in ship's lengths from amidships, across in beams from the keel."""
        forward, sideways = along * self.length, across * self.beam
        return self.x + self.ahead_x * forward - self.ahead_y * sideways, self.y + self.ahead_y * forward + self.ahead_x * sideways

    def wave_spread(self, distance):
        """How far out the bow wave has run by the time the stem is this far ahead of it."""
        return self.beam * 0.30 + distance * KELVIN_SPREAD

    def gather(self, water, froth):
        if self.lane:
            self.gather_bow_waves(water, froth)
            self.gather_lane(water, 0.46, 0.62, 118, AERATED)
            self.gather_lane(froth, 0.58, 0.50, 165, FROTH)
            self.gather_lane(froth, 0.40, 0.30, 215, FROTH)
            self.gather_lane(froth, 0.20, 0.08, 290, FROTH)

    def collar(self):
        shapes = []
        self.gather_waterline(shapes)
        if self.effort > 0.0:
            self.gather_bow_curl(shapes)
        return shapes

    def gather_lane(self, shapes, breadth, spreading, density, colour):
        """The churned lane astern."""
        quarter = self.beam * breadth * 0.9
        x, y = self.beside(-0.36)
        across_x, across_y = -self.ahead_y * quarter, self.ahead_x * quarter
        starboard, port, strength = (x + across_x, y + across_y), (x - across_x, y - across_y), self.effort
        for (x, y), (side_x, side_y), _, age, effort, laid in self.lane:
            half = self.beam * (breadth + spreading * age) * (0.6 + 0.4 * effort)
            ragged = 0.20 * min(1.0, age * 6.0)
            out, back = half * (1.0 + ragged * math.sin(laid * 23.0)), half * (1.0 + ragged * math.sin(laid * 17.0 + 2.0))
            older_starboard, older_port = (x + side_x * out, y + side_y * out), (x - side_x * back, y - side_y * back)
            if density * strength >= 1.0:
                shapes.append((density * strength, colour, (starboard, port, older_port, older_starboard)))
            starboard, port, strength = older_starboard, older_port, effort * (1.0 - age) ** 1.25

    def gather_bow_waves(self, water, froth):
        """The waves that peel from the stem and spread astern in a wedge, a ladder of short curling crests."""
        spacing = max(4.0, self.beam * 0.62)
        path = [(self.beside(0.5 - along), (-self.ahead_y, self.ahead_x), along * self.length, 0.0, self.effort, 0.0) for along in (0.0, 0.3, 0.6, 0.9)]
        path += self.lane
        due = spacing * 0.8
        for (near, _, start, *_), (far, side, end, age, effort, _) in zip(path, path[1:]):
            while due <= end:
                blend = (due - start) / max(0.001, end - start)
                fade = math.exp(-due / max(1.0, self.length * 1.7))
                strength = effort * (1.0 - age) * fade
                if strength < 0.02:
                    return
                x, y = near[0] + (far[0] - near[0]) * blend, near[1] + (far[1] - near[1]) * blend
                self.gather_crests(water, froth, x, y, side, due, strength)
                due += spacing * (1.0 + 0.5 * due / max(1.0, self.length))

    def gather_crests(self, water, froth, x, y, side, distance, strength):
        """One rung of the ladder: a crest to port and another to starboard, each with a shadowed trough behind it."""
        side_x, side_y = side
        ahead_x, ahead_y = side_y, -side_x
        spread = self.wave_spread(distance)
        reach = self.beam * (0.40 + 0.16 * min(3.0, distance / max(1.0, self.length)))
        thick = reach * 0.24
        for facing in (-1.0, 1.0):
            out_x, out_y = side_x * facing, side_y * facing

            def place(outward, forward):
                return x + out_x * (spread + outward) + ahead_x * forward, y + out_y * (spread + outward) + ahead_y * forward
            inner, outer = place(-reach * 0.34, reach * 0.95), place(reach * 0.42, -reach * 1.05)
            brow, back = place(reach * 0.30, thick * 0.4), place(-reach * 0.02, -thick * 1.1)
            water.append((min(150.0, 210 * strength), TROUGH, (inner, back, outer, place(-reach * 0.34, -thick * 3.2))))
            froth.append((210 * strength, FROTH, (inner, place(reach * 0.44, thick * 1.0), outer, place(-reach * 0.10, -thick * 2.0))))
            froth.append((450 * strength, FROTH, (inner, brow, outer, back)))

    def gather_waterline(self, froth):
        """Froth where the sides meet the sea. Even a ship at anchor has a little."""
        swell = 0.5 + 0.5 * math.sin(self.pitch)
        grow = 1.05 + 0.05 * swell + 0.04 * self.effort
        sides = [(0.51, 0.02), (0.40, 0.33), (0.10, 0.50), (-0.24, 0.49), (-0.46, 0.30)]
        outline = [self.beside(along * (0.6 + grow * 0.4), across * grow) for along, across in sides]
        outline += [self.beside(along * (0.6 + grow * 0.4), -across * grow) for along, across in reversed(sides)]
        froth.append((120 + 34 * swell + 90 * self.effort, FROTH, outline))

    def gather_bow_curl(self, froth):
        """The two curls of white water a cutwater turns over, rising and falling as she pitches."""
        plunge = max(0.0, math.sin(self.pitch)) ** 2
        curl = self.effort * (0.14 + 0.26 * plunge)
        for side in (-1.0, 1.0):
            froth.append((255 * min(1.0, 0.45 + self.effort), FROTH, [
                self.beside(0.53 + 0.04 * plunge * self.effort, 0.0), self.beside(0.47, side * (0.18 + curl * 0.8)),
                self.beside(0.36, side * (0.38 + curl)), self.beside(0.20, side * (0.54 + curl * 0.7)),
                self.beside(0.06, side * (0.56 + curl * 0.2)), self.beside(0.12, side * 0.44), self.beside(0.40, side * 0.16),
            ]))
