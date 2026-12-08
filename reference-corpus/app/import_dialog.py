"""Corpus import progress and plain-text layout selection."""
from pathlib import Path
from queue import Queue, Empty
from threading import Event, Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from i18n import tr
from vote_export import write_xlsx
from corpus import Input, plain_input, read_file, reviewed_sentences
from extra_voters import Options
from word_input import END


class ImportDialog:
    def __init__(self, parent, path, finished):
        self.parent, self.path, self.finished = parent, Path(path), finished
        self.window = tk.Toplevel(parent)
        self.window.title(tr("Open corpus"))
        self.window.transient(parent)
        self.window.geometry("620x380")
        self.window.minsize(470, 300)
        self.window.grab_set()
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.body = ttk.Frame(self.window, padding=12)
        self.body.pack(fill="both", expand=True)
        ttk.Label(self.body, text=self.path.name).pack(anchor="w")
        self.status = tk.StringVar(value=tr("Reading corpus…"))
        ttk.Label(self.body, textvariable=self.status, wraplength=560).pack(anchor="w", pady=6)
        self.log = ScrolledText(self.body, height=6, width=1, wrap="char", state="disabled")
        self.log.pack(fill="both", expand=True)
        self.actions = ttk.Frame(self.body)
        self.actions.pack(fill="x", pady=(8,0))
        self.cancel = Event()
        self.cancel_button = ttk.Button(self.actions, text=tr("Cancel"), command=self.close)
        self.cancel_button.pack(side="right", padx=4)
        self.events = Queue()
        self.running = False
        self.run(lambda: read_file(self.path), self.parsed)

    def close(self):
        if self.running:
            self.cancel.set()
            self.cancel_button.configure(state="disabled")
            self.status.set(tr("Stopping after the current operation…"))
        else:
            self.window.destroy()

    def run(self, work, done, failed=None):
        self.running = True

        def worker():
            try:
                self.events.put(("done", work()))
            except Exception as exc:
                self.events.put(("error", str(exc)))

        def poll():
            try:
                while True:
                    kind, item = self.events.get_nowait()
                    if self.cancel.is_set() and kind != "log":
                        self.window.destroy()
                        return
                    if kind == "log":
                        self.line(item)
                    elif kind == "error":
                        self.running = False
                        if failed:
                            failed(item)
                            return
                        self.status.set(tr("Could not open corpus"))
                        self.line(item)
                        self.cancel_button.configure(text=tr("Close"))
                        return
                    else:
                        self.running = False
                        done(item)
                        return
            except Empty:
                self.window.after(80, poll)
        Thread(target=worker, daemon=True).start()
        self.window.after(40, poll)

    def line(self, message):
        self.log.configure(state="normal")
        self.log.insert("end", message+"\n")
        if int(self.log.index("end-1c").split(".")[0]) > 200:
            self.log.delete("1.0", "50.0")
        self.log.see("end")
        self.log.configure(state="disabled")

    def parsed(self, source):
        if isinstance(source, Input):
            self.vote(source)
            return
        nonempty = [s.strip() for s in source if s.strip()]
        single_spans = all(len(s.split()) == 1 for s in nonempty)
        if (self.path.suffix.lower() != ".tok" and single_spans
                and all(END.search(s) and len(END.sub("", s)) > 1 for s in nonempty)):
            self.vote(plain_input(self.path, source, "raw"))
            return
        self.status.set(tr("How are words marked in this file?"))
        for line in source[:8]:
            self.line(line[:240])
        panel = ttk.Frame(self.actions)
        panel.pack(fill="x")
        spaced = any(len(s.split())>1 for s in source if s.strip())
        mode = tk.StringVar(value="spaced" if self.path.suffix.lower()==".tok" and spaced else "raw")
        for value, label in [("raw", "Raw text — use COMBO-SEG as Original"),
                             ("spaced", "Words separated by spaces or tabs — keep supplied tokens"),
                             ("rows", "One token per line — a blank line ends a sentence")]:
            if value != "rows" or self.path.suffix.lower() in (".tok", ".txt"):
                ttk.Radiobutton(panel, text=tr(label), variable=mode, value=value).pack(anchor="w")
        def start():
            try:
                corpus = plain_input(self.path, source, mode.get())
            except ValueError as exc:
                messagebox.showerror(tr("Could not read text"), str(exc), parent=self.window)
                return
            panel.destroy()
            self.vote(corpus)
        ttk.Button(panel, text=tr("Choose voters"), command=start).pack(side="right")

    def vote(self, corpus):
        self.status.set(tr("Choose voters for this corpus"))
        self.log.pack_forget()
        panel = ttk.Frame(self.body)
        panel.pack(fill="both", expand=True, before=self.actions)
        ttk.Label(panel, text=tr("Included: COMBO-SEG, Jieba, HanLP, THULAC")).pack(anchor="w")
        lac = tk.BooleanVar(value=True)
        ttk.Checkbutton(panel, text="Baidu LAC", variable=lac).pack(anchor="w")
        pku = tk.BooleanVar(value=True)
        ttk.Checkbutton(panel, text=tr("PKUSEG (mixed-domain model)"), variable=pku).pack(anchor="w", pady=5)
        core = tk.StringVar()
        row = ttk.Frame(panel)
        row.pack(fill="x", pady=(8, 2))

        def choose():
            path = filedialog.askdirectory(parent=self.window, title=tr("CoreNLP folder with Chinese model JAR"))
            if path:
                core.set(path)

        ttk.Button(row, text=tr("Add Stanford CoreNLP…"), command=choose).pack(side="left")
        ttk.Button(row, text=tr("Remove CoreNLP"), command=lambda: core.set("")).pack(side="left", padx=4)
        ttk.Label(panel, textvariable=core, wraplength=560).pack(anchor="w")
        ttk.Label(panel, text=tr("CoreNLP requires Java and a local CoreNLP folder with the matching Chinese models JAR."),
                  wraplength=550).pack(anchor="w", pady=6)

        def refresh(*_):
            n = 4 + int(lac.get()) + int(pku.get()) + int(bool(core.get()))
            start_button.configure(text=tr("Run voting ({n} voters, majority {m})", n=n, m=n//2+1))

        def start():
            options = Options(lac=lac.get(), pkuseg=pku.get(), corenlp=Path(core.get()) if core.get() else None)
            try:
                options.check()
            except ValueError as exc:
                messagebox.showerror(tr("Check voter setup"), str(exc), parent=self.window)
                return
            panel.destroy()
            start_button.destroy()
            self.log.pack(fill="both", expand=True, before=self.actions)
            self.status.set(tr("Preparing voting for {n} review units…", n=len(corpus.sentences)))
            self.run_vote(corpus, options)

        start_button = ttk.Button(self.actions, command=start)
        start_button.pack(side="right")
        lac.trace_add("write", refresh)
        pku.trace_add("write", refresh)
        core.trace_add("write", refresh)
        refresh()

    def run_vote(self, corpus, options):
        def done(sentences):
            def finish():
                self.window.destroy()
                self.finished(self.path, sentences, corpus.layout)

            def offer():
                if not messagebox.askyesno(tr("Save voting results"), tr("Save an XLSX with one worksheet per voter before starting review?"), parent=self.window):
                    finish()
                    return
                folder = filedialog.askdirectory(parent=self.window, title=tr("Choose a folder for the voting workbook"))
                if not folder:
                    finish()
                    return
                self.status.set(tr("Saving workbook…"))
                self.cancel_button.configure(state="disabled")
                def failed(reason):
                    messagebox.showerror(tr("Export failed"), reason, parent=self.window)
                    self.cancel_button.configure(state="normal")
                    offer()
                self.run(lambda: write_xlsx(folder, self.path.stem, sentences), lambda _: finish(), failed)
            offer()
        def progress(line):
            if self.cancel.is_set():
                raise InterruptedError("Import cancelled.")
            self.events.put(("log", line))
        def failed(reason):
            self.status.set(tr("Voting failed"))
            self.line(reason)
            self.cancel_button.configure(text=tr("Close"))
            def retry():
                retry_button.destroy()
                self.cancel_button.configure(text=tr("Cancel"))
                self.vote(corpus)
            retry_button = ttk.Button(self.actions, text=tr("Choose voters"), command=retry)
            retry_button.pack(side="right")
        self.run(lambda: reviewed_sentences(corpus, progress, options), done, failed)
