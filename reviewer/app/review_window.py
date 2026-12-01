# SPDX-License-Identifier: GPL-3.0-or-later
"""Desktop sentence-by-sentence review of a Chinese Voting audit workbook."""
import os
from pathlib import Path
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from review import Review, compact, offsets

class Window:
    def __init__(self,root,storage=None):
        self.root=root;self.storage=storage;self.session=None;self.index=0;self.folder=None
        root.title("Chinese Review");root.geometry("1030x748");root.minsize(720,580)
        root.protocol("WM_DELETE_WINDOW",self.close)
        outer=ttk.Frame(root,padding=(16,12));outer.pack(fill="both",expand=True)
        outer.columnconfigure((0,1),weight=1,uniform="side")
        for r in (3,5,8):outer.rowconfigure(r,weight=1)
        bar=ttk.Frame(outer);bar.grid(row=0,column=0,columnspan=2,sticky="ew",pady=(0,8))
        ttk.Button(bar,text="Open voting workbook…",command=self.open_file).pack(side="left")
        self.name=tk.StringVar(value="Select a *_audit.xlsx file")
        ttk.Label(bar,textvariable=self.name).pack(side="left",padx=10)
        self.export_button=ttk.Button(bar,text="Export revised files…",command=self.export,state="disabled")
        self.export_button.pack(side="right")
        nav=ttk.Frame(outer);nav.grid(row=1,column=0,columnspan=2,sticky="ew")
        self.counter=tk.StringVar();ttk.Label(nav,textvariable=self.counter).pack(side="left")
        self.where=tk.StringVar()
        self.jump=ttk.Entry(nav,width=7,textvariable=self.where);self.jump.pack(side="right")
        self.jump.bind("<Return>",lambda _:self.go())
        self.go_btn=ttk.Button(nav,text="Go to sentence",command=self.go);self.go_btn.pack(side="right",padx=4)
        self.id=tk.StringVar(value="Sentence")
        ttk.Label(outer,textvariable=self.id).grid(row=2,column=0,columnspan=2,sticky="w",pady=(6,2))
        self.raw=self.textbox(outer,3,0,2,2)
        self.baselabel=tk.StringVar(value="Original")
        ttk.Label(outer,textvariable=self.baselabel).grid(row=4,column=0,sticky="w",pady=(8,2))
        ttk.Label(outer,text="Voting result").grid(row=4,column=1,sticky="w",padx=(4,0),pady=(8,2))
        self.left=self.textbox(outer,5,0,1,4);self.right=self.textbox(outer,5,1,1,4)
        choices=ttk.Frame(outer);choices.grid(row=6,column=0,columnspan=2,sticky="ew",pady=8)
        self.mode=tk.StringVar()
        self.opt=[]
        for tag,label in [("Original","Keep original"),("Vote","Keep vote"),("Manual","Enter my own")]:
            b=ttk.Radiobutton(choices,text=label,variable=self.mode,value=tag,command=self.set_choice)
            b.pack(side="left",padx=(0,14));self.opt.append(b)
        self.edit_label=tk.StringVar(value="Reviewed segmentation")
        ttk.Label(outer,textvariable=self.edit_label).grid(row=7,column=0,columnspan=2,sticky="w")
        self.editor=self.textbox(outer,8,0,2,3)
        note=ttk.Frame(outer);note.grid(row=9,column=0,columnspan=2,sticky="ew",pady=(8,4))
        ttk.Label(note,text="Review note (optional)").pack(side="left")
        self.note=tk.StringVar();self.note_entry=ttk.Entry(note,textvariable=self.note)
        self.note_entry.pack(side="left",fill="x",expand=True,padx=(8,0))
        footer=ttk.Frame(outer);footer.grid(row=10,column=0,columnspan=2,sticky="ew",pady=5)
        self.prev=ttk.Button(footer,text="Previous",command=lambda:self.move(self.index-1));self.prev.pack(side="left")
        self.next=ttk.Button(footer,text="Next",command=lambda:self.move(self.index+1));self.next.pack(side="left",padx=5)
        self.pending=ttk.Button(footer,text="Next unreviewed",command=self.next_open);self.pending.pack(side="left")
        self.savebtn=ttk.Button(footer,text="Save decision & continue",command=self.save_next);self.savebtn.pack(side="right")
        self.status=tk.StringVar(value="A saved decision is required for every sentence before final export.")
        ttk.Label(outer,textvariable=self.status,wraplength=700).grid(row=11,column=0,columnspan=2,sticky="w",pady=(3,0))
        self.initial=None; self.manual=None; self.display_mode=""
        self.controls(False)

    def textbox(self,parent,r,c,cols,height):
        font="TkTextFont"
        w=ScrolledText(parent,height=height,width=1,wrap="char",font=font,padx=8,pady=6,
                       relief="solid",borderwidth=1,state="disabled",undo=False)
        w.grid(row=r,column=c,columnspan=cols,sticky="nsew",padx=(0,4) if cols==1 and c==0 else (4,0) if cols==1 else 0)
        w.tag_configure("diff",background="#ffecaa",foreground="#202020")
        return w

    def controls(self,enabled):
        for w in [*self.opt,self.jump,self.go_btn,self.prev,self.next,self.pending,self.savebtn,self.note_entry]:
            w.configure(state="normal" if enabled else "disabled")

    def fill(self,widget,items,other=None):
        widget.configure(state="normal");widget.delete("1.0","end")
        if isinstance(items,str):widget.insert("end",items)
        else:
            edges=set(zip(offsets(other or ())[:-1],offsets(other or ())[1:]))
            bounds=offsets(items)
            for i,word in enumerate(items):
                if i:widget.insert("end"," ｜ ")
                tag="diff" if other is not None and (bounds[i],bounds[i+1]) not in edges else ""
                widget.insert("end",word,tag)
        widget.configure(state="disabled")

    @property
    def current(self):
        return self.session.sentences[self.index]

    def form(self):
        return self.mode.get(), self.editor.get("1.0","end-1c") if self.mode.get()=="Manual" else "",self.note.get()

    def abandon(self):
        if self.initial is None or self.initial==self.form():return True
        response=messagebox.askyesnocancel("Unsaved sentence","Save this sentence decision before leaving it?",parent=self.root)
        if response is None:return False
        return self.persist() if response else True

    def open_file(self):
        path=filedialog.askopenfilename(parent=self.root,title="Open Chinese Voting audit",filetypes=[("Voting workbook","*.xlsx")])
        if path and self.abandon():self.load(path)

    def load(self,path):
        try: incoming=Review(path,self.storage)
        except Exception as exc:
            messagebox.showerror("Could not open workbook",str(exc),parent=self.root);return
        if self.session:self.session.db.close()
        self.session=incoming;self.folder=None
        self.name.set(incoming.path.name);self.controls(True)
        self.index=next((i for i,s in enumerate(incoming.sentences) if s.sid not in incoming.decisions),0)
        self.show()

    def show(self):
        s=self.current;d=self.session.decisions.get(s.sid)
        self.id.set("Sentence ID   "+s.sid)
        self.fill(self.raw,s.text);self.fill(self.left,s.original,s.vote);self.fill(self.right,s.vote,s.original)
        self.baselabel.set(s.baseline)
        self.opt[0].configure(text="Keep baseline" if s.baseline!="Original" else "Keep original")
        same_boundaries = offsets(s.original) == offsets(s.vote)
        self.opt[1].configure(state="disabled" if same_boundaries else "normal")
        self.mode.set(d.mode if d else "");self.note.set(d.note if d else "")
        self.manual=" ".join(d.words) if d and d.mode=="Manual" else None
        self.display_mode="";self.set_choice();self.initial=self.form()
        self.where.set(str(self.index+1));self.refresh()
        self.status.set(("Saved decision: "+d.mode if d else "Awaiting your decision.")+
            ("  The two segmentations agree." if same_boundaries else "  Yellow marks words with different boundaries.")+
            (("  "+s.status) if s.status and s.status!="aligned" else ""))

    def refresh(self):
        total=len(self.session.sentences);saved=len(self.session.decisions)
        self.counter.set(f"Sentence {self.index+1} of {total}     ·     {saved} of {total} reviewed")
        self.prev.configure(state="normal" if self.index>0 else "disabled")
        self.next.configure(state="normal" if self.index+1<total else "disabled")
        self.pending.configure(state="normal" if saved<total else "disabled")
        self.export_button.configure(state="normal" if saved==total else "disabled")

    def set_choice(self):
        if self.display_mode=="Manual":
            self.manual=self.editor.get("1.0","end-1c")
        mode=self.mode.get();s=self.current
        if mode=="Manual":
            self.edit_label.set("Your segmentation · insert spaces between words; keep every character and punctuation mark")
            self.fill(self.editor,self.manual if self.manual is not None else " ".join(s.vote))
            self.editor.configure(state="normal");self.editor.focus_set()
        else:
            self.edit_label.set("Reviewed segmentation")
            self.fill(self.editor,s.original if mode=="Original" else s.vote if mode=="Vote" else "")
        self.display_mode=mode

    def persist(self):
        try:
            self.session.save(self.current,self.mode.get(),self.editor.get("1.0","end-1c").split(),self.note.get())
        except Exception as exc:
            messagebox.showerror("Could not save decision",str(exc),parent=self.root);return False
        self.initial=self.form();self.refresh()
        return True

    def save_next(self):
        if self.persist():
            i=self.find_open()
            if i is None:self.status.set("Every sentence has a saved decision. Choose Export revised files.")
            else:self.index=i;self.show()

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
        else:messagebox.showinfo("Go to sentence","Enter a sentence number from 1 to "+str(len(self.session.sentences))+".",parent=self.root)

    def next_open(self):
        i=self.find_open()
        if i is not None:self.move(i)

    def export(self):
        if self.form()!=self.initial and not self.persist():return
        path=filedialog.askdirectory(parent=self.root,title="Choose the parent folder for the two revised files",initialdir=str(self.session.path.parent))
        if not path:return
        try:
            self.root.configure(cursor="watch");self.root.update_idletasks()
            self.folder=self.session.export(path)
        except Exception as exc:
            messagebox.showerror("Export failed",str(exc),parent=self.root);return
        finally:self.root.configure(cursor="")
        self.status.set("Exported to "+str(self.folder))
        if messagebox.askyesno("Review exported","The revised workbook and token file are ready. Open their folder?",parent=self.root):
            try:
                if sys.platform=="win32":os.startfile(self.folder)
                else:subprocess.Popen(["open" if sys.platform=="darwin" else "xdg-open",str(self.folder)])
            except OSError as exc:messagebox.showerror("Could not open folder",str(exc),parent=self.root)

    def close(self):
        if self.abandon():
            if self.session:self.session.db.close()
            self.root.destroy()


if __name__=="__main__":
    base=Path(sys.base_prefix)/("tcl" if os.name=="nt" else "lib")
    for var,folder in (("TCL_LIBRARY","tcl8.6"),("TK_LIBRARY","tk8.6")):
        if (base/folder).is_dir():os.environ[var]=str(base/folder)
    root=tk.Tk();Window(root);root.mainloop()
