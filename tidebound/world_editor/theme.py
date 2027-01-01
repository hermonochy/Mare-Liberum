"""How the editor looks: the buff, blue and magenta of a printed sea chart."""
import sys
import tkinter as tk
from tkinter import font, ttk

PAPER, SHEET, RULE = "#f2ecdd", "#fcf9f1", "#d3c9b1"
INK, FADED = "#22303c", "#6d7478"
MAGENTA, MAGENTA_PALE = "#a3245f", "#f0d9e2"
DEEP, SHALLOW = "#d5e6ee", "#a8cfe0"
LAND, LAND_EDGE, ISLE, ABSENT = "#ecd798", "#8a7440", "#d8dfa4", "#dfe0d2"
IS_MAC = sys.platform == "darwin"
MAIN_KEY = "Command" if IS_MAC else "Control"
MAIN_KEY_NAME = "Cmd" if IS_MAC else "Ctrl"
FONTS, MARKS = {}, {}  # Tk forgets a font or a picture as soon as nothing in Python holds on to it.
TICK = ((4, 8), (5, 9), (6, 10), (7, 9), (8, 8), (9, 7), (10, 6), (11, 5))


def apply(root):
    base = font.nametofont("TkDefaultFont")
    family, size = base.actual("family"), abs(base.actual("size")) or 10
    for name, style in {"Heading": {"size": size + 1, "weight": "bold"}, "Title": {"size": size + 5, "weight": "bold"}, "Small": {"size": max(8, size - 1)},
                        "Chart": {"size": max(8, size - 1)}, "ChartBold": {"size": max(8, size - 1), "weight": "bold"}, "Sea": {"size": size + 3, "slant": "italic"}}.items():
        FONTS[name] = font.Font(root, name=name, family=family, **style)
    root.configure(background=PAPER)
    root.option_add("*TCombobox*Listbox.background", SHEET)
    root.option_add("*TCombobox*Listbox.foreground", INK)
    root.option_add("*TCombobox*Listbox.selectBackground", MAGENTA)
    root.option_add("*TCombobox*Listbox.selectForeground", SHEET)
    root.option_add("*TCombobox*Listbox.font", "TkDefaultFont")
    for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        root.unbind_class("TCombobox", event)

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=PAPER, foreground=INK, bordercolor=RULE, lightcolor=PAPER, darkcolor=PAPER, troughcolor=PAPER, focuscolor=MAGENTA, font="TkDefaultFont")
    style.map(".", foreground=[("disabled", "#a9a594")])
    style.configure("Sheet.TFrame", background=SHEET)
    style.configure("Bar.TFrame", background=INK)
    style.configure("Bar.TLabel", background=INK, foreground=PAPER)
    style.configure("Title.TLabel", font="Title")
    style.configure("Heading.TLabel", font="Heading", foreground=INK)
    style.configure("Help.TLabel", font="Small", foreground=FADED)
    style.configure("Bad.TLabel", foreground=MAGENTA)
    style.configure("TButton", background=SHEET, bordercolor=RULE, padding=(9, 4), relief="solid", width=0, anchor="center")
    style.map("TButton", background=[("disabled", PAPER), ("pressed", MAGENTA_PALE), ("active", MAGENTA_PALE)], bordercolor=[("focus", MAGENTA), ("active", MAGENTA)])
    style.configure("Main.TButton", background=MAGENTA, foreground=SHEET, bordercolor=MAGENTA)
    style.map("Main.TButton", background=[("disabled", RULE), ("pressed", INK), ("active", "#86194c")], foreground=[("disabled", SHEET)])
    style.configure("Small.TButton", padding=(6, 1), font="Small")
    style.configure("Link.TButton", relief="flat", background=PAPER, foreground=MAGENTA, bordercolor=PAPER, padding=(2, 1), anchor="w")
    style.map("Link.TButton", background=[("active", MAGENTA_PALE)])
    style.configure("Tool.TRadiobutton", background=INK, foreground=PAPER, padding=(10, 6), relief="flat", bordercolor=INK, lightcolor=INK, darkcolor=INK)
    style.map("Tool.TRadiobutton", background=[("selected", MAGENTA), ("active", "#3a4b5a")], foreground=[("selected", SHEET)])
    style.layout("Tool.TRadiobutton", style.layout("Toolbutton"))
    style.configure("Bar.TButton", relief="flat", background=INK, foreground=PAPER, bordercolor=INK, lightcolor=INK, darkcolor=INK, padding=(10, 6))
    style.map("Bar.TButton", background=[("disabled", INK), ("active", "#3a4b5a")], foreground=[("disabled", "#62707c")], bordercolor=[("active", "#3a4b5a")])
    style.configure("TEntry", fieldbackground=SHEET, bordercolor=RULE, padding=4, insertcolor=INK, selectbackground=MAGENTA, selectforeground=SHEET)
    style.map("TEntry", bordercolor=[("focus", MAGENTA)])
    style.configure("TMenubutton", background=SHEET, bordercolor=RULE, arrowcolor=INK, padding=(6, 4), relief="solid")
    style.map("TMenubutton", background=[("active", MAGENTA_PALE)])
    style.configure("TCombobox", fieldbackground=SHEET, background=SHEET, bordercolor=RULE, arrowcolor=INK, padding=3, selectbackground=SHEET, selectforeground=INK)
    style.map("TCombobox", fieldbackground=[("readonly", SHEET)], bordercolor=[("focus", MAGENTA)], selectbackground=[("readonly", SHEET)], selectforeground=[("readonly", INK)])
    style.configure("TCheckbutton", padding=(0, 2))
    style.map("TCheckbutton", background=[("active", PAPER)])
    draw_tick_boxes(style)
    style.configure("TNotebook", background=PAPER, bordercolor=RULE, tabmargins=(8, 6, 8, 0))
    style.configure("TNotebook.Tab", background=PAPER, foreground=FADED, padding=(16, 6), bordercolor=RULE)
    style.map("TNotebook.Tab", background=[("selected", SHEET)], foreground=[("selected", INK)], padding=[("selected", (16, 6))], expand=[("selected", (0, 0, 0, 0))])
    row_height = font.nametofont("TkDefaultFont").metrics("linespace") + 8
    style.configure("Treeview", background=SHEET, fieldbackground=SHEET, foreground=INK, bordercolor=RULE, rowheight=row_height)
    style.map("Treeview", background=[("selected", MAGENTA)], foreground=[("selected", SHEET)])
    style.configure("List.Treeview.Item", padding=(7, 0))
    style.layout("List.Treeview.Item", [("Treeitem.padding", {"sticky": "nswe", "children": [("Treeitem.text", {"side": "left", "sticky": ""})]})])
    style.configure("TScrollbar", background=RULE, troughcolor=PAPER, bordercolor=PAPER, arrowcolor=FADED, arrowsize=12)
    style.configure("TPanedwindow", background=RULE)
    style.configure("TSeparator", background=RULE)


