from __future__ import annotations

import json
import tkinter as tk
from tkinter import simpledialog, messagebox, ttk

from .document import WorldDocumentError, format_json, parse_json


class JsonEditorDialog(tk.Toplevel):
    def __init__(self, parent, title, value, on_apply):
        super().__init__(parent)
        self.title(title)
        self.geometry("680x620")
        self.minsize(520, 420)
        self.transient(parent)
        self.grab_set()
        self.on_apply = on_apply
        self.configure(background="#e8d5a8")
        header = tk.Label(self, text=title, background="#4b3828", foreground="#f3e5c5",
                          font=("Georgia", 13, "bold"), padx=14, pady=10, anchor="w")
        header.pack(fill="x")
        self.editor = tk.Text(self, wrap="none", undo=True, font=("Consolas", 10),
                              background="#f5e9cc", foreground="#382a1c",
                              insertbackground="#382a1c", relief="flat", padx=12, pady=10)
        self.editor.pack(fill="both", expand=True, padx=12, pady=12)
        self.editor.insert("1.0", format_json(value))
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=12, pady=(0, 12))
        ttk.Button(bar, text="Apply", command=self.apply).pack(side="right", padx=(6, 0))
        ttk.Button(bar, text="Cancel", command=self.destroy).pack(side="right")
        self.bind("<Control-Return>", lambda _event: self.apply())

    def apply(self):
        try:
            value = parse_json(self.editor.get("1.0", "end-1c"))
            self.on_apply(value)
        except (WorldDocumentError, ValueError, TypeError) as error:
            messagebox.showerror("Invalid JSON", str(error), parent=self)
            return
        self.destroy()


