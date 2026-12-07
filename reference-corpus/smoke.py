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

from unittest.mock import patch
import voting
from corpus import Input, reviewed_sentences
from extra_voters import corenlp_words

source = voting.Sentence("s1", "北京欢迎你。", ["北京", "欢迎", "你", "。"])
alternative = ["北", "京", "欢迎", "你", "。"]
engines = (*voting.ENGINES, "pkuseg", "corenlp")
for n in range(5, 8):
    for support in [n // 2, n // 2 + 1]:
        raw = {name: {"s1": alternative if i < support else source.words}
               for i, name in enumerate(engines[:n])}
        with patch("corpus.predictions", return_value=raw):
            result, = reviewed_sentences(Input([source]), print)
        assert list(result.vote) == (alternative if 2 * support > n else source.words)
        assert f"Majority: {n // 2 + 1}/{n}" in result.status
tokens = [{"characterOffsetBegin": i, "characterOffsetEnd": j} for i, j in [(0, 1), (2, 4), (4, 5)]]
assert corenlp_words({"sentences": [{"tokens": tokens}]}, "我 𠮷。") == ["我", "𠮷", "。"]
print("Voter thresholds and UTF-16 offsets passed.")

# Release jobs exercise real model inference with the Python inside each ZIP.
if len(sys.argv) > 2:
    import os
    from setup_runtime import data_dir, prepare_pkuseg, run_command
    from extra_voters import Options, run_corenlp
    from review import validate

    core = Path(sys.argv[2]).resolve()
    Options(corenlp=core).check()
    units = [source, voting.Sentence("s2", "我在青岛工作！", [])]
    stanford = run_corenlp(core, units, print)
    for unit in units:
        validate(unit.text, stanford[unit.sid])
        assert len(stanford[unit.sid]) > 1

    app = Path(sys.argv[1]).resolve()
    project = data_dir()
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    python = prepare_pkuseg(project, print, env)
    with tempfile.TemporaryDirectory() as temp:
        cache = Path(temp)
        batch = cache / "units.json"
        voting.put_json(batch, [[unit.sid, unit.text, unit.words] for unit in units])
        run_command([python, "-u", app / "predict_worker.py", batch, "pkuseg", cache], project, print, env)
        key = voting.fingerprint(units)
        entry = voting.read_cache(voting.cache_file(cache, "pkuseg", key), "pkuseg", key, {"s1", "s2"})
        for unit in units:
            validate(unit.text, entry["tokens"][unit.sid])
            assert len(entry["tokens"][unit.sid]) > 1
    print("PKUSEG mixed and Stanford Chinese segmentation passed on", platform.machine())
