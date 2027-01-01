import math
from collections import OrderedDict

import pygame


def surface_bytes(value):
    """The memory held by a surface, or by a tuple of them."""
    if isinstance(value, pygame.Surface):
        return value.get_width() * value.get_height() * value.get_bytesize()
    return sum(map(surface_bytes, value)) if isinstance(value, tuple) else 0


class SurfaceCache:
    """Keeps the most recently used surfaces, up to a number and a size."""

    def __init__(self, limit, megabytes=None):
        self.limit = limit
        self.byte_limit = megabytes * 1_000_000 if megabytes else math.inf
        self.bytes = 0
        self.entries = OrderedDict()

    def get(self, key, build):
        if key in self.entries:
            self.entries.move_to_end(key)
            return self.entries[key]
        surface = build()
        self.put(key, surface)
        return surface

    def put(self, key, surface):
        self.bytes += surface_bytes(surface) - surface_bytes(self.entries.get(key))
        self.entries[key] = surface
        self.entries.move_to_end(key)
        while len(self.entries) > self.limit or (self.bytes > self.byte_limit and len(self.entries) > 1):
            self.bytes -= surface_bytes(self.entries.popitem(last=False)[1])

    def __contains__(self, key):
        return key in self.entries

    def clear(self):
        self.entries.clear()
        self.bytes = 0


class TextureLibrary:
    def __init__(self, folder):
        self.folder = folder
        self.images = {}
        self.variants = SurfaceCache(48)

    def image(self, name):
        if name not in self.images:
            source = pygame.image.load(str(self.folder / f"{name}.png"))
            has_alpha = bool(source.get_flags() & pygame.SRCALPHA)
            self.images[name] = source.convert_alpha() if has_alpha else source.convert()
        return self.images[name]

    def scaled(self, name, size, tint=None):
        def build():
            texture = pygame.transform.smoothscale(self.image(name), (size, size))
            if tint:
                texture.fill(tint, special_flags=pygame.BLEND_RGB_MULT)
            return texture
        return self.variants.get((name, size, tint), build)

    def doubled(self, name):
        """Two by two copies, so any crop smaller than one tile can be taken without wrapping."""
        def build():
            tile = self.image(name)
            width, height = tile.get_size()
            flags = tile.get_flags() & pygame.SRCALPHA
            sheet = pygame.Surface((width * 2, height * 2), flags, tile)
            for x in (0, width):
                for y in (0, height):
                    sheet.blit(tile, (x, y))
            return sheet
        return self.variants.get((name, "doubled"), build)

    def crop(self, name, world_x, world_y, world_width, world_height, tile_world_size, output_size):
        """A region of a tiling texture, enlarged to output_size. Best for soft, low-detail textures."""
        sheet = self.doubled(name)
        tile = sheet.get_width() // 2
        per_unit = tile / tile_world_size
        spans, offsets, sizes = [], [], []
        for origin, extent, pixels in zip((world_x, world_y), (world_width, world_height), output_size):
            texel = pixels / (extent * per_unit)
            start = origin * per_unit
            texels = min(tile, math.ceil(extent * per_unit) + 2)
            spans.append((int(math.floor(start)) % tile, texels))
            sizes.append(max(pixels, round(texels * texel)))
            offsets.append(min(sizes[-1] - pixels, round((start - math.floor(start)) * texel)))
        region = sheet.subsurface((spans[0][0], spans[1][0], spans[0][1], spans[1][1]))
        return pygame.transform.smoothscale(region, sizes).subsurface((*offsets, *output_size))


class DriftingVeil:
    """A soft overlay painted small, enlarged, then slid along with the camera until it goes stale."""

    def __init__(self, cell, lifetime=math.inf, margin_cells=5):
        self.cell = cell
        self.lifetime = lifetime
        self.margin_cells = margin_cells
        self.surface = self.key = self.fresh = None
        self.origin = (0.0, 0.0)
        self.expires = 0.0

    def spoil(self):
        """Have it painted again at the next chance."""
        self.expires = -math.inf

    def draw(self, screen, camera_x, camera_y, zoom, seconds, paint, special_flags=0):
        screen.blit(*self.prepare(screen.get_size(), camera_x, camera_y, zoom, seconds, paint), special_flags=special_flags)

    def prepare(self, view_size, camera_x, camera_y, zoom, seconds, paint):
        """The surface and where it goes. paint(world_x, world_y, world_width, world_height, grid) returns a surface of grid size."""
        width, height = view_size
        left, top = camera_x - width / (2 * zoom), camera_y - height / (2 * zoom)
        key = (zoom, width, height)
        margin = self.margin_cells * self.cell
        corner = ((self.origin[0] - left) * zoom, (self.origin[1] - top) * zoom)
        if key != self.key or not all(-2 * margin <= side <= 0 for side in corner):
            self.key = key
            self.fresh = self.paint(left, top, width, height, zoom, paint)
            self.expires = seconds
        if self.fresh:
            (small, self.origin), self.fresh = self.fresh, None
            half = pygame.transform.smoothscale(small, [side * self.cell // 2 for side in small.get_size()])
            size = tuple(side * 2 for side in half.get_size())
            if self.surface is None or self.surface.get_size() != size:
                self.surface = pygame.Surface(size, half.get_flags() & pygame.SRCALPHA, half)
            pygame.transform.scale(half, size, self.surface)
            self.expires = seconds + self.lifetime
        elif seconds >= self.expires:
            self.fresh = self.paint(left, top, width, height, zoom, paint)
        return self.surface, (round((self.origin[0] - left) * zoom), round((self.origin[1] - top) * zoom))

    def paint(self, left, top, width, height, zoom, paint):
        cell = self.cell / zoom
        grid = tuple(extent // self.cell + 2 + self.margin_cells * 2 for extent in (width, height))
        origin = tuple((math.floor(edge / cell) - self.margin_cells) * cell for edge in (left, top))
        return paint(*origin, grid[0] * cell, grid[1] * cell, grid), origin


def tile_across(target, tile, offset_x, offset_y, special_flags=0):
    width, height = tile.get_size()
    start_x = -(int(offset_x) % width)
    start_y = -(int(offset_y) % height)
    target.fblits([
        (tile, (x, y))
        for x in range(start_x, target.get_width(), width)
        for y in range(start_y, target.get_height(), height)
    ], special_flags)
