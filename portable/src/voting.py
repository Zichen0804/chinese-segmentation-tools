# SPDX-License-Identifier: GPL-3.0-or-later
"""Vote on Chinese word segmentation and export an edited .tok plus an Excel audit.

Run python voting.py --help for input layouts and model cache options.
"""
import argparse
from collections import Counter
from dataclasses import dataclass
import gzip
import hashlib
from importlib.metadata import version
from itertools import accumulate, pairwise
import json
from pathlib import Path
import re
import subprocess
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


def read_sentences(tok, companion=None, layout="auto"):
    if tok.suffix.lower() == ".docx":
        from word_input import word_sentences
        if companion:
            raise ValueError("Word input uses its own paragraphs and sentence punctuation.")
        return [Sentence(sid, text, []) for sid,text in word_sentences(tok)], "Word body text"
    if tok.suffix.lower() == ".conllu":
        from conllu_input import projected_lines
        if companion or layout == "lines":
            raise ValueError("A .conllu file supplies its own sentence boundaries.")
        return from_blocks(read_blocks(tok, projected_lines(tok))), "CoNLL-U sentence blocks"
    if layout == "lines":
        lines = tok.read_text(encoding="utf-8-sig").splitlines()
        return from_blocks([(tok.stem, {}, line.split()) for line in lines if line.strip()]), "tokenized lines"
    blocks = read_blocks(tok)
    docs = collect_docs(blocks)
    candidate = companion or tok.with_suffix(".conllu")
    if companion is not None or (layout == "auto" and candidate.is_file()):
        reference = read_blocks(candidate)
        # Anonymous single-document companion files can have a different filename.
        refdocs = collect_docs(reference)
        if len(docs) == len(refdocs) == 1 and next(iter(docs)) == tok.stem:
            docs = {next(iter(refdocs)): next(iter(docs.values()))}
        if docs != refdocs:
            raise ValueError(f"{candidate}: document IDs or baseline words differ from {tok}")
        offsets = Counter()
        out = []
        for doc, meta, expected in reference:
            start = offsets[doc]
            offsets[doc] += len(expected)
            out.append((doc, meta, docs[doc][start:offsets[doc]]))
        return from_blocks(out), f"companion {candidate.name}"
    if layout == "blocks" or (layout == "auto" and all("sent_id" in m or "text" in m for _, m, _ in blocks)):
        return from_blocks(blocks), "sentence blocks in input"
    index_path = Path(__file__).with_name("disrpt2025_sentence_index.json.gz")
    if index_path.exists():
        with gzip.open(index_path, "rt", encoding="utf-8") as file:
            result = from_index(docs, json.load(file))
        if result is not None:
            return result, "verified DISRPT 2025 index"
    raise ValueError(f"{tok}: no matching sentence metadata. Supply a matching .conllu, use --format blocks for known sentence blocks.")


ENGINES = ('combo', 'jieba', 'hanlp', 'thulac', 'lac')
CHECKPOINT = 'clarin-pl/combo-seg-bert-base-chinese-chinese-gsd-ud2.17'
REVISION = '7b20725f17182f2cef71b07acfd4cc2f764f7232'
SETTINGS = {
    'combo': f'{CHECKPOINT}@{REVISION}, TURN, expand subwords',
    'jieba': 'accurate mode, HMM on, stock dictionary',
    'hanlp': 'CTB9_TOK_ELECTRA_SMALL, CPU',
    'thulac': 'seg_only=True, T2S=False, filt=False',
    'lac': 'Baidu LAC, seg mode, CPU',
}

def load(name):
    if name == 'combo':
        from combo_seg import ComboSeg
        from huggingface_hub import snapshot_download
        model = ComboSeg.from_pretrained(snapshot_download(CHECKPOINT, revision=REVISION), device='cpu')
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
        if sys.platform == 'darwin':
            from mac_hanlp import prepare_model
            prepare_model(model)
        tokenize = hanlp.load(model, devices=-1)
    elif name == 'thulac':
        import thulac
        model = thulac.thulac(seg_only=True, T2S=False, filt=False)
        def tokenize(text):
            return [pair[0] for pair in model.cut(text)]
    elif name == 'lac':
        import paddle
        if paddle.__version__ == '2.6.2':
            # LAC 2.1.2 uses the inference classes under their pre-2.6 import path.
            from paddle import base
            sys.modules.setdefault('paddle.fluid', base)
            sys.modules.setdefault('paddle.fluid.core', base.core)
        from LAC import LAC
        tokenize = LAC(mode='seg', use_cuda=False).run
    else:
        raise ValueError(f'Unknown voter {name!r}')
    package = {'combo':'combo-seg','lac':'LAC'}.get(name,name)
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


