"""Small Windows opening window mirroring the native Mac launch choices."""
import tkinter as tk
from tkinter import filedialog, ttk

from i18n import selector, tr


def choose_file(parent):
    return filedialog.askopenfilename(parent=parent, title=tr("Open Chinese corpus"),
        filetypes=[(tr("Supported corpus files"), "*.tok *.conllu *.doc *.docx *.txt"),
                   (tr("Token files"), "*.tok"), ("CoNLL-U", "*.conllu"),
                   (tr("Word documents"), "*.doc *.docx"), (tr("Text files"), "*.txt")])


class Landing:
    def __init__(self, root, launch):
        self.root, self.launch = root, launch
        root.title("Chinese Review")
        w, h = 480, 200
        root.geometry(f"{w}x{h}+{max(0,(root.winfo_screenwidth()-w)//2)}+{max(0,(root.winfo_screenheight()-h)//2)}")
        root.resizable(False, False)
        self.frame = ttk.Frame(root)
        self.frame.place(relx=.5, rely=.5, anchor="center")
        self.render()

    def render(self):
        for widget in self.frame.winfo_children():
            widget.destroy()
        ttk.Label(self.frame, text=tr("Select a .tok, .conllu, .doc, .docx or .txt file.")).pack()
        self.open_button = ttk.Button(self.frame, text=tr("Open corpus…"), command=self.choose)
        self.open_button.pack(pady=(12, 0))
        ttk.Button(self.frame, text=tr("Reference"), command=lambda: self.enter(None)).pack(pady=(10, 0))
        row = ttk.Frame(self.frame)
        row.pack(pady=(10,0))
        ttk.Label(row, text=tr("UI language")).pack(side="left", padx=(0,6))
        selector(row, self.render).pack(side="left")
        self.root.bind("<Control-o>", lambda _: self.choose())
        self.open_button.focus_set()
        self.open_button.bind("<Return>", lambda _: self.choose())

    def choose(self):
        path = choose_file(self.root)
        if path:
            self.enter(path)

    def enter(self, path):
        self.root.unbind("<Control-o>")
        self.frame.destroy()
        self.root.resizable(True, True)
        self.launch(path)
