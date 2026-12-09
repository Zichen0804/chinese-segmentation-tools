"""One-page offline index of the Universal Dependencies v2 part-of-speech tags."""
import webbrowser
from tkinter import ttk

from i18n import tr

SOURCE = "https://universaldependencies.org/u/pos/index.html"
GROUPS = (
    ("Open class words", (
        ("ADJ", "adjective"), ("ADV", "adverb"), ("INTJ", "interjection"),
        ("NOUN", "noun"), ("PROPN", "proper noun"), ("VERB", "verb"))),
    ("Closed class words", (
        ("ADP", "adposition"), ("AUX", "auxiliary"), ("CCONJ", "coordinating conjunction"),
        ("DET", "determiner"), ("NUM", "numeral"), ("PART", "particle"),
        ("PRON", "pronoun"), ("SCONJ", "subordinating conjunction"))),
    ("Other tags", (
        ("PUNCT", "punctuation"), ("SYM", "symbol"), ("X", "other"))),
)


def add_upos_tab(book):
    page = ttk.Frame(book, padding=10)
    book.add(page, text=tr("UPOS tags"))
    page.columnconfigure((0, 1, 2), weight=1, uniform="upos")
    for col, (title, tags) in enumerate(GROUPS):
        group = ttk.LabelFrame(page, text=tr(title), padding=(6, 8))
        group.grid(row=0, column=col, padx=2, sticky="new")
        group.columnconfigure(1, weight=1)
        for row, (code, name) in enumerate(tags):
            ttk.Label(group, text=code, font="TkHeadingFont").grid(row=row, column=0, sticky="nw", pady=4)
            ttk.Label(group, text=tr(name), wraplength=135).grid(row=row, column=1, sticky="nw", padx=(6,0), pady=4)
    source = ttk.Frame(page)
    source.grid(row=1, column=0, columnspan=3, sticky="w", pady=12)
    ttk.Label(source, text="Universal Dependencies · UD v2").pack(side="left")
    ttk.Button(source, text=tr("Official reference (online)"),
               command=lambda: webbrowser.open(SOURCE)).pack(side="left", padx=8)
    return page
