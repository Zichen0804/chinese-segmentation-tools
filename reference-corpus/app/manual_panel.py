# SPDX-License-Identifier: GPL-3.0-or-later
"""Character-gap editor and guide, adapted from Chinese Annotation."""
from i18n import tr
from reference_ui import Guide, open_reference
from itertools import pairwise
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from review import compact, offsets


class ManualPanel(ttk.Frame):
    def __init__(self, parent, preview):
        super().__init__(parent, padding=(10, 12, 12, 12))
        self.preview = preview
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=2)
        self.rowconfigure(5, weight=1)
        ttk.Label(self, text=tr("Manual segmentation"),
                  font=("TkDefaultFont", 13, "bold")).grid(sticky="w")
        ttk.Label(self, text=tr("Click · to split or │ to merge. Use arrow keys and Space."), wraplength=320
                  ).grid(row=1, sticky="w", pady=6)
        self.edit = ScrolledText(self, width=1, height=5, wrap="char", takefocus=True,
                                 font=("Microsoft YaHei UI", 15), padx=8, pady=6,
                                 state="disabled", cursor="hand2")
        self.edit.grid(row=2, sticky="nsew")
        self.edit.tag_configure("on", foreground="#075f52", background="#d0efe4")
        self.edit.tag_configure("off", foreground="#718687")
        self.edit.tag_configure("focus", underline=True)
        self.edit.bind("<Button-1>", self.click)
        self.edit.bind("<Left>", lambda e: self.move(-1))
        self.edit.bind("<Right>", lambda e: self.move(1))
        self.edit.bind("<space>", lambda e: self.toggle(self.focus))
        self.edit.bind("<Control-z>", self.undo)
        self.undo_btn = ttk.Button(self, text=tr("Undo"), command=self.undo)
        self.undo_btn.grid(row=3, sticky="e", pady=6)
        ttk.Button(self, text=tr("Offline HK search"), command=lambda: open_reference(self, True)).grid(row=4, sticky="w")
        group = ttk.LabelFrame(self, text=tr("Segmentation guide"), padding=6)
        group.grid(row=5, sticky="nsew")
        self.guide = Guide(group)
        self.guide.pack(fill="both", expand=True)

    def load(self, words, raw):
        self.cuts = set(offsets(words)[1:-1])
        self.seed = dict(zip(pairwise(offsets(words)), words))
        self.chars = compact(raw)
        self.raw = raw
        self.positions = [i for i, c in enumerate(raw) if compact(c)]
        self.history = []
        self.focus = 1 if len(self.chars) > 1 else 0
        self.indices = {}
        self.gaps = {}
        parts = []
        active = []
        column = 0
        astral = int(self.edit.tk.call("string", "length", "𠮷"))
        for i, ch in enumerate(self.chars):
            if i:
                self.indices[i] = f"1.{column}"
                self.gaps[column] = i
                parts.append("│" if i in self.cuts else "·")
                if i in self.cuts:
                    active.extend([self.indices[i], f"1.{column+1}"])
                column += 1
            parts.append(ch)
            column += astral if ord(ch) > 65535 else 1
        self.edit.configure(state="normal")
        self.edit.delete("1.0", "end")
        self.edit.insert("1.0", "".join(parts))
        for start in range(0, len(active), 512):
            self.edit.tag_add("on", *active[start:start+512])
        self.edit.configure(state="disabled")
        self.update_preview()

    def words(self):
        words = []
        for a, b in pairwise([0, *sorted(self.cuts), len(self.chars)]):
            span = (a, b)
            if span in self.seed:
                words.append(self.seed[span])
            else:
                word = self.raw[self.positions[a]:self.positions[b-1]+1]
                words.append(word.replace("\ufeff", "").replace("\t", " ").replace("\r", " ").replace("\n", " "))
        return tuple(words)

    def update_preview(self):
        self.highlight()
        self.undo_btn.configure(state="normal" if self.history else "disabled")
        self.preview(self.words())

    def insert_gap(self, i):
        on = i in self.cuts
        self.edit.insert(self.indices[i], "│" if on else "·", ("on",) if on else ())

    def highlight(self):
        self.edit.tag_remove("focus", "1.0", "end")
        if self.focus:
            idx = self.indices[self.focus]
            self.edit.tag_add("focus", idx, idx + " +1c")
            self.edit.see(idx)

    def toggle(self, i, record=True):
        if i:
            if record:
                self.history.append(i)
            self.cuts.symmetric_difference_update({i})
            self.focus = i
            idx = self.indices[i]
            self.edit.configure(state="normal")
            self.edit.delete(idx, idx + " +1c")
            self.insert_gap(i)
            self.edit.configure(state="disabled")
            self.update_preview()
        return "break"

    def click(self, event):
        self.edit.focus_set()
        line, column = self.edit.index(f"@{event.x},{event.y}").split(".")
        if line == "1":
            self.toggle(self.gaps.get(int(column)))
        return "break"

    def move(self, step):
        if self.focus:
            self.focus = min(len(self.chars)-1, max(1, self.focus + step))
            self.highlight()
        return "break"

    def undo(self, event=None):
        if self.history:
            self.toggle(self.history.pop(), False)
        return "break"
