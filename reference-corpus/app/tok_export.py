"""Align reviewed tokens to a DISRPT .tok scaffold by character position."""
from dataclasses import dataclass
from itertools import groupby
import os
from pathlib import Path
import tempfile

from review import compact, offsets


@dataclass
class Block:
    comments: list
    forms: list
    labels: list


class BoundaryError(ValueError):
    def __init__(self, sid, message):
        super().__init__(f"{sid}: {message}")
        self.sid = sid


def source_blocks(path, lines=None):
    blocks = []
    block = Block([], [], [])
    for number, line in enumerate(lines if lines is not None else path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if line.startswith("#") or not line.strip():
            if block.forms:
                blocks.append(block)
                block = Block([], [], [])
            if line.startswith("#"):
                block.comments.append(line)
            continue
        row = line.split("\t")
        if len(row) == 2:
            row += ["_"] * 8
        if (len(row) != 10 or row[0] != str(len(block.forms) + 1)
                or not compact(row[1]) or row[2:9] != ["_"] * 7
                or row[9] not in {"Seg=O", "Seg=B-seg", "_"}):
            raise ValueError(f"{path.name}, line {number}: expected numbered ten-column .tok rows "
                             "with empty analysis columns and Seg=B-seg, Seg=O, or _ in column 10.")
        block.forms.append(row[1])
        block.labels.append(row[9])
    if block.forms:
        blocks.append(block)
    if not blocks or (block.comments and not block.forms):
        raise ValueError("The source .tok is empty or ends with an incomplete document.")
    return blocks


class Layout:
    def __init__(self, path, sentences, lines=None):
        self.path = Path(path)
        self.blocks = source_blocks(self.path, lines)
        self.cuts = {}
        self.starts = {}
        source = "".join(compact(w) for b in self.blocks for w in b.forms)
        start = 0
        for s in sentences:
            surface = compact(s.text)
            if not source.startswith(surface, start):
                raise ValueError(f"The source .tok and the workbook differ at sentence {s.sid}. "
                                 "Choose the original .tok for this workbook and split.")
            self.starts[s.sid] = start
            start += len(surface)
        if start != len(source):
            raise ValueError("The source .tok contains more text than the workbook.")
        boundaries = {}
        pos = 0
        for b in self.blocks:
            boundaries[pos] = "document or block start"
            for word, label in zip(b.forms, b.labels):
                if label == "Seg=B-seg":
                    boundaries[pos] = "discourse-unit start (Seg=B-seg)"
                pos += len(compact(word))
        for s in sentences:
            start = self.starts[s.sid]
            self.cuts[s.sid] = {i: boundaries[start+i] for i in range(1, len(compact(s.text)))
                                if start+i in boundaries}

    def check(self, s, words):
        cuts = set(offsets(words))
        for i, why in self.cuts[s.sid].items():
            if i not in cuts:
                surface = compact(s.text)
                nearby = surface[max(0, i-6):i] + "│" + surface[i:i+6]
                raise BoundaryError(s.sid, f"Keep the word boundary at {nearby} (character gap {i}). "
                                         f"The source marks a {why} there.")

    def render(self, sentences, decisions):
        words = []
        for s in sentences:
            chosen = decisions[s.sid].words
            self.check(s, chosen)
            words.extend(chosen)
        stream = iter(words)
        for block in self.blocks:
            yield from block.comments
            edges = offsets(block.forms)
            old = dict(zip(zip(edges, edges[1:]), block.forms))
            # Each original token's label applies to its first character.
            # Inside a split token, continue the original annotation convention.
            continuation = "_" if "_" in block.labels and "Seg=O" not in block.labels else "Seg=O"
            pos = idx = count = 0
            while pos < edges[-1]:
                word = next(stream)
                end = pos + len(compact(word))
                label = block.labels[idx]
                if pos != edges[idx] and label == "Seg=B-seg":
                    label = continuation
                count += 1
                yield token_line(count, old.get((pos, end), word), label)
                pos = end
                while idx < len(block.forms) and edges[idx+1] <= pos:
                    idx += 1
            yield ""


def token_line(index, word, label):
    if any(c in word for c in "\t\r\n"):
        raise ValueError("A token contains a tab or line break and cannot fit in a .tok row.")
    return "\t".join([str(index), word, *(["_"] * 7), label])


def unlabeled(sentences, decisions, stem):
    def doc_id(s):
        prefix, sep, n = s.sid.rpartition("#")
        return prefix if sep and prefix and n.isdecimal() else stem

    for doc, group in groupby(sentences, key=doc_id):
        if any(c in doc for c in "\r\n"):
            raise ValueError("A document ID contains a line break.")
        yield "# newdoc id = " + doc
        n = 0
        for s in group:
            for word in decisions[s.sid].words:
                n += 1
                yield token_line(n, word, "_")
        yield ""


def export_tok(review, destination, layout, pending=None):
    path = Path(destination)
    if path.resolve() == review.path.resolve() or (layout and path.resolve() == layout.path.resolve()):
        raise ValueError("Choose a different filename to keep the original .tok.")
    if path.suffix.lower() != ".tok":
        raise ValueError("Choose a filename ending in .tok.")
    decisions = review.snapshot(pending)
    lines = (layout.render(review.sentences, decisions) if layout else
             unlabeled(review.sentences, decisions, review.path.stem.removesuffix("_audit")))
    out = tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8",
                                     newline="\n")
    tmp = Path(out.name)
    try:
        with out:
            for line in lines:
                out.write(line + "\n")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
