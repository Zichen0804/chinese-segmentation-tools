"""Read a voting audit, record human decisions, and export a reviewed corpus."""
from dataclasses import dataclass
import hashlib
from itertools import accumulate
import json
import os
from pathlib import Path
import sqlite3
import sys


VOTERS = ("combo", "jieba", "hanlp", "thulac", "lac")
MODES = ("Original", "Vote", "Manual", "Skipped")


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


def data_folder():
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA",Path.home())) / "UDiscourse Review"
    if sys.platform=="darwin":
        return Path.home()/"Library"/"Application Support"/"UDiscourse Review"
    return Path.home()/".local"/"share"/"UDiscourse Review"


class Review:
    def __init__(self, path, sentences, storage=None):
        self.path = Path(path)
        self.sentences = sentences
        by_id = {s.sid: s for s in sentences}
        if not by_id or len(by_id) != len(sentences):
            raise ValueError("The corpus is empty or contains duplicate sentence IDs.")
        identity = [[s.sid, s.text, s.baseline, s.original, s.vote] for s in sentences]
        fingerprint = hashlib.sha256(self.path.read_bytes())
        fingerprint.update(json.dumps(identity, ensure_ascii=False).encode())
        self.key = fingerprint.hexdigest()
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
        words=tuple(s.original if mode in ("Original", "Skipped") else s.vote if mode=="Vote" else words)
        validate(s.text,words)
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

    def snapshot(self, pending=None):
        if pending not in (None, "Original", "Vote"):
            raise ValueError("Choose Original or Vote for pending sentences.")
        decisions = {sid: Decision(mode, tuple(json.loads(words)), note)
                     for sid, mode, words, note in self.db.execute(
                         "SELECT sid,mode,words,note FROM decisions WHERE workbook=?", (self.key,))}
        for sentence in self.sentences:
            if sentence.sid not in decisions:
                if pending is None:
                    raise ValueError("Choose how to export the pending sentences.")
                words = sentence.original if pending == "Original" else sentence.vote
                decisions[sentence.sid] = Decision("Pending", tuple(words), "")

        return decisions
