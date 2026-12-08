"""Desktop language selection shared by the reviewer and the native launcher."""
from pathlib import Path
from tkinter import ttk

from review import data_folder

LANGUAGES = ("English", "简体中文", "繁體中文", "Polski", "Português")
STRINGS = {row[0]: row for line in Path(__file__).with_name("strings.tsv").read_text(
    encoding="utf-8").splitlines() if (row := line.split("\t"))}
preference = data_folder() / "language.txt"
try:
    language = LANGUAGES.index(preference.read_text(encoding="utf-8").strip())
except (ValueError, OSError):
    language = 0


def tr(key, **values):
    row = STRINGS.get(key)
    value = row[language] if row else key
    return value.format(**values) if values else value


def selector(parent, refresh):
    widget = ttk.Combobox(parent, values=LANGUAGES, state="readonly", width=11)
    widget.current(language)
    def change(event):
        global language
        language = widget.current()
        preference.parent.mkdir(parents=True, exist_ok=True)
        preference.write_text(LANGUAGES[language], encoding="utf-8")
        refresh()
    widget.bind("<<ComboboxSelected>>", change)
    return widget
