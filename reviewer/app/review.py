# SPDX-License-Identifier: GPL-3.0-or-later
"""Read a voting audit, record human decisions, and export a reviewed corpus."""
from bisect import bisect_left
from dataclasses import dataclass
import hashlib
from io import BytesIO
from itertools import accumulate, pairwise
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

VOTERS = ("combo", "jieba", "hanlp", "thulac", "lac")
MODES = ("Original", "Vote", "Manual")
HEADER = PatternFill("solid", fgColor="244F59")
YELLOW = PatternFill("solid", fgColor="FFE69A")


def compact(text):
    return "".join(c for c in text if not c.isspace() and c != "\ufeff")


def offsets(words):
    return tuple(accumulate((len(compact(w)) for w in words), initial=0))


def validate(text, words):
    if not words or any(not compact(w) for w in words):
        raise ValueError("Enter at least one word. Use spaces to mark the word boundaries.")
    surface = compact(text)
    proposed = compact("".join(words))
    if proposed != surface:
        i = next((i for i,(a,b) in enumerate(zip(surface,proposed)) if a!=b), min(len(surface), len(proposed)))
        raise ValueError(f"Only word boundaries can change. At character {i+1}, expected {surface[i:i+1] or 'the end'!r}; found {proposed[i:i+1] or 'the end'!r}.")
    if len(words) > 16382:
        raise ValueError("Too many tokens to display in one Excel row.")


@dataclass
class Sentence:
    sid: str
    text: str
    status: str
    systems: dict
    baseline: str = ""

    @property
    def original(self):
        return self.systems[self.baseline]

    @property
    def vote(self):
        return self.systems["Vote"]


@dataclass(frozen=True)
class Decision:
    mode: str
    words: tuple
    note: str


def rows(book, name, headers):
    sheet = book[name]
    values = iter(sheet.values)
    if tuple(next(values, ())[:len(headers)]) != tuple(headers):
        raise ValueError(f"Unexpected columns on the {name!r} sheet. Open an Excel audit made by Chinese Voting.")
    return values


def data_folder():
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA",Path.home())) / "UDiscourse Review"
    if sys.platform=="darwin":
        return Path.home()/"Library"/"Application Support"/"UDiscourse Review"
    return Path.home()/".local"/"share"/"UDiscourse Review"


