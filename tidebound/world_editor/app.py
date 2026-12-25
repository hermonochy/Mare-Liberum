from __future__ import annotations

import json
import math
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from .document import WorldDocument, WorldDocumentError, format_json, parse_json
from .inspector import DataTree, JsonEditorDialog
from .map_view import MapView
from .port_dialog import PortProfileDialog
from .spatial import (
    apply_port_property_bundle,
    build_features,
    create_entity,
    delete_feature,
    duplicate_feature,
    map_bounds,
    move_feature,
    port_property_bundle,
    rename_port,
    insert_outline_point,
    remove_outline_point,
    ensure_map_bounds,
    add_port_to_island,
    promote_generated_shoal,
)


INK = "#38291c"
INK_SOFT = "#745a3b"
PARCHMENT = "#e8d5a8"
PARCHMENT_LIGHT = "#f4e7c8"
PARCHMENT_DARK = "#d2bb8d"
SEA = "#315f6a"
GOLD = "#b78a43"
RED = "#8d3f31"
GREEN = "#526a45"


ENTITY_TYPES = [
    ("land_polygon", "Island"),
    ("shoal", "Reef / shoal"),
    ("shipwreck", "Shipwreck"),
    ("region_label", "Region label"),
]


class WorldEditorApp:
    def __init__(self, root, initial_path=None):
        self.root = root
        self.document = None
        self.selected_feature = None
        self.visible_features = []
        self.filter_value = tk.StringVar(value="All entities")
        self.search_value = tk.StringVar()
        self.status_value = tk.StringVar(value="Open a world or create a new world from a template.")
        self.layer_vars = {}
        self._tree_refresh_pending = False
        self._build_style()
        self._build_window()
        self._build_layout()
        self._bind_shortcuts()
        if initial_path:
            self.open_world(initial_path, prompt=False)

    def _build_style(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(".", background=PARCHMENT, foreground=INK, font=("Georgia", 10))
        style.configure("TFrame", background=PARCHMENT)
        style.configure("TLabel", background=PARCHMENT, foreground=INK)
        style.configure("Muted.TLabel", background=PARCHMENT, foreground=INK_SOFT, font=("Georgia", 9))
        style.configure("PaneHeading.TLabel", background=PARCHMENT, foreground=INK, font=("Georgia", 11, "bold"))
        style.configure("TButton", background="#d9c397", foreground=INK, bordercolor="#8e7148",
                         focusthickness=1, focuscolor=GOLD, padding=(8, 5), font=("Georgia", 9))
        style.map("TButton", background=[("active", "#ead6a7"), ("pressed", "#c6aa75")])
        style.configure("Primary.TButton", background="#68503a", foreground="#f4e7c8", padding=(12, 6))
        style.map("Primary.TButton", background=[("active", "#7b5d3e")])
        style.configure("TNotebook", background=PARCHMENT, borderwidth=0)
        style.configure("TNotebook.Tab", background="#d3bd91", foreground=INK, padding=(10, 6), font=("Georgia", 9))
        style.map("TNotebook.Tab", background=[("selected", PARCHMENT_LIGHT)])
        style.configure("Treeview", background="#f5e9cc", fieldbackground="#f5e9cc", foreground=INK,
                         borderwidth=0, rowheight=23, font=("Georgia", 9))
        style.configure("Treeview.Heading", background="#cbb286", foreground=INK, font=("Georgia", 9, "bold"))
        style.map("Treeview", background=[("selected", "#c4a56f")], foreground=[("selected", INK)])
        style.configure("TEntry", fieldbackground="#f8eed7", foreground=INK, insertcolor=INK)
        style.configure("TCombobox", fieldbackground="#f8eed7", background="#d9c397", foreground=INK)
        style.configure("TCheckbutton", background=PARCHMENT, foreground=INK)
        style.configure("TLabelframe", background=PARCHMENT, bordercolor="#a98b5c")
        style.configure("TLabelframe.Label", background=PARCHMENT, foreground=INK, font=("Georgia", 9, "bold"))

    def _build_window(self):
        self.root.title("Mare Liberum · World Editor")
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        minimum_width = min(1100, max(900, screen_width - 48))
        minimum_height = min(660, max(560, screen_height - 72))
        window_width = min(1540, max(minimum_width, screen_width - 40))
        window_height = min(940, max(minimum_height, screen_height - 72))
        self.root.geometry(f"{window_width}x{window_height}")
        self.root.minsize(minimum_width, minimum_height)
        self.left_panel_width = 245 if screen_width < 1400 else 270
        self.right_panel_width = 370 if screen_width < 1400 else 430
        self.root.configure(background=PARCHMENT)

    def _build_layout(self):
        header = tk.Frame(self.root, background="#4b3828", height=54)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="MARE LIBERUM", background="#4b3828", foreground="#f2e4c2",
                 font=("Georgia", 17, "bold")).pack(side="left", padx=(18, 10))
        tk.Label(header, text="WORLD EDITOR", background="#4b3828", foreground="#c9aa72",
                 font=("Georgia", 10, "bold")).pack(side="left", pady=(5, 0))
        self.world_header = tk.Label(header, text="No world open", background="#4b3828", foreground="#ead9b7",
                                     font=("Georgia", 10), anchor="e")
        self.world_header.pack(side="right", padx=18)

        toolbar = ttk.Frame(self.root)
        toolbar.pack(fill="x", padx=8, pady=7)
        actions = [
            ("Open", self.open_dialog), ("New world", self.new_world), ("Save", self.save),
            ("Export", self.export_world), ("Add port", self.begin_add_port_to_island),
            ("Add entity", self._show_add_menu), ("Undo", self.undo), ("Redo", self.redo),
            ("Fit map", self.fit_map),
        ]
        for label, command in actions:
            style = "Primary.TButton" if label in {"Open", "Save"} else "TButton"
            ttk.Button(toolbar, text=label, command=command, style=style).pack(side="left", padx=3)
        ttk.Separator(self.root, orient="horizontal").pack(fill="x")

        body = ttk.Panedwindow(self.root, orient="horizontal")
        self.body = body
        body.pack(fill="both", expand=True, padx=8, pady=8)
        left = ttk.Frame(body, width=self.left_panel_width)
        center = ttk.Frame(body)
        right = ttk.Frame(body, width=self.right_panel_width)
        left.pack_propagate(False)
        right.pack_propagate(False)
        body.add(left, weight=0)
        body.add(center, weight=4)
        body.add(right, weight=0)
        self._build_left(left)
        self.map_view = MapView(center, self.get_document, self._on_map_select, self._status,
                                self._on_map_change, self.place_entity_at, self.move_feature_to)
        self.map_view.pack(fill="both", expand=True)
        self._build_right(right)
        self.root.after(100, self._set_initial_sashes)

        footer = tk.Frame(self.root, background="#d3bd91", height=28)
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)
        tk.Label(footer, textvariable=self.status_value, background="#d3bd91", foreground=INK_SOFT,
                 font=("Georgia", 9), anchor="w").pack(fill="both", padx=12)

    def _set_initial_sashes(self):
        width = self.body.winfo_width()
        if width > 900:
            try:
                self.body.sashpos(0, self.left_panel_width)
                self.body.sashpos(1, max(480, width - self.right_panel_width))
            except tk.TclError:
                pass
        self.root.update_idletasks()
        if self.document:
            self.root.after_idle(self.map_view.fit_world)

    def _build_left(self, parent):
        title = ttk.Label(parent, text="Chart entities", style="PaneHeading.TLabel")
        title.pack(anchor="w", padx=8, pady=(7, 4))
        ttk.Entry(parent, textvariable=self.search_value).pack(fill="x", padx=7, pady=3)
        self.search_value.trace_add("write", lambda *_args: self.refresh_entity_list())
        self.entity_filter = ttk.Combobox(parent, textvariable=self.filter_value, state="readonly",
                                          values=("All entities", "Ports", "Islands", "Reefs", "Wrecks", "Regions", "Starting positions"))
        self.entity_filter.pack(fill="x", padx=7, pady=3)
        self.entity_filter.bind("<<ComboboxSelected>>", lambda _event: self.refresh_entity_list())
        list_frame = ttk.Frame(parent)
        list_frame.pack(fill="both", expand=True, padx=7, pady=4)
        self.entity_list = tk.Listbox(list_frame, background="#f5e9cc", foreground=INK,
                                      selectbackground="#c4a56f", selectforeground=INK,
                                      font=("Georgia", 9), relief="flat", highlightthickness=1,
                                      highlightbackground="#b69a6b", activestyle="none")
        yscroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.entity_list.yview)
        self.entity_list.configure(yscrollcommand=yscroll.set)
        self.entity_list.pack(side="left", fill="both", expand=True)
        yscroll.pack(side="right", fill="y")
        self.entity_list.bind("<<ListboxSelect>>", self._on_list_select)
        buttons = ttk.Frame(parent)
        buttons.pack(fill="x", padx=6, pady=3)
        ttk.Button(buttons, text="Add port to selected island", command=self.begin_add_port_to_island,
                   style="Primary.TButton").pack(fill="x", padx=2, pady=2)
        ttk.Button(buttons, text="Place another map entity…", command=self._show_add_menu).pack(fill="x", padx=2, pady=2)
        edit_buttons = ttk.Frame(buttons)
        edit_buttons.pack(fill="x", pady=(3, 0))
        ttk.Button(edit_buttons, text="Duplicate", command=self.duplicate_selected).pack(side="left", fill="x", expand=True, padx=2)
        ttk.Button(edit_buttons, text="Delete", command=self.delete_selected).pack(side="left", fill="x", expand=True, padx=2)
        ttk.Separator(parent).pack(fill="x", padx=7, pady=7)
        ttk.Label(parent, text="Visible layers", style="PaneHeading.TLabel").pack(anchor="w", padx=8, pady=(0, 4))
        for layer, label in (("land", "Land & coastlines"), ("ports", "Ports"), ("shoals", "Shoals"),
                             ("treasure", "Island discoveries"), ("wrecks", "Shipwrecks"),
                             ("regions", "Regions"), ("starting", "Starting markers")):
            var = tk.BooleanVar(value=True)
            self.layer_vars[layer] = var
            ttk.Checkbutton(parent, text=label, variable=var,
                            command=lambda name=layer, value=var: self.map_view.set_layer(name, value.get())).pack(anchor="w", padx=9, pady=1)
        ttk.Button(parent, text="Zoom to selected", command=self.zoom_to_selected).pack(fill="x", padx=7, pady=(8, 6))

    def _build_right(self, parent):
        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill="both", expand=True)
        self.selected_tab = ttk.Frame(self.notebook)
        self.data_tab = ttk.Frame(self.notebook)
        self.raw_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.selected_tab, text="Selected")
        self.notebook.add(self.data_tab, text="World data")
        self.notebook.add(self.raw_tab, text="Raw JSON")
        self._build_selected_tab(self.selected_tab)
        self.data_tree = DataTree(self.data_tab, self.get_document, self._on_data_change, self._on_data_path)
        self.data_tree.pack(fill="both", expand=True)
        self._build_raw_tab(self.raw_tab)

    def _build_selected_tab(self, parent):
        shell = ttk.Frame(parent)
        shell.pack(fill="both", expand=True)
        panel_canvas = tk.Canvas(shell, background=PARCHMENT, highlightthickness=0)
        panel_scroll = ttk.Scrollbar(shell, orient="vertical", command=panel_canvas.yview)
        panel_canvas.configure(yscrollcommand=panel_scroll.set)
        panel_scroll.pack(side="right", fill="y")
        panel_canvas.pack(side="left", fill="both", expand=True)
        content = ttk.Frame(panel_canvas)
        window = panel_canvas.create_window((0, 0), window=content, anchor="nw")
        content.bind("<Configure>", lambda _event: panel_canvas.configure(scrollregion=panel_canvas.bbox("all")))
        panel_canvas.bind("<Configure>", lambda event: panel_canvas.itemconfigure(window, width=event.width))
        panel_canvas.bind("<Enter>", lambda _event: panel_canvas.bind_all("<MouseWheel>", lambda event: panel_canvas.yview_scroll(int(-event.delta / 120), "units")))
        panel_canvas.bind("<Leave>", lambda _event: panel_canvas.unbind_all("<MouseWheel>"))
        parent = content
        ttk.Label(parent, text="Feature properties", style="PaneHeading.TLabel").pack(anchor="w", padx=10, pady=(10, 2))
        self.selected_title = ttk.Label(parent, text="Nothing selected", font=("Georgia", 12, "bold"))
        self.selected_title.pack(anchor="w", padx=10, pady=2)
        self.selected_kind = ttk.Label(parent, text="Select an island, port, shoal or other map feature.", style="Muted.TLabel")
        self.selected_kind.pack(anchor="w", padx=10, pady=(0, 5))
        self.selected_path = ttk.Label(parent, text="", style="Muted.TLabel", wraplength=max(250, self.right_panel_width - 35))
        self.selected_path.pack(anchor="w", padx=10, pady=2)
        coordinates = ttk.LabelFrame(parent, text="Precise coordinates")
        coordinates.pack(fill="x", padx=8, pady=8)
        row = ttk.Frame(coordinates)
        row.pack(fill="x", padx=8, pady=7)
        ttk.Label(row, text="X").pack(side="left")
        self.coordinate_x = ttk.Entry(row, width=14)
        self.coordinate_x.pack(side="left", padx=(5, 14))
        ttk.Label(row, text="Y").pack(side="left")
        self.coordinate_y = ttk.Entry(row, width=14)
        self.coordinate_y.pack(side="left", padx=5)
        coordinate_actions = ttk.Frame(coordinates)
        coordinate_actions.pack(fill="x", padx=6, pady=(0, 7))
        ttk.Button(coordinate_actions, text="Apply coordinates", command=self.apply_coordinates).pack(side="left", padx=2)
        self.pick_location_button = ttk.Button(coordinate_actions, text="Move on map", command=self.begin_move_selected)
        self.pick_location_button.pack(side="left", padx=2)
        self.port_summary = ttk.Label(parent, text="", justify="left", style="Muted.TLabel", wraplength=max(250, self.right_panel_width - 35))
        self.port_summary.pack(anchor="w", padx=10, pady=(2, 7))
        controls = ttk.LabelFrame(parent, text="Edit selected feature")
        controls.pack(fill="x", padx=8, pady=6)
        ttk.Button(controls, text="Edit all properties as JSON", command=self.edit_selected_json).pack(fill="x", padx=7, pady=5)
        ttk.Button(controls, text="Port services & trade profile", command=self.edit_port_bundle).pack(fill="x", padx=7, pady=5)
        ttk.Button(controls, text="Rename selected feature", command=self.rename_selected).pack(fill="x", padx=7, pady=3)
        ttk.Button(controls, text="Open data record", command=self.open_selected_in_tree).pack(fill="x", padx=7, pady=5)
        outline_buttons = ttk.Frame(controls)
        outline_buttons.pack(fill="x", padx=5, pady=5)
        self.add_outline_button = ttk.Button(outline_buttons, text="Add outline point", command=self.add_outline_point)
        self.add_outline_button.pack(side="left", fill="x", expand=True, padx=2)
        self.remove_outline_button = ttk.Button(outline_buttons, text="Delete vertex", command=self.remove_outline_point)
        self.remove_outline_button.pack(side="left", fill="x", expand=True, padx=2)
        self.location_help = ttk.Label(parent, text="Drag a selected marker or island to move it. Move on map lets you click its exact destination. Add port and Add entity enter placement mode; click the chart to place the new feature.",
                                       style="Muted.TLabel", justify="left", wraplength=max(250, self.right_panel_width - 35))
        self.location_help.pack(anchor="w", padx=10, pady=7)
        self.data_help = ttk.Label(parent, text="All fields, nested values, and future properties remain available in the World Data tree.\nComplex property values can be edited directly as JSON without being normalised or discarded.",
                                   style="Muted.TLabel", justify="left", wraplength=max(250, self.right_panel_width - 35))
        self.data_help.pack(anchor="w", padx=10, pady=9)
        def resize_labels(event):
            wrap = max(220, event.width - 28)
            self.selected_path.configure(wraplength=wrap)
            self.port_summary.configure(wraplength=wrap)
            self.location_help.configure(wraplength=wrap)
            self.data_help.configure(wraplength=wrap)
        content.bind("<Configure>", resize_labels)

    def _build_raw_tab(self, parent):
        top = ttk.Frame(parent)
        top.pack(fill="x", padx=6, pady=6)
        ttk.Label(top, text="Complete world.mare document", style="PaneHeading.TLabel").pack(side="left")
        ttk.Button(top, text="Reload from document", command=self.refresh_raw).pack(side="right")
        self.raw_editor = tk.Text(parent, width=44, wrap="none", undo=True, font=("Consolas", 9),
                                  background="#f5e9cc", foreground=INK, insertbackground=INK,
                                  relief="flat", padx=10, pady=8)
        yscroll = ttk.Scrollbar(parent, orient="vertical", command=self.raw_editor.yview)
        xscroll = ttk.Scrollbar(parent, orient="horizontal", command=self.raw_editor.xview)
        self.raw_editor.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.raw_editor.pack(side="left", fill="both", expand=True, padx=(6, 0), pady=(0, 6))
        yscroll.pack(side="right", fill="y", pady=(0, 6))
        xscroll.pack(side="bottom", fill="x", padx=6)
        ttk.Button(parent, text="Apply complete document", command=self.apply_raw_document).pack(anchor="e", padx=8, pady=(0, 8))

    def _bind_shortcuts(self):
        self.root.bind_all("<Control-o>", lambda _event: self.open_dialog())
        self.root.bind_all("<Control-s>", lambda _event: self.save())
        self.root.bind_all("<Control-Shift-S>", lambda _event: self.save_as())
        self.root.bind_all("<Control-z>", lambda _event: self.undo())
        self.root.bind_all("<Control-y>", lambda _event: self.redo())
        self.root.bind_all("<Delete>", lambda _event: self.delete_selected())
        self.root.bind_all("<<DuplicateMapEntity>>", lambda _event: self.duplicate_selected())
        self.root.bind_all("<<DeleteMapEntity>>", lambda _event: self.delete_selected())
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def get_document(self):
        return self.document

    def _status(self, message):
        self.status_value.set(message)

    def _update_title(self):
        if self.document:
            marker = " *" if self.document.dirty else ""
            name = self.document.world_name
            self.root.title(f"{name}{marker} · Mare Liberum World Editor")
            self.world_header.configure(text=f"{name}{marker}   ·   {self.document.world_id}")
        else:
            self.root.title("Mare Liberum · World Editor")
            self.world_header.configure(text="No world open")

    def _confirm_discard(self):
        if not self.document or not self.document.dirty:
            return True
        result = messagebox.askyesnocancel("Unsaved world", "Save changes to this world before continuing?")
        if result is None:
            return False
        if result:
            return self.save()
        return True

    def open_dialog(self):
        if not self._confirm_discard():
            return
        path = filedialog.askopenfilename(title="Open world.mare", filetypes=(("Mare worlds", "world.mare"), ("JSON files", "*.mare *.json"), ("All files", "*.*")))
        if path:
            self.open_world(path, prompt=False)

    def open_world(self, path, prompt=True):
        if prompt and not self._confirm_discard():
            return
        try:
            self.document = WorldDocument.load(path)
            self.document.mutate(lambda: ensure_map_bounds(self.document.objects))
            self.selected_feature = None
            self.map_view.selected_id = None
            self.refresh_all(fit=True)
            self.refresh_raw()
            self._update_title()
            self._status(f"Opened {self.document.world_name}. All source properties were retained.")
        except WorldDocumentError as error:
            messagebox.showerror("Unable to open world", str(error), parent=self.root)

    def new_world(self):
        if not self.document:
            messagebox.showinfo("New world", "Open an existing world first. New worlds are created from a complete world template so all required settings remain available.")
            return
        if not self._confirm_discard():
            return
        world_id = simpledialog.askstring("Create world", "New world folder name (letters, numbers, _ and -):", initialvalue="new_world", parent=self.root)
        if not world_id:
            return
        world_name = simpledialog.askstring("Create world", "World display name:", initialvalue="New World", parent=self.root)
        if world_name is None:
            return
        initial = self.document.directory.parent if self.document.directory else Path.cwd()
        parent = filedialog.askdirectory(title="Choose the parent world/ directory", initialdir=str(initial))
        if not parent:
            return
        try:
            new_document = WorldDocument.from_template(self.document, world_id, world_name)
            new_document.mutate(lambda: ensure_map_bounds(new_document.objects))
            folder = Path(parent) / new_document.world_id
            if folder.exists():
                raise WorldDocumentError(f"The world directory already exists: {folder}")
            folder.mkdir(parents=True)
            (folder / "missions").mkdir()
            new_document.save(folder / "world.mare")
            self.document = new_document
            self.selected_feature = None
            self.map_view.selected_id = None
            self.refresh_all(fit=True)
            self.refresh_raw()
            self._update_title()
            self._status(f"Created {world_name} from the current world template. The original world remains unchanged.")
        except (WorldDocumentError, OSError) as error:
            messagebox.showerror("Unable to create world", str(error), parent=self.root)

    def save(self):
        if not self.document:
            return self.save_as()
        if self.document.source_file is None:
            return self.save_as()
        try:
            self.document.mutate(self._ensure_map_bounds)
            self.document.save()
            if self.document.missions_directory:
                self.document.missions_directory.mkdir(parents=True, exist_ok=True)
            self._update_title()
            self._status(f"Saved {self.document.source_file}.")
            return True
        except WorldDocumentError as error:
            messagebox.showerror("Unable to save world", str(error), parent=self.root)
            return False

    def save_as(self):
        if not self.document:
            return False
        path = filedialog.asksaveasfilename(title="Save world.mare", defaultextension=".mare",
                                            initialfile="world.mare", filetypes=(("Mare world", "*.mare"),))
        if not path:
            return False
        try:
            destination_path = Path(path).expanduser().resolve()
            target_missions = destination_path.parent / "missions"
            if self.document.missions_directory and self.document.missions_directory.resolve() != target_missions.resolve():
                self.document.copy_missions_to(target_missions)
            else:
                target_missions.mkdir(parents=True, exist_ok=True)
            destination = self.document.save(destination_path)
            self._update_title()
            self._status(f"Saved world to {destination}.")
            return True
        except (WorldDocumentError, OSError) as error:
            messagebox.showerror("Unable to save world", str(error), parent=self.root)
            return False

    def export_world(self):
        if not self.document:
            return
        parent = filedialog.askdirectory(title="Choose the world/ export directory",
                                         initialdir=str(self.document.directory.parent if self.document.directory else Path.cwd()))
        if not parent:
            return
        identifier = simpledialog.askstring("Export world", "World folder name:", initialvalue=self.document.world_id, parent=self.root)
        if not identifier:
            return
        try:
            destination = self.document.export(parent, identifier)
            self._status(f"Exported world structure to {destination}.")
            messagebox.showinfo("World exported", f"World exported with its original missions directory:\n\n{destination}", parent=self.root)
        except (WorldDocumentError, OSError) as error:
            messagebox.showerror("Unable to export world", str(error), parent=self.root)

    def undo(self):
        if self.document and self.document.undo():
            self.refresh_all()
            self.refresh_raw()
            self._update_title()
            self._status("Undo completed.")

    def redo(self):
        if self.document and self.document.redo():
            self.refresh_all()
            self.refresh_raw()
            self._update_title()
            self._status("Redo completed.")

    def fit_map(self):
        if self.document:
            self.map_view.fit_world()

    def refresh_all(self, fit=False, focus_path=None):
        if not self.document:
            return
        self.map_view.refresh(fit=fit)
        self.refresh_entity_list()
        self.refresh_selected()
        if hasattr(self, "data_tree"):
            self.data_tree.refresh(focus_path)
        self._update_title()

    def refresh_entity_list(self):
        if not self.document or not hasattr(self, "entity_list"):
            return
        self.visible_features = build_features(self.document.objects)
        search = self.search_value.get().strip().casefold()
        selected_filter = self.filter_value.get()
        groups = {
            "Ports": {"regional_port", "group_port", "faction_port", "starting_port"},
            "Islands": {"land_polygon", "regional_island", "island_group", "scattered_cay", "treasure_site"},
            "Reefs": {"shoal"}, "Wrecks": {"shipwreck"},
            "Regions": {"region_label"}, "Starting positions": {"starting_position", "starting_port"},
        }
        self.entity_list.delete(0, "end")
        self.list_features = []
        for feature in self.visible_features:
            if selected_filter in groups and feature["kind"] not in groups[selected_filter]:
                continue
            haystack = f"{feature['label']} {feature['kind']} {feature['layer']}".casefold()
            if search and search not in haystack:
                continue
            self.list_features.append(feature)
            self.entity_list.insert("end", f"{feature['label']}   ·   {'island' if feature.get('layer') == 'land' else feature['kind'].replace('_', ' ')}")
        selected_path = self.selected_feature.get("path") if self.selected_feature else None
        selected_kind = self.selected_feature.get("kind") if self.selected_feature else None
        if selected_path is not None:
            for index, feature in enumerate(self.list_features):
                if feature.get("path") == selected_path and feature["kind"] == selected_kind:
                    self.entity_list.selection_set(index)
                    self.entity_list.see(index)
                    break

    def _on_list_select(self, _event):
        selection = self.entity_list.curselection()
        if not selection:
            return
        feature = self.list_features[selection[0]]
        self.map_view.select_feature(feature)

    def _on_map_select(self, feature):
        self.selected_feature = feature
        self.refresh_selected()
        self.refresh_entity_list()

    def refresh_selected(self):
        feature = self.selected_feature
        if not self.document or not feature:
            self.add_outline_button.configure(state="disabled")
            self.remove_outline_button.configure(state="disabled")
            self.pick_location_button.configure(state="disabled")
            self.selected_title.configure(text="Nothing selected")
            self.selected_kind.configure(text="Select an island, port, shoal or other map feature.")
            self.selected_path.configure(text="")
            self.coordinate_x.delete(0, "end")
            self.coordinate_y.delete(0, "end")
            self.port_summary.configure(text="")
            return
        self.selected_title.configure(text=feature["label"])
        self.selected_kind.configure(text=("Island" if feature.get("geometry") and feature["kind"] not in {"shoal", "shipwreck", "region_label", "starting_position"} else feature["kind"].replace("_", " ").title()))
        path_text = " / ".join(str(part) for part in feature.get("path") or ())
        if not path_text and feature.get("meta", {}).get("generated"):
            path_text = "Procedural shoal · generated from REEF_GENERATION"
        self.selected_path.configure(text=path_text)
        self.pick_location_button.configure(state="normal" if feature.get("move") and feature.get("position") else "disabled")
        self.coordinate_x.delete(0, "end")
        self.coordinate_y.delete(0, "end")
        if feature.get("position"):
            self.coordinate_x.insert(0, f"{feature['position'][0]:.3f}")
            self.coordinate_y.insert(0, f"{feature['position'][1]:.3f}")
        outline_enabled = bool(feature.get("geometry")) and feature["kind"] not in {"region_label", "shipwreck", "starting_position"}
        self.add_outline_button.configure(state="normal" if outline_enabled else "disabled")
        self.remove_outline_button.configure(state="normal" if outline_enabled and self.map_view.selected_vertex_index is not None else "disabled")
        port_kinds = {"regional_port", "regional_island", "group_port", "faction_port", "starting_port"}
        if feature["kind"] in port_kinds:
            bundle = port_property_bundle(self.document.objects, feature["label"])
            profile = bundle.get("service_profile") or {}
            services = profile.get("services", {})
            available = [key.replace("_", " ") for key, enabled in services.items() if enabled]
            self.port_summary.configure(text=(
                f"Faction: {bundle.get('faction_assignment') or (bundle.get('faction_port_record') or [None, None, None, None, None, ''])[5] or profile.get('faction', '—')}\n"
                f"Prosperity: {profile.get('prosperity', '—')}    Cannons: {profile.get('cannon_count', '—')}\n"
                f"Services: {', '.join(available) if available else 'No configured services'}\n"
                f"Shipyards: {', '.join(profile.get('shipyards', [])) or 'None'}\n"
                f"Outfitter categories: {', '.join(profile.get('outfitter_categories', [])) or 'None'}"
            ))
        else:
            self.port_summary.configure(text="")

    def apply_coordinates(self):
        feature = self.selected_feature
        if not self.document or not feature or not feature.get("position"):
            return
        try:
            x = float(self.coordinate_x.get())
            y = float(self.coordinate_y.get())
            if not math.isfinite(x) or not math.isfinite(y):
                raise ValueError("Coordinates must be finite numbers.")
            old_x, old_y = feature["position"]
            from .spatial import move_feature
            def action():
                target = {"target_position": (x, y)}
                if feature.get("geometry"):
                    target["vertex_index"] = None
                move_feature(self.document.objects, feature, x - old_x, y - old_y, target)
                self._ensure_map_bounds()
            self.document.mutate(action)
            self.map_view.rebuild_after_edit()
            self.refresh_selected()
            self.refresh_raw()
            self._status(f"Set {feature['label']} position to ({x:.3f}, {y:.3f}).")
        except (ValueError, TypeError, KeyError, IndexError) as error:
            messagebox.showerror("Invalid coordinates", str(error), parent=self.root)

    def edit_selected_json(self):
        feature = self.selected_feature
        if not self.document or not feature or not feature.get("path"):
            return
        path = feature["path"]
        current = self.document.get(path)
        def apply(value):
            def action():
                if isinstance(current, list) and current and isinstance(value, list) and value:
                    old_name = current[0]
                    new_name = value[0]
                    if isinstance(old_name, str) and isinstance(new_name, str) and old_name != new_name:
                        rename_port(self.document.objects, old_name, new_name)
                self.document.set(path, value)
                self._ensure_map_bounds()
            self.document.mutate(action)
            self._after_data_change(path)
        JsonEditorDialog(self.root, f"Edit {feature['label']}", current, apply)

    def rename_selected(self):
        feature = self.selected_feature
        if not self.document or not feature:
            return
        old_name = str(feature.get("label", ""))
        new_name = simpledialog.askstring("Rename feature", "New name:", initialvalue=old_name, parent=self.root)
        if new_name is None:
            return
        new_name = new_name.strip()
        if not new_name:
            messagebox.showerror("Invalid name", "Names cannot be empty.", parent=self.root)
            return
        try:
            def action():
                kind = feature["kind"]
                path = feature.get("path")
                if kind in {"regional_port", "regional_island", "group_port", "faction_port", "starting_port"}:
                    rename_port(self.document.objects, old_name, new_name)
                elif kind == "island_group":
                    self.document.get(path)["name"] = new_name
                elif kind == "shoal":
                    index = promote_generated_shoal(self.document.objects, feature)
                    if index is None:
                        index = feature.get("meta", {}).get("anchor_index")
                    if index is not None:
                        names = self.document.objects.setdefault("REEF_NAMES", [])
                        while len(names) <= index:
                            names.append(f"Shoal {len(names) + 1}")
                        names[index] = new_name
                elif kind == "scattered_cay":
                    names = self.document.objects.setdefault("SCATTERED_CAY_NAMES", {})
                    names[str(path[-1])] = new_name
                elif kind == "land_polygon":
                    names = self.document.objects.setdefault("ISLAND_NAMES", {})
                    names[str(path[-1])] = new_name
                elif kind == "treasure_site":
                    self.document.get(path)[1] = new_name
                elif kind == "shipwreck":
                    self.document.get(path)[1] = new_name
                elif kind == "region_label":
                    row = self.document.get(path)
                    row["label"] = new_name
                    row["region"] = new_name
                else:
                    raise ValueError("This feature cannot be renamed.")
            self.document.mutate(action)
            self.refresh_all()
            self.refresh_raw()
            self._update_title()
            self._status(f"Renamed {old_name} to {new_name}.")
        except (ValueError, TypeError, KeyError, IndexError) as error:
            messagebox.showerror("Unable to rename feature", str(error), parent=self.root)

    def edit_port_bundle(self):
        feature = self.selected_feature
        port_kinds = {"regional_port", "regional_island", "group_port", "faction_port", "starting_port"}
        if not self.document or not feature or feature["kind"] not in port_kinds:
            messagebox.showinfo("Port profile", "Select a port marker first.", parent=self.root)
            return
        old_name = feature["label"]
        bundle = port_property_bundle(self.document.objects, old_name)
        def apply(value):
            if not isinstance(value, dict):
                raise WorldDocumentError("A port profile must be a JSON object.")
            row = value.get("regional_port_record") or value.get("faction_port_record") or value.get("starting_port_record")
            new_name = row[0] if isinstance(row, list) and row else old_name
            def action():
                if new_name != old_name:
                    rename_port(self.document.objects, old_name, new_name)
                apply_port_property_bundle(self.document.objects, new_name, value)
                trade_faction = value.get("trade_faction")
                if trade_faction:
                    self.document.objects.setdefault("FACTION_PRODUCES", {})[trade_faction] = list(value.get("trade_produces", []))
                    self.document.objects.setdefault("FACTION_WANTS", {})[trade_faction] = list(value.get("trade_wants", []))
                self._ensure_map_bounds()
            self.document.mutate(action)
            self._after_data_change(None)
        PortProfileDialog(self.root, self.document, old_name, bundle, apply)

    def open_selected_in_tree(self):
        if not self.selected_feature or not self.selected_feature.get("path"):
            return
        self.notebook.select(self.data_tab)
        self.data_tree.focus_path(self.selected_feature["path"])

    def _on_map_change(self):
        self.refresh_raw()
        self.refresh_entity_list()
        self.refresh_selected()
        self._update_title()

    def add_outline_point(self):
        feature = self.selected_feature
        if not self.document or not feature or feature["kind"] not in {"land_polygon", "treasure_site"}:
            return
        point = self.map_view.last_click_world or feature.get("position")
        if not point:
            return
        try:
            index = None
            def action():
                nonlocal index
                index = insert_outline_point(self.document.objects, feature, point)
                self._ensure_map_bounds()
            self.document.mutate(action)
            self.map_view.rebuild_after_edit()
            self.map_view.selected_vertex_index = index
            self.refresh_raw()
            self.refresh_selected()
            self._update_title()
            self._status(f"Inserted coastline point {index + 1}.")
        except (ValueError, TypeError, KeyError, IndexError) as error:
            messagebox.showerror("Unable to add outline point", str(error), parent=self.root)

    def remove_outline_point(self):
        feature = self.selected_feature
        index = self.map_view.selected_vertex_index
        if not self.document or not feature or index is None:
            return
        try:
            def action():
                remove_outline_point(self.document.objects, feature, index)
                self._ensure_map_bounds()
            self.document.mutate(action)
            self.map_view.selected_vertex_index = None
            self.map_view.rebuild_after_edit()
            self.refresh_raw()
            self.refresh_selected()
            self._update_title()
            self._status("Deleted the selected outline point.")
        except (ValueError, TypeError, KeyError, IndexError) as error:
            messagebox.showerror("Unable to delete outline point", str(error), parent=self.root)

    def _on_data_path(self, path):
        self._status("Selected data path: " + " / ".join(str(part) for part in path))

    def _on_data_change(self, path):
        self._after_data_change(path)

    def _after_data_change(self, path):
        if self.document:
            self.document.mutate(self._ensure_map_bounds)
        self.map_view.rebuild_after_edit()
        self.refresh_entity_list()
        self.refresh_selected()
        self.refresh_raw()
        self._update_title()

    def refresh_raw(self):
        if not self.document or not hasattr(self, "raw_editor"):
            return
        self.raw_editor.delete("1.0", "end")
        self.raw_editor.insert("1.0", self.document.serialized())

    def apply_raw_document(self):
        if not self.document:
            return
        try:
            value = parse_json(self.raw_editor.get("1.0", "end-1c"))
            def apply_document():
                self.document.data = value
                self._ensure_map_bounds()
            self.document.mutate(apply_document)
            self.document.validate_structure()
            self.refresh_all()
            self.refresh_raw()
            self._update_title()
            self._status(f"Applied complete document for {self.document.world_name}.")
        except (WorldDocumentError, ValueError, TypeError) as error:
            messagebox.showerror("Unable to apply world document", str(error), parent=self.root)
            self.refresh_raw()

    def _show_add_menu(self):
        menu = tk.Menu(self.root, tearoff=False, background=PARCHMENT_LIGHT, foreground=INK,
                       activebackground="#d8bd86", activeforeground=INK)
        for entity_type, label in ENTITY_TYPES:
            menu.add_command(label=label, command=lambda kind=entity_type: self.begin_add_entity(kind))
        menu.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())

    def begin_add_entity(self, entity_type):
        if not self.document:
            return
        if entity_type in {"regional_port", "faction_port", "group_port", "starting_port"}:
            self._status("Ports are placed on existing islands. Select an island and use Add port to selected island.")
            return
        if entity_type == "group_port" and (not self.selected_feature or self.selected_feature.get("kind") != "island_group"):
            self._status("Select an island group first, then add a port to that group's coastline.")
            return
        self.map_view.begin_placement(entity_type)

    def begin_add_port_to_island(self):
        if not self.selected_feature or self.selected_feature.get("kind") not in {"regional_island", "island_group", "land_polygon", "scattered_cay", "treasure_site"}:
            self._status("Select an island first, then add a port to it.")
            return
        self.map_view.begin_placement("island_port")

    def begin_move_selected(self):
        if not self.selected_feature:
            return
        if not self.map_view.begin_reposition(self.selected_feature):
            self._status("This feature does not have a movable map location.")

    def _ensure_map_bounds(self):
        if not self.document:
            return 0.0, 0.0, False
        result = ensure_map_bounds(self.document.objects)
        shift_x, shift_y, changed = result
        if changed and hasattr(self, "map_view") and self.map_view:
            self.map_view.offset_x -= shift_x * self.map_view.scale
            self.map_view.offset_y -= shift_y * self.map_view.scale
        return result

    def place_entity_at(self, entity_type, position):
        self.add_entity(entity_type, position=position)

    def move_feature_to(self, feature, position):
        if not self.document or not feature or not feature.get("move") or not feature.get("position"):
            return
        x, y = float(position[0]), float(position[1])
        old_x, old_y = feature["position"]
        path = feature.get("path")
        kind = feature.get("kind")
        try:
            def action():
                if path is not None:
                    current = next((item for item in build_features(self.document.objects)
                                    if item.get("path") == path and item.get("kind") == kind), feature)
                else:
                    current = next((item for item in build_features(self.document.objects)
                                    if item.get("id") == feature.get("id")), feature)
                move_feature(self.document.objects, current, x - old_x, y - old_y,
                             {"target_position": (x, y)})
                self._ensure_map_bounds()
            self.document.mutate(action)
            self.map_view.rebuild_after_edit()
            self.refresh_raw()
            self.refresh_entity_list()
            self.refresh_selected()
            self._update_title()
            self._status(f"Moved {feature['label']} to ({x:.1f}, {y:.1f}). Map boundaries expanded automatically if necessary.")
        except (ValueError, TypeError, KeyError, IndexError) as error:
            messagebox.showerror("Unable to move feature", str(error), parent=self.root)

    def add_entity(self, entity_type, position=None):
        if not self.document:
            return
        if position is None:
            width, height = map_bounds(self.document.objects)
            x, y = width * 0.5, height * 0.5
            if self.selected_feature and self.selected_feature.get("position"):
                x, y = self.selected_feature["position"]
        else:
            x, y = float(position[0]), float(position[1])
        serial = 1
        while True:
            candidate = f"New {entity_type.replace('_', ' ').title()} {serial}"
            existing = {feature["label"] for feature in build_features(self.document.objects)}
            if candidate not in existing:
                break
            serial += 1
        new_path = None
        try:
            selected_island = self.selected_feature
            def action():
                nonlocal new_path
                if entity_type == "island_port":
                    new_path = add_port_to_island(self.document.objects, selected_island, candidate, (x, y), serial)
                    self._ensure_map_bounds()
                    return
                group_index = None
                if entity_type == "group_port":
                    if not self.selected_feature or self.selected_feature["kind"] != "island_group":
                        raise ValueError("Select a multi-port island group first, then place its new port on the map.")
                    group_index = int(self.selected_feature["path"][-1])
                new_path = create_entity(self.document.objects, entity_type, (x, y), serial, group_index=group_index)
                self._ensure_map_bounds()
            self.document.mutate(action)
            self.refresh_all(focus_path=new_path)
            selected = next((feature for feature in self.map_view.features
                             if feature.get("path") == new_path), None)
            if selected:
                self.map_view.select_feature(selected)
                self.rename_selected()
            self._status(f"Placed {entity_type.replace('_', ' ')} at ({x:.1f}, {y:.1f}).")
        except (ValueError, TypeError, KeyError, IndexError) as error:
            messagebox.showerror("Unable to create entity", str(error), parent=self.root)

    def duplicate_selected(self):
        feature = self.selected_feature
        if not self.document or not feature:
            return
        new_path = None
        try:
            def action():
                nonlocal new_path
                new_path = duplicate_feature(self.document.objects, feature)
            action_with_bounds = action
            def action():
                action_with_bounds()
                self._ensure_map_bounds()
            self.document.mutate(action)
            if not new_path:
                return
            self.refresh_all(focus_path=new_path)
            selected = next((item for item in self.map_view.features if item.get("path") == new_path), None)
            if selected:
                self.map_view.select_feature(selected)
            self._status(f"Duplicated {feature['label']}.")
        except (ValueError, TypeError, KeyError, IndexError) as error:
            messagebox.showerror("Unable to duplicate feature", str(error), parent=self.root)

    def delete_selected(self):
        feature = self.selected_feature
        if not self.document or not feature:
            return
        if feature["kind"] == "starting_position":
            messagebox.showinfo("Starting position", "The starting ship position is a required world property. Move it or edit it in World Data instead of deleting it.", parent=self.root)
            return
        if not messagebox.askyesno("Delete map entity", f"Delete {feature['label']} and its linked map data?", parent=self.root):
            return
        try:
            def action():
                delete_feature(self.document.objects, feature)
                ensure_map_bounds(self.document.objects, shrink=True)
            self.document.mutate(action)
            self.selected_feature = None
            self.map_view.selected_id = None
            self.refresh_all()
            self._status(f"Deleted {feature['label']}.")
        except (ValueError, TypeError, KeyError, IndexError) as error:
            messagebox.showerror("Unable to delete feature", str(error), parent=self.root)

    def zoom_to_selected(self):
        feature = self.selected_feature
        if not feature:
            return
        if feature.get("position"):
            x, y = self.map_view.world_to_screen(*feature["position"])
        elif feature.get("geometry"):
            x, y = self.map_view.world_to_screen(*self.map_view._geometry_center(feature["geometry"]))
        else:
            return
        center_x = self.map_view.canvas.winfo_width() * 0.5
        center_y = self.map_view.canvas.winfo_height() * 0.5
        self.map_view.offset_x += center_x - x
        self.map_view.offset_y += center_y - y
        self.map_view.scale = min(3.0, max(self.map_view.scale, 0.11))
        self.map_view.draw()

    def close(self):
        if self._confirm_discard():
            self.root.destroy()


def run_editor(initial_path=None):
    root = tk.Tk()
    WorldEditorApp(root, initial_path=initial_path)
    root.mainloop()
