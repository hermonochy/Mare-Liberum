"""Editors for one value at a time, and the form that lines them up.

An editor shows a value and hands back a new one when the person has finished with it. It knows nothing about the world.
"""
import tkinter as tk
from dataclasses import replace
from tkinter import colorchooser, ttk

from . import catalogue, theme

AS_USUAL = "(as usual)"
LONGEST_BOX = 18


def hex_colour(colour):
    return "#{:02x}{:02x}{:02x}".format(*(int(part) for part in colour[:3]))


def read_number(text, field=None, whole=False):
    try:
        number = float(text.strip().replace(",", ""))
    except ValueError:
        raise ValueError(f"{text.strip() or 'Nothing'} is not a number.") from None
    if number != number or number in (float("inf"), float("-inf")):
        raise ValueError("That is not a number that the game can use.")
    if field is not None and field.low is not None and number < field.low:
        raise ValueError(f"It can't be less than {field.low:g}.")
    if field is not None and field.high is not None and number > field.high:
        raise ValueError(f"It can't be more than {field.high:g}.")
    return int(number) if whole and number == int(number) else number


def write_number(number):
    return str(int(number)) if float(number) == int(number) else f"{round(number, 4):g}" if abs(number) < 1000 else str(round(number, 1))


class Editor(ttk.Frame):
    """The editor in use, if any, is Editor.active, so that what is half typed can be kept before the form goes away."""

    active = None

    def __init__(self, parent, form, field, path, commit, wide=False):
        super().__init__(parent)
        self.form, self.field, self.path, self.on_commit, self.wide = form, field, path, commit, wide
        self.shown = None
        self.build()

    def build(self):
        raise NotImplementedError

    def display(self, value):
        raise NotImplementedError

    def read(self):
        raise NotImplementedError

    def show(self, value):
        self.shown = value
        self.display(value)

    def follow(self, widget):
        """Keep what is typed here when the person moves on, or presses Return."""
        widget.bind("<FocusIn>", lambda _: setattr(Editor, "active", self), add=True)
        widget.bind("<FocusOut>", lambda _: self.finish(), add=True)

    def finish(self):
        if Editor.active is self:
            Editor.active = None
        if self.winfo_exists():
            self.commit()

    def commit(self, _=None):
        try:
            value = self.read()
        except ValueError as error:
            self.form.desk.say(str(error), bad=True)
            self.display(self.shown)
            return
        if value != self.shown or type(value) is not type(self.shown):
            self.shown = value
            self.on_commit(value)

    def choices(self):
        return catalogue.choices(self.form.desk.objects, self.field.source)


def finish_editing():
    """Keep whatever is half typed. Anything that is about to change the page calls this first."""
    if Editor.active is not None:
        Editor.active.finish()


class TextEditor(Editor):
    def build(self):
        self.variable = tk.StringVar(self)
        self.entry = ttk.Entry(self, textvariable=self.variable, width=(12 if self.wide else 9) if self.field.kind == "number" else 48 if self.wide else 24)
        stretch = self.field.kind != "number" and not self.wide
        self.entry.pack(fill="x" if stretch else "none", expand=stretch, anchor="w")
        self.entry.bind("<Return>", self.commit)
        self.entry.bind("<Escape>", lambda _: self.display(self.shown))
        self.follow(self.entry)

    def display(self, value):
        self.variable.set("" if value is None else str(value))

    def read(self):
        return self.variable.get().strip()


class NumberEditor(TextEditor):
    def build(self):
        super().build()
        self.entry.bind("<Up>", lambda _: self.step(1))
        self.entry.bind("<Down>", lambda _: self.step(-1))

    def display(self, value):
        self.variable.set(write_number(value or 0))

    def read(self):
        if self.variable.get() == write_number(self.shown or 0):
            return self.shown
        return read_number(self.variable.get(), self.field, whole=True)

    def step(self, amount):
        try:
            number = read_number(self.variable.get(), None, whole=True)
            self.variable.set(write_number(read_number(str(number + amount * (1 if isinstance(number, int) else 0.1)), self.field)))
        except ValueError:
            pass
        return "break"


