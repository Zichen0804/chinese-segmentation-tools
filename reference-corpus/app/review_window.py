"""Desktop review of a directly opened Chinese corpus."""
import os
from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from i18n import tr, selector
from reference_ui import open_reference
from review import Review, offsets
from import_dialog import ImportDialog
from tok_export import BoundaryError, export_tok

class Window:
    def __init__(self,root,storage=None):
        self.root=root;self.storage=storage;self.session=None;self.index=0;self.folder=None
        root.title("Chinese Review 1.4.2")
        root.geometry(f"{min(980, root.winfo_screenwidth()-36)}x{min(720, root.winfo_screenheight()-90)}")
        root.minsize(680, 500)
        self.layout = None
        self.panel_visible = False
        self.main = ttk.Frame(root)
        self.main.pack(fill="both", expand=True)
        self.main.rowconfigure(0, weight=1)
        self.main.columnconfigure(0, weight=3, uniform="workspace")
        root.protocol("WM_DELETE_WINDOW",self.close)
        outer=ttk.Frame(self.main,padding=(12,10));outer.grid(row=0,column=0,sticky="nsew")
        outer.columnconfigure((0,1),weight=1,uniform="side")
        for r in (3,5,8):outer.rowconfigure(r,weight=1)
        bar=ttk.Frame(outer);bar.grid(row=0,column=0,columnspan=2,sticky="ew",pady=(0,8))
        ttk.Button(bar,text=tr("Open corpus…"),command=self.open_file).pack(side="left")
        ttk.Button(bar, text=tr("Reference"), command=lambda: open_reference(root, True)).pack(side="left", padx=3)
        ttk.Label(bar, text=tr("UI language")).pack(side="left", padx=(6, 0))
        selector(bar, self.retranslate).pack(side="left", padx=3)
        self.name=tk.StringVar(value=tr("Select a .tok, .conllu, .doc, .docx or .txt file."))
        ttk.Label(outer,textvariable=self.name).grid(row=12,column=0,columnspan=2,sticky="w")
        self.export_button=ttk.Button(bar,text=tr("Export .tok…"),command=self.export,state="disabled")
        self.export_button.pack(side="right")
        nav=ttk.Frame(outer);nav.grid(row=1,column=0,columnspan=2,sticky="ew")
        self.counter=tk.StringVar();ttk.Label(nav,textvariable=self.counter).pack(side="left")
        self.where=tk.StringVar()
        self.jump=ttk.Entry(nav,width=7,textvariable=self.where);self.jump.pack(side="right")
        self.jump.bind("<Return>",lambda _:self.go())
        self.go_btn=ttk.Button(nav,text=tr("Go to sentence"),command=self.go);self.go_btn.pack(side="right",padx=4)
        self.id=tk.StringVar(value=tr("Sentence"))
        ttk.Label(outer,textvariable=self.id).grid(row=2,column=0,columnspan=2,sticky="w",pady=(6,2))
        self.raw=self.textbox(outer,3,0,2,2)
        self.baselabel=tk.StringVar(value=tr("Original"))
        ttk.Label(outer,textvariable=self.baselabel).grid(row=4,column=0,sticky="w",pady=(8,2))
        ttk.Label(outer,text=tr("Voting result")).grid(row=4,column=1,sticky="w",padx=(4,0),pady=(8,2))
        self.left=self.textbox(outer,5,0,1,4);self.right=self.textbox(outer,5,1,1,4)
        choices=ttk.Frame(outer);choices.grid(row=6,column=0,columnspan=2,sticky="ew",pady=8)
        self.mode=tk.StringVar()
        self.opt=[]
        for key, tag, label in [("B","Original","Keep original"),("N","Vote","Keep vote"),("M","Manual","Enter my own")]:
            b=ttk.Radiobutton(choices,text=f"{tr(label)} ({key})",variable=self.mode,value=tag,command=self.set_choice)
            b.pack(side="left",padx=(0,14));self.opt.append(b)
        self.edit_label=tk.StringVar(value=tr("Reviewed segmentation"))
        ttk.Label(outer,textvariable=self.edit_label).grid(row=7,column=0,columnspan=2,sticky="w")
        self.editor=self.textbox(outer,8,0,2,3)
        note=ttk.Frame(outer);note.grid(row=9,column=0,columnspan=2,sticky="ew",pady=(8,4))
        ttk.Label(note,text=tr("Review note (optional)")).pack(side="left")
        self.note=tk.StringVar();self.note_entry=ttk.Entry(note,textvariable=self.note)
        self.note_entry.pack(side="left",fill="x",expand=True,padx=(8,0))
        footer=ttk.Frame(outer);footer.grid(row=10,column=0,columnspan=2,sticky="ew",pady=5)
        self.prev=ttk.Button(footer,text=tr("Previous"),command=lambda:self.move(self.index-1));self.prev.pack(side="left")
        self.next=ttk.Button(footer,text=tr("Next"),command=lambda:self.move(self.index+1));self.next.pack(side="left",padx=5)
        self.pending=ttk.Button(footer,text=tr("Next pending"),command=self.next_open);self.pending.pack(side="left")
        self.skipbtn = ttk.Button(footer, text=tr("Skip sentence"), command=self.skip_next)
        self.skipbtn.pack(side="left", padx=5)
        self.savebtn=ttk.Button(footer,text=tr("Save decision & continue"),command=self.save_next);self.savebtn.pack(side="right")
        self.status=tk.StringVar(value=tr("You can export at any point in the review."))
        ttk.Label(outer,textvariable=self.status,wraplength=700).grid(row=11,column=0,columnspan=2,sticky="w",pady=(3,0))
        self.panel = None
        self.initial=None; self.manual=None; self.display_mode=""
        self.controls(False)
        self.held = set()
        self.release_jobs = {}
        for key in ("b", "n", "m"):
            root.bind(f"<KeyPress-{key}>", self.shortcut)
            root.bind(f"<KeyRelease-{key}>", self.release_key)

    def release_key(self, event):
        key = event.keysym
        # A synthetic release followed immediately by a press is OS autorepeat.
        if key in self.held and key not in self.release_jobs:
            def clear():
                self.release_jobs.pop(key, None)
                self.held.discard(key)
            self.release_jobs[key] = self.root.after_idle(clear)

    def shortcut(self, event):
        key = event.keysym
        # Caps/Num Lock are harmless. Ctrl, Command, Alt/Option and Meta belong to the OS.
        if not self.session or event.state & (0x4 | 0x8 | 0x20 | 0x40 | 0x80 | 0x20000):
            return
        focus = self.root.focus_get()
        if self.root.grab_current() is not None or not focus or focus.winfo_toplevel() != self.root:
            return
        if focus.winfo_class() in ("Entry", "TEntry", "TCombobox", "Spinbox", "TSpinbox", "Listbox"):
            return
        if focus.winfo_class() == "Text" and str(focus.cget("state")) != "disabled":
            return
        if key in self.release_jobs:
            self.root.after_cancel(self.release_jobs.pop(key))
        if key in self.held:
            return "break"
        self.held.add(key)
        self.mode.set({"b": "Original", "n": "Vote", "m": "Manual"}[key])
        self.set_choice()
        if key != "m":
            self.save_next()
        return "break"


    def retranslate(self):
        session, layout, index = self.session, self.layout, self.index
        geometry = self.root.geometry()
        if session:
            mode, words, note = self.form()
            draft = self.manual if mode != "Manual" else words
            initial = self.initial
            history = list(self.panel.history) if mode == "Manual" else []
        self.main.destroy()
        self.__init__(self.root, self.storage)
        if session:
            self.session, self.layout, self.index = session, layout, index
            self.controls(True)
            self.name.set(session.path.name)
            self.show()
            self.display_mode = ""
            self.manual = draft
            self.mode.set(mode)
            self.set_choice()
            if history:
                self.panel.history = history
                self.panel.update_preview()
            self.note.set(note)
            self.initial = initial
        self.root.geometry(geometry)

    def textbox(self,parent,r,c,cols,height):
        font="TkTextFont"
        w=ScrolledText(parent,height=height,width=1,wrap="char",font=font,padx=8,pady=6,
                       relief="solid",borderwidth=1,state="disabled",undo=False)
        w.grid(row=r,column=c,columnspan=cols,sticky="nsew",padx=(0,4) if cols==1 and c==0 else (4,0) if cols==1 else 0)
        w.tag_configure("diff",background="#ffecaa",foreground="#202020")
        return w

    def controls(self,enabled):
        for w in [*self.opt,self.jump,self.go_btn,self.prev,self.next,self.pending,self.skipbtn,self.savebtn,self.note_entry]:
            w.configure(state="normal" if enabled else "disabled")

    def fill(self,widget,items,other=None):
        widget.configure(state="normal");widget.delete("1.0","end")
        if isinstance(items,str):widget.insert("end",items)
        elif other is None:
            widget.insert("end", " ｜ ".join(items))
        else:
            theirs = offsets(other)
            edges=set(zip(theirs[:-1],theirs[1:]))
            bounds=offsets(items)
            args = []
            for i,word in enumerate(items):
                if i: args.extend((" ｜ ", ()))
                tag="diff" if other is not None and (bounds[i],bounds[i+1]) not in edges else ""
                args.extend((word, (tag,) if tag else ()))
            if args:
                widget.insert("end", *args)
        widget.configure(state="disabled")

    @property
    def current(self):
        return self.session.sentences[self.index]

    def form(self):
        return self.mode.get(), self.panel.words() if self.mode.get()=="Manual" else (),self.note.get()

    def abandon(self):
        if self.initial is None or self.initial==self.form():return True
        response=messagebox.askyesnocancel(tr("Unsaved sentence"),tr("Save this sentence decision before leaving it?"),parent=self.root)
        if response is None:return False
        return self.persist() if response else True

    def open_file(self):
        from landing import choose_file
        path = choose_file(self.root)
        if path and self.abandon():
            ImportDialog(self.root, path, self.load)

    def load(self, path, sentences, layout):
        try:
            incoming = Review(path, sentences, self.storage)
        except Exception as exc:
            messagebox.showerror(tr("Could not open corpus"), str(exc), parent=self.root)
            return
        if self.session:
            self.session.db.close()
        self.session = incoming
        self.layout = layout
        self.name.set(incoming.path.name)
        self.controls(True)
        self.index=next((i for i,s in enumerate(incoming.sentences) if s.sid not in incoming.decisions),0)
        self.show()

    def show(self):
        s=self.current;d=self.session.decisions.get(s.sid)
        self.id.set(tr("Sentence ID")+"   "+s.sid)
        self.fill(self.raw,s.text);self.fill(self.left,s.original,s.vote);self.fill(self.right,s.vote,s.original)
        self.baselabel.set(tr(s.baseline))
        same_boundaries = offsets(s.original) == offsets(s.vote)
        self.mode.set(d.mode if d and d.mode != "Skipped" else "");self.note.set(d.note if d else "")
        self.manual=d.words if d and d.mode=="Manual" else None
        self.display_mode="";self.set_choice();self.initial=self.form()
        self.where.set(str(self.index+1));self.refresh()
        decision_status = "Awaiting your decision."
        if d:
            decision_status = "Skipped. Export uses Original." if d.mode == "Skipped" else tr("Saved decision: {mode}", mode=tr({"Vote":"Keep vote","Manual":"Manual segmentation","Original":"Original"}[d.mode]))
        names = [name for name in s.systems if name not in (s.baseline, "Vote")]
        details = s.status
        if names:
            count = len(names)
            summary = tr("Voters: {v}. Majority: {m}/{n}.", v=", ".join(names), m=count//2+1, n=count)
            diagnostic = s.status.split(f"{count} voters (", 1)[0].strip()
            details = " ".join(part for part in (diagnostic, summary) if part)
        self.status.set(tr(decision_status) + "  " +
            tr("The two segmentations agree." if same_boundaries else "Yellow marks words with different boundaries.") +
            (("  " + details) if details and details != "aligned" else ""))

    def refresh(self):
        total=len(self.session.sentences);saved=len(self.session.decisions)
        skipped = sum(d.mode == "Skipped" for d in self.session.decisions.values())
        self.counter.set(tr("Sentence {i}/{n}     {r} reviewed · {s} skipped · {p} pending", i=self.index+1, n=total, r=saved-skipped, s=skipped, p=total-saved))
        self.skipbtn.configure(state="normal" if self.current.sid not in self.session.decisions else "disabled")
        self.prev.configure(state="normal" if self.index>0 else "disabled")
        self.next.configure(state="normal" if self.index+1<total else "disabled")
        self.pending.configure(state="normal" if saved<total else "disabled")
        self.export_button.configure(state="normal")

    def show_panel(self, visible):
        if visible == self.panel_visible:
            return
        self.panel_visible = visible
        window = self.root
        if visible:
            if self.panel is None:
                from manual_panel import ManualPanel
                self.panel = ManualPanel(self.main, lambda words: self.fill(self.editor, words))
            self.closed_width = window.winfo_width()
            self.main.columnconfigure(1, weight=2, uniform="workspace")
            self.panel.grid(row=0, column=1, sticky="nsew")
            if window.state() == "normal":
                width = min(max(self.closed_width + 420, 1050), window.winfo_screenwidth()-32)
                x = max(0, min(window.winfo_x(), window.winfo_screenwidth()-width-16))
                window.geometry(f"{width}x{window.winfo_height()}+{x}+{max(0,window.winfo_y())}")
        else:
            self.panel.grid_remove()
            self.main.columnconfigure(1, weight=0, uniform="")
            if window.state() == "normal":
                window.geometry(f"{self.closed_width}x{window.winfo_height()}")

    def set_choice(self):
        mode = self.mode.get()
        if self.display_mode == "Manual":
            self.manual = self.panel.words()
        self.show_panel(mode == "Manual")
        s = self.current
        if mode == "Manual":
            self.edit_label.set(tr("Your segmentation"))
            if self.display_mode != "Manual":
                self.panel.load(self.manual if self.manual is not None else s.vote, s.text)
            self.panel.edit.focus_set()
        else:
            self.edit_label.set(tr("Reviewed segmentation"))
            self.fill(self.editor,s.original if mode=="Original" else s.vote if mode=="Vote" else "")
        self.display_mode = mode

    def persist(self):
        try:
            mode, manual, note = self.form()
            if self.layout and mode:
                words = manual if mode == "Manual" else self.current.original if mode == "Original" else self.current.vote
                self.layout.check(self.current, words)
            self.session.save(self.current, mode, manual, note)
        except Exception as exc:
            messagebox.showerror(tr("Could not save decision"),str(exc),parent=self.root);return False
        self.initial=self.form();self.refresh()
        return True

    def save_next(self):
        if self.persist():
            self.advance()

    def skip_next(self):
        if self.current.sid in self.session.decisions:
            return
        if self.form()[:2] != self.initial[:2] and not messagebox.askokcancel(
                tr("Skip sentence"), tr("Discard this unsaved segmentation and skip this sentence?"),
                parent=self.root):
            return
        try:
            self.session.save(self.current, "Skipped", (), self.note.get())
        except Exception as exc:
            messagebox.showerror(tr("Could not skip sentence"), str(exc), parent=self.root)
            return
        self.advance()

    def advance(self):
        i = self.find_open()
        if i is not None:
            self.index = i
        self.show()
        if i is None:
            self.status.set(tr("No pending sentences. You can export or revisit any sentence."))

    def find_open(self):
        total=len(self.session.sentences)
        for k in range(1,total+1):
            i=(self.index+k)%total
            if self.session.sentences[i].sid not in self.session.decisions:return i
        return None

    def move(self,i):
        if i!=self.index and 0<=i<len(self.session.sentences) and self.abandon():
            self.index=i;self.show()

    def go(self):
        try:i=int(self.where.get())-1
        except ValueError:i=-1
        if 0<=i<len(self.session.sentences):self.move(i)
        else:messagebox.showinfo(tr("Go to sentence"),tr("Enter a sentence number from 1 to {n}.", n=len(self.session.sentences)),parent=self.root)

    def next_open(self):
        i=self.find_open()
        if i is not None:self.move(i)

    def pending_export_choice(self, count):
        dialog = tk.Toplevel(self.root)
        dialog.title(tr("Export pending sentences"))
        dialog.transient(self.root)
        dialog.resizable(False, False)
        panel = ttk.Frame(dialog, padding=16)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text=tr("Choose the segmentation for {n} pending sentence(s).", n=count),
                  wraplength=420).pack(anchor="w")
        ttk.Label(panel, text=tr("Saved reviews use your decisions. Skipped sentences use Original. "
                  "Pending sentences stay pending after export."), wraplength=420).pack(anchor="w", pady=8)
        row = ttk.Frame(panel)
        row.pack(anchor="e", pady=(4, 0))
        result = None
        def choose(value):
            nonlocal result
            result = value
            dialog.destroy()
        for value, label in [(None, "Cancel"), ("Vote", "Use vote"), ("Original", "Use original")]:
            button = ttk.Button(row, text=tr(label), command=lambda v=value: choose(v))
            button.pack(side="left", padx=3)
        button.focus_set()
        dialog.bind("<Escape>", lambda _: choose(None))
        dialog.grab_set()
        self.root.wait_window(dialog)
        return result

    def export(self):
        if not self.abandon():
            return
        remaining = len(self.session.sentences) - len(self.session.decisions)
        pending = self.pending_export_choice(remaining) if remaining else None
        if remaining and pending is None:
            return
        stem = self.session.path.stem
        path = filedialog.asksaveasfilename(parent=self.root, title=tr("Export reviewed tokens"),
                    initialdir=self.session.path.parent, initialfile=stem+"_revised.tok",
                    defaultextension=".tok", filetypes=[("DISRPT tokens", "*.tok")])
        if not path:
            return
        try:
            export_tok(self.session, path, self.layout, pending)
        except BoundaryError as exc:
            self.index = next(i for i,s in enumerate(self.session.sentences) if s.sid == exc.sid)
            self.show()
            messagebox.showerror(tr("Review this word boundary"), str(exc), parent=self.root)
            return
        except (OSError, ValueError) as exc:
            messagebox.showerror(tr("Export failed"), str(exc), parent=self.root)
            return
        self.status.set(tr("Exported {path}", path=path))

    def close(self):
        if self.abandon():
            if self.session:self.session.db.close()
            self.root.destroy()


if __name__=="__main__":
    base=Path(sys.base_prefix)/("tcl" if os.name=="nt" else "lib")
    for var,folder in (("TCL_LIBRARY","tcl8.6"),("TK_LIBRARY","tk8.6")):
        if (base/folder).is_dir():os.environ[var]=str(base/folder)
    root = tk.Tk()
    def launch(path=None):
        window = Window(root)
        if path:
            root.after_idle(lambda: ImportDialog(root, Path(path), window.load))
        else:
            root.after_idle(lambda: open_reference(root, True))
    if len(sys.argv) == 3 and sys.argv[1] == "--open-corpus":
        launch(sys.argv[2])
    elif sys.argv[1:] == ["--reference"]:
        launch()
    else:
        from landing import Landing
        Landing(root, launch)
    root.mainloop()
