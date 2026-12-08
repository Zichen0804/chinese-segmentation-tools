"""Chinese Voting readers, model workers, and strict-majority tokenizer comparison."""
from collections import Counter
from dataclasses import dataclass
import hashlib
from importlib.metadata import version
from itertools import accumulate, pairwise
import json
from pathlib import Path
import re
import sys
import tempfile

@dataclass
class Sentence:
    sid: str
    text: str
    words: list[str]


def strip_space(text):
    return "".join(text.split())


def read_blocks(path, lines=None):
    """Read DISRPT / CoNLL-style word rows and their sentence metadata."""
    document = path.stem
    blocks = []
    words, meta = [], {}

    def finish():
        nonlocal words, meta
        if words:
            blocks.append((document, meta, words))
            words, meta = [], {}

    for line in lines if lines is not None else path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            finish()
        elif line.startswith("#"):
            key, sep, value = line[1:].strip().partition(" = ")
            if not sep:
                continue
            if key == "newdoc id":
                finish()
                document, meta = value, {}
            elif key in ("sent_id", "text"):
                if words:
                    finish()
                meta[key] = value
        else:
            fields = line.split("\t")
            if len(fields) < 2:
                raise ValueError(f"{path}: expected tab-separated ID and FORM. For one tokenized sentence per line, use --format lines.")
            if fields[0].isdecimal():
                if not strip_space(fields[1]):
                    raise ValueError(f"{path}: empty FORM on token {fields[0]}")
                words.append(fields[1])
            elif not re.fullmatch(r"\d+(?:-|\.)\d+", fields[0]):
                raise ValueError(f"{path}: invalid token index {fields[0]!r}")
    finish()
    if not blocks:
        raise ValueError(f"{path}: no token rows")
    return blocks


def collect_docs(blocks):
    docs = {}
    for doc, _, words in blocks:
        docs.setdefault(doc, []).extend(words)
    return docs


