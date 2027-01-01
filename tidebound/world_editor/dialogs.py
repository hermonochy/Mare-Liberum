"""The small windows that ask for something."""
import tkinter as tk
from tkinter import messagebox, ttk

from . import theme
from .document import WORLDS_FOLDER, WorldDocument, WorldDocumentError, folder_name, format_json, parse_json
from .new_world import SCATTERED, SIZES


class Dialog(tk.Toplevel):
    """Return accepts, Escape gives up. accept() leaves the answer in .answer, or raises ValueError to say what is wrong."""

    def __init__(self, parent, title, accept_words="OK", resizable=False):
        super().__init__(parent, background=theme.PAPER)
        self.title(title)
        self.transient(parent)
        self.resizable(resizable, resizable)
        self.answer = None
        self.body = ttk.Frame(self, padding=18)
        self.body.pack(fill="both", expand=True)
        self.body.columnconfigure(1, weight=1)
        self.build()
        self.problem = ttk.Label(self, style="Bad.TLabel", padding=(18, 0), wraplength=420)
        self.problem.pack(fill="x")
        buttons = ttk.Frame(self, padding=(18, 8, 18, 16))
        buttons.pack(fill="x")
        ttk.Button(buttons, text=accept_words, style="Main.TButton", command=self.try_to_accept).pack(side="right")
        ttk.Button(buttons, text="Cancel", command=self.destroy).pack(side="right", padx=(0, 8))
        self.bind("<Return>", lambda event: None if isinstance(event.widget, tk.Text) else self.try_to_accept())
        self.bind("<Escape>", lambda _: self.destroy())
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_reqwidth()) // 2
        y = parent.winfo_rooty() + max(40, (parent.winfo_height() - self.winfo_reqheight()) // 3)
        self.geometry(f"+{max(0, x)}+{max(0, y)}")

    def ask(self):
        self.wait_visibility()
        self.grab_set()
        self.wait_window()
        return self.answer

    def build(self):
        raise NotImplementedError

    def accept(self):
        raise NotImplementedError

    def try_to_accept(self):
        try:
            self.answer = self.accept()
        except (ValueError, WorldDocumentError) as error:
            self.problem.configure(text=str(error))
            return
        self.destroy()

    def row(self, line, label, widget):
        ttk.Label(self.body, text=label).grid(row=line, column=0, sticky="w", padx=(0, 14), pady=5)
        widget.grid(row=line, column=1, sticky="ew", pady=5)
        return widget


class NameDialog(Dialog):
    """Asks for a name, or for one out of a list."""

    def __init__(self, parent, title, words, initial="", known=None):
        self.words, self.known, self.variable = words, known or {}, tk.StringVar(parent, initial)
        super().__init__(parent, title, title)

    def build(self):
        ttk.Label(self.body, text=self.words, wraplength=380, justify="left").pack(anchor="w", pady=(0, 8))
        if self.known:
            box = ttk.Combobox(self.body, textvariable=self.variable, values=list(self.known.values()), width=42, height=18)
        else:
            box = ttk.Entry(self.body, textvariable=self.variable, width=44)
        box.pack(fill="x")
        box.focus_set()
        box.selection_range(0, "end")

    def accept(self):
        text = " ".join(self.variable.get().split())
        if not text:
            raise ValueError("It needs a name.")
        return next((key for key, label in self.known.items() if label == text), text)


class NewWorldDialog(Dialog):
    def __init__(self, parent):
        super().__init__(parent, "New world", "Make this world")

    def build(self):
        self.name, self.folder, self.harbour = tk.StringVar(self, "My World"), tk.StringVar(self, "my_world"), tk.StringVar(self, "First Harbour")
        self.size, self.islands = tk.StringVar(self, "Medium"), tk.StringVar(self, "A few")
        ttk.Label(self.body, text="It starts with one island, one harbour and a ship lying in it. Everything else is up to you.", style="Help.TLabel", wraplength=420).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        name = self.row(1, "Name of the world", ttk.Entry(self.body, textvariable=self.name, width=34))
        self.row(2, "Name of its folder", ttk.Entry(self.body, textvariable=self.folder))
        self.row(3, "First harbour", ttk.Entry(self.body, textvariable=self.harbour))
        self.row(4, "Size of the chart", ttk.Combobox(self.body, textvariable=self.size, values=list(SIZES), state="readonly"))
        self.row(5, "Empty islands about", ttk.Combobox(self.body, textvariable=self.islands, values=list(SCATTERED), state="readonly"))
        self.named_after = folder_name(self.name.get())
        self.name.trace_add("write", lambda *_: self.follow_name())
        name.focus_set()
        name.selection_range(0, "end")

    def follow_name(self):
        """The folder is called after the world until somebody gives it a name of its own."""
        if self.folder.get() == self.named_after:
            self.named_after = folder_name(self.name.get())
            self.folder.set(self.named_after)

    def accept(self):
        name, folder = self.name.get().strip(), folder_name(self.folder.get())
        if not name:
            raise ValueError("The world needs a name.")
        if not folder:
            raise ValueError("The folder needs a name, in plain letters and numbers.")
        if (WORLDS_FOLDER / folder).exists():
            raise ValueError(f"There is already a folder called {folder}.")
        return {"name": name, "folder": folder, "harbour": self.harbour.get().strip() or "First Harbour", "size": self.size.get(), "islands": self.islands.get()}


class CopyDialog(Dialog):
    def __init__(self, parent, document):
        self.document = document
        super().__init__(parent, "Save a copy", "Save the copy")

    def build(self):
        self.name, self.folder = tk.StringVar(self, f"{self.document.world_name} II"), tk.StringVar(self, f"{self.document.world_id}_2")
        ttk.Label(self.body, text="The missions are copied as well, and you carry on with the copy.", style="Help.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        self.row(1, "Name of the copy", ttk.Entry(self.body, textvariable=self.name, width=34)).focus_set()
        self.row(2, "Name of its folder", ttk.Entry(self.body, textvariable=self.folder))

    def accept(self):
        if not self.name.get().strip() or not folder_name(self.folder.get()):
            raise ValueError("Both of them need a name.")
        return self.folder.get(), self.name.get().strip()


class OpenDialog(Dialog):
    """The worlds that the game can see. Answers with a folder, "new" or "elsewhere"."""

    def __init__(self, parent):
        super().__init__(parent, "Open a world", "Open")

    def build(self):
        self.worlds = sorted((path for path in WORLDS_FOLDER.glob("*/world.mare")), key=lambda path: path.parent.name) if WORLDS_FOLDER.is_dir() else []
        self.list = theme.PickList(self.body, lambda _: None, width=420, height=max(5, min(14, len(self.worlds))))
        self.list.pack(fill="both", expand=True)
        self.list.fill([f"{self.name_of(path)}   ({path.parent.name})" for path in self.worlds])
        self.list.choose(0 if self.worlds else None)
        self.list.tree.bind("<Double-Button-1>", lambda _: self.try_to_accept())
        self.list.tree.focus_set()
        row = ttk.Frame(self.body)
        row.pack(fill="x", pady=(10, 0))
        for words, answer in (("New world...", "new"), ("Somewhere else...", "elsewhere")):
            ttk.Button(row, text=words, command=lambda answer=answer: self.leave_with(answer)).pack(side="left", padx=(0, 8))

    @staticmethod
    def name_of(path):
        try:
            return WorldDocument.load(path).world_name
        except WorldDocumentError:
            return f"{path.parent.name}, which is damaged"

    def leave_with(self, answer):
        self.answer = answer
        self.destroy()

    def accept(self):
        if self.list.chosen is None:
            raise ValueError("Choose a world first.")
        return self.worlds[self.list.chosen].parent


class TextDialog(Dialog):
    """Any part of a world as it is written in the file."""

    def __init__(self, parent, path, value):
        self.path, self.value = path, value
        super().__init__(parent, " / ".join(str(part) for part in path), "Keep these changes", resizable=True)

    def build(self):
        ttk.Label(self.body, text="This is exactly how it is written in world.mare.", style="Help.TLabel").pack(anchor="w", pady=(0, 6))
        frame = ttk.Frame(self.body)
        frame.pack(fill="both", expand=True)
        self.box = theme.text_box(frame, width=100, height=30, wrap="none", font="TkFixedFont", spacing1=0, spacing3=0)
        bar = ttk.Scrollbar(frame, command=self.box.yview)
        self.box.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.box.pack(side="left", fill="both", expand=True)
        self.box.insert("1.0", format_json(self.value))
        self.box.edit_reset()
        self.box.focus_set()

    def accept(self):
        return [parse_json(self.box.get("1.0", "end"))]


class FactionDialog(Dialog):
    """For a new faction: its name, and which one to begin from. To remove one: who gets what it had."""

    def __init__(self, parent, names, leaving=None):
        self.names, self.leaving = names, leaving
        super().__init__(parent, f"Remove {leaving}" if leaving else "New faction", "Remove it" if leaving else "Make it")

    def build(self):
        self.name, self.other = tk.StringVar(self), tk.StringVar(self, self.names[0])
        if self.leaving:
            ttk.Label(self.body, text=f"Its harbours, and everything else that belongs to {self.leaving}, go to somebody else.", wraplength=400).grid(row=0, column=0, columnspan=2, pady=(0, 8))
        else:
            self.row(0, "Name", ttk.Entry(self.body, textvariable=self.name, width=32)).focus_set()
        self.row(1, "They go to" if self.leaving else "Like, to begin with", ttk.Combobox(self.body, textvariable=self.other, values=self.names, state="readonly"))

    def accept(self):
        return self.name.get(), self.other.get()


def save_first(parent, name):
    """True to save, False not to, None to stay."""
    return messagebox.askyesnocancel("Unsaved changes", f"Save the changes to {name} first?", parent=parent)
