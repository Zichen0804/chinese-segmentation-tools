"""Project the surface-aligned words of a CoNLL-U treebank onto token rows."""
from collections import Counter
import re

ESCAPES = {"s": " ", "t": "\t", "n": "\n", "r": "\r", "p": "|", "\\": "\\"}


def render_block(block, number):
    comments, tokens, ranges = [], {}, {}
    for line in block:
        if line.startswith("#"):
            comments.append(line)
            continue
        fields = line.split("\t")
        if len(fields) != 10:
            raise ValueError(f"CoNLL-U sentence {number}: expected 10 tab-separated columns.")
        idx, form = fields[:2]
        if re.fullmatch(r"\d+\.\d+", idx):
            continue  # An empty node has no surface word.
        misc = dict(item.split("=", 1) for item in fields[9].split("|") if "=" in item)
        if re.fullmatch(r"\d+-\d+", idx):
            first, last = map(int, idx.split("-"))
            if first in ranges or first >= last:
                raise ValueError(f"CoNLL-U sentence {number}: invalid multiword range {idx}.")
            ranges[first] = (last, form, misc)
        elif idx.isdecimal() and int(idx) not in tokens and form.strip():
            tokens[int(idx)] = (form, misc)
        else:
            raise ValueError(f"CoNLL-U sentence {number}: invalid or repeated word ID {idx}.")
    if not tokens:
        return comments
    if list(tokens) != list(range(1, len(tokens)+1)):
        raise ValueError(f"CoNLL-U sentence {number}: expected consecutive integer word IDs.")
    words, raw = [], []
    i = 1
    while i <= len(tokens):
        end, form, misc = ranges.pop(i, (i, *tokens[i]))
        if end > len(tokens):
            raise ValueError(f"CoNLL-U sentence {number}: incomplete multiword range {i}-{end}.")
        parts = [tokens[k] for k in range(i, end+1)]
        if "".join(w for w, _ in parts) != form:
            if any(m.get("Seg") == "B-seg" for _, m in parts[1:]):
                raise ValueError(f"CoNLL-U sentence {number}: cannot align internal EDU boundary in {form!r}.")
            parts = [(form, parts[0][1])]
        for j, (word, annotation) in enumerate(parts):
            locked = annotation.get("Seg") == "B-seg" or (j == 0 and misc.get("Seg") == "B-seg")
            words.append((word, "Seg=B-seg" if locked else "Seg=O" if annotation.get("Seg", misc.get("Seg")) == "O" else "_"))
        raw.append(form)
        if end < len(tokens):
            after = misc.get("SpacesAfter")
            if after is not None:
                raw.append(re.sub(r"\\(.)", lambda m: ESCAPES.get(m[1], m[0]), after))
            elif misc.get("SpaceAfter") != "No":
                raw.append(" ")
        i = end + 1
    if ranges:
        raise ValueError(f"CoNLL-U sentence {number}: overlapping or out-of-range multiword IDs.")
    kept = [c for c in comments if c.startswith(("# newdoc", "# newpar", "# sent_id =", "# text ="))]
    if not any(c.startswith("# text =") for c in kept):
        # Metadata occupies one physical line. Preserve other whitespace in the supplied text.
        recovered = "".join(raw).replace("\n", " ").replace("\r", " ")
        kept.append("# text = " + recovered)
    return kept + ["\t".join([str(n), w] + ["_"] * 7 + [label])
                   for n, (w, label) in enumerate(words, 1)]


def projected_lines(path):
    result, block = [], []
    number = 0
    with path.open(encoding="utf-8-sig") as source:
        for line in source:
            line = line.rstrip("\r\n")
            if line.strip():
                block.append(line)
            elif block:
                number += 1
                result.extend(render_block(block, number))
                result.append("")
                block = []
    if block:
        result.extend(render_block(block, number+1))
    return result
