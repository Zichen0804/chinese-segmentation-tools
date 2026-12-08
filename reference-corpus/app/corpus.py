"""Read corpus files and connect tokenizer predictions to the review."""
from dataclasses import dataclass
import gzip
import json
import os
from pathlib import Path
import re
import tempfile

from conllu_input import projected_lines
from extra_voters import LABELS, Options, run_corenlp
from legacy_doc import legacy_lines
import review
from setup_runtime import data_dir, interpreter, prepare, prepare_pkuseg, run_command
from tok_export import Layout
import voting
from word_input import END, word_lines

APP = Path(__file__).resolve().parent
ROW = re.compile(r"^\d+(?:[.-]\d+)?\t")


@dataclass
class Input:
    sentences: list
    layout: object = None


def read_text(path):
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("gb18030")


def read_file(path):
    """Return parsed structured input or the source lines requiring a spacing convention."""
    ext = path.suffix.lower()
    if ext == ".docx":
        return word_lines(path)
    if ext == ".doc":
        return legacy_lines(path)
    if ext == ".conllu":
        lines = projected_lines(path)
    elif ext in (".tok", ".txt"):
        lines = read_text(path).splitlines()
        data = [s for s in lines if s.strip() and not s.startswith("#")]
        if not any(ROW.match(s) for s in data):
            if not any(s.strip() for s in lines):
                raise ValueError("This file is empty.")
            return lines
    else:
        raise ValueError("Choose a .tok, .conllu, .doc, .docx or .txt file.")
    blocks = voting.read_blocks(path, lines)
    docs = voting.collect_docs(blocks)
    if ext == ".conllu" or all("sent_id" in m or "text" in m for _, m, _ in blocks):
        sentences = voting.from_blocks(blocks)
    else:
        companion = path.with_suffix(".conllu")
        if companion.is_file():
            ref = voting.read_blocks(companion, projected_lines(companion))
            ref_docs = voting.collect_docs(ref)
            if docs == ref_docs or (len(docs) == len(ref_docs) == 1 and
                        next(iter(docs.values())) == next(iter(ref_docs.values()))):
                sentences = voting.from_blocks(ref)
            else:
                raise ValueError(f"{companion.name} has different tokens. Supply the matching companion or move it away.")
        else:
            with gzip.open(APP/"disrpt2025_sentence_index.json.gz", "rt", encoding="utf-8") as index:
                sentences = voting.from_index(docs, json.load(index))
            if sentences is None:
                # A block is a review unit when finer sentence boundaries are unavailable.
                # This keeps all supplied tokens and avoids guessing from punctuation.
                sentences = voting.from_blocks(blocks)
    return Input(sentences, Layout(path, sentences, lines))


def plain_input(path, lines, mode):
    sentences = []

    def add(text, words):
        if text.strip():
            sentences.append(voting.Sentence(f"{path.stem}#{len(sentences)+1}", text.strip(), words))

    if mode == "rows":
        words = []
        for line in [*lines, ""]:
            if line.strip():
                words.append(line.strip())
            elif words:
                add("".join(words), words)
                words = []
    else:
        for line in lines:
            if mode == "spaced":
                words = line.split()
                add("".join(words), words)
            elif mode == "raw":
                start = 0
                for end in [m.end() for m in END.finditer(line)] + [len(line)]:
                    add(line[start:end], [])
                    start = end
            else:
                raise ValueError("Unknown input layout.")
    if not sentences:
        raise ValueError("This file contains no reviewable text.")
    return Input(sentences)


def predictions(sentences, log, options=Options()):
    options.check()
    project = data_dir()
    cache = project / "votes-cache"
    key = voting.fingerprint(sentences)
    ids = {s.sid for s in sentences}
    result = {}
    engines = tuple(e for e in voting.ENGINES if e != "lac" or options.lac) + (("pkuseg",) if options.pkuseg else ())
    total = len(engines) + int(bool(options.corenlp))
    env = {**os.environ, "PYTHONIOENCODING":"utf-8", "PYTHONUTF8":"1", "PYTHONNOUSERSITE":"1"}
    for var in ("PYTHONHOME", "PYTHONPATH"):
        env.pop(var, None)
    with tempfile.TemporaryDirectory() as temp:
        batch = Path(temp)/"sentences.json"
        voting.put_json(batch, [[s.sid, s.text, s.words] for s in sentences])
        for i, engine in enumerate(engines, 1):
            path = voting.cache_file(cache, engine, key)
            log(f"{i}/{total}  {engine.upper()} — checking predictions")
            try:
                entry = voting.read_cache(path, engine, key, ids)
            except (FileNotFoundError, ValueError, KeyError, TypeError):
                if engine == "pkuseg":
                    python = prepare_pkuseg(project, log, env)
                else:
                    runtime = ".lac" if engine == "lac" else ".nlp"
                    try:
                        prepare(project, log, runtime)
                    except RuntimeError as exc:
                        raise RuntimeError(f"{LABELS[engine]}: {exc}") from exc
                    python = interpreter(project, runtime)
                log(f"{i}/{total}  {engine.upper()} — tokenizing {len(sentences)} sentences")
                run_command([python, "-u", APP/"predict_worker.py", batch, engine, cache],
                            project, log, env)
                entry = voting.read_cache(path, engine, key, ids)
            result[engine] = entry["tokens"]
        if options.corenlp:
            log(f"{len(result)+1}/{total}  Stanford CoreNLP — running Chinese segmentation")
            result["corenlp"] = run_corenlp(options.corenlp, sentences, log)
    return result


def reviewed_sentences(corpus, log, options=Options()):
    predictions_by_engine = predictions(corpus.sentences, log, options)
    count = len(predictions_by_engine)
    panel = ', '.join(LABELS[name] for name in predictions_by_engine)
    summary = f'{count} voters ({panel}). Majority: {count // 2 + 1}/{count}.'
    items = []
    for src in corpus.sentences:
        raw = {name: entries[src.sid] for name, entries in predictions_by_engine.items()}
        baseline = "Original" if src.words else "Original (COMBO-SEG)"
        original = src.words or [w for w in raw["combo"] if review.compact(w)]
        try:
            review.validate(src.text, original)
        except ValueError as exc:
            raise ValueError(f"{src.sid}: {baseline} does not cover the input text. {exc}") from exc
        locked = corpus.layout.cuts[src.sid] if corpus.layout else ()
        vote, _, status = voting.compare(voting.Sentence(src.sid, src.text, original), raw, locked)
        status = summary if status == 'aligned' else status + '. ' + summary
        items.append(review.Sentence(src.sid, src.text, status,
                                     {baseline: tuple(original), "Vote": tuple(vote),
                                      **{LABELS[k]: tuple(v) for k,v in raw.items()}}, baseline))
    return items
