import math

import pygame

from .textures import SurfaceCache, tile_across


SEAMLESS_TIMBER = (130, 8)


class Interface:
    """The ship's own stationery: parchment, planking and brass, used by every screen."""

    INK = (54, 34, 20)
    INK_FADED = (112, 82, 54)
    RUBRIC = (128, 38, 24)
    PARCHMENT = (234, 214, 170)
    CREAM = (250, 236, 204)
    GOLD = (226, 184, 104)
    BRASS = (190, 146, 78)
    BRASS_DARK = (98, 68, 34)
    TIMBER = (62, 40, 26)
    NIGHT = (14, 20, 24)
    BLOOD = (156, 40, 30)
    VERDIGRIS = (92, 142, 112)

    def __init__(self, textures, title_font_path):
        self.textures = textures
        self.title_font_path = str(title_font_path)
        self.titles = SurfaceCache(4)
        self.panels = SurfaceCache(64)
        self.roses = SurfaceCache(8)
        self.shades = SurfaceCache(4)
        self.letters = SurfaceCache(900)

    def draw_shade(self, screen, strength=150):
        def build():
            shade = pygame.Surface(screen.get_size(), pygame.SRCALPHA)
            shade.fill((*self.NIGHT, strength))
            return shade
        screen.blit(self.shades.get((screen.get_size(), strength), build), (0, 0))

    def draw_parchment(self, screen, rect, border=True):
        rect = pygame.Rect(rect)
        margin = 14
        panel = self.panels.get(("parchment", rect.size, border), lambda: self.build_parchment(rect.size, margin, border))
        screen.blit(panel, (rect.x - margin, rect.y - margin))

    def draw_wood(self, screen, rect, trim=True):
        rect = pygame.Rect(rect)
        margin = 14
        panel = self.panels.get(("wood", rect.size, trim), lambda: self.build_wood(rect.size, margin, trim))
        screen.blit(panel, (rect.x - margin, rect.y - margin))

    def draw_tag(self, screen, rect, colour=None):
        """A small dark label, for text laid straight over the sea."""
        rect = pygame.Rect(rect)
        key = ("tag", rect.size, colour)

        def build():
            tag = pygame.Surface(rect.size, pygame.SRCALPHA)
            face = colour or (30, 24, 18)
            body = tag.get_rect()
            pygame.draw.rect(tag, (*face, 206), body, border_radius=5)
            pygame.draw.rect(tag, (*self.BRASS, 150), body, 1, border_radius=5)
            return tag
        screen.blit(self.panels.get(key, build), rect)

    def draw_button(self, screen, rect, text, font, selected=False, enabled=True, closing=False):
        rect = pygame.Rect(rect)
        face = self.panels.get(("button", rect.size, selected, enabled, closing), lambda: self.build_button(rect.size, selected, enabled, closing))
        screen.blit(face, rect)
        colour = self.CREAM if closing else self.INK if selected else self.CREAM if enabled else (156, 138, 112)
        label = self.lettering(font, text, colour, rect.width - 14, rect.height + 4)
        screen.blit(label, label.get_rect(center=rect.center))

    def draw_page(self, screen, size, title, title_font, subtitle="", subtitle_font=None):
        """A sheet of parchment over the dimmed scene, with a heading. Returns the sheet and the space left for content."""
        width, height = screen.get_size()
        self.draw_shade(screen)
        sheet = pygame.Rect(0, 0, min(size[0], width - 40), min(size[1], height - 36))
        sheet.center = (width // 2, height // 2)
        self.draw_parchment(screen, sheet)
        self.draw_line(screen, title, title_font, self.RUBRIC, (sheet.centerx, sheet.y + 26), sheet.width - 90, "midtop")
        y = sheet.y + 32 + title_font.get_linesize()
        if subtitle:
            self.draw_line(screen, subtitle, subtitle_font, self.INK_FADED, (sheet.centerx, y), sheet.width - 90, "midtop")
            y += subtitle_font.get_linesize() + 4
        self.draw_rule(screen, sheet.x + 44, sheet.right - 44, y + 6)
        return sheet, pygame.Rect(sheet.x + 40, y + 20, sheet.width - 80, sheet.bottom - y - 74)

    def draw_footer(self, screen, sheet, text, font):
        self.draw_line(screen, text, font, self.INK_FADED, (sheet.centerx, sheet.bottom - 24), sheet.width - 70, "midbottom")

    def lettering(self, font, text, colour, width=0, height=0, alpha=255):
        """A line of text, squeezed into width and height if they are given. Kept, because few lines change between frames."""
        def build():
            line = font.render(str(text), True, colour)
            squeeze = min([1.0] + [limit / side for limit, side in zip((width, height), line.get_size()) if limit > 0 and side > 0])
            if squeeze < 1.0:
                line = pygame.transform.smoothscale(line, [max(1, round(side * squeeze)) for side in line.get_size()])
            if alpha < 255:
                line.set_alpha(alpha)
            return line
        return self.letters.get((font, str(text), colour, width, height, alpha), build)

    def draw_line(self, screen, text, font, colour, position, limit, anchor="topleft"):
        """One line of text, squeezed if it is wider than limit. Returns where it was drawn."""
        line = self.lettering(font, text, colour, limit)
        place = line.get_rect(**{anchor: position})
        screen.blit(line, place)
        return place

    def draw_well(self, screen, rect):
        """A ruled-off area on a sheet, slightly darker than the page."""
        rect = pygame.Rect(rect)

        def build():
            well = pygame.Surface(rect.size, pygame.SRCALPHA)
            pygame.draw.rect(well, (110, 72, 36, 38), well.get_rect(), border_radius=4)
            pygame.draw.rect(well, (*self.INK_FADED, 150), well.get_rect(), 1, border_radius=4)
            return well
        screen.blit(self.panels.get(("well", rect.size), build), rect)

    def draw_water(self, screen, rect):
        """A patch of sea to set a ship against."""
        rect = pygame.Rect(rect)

        def build():
            patch = self.textured_plate(rect.size, "water", 5)
            patch.fill((62, 172, 200, 255), special_flags=pygame.BLEND_RGBA_MULT)
            self.darken_edges(patch, 8, 90, (4, 24, 36), 5)
            pygame.draw.rect(patch, self.BRASS_DARK, patch.get_rect(), 1, border_radius=5)
            return patch
        screen.blit(self.panels.get(("water", rect.size), build), rect)

    def draw_comparison(self, screen, rect, fraction, other_fraction):
        """A gauge with a notch where the thing it is compared with would stand."""
        rect = pygame.Rect(rect)
        self.draw_gauge(screen, rect, fraction, self.VERDIGRIS if fraction >= other_fraction else (196, 138, 66))
        x = rect.x + 3 + round((rect.width - 6) * max(0.0, min(1.0, other_fraction)))
        pygame.draw.line(screen, self.INK, (x, rect.y - 3), (x, rect.bottom + 2), 2)

    def draw_chips(self, screen, area, chips, font):
        """Short remarks in small boxes, wrapped across an area. Green is better, red worse, and None neither.

        Whatever does not fit is left out. Returns the y below them.
        """
        x, y, height = area.x, area.y, font.get_linesize() + 2
        for words, better in chips:
            colour = (52, 104, 74) if better else self.BLOOD if better is False else self.INK_FADED
            letters = self.lettering(font, words, self.CREAM)
            chip = pygame.Rect(x, y, letters.get_width() + 14, height)
            if chip.right > area.right and x > area.x:
                x, y = area.x, y + height + 5
                chip.topleft = (x, y)
            if chip.bottom > area.bottom:
                break
            pygame.draw.rect(screen, colour, chip, border_radius=height // 2)
            screen.blit(letters, letters.get_rect(center=chip.center))
            x = chip.right + 6
        return y + height + 6 if chips else area.y

    def draw_row(self, screen, rect, selected=False, alternate=False, focused=False):
        rect = pygame.Rect(rect)

        def build():
            row = pygame.Surface(rect.size, pygame.SRCALPHA)
            tint = (128, 78, 34, 92) if selected else (110, 72, 36, 26) if alternate else (0, 0, 0, 0)
            pygame.draw.rect(row, tint, row.get_rect(), border_radius=4)
            if selected or focused:
                pygame.draw.rect(row, self.RUBRIC if focused else self.INK_FADED, row.get_rect(), 2 if focused else 1, border_radius=4)
            return row
        screen.blit(self.panels.get(("row", rect.size, selected, alternate, focused), build), rect)

    def draw_tick(self, screen, centre, size, colour=(58, 112, 62)):
        x, y = centre
        pygame.draw.lines(screen, colour, False, [(x - size * 0.5, y), (x - size * 0.1, y + size * 0.4), (x + size * 0.6, y - size * 0.5)], 3)

    def engraved_title(self, text, size):
        """The game's name in gold leaf, with a dark edge so that it reads over a painting."""
        def build():
            font = pygame.font.Font(self.title_font_path, size)
            letters = font.render(text, True, (255, 255, 255)).convert_alpha()
            width, height = letters.get_size()
            title = pygame.Surface((width + 24, height + 24), pygame.SRCALPHA)
            edge = font.render(text, True, (40, 20, 8)).convert_alpha()
            glow = pygame.Surface(title.get_size(), pygame.SRCALPHA)
            glow.blit(edge, (12, 14))
            title.blit(pygame.transform.box_blur(glow, 7), (0, 0))
            title.blit(pygame.transform.box_blur(glow, 3), (0, 0))
            for x in (-2, 0, 2):
                for y in (-2, 0, 3):
                    title.blit(edge, (12 + x, 12 + y))
            leaf = pygame.Surface((1, 5))
            for row, colour in enumerate(((255, 246, 208), (250, 220, 140), (222, 166, 76), (244, 206, 118), (186, 122, 48))):
                leaf.set_at((0, row), colour)
            letters.blit(pygame.transform.smoothscale(leaf, (width, height)), (0, 0), special_flags=pygame.BLEND_RGB_MULT)
            title.blit(letters, (12, 12))
            return title
        return self.titles.get((text, size), build)

    def draw_rule(self, screen, start_x, end_x, y, colour=None):
        colour = colour or self.INK_FADED
        middle = (start_x + end_x) // 2
        pygame.draw.line(screen, colour, (start_x, y), (middle - 10, y))
        pygame.draw.line(screen, colour, (middle + 10, y), (end_x, y))
        pygame.draw.polygon(screen, colour, [(middle, y - 4), (middle + 6, y), (middle, y + 4), (middle - 6, y)])

    def draw_gauge(self, screen, rect, fraction, colour):
        rect = pygame.Rect(rect)
        fraction = max(0.0, min(1.0, fraction))
        pygame.draw.rect(screen, (24, 17, 12), rect, border_radius=rect.height // 2)
        inner = rect.inflate(-4, -4)
        filled = pygame.Rect(inner.x, inner.y, round(inner.width * fraction), inner.height)
        if filled.width > 0:
            pygame.draw.rect(screen, colour, filled, border_radius=inner.height // 2)
            gleam = tuple(min(255, channel + 54) for channel in colour)
            pygame.draw.line(screen, gleam, (filled.x + 3, filled.y + 1), (max(filled.x + 3, filled.right - 4), filled.y + 1))
        pygame.draw.rect(screen, self.BRASS, rect, 1, border_radius=rect.height // 2)

    def draw_coin(self, screen, centre, radius):
        x, y = centre
        pygame.draw.circle(screen, (112, 74, 26), (x + 1, y + 1), radius)
        pygame.draw.circle(screen, (214, 164, 66), centre, radius)
        pygame.draw.circle(screen, (248, 214, 128), centre, radius, 1)
        pygame.draw.line(screen, (134, 90, 32), (x - radius // 2, y), (x + radius // 2, y))
        pygame.draw.line(screen, (134, 90, 32), (x, y - radius // 2), (x, y + radius // 2))

    def draw_sky_dial(self, screen, centre, radius, hour):
        """The sun by day or the moon by night, on its way across a small round sky."""
        moment = int(hour * 6)

        def build():
            scale, size = 3, radius * 2 + 2
            dial = pygame.Surface((size * scale, size * scale), pygame.SRCALPHA)
            middle, reach = pygame.Vector2(size * scale / 2), radius * scale
            now = moment / 6.0
            day = 6.0 <= now < 18.0
            low = min(abs(now - 6.0), abs(now - 18.0)) < 1.4
            sky = (222, 146, 104) if low else (124, 176, 196) if day else (26, 34, 62)
            pygame.draw.circle(dial, sky, middle, reach)
            turn = math.pi * (1.0 - ((now - 6.0) % 12.0) / 12.0)
            light = middle + pygame.Vector2(math.cos(turn), -math.sin(turn)) * reach * 0.60 + pygame.Vector2(0, reach * 0.22)
            if day:
                pygame.draw.circle(dial, (255, 236, 176), light, reach * 0.30)
                pygame.draw.circle(dial, (250, 206, 92), light, reach * 0.22)
            else:
                for x, y in ((-0.5, -0.35), (0.45, -0.55), (0.1, -0.1), (-0.15, -0.7), (0.62, -0.05)):
                    pygame.draw.circle(dial, (206, 212, 226), middle + pygame.Vector2(x, y) * reach, scale * 0.8)
                pygame.draw.circle(dial, (238, 234, 214), light, reach * 0.25)
                pygame.draw.circle(dial, sky, light + pygame.Vector2(reach * 0.12, -reach * 0.05), reach * 0.21)
            sea = pygame.Surface(dial.get_size(), pygame.SRCALPHA)
            pygame.draw.circle(sea, (36, 92, 108) if day else (14, 38, 62), middle, reach)
            sea.fill((0, 0, 0, 0), (0, 0, size * scale, round(middle.y + reach * 0.30)))
            dial.blit(sea, (0, 0))
            pygame.draw.circle(dial, self.BRASS_DARK, middle, reach, scale * 3)
            pygame.draw.circle(dial, self.BRASS, middle, reach - scale, scale)
            return pygame.transform.smoothscale(dial, (size, size))
        dial = self.roses.get(("dial", radius, moment), build)
        screen.blit(dial, dial.get_rect(center=centre))

    def draw_compass(self, screen, centre, radius, bearing=None, bearing_colour=None):
        """A compass rose, with an optional needle pointing along a bearing in degrees."""
        rose = self.roses.get(radius, lambda: self.build_rose(radius))
        screen.blit(rose, rose.get_rect(center=centre))
        if bearing is None:
            return
        angle = math.radians(bearing)
        ahead = pygame.Vector2(math.cos(angle), math.sin(angle))
        across = pygame.Vector2(-ahead.y, ahead.x)
        middle = pygame.Vector2(centre)
        tip, tail = middle + ahead * radius * 0.84, middle - ahead * radius * 0.52
        colour = bearing_colour or self.BLOOD
        pygame.draw.polygon(screen, colour, [tip, middle + across * radius * 0.13, tail, middle - across * radius * 0.13])
        pygame.draw.aalines(screen, self.INK, True, [tip, middle + across * radius * 0.13, tail, middle - across * radius * 0.13])
        pygame.draw.circle(screen, self.GOLD, centre, max(2, radius // 9))

    def drop_shadow(self, size, margin, radius=9):
        shadow = pygame.Surface((size[0] + margin * 2, size[1] + margin * 2), pygame.SRCALPHA)
        shadow.fill((0, 0, 0, 0))
        pygame.draw.rect(shadow, (0, 0, 0, 150), (margin + 2, margin + 4, *size), border_radius=radius)
        return pygame.transform.box_blur(shadow, 5)

    def textured_plate(self, size, texture, radius, offset=(0, 0)):
        plate = pygame.Surface(size, pygame.SRCALPHA)
        tile_across(plate, self.textures.image(texture), *offset)
        mask = pygame.Surface(size, pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), mask.get_rect(), border_radius=radius)
        plate.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        return plate

    @staticmethod
    def darken_edges(plate, reach, strength, colour, radius):
        for step in range(reach):
            fade = pygame.Surface(plate.get_size(), pygame.SRCALPHA)
            alpha = round(strength * (1 - step / reach) ** 2)
            pygame.draw.rect(fade, (*colour, alpha), fade.get_rect().inflate(-step * 2, -step * 2), 1, border_radius=max(1, radius - step))
            plate.blit(fade, (0, 0))

    def build_parchment(self, size, margin, border):
        panel = self.drop_shadow(size, margin, 6)
        plate = self.textured_plate(size, "parchment", 6)
        self.darken_edges(plate, 26, 92, (104, 62, 24), 6)
        if border:
            frame = plate.get_rect().inflate(-20, -20)
            pygame.draw.rect(plate, self.INK_FADED, frame, 1)
            pygame.draw.rect(plate, self.INK_FADED, frame.inflate(-7, -7), 2)
            for x, turn_x in ((frame.left, 1), (frame.right - 1, -1)):
                for y, turn_y in ((frame.top, 1), (frame.bottom - 1, -1)):
                    self.draw_corner(plate, x, y, turn_x, turn_y)
        panel.blit(plate, (margin, margin))
        return panel

    def draw_corner(self, plate, x, y, turn_x, turn_y):
        patch = pygame.Rect(0, 0, 15, 15)
        patch.center = (x + turn_x * 5, y + turn_y * 5)
        pygame.draw.rect(plate, self.PARCHMENT, patch)
        centre = patch.center
        pygame.draw.circle(plate, self.INK_FADED, centre, 6, 1)
        pygame.draw.line(plate, self.INK_FADED, (centre[0] - 6, centre[1]), (centre[0] + 6, centre[1]))
        pygame.draw.line(plate, self.INK_FADED, (centre[0], centre[1] - 6), (centre[0], centre[1] + 6))

    def build_wood(self, size, margin, trim):
        panel = self.drop_shadow(size, margin)
        plate = self.textured_plate(size, "wood", 8)
        plate.fill((206, 190, 178, 255), special_flags=pygame.BLEND_RGBA_MULT)
        self.darken_edges(plate, 14, 170, (12, 7, 4), 8)
        if trim:
            frame = plate.get_rect().inflate(-8, -8)
            pygame.draw.rect(plate, self.BRASS_DARK, frame, 3, border_radius=6)
            pygame.draw.rect(plate, self.BRASS, frame, 1, border_radius=6)
            for x in (frame.left + 5, frame.right - 6):
                for y in (frame.top + 5, frame.bottom - 6):
                    pygame.draw.circle(plate, (40, 26, 14), (x + 1, y + 1), 5)
                    pygame.draw.circle(plate, self.BRASS, (x, y), 4)
                    pygame.draw.circle(plate, (244, 214, 146), (x - 1, y - 1), 1)
        panel.blit(plate, (margin, margin))
        return panel

    def build_button(self, size, selected, enabled, closing=False):
        plate = self.textured_plate(size, "wood", 6, SEAMLESS_TIMBER)
        if closing:
            plate.fill((170, 84, 66, 255), special_flags=pygame.BLEND_RGBA_MULT)
            plate.fill((96, 18, 10, 0), special_flags=pygame.BLEND_RGBA_ADD)
        elif selected:
            plate.fill((214, 170, 96, 255), special_flags=pygame.BLEND_RGBA_MULT)
            plate.fill((132, 98, 46, 0), special_flags=pygame.BLEND_RGBA_ADD)
        elif enabled:
            plate.fill((150, 126, 112, 255), special_flags=pygame.BLEND_RGBA_MULT)
        else:
            plate.fill((104, 98, 92, 210), special_flags=pygame.BLEND_RGBA_MULT)
        body = plate.get_rect()
        pygame.draw.rect(plate, self.CREAM if selected or closing else self.BRASS if enabled else (104, 88, 66), body, 1, border_radius=6)
        pygame.draw.rect(plate, (30, 18, 10), body.inflate(-2, -2), 1, border_radius=5)
        return plate

    def build_rose(self, radius):
        scale = 4
        size = radius * 2 + 4
        big = pygame.Surface((size * scale, size * scale), pygame.SRCALPHA)
        middle = pygame.Vector2(size * scale / 2, size * scale / 2)
        reach = radius * scale
        pygame.draw.circle(big, self.BRASS_DARK, middle, reach)
        pygame.draw.circle(big, self.BRASS, middle, reach * 0.96)
        pygame.draw.circle(big, self.PARCHMENT, middle, reach * 0.85)
        for tick in range(32):
            angle = tick * math.tau / 32
            ray = pygame.Vector2(math.cos(angle), math.sin(angle))
            inner = 0.70 if tick % 4 == 0 else 0.77
            pygame.draw.line(big, self.INK, middle + ray * reach * inner, middle + ray * reach * 0.84, scale)
        for order, length, breadth in ((1, 0.46, 0.10), (0, 0.72, 0.14)):
            for point in range(4):
                angle = point * math.tau / 4 + order * math.tau / 8
                ray = pygame.Vector2(math.cos(angle), math.sin(angle))
                shoulder = angle + math.tau / 8
                left = middle + pygame.Vector2(math.cos(shoulder), math.sin(shoulder)) * reach * breadth
                right = middle + pygame.Vector2(math.cos(angle - math.tau / 8), math.sin(angle - math.tau / 8)) * reach * breadth
                tip = middle + ray * reach * length
                pygame.draw.polygon(big, self.INK, [middle, left, tip])
                pygame.draw.polygon(big, self.CREAM, [middle, right, tip])
                pygame.draw.lines(big, self.INK, True, [middle, left, tip, right], max(1, scale // 2))
        return pygame.transform.smoothscale(big, (size, size))
