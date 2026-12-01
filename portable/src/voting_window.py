# SPDX-License-Identifier: GPL-3.0-or-later
"""Windows desktop interface for the Chinese retokenization voting tool."""
import os
import sys
from pathlib import Path
import queue
import re
import subprocess
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

import voting
from setup_runtime import data_dir, interpreter, prepare

APP = Path(__file__).resolve().parent
FORMATS = {
    "One tokenized sentence per line": "lines",
    "Automatic · use file structure": "auto",
    "Token rows grouped into sentence blocks": "blocks",
}
LABELS = {"combo": "COMBO-SEG", "jieba": "Jieba", "hanlp": "HanLP",
          "thulac": "THULAC", "lac": "Baidu LAC"}


def guess_format(path):
    if path.suffix.lower() in (".conllu",".docx"):
        return "auto"
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if not line.strip():
                continue
            if line.startswith("#") or re.match(r"^\d+(?:[.-]\d+)?\t", line):
                return "auto"
            return "lines"
    raise ValueError("This file is empty.")


class Stopped(Exception):
    pass


def run_vote(corpus, project, layout, output, companion, send, stop):
    """Run each missing model in its own Python process, then use the CLI exporter."""
    cache = project / "votes-cache"
    sentences, source = voting.read_sentences(corpus, companion, layout)
    if not sentences:
        raise ValueError("This file contains no sentences.")
    key = voting.fingerprint(sentences)
    send("log", f"Read {len(sentences):,} sentences ({source}).")
    if corpus.suffix.lower() == ".docx":
        send("log", "Raw text · COMBO-SEG provides the baseline and casts one of the five votes.")
    if stop.is_set():
        raise Stopped()
    send("log", "Checking the bundled app and tokenizer packages…")
    prepare(project, lambda message: send("log", message))
    base = [str(APP / "voting.py"), str(corpus), "--format", layout, "--cache", str(cache)]
    if companion:
        base.extend(["--conllu", str(companion)])
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}

    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    env["PYTHONNOUSERSITE"] = "1"

    def execute(engine_env, args):
        command = [str(interpreter(project, engine_env)), "-u", *base, *args]
        with subprocess.Popen(command, cwd=project, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
            for line in proc.stdout:
                if line.strip():
                    send("log", line.rstrip())
            if proc.wait():
                raise RuntimeError("The subprocess stopped. See the last lines in the run log.")

    for i, (name, label) in enumerate(LABELS.items()):
        if stop.is_set():
            raise Stopped()
        send("stage", (i, label))
        if voting.cache_file(cache, name, key).is_file():
            send("log", f"{label} — cached predictions found. The export step validates them.")
        else:
            send("log", f"{label} — loading model and tokenizing.")
            execute(".lac" if name == "lac" else ".nlp", ["--predict", name])
    if stop.is_set():
        raise Stopped()
    send("stage", (5, "Writing the .tok file and Excel report"))
    output.mkdir(parents=True, exist_ok=True)
    folder_name = corpus.stem + "_voted"
    if (output / folder_name).exists():
        output = Path(tempfile.mkdtemp(prefix="repeat-", dir=output))
    execute(".nlp", ["--cached-only", "--out", str(output)])
    folder = output / folder_name
    files = (folder / (corpus.stem + "_audit.xlsx"), folder / (folder_name + ".tok"))
    if not all(path.is_file() for path in files):
        raise RuntimeError("The run ended before both output files could be verified.")
    return files


class Window:
    def __init__(self, root):
        self.root = root
        root.title("UDiscourse · Chinese tokenization")
        root.minsize(620, 530)
        root.geometry("800x650")
        ttk.Style(root).configure("Title.TLabel", font=("Segoe UI", 20, "bold"))
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.running = False
        self.files = None
        self.corpus = tk.StringVar()
        self.output = tk.StringVar(value=str(Path.home()/"UDiscourse results"))
        self.companion = tk.StringVar()
        self.layout = tk.StringVar(value=next(iter(FORMATS)))
        self.status = tk.StringVar(value="Choose a corpus to begin.")
        panel = ttk.Frame(root, padding=(20, 14))
        panel.pack(fill="both", expand=True)
        panel.columnconfigure(1, weight=1)
        panel.rowconfigure(10, weight=1)
        self.controls = []
        ttk.Label(panel, text="Chinese tokenization voting", style="Title.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 12))
        self.path_row(panel, 2, "Corpus or Word file", self.corpus, self.pick_corpus)
        ttk.Label(panel, text="File layout").grid(row=3, column=0, sticky="w")
        self.formats = ttk.Combobox(panel, textvariable=self.layout, values=list(FORMATS),
                                    state="readonly")
        self.formats.grid(row=3, column=1, columnspan=2, sticky="ew", pady=4)
        self.formats.bind("<<ComboboxSelected>>", lambda _: self.update_layout())
        self.companion_widgets = self.path_row(panel, 4, "Companion (optional)", self.companion,
                                               self.pick_companion, editable=True)
        self.path_row(panel, 5, "Save results in", self.output, self.pick_output)
        bar = ttk.Frame(panel)
        bar.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(12, 6))
        self.run = ttk.Button(bar, text="Run voting", command=self.start)
        self.run.pack(side="left")
        self.stop_button = ttk.Button(bar, text="Stop after this step", command=self.request_stop,
                                      state="disabled")
        self.stop_button.pack(side="left", padx=8)
        ttk.Label(panel, textvariable=self.status, wraplength=540).grid(row=7, column=0,
                columnspan=3, sticky="w", pady=(4, 2))
        self.progress = ttk.Progressbar(panel, maximum=6)
        self.progress.grid(row=8, column=0, columnspan=3, sticky="ew", pady=(2, 8))
        ttk.Label(panel, text="Run log").grid(row=9, column=0, sticky="w")
        self.log = ScrolledText(panel, height=7, wrap="word", state="disabled",
                                font=("Consolas", 10), borderwidth=1)
        self.log.grid(row=10, column=0, columnspan=3, sticky="nsew", pady=(3, 8))
        self.links = []
        footer = ttk.Frame(panel)
        footer.grid(row=11, column=0, columnspan=3, sticky="w")
        for i, label in enumerate(("Open Excel report", "Open voted .tok folder")):
            btn = ttk.Button(footer, text=label, state="disabled",
                             command=lambda index=i: self.open_result(index))
            btn.pack(side="left", padx=(0, 8))
            self.links.append(btn)
        self.update_layout()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(100, self.poll)

    def path_row(self, panel, row, label, variable, action, editable=False):
        ttk.Label(panel, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12))
        state = "normal" if editable else "readonly"
        field = ttk.Entry(panel, textvariable=variable, state=state)
        field.grid(row=row, column=1, sticky="ew", pady=4)
        btn = ttk.Button(panel, text="Browse…", command=action)
        btn.grid(row=row, column=2, padx=(8, 0), pady=4)
        self.controls.extend([(field, state), (btn, "normal")])
        return field, btn

    def update_layout(self):
        fixed = Path(self.corpus.get()).suffix.lower() in (".docx", ".conllu")
        self.formats.configure(state="disabled" if self.running or fixed else "readonly")
        enabled = FORMATS[self.layout.get()] == "auto" and not self.running and not fixed
        for widget in self.companion_widgets:
            widget.configure(state="normal" if enabled else "disabled")

    def pick_corpus(self):
        path = filedialog.askopenfilename(title="Choose a corpus or Word document",
                    filetypes=[("Corpus and Word files", ("*.tok","*.conllu","*.docx")),
                               ("Tokenized text", "*.tok"), ("CoNLL-U", "*.conllu"),
                               ("Word document", "*.docx"), ("All files", "*.*")])
        if path:
            try:
                selected = guess_format(Path(path))
            except (OSError, ValueError) as exc:
                messagebox.showerror("Could not read corpus", str(exc))
                return
            self.corpus.set(path)
            self.companion.set("")
            self.layout.set(next(label for label, value in FORMATS.items() if value == selected))
            self.update_layout()
            suffix = Path(path).suffix.lower()
            if suffix == ".docx":
                self.status.set("Word text · COMBO-SEG supplies the starting words. Click Run voting.")
            elif suffix == ".conllu":
                self.status.set("CoNLL-U · Reading words and sentence IDs from the file. Click Run voting.")
            else:
                self.status.set("Check the file layout, then click Run voting.")
            self.clear_results()

    def pick_companion(self):
        path = filedialog.askopenfilename(title="Choose the matching sentence annotations",
                    filetypes=[("CoNLL-U file", "*.conllu"), ("All files", "*.*")])
        if path:
            self.companion.set(path)

    def pick_output(self):
        path = filedialog.askdirectory(title="Choose where to save results")
        if path:
            self.output.set(path)

    def clear_results(self):
        self.files = None
        for link in self.links:
            link.configure(state="disabled")

    def set_running(self, active):
        self.running = active
        for widget, state in self.controls:
            widget.configure(state="disabled" if active else state)
        self.formats.configure(state="disabled" if active else "readonly")
        self.run.configure(state="disabled" if active else "normal")
        self.stop_button.configure(state="normal" if active else "disabled")
        self.update_layout()

    def start(self):
        project = data_dir()
        corpus = Path(self.corpus.get())
        layout = FORMATS[self.layout.get()]
        companion = Path(self.companion.get()) if layout == "auto" and self.companion.get() else None
        if not corpus.is_file() or (companion and not companion.is_file()):
            messagebox.showinfo("Select a file", "Choose an existing corpus and, if specified, an existing companion.")
            return
        if not self.output.get():
            messagebox.showinfo("Select the results folder", "Choose where to save the two output files.")
            return
        output = Path(self.output.get())
        self.clear_results()
        self.stop.clear()
        self.set_running(True)
        self.progress.configure(value=0)
        self.status.set("Reading corpus…")
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

        def work():
            def send(kind, value):
                self.events.put((kind, value))
            try:
                files = run_vote(corpus, project, layout, output, companion, send, self.stop)
                send("done", files)
            except Stopped:
                send("stopped", "Stopped. Completed tokenizer predictions are available for the next run.")
            except Exception as exc:
                send("error", str(exc))
        threading.Thread(target=work, daemon=True).start()

    def append(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        if int(self.log.index("end-1c").split(".")[0]) > 1500:
            self.log.delete("1.0", "201.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def poll(self):
        for _ in range(100):
            try:
                name, value = self.events.get_nowait()
            except queue.Empty:
                break
            if name == "log":
                self.append(value)
            elif name == "stage":
                i, stage = value
                self.progress.configure(value=i)
                self.status.set(f"Step {i+1} of 6 · {stage}")
                if i == 5:
                    self.stop_button.configure(state="disabled")
            else:
                self.set_running(False)
                if name == "done":
                    self.files = value
                    self.progress.configure(value=6)
                    self.status.set("Finished. The voted corpus and Excel report are ready.")
                    self.append(f"Excel report: {value[0]}\nVoted corpus: {value[1]}")
                    for link in self.links:
                        link.configure(state="normal")
                else:
                    self.status.set("Run stopped." if name == "stopped" else "Run failed. See the run log below.")
                    self.append(value)
        self.root.after(100, self.poll)

    def request_stop(self):
        self.stop.set()
        self.stop_button.configure(state="disabled")
        self.append("Stop requested. Waiting for the current step to finish.")

    def open_result(self, index):
        path = self.files[index]
        try:
            target = str(path if index == 0 else path.parent)
            if sys.platform == "darwin":
                subprocess.run(["/usr/bin/open", target], check=True)
            else:
                os.startfile(target)
        except (OSError, subprocess.SubprocessError) as exc:
            messagebox.showerror("Could not open the result", str(exc))

    def close(self):
        if self.running:
            messagebox.showinfo("Voting is running", "Wait for the run to finish, or click Stop after this step.")
        else:
            self.root.destroy()


if __name__ == "__main__":
    # The portable CPython distribution carries Tcl and Tk alongside its stdlib.
    base = Path(sys.base_prefix) / ("tcl" if os.name == "nt" else "lib")
    for variable, subdir in (("TCL_LIBRARY","tcl8.6"),("TK_LIBRARY","tk8.6")):
        if (base/subdir).is_dir():
            os.environ[variable] = str(base/subdir)
    root = tk.Tk()
    Window(root)
    root.mainloop()