def source_rows(path, layout):
    # Row anchors keep original comments, document blocks, blank lines and ID resets.
    if path.suffix.lower() == '.conllu':
        from conllu_input import projected_lines
        lines = projected_lines(path)
    else:
        lines = path.read_text(encoding='utf-8-sig').splitlines()
    if layout == 'lines':
        return lines, []
    rows = []
    for line_no, line in enumerate(lines):
        if line.startswith('#') or not line.strip():
            continue
        fields = line.split('\t')
        if (len(fields) not in (2, 10) or not fields[0].isdecimal() or
                (len(fields) == 10 and (fields[2:9] != ['_'] * 7 or
                 fields[9] not in ('_', 'Seg=B-seg', 'Seg=O')))):
            raise ValueError(f'Line {line_no+1}: expected two columns or unparsed DISRPT rows '
                             'with _, Seg=B-seg or Seg=O. Export word-only input for annotated trees.')
        if not compact(fields[1]):
            raise ValueError(f'Empty word on line {line_no+1}')
        rows.append((line_no, fields))
    return lines, rows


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


def project_rows(original, rows, output):
    old_offsets, new_offsets = ends(original), ends(output)
    # Slice the original FORM string to retain embedded whitespace and BOMs exactly.
    surface = ''.join(original)
    points = [i for i,ch in enumerate(surface) if compact(ch)]
    raw_pos = [0] + points[1:] + [len(surface)]
    for logical,physical in zip(old_offsets,accumulate(map(len,original),initial=0)):
        raw_pos[logical]=physical
    tagged = {p: fields[-1] for p, (_, fields) in zip(old_offsets, rows) if len(fields)==10}
    out = []
    source_i = 0
    for a,b in pairwise(new_offsets):
        while old_offsets[source_i+1] <= a:
            source_i += 1
        fields = rows[source_i][1].copy()
        fields[1] = surface[raw_pos[a]:raw_pos[b]]
        # Preserve the source form exactly where the byte-level cut falls between words.
        if a in tagged and tagged[a]=='Seg=B-seg':
            fields[-1]='Seg=B-seg'
        elif len(fields)==10 and fields[-1]=='Seg=B-seg':
            fields[-1]='Seg=O'
        out.append(fields)
    if ''.join(fields[1] for fields in out) != surface:
        raise ValueError('Surface reconstruction failed')
    return out


def write_tok(path, layout, lines, inputs, out_words, chunks):
    if layout=='lines':
        results=iter(out_words)
        content=[(' '.join(next(results)) if line.strip() else '') for line in lines]
    else:
        replacement={}
        for s,ws,rows in zip(inputs,out_words,chunks):
            out = project_rows(s.words,rows,ws) if [compact(w) for w in s.words]!=ws else [f.copy() for _,f in rows]
            replacement[rows[0][0]]=out
            for line_no,_ in rows[1:]:
                replacement[line_no]=[]
        content=[]; counter=0
        for n,line in enumerate(lines):
            if n not in replacement:
                content.append(line)
                if not line.strip() or line.startswith('# newdoc'):
                    counter=0
            else:
                if line.split('\t',1)[0]=='1':
                    counter=0
                for fields in replacement[n]:
                    counter+=1
                    fields[0]=str(counter)
                    content.append('\t'.join(fields))
    path.write_text('\n'.join(content)+'\n',encoding='utf-8')


