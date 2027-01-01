"""What the mouse does on the chart. Each tool draws what would happen as the mouse moves, and only does it when it is let go."""
import math

from . import outlines, theme
from .map_view import GRAB

SOFT_REACH = 5
SIDES = {"nw": (0, 0), "n": (0.5, 0), "ne": (1, 0), "e": (1, 0.5), "se": (1, 1), "s": (0.5, 1), "sw": (0, 1), "w": (0, 0.5)}


class Tool:
    name, title, key, cursor, hint = "", "", "", "arrow", ""

    def __init__(self, desk, map_view):
        self.desk, self.map = desk, map_view

    def press(self, event):
        """Returns whether the tool wants the mouse. If not, it drags the chart."""
        return False

    def drag(self, event):
        pass

    def release(self, event):
        pass

    def motion(self, event):
        pass

    def right_click(self, event):
        return False

    def click_on_nothing(self, event):
        pass

    def draw(self):
        """Anything that the tool keeps on the chart while it is in hand."""

    def put_down(self):
        self.map.delete("preview")

    def preview(self, points, closed=True, good=True):
        self.map.delete("preview")
        flat = self.map.on_screen(points)
        if len(points) > 1:
            shape = self.map.create_polygon if closed and len(points) > 2 else self.map.create_line
            options = {"fill": "", "outline": theme.MAGENTA if good else "#c22"} if closed and len(points) > 2 else {"fill": theme.MAGENTA}
            shape(flat, width=2, tags="preview", dash=(5, 3), **options)


class SelectTool(Tool):
    name, title, key = "select", "Select", "v"
    hint = "Click to choose something and drag to move it. Drag a corner to change its size, or the round handle to turn it. Drag the sea to move the chart."

    def __init__(self, desk, map_view):
        super().__init__(desk, map_view)
        self.start = self.handle = self.result = None

    def box(self):
        place = self.map.selected
        if place is None or not place.outline:
            return None
        left, top, right, bottom = outlines.bounds(place.outline)
        (left, top), (right, bottom) = self.map.to_screen(left, top), self.map.to_screen(right, bottom)
        return left - 8, top - 8, right + 8, bottom + 8

    def handles(self):
        box = self.box()
        if box is None:
            return {}
        left, top, right, bottom = box
        places = {name: (left + (right - left) * across, top + (bottom - top) * down) for name, (across, down) in SIDES.items()}
        return {**places, "turn": ((left + right) / 2, top - 24)}

    def draw(self):
        box = self.box()
        if box is None:
            return
        handles = self.handles()
        self.map.create_rectangle(*box, outline=theme.MAGENTA, dash=(2, 3))
        self.map.create_line(*handles["n"], *handles["turn"], fill=theme.MAGENTA)
        for name, (px, py) in handles.items():
            shape = self.map.create_oval if name == "turn" else self.map.create_rectangle
            shape(px - 4, py - 4, px + 4, py + 4, fill=theme.SHEET, outline=theme.MAGENTA, width=1.5)

    def press(self, event):
        self.start, self.result = (event.x, event.y), None
        self.handle = next((name for name, place in self.handles().items() if math.dist(place, self.start) <= GRAB), None)
        if self.handle:
            return True
        place = self.map.place_at(event.x, event.y)
        if place is not None and (self.map.selected is None or place.id != self.map.selected.id):
            self.desk.select(place.id)
        return place is not None

    def click_on_nothing(self, event):
        self.desk.select(None)

    def drag(self, event):
        if math.dist(self.start, (event.x, event.y)) < 4 and self.result is None:
            return
        place = self.map.selected
        x, y = self.map.to_chart(event.x, event.y)
        start_x, start_y = self.map.to_chart(*self.start)
        dx, dy = x - start_x, y - start_y
        if self.handle:
            outline = self.reshaped(place.outline, x, y)
            self.result = self.map.chart.reshape, place, outline
            self.preview(outline)
        elif place.kind == "harbour":
            self.result = self.map.chart.move, place, dx, dy
            self.map.delete("preview")
            show_berth(self.map, x, y)
        else:
            self.result = self.map.chart.move, place, dx, dy
            if place.outline:
                self.preview(outlines.moved(place.outline, dx, dy))
            else:
                self.map.delete("preview")
                self.map.create_oval(event.x - 10, event.y - 10, event.x + 10, event.y + 10, outline=theme.MAGENTA, width=2, tags="preview")

    def reshaped(self, outline, x, y):
        left, top, right, bottom = outlines.bounds(outline)
        centre = (left + right) / 2, (top + bottom) / 2
        if self.handle == "turn":
            return outlines.rotated(outline, math.degrees(math.atan2(y - centre[1], x - centre[0])) + 90.0, centre)
        across, down = SIDES[self.handle]
        fixed = right if across == 0 else left, bottom if down == 0 else top
        wide = max(0.05, abs(x - fixed[0]) / max(1.0, right - left)) if across != 0.5 else None
        tall = max(0.05, abs(y - fixed[1]) / max(1.0, bottom - top)) if down != 0.5 else None
        if wide and tall:
            wide = tall = max(wide, tall)
        return outlines.stretched(outline, wide or 1.0, tall or 1.0, fixed)

    def release(self, event):
        self.map.delete("preview")
        if self.result is not None:
            action, *arguments = self.result
            self.result = None
            self.desk.change(action, *arguments)