def token_key(words):
    return hashlib.sha256(json.dumps(words, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def from_blocks(blocks):
    sentences, seen, counts = [], set(), Counter()
    for doc, meta, words in blocks:
        counts[doc] += 1
        sid = meta.get("sent_id") or f"{doc}#{counts[doc]}"
        raw = meta.get("text", "".join(words))
        if not sid or sid in seen or strip_space(raw) != strip_space("".join(words)):
            raise ValueError(f"Duplicated ID or mismatched sentence text: {sid}")
        seen.add(sid)
        sentences.append(Sentence(sid, raw, words))
    return sentences


def from_index(docs, index):
    blocks = []
    for doc, words in docs.items():
        entry = index.get(doc, {}).get(token_key(words))
        if entry is None:
            return None
        offset = 0
        for sid, length, whitespace in entry:
            forms = words[offset:offset+length]
            text = strip_space("".join(forms))
            for position, string in reversed(whitespace):
                text = text[:position] + string + text[position:]
            blocks.append((doc, {"sent_id": sid, "text": text}, forms))
            offset += length
        if offset != len(words):
            raise ValueError(f"Invalid sentence index for {doc}")
    return from_blocks(blocks)


ENGINES = ('combo', 'jieba', 'hanlp', 'thulac', 'lac')
CHECKPOINT = 'clarin-pl/combo-seg-bert-base-chinese-chinese-gsd-ud2.17'
REVISION = '7b20725f17182f2cef71b07acfd4cc2f764f7232'
SETTINGS = {
    'combo': f'{CHECKPOINT}@{REVISION}, TURN, expand subwords',
    'jieba': 'accurate mode, HMM on, stock dictionary',
    'hanlp': 'CTB9_TOK_ELECTRA_SMALL, CPU',
    'thulac': 'seg_only=True, T2S=False, filt=False',
    'pkuseg': 'PKUSEG mixed v0.0.16, spacy-pkuseg 1.0.1',
    'lac': 'Baidu LAC, seg mode, CPU',
}

def load(name):
    if name == 'combo':
        from combo_seg import ComboSeg
        from huggingface_hub import snapshot_download
        try:
            model_dir = snapshot_download(CHECKPOINT, revision=REVISION, local_files_only=True)
        except FileNotFoundError:
            model_dir = snapshot_download(CHECKPOINT, revision=REVISION)
        model = ComboSeg.from_pretrained(model_dir, device='cpu')
        def tokenize(text):
            doc = model(text, split_level='TURN')
            words = []
            for turn in doc.turns:
                for sentence in turn.sentences:
                    for token in sentence.tokens:
                        words.extend(token.subwords if token.is_multi_word and token.subwords else [token.text])
            return words
    elif name == 'jieba':
        import jieba
        def tokenize(text):
            return jieba.lcut(text, cut_all=False, HMM=True)
    elif name == 'hanlp':
        import hanlp
        model = hanlp.pretrained.tok.CTB9_TOK_ELECTRA_SMALL
        if sys.platform == "darwin":
            from mac_hanlp import prepare_model
            prepare_model(model)
        tokenize = hanlp.load(model, devices=-1)
    elif name == 'thulac':
        import thulac
        model = thulac.thulac(seg_only=True, T2S=False, filt=False)
        def tokenize(text):
            return [pair[0] for pair in model.cut(text)]
    elif name == 'pkuseg':
        from pku_model import load_mixed
        tokenize = load_mixed()
    elif name == 'lac':
        import paddle
        if paddle.__version__ == '2.6.2':
            # LAC 2.1.2 uses the inference classes under their pre-2.6 import path.
            from paddle import base
            sys.modules.setdefault('paddle.fluid', base)
            sys.modules.setdefault('paddle.fluid.core', base.core)
        if sys.platform == 'darwin':
            from mac_lac import load as load_lac
            tokenize = load_lac()
        else:
            from LAC import LAC
            tokenize = LAC(mode='seg', use_cuda=False).run
    else:
        raise ValueError(f'Unknown voter {name!r}')
    package = {'combo':'combo-seg','lac':'LAC','pkuseg':'spacy-pkuseg'}.get(name,name)
    return tokenize, version(package)


def compact(text):
    return ''.join(ch for ch in text if not ch.isspace() and ch != '\ufeff')


def ends(words):
    return list(accumulate((len(compact(w)) for w in words), initial=0))


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def fingerprint(sentences):
    return digest(json.dumps([(s.sid, s.text, s.words) for s in sentences], ensure_ascii=False))


def put_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            json.dump(data, f, ensure_ascii=False)
        except BaseException:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    temp.replace(path)


def cache_file(folder, name, key):
    return folder / f'{key}.{name}.json'


def predict(name, sentences, folder):
    tokenize, version = load(name)
    results = {}
    for sentence in sentences:
        try:
            words = tokenize(sentence.text)
        except Exception as exc:
            raise RuntimeError(f'{name} failed on {sentence.sid}: {exc}') from exc
        if not isinstance(words, list) or not all(isinstance(w, str) for w in words):
            raise ValueError(f'{name}, {sentence.sid}: expected a list of words')
        results[sentence.sid] = words
    key = fingerprint(sentences)
    put_json(cache_file(folder, name, key), dict(engine=name, setting=SETTINGS[name],
             version=version, fingerprint=key, tokens=results))


def read_cache(path, name, key, ids):
    data = json.loads(path.read_text(encoding='utf-8'))
    if (data['fingerprint'], data['engine'], data['setting']) != (key, name, SETTINGS[name]):
        raise ValueError(f'{path}: wrong inputs, voter or settings')
    if set(data['tokens']) != ids or any(not isinstance(words, list) or
            not all(isinstance(w, str) for w in words) for words in data['tokens'].values()):
        raise ValueError(f'{path}: invalid sentence IDs or tokens')
    return data


def compare(sentence, raw, locked):
    """Align via shared boundaries; vote only on alternatives actually proposed."""
    text = compact(sentence.text)
    original = [compact(w) for w in sentence.words]
    if not all(original) or ''.join(original) != text:
        raise ValueError(f'{sentence.sid}: invalid source word sequence')
    normalized = {n: [v for w in ws if (v := compact(w))] for n, ws in raw.items()}
    altered = [n for n, ws in normalized.items() if ''.join(ws) != text]
    if altered:
        return original, [], 'character mismatch: ' + ', '.join(altered)
    systems = {'Original': original, **normalized}
    positions = {n: {x: j for j, x in enumerate(ends(ws))} for n, ws in systems.items()}
    common = set.intersection(*(set(offsets) for offsets in positions.values()))
    result, records = [], []
    for left, right in pairwise(sorted(common)):
        choices = {n: tuple(ws[positions[n][left]:positions[n][right]]) for n,ws in systems.items()}
        original_part = choices.pop('Original')
        count = Counter(choices.values())
        winner, support = count.most_common(1)[0]
        decision, final = 'majority keeps original', original_part
        if support * 2 <= len(raw):
            decision = 'no strict majority'
        elif winner != original_part:
            edges = {left + x for x in ends(winner)}
            if any(left < p < right and p not in edges for p in locked):
                decision = 'protected EDU start'
            else:
                decision, final = 'changed', winner
        if any(c != original_part for c in choices.values()):
            records.append((left,right,original_part,final,choices,support,decision))
        result.extend(final)
    assert ''.join(result) == text
    return result, records, 'aligned'