def workbook(path, rows, caches, provenance):
    import xlsxwriter
    with xlsxwriter.Workbook(path, {'strings_to_formulas':False,'strings_to_urls':False}) as book:
        head=book.add_format({'bold':True,'bg_color':'#184D58','font_color':'white'})
        yellow=book.add_format({'bg_color':'#FFF29A'})
        def sheet(name, cols, widths):
            sh=book.add_worksheet(name); sh.write_row(0,0,cols,head)
            for i,width in enumerate(widths): sh.set_column(i,i,width)
            sh.freeze_panes(1,2)
            return sh
        info=sheet('Run',['Item','Value'],[25,105])
        for i,(k,v) in enumerate(provenance.items(),1):info.write_row(i,0,[k,v])
        for n,data in caches.items():
            i+=1;info.write_row(i,0,[n,str(data['version'])+' | '+data['setting']])
        systems=list(caches)
        width=max(len(ws) for s,raw,final,rec,status in rows for ws in [s.words,final,*raw.values()])
        if width>16382 or len(rows)*(len(systems)+2)>=1048576:
            raise ValueError('Token table exceeds Excel dimensions; split input by document.')
        ws=sheet('All tokens',['Sentence ID','System',*range(1,width+1)],[48,18])
        ws.set_column(2,width+1,13)
        baseline = provenance.get('Baseline', 'Original')
        names=['Sentence ID','Start','End','Context',baseline,'Output','Max votes','Decision',*systems]
        changes=sheet('Changes',names,[48,9,9,48,30,30,12,23]+[26]*len(systems))
        candidates=sheet('All disagreements',names,[48,9,9,48,30,30,12,23]+[26]*len(systems))
        sent=sheet('Sentences',['Sentence ID','Input sentence','Status','Edits'],[48,85,40,9])
        wi=1;ci=1;ai=1
        for si,(s,raw,final,rec,status) in enumerate(rows,1):
            changed=[(a,b) for a,b,_,_,_,_,d in rec if d=='changed']
            if len(s.text)>32767 or len(s.sid)>32767:
                raise ValueError(f'Sentence text or ID exceeds Excel cell capacity: {s.sid[:80]}')
            sent.write_row(si,0,[s.sid,s.text,status,len(changed)])
            for name,words in [(baseline,s.words),*raw.items(),('Vote',final)]:
                ws.write_row(wi,0,[s.sid,name]);pos=0
                for j,word in enumerate(words,2):
                    end=pos+len(compact(word))
                    mark=name in (baseline,'Vote') and any(pos<b and end>a for a,b in changed)
                    if len(word)>32767:raise ValueError(f'Excel cell length exceeded in {s.sid}')
                    ws.write_string(wi,j,word,yellow if mark else None);pos=end
                wi+=1
            text=compact(s.text)
            for a,b,old,new,options,support,decision in rec:
                context=text[max(0,a-10):a]+'【'+text[a:b]+'】'+text[b:b+10]
                row=[s.sid,a,b,context,'｜'.join(old),'｜'.join(new),support,decision,
                     *['｜'.join(options[n]) for n in systems]]
                if ai>=1048576 or any(isinstance(v,str) and len(v)>32767 for v in row):
                    raise ValueError('Disagreement table exceeds Excel limits; split input.')
                candidates.write_row(ai,0,row);ai+=1
                if decision=='changed':changes.write_row(ci,0,row);ci+=1
        for sh,last,cols in [(candidates,ai,len(names)),(changes,ci,len(names)),(sent,len(rows)+1,4)]:
            sh.autofilter(0,0,max(1,last-1),cols-1)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path)
    parser.add_argument('--format',choices=('auto','blocks','lines'),default='auto')
    parser.add_argument('--conllu',type=Path,help='Matching companion with sentence boundaries')
    parser.add_argument('--cache',type=Path,default=Path('votes-cache'))
    parser.add_argument('--predict',choices=ENGINES,help='Run only this voter and cache it')
    parser.add_argument('--cached-only',action='store_true',help='Require all five prediction files')
    parser.add_argument('--out',type=Path,default=Path('voted-results'))
    parser.add_argument('--lac-python',type=Path,help='Python executable in the Baidu LAC environment')
    args=parser.parse_args()
    if args.conllu and args.format!='auto':parser.error('Use --conllu with --format auto.')
    if args.predict and args.cached_only:parser.error('Choose prediction or cached-only voting.')
    word_input = args.input.suffix.lower() == '.docx'
    if args.input.suffix.lower() not in ('.conllu','.docx') and args.format=='auto' and not args.conllu and not args.input.with_suffix('.conllu').exists():
        # Explicit --format lines also supports tabs as token separators.
        with args.input.open(encoding='utf-8-sig') as stream:
            first = next((line for line in stream if line.strip()), '')
        if first and not first.startswith('#') and '\t' not in first and len(first.split())>1:
            args.format='lines'
    sents,source=read_sentences(args.input,args.conllu,args.format)
    if not sents:raise ValueError('Empty corpus')
    key=fingerprint(sents)
    if args.predict:
        predict(args.predict,sents,args.cache);return
    lines,rows=([],[]) if word_input else source_rows(args.input,args.format)
    chunks=[];cursor=0
    for s in sents:
        selected=rows[cursor:cursor+len(s.words)]
        if not word_input and args.format!='lines' and ([f[1] for _,f in selected]!=s.words or
              any(b[0]!=a[0]+1 for a,b in pairwise(selected))):
            raise ValueError(f'{s.sid}: sentence does not match contiguous input rows')
        chunks.append(selected);cursor+=len(s.words)
    if rows and cursor!=len(rows):raise ValueError('Unconsumed input rows')
    caches={}
    for name in ENGINES:
        path=cache_file(args.cache,name,key)
        if not path.exists():
            if args.cached_only:raise FileNotFoundError(f'Missing {name}: {path}')
            if name == 'lac' and args.lac_python:
                command=[str(args.lac_python.resolve()),str(Path(__file__).resolve()),str(args.input),
                         '--predict','lac','--cache',str(args.cache),'--format',args.format]
                if args.conllu:command.extend(['--conllu',str(args.conllu)])
                subprocess.run(command,check=True)
            else:
                predict(name,sents,args.cache)
        caches[name]=read_cache(path,name,key,{s.sid for s in sents})
    report=[];out_words=[]
    for s,chunk in zip(sents,chunks):
        locked={p for p,(_,f) in zip(ends(s.words),chunk) if len(f)==10 and f[-1]=='Seg=B-seg'}
        raw={n:data['tokens'][s.sid] for n,data in caches.items()}
        if word_input:
            baseline = [w for w in raw['combo'] if compact(w)]
            if not baseline or compact(''.join(baseline)) != compact(s.text):
                raise ValueError(f'{s.sid}: COMBO-SEG could not supply a baseline covering the Word text.')
            s = Sentence(s.sid, s.text, baseline)
        final,records,status=compare(s,raw,locked)
        report.append((s,raw,final,records,status));out_words.append(final)
    args.out.mkdir(parents=True,exist_ok=True)
    suffix='_voted'
    folder=args.out/(args.input.stem+suffix)
    if folder.exists():raise FileExistsError(f'{folder}: choose another --out directory.')
    with tempfile.TemporaryDirectory(dir=args.out) as temp:
        stage=Path(temp)/'run';stage.mkdir()
        tok_path = stage/(args.input.stem+suffix+'.tok')
        if word_input:
            with tok_path.open('w', encoding='utf-8', newline='\n') as output:
                for sentence, words in zip(sents, out_words):
                    output.write(f'# sent_id = {sentence.sid}\n# text = {sentence.text}\n')
                    for i, word in enumerate(words,1):
                        output.write(f'{i}\t{word}\n')
                    output.write('\n')
        else:
            write_tok(tok_path,args.format,lines,sents,out_words,chunks)
        workbook(stage/(args.input.stem+'_audit.xlsx'),report,caches,{
            'Input':args.input.name,'Source SHA256':hashlib.sha256(args.input.read_bytes()).hexdigest(),
            'Baseline':('COMBO-SEG baseline' if word_input else 'Original'),'Sentence layout':source,'Sentence count':len(sents),'Voters':'Five external voters; keep original unless a strict majority supports an eligible edit',
            'Disagreement span':'Between adjacent cuts shared by original and all five voters.',
            'Offsets':'Zero-based Unicode, end exclusive, omit whitespace and BOM.',
            'Character mismatch':'Entire sentence retained when any voter changes the character sequence.',
            'Protected starts':'An edit may not remove an existing Seg=B-seg boundary.'})
        stage.rename(folder)
    print(folder.resolve())

if __name__=='__main__':
    main()
