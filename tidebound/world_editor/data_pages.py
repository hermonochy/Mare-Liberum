"""The World data and Factions tabs: every part of a world, whether or not it has a place on the chart."""
import copy
import tkinter as tk
from tkinter import ttk

from . import catalogue, factions
from .forms import Form, finish_editing
from .theme import PickList, Scroller

MOST_IN_A_FORM = 24
MOST_IN_A_GROUP = 12


def is_table(path, value):
    """A table has entries that come and go. Anything else has the parts it has."""
    return catalogue.look_up("tables", path) is not None or isinstance(value, list) and catalogue.look_up("columns", path) is None


def fits_in_a_form(path, value):
    """Whether everything in here can be changed on one page, without opening anything."""
    return len(value) <= MOST_IN_A_FORM and all(
        (field := catalogue.field_for((*path, key), item)) is not None and field.kind != "long" for key, item in value.items())


def opens_as_a_list(path, value):
    return is_table(path, value) and catalogue.field_for(path, value) is None and not (isinstance(value, dict) and fits_in_a_form(path, value))


class DataPage(ttk.Frame):
    """Whatever is at a path in the world, shown as well as it can be."""

    def __init__(self, parent, desk):
        super().__init__(parent)
        self.desk, self.path, self.form, self.shape, self.entries, self.entry = desk, (), None, None, None, None
        self.trail = ttk.Frame(self, padding=(14, 10, 14, 0))
        self.trail.pack(fill="x")
        self.help = ttk.Label(self, style="Help.TLabel", padding=(16, 0, 14, 4), wraplength=760, justify="left")
        self.help.pack(fill="x")
        self.content = ttk.Frame(self)
        self.content.pack(fill="both", expand=True)

    @property
    def value(self):
        return self.desk.look(self.path, catalogue.when_missing(self.path))

    def open(self, path, entry=None):
        self.path, self.entry, self.shape = tuple(path), entry, None
        self.refresh()

    def shape_of(self, path, value):
        """What the page depends on. While this stays the same, the editors that are there can simply be shown the new values."""
        items = value.items() if isinstance(value, dict) else enumerate(value) if isinstance(value, list) else ()
        field = catalogue.field_for(path, value)
        return field.kind if field else [(key, (catalogue.field_for((*path, key), item) or catalogue.ROWS).kind) for key, item in items]

    def refresh(self):
        if not self.path:
            return
        while len(self.path) > 1 and self.desk.look(self.path) is None:
            self.path, self.entry = self.path[:-1], self.path[-1]
        value = self.value
        if self.whole_shape(value) == self.shape:
            self.form.refresh()
            self.label_entries(value)
            return
        self.rebuild(value)
        self.shape = self.whole_shape(value)

    def whole_shape(self, value):
        place = (*self.path, self.entry)
        chosen = None if self.entry is None or self.desk.look(place) is None else self.shape_of(place, self.desk.look(place))
        return self.path, self.shape_of(self.path, value), self.entry, chosen

    def rebuild(self, value):
        self.draw_trail()
        for child in self.content.winfo_children():
            child.destroy()
        self.entries = None
        if opens_as_a_list(self.path, value):
            self.build_list(value)
        else:
            self.entry = None
            self.build_form(self.content, self.path)

    def draw_trail(self):
        for child in self.trail.winfo_children():
            child.destroy()
        for depth in range(1, len(self.path)):
            ttk.Button(self.trail, text=self.name_at(self.path[:depth]), style="Link.TButton", command=lambda depth=depth: self.desk.open_data(self.path[:depth])).pack(side="left")
            ttk.Label(self.trail, text=">").pack(side="left", padx=2)
        ttk.Label(self.trail, text=self.name_at(self.path), style="Title.TLabel").pack(side="left")
        ttk.Button(self.trail, text="Edit as text...", style="Small.TButton", command=lambda: self.desk.edit_as_text(self.path)).pack(side="right")
        section = catalogue.SECTIONS.get(self.path[0])
        words = section.help if section and len(self.path) == 1 else ""
        self.help.configure(text=words)

    def name_at(self, path):
        parent = self.desk.look(path[:-1]) if len(path) > 1 else None
        return catalogue.name_of_entry(path, self.desk.look(path, {}), path[-1]) if isinstance(parent, list) and not catalogue.look_up("columns", path[:-1]) else catalogue.title_of(path)

    def build_form(self, parent, path):
        scroller = Scroller(parent)
        scroller.pack(fill="both", expand=True)
        self.form = Form(scroller.body, self.desk, wide=True)
        self.form.pack(fill="x", anchor="n")
        value = self.desk.look(path, catalogue.when_missing(path))
        field = catalogue.field_for(path, value)
        if field is not None:
            self.form.value(path, label=catalogue.title_of(path) if len(path) > 1 else "")
        else:
            self.fill_form(path, value, groups=True)
        return scroller

    def fill_form(self, path, value, groups):
        table = is_table(path, value)
        extras = catalogue.look_up("extras", path) or {}
        for key, item in {**value, **{key: blank for key, blank in extras.items() if key not in value}}.items() if isinstance(value, dict) else enumerate(value):
            place = (*path, key)
            if key in extras and catalogue.field_for(place, extras[key]) is not None:
                self.form.value(place, blank=extras[key], optional=True)
            elif catalogue.field_for(place, item) is not None:
                self.form.value(place, label=self.label_for(place), remove=(lambda key=key: self.remove(path, key)) if table else None)
            elif groups and isinstance(item, dict) and len(item) <= MOST_IN_A_GROUP and fits_in_a_form(place, item):
                self.form.heading(catalogue.title_of(place))
                self.fill_form(place, item, groups=False)
            else:
                self.form.link(catalogue.title_of(place), place, catalogue.summary_of(item))
        if table:
            self.form.buttons(("Add...", lambda: self.add(path)))

    def label_for(self, path):
        source = catalogue.look_up("tables", path[:-1])
        return catalogue.choices(self.desk.objects, source).get(path[-1], str(path[-1])) if source else catalogue.title_of(path)

    def build_list(self, value):
        panes = ttk.Panedwindow(self.content, orient="horizontal")
        panes.pack(fill="both", expand=True, padx=(14, 0), pady=(0, 10))
        left, right = ttk.Frame(panes), ttk.Frame(panes)
        panes.add(left, weight=1)
        panes.add(right, weight=3)
        buttons = ttk.Frame(left)
        buttons.pack(side="bottom", fill="x", pady=(6, 0))
        actions = [("Add", lambda: self.add(self.path)), ("Copy", self.copy_entry), ("Remove", lambda: self.remove(self.path, self.entry))]
        actions += [("Rename", self.rename_entry)] if isinstance(value, dict) else [("Up", lambda: self.shift(-1)), ("Down", lambda: self.shift(1))]
        for index, (text, command) in enumerate(actions):
            ttk.Button(buttons, text=text, style="Small.TButton", command=command).grid(row=0, column=index, padx=(0, 4))
        self.entries = PickList(left, self.pick)
        self.entries.pack(fill="both", expand=True)
        self.entries.tree.bind("<Double-Button-1>", lambda _: self.rename_entry())
        self.entries.tree.bind("<F2>", lambda _: (self.rename_entry(), "break")[1])
        self.entries.tree.bind("<Delete>", lambda _: self.remove(self.path, self.entry))
        self.right = right
        keys = self.keys(value)
        if self.entry not in keys:
            self.entry = keys[0] if keys else None
        self.label_entries(value)
        self.build_entry()

    def keys(self, value):
        return list(value) if isinstance(value, dict) else list(range(len(value)))

    def label_entries(self, value):
        if self.entries is None:
            return
        labels = [self.label_for((*self.path, key)) for key in value] if isinstance(value, dict) else [catalogue.name_of_entry((*self.path, key), item, key) for key, item in enumerate(value)]
        self.entries.fill(labels)
        keys = self.keys(value)
        self.entries.choose(keys.index(self.entry) if self.entry in keys else None)

    def build_entry(self):
        for child in self.right.winfo_children():
            child.destroy()
        if self.entry is None:
            self.form = Form(self.right, self.desk, wide=True)
            self.form.pack(fill="x", padx=14, pady=14)
            self.form.note("There is nothing here yet. Press Add to begin.")
        else:
            self.build_form(self.right, (*self.path, self.entry))

    def pick(self, position):
        finish_editing()
        value = self.value
        entry = self.keys(value)[position]
        if entry != self.entry:
            self.entry = entry
            self.build_entry()
            self.shape = self.whole_shape(value)

    # Changes to the entries themselves.

    def template(self, path, key):
        blank = catalogue.blank_entry(self.desk.objects, (*path, key))
        value = self.desk.look(path, {})
        if blank is not None:
            return blank
        like = value.get(self.entry) if isinstance(value, dict) else value[self.entry] if value and self.entry is not None else None
        like = like if like is not None else next(iter(value.values()), None) if isinstance(value, dict) else value[0] if value else None
        return self.copy_of(path, like) if like is not None else None

    def copy_of(self, path, entry):
        """A copy of an entry in a list, under names that nothing else has."""
        entry = copy.deepcopy(entry)
        for key, item in entry.items() if isinstance(entry, dict) else enumerate(entry) if isinstance(entry, list) else ():
            place = (*path, 0, key)
            if catalogue.look_up("names", place):
                entry[key] = self.desk.chart.unused_name(item)
            elif catalogue.look_up("short names", place) or catalogue.title_of(place) == "Short name":
                taken = {row[key] for row in self.desk.look(path)}
                entry[key] = next(name for name in (f"{item}_{number}" for number in range(2, 10000)) if name not in taken)
        return entry

    def add(self, path):
        finish_editing()
        value = self.desk.look(path, catalogue.when_missing(path))
        key = len(value) if isinstance(value, list) else self.ask_for_key(path, value, "Add")
        if key is None:
            return
        fresh = self.template(path, key)
        if fresh is None:
            self.desk.say("There is nothing here to begin from. Add the first one on the chart.", bad=True)
            return
        self.desk.put(path, [*value, fresh] if isinstance(value, list) else {**value, key: fresh})
        self.select(key, path)

    def ask_for_key(self, path, value, verb, initial=""):
        source = catalogue.look_up("tables", path)
        known = {key: label for key, label in catalogue.choices(self.desk.objects, source).items() if key not in value} if source and source not in {"yard", "role", "fittings", "service"} else {}
        key = self.desk.ask_for_name(verb, f"{verb} in {catalogue.title_of(path)}:", initial, known)
        if key and key in value and key != initial:
            self.desk.say(f"There is already an entry for {key}.", bad=True)
            return None
        return key

    def copy_entry(self):
        finish_editing()
        if self.entry is None:
            return
        value, entry = self.value, self.entry
        if isinstance(value, list):
            self.desk.put(self.path, [*value[:entry + 1], self.copy_of(self.path, value[entry]), *value[entry + 1:]])
            self.select(entry + 1)
            return
        key = self.ask_for_key(self.path, value, "Copy")
        if key:
            self.desk.put(self.path, {**value, key: copy.deepcopy(value[entry])})
            self.select(key)

    def remove(self, path, entry):
        finish_editing()
        value = self.desk.look(path, {})
        if entry is None or not value:
            return
        kept = [item for index, item in enumerate(value) if index != entry] if isinstance(value, list) else {key: item for key, item in value.items() if key != entry}
        self.desk.put(path, kept)

    def shift(self, by):
        finish_editing()
        value, entry = list(self.value), self.entry
        if entry is not None and 0 <= entry + by < len(value):
            value[entry], value[entry + by] = value[entry + by], value[entry]
            self.desk.put(self.path, value)
            self.select(entry + by)

    def rename_entry(self):
        value = self.value
        if not isinstance(value, dict) or self.entry is None:
            return
        finish_editing()
        new = self.ask_for_key(self.path, value, "Rename", self.entry)
        if new and new != self.entry:
            entry = self.entry
            self.entry = new
            if not self.desk.rename_key(self.path, entry, new):
                self.entry = entry
            self.refresh()

    def select(self, entry, path=None):
        if path in (None, self.path) and self.entries is not None:
            self.entry = entry
            self.build_entry()
            self.shape = None
        self.refresh()


