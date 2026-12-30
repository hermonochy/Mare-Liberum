import math

import pygame

from .graphics.textures import SurfaceCache
from .sail_trim import BROADSIDE_TRIM, Rigging, SailTrim
from .ship_rendering import paint_canvas, paint_hull
from .ships import pulls_oars

DETAIL_LEVELS = (0.75, 1.5, 3.0, 6.0)
OVERSAMPLING = 2.2
PORTRAIT_DETAIL = 3.0
TRIM_STEPS = SailTrim(6.0, 6.0, 0.25, 15.0)
FLUTTER_FRAMES = 4
FLUTTER_SECONDS = 1.5
OAR_FRAMES = 8
OAR_SECONDS = 0.79
FRAMES_PER_PAINTING = 2
SMOOTH_TURN_PIXELS = 0.7


class ShipSprites:
    """Paints ships when they are first needed, one at a time, and remembers the results."""

    def __init__(self):
        self.hulls = SurfaceCache(120, megabytes=60)
        self.dressed = SurfaceCache(400, megabytes=60)
        self.turned = SurfaceCache(400, megabytes=60)
        self.portraits = SurfaceCache(120, megabytes=40)
        self.rigging = {}
        self.latest = {}
        self.rested = 0
        self.seen = set()
        self.zoom = None
        self.zooming = False

    def begin_frame(self, zoom):
        """Forget ships that have sailed out of sight, and allow some more painting."""
        self.zooming, self.zoom = zoom != self.zoom, zoom
        self.rested += 1
        for owner in self.rigging.keys() - self.seen:
            del self.rigging[owner]
            self.latest.pop(owner, None)
        self.seen = set()

    def trim(self, owner, heading, wind_angle, seconds):
        self.seen.add(owner)
        if owner not in self.rigging:
            self.rigging[owner] = Rigging(heading, wind_angle)
        return self.rigging[owner].haul(heading, wind_angle, seconds)

    def dress(self, owner, look, trim, deployment, rowers, scale, seconds):
        """The ship under sail, bow to the right, at scale pixels to the design unit."""
        trim = SailTrim(*(round(value / step) * step for value, step in zip(trim, TRIM_STEPS)))
        deployment = round(max(0.0, min(1.0, deployment)) * 10) / 10
        flutter = int(seconds / FLUTTER_SECONDS * FLUTTER_FRAMES) % FLUTTER_FRAMES if deployment else 0
        stroke = int(seconds / OAR_SECONDS * OAR_FRAMES) % OAR_FRAMES if rowers and pulls_oars(look.ship_type, rowers) else 0
        rowers = rowers if pulls_oars(look.ship_type, rowers) else 0
        key = (look, trim, deployment, flutter, rowers, stroke, scale)
        if key not in self.dressed:
            if owner in self.latest and (self.rested < FRAMES_PER_PAINTING or self.zooming):
                return self.last_dressed(owner, look, scale) or self.dress_now(owner, key)
            self.rested = 0
        return self.dress_now(owner, key)

    def dress_now(self, owner, key):
        look, trim, deployment, flutter, rowers, stroke, scale = key
        sprite = self.dressed.get(key, lambda: self.paint(look, trim, deployment, flutter / FLUTTER_FRAMES, rowers, stroke / OAR_FRAMES, scale))
        self.latest[owner] = (key, sprite)
        return key, sprite

    def last_dressed(self, owner, look, scale):
        """How she looked a moment ago, to use until there is time to paint her properly. None if she has been refitted."""
        key, sprite = self.latest[owner]
        if key[0] != look:
            return None
        if key[-1] == scale:
            return key, sprite
        stretch = scale / key[-1]
        return (key, scale), pygame.transform.smoothscale(sprite, [max(6, round(side * stretch)) for side in sprite.get_size()])

    def paint(self, look, trim, deployment, flutter, rowers, stroke, scale):
        detail = next((level for level in DETAIL_LEVELS if level >= scale * OVERSAMPLING), DETAIL_LEVELS[-1])
        hull = self.hulls.get((look, detail, rowers, stroke), lambda: paint_hull(look, detail, rowers, stroke))
        ship = hull.copy()
        ship.blit(paint_canvas(look, detail, trim, deployment, flutter), (0, 0))
        return pygame.transform.smoothscale(ship, [max(6, round(side * scale / detail)) for side in ship.get_size()])

    def turn(self, key, sprite, heading):
        """(picture, shadow) of a dressed ship on a heading."""
        step = max(0.1, min(2.0, math.degrees(SMOOTH_TURN_PIXELS / max(8, sprite.get_width() / 2))))
        heading = round(heading / step) * step

        def build():
            picture = pygame.transform.rotozoom(sprite, -heading, 1.0)
            shadow = picture.copy()
            shadow.fill((0, 14, 24, 96), special_flags=pygame.BLEND_RGBA_MULT)
            return picture, shadow
        return self.turned.get((key, heading), build)

    def portrait(self, look, size, trim=BROADSIDE_TRIM, deployment=1.0):
        """The whole ship, bow to the right, as large as will fit in size."""
        def build():
            ship = paint_hull(look, PORTRAIT_DETAIL).copy()
            ship.blit(paint_canvas(look, PORTRAIT_DETAIL, trim, deployment), (0, 0))
            ship = ship.subsurface(ship.get_bounding_rect())
            scale = min(size[0] / ship.get_width(), size[1] / ship.get_height())
            return pygame.transform.smoothscale(ship, [max(1, round(side * scale)) for side in ship.get_size()])
        return self.portraits.get((look, tuple(size), trim, round(deployment, 1)), build)
