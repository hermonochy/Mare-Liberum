from __future__ import annotations

import copy
import tkinter as tk
from tkinter import ttk, messagebox


INK = "#38291c"
PARCHMENT = "#e8d5a8"
PARCHMENT_LIGHT = "#f4e7c8"


class ScrollableFrame(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, background=PARCHMENT, highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._resize_inner)
        self.canvas.bind("<Configure>", self._resize_canvas)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

    def _resize_inner(self, _event):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _resize_canvas(self, event):
        self.canvas.itemconfigure(self.window, width=event.width)


class PortProfileDialog(tk.Toplevel):
    def __init__(self, parent, document, port_name, bundle, on_apply):
        super().__init__(parent)
        self.document = document
        self.port_name = port_name
        self.bundle = copy.deepcopy(bundle)
        self.on_apply = on_apply
        self.title(f"Port properties · {port_name}")
        self.geometry("900x720")
        self.minsize(760, 600)
        self.configure(background=PARCHMENT)
        self.transient(parent)
        self.grab_set()
        self.variables = {}
        self.shipyard_vars = {}
        self.outfitter_vars = {}
        self._build()

    def _build(self):
        heading = tk.Frame(self, background="#4b3828")
        heading.pack(fill="x")
        tk.Label(heading, text="PORT REGISTER", background="#4b3828", foreground="#f2e4c2",
                 font=("Georgia", 15, "bold")).pack(anchor="w", padx=15, pady=(10, 2))
        tk.Label(heading, text="Faction, prosperity, facilities and trade profile", background="#4b3828",
                 foreground="#d8bd8a", font=("Georgia", 9)).pack(anchor="w", padx=15, pady=(0, 10))
        profile = self.bundle.get("service_profile") or {}
        regional = self.bundle.get("regional_port_record")
        faction_row = self.bundle.get("faction_port_record")
        starting = self.bundle.get("starting_port_record")
        row = regional or faction_row or starting or [self.port_name]
        name = str(row[0])
        region = str(row[3]) if len(row) > 3 else str(self.document.objects.get("DEFAULT_WORLD_REGION", ""))
        description = str(row[4]) if len(row) > 4 else ""
        faction = self.bundle.get("faction_assignment") or (faction_row[5] if faction_row and len(faction_row) > 5 else None) or (starting[8] if starting and len(starting) > 8 else None) or profile.get("faction", "")
        settings = self.document.objects
        self.variables["name"] = tk.StringVar(value=name)
        self.variables["region"] = tk.StringVar(value=region)
        self.variables["faction"] = tk.StringVar(value=str(faction))
        self.variables["prosperity"] = tk.StringVar(value=str(profile.get("prosperity", 50)))
        self.variables["cannon_count"] = tk.StringVar(value=str(profile.get("cannon_count", 0)))
        self.description_text = description

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)
        general = ttk.Frame(notebook)
        facilities = ttk.Frame(notebook)
        trade = ttk.Frame(notebook)
        notebook.add(general, text="Port details")
        notebook.add(facilities, text="Services & shipyards")
        notebook.add(trade, text="Commodities")
        self._build_general(general)
        self._build_facilities(facilities, profile, settings)
        self._build_trade(trade, settings)

        bottom = ttk.Frame(self)
        bottom.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(bottom, text="Apply port profile", command=self.apply).pack(side="right", padx=(6, 0))
        ttk.Button(bottom, text="Cancel", command=self.destroy).pack(side="right")

    def _build_general(self, parent):
        frame = ttk.Frame(parent, padding=14)
        frame.pack(fill="both", expand=True)
        fields = (("Port name", "name"), ("Region", "region"), ("Faction", "faction"),
                  ("Prosperity", "prosperity"), ("Cannon count", "cannon_count"))
        faction_values = list(self.document.objects.get("FACTION_NAMES", []))
        for row_index, (label, key) in enumerate(fields):
            ttk.Label(frame, text=label, style="PaneHeading.TLabel").grid(row=row_index, column=0, sticky="w", padx=4, pady=7)
            if key == "faction":
                control = ttk.Combobox(frame, textvariable=self.variables[key], values=faction_values, state="normal", width=42)
            else:
                control = ttk.Entry(frame, textvariable=self.variables[key], width=46)
            control.grid(row=row_index, column=1, sticky="ew", padx=8, pady=7)
        ttk.Label(frame, text="Description", style="PaneHeading.TLabel").grid(row=len(fields), column=0, sticky="nw", padx=4, pady=7)
        self.description = tk.Text(frame, height=7, wrap="word", background=PARCHMENT_LIGHT,
                                   foreground=INK, insertbackground=INK, relief="flat", padx=8, pady=6)
        self.description.insert("1.0", self.description_text)
        self.description.grid(row=len(fields), column=1, sticky="nsew", padx=8, pady=7)
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(len(fields), weight=1)

    def _build_facilities(self, parent, profile, objects):
        split = ttk.Panedwindow(parent, orient="horizontal")
        split.pack(fill="both", expand=True, padx=5, pady=5)
        services_frame = ttk.LabelFrame(split, text="Port services")
        yards_frame = ttk.LabelFrame(split, text="Shipyards and outfitter categories")
        split.add(services_frame, weight=1)
        split.add(yards_frame, weight=2)
        services = profile.get("services", {})
        known_services = objects.get("PORT_SERVICE_CONFIG", {}).get("PORT_SERVICE_KEYS", [])
        service_labels = objects.get("PORT_SERVICE_CONFIG", {}).get("PORT_SERVICE_LABELS", {})
        for index, key in enumerate(known_services):
            var = tk.BooleanVar(value=bool(services.get(key, False)))
            self.variables[f"service:{key}"] = var
            label = service_labels.get(key, key.replace("_", " ").title()) if isinstance(service_labels, dict) else key.replace("_", " ").title()
            ttk.Checkbutton(services_frame, text=label, variable=var).pack(anchor="w", padx=8, pady=3)

        scroll = ScrollableFrame(yards_frame)
        scroll.pack(fill="both", expand=True, padx=4, pady=4)
        known_yards = list(objects.get("SHIPYARD_DEFINITIONS", {}).keys())
        chosen_yards = set(profile.get("shipyards", []))
        for key in known_yards:
            var = tk.BooleanVar(value=key in chosen_yards)
            self.shipyard_vars[key] = var
            label = objects["SHIPYARD_DEFINITIONS"].get(key, {}).get("name", key)
            ttk.Checkbutton(scroll.inner, text=f"{label}  ·  {key}", variable=var).pack(anchor="w", padx=7, pady=2)
        ttk.Separator(scroll.inner, orient="horizontal").pack(fill="x", padx=6, pady=7)
        ttk.Label(scroll.inner, text="Outfitter categories", style="PaneHeading.TLabel").pack(anchor="w", padx=7, pady=3)
        categories = set()
        for port_profile in objects.get("PORT_SERVICE_DATA", {}).values():
            if isinstance(port_profile, dict):
                categories.update(port_profile.get("outfitter_categories", []))
        categories.update(profile.get("outfitter_categories", []))
        categories.update(objects.get("PORT_SERVICE_CONFIG", {}).get("OUTFITTER_CATEGORY_PROSPERITY", {}).keys())
        self.outfitter_categories = sorted(str(item) for item in categories)
        chosen_categories = set(profile.get("outfitter_categories", []))
        for category in self.outfitter_categories:
            var = tk.BooleanVar(value=category in chosen_categories)
            self.outfitter_vars[category] = var
            ttk.Checkbutton(scroll.inner, text=category, variable=var).pack(anchor="w", padx=7, pady=2)

    def _build_trade(self, parent, objects):
        goods = objects.get("TRADE_GOODS", [])
        self.good_ids = []
        self.good_labels = []
        for good in goods:
            if not isinstance(good, dict):
                continue
            good_id = str(good.get("id", ""))
            self.good_ids.append(good_id)
            self.good_labels.append(f"{good.get('name', good_id)}  ·  {good_id}")
        faction = self.variables["faction"].get()
        self.initial_trade_faction = faction
        produces = list(objects.get("FACTION_PRODUCES", {}).get(faction, []))
        wants = list(objects.get("FACTION_WANTS", {}).get(faction, []))
        layout = ttk.Frame(parent, padding=10)
        layout.pack(fill="both", expand=True)
        produce_frame = ttk.LabelFrame(layout, text=f"Produced by {faction}")
        wants_frame = ttk.LabelFrame(layout, text=f"Wanted by {faction}")
        produce_frame.pack(side="left", fill="both", expand=True, padx=5)
        wants_frame.pack(side="left", fill="both", expand=True, padx=5)
        self.produce_list = tk.Listbox(produce_frame, selectmode="multiple", exportselection=False,
                                       background=PARCHMENT_LIGHT, foreground=INK, relief="flat",
                                       font=("Georgia", 9))
        self.wants_list = tk.Listbox(wants_frame, selectmode="multiple", exportselection=False,
                                     background=PARCHMENT_LIGHT, foreground=INK, relief="flat",
                                     font=("Georgia", 9))
        self.produce_list.pack(fill="both", expand=True, padx=5, pady=5)
        self.wants_list.pack(fill="both", expand=True, padx=5, pady=5)
        for index, label in enumerate(self.good_labels):
            self.produce_list.insert("end", label)
            self.wants_list.insert("end", label)
            if self.good_ids[index] in produces:
                self.produce_list.selection_set(index)
            if self.good_ids[index] in wants:
                self.wants_list.selection_set(index)
        unknown = sorted((set(produces) | set(wants)).difference(self.good_ids))
        for good_id in unknown:
            self.good_ids.append(good_id)
            label = f"Unknown commodity  ·  {good_id}"
            self.good_labels.append(label)
            self.produce_list.insert("end", label)
            self.wants_list.insert("end", label)
            index = len(self.good_ids) - 1
            if good_id in produces:
                self.produce_list.selection_set(index)
            if good_id in wants:
                self.wants_list.selection_set(index)
        ttk.Label(layout, text="Commodity definitions, base prices, cargo space and descriptions are available in the World Data tree under TRADE_GOODS.",
                  style="Muted.TLabel", wraplength=700).pack(anchor="w", padx=6, pady=8)

    def apply(self):
        try:
            name = self.variables["name"].get().strip()
            region = self.variables["region"].get().strip()
            faction = self.variables["faction"].get().strip()
            if not name or not region or not faction:
                raise ValueError("Port name, region and faction are required.")
            prosperity = float(self.variables["prosperity"].get())
            cannons = int(self.variables["cannon_count"].get())
            if prosperity < 0 or prosperity > 100:
                raise ValueError("Prosperity must be between 0 and 100.")
            if cannons < 0:
                raise ValueError("Cannon count cannot be negative.")
        except ValueError as error:
            messagebox.showerror("Invalid port properties", str(error), parent=self)
            return
        bundle = copy.deepcopy(self.bundle)
        description = self.description.get("1.0", "end-1c")
        for key in ("regional_port_record", "faction_port_record", "starting_port_record"):
            row = bundle.get(key)
            if row is not None:
                row[0] = name
                if len(row) > 3:
                    row[3] = region
                if len(row) > 4:
                    row[4] = description
                if key == "faction_port_record" and len(row) > 5:
                    row[5] = faction
                if key == "starting_port_record" and len(row) > 8:
                    row[8] = faction
                if key == "starting_port_record" and len(row) > 7:
                    row[7] = region
        bundle["faction_assignment"] = faction if bundle.get("regional_port_record") is not None else bundle.get("faction_assignment")
        profile = bundle.get("service_profile") or {}
        profile["faction"] = faction
        profile["prosperity"] = prosperity
        profile["cannon_count"] = cannons
        services = dict(profile.get("services", {}))
        for key in self.document.objects.get("PORT_SERVICE_CONFIG", {}).get("PORT_SERVICE_KEYS", []):
            services[key] = bool(self.variables[f"service:{key}"].get())
        profile["services"] = services
        profile["shipyards"] = [key for key, var in self.shipyard_vars.items() if var.get()]
        profile["outfitter_categories"] = [key for key, var in self.outfitter_vars.items() if var.get()]
        bundle["service_profile"] = profile
        new_name = name
        old_name = self.port_name
        if old_name != new_name and new_name in self.document.objects.get("PORT_SERVICE_DATA", {}):
            messagebox.showerror("Duplicate port name", f"A service profile for {new_name!r} already exists.", parent=self)
            return
        bundle["trade_faction"] = faction
        if faction == self.initial_trade_faction:
            bundle["trade_produces"] = [self.good_ids[index] for index in self.produce_list.curselection()]
            bundle["trade_wants"] = [self.good_ids[index] for index in self.wants_list.curselection()]
        else:
            bundle["trade_produces"] = list(self.document.objects.get("FACTION_PRODUCES", {}).get(faction, []))
            bundle["trade_wants"] = list(self.document.objects.get("FACTION_WANTS", {}).get(faction, []))
        try:
            self.on_apply(bundle)
        except (ValueError, TypeError, KeyError, IndexError) as error:
            messagebox.showerror("Unable to apply port properties", str(error), parent=self)
            return
        self.destroy()
