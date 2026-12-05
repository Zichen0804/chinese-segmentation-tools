# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
import sys,os,plistlib,tarfile,shutil,tempfile,stat
ROOT=Path('portable')
sys.path.insert(0,str((ROOT/'src').resolve()))
from setup_runtime import VERSION
readme="""Chinese Voting

Extract the whole ZIP. On Windows double-click Chinese Voting.exe. On Mac move
Chinese Voting.app to Applications, then open it. These builds are unsigned.
The app includes Python. On the first run it downloads tokenizer packages
and model weights, which use several GB. Leave the app open during setup.
The app keeps its model environments in your user account and requires no
Python installation or environment selection. If you move the app after setup,
it can still reuse its per-user installation.

Select a .docx, .conllu or .tok file, choose where to save results, and click
Run voting. Open the Excel report or the folder containing the voted .tok.
Existing run folders are preserved. The input is read only.

Word (.docx)
The reader uses main-body paragraphs and table cells in document order.
Paragraphs, manual line breaks and Chinese full stops, question marks and
exclamation marks separate sentences. The reader keeps closing quotation
marks with their sentence. IDs such as p2-s1 mean paragraph 2, sentence 1.
Headings inside the document body count as paragraphs. Images, text boxes,
headers, footers, footnotes and comments are outside this reader.
COMBO-SEG supplies the initial words and casts one of the five votes. Three
matching votes are required for an edit. The Excel baseline is labelled
COMBO-SEG baseline. These edits show differences from that starting point.

CoNLL-U (.conllu)
Sentence blocks and sentence IDs are read directly. Integer-ID word forms
are used for segmentation. With multiword tokens the component words are
kept where they reconstruct the surface form. A non-concatenative range is
represented by its written surface form. Decimal-ID empty nodes have no
surface word. # text is preferred for spacing. Where absent, spacing is
reconstructed from the token rows. The voted output is a token-only .tok.
POS and dependency columns belong to the original .conllu.

Tokenized text (.tok)
Auto selects the layout on opening the file. For released DISRPT streams use
Automatic with the bundled index or a matching .conllu companion. For plain
text, select One tokenized sentence per line when spaces separate words.
Use Token rows grouped into sentence blocks only for actual sentence blocks.

The five voters are COMBO-SEG, Jieba, HanLP, THULAC and Baidu LAC. Their
predictions are cached per input. The Excel workbook shows the starting
words, each tokenizer and the vote, marks edited spans in yellow and lists
the exact changes. Model failures stop the run. A repeat can reuse finished
tokenizers. The Stop button takes effect after the current step finishes.

Runtime: CPython (Astral python-build-standalone, 3.10.17, 20250409 release).
Tokenizer packages and models are obtained from their publishers. This
distribution includes COMBO-SEG 0.1.6 (GPL-3.0-or-later). Its wheel includes the
package source. See licenses/COMBO-SEG-GPL-3.0.txt for the license text. The application source is in app/ (Mac:
Contents/Resources/app/). Python and bundled component notices are in runtime/.
"""
targets={'Windows_x64':('x86_64-pc-windows-msvc','Chinese Voting','ChineseVoting.exe'),
         'Mac_Apple_Silicon':('aarch64-apple-darwin','Chinese Voting.app','mac-arm64'),
         'Mac_Intel':('x86_64-apple-darwin','Chinese Voting.app','mac-x64')}
def write_target(target):
    arch,name,exe=targets[target]
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as tmp:
        base=Path(tmp); top=base/name;top.mkdir()
        if target.startswith('Mac'):
            info=top/'Contents';bin=info/'MacOS';bin.mkdir(parents=True)
            shutil.copy2(ROOT/'build'/exe,bin/'ChineseVoting')
            res=info/'Resources';res.mkdir()
            (info/'Info.plist').write_bytes(plistlib.dumps(dict(CFBundleExecutable='ChineseVoting',CFBundleIdentifier='org.udiscourse.chinesevoting',CFBundleDisplayName='Chinese Voting',CFBundleName='Chinese Voting',CFBundlePackageType='APPL',CFBundleShortVersionString='2.1',CFBundleVersion='3',LSMinimumSystemVersion='12.0',NSHighResolutionCapable=True)))
            (base/'Read me.txt').write_text(readme + "\nHanLP download on Mac\n"
                "If the automatic download fails, click Open download or Choose ZIP. "
                "Select the original compressed ZIP. Voting resumes after verification.\n")
        else:
            res=top
            shutil.copy2(ROOT/'build'/exe,top/'Chinese Voting.exe')
            (top/'Read me.txt').write_text(readme, newline='\r\n')
        shutil.copytree(ROOT/'src',res/'app',ignore=shutil.ignore_patterns('__pycache__'))
        for folder in {res, base if target.startswith('Mac') else res}:
            for document in ('LICENSE', 'NOTICE.txt'):
                shutil.copy2(document, folder/document)
        shutil.copytree(Path('licenses'), res/'licenses')
        with tarfile.open(ROOT/'downloads'/(arch+'.tar.gz')) as tf:
            tf.extractall(res,filter='data')
        (res/'python').rename(res/'runtime')
        output=ROOT/'release'/('Chinese_Voting_'+target+'.zip')
        with ZipFile(output,'w',ZIP_DEFLATED,compresslevel=4) as z:
            for f in sorted(base.rglob('*')):
                rel=f.relative_to(base).as_posix()
                if f.is_symlink():
                    i=ZipInfo(rel);i.create_system=3;i.external_attr=(stat.S_IFLNK|0o777)<<16
                    z.writestr(i,os.readlink(f))
                elif f.is_file():z.write(f,rel)
        with ZipFile(output) as z:
            assert z.testzip() is None
            assert any(n.endswith('voting_window.py') for n in z.namelist())
        print(output,output.stat().st_size,flush=True)
if __name__=='__main__':
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(3) as ex:list(ex.map(write_target,targets))
