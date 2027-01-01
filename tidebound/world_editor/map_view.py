"""The chart on the screen. It draws the places and passes the mouse on to whichever tool is in hand."""
import math
import tkinter as tk

from ..geometry import point_in_polygon
from . import outlines, theme
from .forms import hex_colour

NEAREST, FURTHEST = 3.0, 0.008
GRID_STEPS = (100, 300, 1500, 3000, 6000, 15000)
UNITS_PER_LEAGUE = 300.0
GRAB = 9
LAYERS = (("names", "Names"), ("grid", "Grid"), ("reef", "Reefs"), ("wreck", "Wrecks"), ("treasure", "Treasure isles"), ("region", "Regions"))


class MapView(tk.Canvas):
    def __init__(self, parent, desk):
        super().__init__(parent, background=theme.DEEP, highlightthickness=0, borderwidth=0, width=640, height=480)
        self.desk, self.tool = desk, None
        self.scale, self.left, self.top = 0.05, 0.0, 0.0
        self.shown = {name: tk.BooleanVar(self, True) for name, _ in LAYERS}
        self.fitted = False
        self.widths = {}
        self.panning = None
        self.bind("<Configure>", lambda _: self.resized())
        self.bind("<ButtonPress-1>", self.press)
        self.bind("<B1-Motion>", self.drag)
        self.bind("<ButtonRelease-1>", self.release)
        self.bind("<Double-Button-1>", self.double_click)
        self.bind("<Motion>", self.motion)
        self.bind("<Leave>", lambda _: self.desk.show_position(None))
        if not theme.IS_MAC:
            self.bind("<ButtonPress-2>", self.start_panning)
            self.bind("<B2-Motion>", self.pan)
        self.bind("<<ContextMenu>>", self.context_menu)
        theme.on_wheel(self, self.wheel)

    @property
    def chart(self):
        return self.desk.chart

    @property
    def selected(self):
        return self.desk.selected

    # Where things are.

    def to_screen(self, x, y):
        return (x - self.left) * self.scale, (y - self.top) * self.scale

    def to_chart(self, px, py):
        return self.left + px / self.scale, self.top + py / self.scale

    def on_screen(self, outline):
        return [value for point in outline for value in self.to_screen(*point)]

    def resized(self):
        if self.chart is None:
            return
        if not self.fitted and self.winfo_width() > 100:
            self.fit()
        else:
            self.redraw()

    def fit(self):
        self.look_at(0.0, 0.0, *self.chart.size)
        self.fitted = self.winfo_width() > 100

    def look_at(self, left, top, right, bottom, margin=0.04):
        width, height = max(50, self.winfo_width()), max(50, self.winfo_height())
        self.scale = max(FURTHEST, min(NEAREST, min(width / max(1.0, right - left), height / max(1.0, bottom - top)) * (1.0 - margin)))
        self.left = (left + right) / 2 - width / 2 / self.scale
        self.top = (top + bottom) / 2 - height / 2 / self.scale
        self.redraw()

    def centre_on(self, place, closer=True):
        left, top, right, bottom = outlines.bounds(place.outline) if place.outline else (place.x - 700, place.y - 700, place.x + 700, place.y + 700)
        if closer:
            self.look_at(left, top, right, bottom, margin=0.45)
        else:
            self.left, self.top = place.x - self.winfo_width() / 2 / self.scale, place.y - self.winfo_height() / 2 / self.scale
            self.redraw()

    def can_see(self, place):
        px, py = self.to_screen(place.x, place.y)
        return 30 < px < self.winfo_width() - 30 and 30 < py < self.winfo_height() - 30

    def zoom(self, factor, px=None, py=None):
        px, py = self.winfo_width() / 2 if px is None else px, self.winfo_height() / 2 if py is None else py
        x, y = self.to_chart(px, py)
        self.scale = max(FURTHEST, min(NEAREST, self.scale * factor))
        self.left, self.top = x - px / self.scale, y - py / self.scale
        self.redraw()

    def wheel(self, event):
        self.zoom(1.18 ** theme.wheel_steps(event), event.x, event.y)
        return "break"

    def place_at(self, px, py):
        """What the mouse is on. Small things come before the land that they stand on."""
        x, y = self.to_chart(px, py)
        small = [place for place in self.chart.of_kind("harbour", "wreck") if self.is_shown(place)]
        near = min(small, key=lambda place: math.dist(self.to_screen(place.x, place.y), (px, py)), default=None)
        if near is not None and math.dist(self.to_screen(near.x, near.y), (px, py)) <= GRAB + 2:
            return near
        shapes = [place for place in self.chart.places if place.outline and self.is_shown(place) and point_in_polygon((x, y), place.outline)]
        if shapes:
            return min(shapes, key=lambda place: outlines.area(place.outline))
        for place in self.chart.of_kind("region") if self.shown["region"].get() else ():
            box = self.bbox(f"region{place.key[0]}")
            if box and box[0] <= px <= box[2] and box[1] <= py <= box[3]:
                return place
        return None

    def is_shown(self, place):
        return place.kind not in self.shown or self.shown[place.kind].get()

    # The mouse.

    def press(self, event):
        self.focus_set()
        self.desk.finish_editing()
        if not self.tool.press(event):
            self.start_panning(event)

    def drag(self, event):
        if self.panning:
            self.pan(event)
        else:
            self.tool.drag(event)
        self.desk.show_position(self.to_chart(event.x, event.y))

    def release(self, event):
        if self.panning:
            moved, self.panning = self.panning[2], None
            if not moved:
                self.tool.click_on_nothing(event)
            return
        self.tool.release(event)

    def motion(self, event):
        self.desk.show_position(self.to_chart(event.x, event.y))
        self.tool.motion(event)

    def double_click(self, event):
        place = self.place_at(event.x, event.y)
        if place is not None and self.tool.name == "select":
            self.desk.select(place.id)
            self.desk.rename_on_the_chart(place, event.x, event.y)

    def context_menu(self, event):
        self.desk.finish_editing()
        if not self.tool.right_click(event):
            self.desk.show_menu_for(self.place_at(event.x, event.y), event, self.to_chart(event.x, event.y))

    def start_panning(self, event):
        self.panning = [(event.x, event.y), (self.left, self.top), False]

    def pan(self, event):
        (px, py), (left, top), _ = self.panning
        if math.dist((px, py), (event.x, event.y)) < 3 and not self.panning[2]:
            return
        self.panning[2] = True
        self.left, self.top = left - (event.x - px) / self.scale, top - (event.y - py) / self.scale
        self.redraw()

    # Drawing.

    def redraw(self):
        self.delete("all")
        self.taken = []
        self.draw_sea()
        places = [place for place in self.chart.places if self.is_shown(place)]
        for kind in ("reef", "island", "treasure"):
            for place in places:
                if place.kind == kind:
                    self.draw_shape(place)
        self.draw_regions()
        for place in places:
            if place.kind in {"harbour", "wreck"}:
                self.draw_mark(place)
        if self.selected is not None:
            self.draw_selection(self.selected)
        if self.shown["names"].get():
            self.draw_names(places)
        self.draw_scale()
        self.tool.draw()

    def draw_sea(self):
        width, height = self.chart.size
        left, top = self.to_screen(0, 0)
        right, bottom = self.to_screen(width, height)
        if self.shown["grid"].get():
            step = next((step for step in GRID_STEPS if step * self.scale >= 70), GRID_STEPS[-1])
            for column in range(0, int(width) + 1, step):
                px = self.to_screen(column, 0)[0]
                self.create_line(px, max(0, top), px, min(self.winfo_height(), bottom), fill="#c3d8e2")
            for row in range(0, int(height) + 1, step):
                py = self.to_screen(0, row)[1]
                self.create_line(max(0, left), py, min(self.winfo_width(), right), py, fill="#c3d8e2")
        for box in ((-10, -10, self.winfo_width() + 10, top), (-10, bottom, self.winfo_width() + 10, self.winfo_height() + 10), (-10, top, left, bottom), (right, top, self.winfo_width() + 10, bottom)):
            if box[2] > box[0] and box[3] > box[1]:
                self.create_rectangle(*box, fill=theme.RULE, outline="")
        self.create_rectangle(left, top, right, bottom, outline=theme.INK)

    def draw_shape(self, place):
        points = self.on_screen(place.outline)
        xs, ys = points[::2], points[1::2]
        if max(xs) < 0 or min(xs) > self.winfo_width() or max(ys) < 0 or min(ys) > self.winfo_height():
            return
        if place.kind == "reef":
            self.create_polygon(points, fill=theme.SHALLOW, outline="#5f93ab", dash=(2, 3))
            return
        hidden = self.desk.look(("ISLAND_PROPERTIES", place.name, "hidden"), place.kind == "treasure")
        if self.scale > 0.03:
            self.create_polygon(points, fill="", outline=theme.SHALLOW, width=max(3, 46 * self.scale), joinstyle="round")
        absent = not self.desk.look(("ISLAND_PROPERTIES", place.name, "discoverable"), True)
        fill = theme.ABSENT if absent else theme.ISLE if place.kind == "treasure" else theme.LAND
        self.create_polygon(points, fill=fill, outline=theme.LAND_EDGE, **({"dash": (4, 3)} if hidden or absent else {}))
        if place.kind == "treasure":
            px, py = self.to_screen(*self.chart.objects["STARTING_TREASURE_DATA"][place.key[0]][3:5])
            for dx in (-4, 4):
                self.create_line(px - dx, py - 4, px + dx, py + 4, fill=theme.MAGENTA, width=2)

    def draw_mark(self, place):
        px, py = self.to_screen(place.x, place.y)
        if not (-20 < px < self.winfo_width() + 20 and -20 < py < self.winfo_height() + 20):
            return
        if place.kind == "wreck":
            self.create_line(px - 6, py, px + 6, py, fill=theme.INK, width=2)
            for dx in (-3, 0, 3):
                self.create_line(px + dx, py - 4, px + dx, py + 4, fill=theme.INK)
            return
        colour = hex_colour(self.chart.objects["FACTION_COLOURS"].get(place.record.faction, [120, 120, 120]))
        self.create_line(*self.to_screen(*place.record.shore), px, py, fill=theme.INK, width=max(1, 16 * self.scale))
        self.create_oval(px - 5, py - 5, px + 5, py + 5, fill=colour, outline=theme.SHEET, width=1.5)
        if place.name == self.chart.objects["STARTING_PORT_NAME"]:
            self.create_oval(px - 9, py - 9, px + 9, py + 9, outline=theme.MAGENTA, width=2)

    def draw_selection(self, place):
        if place.outline:
            self.create_polygon(self.on_screen(place.outline), fill="", outline=theme.MAGENTA, width=2)
        elif place.kind in {"harbour", "wreck"}:
            px, py = self.to_screen(place.x, place.y)
            self.create_oval(px - 12, py - 12, px + 12, py + 12, outline=theme.MAGENTA, width=2)

    def width_of(self, text, style):
        if (text, style) not in self.widths:
            self.widths[text, style] = theme.FONTS[style].measure(text)
        return self.widths[text, style]

    def draw_names(self, places):
        """Names go where there is room for them. The one that is selected comes first, and then the harbours."""
        names = []
        for place in places:
            px, py = self.to_screen(place.x, place.y)
            if place.kind == "region" or not (-100 < px < self.winfo_width() + 100 and -50 < py < self.winfo_height() + 50):
                continue
            size = (outlines.bounds(place.outline)[2] - outlines.bounds(place.outline)[0]) * self.scale if place.outline else 0
            chosen = self.selected is not None and place.id == self.selected.id
            if place.kind == "harbour":
                names.append((0 if chosen else 2, place, px + 11, py, "w"))
            elif place.kind == "wreck" and (self.scale > 0.05 or chosen):
                names.append((0 if chosen else 4, place, px + 11, py, "w"))
            elif place.outline and (size > 26 or chosen) and not (place.kind == "island" and place.name in {harbour.name for harbour in self.chart.harbours_on(place)}):
                names.append((0 if chosen else 3, place, px, py, "center"))
        for rank, place, px, py, anchor in sorted(names, key=lambda entry: entry[0]):
            style = "ChartBold" if place.kind == "harbour" else "Chart"
            width = self.width_of(place.name, style)
            if anchor == "w" and px + width > self.winfo_width() > px:
                px, anchor = px - 22, "e"
            left = px - {"w": 0.0, "center": 0.5, "e": 1.0}[anchor] * width
            box = left, py - 7, left + width, py + 7
            if rank and any(box[0] < other[2] and box[2] > other[0] and box[1] < other[3] and box[3] > other[1] for other in self.taken):
                continue
            self.taken.append(box)
            colour = theme.MAGENTA if rank == 0 else "#3d6f87" if place.kind == "reef" else theme.INK
            self.create_text(px, py, text=place.name, anchor=anchor, font=style, fill=colour)

    def draw_regions(self):
        if not self.shown["region"].get():
            return
        for place in self.chart.of_kind("region"):
            chosen = self.selected is not None and place.id == self.selected.id
            self.create_text(*self.to_screen(place.x, place.y), text=" ".join(str(place.record.get("label", place.name))), font="Sea", fill=theme.MAGENTA if chosen else "#8db3c6",
                             tags=f"region{place.key[0]}")

    def draw_scale(self):
        leagues = next((number for number in (1, 2, 5, 10, 20, 50, 100) if number * UNITS_PER_LEAGUE * self.scale >= 60), 100)
        length, x, y = leagues * UNITS_PER_LEAGUE * self.scale, 16, self.winfo_height() - 16
        self.create_line(x, y - 5, x, y, x + length, y, x + length, y - 5, fill=theme.INK)
        self.create_text(x + length / 2, y - 9, text=f"{leagues} league{'s' if leagues > 1 else ''}", font="Small", fill=theme.INK)