def show_berth(map_view, x, y):
    found = map_view.chart.nearest_shore(x, y)
    if found is None:
        return
    island, shore = found
    angle = math.radians(outlines.seaward(island.outline, *shore))
    berth = shore[0] + math.cos(angle) * 190.0, shore[1] + math.sin(angle) * 190.0
    (sx, sy), (bx, by) = map_view.to_screen(*shore), map_view.to_screen(*berth)
    map_view.create_line(sx, sy, bx, by, fill=theme.MAGENTA, width=3, tags="preview")
    map_view.create_oval(bx - 6, by - 6, bx + 6, by + 6, fill=theme.SHEET, outline=theme.MAGENTA, width=2, tags="preview")


class CoastTool(Tool):
    name, title, key = "coast", "Coast", "c"
    hint = "Drag a point to move the coast. Drag the coast between two points to add one. Hold Shift to pull its neighbours along. Right-click or Delete takes a point away."

    def __init__(self, desk, map_view):
        super().__init__(desk, map_view)
        self.outline = self.grabbed = self.picked = None

    def place(self):
        place = self.map.selected
        return place if place is not None and place.outline else None

    def draw(self):
        place = self.place()
        if place is None:
            return
        points = [self.map.to_screen(*point) for point in place.outline]
        for index, (px, py) in enumerate(points):
            nx, ny = points[(index + 1) % len(points)]
            if math.dist((px, py), (nx, ny)) > 26:
                mx, my = (px + nx) / 2, (py + ny) / 2
                self.map.create_oval(mx - 3, my - 3, mx + 3, my + 3, fill=theme.MAGENTA_PALE, outline=theme.MAGENTA)
        for index, (px, py) in enumerate(points):
            self.map.create_rectangle(px - 4, py - 4, px + 4, py + 4, fill=theme.MAGENTA if index == self.picked else theme.SHEET, outline=theme.MAGENTA, width=1.5)

    def point_at(self, event):
        place = self.place()
        if place is None:
            return None
        near = min(range(len(place.outline)), key=lambda index: math.dist(self.map.to_screen(*place.outline[index]), (event.x, event.y)))
        return near if math.dist(self.map.to_screen(*place.outline[near]), (event.x, event.y)) <= GRAB else None

    def press(self, event):
        place, self.grabbed = self.place(), None
        if place is not None:
            index = self.point_at(event)
            outline = [tuple(point) for point in place.outline]
            if index is None:
                side, point, off = outlines.side_nearest(outline, *self.map.to_chart(event.x, event.y))
                if off * self.map.scale <= GRAB and len(outline) < outlines.MOST_POINTS:
                    index = side + 1
                    outline.insert(index, point)
            if index is not None:
                self.outline, self.grabbed, self.picked, self.result = outline, index, index, None
                return True
        other = self.map.place_at(event.x, event.y)
        if other is not None and other.outline and (place is None or other.id != place.id):
            self.picked = None
            self.desk.select(other.id)
            return True
        return False

    def drag(self, event):
        if self.grabbed is None:
            return
        x, y = self.map.to_chart(event.x, event.y)
        px, py = self.outline[self.grabbed]
        self.result = outlines.pulled(self.outline, self.grabbed, x - px, y - py, min(SOFT_REACH, len(self.outline) // 3) if event.state & 0x0001 else 0)
        self.preview(self.result, good=outlines.is_simple(self.result))

    def release(self, event):
        self.map.delete("preview")
        if self.grabbed is not None and self.result is not None:
            result, self.result = self.result, None
            self.desk.change(self.map.chart.reshape, self.map.selected, result)
        elif self.grabbed is not None:
            self.map.redraw()
        self.grabbed = None

    def right_click(self, event):
        index = self.point_at(event)
        if index is None:
            return False
        self.remove_point(index)
        return True

    def remove_point(self, index=None):
        place, index = self.place(), self.picked if index is None else index
        if place is None or index is None or index >= len(place.outline):
            return False
        self.picked = None
        self.desk.change(self.map.chart.reshape, place, [point for position, point in enumerate(place.outline) if position != index])
        return True

    def put_down(self):
        super().put_down()
        self.picked = None


class DrawTool(Tool):
    name, title, key, cursor = "draw", "Draw", "d", "pencil"
    hint = "Draw a loop in open water to make an island. To redraw a stretch of coast, begin on the coast of an island and finish on it again."

    def press(self, event):
        x, y = self.map.to_chart(event.x, event.y)
        self.path, self.coast = [(x, y)], None
        shapes = [place for place in self.map.chart.places if place.outline and self.map.is_shown(place)]
        chosen = self.map.selected
        near = [place for place in shapes if self.is_on_coast(place, x, y)]
        if near:
            self.coast = next((place for place in near if chosen is not None and place.id == chosen.id), near[0])
            self.desk.select(self.coast.id)
        return True

    def is_on_coast(self, place, x, y):
        left, top, right, bottom = outlines.bounds(place.outline)
        reach = 14 / self.map.scale
        return left - reach < x < right + reach and top - reach < y < bottom + reach and outlines.side_nearest(place.outline, x, y)[2] <= reach

    def drag(self, event):
        x, y = self.map.to_chart(event.x, event.y)
        if math.dist(self.path[-1], (x, y)) * self.map.scale >= 3:
            self.path.append((x, y))
            self.preview(self.path, closed=False)

    def release(self, event):
        self.map.delete("preview")
        if len(self.path) < 4:
            return
        if self.coast is not None:
            if not self.is_on_coast(self.coast, *self.path[-1]):
                self.desk.say("Finish on the same coast that you began on.", bad=True)
                return
            outline = outlines.redrawn(self.coast.outline, self.path)
            if outline is None:
                self.desk.say("The coast would cross itself there.", bad=True)
                return
            self.desk.change(self.map.chart.reshape, self.coast, outline)
            return
        outline = outlines.drawn_by_hand(self.path)
        if outline is None:
            self.desk.say("That didn't make an island. Draw a loop that doesn't cross itself.", bad=True)
            return
        self.desk.change(self.map.chart.add_island, outline, naming=True)


class PlaceTool(Tool):
    """Puts one thing down where the chart is clicked, and then goes back to selecting."""

    cursor = "crosshair"

    def __init__(self, desk, map_view, name, title, key, hint):
        super().__init__(desk, map_view)
        self.name, self.title, self.key, self.hint = name, title, key, hint

    def press(self, event):
        return True

    def motion(self, event):
        self.map.delete("preview")
        x, y = self.map.to_chart(event.x, event.y)
        if self.name == "harbour":
            show_berth(self.map, x, y)
        else:
            self.map.create_oval(event.x - 9, event.y - 9, event.x + 9, event.y + 9, outline=theme.MAGENTA, width=2, dash=(3, 2), tags="preview")

    drag = motion

    def release(self, event):
        chart = self.map.chart
        x, y = self.map.to_chart(event.x, event.y)
        add = {"harbour": chart.add_harbour, "reef": chart.add_reef, "wreck": chart.add_wreck, "treasure": chart.add_treasure, "region": chart.add_region, "island": chart.add_island_at}[self.name]
        self.desk.use_tool("select")
        self.desk.change(add, x, y, naming=True)


def all_tools(desk, map_view):
    things = (
        ("island", "Island", "i", "Click where the island should be. To give it a shape of your own, use Draw instead."),
        ("harbour", "Harbour", "h", "Click near a coast. The harbour goes on the nearest shore and faces out to sea."),
        ("reef", "Reef", "r", "Click where the reef should be."),
        ("wreck", "Wreck", "w", "Click where the wreck should lie."),
        ("treasure", "Treasure", "t", "Click where the treasure isle should be. It has a chart of its own, a riddle and a prize."),
        ("region", "Region", "g", "Click where the name of the region should be written."),
    )
    return [SelectTool(desk, map_view), CoastTool(desk, map_view), DrawTool(desk, map_view), *(PlaceTool(desk, map_view, *thing) for thing in things)]