class Review:
    def __init__(self,path,storage=None):
        self.path=Path(path)
        self.source=self.path.read_bytes()
        self.key=hashlib.sha256(self.source).hexdigest()
        book=load_workbook(BytesIO(self.source),read_only=True)
        try:
            required={"Run","Sentences","All tokens","Changes","All disagreements"}
            if not required.issubset(book.sheetnames):
                raise ValueError("Choose the original *_audit.xlsx produced by Chinese Voting.")
            by_id={}
            for row in rows(book,"Sentences",("Sentence ID","Input sentence","Status","Edits")):
                sid,text,status=row[:3]
                if not isinstance(sid,str) or not isinstance(text,str) or sid in by_id:
                    raise ValueError(f"Invalid or duplicate sentence ID {sid!r}.")
                by_id[sid]=Sentence(sid,text,status or "",{})
            for row in rows(book,"All tokens",("Sentence ID","System")):
                sid,system=row[:2]
                if sid not in by_id or not isinstance(system,str) or system in by_id[sid].systems:
                    raise ValueError(f"Invalid or repeated system row for {sid!r}.")
                tail=list(row[2:])
                while tail and tail[-1] is None:tail.pop()
                if any(not isinstance(w,str) for w in tail):
                    raise ValueError(f"Invalid token cell in {system}, sentence {sid}.")
                by_id[sid].systems[system]=tuple(tail)
            self.sentences=list(by_id.values())
            if not self.sentences:raise ValueError("The audit contains no sentences.")
            for s in self.sentences:
                labels=set(s.systems)
                bases=labels-set(VOTERS)-{"Vote"}
                if not set((*VOTERS,"Vote")).issubset(labels) or len(bases)!=1:
                    raise ValueError(f"{s.sid}: expected a baseline, five tokenizer rows and Vote.")
                s.baseline=bases.pop()
                validate(s.text,s.original); validate(s.text,s.vote)
        finally:book.close()
        folder=Path(storage) if storage else data_folder()
        folder.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(folder/"reviews.sqlite",timeout=8)
        self.db.execute("""CREATE TABLE IF NOT EXISTS decisions
            (workbook TEXT, sid TEXT, mode TEXT, words TEXT, note TEXT, revision INTEGER,
             PRIMARY KEY (workbook,sid))""")
        self.decisions={};self.revisions={}
        for sid,mode,raw,note,revision in self.db.execute("SELECT sid,mode,words,note,revision FROM decisions WHERE workbook=?",(self.key,)):
            words=tuple(json.loads(raw))
            validate(by_id[sid].text,words)
            self.decisions[sid]=Decision(mode,words,note)
            self.revisions[sid]=revision

    def save(self,s,mode,words,note):
        if mode not in MODES:raise ValueError("Choose Original, Vote or Manual first.")
        words=tuple(s.original if mode=="Original" else s.vote if mode=="Vote" else words)
        validate(s.text,words)
        if len(note)>32767:raise ValueError("The note exceeds Excel's cell length limit.")
        decision=Decision(mode,words,note)
        revision=self.revisions.get(s.sid,0)
        with self.db:
            # Serialize two reviewer windows and refuse to replace a newer decision.
            self.db.execute("BEGIN IMMEDIATE")
            prior=self.db.execute("SELECT revision FROM decisions WHERE workbook=? AND sid=?", (self.key,s.sid)).fetchone()
            if (prior[0] if prior else 0)!=revision:
                raise ValueError("Another window saved this sentence. Reopen the workbook to use its latest decision.")
            self.db.execute("INSERT OR REPLACE INTO decisions VALUES(?,?,?,?,?,?)",
                (self.key,s.sid,mode,json.dumps(words,ensure_ascii=False),note,revision+1))
        self.decisions[s.sid]=decision;self.revisions[s.sid]=revision+1

    def export(self,parent):
        if len(self.decisions)!=len(self.sentences):
            raise ValueError("Save a decision for every sentence before exporting.")
        # Read all saved decisions as one snapshot; include edits made in another window.
        snapshots={sid:Decision(mode,tuple(json.loads(words)),note) for sid,mode,words,note in self.db.execute(
            "SELECT sid,mode,words,note FROM decisions WHERE workbook=?",(self.key,))}
        stem=self.path.stem.removesuffix("_audit")+"_revised"
        parent=Path(parent)
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            stage=Path(tmp)/"export";stage.mkdir()
            with (stage/(stem+".tok")).open("w",encoding="utf-8",newline="\n") as f:
                for s in self.sentences:
                    f.write(f"# sent_id = {s.sid}\n# text = {s.text}\n")
                    for i,w in enumerate(snapshots[s.sid].words,1):
                        if any(c in w for c in "\t\r\n"):
                            raise ValueError(f"{s.sid}: a token contains a tab or newline that cannot be exported to .tok.")
                        f.write(f"{i}\t{w}\n")
                    f.write("\n")
            self._workbook(stage/(stem+".xlsx"),snapshots)
            # Atomic publication of the two files; an existing result folder is never reused.
            counter=1
            while True:
                folder=parent/(stem if counter==1 else f"{stem}_{counter}")
                if not folder.exists():
                    try:
                        stage.rename(folder)
                        return folder
                    except OSError:
                        if not folder.exists():raise
                counter+=1

    def _workbook(self,path,decisions):
        book=load_workbook(BytesIO(self.source))
        try:
            book["Changes"].title="Voting changes"
            book["All disagreements"].title="Voting disagreements"
            review=sheet(book,"Review",["Sentence ID","Sentence","Decision","Original / baseline","Vote","Revised","Changed from original","Changed from vote","Reviewer note","Voting status"],[35,75,15,50,50,50,20,20,45,24])
            width=max(len(d.words) for d in decisions.values())
            tokens=sheet(book,"Revised tokens",["Sentence ID","System",*range(1,width+1)],[35,18])
            names=["Sentence ID","Start","End","Context","Original / baseline","Vote","Revised","Decision"]
            changes=sheet(book,"Changes",names+["Changed from original","Changed from vote"],[35,10,10,44,32,32,32,15,23,23])
            disagreements=sheet(book,"Disagreements",names+list(VOTERS)+["Alignment"],[35,10,10,44,32,32,32,15,*[29]*5,38])
            for s in self.sentences:
                d=decisions[s.sid];main=(s.original,s.vote,d.words)
                main=tuple(tuple(compact(w) for w in ws) for ws in main)
                original,vote,final=main
                row(review,[s.sid,s.text,d.mode,*[" ｜ ".join(ws) for ws in (s.original,s.vote,d.words)],original!=final,vote!=final,d.note,s.status])
                surface=compact(s.text);spans=[]
                for a,b,parts in contested(main):
                    o,v,h=parts
                    row(changes,[s.sid,a,b,context(surface,a,b),*map(display,parts),d.mode,o!=h,v!=h])
                    if o!=h:spans.append((a,b))
                row(tokens,[s.sid,"Revised",*d.words])
                pos=0; span=0
                for j,word in enumerate(final,3):
                    end=pos+len(word)
                    while span<len(spans) and spans[span][1]<=pos:span+=1
                    if span<len(spans) and spans[span][0]<end:
                        tokens.cell(tokens._current_row,j).fill=YELLOW
                    pos=end
                externals=[tuple(x for w in s.systems[n] if (x:=compact(w))) for n in VOTERS]
                mismatches=[n for n,ws in zip(VOTERS,externals) if "".join(ws)!=surface]
                if mismatches:
                    row(disagreements,[s.sid,0,len(surface),s.text,*map(display,main),d.mode,*map(display,externals),"Character mismatch: "+", ".join(mismatches)])
                else:
                    for a,b,parts in contested((*main,*externals)):
                        row(disagreements,[s.sid,a,b,context(surface,a,b),*map(display,parts[:3]),d.mode,*map(display,parts[3:]),"Aligned"])
            for ws in [review,changes,disagreements,tokens]:
                ws.auto_filter.ref=ws.dimensions
            for key,val in [("Review input",self.path.name),("Review input SHA256",self.key),("Human-reviewed sentences",len(decisions)),("Changes","Review spans where Original, Vote and Revised differ; flags identify each comparison."),("Disagreements","Any difference among baseline, five tokenizers, vote and human revision. Character mismatches occupy a sentence-wide row."),("Review offsets","Zero-based Unicode character positions; end exclusive; whitespace and BOM excluded."),("Revised .tok","UTF-8 sentence ID and text comments plus two columns: word number and reviewed word.")]:
                row(book["Run"],[key,val])
            book.active=review
            book.save(path)
        finally:book.close()


