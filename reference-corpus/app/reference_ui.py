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
def treebank():
    with gzip.open(APP / "hk.json.gz", "rt", encoding="utf-8") as file:
        mapping, rows = json.load(file)
    fold = str.maketrans(mapping)
    return fold, [(sid, text, words, "".join(words).translate(fold).casefold())
                  for sid, text, words in rows]


def search(query):
    fold, rows = treebank()
    key = "".join(query.split()).translate(fold).casefold()
    return [(sid, text, words) for sid, text, words, index in rows if key and key in index]


class Guide(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.items = json.loads((APP / "guide.json").read_text(encoding="utf-8"))
        self.topic = ttk.Combobox(self, state="readonly", width=1,
                                  values=[row["title"] for row in self.items])
        self.topic.pack(fill="x")
        self.topic.current(0)
        self.rules = ScrolledText(self, width=1, height=4, wrap="char", padx=6, pady=5)
        self.rules.pack(fill="both", expand=True, pady=(6, 0))
        ttk.Button(self, text=tr("Read the original CTB section (online)"),
                   command=self.open_source).pack(anchor="w", pady=4)
        self.topic.bind("<<ComboboxSelected>>", self.show)
        self.show()

    def open_source(self):
        import webbrowser
        page = self.items[self.topic.current()]["pdf_page"]
        webbrowser.open(f"https://catalog.ldc.upenn.edu/docs/LDC2010T07/ctb-segguide.pdf#page={page}")

    def show(self, event=None):
        self.rules.configure(state="normal")
        self.rules.delete("1.0", "end")
        self.rules.insert("end", self.items[self.topic.current()]["body"])
        self.rules.configure(state="disabled")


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
        rows = search(query.get())
        status.set((tr("{n} matching sentences", n=len(rows)) if rows else
                    tr("No matching sentence in UD Chinese-HK.")) if query.get().strip() else prompt)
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
    if search_first:
        book.select(page)
        query.focus_set()
    return window
