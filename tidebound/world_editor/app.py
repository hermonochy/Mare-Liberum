"""The world editor's window, and everything that can be asked of it."""
import re
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import catalogue, checks, dialogs, factions, theme
from .chart import Chart
from .data_pages import DataTab, FactionsTab
from .document import PROJECT_ROOT, WORLDS_FOLDER, WorldDocument, WorldDocumentError
from .forms import finish_editing
from .map_view import LAYERS, MapView
from .new_world import create_world
from .place_panel import PlacePanel
from .renaming import acceptable_name, missions_that_mention, rename_everywhere
from .tools import all_tools

TREE_GROUPS = (("island", "Islands and harbours"), ("treasure", "Treasure isles"), ("reef", "Reefs"), ("wreck", "Shipwrecks"), ("region", "Regions"))
NUDGES = {"Left": (-1, 0), "Right": (1, 0), "Up": (0, -1), "Down": (0, 1)}


def in_counting_order(name):
    """Sorts New Reef 2 before New Reef 10."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part) for part in re.split(r"(\d+)", name.casefold()) if part]


class EditorWindow:
    """What the panels, pages and tools call the desk. They ask it for changes, and it keeps all of them up to date."""

    def __init__(self, root):
        self.root, self.document, self.chart, self.selected, self.name_entry = root, None, None, None, None
        theme.apply(root)
        root.geometry(f"{min(1480, root.winfo_screenwidth() - 40)}x{min(900, root.winfo_screenheight() - 90)}")
        root.minsize(980, 620)
        root.protocol("WM_DELETE_WINDOW", self.close)
        theme.on_wheel(root, theme.scroll_what_is_under_the_mouse, all_of_it=True)
        self.build()
        self.build_menus()
        self.bind_keys()
        self.use_tool("select")

    # The window.

    def build(self):
        self.bar = ttk.Frame(self.root, style="Bar.TFrame", padding=(8, 5))
        self.bar.pack(fill="x")
        foot = ttk.Frame(self.root, padding=(12, 5))
        foot.pack(side="bottom", fill="x")
        self.message = ttk.Label(foot)
        self.message.pack(side="left", fill="x", expand=True)
        self.position = ttk.Label(foot, style="Help.TLabel")
        self.position.pack(side="right")
        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True)
        self.tabs.bind("<<NotebookTabChanged>>", lambda _: self.tab_changed())

        self.chart_tab = ttk.Panedwindow(self.tabs, orient="horizontal")
        self.chart_tab.add(self.build_tree(self.chart_tab), weight=0)
        self.map = MapView(self.chart_tab, self)
        self.chart_tab.add(self.map, weight=1)
        self.panel = PlacePanel(self.chart_tab, self)
        self.panel.scroller.canvas.configure(width=350)
        self.chart_tab.add(self.panel, weight=0)
        self.tabs.add(self.chart_tab, text="Chart")
        self.pages = {}
        self.build_tools()

    def build_tree(self, parent):
        side = ttk.Frame(parent, padding=(10, 10, 6, 10))
        self.search = tk.StringVar(self.root)
        find = ttk.Frame(side)
        find.pack(fill="x", pady=(0, 6))
        ttk.Label(find, text="Find").pack(side="left", padx=(0, 8))
        ttk.Entry(find, textvariable=self.search).pack(side="left", fill="x", expand=True)
        self.search.trace_add("write", lambda *_: self.fill_tree())
        frame = ttk.Frame(side)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, show="tree", selectmode="browse")
        bar = ttk.Scrollbar(frame, command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        self.tree.column("#0", width=230)
        self.tree.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.pick_from_tree())
        self.tree.bind("<Double-Button-1>", self.rename_in_tree)
        self.tree_places, self.tree_items, self.tree_labels = {}, {}, None
        return side

    def build_tools(self):
        self.tools = {tool.name: tool for tool in all_tools(self, self.map)}
        self.tool_name = tk.StringVar(self.root, "select")
        for tool in self.tools.values():
            if tool.name == "island":
                ttk.Label(self.bar, text="Add", style="Bar.TLabel").pack(side="left", padx=(18, 4))
            button = ttk.Radiobutton(self.bar, text=tool.title, value=tool.name, variable=self.tool_name, style="Tool.TRadiobutton", command=lambda name=tool.name: self.use_tool(name))
            button.pack(side="left", padx=1)
            theme.Tooltip(button, f"{tool.hint.split('. ')[0].rstrip('.')}.  ({tool.key.upper()})")
        self.bar_buttons = {}
        for name, command, help in (("Play", self.play, "Save it and sail it"), ("Save", self.save, f"{theme.MAIN_KEY_NAME}+S"),
                                    ("Redo", self.redo, f"{theme.MAIN_KEY_NAME}+Y"), ("Undo", self.undo, f"{theme.MAIN_KEY_NAME}+Z")):
            self.bar_buttons[name] = ttk.Button(self.bar, text=name, style="Bar.TButton", command=command)
            self.bar_buttons[name].pack(side="right", padx=1)
            theme.Tooltip(self.bar_buttons[name], help)

    def build_menus(self):
        menus = tk.Menu(self.root)
        key = f"{theme.MAIN_KEY_NAME}+"
        contents = {
            "World": [("New world...", self.new_world, key + "N"), ("Open...", self.open_world, key + "O"), None, ("Save", self.save, key + "S"), ("Save a copy...", self.save_copy, ""), None,
                      ("Check it over", self.check, "F7"), ("Play it", self.play, "F5"), None, ("Close", self.close, "")],
            "Edit": [("Undo", self.undo, key + "Z"), ("Redo", self.redo, key + "Y"), None, ("Rename", self.rename_selected, "F2"), ("Make a copy", self.duplicate, key + "D"), ("Delete", self.delete, "Del")],
            "View": [("All of the chart", self.map.fit, "0"), ("What is chosen", self.show_selected, "F"), ("Closer", lambda: self.map.zoom(1.4), "+"), ("Further off", lambda: self.map.zoom(1 / 1.4), "-"), None],
        }
        for title, entries in contents.items():
            menu = tk.Menu(menus, tearoff=False)
            for entry in entries:
                if entry is None:
                    menu.add_separator()
                else:
                    menu.add_command(label=entry[0], command=entry[1], accelerator=entry[2])
            menus.add_cascade(label=title, menu=menu)
        for name, label in LAYERS:
            menu.add_checkbutton(label=label, variable=self.map.shown[name], command=self.map.redraw)
        self.root.configure(menu=menus)

    def bind_keys(self):
        main = theme.MAIN_KEY
        for keys, command in ((f"<{main}-n>", self.new_world), (f"<{main}-o>", self.open_world), (f"<{main}-s>", self.save), (f"<{main}-z>", self.undo), (f"<{main}-y>", self.redo),
                              (f"<{main}-Shift-Z>", self.redo), (f"<{main}-d>", self.duplicate), ("<F2>", self.rename_selected), ("<F5>", self.play), ("<F7>", self.check)):
            self.root.bind(keys, lambda _, command=command: (command(), "break")[1])
        for tool in self.tools.values():
            self.map.bind(f"<KeyPress-{tool.key}>", lambda _, name=tool.name: self.use_tool(name))
        for keys, command in (("0", self.map.fit), ("f", self.show_selected), ("<plus>", lambda: self.map.zoom(1.4)), ("<equal>", lambda: self.map.zoom(1.4)), ("<minus>", lambda: self.map.zoom(1 / 1.4)),
                              ("<Escape>", self.escape)):
            self.map.bind(keys, lambda _, command=command: command())
        for widget in (self.map, self.tree):
            for name in ("<Delete>", "<BackSpace>"):
                widget.bind(name, lambda _: self.delete_key())
        for name, (dx, dy) in NUDGES.items():
            self.map.bind(f"<{name}>", lambda event, dx=dx, dy=dy: self.nudge(dx, dy, event.state & 0x0001))

    def say(self, text, bad=False):
        self.message.configure(text=text, style="Bad.TLabel" if bad else "TLabel")
        if bad:
            self.root.bell()

    def show_position(self, place):
        self.position.configure(text="" if place is None else f"{place[0]:,.0f} east   {place[1]:,.0f} south")

    def use_tool(self, name):
        finish_editing()
        if self.map.tool is not None:
            self.map.tool.put_down()
        self.map.tool = self.tools[name]
        self.tool_name.set(name)
        self.map.configure(cursor=self.tools[name].cursor)
        if self.chart is not None:
            self.tabs.select(self.chart_tab)
            self.map.redraw()
            self.map.focus_set()
        self.say(self.tools[name].hint)

    def escape(self):
        if self.tool_name.get() != "select":
            self.use_tool("select")
        else:
            self.select(None)

    # Worlds.

    def begin_with(self, document):
        self.document, self.selected = document, None
        self.chart = Chart(document)
        for page in self.pages.values():
            page.destroy()
        self.pages = {"World data": DataTab(self.tabs, self), "Factions": FactionsTab(self.tabs, self), "Check": CheckTab(self.tabs, self)}
        for name, page in self.pages.items():
            self.tabs.add(page, text=name)
        self.tabs.select(self.chart_tab)
        self.tree_labels = None
        self.map.fitted = False
        self.refresh()
        self.root.after_idle(self.map.fit)
        self.say(self.tools["select"].hint)

    def may_leave(self):
        finish_editing()
        if self.document is None or not self.document.dirty:
            return True
        answer = dialogs.save_first(self.root, self.document.world_name)
        return answer is False or answer is True and self.save()

    def open_path(self, path):
        try:
            self.begin_with(WorldDocument.load(path))
        except (WorldDocumentError, KeyError, IndexError, TypeError, ValueError) as error:
            messagebox.showerror("It could not be opened", str(error), parent=self.root)

    def open_world(self):
        if not self.may_leave():
            return
        answer = dialogs.OpenDialog(self.root).ask()
        if answer == "new":
            self.new_world()
        elif answer == "elsewhere":
            path = filedialog.askopenfilename(parent=self.root, title="Open a world", filetypes=[("Mare Liberum worlds", "*.mare")])
            if path:
                self.open_path(path)
        elif answer:
            self.open_path(answer)

    def new_world(self):
        if not self.may_leave():
            return
        choices = dialogs.NewWorldDialog(self.root).ask()
        if choices:
            try:
                self.begin_with(create_world(WORLDS_FOLDER, **choices))
            except (WorldDocumentError, ValueError) as error:
                messagebox.showerror("It could not be made", str(error), parent=self.root)

    def save(self):
        finish_editing()
        if self.document is None:
            return False
        try:
            changed = self.document.save()
        except WorldDocumentError as error:
            messagebox.showerror("It could not be saved", str(error), parent=self.root)
            return False
        self.say(f"Saved. {changed} mission file{' was' if changed == 1 else 's were'} brought up to date with the new names." if changed else "Saved.")
        self.show_state()
        return True

    def save_copy(self):
        finish_editing()
        answer = dialogs.CopyDialog(self.root, self.document).ask() if self.document else None
        if answer:
            try:
                self.document.save_copy(WORLDS_FOLDER, *answer)
                self.say(f"This is now {self.document.world_name}, in the folder {self.document.world_id}.")
            except WorldDocumentError as error:
                messagebox.showerror("It could not be saved", str(error), parent=self.root)
            self.refresh()

    def play(self):
        if self.document is None or not self.save():
            return
        if self.document.folder.parent != WORLDS_FOLDER:
            self.say("The game only finds worlds that are in its own world folder. Save a copy there to play it.", bad=True)
            return
        subprocess.Popen([sys.executable, str(PROJECT_ROOT / "main.py"), self.document.world_id], cwd=PROJECT_ROOT)
        self.say("The game is starting, in a window of its own.")

    def check(self):
        finish_editing()
        if self.document is not None:
            self.tabs.select(self.pages["Check"])
            self.pages["Check"].refresh()

    def close(self):
        if self.may_leave():
            self.root.destroy()

    # Keeping everything up to date.

    def refresh(self):
        self.selected = self.chart.find(self.selected.id) if self.selected is not None else None
        self.map.redraw()
        self.fill_tree()
        self.panel.show(self.selected)
        self.refresh_open_tab()
        self.show_state()

    def tab_changed(self):
        self.say(self.map.tool.hint if self.tabs.select() == str(self.chart_tab) else "")
        self.refresh_open_tab()

    def refresh_open_tab(self):
        page = next((page for page in self.pages.values() if str(page) == self.tabs.select()), None)
        if page is not None:
            page.refresh()

    def show_state(self):
        self.root.title(f"{'*' if self.document.dirty else ''}{self.document.world_name} - Mare Liberum World Editor")
        self.bar_buttons["Undo"].state(["!disabled" if self.document.undo_stack else "disabled"])
        self.bar_buttons["Redo"].state(["!disabled" if self.document.redo_stack else "disabled"])

    def fill_tree(self):
        words = self.search.get().strip().casefold()
        places = {kind: sorted(self.chart.of_kind(kind), key=lambda place: in_counting_order(place.name)) for kind, _ in TREE_GROUPS}
        rows = []
        for kind, title in TREE_GROUPS:
            group = []
            for place in places[kind]:
                harbours = sorted(self.chart.harbours_on(place), key=lambda harbour: in_counting_order(harbour.name)) if kind == "island" else []
                harbours = [harbour for harbour in harbours if words in harbour.name.casefold() or words in place.name.casefold()]
                if words in place.name.casefold() or harbours:
                    group.append((place, harbours))
            rows.append((kind, f"{title} ({len(group)})", group))
        labels = [(kind, title, [(place.id, place.name, [harbour.name for harbour in harbours]) for place, harbours in group]) for kind, title, group in rows]
        if labels != self.tree_labels:
            opened = {place for place, item in self.tree_items.items() if self.tree.item(item, "open")} if self.tree_items else {"island"}
            self.tree.delete(*self.tree.get_children())
            self.tree_labels, self.tree_places, self.tree_items = labels, {}, {}
            for kind, title, group in rows:
                self.tree_items[kind] = self.tree.insert("", "end", text=title, open=kind in opened or bool(words))
                for place, harbours in group:
                    item = self.add_to_tree(self.tree_items[kind], place, place.id in opened or bool(words))
                    for harbour in harbours:
                        self.add_to_tree(item, harbour, False)
        item = self.tree_items.get(self.selected.id, "") if self.selected is not None else ""
        if item and self.tree.selection() != (item,):
            self.tree.selection_set(item)
            self.tree.see(item)
        elif not item and self.tree.selection():
            self.tree.selection_set(())

    def add_to_tree(self, parent, place, is_open):
        item = self.tree.insert(parent, "end", text=place.name, open=is_open)
        self.tree_places[item], self.tree_items[place.id] = place.id, item
        return item

    def pick_from_tree(self):
        chosen = self.tree_places.get(next(iter(self.tree.selection()), ""))
        if chosen is not None and (self.selected is None or chosen != self.selected.id):
            self.select(chosen, show=True)

    def select(self, place_id, show=False):
        finish_editing()
        self.selected = self.chart.find(place_id) if place_id is not None else None
        if show and self.selected is not None:
            self.tabs.select(self.chart_tab)
            if not self.map.can_see(self.selected):
                self.map.centre_on(self.selected, closer=False)
        self.map.redraw()
        self.fill_tree()
        self.panel.show(self.selected)

    def show_selected(self):
        if self.selected is not None:
            self.map.centre_on(self.selected)

    def show_harbour(self, name):
        self.select(("harbour", (name,)), show=True)

    # Changes. All of them can be undone, and none of them is half done if it goes wrong.

    @property
    def objects(self):
        return self.document.objects

    def look(self, path, blank=None):
        """The value at a path, or blank if there is nothing there."""
        try:
            return self.document.get(path)
        except (KeyError, IndexError, TypeError):
            return blank

    def finish_editing(self):
        finish_editing()

    def attempt(self, callback):
        """Run a change. Returns (whether it worked, what it returned), and says what was wrong if it didn't."""
        try:
            return True, callback()
        except (ValueError, WorldDocumentError) as error:
            self.say(str(error), bad=True)
        except (KeyError, IndexError, TypeError, AttributeError, ArithmeticError) as error:
            self.say(f"The chart can't be drawn with that, so nothing was changed. ({type(error).__name__}: {error})", bad=True)
        self.chart.refresh()
        self.refresh()
        return False, None

    def change(self, action, *arguments, naming=False, keep=False):
        """One of the chart's own changes, with the place it was about selected afterwards."""
        finish_editing()
        before = self.selected
        worked, place = self.attempt(lambda: self.chart.change(action, *arguments))
        if not worked:
            return None
        self.selected = self.chart.same_place(before) if keep and before is not None else None if keep else place
        self.say("")
        self.refresh()
        if naming and place is not None:
            self.panel.begin_naming()
        return place

    def change_data(self, callback):
        """A change that doesn't go by way of the chart. It is only kept if the chart can still be drawn."""
        def run():
            callback()
            self.chart.refresh()
        worked, _ = self.attempt(lambda: self.document.change(run))
        if worked:
            self.say("")
            self.refresh()
        return worked

    def put(self, path, value):
        """Change one part of the world. None takes it out."""
        old, short_name_of = self.look(path), catalogue.look_up("short names", path)

        def run():
            if value is None:
                self.take_out(path)
            elif catalogue.look_up("names", path) and isinstance(old, str) and old and old != value:
                rename_everywhere(self.document, old, acceptable_name(value, self.chart.all_names()))
            else:
                holder = self.objects
                for part in path[:-1]:
                    holder = holder.setdefault(part, {}) if isinstance(holder, dict) else holder[part]
                holder[path[-1]] = value
                if short_name_of:
                    catalogue.rename_references(self.objects, short_name_of, old, value)
        return self.change_data(run)

    def take_out(self, path):
        holder = self.look(path[:-1], {})
        if path[-1] in holder:
            del holder[path[-1]]
            if not holder and len(path) > 2:
                self.take_out(path[:-1])

    def told_about(self, old, new):
        count = missions_that_mention(self.document.missions_folder, old)
        where = f" The {count} mission files that mention it will be changed when you save." if count > 1 else " The mission that mentions it will be changed when you save." if count else ""
        self.say(f"{old} is called {new} from now on, everywhere.{where}")

    def rename(self, place, name):
        old = place.name
        if " ".join(name.split()) == old:
            return
        renamed = self.change(self.chart.rename, place, name)
        if renamed is not None:
            self.told_about(old, renamed.name)

    def rename_key(self, path, old, new):
        source = catalogue.look_up("tables", path)

        def run():
            if source in catalogue.MENTIONED_IN_PROSE and new not in catalogue.choices(self.objects, source):
                rename_everywhere(self.document, old, acceptable_name(new, self.chart.all_names()))
            elif source and source not in catalogue.MENTIONED_IN_PROSE:
                catalogue.rename_references(self.objects, source, old, new)
            else:
                table = self.document.get(path)
                entries = [(new if key == old else key, value) for key, value in table.items()]
                table.clear()
                table.update(entries)
        return self.change_data(run)

    def duplicate(self):
        if self.selected is not None:
            self.change(self.chart.duplicate, self.selected, naming=True)

    def delete(self):
        if self.selected is None:
            return
        finish_editing()
        place, harbours = self.selected, self.chart.harbours_on(self.selected) if self.selected.kind == "island" else []
        if harbours and not messagebox.askyesno("Delete", f"{place.name} has {len(harbours)} harbour{'s' if len(harbours) > 1 else ''} on it. Delete all of it?", parent=self.root):
            return
        mentioned = missions_that_mention(self.document.missions_folder, place.name)
        undone = len(self.document.undo_stack)
        self.change(self.chart.delete, place)
        if len(self.document.undo_stack) != undone:
            self.say(f"{place.name} has gone." + (f" {mentioned} mission file{'s' if mentioned > 1 else ''} still mention{'' if mentioned > 1 else 's'} it." if mentioned else ""))

    def delete_key(self):
        if self.tool_name.get() == "coast":
            self.tools["coast"].remove_point()
        else:
            self.delete()

    def nudge(self, dx, dy, far):
        if self.selected is not None and self.selected.kind != "harbour":
            step = (100.0 if far else 10.0)
            self.change(self.chart.move, self.selected, dx * step, dy * step)
            self.map.focus_set()

    def scatter(self, count):
        self.change(self.chart.scatter_islands, count)

    def step_through(self, step):
        finish_editing()
        if self.document is not None and step():
            self.chart.refresh()
            self.selected = self.chart.after_undoing(self.selected) if self.selected is not None else None
            self.refresh()

    def undo(self):
        self.step_through(lambda: self.document.undo())

    def redo(self):
        self.step_through(lambda: self.document.redo())

    # Names, typed straight onto the chart or into the list.

    def rename_selected(self):
        if self.selected is None:
            return
        item = self.tree_items.get(self.selected.id, "")
        box = self.tree.bbox(item) if item and self.root.focus_get() is self.tree else ""
        if box:
            self.type_name(self.tree, self.selected, box[0] + 20, box[1], max(140, box[2] - 20))
        else:
            self.tabs.select(self.chart_tab)
            self.panel.begin_naming()

    def rename_on_the_chart(self, place, x, y):
        self.type_name(self.map, place, max(4, x - 90), max(4, y - 14), 190)

    def rename_in_tree(self, event):
        item = self.tree.identify_row(event.y)
        if item not in self.tree_places or "indicator" in self.tree.identify_element(event.x, event.y):
            return None
        self.select(self.tree_places[item])
        self.rename_selected()
        return "break"

    def type_name(self, parent, place, x, y, width):
        """An entry laid over the old name. Return or a click elsewhere keeps what was typed, and Escape doesn't."""
        if self.name_entry is not None:
            self.name_entry.destroy()
        entry = self.name_entry = ttk.Entry(parent)
        entry.insert(0, place.name)
        entry.selection_range(0, "end")
        entry.place(x=x, y=y, width=width)

        def leave(keep):
            if self.name_entry is entry:
                self.name_entry, name = None, entry.get()
                entry.destroy()
                if keep:
                    self.rename(place, name)
        entry.bind("<Return>", lambda _: leave(True))
        entry.bind("<FocusOut>", lambda _: leave(True))
        entry.bind("<Escape>", lambda _: leave(False))
        entry.focus_set()

    def show_menu_for(self, place, event, where):
        menu = tk.Menu(self.root, tearoff=False)
        if place is not None:
            self.select(place.id)
            menu.add_command(label=f"Rename {place.name}", command=lambda: self.rename_on_the_chart(place, event.x, event.y))
            if place.outline:
                menu.add_command(label="Move its coast", command=lambda: self.use_tool("coast"))
            if place.kind == "harbour":
                menu.add_command(label="Begin the voyage here", command=lambda: self.change(self.chart.start_voyage_at, place.name))
            menu.add_command(label="Make a copy", command=self.duplicate)
            menu.add_command(label="Delete", command=self.delete)
            menu.add_separator()
        for label, action in (("Island here", self.chart.add_island_at), ("Harbour on the nearest coast", self.chart.add_harbour), ("Reef here", self.chart.add_reef),
                              ("Wreck here", self.chart.add_wreck), ("Treasure isle here", self.chart.add_treasure), ("Region here", self.chart.add_region)):
            menu.add_command(label=label, command=lambda action=action: self.change(action, *where, naming=True))
        menu.tk_popup(event.x_root, event.y_root)

    # Data and factions.

    def open_data(self, path):
        finish_editing()
        self.tabs.select(self.pages["World data"])
        self.pages["World data"].open(tuple(path))

    def edit_as_text(self, path):
        finish_editing()
        answer = dialogs.TextDialog(self.root, path, self.look(path)).ask()
        if answer is not None:
            value = answer[0]

            def run():
                self.document.get(path[:-1])[path[-1]] = value
            self.change_data(run)

    def ask_for_name(self, title, words, initial="", known=None):
        return dialogs.NameDialog(self.root, title, words, initial, known).ask()

    def new_faction(self):
        answer = dialogs.FactionDialog(self.root, list(self.objects["FACTION_NAMES"])).ask()
        if answer:
            name, like = answer
            if self.change_data(lambda: factions.add_faction(self.objects, self.faction_name(name), like)):
                self.pages["Factions"].open(" ".join(name.split()))

    def faction_name(self, name):
        return acceptable_name(name, {*self.objects["FACTION_NAMES"], *self.chart.all_names()})

    def rename_faction(self, name):
        new = self.ask_for_name("Rename", f"Call {name}:", name)
        if new:
            self.rename_faction_to(name, new)

    def rename_faction_to(self, old, new):
        new = " ".join(new.split())
        if new == old:
            return
        self.pages["Factions"].chosen = new
        if self.change_data(lambda: rename_everywhere(self.document, old, self.faction_name(new))):
            self.told_about(old, new)
        else:
            self.pages["Factions"].open(old)

    def remove_faction(self, name):
        others = [other for other in self.objects["FACTION_NAMES"] if other != name]
        answer = dialogs.FactionDialog(self.root, others, leaving=name).ask() if others else None
        if answer:
            self.change_data(lambda: factions.delete_faction(self.objects, name, answer[1]))

    def set_membership(self, key, name, member):
        members = self.look((factions.SETTINGS, key), [])
        self.put((factions.SETTINGS, key), [*members, name] if member else [other for other in members if other != name])

    def set_faction_role(self, key, name, yes):
        if yes:
            self.put((factions.SETTINGS, key), name)
        else:
            self.say("Somebody has to be. Tick it for another faction instead.", bad=True)
            self.refresh()


