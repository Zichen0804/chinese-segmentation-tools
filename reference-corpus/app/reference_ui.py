"""Offline segmentation reference and script-insensitive corpus concordance."""
from functools import lru_cache
import gzip
import json
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from i18n import tr

APP = Path(__file__).parent


@lru_cache(maxsize=1)
def converters():
    from opencc import OpenCC
    return OpenCC("s2hk"), OpenCC("t2hk")


def traditional_query(query):
    return converters()[0].convert("".join(query.split()))


@lru_cache(maxsize=1)
def treebank():
    with gzip.open(APP / "hk.json.gz", "rt", encoding="utf-8") as file:
        _, rows = json.load(file)
    standardize = converters()[1].convert
    return standardize, [(sid, text, words, standardize("".join(words)).casefold())
                         for sid, text, words in rows]


def search(query):
    key = traditional_query(query).casefold()
    if not key:
        return []
    standardize, rows = treebank()
    # A query may already be traditional, including a CJK character with two readings.
    literal = standardize("".join(query.split())).casefold()
    return [(sid, text, words) for sid, text, words, index in rows if key in index or literal in index]


class Guide(ttk.Frame):
    def __init__(self, parent, selected="2.1.1", enlarged=False):
        super().__init__(parent)
        self.items = json.loads((APP / "guide.json").read_text(encoding="utf-8"))
        self.topic = ttk.Combobox(self, state="readonly", width=1,
                                  values=[row["title"] for row in self.items])
        self.topic.pack(fill="x")
        self.topic.current(next(i for i, row in enumerate(self.items) if row["id"] == selected))
        self.rules = ScrolledText(self, width=1, height=4, wrap="word", padx=5, pady=5)
        self.rules.pack(fill="both", expand=True, pady=(6, 0))
        self.rules.tag_configure("heading", font="TkHeadingFont", spacing1=4, spacing3=3)
        if not enlarged:
            ttk.Button(self, text=tr("Enlarge section"), command=self.enlarge).pack(anchor="w", pady=3)
        self.shown = None
        self.topic.bind("<<ComboboxSelected>>", self.show)
        self.rules.bind("<Configure>", self.show)
        self.show()

    def enlarge(self):
        window = tk.Toplevel(self)
        window.title(tr("Segmentation guide"))
        w = min(960, self.winfo_screenwidth()-40)
        h = min(740, self.winfo_screenheight()-90)
        window.geometry(f"{w}x{h}")
        Guide(window, self.items[self.topic.current()]["id"], True).pack(fill="both", expand=True, padx=8, pady=8)

    def show(self, event=None):
        row = self.items[self.topic.current()]
        available = self.rules.winfo_width() - 16
        width = next((w for w in (880, 640, 440) if available >= w), 320)
        if self.shown == (row["id"], width):
            return
        same_section = self.shown is not None and self.shown[0] == row["id"]
        scroll = self.rules.yview()[0] if same_section else 0
        self.image = tk.PhotoImage(master=self, file=str(APP / "ctb_sections" / f"{row['id']}-{width}.png"))
        self.rules.configure(state="normal")
        self.rules.delete("1.0", "end")
        self.rules.insert("end", tr("Original text and examples · Fei Xia (2000)") + "\n", "heading")
        self.rules.image_create("end", image=self.image)
        self.rules.insert("end", "\n" + tr("Summary") + "\n", "heading")
        self.rules.insert("end", row["body"])
        self.rules.configure(state="disabled")
        self.rules.yview_moveto(scroll)
        self.shown = (row["id"], width)


def open_reference(parent, search_first=False):
    window = tk.Toplevel(parent)
    window.title(tr("Reference"))
    window.geometry("760x530")
    book = ttk.Notebook(window)
    book.pack(fill="both", expand=True, padx=8, pady=8)
    guide = Guide(book)
    book.add(guide, text=tr("Segmentation guide"))
    page = ttk.Frame(book, padding=8)
    book.add(page, text=tr("Offline HK search"))
    prompt = tr("Search across word boundaries in simplified or traditional Chinese.")
    status = tk.StringVar(value=prompt)
    bar = ttk.Frame(page)
    bar.pack(fill="x")
    query = ttk.Entry(bar)
    query.pack(side="left", fill="x", expand=True)
    view = ScrolledText(page, wrap="word", state="disabled", padx=8, pady=6)
    def lookup(event=None):
        term = query.get()
        rows = search(term)
        status.set((tr("{n} matching sentences", n=len(rows)) if rows else
                    tr("No matching sentence in UD Chinese-HK.")) if query.get().strip() else prompt)
        if term.strip():
            status.set(tr("Traditional search: {query}", query=traditional_query(term)) + "   ·   " + status.get())
        view.configure(state="normal")
        view.delete("1.0", "end")
        view.insert("1.0", "\n\n".join(f"#{sid}   {text}\n{' ｜ '.join(words)}"
                                      for sid, text, words in rows))
        view.configure(state="disabled")
    ttk.Button(bar, text=tr("Search"), command=lookup).pack(side="right", padx=(5,0))
    query.bind("<Return>", lookup)
    ttk.Label(page, textvariable=status).pack(anchor="w", pady=6)
    view.pack(fill="both", expand=True)
    ttk.Label(page, text="UD Chinese-HK r2.19 · H. H. M. Leung & T.-S. Wong · CC BY-SA 4.0").pack(anchor="w")
    from upos import add_upos_tab
    add_upos_tab(book)
    if search_first:
        book.select(page)
        query.focus_set()
    return window