class LongEditor(Editor):
    def build(self):
        self.box = theme.text_box(self, height=3, width=30)
        self.box.pack(fill="both", expand=True)
        self.box.bind(f"<{theme.MAIN_KEY}-Return>", lambda _: (self.commit(), "break")[1])
        self.box.bind("<Tab>", lambda event: (event.widget.tk_focusNext().focus_set(), "break")[1])
        self.box.bind("<Escape>", lambda _: self.display(self.shown))
        self.box.bind("<Configure>", lambda _: self.fit(), add=True)
        self.box.bind("<KeyRelease>", lambda _: self.fit(), add=True)
        self.follow(self.box)

    def fit(self):
        lines = self.box.count("1.0", "end", "displaylines")
        lines = lines[0] if isinstance(lines, tuple) else lines
        height = max(2, min(LONGEST_BOX, lines or 1))
        if int(self.box.cget("height")) != height:
            self.box.configure(height=height)

    def display(self, value):
        self.box.delete("1.0", "end")
        self.box.insert("1.0", self.as_text(value))
        self.box.edit_reset()
        self.winfo_toplevel().after_idle(lambda: self.winfo_exists() and self.fit())

    def as_text(self, value):
        return value or ""

    def read(self):
        return self.box.get("1.0", "end-1c").rstrip("\n")


class LinesEditor(LongEditor):
    def build(self):
        super().build()
        ttk.Label(self, text="One on each line.", style="Help.TLabel").pack(anchor="w")

    def as_text(self, value):
        return "\n".join(line.replace("\n", "\\n") for line in value or [])

    def read(self):
        return [line.strip().replace("\\n", "\n") for line in super().read().split("\n") if line.strip()]


class FlagEditor(Editor):
    def build(self):
        self.variable = tk.BooleanVar(self)
        ttk.Checkbutton(self, variable=self.variable, command=self.commit).pack(anchor="w")

    def display(self, value):
        self.variable.set(bool(value))

    def read(self):
        return self.variable.get()


class ChoiceEditor(Editor):
    """A list to choose from. A value that isn't in the list is still shown, so that it can be put right."""

    def build(self):
        self.variable = tk.StringVar(self)
        self.free = self.field.source == "region"
        self.box = ttk.Combobox(self, textvariable=self.variable, state="normal" if self.free else "readonly", width=46 if self.wide else 24, height=18, postcommand=self.fill)
        self.box.pack(fill="none" if self.wide else "x", expand=not self.wide, anchor="w")
        self.box.bind("<<ComboboxSelected>>", self.picked)
        if self.free:
            self.box.bind("<Return>", self.commit)
        self.follow(self.box)

    def words(self):
        described = self.field.source in {"harbour kind"}
        words = {value: f"{value.capitalize()}: {label[0].lower()}{label[1:]}" if described else str(label) for value, label in self.choices().items()}
        return {"": AS_USUAL, **words} if self.field.source in {"harbour kind", "picture", "terrain"} else words

    def fill(self):
        self.box.configure(values=list(self.words().values()))

    def display(self, value):
        words = self.words()
        self.variable.set(words[value] if value in words else f"{value} (not in this world)" if value and not self.free else value or "")

    def read(self):
        text = self.variable.get().strip()
        return next((value for value, words in self.words().items() if words == text), text if self.free else self.shown)

    def picked(self, _):
        self.box.selection_clear()
        self.commit()