def draw_tick_boxes(style):
    """The theme's own mark is a cross, which looks like a no."""
    for name, border, fill, tick in (("off", RULE, SHEET, None), ("on", MAGENTA, MAGENTA, SHEET), ("over", MAGENTA, MAGENTA_PALE, None)):
        picture = MARKS[name] = tk.PhotoImage(width=22, height=16)
        picture.put(border, to=(0, 0, 16, 16))
        picture.put(fill, to=(1, 1, 15, 15))
        for x, y in TICK if tick else ():
            picture.put(tick, to=(x, y - 1, x + 1, y + 2))
    if "Box.indicator" not in style.element_names():
        style.element_create("Box.indicator", "image", MARKS["off"], ("selected", MARKS["on"]), ("active", MARKS["over"]))
    style.layout("TCheckbutton", [("Checkbutton.padding", {"sticky": "nswe", "children": [
        ("Box.indicator", {"side": "left", "sticky": ""}), ("Checkbutton.label", {"side": "left", "sticky": "nswe"})]})])


def text_box(parent, **options):
    """A plain Tk text box, dressed to match the rest."""
    return tk.Text(parent, **{"background": SHEET, "foreground": INK, "insertbackground": INK, "selectbackground": MAGENTA, "selectforeground": SHEET, "relief": "flat",
                              "highlightthickness": 1, "highlightbackground": RULE, "highlightcolor": MAGENTA, "font": "TkDefaultFont", "wrap": "word", "padx": 6, "pady": 5,
                              "undo": True, "spacing1": 1, "spacing3": 2, **options})