class DataTab(ttk.Panedwindow):
    """All the sections of a world down the side, and the one that is open beside them."""

    def __init__(self, parent, desk):
        super().__init__(parent, orient="horizontal")
        self.desk = desk
        side = ttk.Frame(self, padding=(10, 10, 6, 10))
        self.search = tk.StringVar(self)
        find = ttk.Frame(side)
        find.pack(fill="x", pady=(0, 6))
        ttk.Label(find, text="Find").pack(side="left", padx=(0, 8))
        ttk.Entry(find, textvariable=self.search).pack(side="left", fill="x", expand=True)
        frame = ttk.Frame(side)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, show="tree", selectmode="browse")
        bar = ttk.Scrollbar(frame, command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        self.tree.column("#0", width=300)
        self.tree.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.pick())
        self.search.trace_add("write", lambda *_: self.fill())
        self.page = DataPage(self, desk)
        self.add(side, weight=0)
        self.add(self.page, weight=1)
        self.fill()

    def sections(self):
        unknown = {name: catalogue.Section(catalogue.readable(name), "Fine tuning") for name in self.desk.objects if name not in catalogue.SECTIONS}
        return {**catalogue.SECTIONS, **unknown}

    def found(self, name, section, words):
        value = self.desk.objects.get(name)
        return not words or words in f"{section.title} {section.help} {name}".casefold() or words in str(value).casefold()

    def fill(self):
        words = self.search.get().strip().casefold()
        self.tree.delete(*self.tree.get_children())
        for group in catalogue.GROUPS:
            names = [name for name, section in self.sections().items() if section.group == group and self.found(name, section, words)]
            if names:
                self.tree.insert("", "end", group, text=group, open=bool(words) or group in catalogue.GROUPS[:4])
                for name in names:
                    self.tree.insert(group, "end", name, text=self.sections()[name].title)

    def pick(self):
        chosen = self.tree.selection()
        if chosen and chosen[0] in self.sections() and (not self.page.path or self.page.path[0] != chosen[0]):
            finish_editing()
            self.page.open((chosen[0],))

    def open(self, path):
        finish_editing()
        if len(path) > 1 and opens_as_a_list(path[:-1], self.desk.look(path[:-1], {})):
            self.page.open(path[:-1], path[-1])
        else:
            self.page.open(path)
        if not self.tree.exists(path[0]):
            self.search.set("")
        if self.tree.exists(path[0]) and self.tree.selection() != (path[0],):
            self.tree.selection_set(path[0])
            self.tree.see(path[0])

    def refresh(self):
        self.page.refresh()


