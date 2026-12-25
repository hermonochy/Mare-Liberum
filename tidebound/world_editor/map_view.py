from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk

from .spatial import build_features, ensure_map_bounds, map_bounds, move_feature


PARCHMENT = "#e8d5a8"
PARCHMENT_LIGHT = "#f3e7c9"
INK = "#36291d"
INK_SOFT = "#765c3c"
SEA = "#315f6a"
SEA_DARK = "#244c57"
LAND = "#c4ae7d"
LAND_EDGE = "#59432d"
GOLD = "#ba8b42"


class MapView(ttk.Frame):
    def __init__(self, parent, document_getter, on_select, on_status, on_change=None, on_place=None, on_move=None):
        super().__init__(parent)
        self.document_getter = document_getter
        self.on_select = on_select
        self.on_status = on_status
        self.on_change = on_change or (lambda: None)
        self.on_place = on_place or (lambda _kind, _position: None)
        self.on_move = on_move or (lambda _feature, _position: None)
        self.placement_mode = None
        self.pointer_screen = None
        self.canvas = tk.Canvas(self, background=SEA, highlightthickness=0, cursor="arrow")
        self.canvas.pack(fill="both", expand=True)
        self.scale = 1.0
        self.offset_x = 0.0
        self.offset_y = 0.0
        self.features = []
        self.selected_id = None
        self.layers = {"land": True, "ports": True, "shoals": True, "treasure": True,
                       "wrecks": True, "regions": True, "starting": True}
        self.drag_feature = None
        self.drag_target = None
        self.last_screen = None
        self.drag_mode = None
        self.vertex_points = []
        self.selected_vertex_index = None
        self.last_click_world = None
        self._space_down = False
        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<ButtonPress-1>", self._left_down)
        self.canvas.bind("<B1-Motion>", self._left_drag)
        self.canvas.bind("<ButtonRelease-1>", self._left_up)
        self.canvas.bind("<ButtonPress-2>", self._pan_down)
        self.canvas.bind("<B2-Motion>", self._pan_drag)
        self.canvas.bind("<ButtonRelease-2>", self._pan_up)
        self.canvas.bind("<MouseWheel>", self._wheel)
        self.canvas.bind("<Button-4>", lambda event: self._zoom_at(event.x, event.y, 1.15))
        self.canvas.bind("<Button-5>", lambda event: self._zoom_at(event.x, event.y, 1 / 1.15))
        self.canvas.bind("<Button-3>", self._right_click)
        self.canvas.bind("<Motion>", self._motion)
        self.canvas.bind("<Leave>", self._leave)
        self.canvas.bind("<Escape>", self._escape)
        self.bind_all("<KeyPress-space>", self._space_press, add="+")
        self.bind_all("<KeyRelease-space>", self._space_release, add="+")

    def refresh(self, fit=False):
        document = self.document_getter()
        if not document:
            return
        self.features = build_features(document.objects)
        if fit or self.scale <= 0:
            self.after_idle(self.fit_world)
        self.draw()

    def fit_world(self):
        document = self.document_getter()
        if not document:
            return
        width, height = map_bounds(document.objects)
        canvas_width = max(100, self.canvas.winfo_width())
        canvas_height = max(100, self.canvas.winfo_height())
        self.scale = min((canvas_width - 90) / width, (canvas_height - 90) / height)
        self.scale = max(0.006, min(3.0, self.scale))
        self.offset_x = (canvas_width - width * self.scale) * 0.5
        self.offset_y = (canvas_height - height * self.scale) * 0.5
        self.draw()

    def begin_placement(self, entity_type):
        self.placement_mode = {"type": "add", "entity_type": str(entity_type)}
        self.canvas.configure(cursor="crosshair")
        self.on_status(f"Click the chart to place a new {entity_type.replace('_', ' ')}. Press Escape to cancel.")
        self.draw()

    def begin_reposition(self, feature):
        if not feature or not feature.get("move") or not feature.get("position"):
            return False
        self.placement_mode = {"type": "move", "feature_path": feature.get("path"),
                               "feature_kind": feature.get("kind"), "feature_id": feature.get("id")}
        self.canvas.configure(cursor="crosshair")
        self.on_status(f"Click the new location for {feature['label']}. Press Escape to cancel.")
        self.draw()
        return True

    def cancel_placement(self, announce=True):
        if self.placement_mode is None:
            return
        self.placement_mode = None
        self.canvas.configure(cursor="arrow")
        if announce:
            self.on_status("Map placement cancelled.")
        self.draw()

    def _escape(self, _event):
        if self.placement_mode is not None:
            self.cancel_placement()
            return "break"

    def _motion(self, event):
        self.pointer_screen = (event.x, event.y)
        if self.placement_mode is not None:
            self.draw()

    def _leave(self, _event):
        self.pointer_screen = None
        if self.placement_mode is not None:
            self.draw()

    def world_to_screen(self, x, y):
        return self.offset_x + float(x) * self.scale, self.offset_y + float(y) * self.scale

    def screen_to_world(self, x, y):
        return (float(x) - self.offset_x) / self.scale, (float(y) - self.offset_y) / self.scale

    def _on_resize(self, _event):
        if not self.features:
            self.fit_world()
        else:
            self.draw()

    def _grid_step(self):
        raw = 100.0 / max(0.0001, self.scale)
        power = 10 ** math.floor(math.log10(max(1.0, raw)))
        for unit in (1, 2, 5, 10):
            step = unit * power
            if step >= raw:
                return step
        return 10 * power

    def draw(self):
        self.canvas.delete("all")
        width = max(1, self.canvas.winfo_width())
        height = max(1, self.canvas.winfo_height())
        document = self.document_getter()
        if not document:
            return
        objects = document.objects
        sea = objects.get("WORLD_SETTINGS", {}).get("SEA_COLOUR", [49, 95, 106])
        try:
            sea_color = "#%02x%02x%02x" % tuple(max(0, min(255, int(channel))) for channel in sea[:3])
        except (TypeError, ValueError):
            sea_color = SEA
        self.canvas.configure(background=sea_color)
        map_width, map_height = map_bounds(objects)
        left, top = self.world_to_screen(0, 0)
        right, bottom = self.world_to_screen(map_width, map_height)
        self.canvas.create_rectangle(left, top, right, bottom, outline="#d8c292", width=2)
        self._draw_grid(width, height)
        self.vertex_points = []
        for feature in self.features:
            if not self.layers.get(feature["layer"], True):
                continue
            self._draw_feature(feature)
        self._draw_compass()
        selected = next((feature for feature in self.features if feature["id"] == self.selected_id), None)
        if selected and selected.get("geometry") is not None and selected.get("kind") not in {"shoal", "shipwreck", "region_label", "starting_position"} and selected.get("geometry"):
            for index, point in enumerate(selected["geometry"]):
                sx, sy = self.world_to_screen(*point)
                radius = 5.5
                item = self.canvas.create_oval(sx - radius, sy - radius, sx + radius, sy + radius,
                                               fill="#f5e6be", outline="#402e20", width=1.5)
                self.vertex_points.append((item, index, sx, sy))
        if self.placement_mode is not None and self.pointer_screen is not None:
            px, py = self.pointer_screen
            self.canvas.create_oval(px - 12, py - 12, px + 12, py + 12,
                                    outline="#f4d38c", width=2, dash=(3, 2))
            self.canvas.create_line(px - 18, py, px + 18, py, fill="#f4d38c", width=1)
            self.canvas.create_line(px, py - 18, px, py + 18, fill="#f4d38c", width=1)
            wx, wy = self.screen_to_world(px, py)
            self.canvas.create_text(px + 15, py - 15, anchor="sw", fill="#fff0cf",
                                    text=f"{wx:.0f}, {wy:.0f}", font=("Consolas", 9, "bold"))

    def _draw_grid(self, width, height):
        step = self._grid_step()
        x0, y0 = self.screen_to_world(0, 0)
        x1, y1 = self.screen_to_world(width, height)
        start_x = math.floor(max(0, x0) / step) * step
        start_y = math.floor(max(0, y0) / step) * step
        color = "#ffffff"
        for x in range(int(start_x), int(min(x1, 100000)) + 1, int(step)):
            sx, _ = self.world_to_screen(x, 0)
            self.canvas.create_line(sx, 0, sx, height, fill=color, stipple="gray25", width=1)
        for y in range(int(start_y), int(min(y1, 100000)) + 1, int(step)):
            _, sy = self.world_to_screen(0, y)
            self.canvas.create_line(0, sy, width, sy, fill=color, stipple="gray25", width=1)

    def _draw_feature(self, feature):
        kind = feature["kind"]
        geometry = feature.get("geometry")
        position = feature.get("position")
        selected = feature["id"] == self.selected_id
        color = self._tk_color(feature.get("color"))
        if geometry:
            points = [self.world_to_screen(x, y) for x, y in geometry]
            flattened = [coordinate for point in points for coordinate in point]
            if kind in {"shoal"}:
                fill = "#c3b17e" if not selected else "#e1c68b"
                outline = "#e7d4a0" if selected else "#b6a27b"
                self.canvas.create_polygon(*flattened, fill=fill, outline=outline,
                                           stipple="gray50", width=2 if selected else 1,
                                           tags=(feature["id"],))
                self.canvas.create_text(*self.world_to_screen(*position), text="≈",
                                        fill="#5a513f", font=("Georgia", max(10, int(16 * self.scale))))
            elif kind in {"treasure_site"}:
                self.canvas.create_polygon(*flattened, fill="#bdad7d", outline="#695339",
                                           width=2 if selected else 1.2, stipple="gray25",
                                           tags=(feature["id"],))
            else:
                if kind == "land_polygon":
                    fill = "#c4b184" if not selected else "#e1cc9b"
                else:
                    fill = "#c8b78f" if not selected else "#e2d0a4"
                outline = GOLD if selected else LAND_EDGE
                self.canvas.create_polygon(*flattened, fill=fill, outline=outline,
                                           width=3 if selected else 1.5, smooth=True,
                                           tags=(feature["id"],))
            if kind == "scattered_cay" and self.scale > 0.025:
                center = position or self._geometry_center(geometry)
                sx, sy = self.world_to_screen(*center)
                label = feature["label"]
                self.canvas.create_text(sx, sy, text=label, fill="#5f4b32",
                                        font=("Georgia", max(7, min(13, int(10 * self.scale + 6)))),
                                        tags=(feature["id"],))
        if position:
            sx, sy = self.world_to_screen(*position)
            if kind in {"region_label"}:
                self.canvas.create_text(sx, sy, text=feature["label"].upper(), fill="#f2dfb2",
                                         font=("Georgia", max(9, min(17, int(11 + self.scale * 5))), "bold"),
                                         tags=(feature["id"],))
                return
            if kind in {"land_polygon", "island_group", "regional_island", "scattered_cay", "treasure_site", "shoal"}:
                return
            if kind == "starting_position":
                self._draw_anchor(sx, sy, "✦", "#f8dfa1", selected, feature["id"])
                if self.scale > 0.06 or selected:
                    self.canvas.create_text(sx + 9, sy - 11, text="START", fill="#f8dfa1", anchor="w",
                                            font=("Georgia", 8, "bold"))
                return
            if kind == "shipwreck":
                self._draw_anchor(sx, sy, "×", "#e8d5c1", selected, feature["id"])
            elif kind in {"faction_port", "starting_port"}:
                self._draw_diamond(sx, sy, color or "#e7c48a", selected, feature["id"])
            else:
                self._draw_anchor(sx, sy, "●", color or "#e7c48a", selected, feature["id"])
            if self.scale > 0.015:
                self.canvas.create_text(sx + 8, sy - 10, text=feature["label"], fill="#f4e7c8",
                                        anchor="w", font=("Georgia", max(8, min(13, int(8 + self.scale * 5)))),
                                        tags=(feature["id"],))

    @staticmethod
    def _tk_color(value):
        if isinstance(value, (list, tuple)) and len(value) >= 3:
            try:
                return "#%02x%02x%02x" % tuple(max(0, min(255, int(channel))) for channel in value[:3])
            except (TypeError, ValueError):
                return None
        return value

    def _draw_anchor(self, x, y, symbol, color, selected, tag):
        radius = 7 if selected else 4.5
        self.canvas.create_oval(x - radius - 2, y - radius - 2, x + radius + 2, y + radius + 2,
                                fill="#e8d7ad" if selected else "#3c3228", outline=GOLD if selected else "#ead7a9",
                                width=1, tags=(tag,))
        self.canvas.create_text(x, y - 0.5, text=symbol, fill=color,
                                font=("Georgia", max(9, int(11 + self.scale * 3)), "bold"), tags=(tag,))

    def _draw_diamond(self, x, y, color, selected, tag):
        radius = 8 if selected else 5.5
        self.canvas.create_polygon(x, y - radius, x + radius, y, x, y + radius, x - radius, y,
                                   fill=color, outline="#fff0ce" if selected else "#3f3427",
                                   width=2 if selected else 1, tags=(tag,))

    def _draw_compass(self):
        x, y = self.canvas.winfo_width() - 48, 54
        self.canvas.create_oval(x - 27, y - 27, x + 27, y + 27, outline="#ebd9ae", width=1)
        self.canvas.create_line(x, y + 16, x, y - 15, fill="#ebd9ae", width=2, arrow=tk.LAST)
        self.canvas.create_text(x, y - 35, text="N", fill="#f2e4c6", font=("Georgia", 11, "bold"))

    @staticmethod
    def _geometry_center(points):
        return (sum(point[0] for point in points) / len(points),
                sum(point[1] for point in points) / len(points))

    def _hit_test(self, sx, sy):
        active = [feature for feature in self.features if self.layers.get(feature["layer"], True)]
        markers = [feature for feature in active if feature.get("position") and feature["kind"] not in {
            "land_polygon", "island_group", "regional_island", "scattered_cay", "treasure_site", "shoal", "region_label"
        }]
        priority = {"regional_port": 0, "group_port": 0, "faction_port": 0, "starting_port": 0,
                    "shipwreck": 1, "starting_position": 2}
        markers.sort(key=lambda feature: priority.get(feature["kind"], 1))
        for feature in markers:
            px, py = self.world_to_screen(*feature["position"])
            if math.hypot(px - sx, py - sy) <= 18:
                return feature, None
        labels = [feature for feature in active if feature["kind"] == "region_label" and feature.get("position")]
        for feature in reversed(labels):
            px, py = self.world_to_screen(*feature["position"])
            if math.hypot(px - sx, py - sy) <= 45:
                return feature, None
        for feature in reversed(active):
            geometry = feature.get("geometry")
            if not geometry:
                continue
            if self._point_in_polygon((sx, sy), [self.world_to_screen(*point) for point in geometry]):
                if feature.get("geometry") and feature["kind"] not in {"shipwreck", "region_label", "starting_position"}:
                    nearest = None
                    nearest_distance = 1e9
                    for index, point in enumerate(geometry):
                        px, py = self.world_to_screen(*point)
                        distance = math.hypot(px - sx, py - sy)
                        if distance < nearest_distance:
                            nearest_distance = distance
                            nearest = index
                    if nearest_distance <= 11:
                        return feature, {"vertex_index": nearest}
                return feature, None
        return None, None

    @staticmethod
    def _point_in_polygon(point, polygon):
        x, y = point
        inside = False
        if len(polygon) < 3:
            return False
        previous = polygon[-1]
        for current in polygon:
            x1, y1 = previous
            x2, y2 = current
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1:
                inside = not inside
            previous = current
        return inside

    def _left_down(self, event):
        self.canvas.focus_set()
        if self._space_down:
            self.drag_mode = "pan"
            self.last_screen = (event.x, event.y)
            return
        if self.placement_mode is not None:
            mode = self.placement_mode
            position = self.screen_to_world(event.x, event.y)
            self.placement_mode = None
            self.canvas.configure(cursor="arrow")
            if mode["type"] == "add":
                self.on_place(mode["entity_type"], position)
            elif mode["type"] == "move":
                if mode.get("feature_path") is not None:
                    feature = next((item for item in self.features
                                    if item.get("path") == mode.get("feature_path")
                                    and item.get("kind") == mode.get("feature_kind")), None)
                else:
                    feature = next((item for item in self.features
                                    if item.get("id") == mode.get("feature_id")), None)
                if feature is not None:
                    self.on_move(feature, position)
            self.draw()
            return "break"
        vertex = self._hit_vertex(event.x, event.y)
        if vertex:
            feature, vertex_index = vertex
            self.selected_vertex_index = vertex_index
            self.last_click_world = self.screen_to_world(event.x, event.y)
            self.select_feature(feature)
            self.drag_feature = feature
            self.drag_target = {"vertex_index": vertex_index}
            self.last_screen = (event.x, event.y)
            self.drag_mode = "move"
            self.document_getter().begin_transaction()
            return
        feature, target = self._hit_test(event.x, event.y)
        self.last_click_world = self.screen_to_world(event.x, event.y)
        self.selected_vertex_index = None
        if feature:
            self.select_feature(feature)
            if feature.get("move"):
                self.drag_feature = feature
                self.drag_target = target
                self.last_screen = (event.x, event.y)
                self.drag_mode = "move"
                self.document_getter().begin_transaction()
        else:
            self.select_feature(None)

    def _hit_vertex(self, x, y):
        for _item, index, px, py in reversed(self.vertex_points):
            if math.hypot(px - x, py - y) <= 9:
                feature = next((item for item in self.features if item["id"] == self.selected_id), None)
                if feature:
                    return feature, index
        return None

    def _left_drag(self, event):
        if not self.last_screen:
            return
        if self.drag_mode == "pan":
            dx = event.x - self.last_screen[0]
            dy = event.y - self.last_screen[1]
            self.offset_x += dx
            self.offset_y += dy
            self.last_screen = (event.x, event.y)
            self.draw()
            return
        if self.drag_mode != "move" or not self.drag_feature:
            return
        old_world = self.screen_to_world(*self.last_screen)
        new_world = self.screen_to_world(event.x, event.y)
        dx, dy = new_world[0] - old_world[0], new_world[1] - old_world[1]
        move_feature(self.document_getter().objects, self.drag_feature, dx, dy, {
            **(self.drag_target or {}), "target_position": new_world
        })
        self.last_screen = (event.x, event.y)
        self.features = build_features(self.document_getter().objects)
        replacement = next((item for item in self.features
                            if item.get("path") == self.drag_feature.get("path") and item["kind"] == self.drag_feature["kind"]), None)
        if replacement:
            self.drag_feature = replacement
            self.selected_id = replacement["id"]
        self.draw()

    def _left_up(self, _event):
        if self.drag_mode == "move" and self.document_getter():
            shift_x, shift_y, _ = ensure_map_bounds(self.document_getter().objects)
            if shift_x or shift_y:
                self.offset_x -= shift_x * self.scale
                self.offset_y -= shift_y * self.scale
                self.features = build_features(self.document_getter().objects)
                self.drag_feature = next((item for item in self.features
                                          if item.get("path") == self.drag_feature.get("path")
                                          and item.get("kind") == self.drag_feature.get("kind")), self.drag_feature)
                self.selected_id = self.drag_feature.get("id")
            changed = self.document_getter().end_transaction()
            if changed:
                self.draw()
                self.on_status("Position updated. World boundaries expand automatically when needed.")
                self.on_select(self.drag_feature)
                self.on_change()
        self.drag_feature = None
        self.drag_target = None
        self.last_screen = None
        self.drag_mode = None

    def _pan_down(self, event):
        self.last_screen = (event.x, event.y)
        self.drag_mode = "pan"

    def _pan_drag(self, event):
        self._left_drag(event)

    def _pan_up(self, _event):
        self.last_screen = None
        self.drag_mode = None

    def _wheel(self, event):
        factor = 1.15 if event.delta > 0 else 1 / 1.15
        self._zoom_at(event.x, event.y, factor)

    def _zoom_at(self, x, y, factor):
        before = self.screen_to_world(x, y)
        self.scale = max(0.012, min(5.0, self.scale * factor))
        after = self.world_to_screen(*before)
        self.offset_x += x - after[0]
        self.offset_y += y - after[1]
        self.draw()

    def _right_click(self, event):
        if self.placement_mode is not None:
            self.cancel_placement()
            return
        feature, target = self._hit_test(event.x, event.y)
        self.last_click_world = self.screen_to_world(event.x, event.y)
        self.selected_vertex_index = None
        menu = tk.Menu(self, tearoff=False, background=PARCHMENT_LIGHT, foreground=INK,
                       activebackground="#d8bd86", activeforeground=INK)
        if feature:
            self.select_feature(feature)
            if feature.get("move") and feature.get("position"):
                menu.add_command(label="Move this feature here", command=lambda item=feature, pos=self.last_click_world: self.on_move(item, pos))
            menu.add_command(label="Duplicate selected", command=lambda: self.event_generate("<<DuplicateMapEntity>>"))
            menu.add_command(label="Delete selected", command=lambda: self.event_generate("<<DeleteMapEntity>>"))
        else:
            position = self.last_click_world
            menu.add_command(label="Select an island before adding a port", state="disabled")
            menu.add_separator()
            for entity_type, label in (("regional_port", "Port"), ("land_polygon", "Island"),
                                       ("shoal", "Reef / shoal"), ("shipwreck", "Shipwreck"),
                                       ("region_label", "Region label")):
                menu.add_command(label=f"Place {label.lower()} here", command=lambda kind=entity_type, pos=position: self.on_place(kind, pos))
        menu.tk_popup(event.x_root, event.y_root)

    def _space_press(self, _event):
        self._space_down = True

    def _space_release(self, _event):
        self._space_down = False

    def select_feature(self, feature):
        self.selected_id = feature["id"] if feature else None
        self.draw()
        self.on_select(feature)

    def selected_feature(self):
        return next((feature for feature in self.features if feature["id"] == self.selected_id), None)

    def set_layer(self, layer, visible):
        self.layers[layer] = bool(visible)
        self.draw()

    def rebuild_after_edit(self, fit=False):
        selected = self.selected_feature()
        selected_path = selected.get("path") if selected else None
        selected_kind = selected.get("kind") if selected else None
        self.features = build_features(self.document_getter().objects)
        replacement = next((feature for feature in self.features
                            if feature.get("path") == selected_path and feature["kind"] == selected_kind), None)
        self.selected_id = replacement["id"] if replacement else None
        if fit:
            self.fit_world()
        else:
            self.draw()
        self.on_select(replacement)