class CheckTab(ttk.Frame):
    """Everything that the editor can see is wrong, and a way of asking the game as well."""

    def __init__(self, parent, desk):
        super().__init__(parent, padding=14)
        self.desk, self.problems = desk, []
        row = ttk.Frame(self)
        row.pack(fill="x", pady=(0, 8))
        self.words = ttk.Label(row, style="Heading.TLabel")
        self.words.pack(side="left")
        ttk.Button(row, text="Save it, and have the game read it", command=self.ask_the_game).pack(side="right")
        self.list = ttk.Treeview(self, show="tree", selectmode="browse")
        self.list.pack(fill="both", expand=True)
        self.list.tag_configure("serious", foreground=theme.MAGENTA)
        self.list.bind("<Double-Button-1>", lambda _: self.go())
        self.list.bind("<Return>", lambda _: self.go())
        ttk.Label(self, text="Double-click on a line to go there.", style="Help.TLabel").pack(anchor="w", pady=6)
        self.answer = theme.text_box(self, height=9, state="disabled", font="TkFixedFont")

    def refresh(self):
        self.problems = checks.look_over(self.desk.chart)
        self.list.delete(*self.list.get_children())
        for index, problem in enumerate(self.problems):
            self.list.insert("", "end", str(index), text=problem.text, tags=("serious",) if problem.serious else ())
        serious = sum(problem.serious for problem in self.problems)
        self.words.configure(text="Nothing is wrong that can be seen from here." if not self.problems else
                             f"{len(self.problems)} thing{'s' if len(self.problems) > 1 else ''} to look at" + (f", {serious} of them serious" if serious else ""))

    def go(self):
        chosen = self.list.selection()
        if chosen:
            problem = self.problems[int(chosen[0])]
            if problem.on_chart:
                self.desk.select(problem.where, show=True)
            elif problem.where:
                self.desk.open_data(problem.where)

    def ask_the_game(self):
        if not self.desk.save():
            return
        self.say("Reading the world and its missions...")
        self.update_idletasks()
        self.say(checks.ask_the_game(self.desk.document))

    def say(self, text):
        self.answer.pack(fill="x")
        self.answer.configure(state="normal")
        self.answer.delete("1.0", "end")
        self.answer.insert("1.0", text)
        self.answer.configure(state="disabled")


def run_editor(path=None):
    root = tk.Tk()
    window = EditorWindow(root)
    if path is not None:
        window.open_path(Path(path))
    if window.document is None:
        root.update()
        window.open_world()
    if window.document is None:
        root.destroy()
        return
    root.mainloop()