def context(surface,a,b):
    return surface[max(0,a-10):a]+"【"+surface[a:b]+"】"+surface[b:b+10]


def display(words):
    return " ｜ ".join(words)


def contested(sequences):
    cuts=[offsets(words) for words in sequences]
    common=set(cuts[0]).intersection(*cuts[1:])
    for a,b in pairwise(sorted(common)):
        parts=[words[bisect_left(cs,a):bisect_left(cs,b)] for words,cs in zip(sequences,cuts)]
        if len(set(parts))>1:yield a,b,parts


def row(ws,values):
    if ws._current_row>=1048576:raise ValueError(f"{ws.title} exceeds Excel's row limit.")
    ws.append(values)
    for i,value in enumerate(values,1):
        if isinstance(value,str):
            if len(value)>32767:raise ValueError(f"{ws.title}: text exceeds Excel's cell limit.")
            ws.cell(ws._current_row,i).data_type="s"


def sheet(book,title,headers,widths):
    ws=book.create_sheet(title);book.move_sheet(ws,offset=-len(book.worksheets)+1)
    row(ws,headers)
    for cell in ws[1]:
        cell.font=Font(name="Calibri",bold=True,color="FFFFFF")
        cell.fill=HEADER
    for i,width in enumerate(widths,1):
        ws.column_dimensions[get_column_letter(i)].width=width
    ws.freeze_panes="C2";ws.row_dimensions[1].height=24
    return ws