class PicksEditor(Editor):
    """Any number of things out of a list, as ticks."""

    def build(self):
        self.marks = {}
        self.grid_frame = ttk.Frame(self)
        self.grid_frame.pack(fill="x", anchor="w")

    def display(self, value):
        words = self.choices()
        values = [*words, *(name for name in value or [] if name not in words)]
        if list(self.marks) != values:
            for child in self.grid_frame.winfo_children():
                child.destroy()
            longest = max((len(str(words.get(name, name))) for name in values), default=0)
            columns = (4 if longest < 20 else 3 if longest < 26 else 1) if self.wide else (2 if longest < 21 else 1)
            self.marks = {name: tk.BooleanVar(self) for name in values}
            for index, name in enumerate(values):
                label = words.get(name, f"{name} (not in this world)")
                label = f"{name.capitalize()}: {label[0].lower()}{label[1:]}" if self.field.source == "attribute" else label
                ttk.Checkbutton(self.grid_frame, text=label, variable=self.marks[name], command=self.commit).grid(row=index // columns, column=index % columns, sticky="w", padx=(0, 14))
        for name, mark in self.marks.items():
            mark.set(name in (value or []))

    def read(self):
        kept = [name for name in self.shown or [] if self.marks[name].get()]
        chosen = kept + [name for name, mark in self.marks.items() if mark.get() and name not in kept]
        return chosen if chosen or self.shown is not None else None


class PickMenuEditor(Editor):
    """The same as the ticks, folded up into a button, for a row of a table."""

    def build(self):
        self.button = ttk.Menubutton(self, width=40)
        self.button.pack(anchor="w")
        self.menu = tk.Menu(self.button, tearoff=False)
        self.button.configure(menu=self.menu)

    def display(self, value):
        words = self.choices()
        self.marks = {name: tk.BooleanVar(self, name in (value or [])) for name in [*words, *(name for name in value or [] if name not in words)]}
        self.menu.delete(0, "end")
        for index, (name, mark) in enumerate(self.marks.items()):
            self.menu.add_checkbutton(label=name.capitalize() if self.field.source == "attribute" else words.get(name, name), variable=mark, command=self.commit, columnbreak=index and index % 20 == 0)
        text = ", ".join(value or []) or ("all of them" if value is None else "none")
        self.button.configure(text=text if len(text) < 46 else f"{text[:43]}...")

    read = PicksEditor.read


class ColourEditor(Editor):
    def build(self):
        self.swatch = tk.Label(self, width=5, relief="flat", highlightthickness=1, highlightbackground=theme.RULE, cursor="hand2")
        self.swatch.pack(side="left", padx=(0, 6), ipady=2)
        self.swatch.bind("<Button-1>", lambda _: self.choose())
        self.variable = tk.StringVar(self)
        entry = ttk.Entry(self, textvariable=self.variable, width=9)
        entry.pack(side="left")
        entry.bind("<Return>", self.commit)
        self.follow(entry)

    def display(self, value):
        self.swatch.configure(background=hex_colour(value))
        self.variable.set(hex_colour(value))

    def read(self):
        text = self.variable.get().strip().lstrip("#")
        if len(text) != 6 or any(letter not in "0123456789abcdefABCDEF" for letter in text):
            raise ValueError("A colour is written like #a8cfe0. Click on the patch to pick one instead.")
        return [int(text[place:place + 2], 16) for place in (0, 2, 4)]

    def choose(self):
        chosen = colorchooser.askcolor(hex_colour(self.shown), parent=self)[1]
        if chosen:
            self.variable.set(chosen)
            self.commit()


class RowEditor(Editor):
    """Several small values side by side: a pair of numbers, or a row out of a table."""

    def build(self):
        self.parts = []

    def display(self, value):
        if len(self.parts) != len(value):
            for child in self.winfo_children():
                child.destroy()
            self.parts = []
            titles = catalogue.look_up("columns", self.path) or ()
            for index, part in enumerate(value):
                cell = ttk.Frame(self)
                cell.grid(row=0, column=index, sticky="w", padx=(0, 10))
                if index < len(titles):
                    ttk.Label(cell, text=titles[index], style="Help.TLabel").pack(anchor="w")
                editor = make_cell(cell, self.form, (*self.path, index), part, lambda part, index=index: self.part_changed(index, part))
                editor.pack(anchor="w")
                self.parts.append(editor)
        for editor, part in zip(self.parts, value):
            editor.show(part)

    def read(self):
        return self.shown

    def part_changed(self, index, part):
        value = list(self.shown)
        value[index] = part
        self.on_commit(value)
        self.shown = value


class RowsEditor(Editor):
    """A short table that can be made longer and shorter."""

    def build(self):
        self.table = ttk.Frame(self)
        self.table.pack(anchor="w")
        ttk.Button(self, text="Add another", style="Small.TButton", command=self.add).pack(anchor="w", pady=(4, 0))
        self.rows = []

    def display(self, value):
        shape = [len(row) if isinstance(row, list) else 1 for row in value]
        if shape != [shape for shape, _ in self.rows]:
            for child in self.table.winfo_children():
                child.destroy()
            self.rows = []
            titles = catalogue.look_up("columns", (*self.path, 0)) or (("East", "South") if shape and shape[0] == 2 and self.field.kind == "rows" else ())
            for column, title in enumerate(titles):
                ttk.Label(self.table, text=title, style="Help.TLabel").grid(row=0, column=column, sticky="w")
            for index, row in enumerate(value):
                self.rows.append((shape[index], self.build_row(index, row)))
        for (_, editors), row in zip(self.rows, value):
            for editor, part in zip(editors, self.parts_of(row)):
                editor.show(part)

    def build_row(self, index, row):
        editors = []
        for column, part in enumerate(self.parts_of(row)):
            editor = make_cell(self.table, self.form, self.part_path(index, column), part, lambda part, index=index, column=column: self.part_changed(index, column, part))
            editor.grid(row=index + 1, column=column, sticky="w", padx=(0, 8), pady=1)
            editors.append(editor)
        ttk.Button(self.table, text="Remove", style="Small.TButton", command=lambda: self.remove(index)).grid(row=index + 1, column=len(editors), sticky="w")
        return editors

    def parts_of(self, row):
        return row

    def part_path(self, index, column):
        return (*self.path, index, column)

    def read(self):
        return self.shown

    def hand_over(self, value):
        self.on_commit(value)
        if self.winfo_exists():
            self.show(value)

    def part_changed(self, index, column, part):
        value = [list(row) for row in self.shown]
        value[index][column] = part
        self.hand_over(value)

    def add(self):
        row = self.shown[-1] if self.shown else catalogue.blank_entry(self.form.desk.objects, (*self.path, 0)) or [0.0, 0.0]
        self.hand_over([*self.shown, list(row) if isinstance(row, list) else row])

    def remove(self, index):
        finish_editing()
        self.hand_over([row for position, row in enumerate(self.shown) if position != index])


class ColoursEditor(RowsEditor):
    """A list of colours. Each row is one colour."""

    def parts_of(self, row):
        return [row]

    def part_path(self, index, column):
        return (*self.path, index)

    def part_changed(self, index, column, part):
        self.hand_over([part if position == index else row for position, row in enumerate(self.shown)])

    def add(self):
        self.hand_over([*self.shown, list(self.shown[-1]) if self.shown else [120, 110, 90]])


EDITORS = {
    "text": TextEditor, "number": NumberEditor, "long": LongEditor, "lines": LinesEditor, "flag": FlagEditor, "choice": ChoiceEditor, "picks": PicksEditor,
    "pick menu": PickMenuEditor, "colour": ColourEditor, "colours": ColoursEditor, "numbers": RowEditor, "row": RowEditor, "rows": RowsEditor,
}
TALL = {"long", "lines", "picks", "rows", "colours"}


def make_editor(parent, form, field, path, commit, wide=False):
    return EDITORS[field.kind](parent, form, field, path, commit, wide)


def make_cell(parent, form, path, value, commit):
    """An editor for one value in a row of them."""
    field = catalogue.field_for(path, value) or catalogue.TEXT
    return make_editor(parent, form, replace(field, kind="pick menu") if field.kind == "picks" else field, path, commit)


class Form(ttk.Frame):
    """Labels down the side and editors beside them. Every row knows where its value comes from, so the form can be brought up to date."""

    def __init__(self, parent, desk, wide=False):
        super().__init__(parent)
        self.desk, self.wide, self.rows, self.line = desk, wide, [], 0
        self.columnconfigure(1, weight=1)

    def heading(self, text, help=""):
        ttk.Label(self, text=text, style="Heading.TLabel", wraplength=640 if self.wide else 300).grid(row=self.line, column=0, columnspan=3, sticky="w", pady=(14 if self.line else 0, 2))
        self.line += 1
        if help:
            self.note(help)

    def note(self, text):
        label = ttk.Label(self, text=text, style="Help.TLabel", wraplength=640 if self.wide else 290, justify="left")
        label.grid(row=self.line, column=0, columnspan=3, sticky="w", pady=(0, 4))
        self.line += 1
        return label

    def add(self, label, field, get, commit, path=(), help=None, remove=None):
        help = field.help if help is None else help
        above = not self.wide and field.kind in TALL
        ttk.Label(self, text=label, wraplength=230 if self.wide else 120, justify="left").grid(row=self.line, column=0, columnspan=2 if above else 1, sticky="nw", padx=(0, 12), pady=(7, 0))
        self.line += above
        editor = make_editor(self, self, field, path, commit, self.wide)
        editor.grid(row=self.line, column=0 if above else 1, columnspan=2 if above else 1, sticky="ew", pady=3)
        if remove:
            ttk.Button(self, text="Remove", style="Small.TButton", command=remove).grid(row=self.line, column=2, sticky="ne", padx=(6, 0), pady=5)
        self.line += 1
        if help:
            ttk.Label(self, text=help, style="Help.TLabel", wraplength=520 if self.wide else 280 if above else 180, justify="left").grid(
                row=self.line, column=0 if above else 1, columnspan=2, sticky="w", pady=(0, 3))
            self.line += 1
        self.rows.append((editor, get))
        editor.show(get())
        return editor

    def value(self, path, label=None, blank=None, optional=False, remove=None, help=None):
        """A row for a part of the world. blank is shown when there is none, and an optional part is taken out again when it is blank."""
        def get():
            return self.desk.look(path, blank)

        def commit(value):
            self.desk.put(path, None if optional and value == blank else value)
        field = catalogue.field_for(path, get()) or catalogue.Field("text")
        return self.add(catalogue.title_of(path) if label is None else label, field, get, commit, path, help, remove)

    def link(self, label, path, words=""):
        ttk.Label(self, text=label, wraplength=230 if self.wide else 120, justify="left").grid(row=self.line, column=0, sticky="w", padx=(0, 12), pady=3)
        ttk.Button(self, text=f"{words or 'Open'}  >", style="Link.TButton", command=lambda: self.desk.open_data(path)).grid(row=self.line, column=1, sticky="w", pady=2)
        self.line += 1

    def buttons(self, *entries):
        row = ttk.Frame(self)
        row.grid(row=self.line, column=0, columnspan=3, sticky="ew", pady=(4, 2))
        per_line = 6 if self.wide else 3
        for index, (text, command) in enumerate(entries):
            row.columnconfigure(index % per_line, weight=0 if self.wide or len(entries) < 3 else 1)
            ttk.Button(row, text=text, style="Small.TButton", command=command).grid(row=index // per_line, column=index % per_line, sticky="ew", padx=(0, 4), pady=2)
        self.line += 1

    def refresh(self):
        for editor, get in self.rows:
            editor.show(get())