class PickList(ttk.Frame):
    """A list with one thing in it chosen. on_pick is called with its place in the list when the person chooses another."""

    def __init__(self, parent, on_pick, width=230, height=10):
        super().__init__(parent)
        self.on_pick, self.labels = on_pick, []
        self.tree = ttk.Treeview(self, show="tree", selectmode="browse", height=height, style="List.Treeview")
        self.tree.column("#0", width=width)
        bar = ttk.Scrollbar(self, command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.picked())

    def fill(self, labels):
        if labels != self.labels:
            self.labels = list(labels)
            self.tree.delete(*self.tree.get_children())
            for index, label in enumerate(labels):
                self.tree.insert("", "end", str(index), text=label)

    @property
    def chosen(self):
        selection = self.tree.selection()
        return int(selection[0]) if selection else None

    def choose(self, index):
        if index is None:
            self.tree.selection_set(())
        elif index != self.chosen:
            self.tree.selection_set(str(index))
            self.tree.see(str(index))

    def picked(self):
        if self.chosen is not None:
            self.on_pick(self.chosen)


def wheel_steps(event):
    """How far the wheel turned, upwards, on any system."""
    if getattr(event, "num", None) in (4, 5):
        return 1 if event.num == 4 else -1
    return max(-4, min(4, event.delta if IS_MAC and abs(event.delta) < 30 else event.delta / 120))


def on_wheel(widget, callback, all_of_it=False):
    bind = widget.bind_all if all_of_it else widget.bind
    for name in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        bind(name, callback)


class Scroller(ttk.Frame):
    """A frame with more in it than can be seen at once. Put things in .body."""

    def __init__(self, parent, **options):
        super().__init__(parent, **options)
        self.canvas = tk.Canvas(self, background=PAPER, highlightthickness=0, borderwidth=0)
        self.bar = ttk.Scrollbar(self, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.bar.pack(side="right", fill="y")
        self.body = ttk.Frame(self.canvas, padding=(14, 10))
        self.window = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda _: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda event: self.canvas.itemconfigure(self.window, width=event.width))

    def scroll(self, event):
        inside = event.widget
        if isinstance(inside, (tk.Text, tk.Listbox, ttk.Treeview)) and inside.yview() != (0.0, 1.0):
            return
        if self.canvas.yview() != (0.0, 1.0):
            self.canvas.yview_scroll(round(-3 * wheel_steps(event)) or (-1 if wheel_steps(event) > 0 else 1), "units")

    def to_top(self):
        self.canvas.yview_moveto(0.0)


def scroll_what_is_under_the_mouse(event):
    """Bound to the whole application once. The wheel belongs to whatever it is over, not to whatever has the focus."""
    widget = event.widget if isinstance(event.widget, tk.Misc) else None
    while widget is not None:
        if isinstance(widget, Scroller):
            widget.scroll(event)
            return
        widget = widget.master


class Tooltip:
    def __init__(self, widget, text):
        self.widget, self.text, self.window = widget, text, None
        widget.bind("<Enter>", lambda _: self.wait(), add=True)
        for event in ("<Leave>", "<ButtonPress>"):
            widget.bind(event, lambda _: self.hide(), add=True)

    def wait(self):
        self.waiting = self.widget.after(600, self.show)

    def show(self):
        self.window = tk.Toplevel(self.widget)
        self.window.wm_overrideredirect(True)
        self.window.wm_geometry(f"+{self.widget.winfo_rootx() + 6}+{self.widget.winfo_rooty() + self.widget.winfo_height() + 4}")
        tk.Label(self.window, text=self.text, background=INK, foreground=PAPER, font="Small", padx=8, pady=4).pack()

    def hide(self):
        self.widget.after_cancel(self.waiting)
        if self.window is not None:
            self.window.destroy()
            self.window = None
