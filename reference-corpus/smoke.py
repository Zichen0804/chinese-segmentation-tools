"""Run with the extracted app's Python to check its UI and corpus round trip."""
from pathlib import Path
import platform
import sys
import tempfile
import tkinter as tk

sys.path.insert(0, sys.argv[1])
from corpus import read_file
from review import Review, Sentence
from review_window import Window
from tok_export import export_tok

if sys.platform == "darwin":
    assert platform.machine() == "arm64", platform.machine()
root = tk.Tk()
with tempfile.TemporaryDirectory() as temp:
    folder = Path(temp)
    path = folder / "test.tok"
    def row(i, text, label):
        return "\t".join([str(i), text] + ["_"] * 7 + [label])
    source = "\n".join(["# newdoc id = sample", row(1, "北京", "Seg=B-seg"),
                        row(2, "欢迎", "Seg=O"), row(3, "你", "Seg=O"), "", ""])
    path.write_bytes(source.encode())
    parsed = read_file(path)
    unit = parsed.sentences[0]
    words = tuple(unit.words)
    item = Sentence(unit.sid, unit.text, "", {"Original": words, "Vote": words}, "Original")
    win = Window(root, folder)
    root.update()
    win.load(path, [item], parsed.layout)
    win.opt[2].invoke()
    root.update()
    assert win.panel.winfo_ismapped() and win.panel.words() == words
    win.panel.toggle(1)
    assert win.panel.words() == ("北", "京", "欢迎", "你")
    win.panel.undo()
    win.savebtn.invoke()
    out = folder / "reviewed.tok"
    export_tok(win.session, out, win.layout)
    assert out.read_bytes() == path.read_bytes()
    win.session.db.close()
root.destroy()
print("Bundled Python, Tk, editor, save and ten-column export passed.", sys.version, platform.machine())