class DataTree(ttk.Frame):
    def __init__(self, parent, document_getter, on_change, on_path_selected):
        super().__init__(parent)
        self.document_getter = document_getter
        self.on_change = on_change
        self.on_path_selected = on_path_selected
        self.paths = {}
        self.populated = set()
        self.serial = 0
        self._build()

    def _build(self):
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x", padx=5, pady=5)
        for label, action in (("Add child", self.add_child), ("Duplicate", self.duplicate),
                              ("Rename key", self.rename_key), ("Delete", self.delete_node),
                              ("↑", lambda: self.move(-1)), ("↓", lambda: self.move(1)),
                              ("Refresh", self.refresh)):
            ttk.Button(toolbar, text=label, command=action).pack(side="left", padx=2)
        split = ttk.Panedwindow(self, orient="vertical")
        split.pack(fill="both", expand=True, padx=5, pady=(0, 5))
        tree_frame = ttk.Frame(split)
        self.tree = ttk.Treeview(tree_frame, columns=("type", "preview"), show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="Property")
        self.tree.heading("type", text="Type")
        self.tree.heading("preview", text="Value preview")
        self.tree.column("#0", width=170, minwidth=100)
        self.tree.column("type", width=65, minwidth=55, stretch=False)
        self.tree.column("preview", width=190, minwidth=100)
        yscroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        xscroll = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        tree_frame.rowconfigure(0, weight=1)
        tree_frame.columnconfigure(0, weight=1)
        split.add(tree_frame, weight=3)
        edit_frame = ttk.Frame(split)
        heading = ttk.Label(edit_frame, text="Selected value · JSON", style="PaneHeading.TLabel")
        heading.pack(anchor="w", padx=4, pady=(3, 5))
        self.path_label = ttk.Label(edit_frame, text="Select a property", style="Muted.TLabel")
        self.path_label.pack(anchor="w", padx=4, pady=(0, 5))
        self.value_editor = tk.Text(edit_frame, width=38, height=9, wrap="none", font=("Consolas", 9),
                                    background="#f5e9cc", foreground="#382a1c",
                                    insertbackground="#382a1c", relief="flat", padx=8, pady=7)
        self.value_editor.pack(fill="both", expand=True, padx=3, pady=3)
        ttk.Button(edit_frame, text="Apply selected value", command=self.apply_value).pack(anchor="e", padx=3, pady=4)
        split.add(edit_frame, weight=2)
        self.tree.bind("<<TreeviewOpen>>", self._on_open)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.refresh()

    def _new_iid(self, path):
        self.serial += 1
        iid = f"node_{self.serial}"
        self.paths[iid] = tuple(path)
        return iid

    def _preview(self, value):
        if isinstance(value, dict):
            return f"{len(value)} properties"
        if isinstance(value, list):
            return f"{len(value)} items"
        text = json.dumps(value, ensure_ascii=False)
        return text if len(text) < 72 else text[:69] + "..."

    def _insert_node(self, parent, key, value, path):
        kind = "object" if isinstance(value, dict) else "array" if isinstance(value, list) else type(value).__name__
        iid = self._new_iid(path)
        node = self.tree.insert(parent, "end", iid=iid, text=str(key), values=(kind, self._preview(value)))
        if isinstance(value, (dict, list)) and value:
            placeholder = self.tree.insert(node, "end", text="…", values=("", "Expand to inspect"))
            self.paths[placeholder] = None
        return iid

    def refresh(self, focus_path=None):
        document = self.document_getter()
        if not document:
            return
        self.tree.delete(*self.tree.get_children())
        self.paths.clear()
        self.populated.clear()
        self.serial = 0
        root = self.tree.insert("", "end", text="World document", values=("object", self._preview(document.data)), open=True)
        self.paths[root] = ()
        self._populate(root)
        if focus_path is not None:
            self.focus_path(focus_path)

    def _populate(self, iid):
        if iid in self.populated:
            return
        path = self.paths.get(iid)
        if path is None:
            return
        value = self.document_getter().get(path)
        children = self.tree.get_children(iid)
        for child in children:
            if self.tree.item(child, "text") == "…":
                self.tree.delete(child)
        if isinstance(value, dict):
            for key, child_value in value.items():
                self._insert_node(iid, key, child_value, path + (key,))
        elif isinstance(value, list):
            for index, child_value in enumerate(value):
                self._insert_node(iid, f"[{index}]", child_value, path + (index,))
        self.populated.add(iid)

    def _on_open(self, _event):
        selected = self.tree.focus()
        self._populate(selected)

    def _on_select(self, _event):
        selected = self.tree.selection()
        if not selected:
            return
        iid = selected[0]
        path = self.paths.get(iid)
        if path is None:
            return
        value = self.document_getter().get(path)
        self.path_label.configure(text=" / ".join(str(part) for part in path) or "World document")
        self.value_editor.delete("1.0", "end")
        self.value_editor.insert("1.0", format_json(value))
        self.on_path_selected(path)

    def selected_path(self):
        selected = self.tree.selection()
        return self.paths.get(selected[0]) if selected else None

    def focus_path(self, path):
        root = next(iter(self.tree.get_children("")), None)
        if root is None:
            return
        current = root
        current_path = ()
        for part in path:
            self._populate(current)
            match = None
            for child in self.tree.get_children(current):
                child_path = self.paths.get(child)
                if child_path and child_path[-1] == part and child_path[:-1] == current_path:
                    match = child
                    break
            if match is None:
                return
            self.tree.item(current, open=True)
            current = match
            current_path = current_path + (part,)
        self.tree.selection_set(current)
        self.tree.focus(current)
        self.tree.see(current)
        self._on_select(None)

    def apply_value(self):
        path = self.selected_path()
        if path is None:
            return
        try:
            value = parse_json(self.value_editor.get("1.0", "end-1c"))
            document = self.document_getter()
            document.mutate(lambda: document.set(path, value))
            self.on_change(path)
            self.refresh(path)
        except (WorldDocumentError, ValueError, TypeError, KeyError, IndexError) as error:
            messagebox.showerror("Unable to apply property", str(error), parent=self)

    def add_child(self):
        path = self.selected_path()
        if path is None:
            return
        target = self.document_getter().get(path)
        if isinstance(target, dict):
            key = simpledialog.askstring("New property", "Property name:", parent=self)
            if not key:
                return
            raw = simpledialog.askstring("New property", "JSON value:", initialvalue="null", parent=self)
            if raw is None:
                return
            try:
                value = parse_json(raw)
                self.document_getter().mutate(lambda: self.document_getter().insert_child(path, value, key))
            except (WorldDocumentError, ValueError, TypeError) as error:
                messagebox.showerror("Unable to add property", str(error), parent=self)
                return
        elif isinstance(target, list):
            raw = simpledialog.askstring("Append array item", "JSON value:", initialvalue="null", parent=self)
            if raw is None:
                return
            try:
                value = parse_json(raw)
                self.document_getter().mutate(lambda: self.document_getter().insert_child(path, value))
            except (WorldDocumentError, ValueError, TypeError) as error:
                messagebox.showerror("Unable to add array item", str(error), parent=self)
                return
        else:
            messagebox.showinfo("Add child", "Select an object or array first.", parent=self)
            return
        self.on_change(path)
        self.refresh(path)

    def duplicate(self):
        path = self.selected_path()
        if not path:
            return
        parent_path = path[:-1]
        parent = self.document_getter().get(parent_path)
        value = self.document_getter().get(path)
        try:
            clone = json.loads(format_json(value))
            if isinstance(parent, list):
                new_path = None
                def action():
                    parent.append(clone)
                self.document_getter().mutate(action)
                new_path = parent_path + (len(parent) - 1,)
            elif isinstance(parent, dict):
                original = str(path[-1])
                key = original + "_copy"
                suffix = 2
                while key in parent:
                    key = f"{original}_copy_{suffix}"
                    suffix += 1
                self.document_getter().mutate(lambda: parent.__setitem__(key, clone))
                new_path = parent_path + (key,)
            else:
                return
            self.on_change(new_path)
            self.refresh(new_path)
        except (ValueError, TypeError, KeyError, IndexError) as error:
            messagebox.showerror("Unable to duplicate", str(error), parent=self)

    def rename_key(self):
        path = self.selected_path()
        if not path or not isinstance(path[-1], str):
            return
        new_key = simpledialog.askstring("Rename property", "New property name:", initialvalue=str(path[-1]), parent=self)
        if not new_key:
            return
        try:
            self.document_getter().mutate(lambda: self.document_getter().rename_key(path, new_key))
            new_path = path[:-1] + (new_key,)
            self.on_change(new_path)
            self.refresh(new_path)
        except (WorldDocumentError, ValueError, TypeError) as error:
            messagebox.showerror("Unable to rename", str(error), parent=self)

    def delete_node(self):
        path = self.selected_path()
        if not path:
            return
        if not messagebox.askyesno("Delete property", "Delete the selected property and all of its nested data?", parent=self):
            return
        try:
            parent_path = path[:-1]
            self.document_getter().mutate(lambda: self.document_getter().delete(path))
            self.on_change(parent_path)
            self.refresh(parent_path)
        except (WorldDocumentError, ValueError, TypeError, KeyError, IndexError) as error:
            messagebox.showerror("Unable to delete", str(error), parent=self)

    def move(self, direction):
        path = self.selected_path()
        if not path:
            return
        try:
            target_index = int(path[-1]) + direction
            self.document_getter().mutate(lambda: self.document_getter().move_child(path, direction))
            self.on_change(path[:-1])
            self.refresh(path[:-1] + (target_index,))
        except (ValueError, TypeError, KeyError, IndexError) as error:
            messagebox.showerror("Unable to reorder", str(error), parent=self)