class FactionsTab(ttk.Frame):
    """One page for each faction, gathered from all the sections that it is spread over."""

    def __init__(self, parent, desk):
        super().__init__(parent, padding=10)
        self.desk, self.chosen, self.form, self.names = desk, None, None, []
        side = ttk.Frame(self)
        side.pack(side="left", fill="y", padx=(0, 10))
        self.list = PickList(side, self.pick)
        self.list.pack(fill="both", expand=True)
        for text, command in (("New faction...", desk.new_faction), ("Rename...", lambda: desk.rename_faction(self.chosen)), ("Remove...", lambda: desk.remove_faction(self.chosen))):
            ttk.Button(side, text=text, command=command).pack(fill="x", pady=(6, 0))
        self.scroller = Scroller(self)
        self.scroller.pack(side="left", fill="both", expand=True)

    def pick(self, position):
        if self.names[position] != self.chosen:
            finish_editing()
            self.open(self.names[position])

    def open(self, name):
        self.chosen = name
        self.refresh(anew=True)

    def refresh(self, anew=False):
        names = list(self.desk.objects["FACTION_NAMES"])
        if names != self.names:
            self.names, anew = names, True
            self.list.fill(names)
        if self.chosen not in names:
            self.chosen, anew = names[0] if names else None, True
        if self.chosen is None:
            return
        self.list.choose(names.index(self.chosen))
        if anew or self.form is None:
            self.build()
        else:
            self.form.refresh()

    def build(self):
        for child in self.scroller.body.winfo_children():
            child.destroy()
        name, desk = self.chosen, self.desk
        form = self.form = Form(self.scroller.body, desk, wide=True)
        form.pack(fill="x", anchor="n")
        form.heading(name)
        form.add("Name", catalogue.TEXT, lambda: name, lambda new: desk.rename_faction_to(name, new), help="Changing it here changes it everywhere, in the missions too.")
        form.value(("FACTION_COLOURS", name), "Colour on the map", blank=[120, 120, 120])
        form.value((factions.SETTINGS, "INITIAL_RELATIONS", name), "Feeling towards the player", blank=0, help="Below 0 they are unfriendly, and a long way below they attack on sight.")
        form.heading("What they are")
        for key, label in factions.MEMBERSHIPS:
            form.add(label, catalogue.FLAG, lambda key=key: name in desk.look((factions.SETTINGS, key), []), lambda yes, key=key: desk.set_membership(key, name, yes))
        for key, label in (("DEFAULT_FACTION", "Everybody who belongs to nobody"), ("PIRATE_FACTION", "The pirates"), ("DERELICT_FACTION", "Ruined and empty places")):
            form.add(label, catalogue.FLAG, lambda key=key: desk.look((factions.SETTINGS, key)) == name, lambda yes, key=key: desk.set_faction_role(key, name, yes))
        form.heading("Trade")
        form.value(("FACTION_PRODUCES", name), "Makes", blank=[], help="Cheap in its harbours.")
        form.value(("FACTION_WANTS", name), "Wants", blank=[], help="Dear in its harbours.")
        form.heading("How their ships and harbours look")
        form.value((factions.VISUALS, "FLAG_PALETTES", name), "Flag", blank=[[120, 120, 120], [230, 225, 205], "stripe"])
        form.value((factions.VISUALS, "SHIP_PALETTES", name), "Hull, trim and sails", blank=[[90, 60, 40], [200, 170, 110], [230, 225, 205]])
        form.value((factions.VISUALS, "HARBOUR_WOOD", name), "Timber of the quays", blank=[[46, 32, 22], [112, 72, 42], [150, 104, 62]])
        form.link("Towns", ("SETTLEMENT_PROFILES", name), catalogue.summary_of(desk.look(("SETTLEMENT_PROFILES", name, "style"), "")))
        harbours = [harbour for harbour, profile in desk.objects["PORT_SERVICE_DATA"].items() if profile.get("faction") == name]
        form.heading(f"Harbours ({len(harbours)})")
        form.buttons(*[(harbour, lambda harbour=harbour: desk.show_harbour(harbour)) for harbour in harbours])
        self.scroller.to_top()
