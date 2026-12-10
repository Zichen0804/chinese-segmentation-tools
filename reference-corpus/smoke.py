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
    from landing import Landing
    from unittest.mock import patch
    launches = []
    launcher = Landing(root, launches.append)
    root.update()
    with patch("landing.choose_file", return_value=""):
        launcher.open_button.invoke()
    assert not launches and launcher.frame.winfo_exists()
    with patch("landing.choose_file", return_value=str(path)):
        launcher.open_button.invoke()
    assert launches == [str(path)] and not launcher.frame.winfo_exists()
    win = Window(root, folder)
    root.update()
    win.load(path, [item], parsed.layout)
    assert win.panel is None
    win.opt[2].invoke()
    root.update()
    assert win.panel.winfo_ismapped() and win.panel.words() == words
    import time
    long_text = "我𠮷在北京" * 400
    started = time.monotonic()
    win.panel.load((long_text,), long_text)
    root.update_idletasks()
    elapsed = time.monotonic() - started
    assert win.panel.edit.get(win.panel.indices[2], win.panel.indices[2]+" +1c") == "·"
    win.panel.toggle(2)
    assert win.panel.words() == (long_text[:2], long_text[2:])
    print(f"Manual editor: {len(long_text)} characters in {elapsed:.3f}s")
    win.panel.load(words, unit.text)
    win.panel.toggle(1)
    assert win.panel.words() == ("北", "京", "欢迎", "你")
    win.panel.undo()
    win.savebtn.invoke()
    out = folder / "reviewed.tok"
    export_tok(win.session, out, win.layout)
    assert out.read_bytes() == path.read_bytes()
    win.session.db.close()

    from unittest.mock import patch
    # Export an entire corpus after reviewing only one of three review units.
    base = tuple(["北京", "欢迎", "你", "。"])
    vote = tuple(["北", "京", "欢迎", "你", "。"])
    edited = tuple(["北京", "欢", "迎", "你", "。"])
    units = [Sentence(f"raw#{i}", "".join(base), "", {"Original (COMBO-SEG)": base, "Vote": vote},
                      "Original (COMBO-SEG)") for i in range(1, 4)]
    raw_path = folder / "raw.txt"
    raw_path.write_text("\n".join(s.text for s in units), encoding="utf-8")
    win.session = None
    win.load(raw_path, units, None)
    assert win.export_button.instate(["!disabled"])
    win.opt[2].invoke()
    win.panel.load(edited, units[0].text)
    win.savebtn.invoke()
    win.skipbtn.invoke()
    assert win.index == 2 and "1 reviewed · 1 skipped · 1 pending" in win.counter.get()
    for fallback, expected in [("Original", base), ("Vote", vote)]:
        output = folder / (fallback + ".tok")
        with patch.object(win, "pending_export_choice", return_value=fallback), patch(
                "review_window.filedialog.asksaveasfilename", return_value=str(output)):
            win.export_button.invoke()
        actual = [line.split("\t")[1] for line in output.read_text(encoding="utf-8").splitlines()
                  if line and not line.startswith("#")]
        assert actual == [*edited, *base, *expected]
    with patch.object(win, "pending_export_choice", return_value=None), patch(
            "review_window.filedialog.asksaveasfilename") as choose_path:
        win.export_button.invoke()
        choose_path.assert_not_called()
    win.load(raw_path, units, None)
    assert win.index == 2 and len(win.session.decisions) == 2
    assert win.session.decisions["raw#2"].mode == "Skipped"
    win.move(1)
    win.opt[1].invoke()
    win.savebtn.invoke()
    assert win.session.decisions["raw#2"].mode == "Vote"
    assert "2 reviewed · 0 skipped · 1 pending" in win.counter.get()
    # Invoke the actual Tk key bindings. Holding a key must never approve two sentences.
    fresh = folder / "keyboard.txt"
    fresh.write_text("keyboard fixture", encoding="utf-8")
    win.load(fresh, units, None)
    root.update()
    root.focus_force()
    root.update()
    def press(key, target=root):
        target.event_generate("<KeyPress-" + key + ">")
    def release(key, target=root):
        target.event_generate("<KeyRelease-" + key + ">")
        root.update()
    press("b")
    press("b")
    assert win.index == 1 and win.session.decisions[units[0].sid].mode == "Original"
    release("b")
    win.note_entry.focus_force()
    root.update()
    press("n", win.note_entry)
    release("n", win.note_entry)
    assert win.index == 1 and units[1].sid not in win.session.decisions
    root.focus_force()
    root.update()
    press("n")
    release("n")
    assert win.index == 2 and win.session.decisions[units[1].sid].mode == "Vote"
    press("m")
    release("m", win.panel.edit)
    assert win.panel_visible and win.mode.get() == "Manual" and units[2].sid not in win.session.decisions
    guide = win.panel.guide
    assert guide.topic.get() == "2.1.1 Name of relative" and guide.rules.image_names()
    assert len(guide.items) == 84 and guide.shown[0] == "2.1.1"
    guide.topic.current(next(i for i,row in enumerate(guide.items) if row["id"] == "2.10.9"))
    guide.topic.event_generate("<<ComboboxSelected>>")
    root.update()
    assert guide.shown[0] == "2.10.9" and "过｜不｜去" in guide.rules.get("1.0", "end")
    print("Landing, section excerpts, B/N/M, repeat guard and text-entry guard passed.")
    win.session.db.close()
    from reference_ui import open_reference
    from tkinter import ttk
    reference = open_reference(root)
    book = next(w for w in reference.winfo_children() if isinstance(w, ttk.Notebook))
    upos_page, = [book.nametowidget(tab) for tab in book.tabs() if book.tab(tab, "text") == "UPOS tags"]
    book.select(upos_page)
    root.update()
    labels = [str(widget.cget("text")) for group in upos_page.winfo_children()
              if isinstance(group, ttk.LabelFrame) for widget in group.winfo_children()]
    expected = "ADJ ADV INTJ NOUN PROPN VERB ADP AUX CCONJ DET NUM PART PRON SCONJ PUNCT SYM X".split()
    assert len(labels) == 34 and all(labels.count(code) == 1 for code in expected)
    reference.destroy()
    print("All 17 UPOS tags displayed on one offline References tab.")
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
from reference_ui import treebank, search, traditional_query
assert traditional_query("相对于") == "相對於" and traditional_query("头发") == "頭髮"
from vote_export import write_xlsx
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from i18n import STRINGS, LANGUAGES
assert len(treebank()[1]) == 1004 and len(search("主席")) == 74
assert search("选举") == search("選舉") and search("选举")
assert search("在找")[0][2][:3] == ["你","在","找"]
assert not search("相对于")
assert all(len(row) == len(LANGUAGES) for row in STRINGS.values())
with tempfile.TemporaryDirectory() as directory:
    path = write_xlsx(directory, "test", [result])
    with ZipFile(path) as book:
        wb = ET.fromstring(book.read("xl/workbook.xml"))
        names = [e.get("name") for e in wb.findall(".//{*}sheet")]
        assert names == ["COMBO-SEG","Jieba","HanLP","THULAC","Baidu LAC","PKUSEG","Stanford CoreNLP","Original","Vote"]
        for i,name in enumerate(names,1):
            values = [e.text for e in ET.fromstring(book.read(f"xl/worksheets/sheet{i}.xml")).findall(".//{*}t")]
            assert values[-3:] == [result.sid, result.text, " ｜ ".join(result.systems[name])]
tokens = [{"characterOffsetBegin": i, "characterOffsetEnd": j} for i, j in [(0, 1), (2, 4), (4, 5)]]
assert corenlp_words({"sentences": [{"tokens": tokens}]}, "我 𠮷。") == ["我", "𠮷", "。"]
print("Voter thresholds and UTF-16 offsets passed.")

# Release jobs exercise real model inference with the Python inside each ZIP.
if len(sys.argv) > 2:
    import os
    from setup_runtime import data_dir, prepare_pkuseg, run_command
    from extra_voters import Options, run_corenlp
    from review import compact, validate

    from setup_runtime import prepare, interpreter
    # Use the same bundled runtime, setup entry point and child process as a real import.
    if sys.platform == "darwin":
        project = data_dir()
        from setup_runtime import pip_install, console_python, archive_runtime
        os.environ.update(PIP_NO_INDEX="1", PIP_INDEX_URL="http://127.0.0.1:9/simple",
                          PIP_DISABLE_PIP_VERSION_CHECK="1")
        assert "--no-index" in pip_install("python", print)
        assert not any(project.glob("*.ready"))
        # Reproduce an interruption after venv creation, before pip could upgrade.
        project.mkdir(parents=True, exist_ok=True)
        run_command([console_python(archive_runtime()), "-m", "venv", project/".nlp"], project, print)
        prepare(project, print, ".nlp")
        nlp = interpreter(project, ".nlp")
        run_command([nlp, "-m", "pip", "check"], project, print)
        run_command([nlp, "-c", "from combo_seg import ComboSeg; import pip; assert pip.__version__ == '25.1.1'"], project, print)
        print("Recovered interrupted COMBO-SEG setup with PyPI disabled.")
        prepare(project, print, ".lac")
        with tempfile.TemporaryDirectory() as scratch:
            cache = Path(scratch)
            from hashlib import sha256
            import json
            public_path = Path(sys.argv[3])
            assert sha256(public_path.read_bytes()).hexdigest() == "9421d901d34251c1028034aa2d493d39797d51b9c9d32ca5ce7de45779e7d052"
            units = read_file(public_path).sentences
            assert len(units) == 103
            batch = cache / "lac-test.json"
            voting.put_json(batch, [[s.sid,s.text,s.words] for s in units])
            run_command([interpreter(project, ".lac"), "-u", Path(sys.argv[1]).resolve() / "predict_worker.py", batch, "lac", cache], project, print)
            key = voting.fingerprint(units)
            run_command([nlp, "-u", Path(sys.argv[1]).resolve() / "predict_worker.py", batch, "jieba", cache], project, print)
            words = voting.read_cache(voting.cache_file(cache, "jieba", key), "jieba", key, {s.sid for s in units})
            for sentence in units:
                validate(sentence.text, [w for w in words["tokens"][sentence.sid] if compact(w)])
            print("Jieba segmented all 103 SciDTB dev sentences with PyPI disabled.")
            entry = voting.read_cache(voting.cache_file(cache, "lac", key), "lac", key, {s.sid for s in units})
            for sentence in units:
                # compare() discards whitespace-only model outputs before aligning boundaries.
                validate(sentence.text, [w for w in entry["tokens"][sentence.sid] if compact(w)])
            # Golden token lists from the original Baidu Paddle 2.6.2 CPU predictor.
            all_tokens = [entry["tokens"][s.sid] for s in units]
            digest = sha256(json.dumps(all_tokens, ensure_ascii=False, separators=(",",":")).encode()).hexdigest()
            assert digest == "5b74ca215d3bb004cd63fdc10c1df3e72a7327ae93cd3a03580e52f44cc0f594", digest
            print("Baidu LAC matched the original predictor on all 103 SciDTB dev sentences.")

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
