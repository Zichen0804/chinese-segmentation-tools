# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import tempfile,tarfile,zipfile,shutil,stat,os,plistlib
from concurrent.futures import ThreadPoolExecutor
import openpyxl,et_xmlfile
R=Path('reviewer')
readme="""Chinese Review — manual review of Chinese Voting results

Extract the ZIP. On Windows, double-click Chinese Review.exe. On macOS 12 or
later, move Chinese Review.app into Applications and open it. This universal
Mac package includes Intel and Apple Silicon runtimes. The builds are unsigned.
All runtime dependencies are bundled. The review runs locally, offline.

Choose Open voting workbook and select the *_audit.xlsx produced by Chinese
Voting. Compare the two segmentations in each sentence. Yellow marks tokens
whose character spans differ. Choose Keep original (Keep baseline for a Word
input), Keep vote, or Enter my own. Keep vote is greyed out when both word
boundary patterns agree. The manual editor starts from the vote.
Insert spaces between words. Preserve all characters, including punctuation.
You may enter a note to explain your decision. Save decision & continue records
your choice on this computer and opens the next unreviewed sentence. Use
Previous or Go to sentence to revise an earlier choice. Reopening the exact
same input workbook under the same user account resumes your saved work.
Manual segmentation uses whitespace as the separator. Use the original/vote
choices to retain a source token with an embedded space exactly as stored.

After all sentences are decided, Export revised files creates a new folder
containing a UTF-8 token-only .tok and an .xlsx. The .tok retains sentence IDs
and text, with a numbered word on each line. POS, parse trees and discourse
annotations are outside the voting workbook input and are not reconstructed.

Review records every sentence and note. Revised tokens contains one word per
cell (yellow = changed from the baseline). Changes flags human differences
from the baseline and from the vote, including rejected proposals. Disagreements
compares the two versions, all five tokenizers and the reviewer; a tokenizer
changing the character string is recorded at sentence level. Original automatic
results remain in Voting changes, Voting disagreements, All tokens, Sentences
and Run. Offsets count non-whitespace Unicode characters from zero, excluding
the ending position and BOM. Separators shown in Excel indicate word boundaries.
"""
def build(mac):
 with tempfile.TemporaryDirectory(dir=R/'build') as temp:
  base=Path(temp); name="Chinese Review.app" if mac else "Chinese Review"
  top=base/name;top.mkdir()
  if mac:
   contents=top/'Contents';exe=contents/'MacOS';exe.mkdir(parents=True)
   shutil.copy2(R/'build/ReviewMac',exe/'ChineseReview')
   (contents/'Info.plist').write_bytes(plistlib.dumps(dict(CFBundleExecutable='ChineseReview',CFBundleIdentifier='org.udiscourse.chinesereview',CFBundleDisplayName='Chinese Review',CFBundleName='Chinese Review',CFBundlePackageType='APPL',CFBundleShortVersionString='1.1',CFBundleVersion='2',LSMinimumSystemVersion='12.0',NSHighResolutionCapable=True)))
   res=contents/'Resources';res.mkdir()
  else:
   res=top;shutil.copy2(R/'build/Review.exe',res/'Chinese Review.exe')
  ((base if mac else res)/'Read me.txt').write_text(readme,encoding='utf-8')
  for folder in {res, base if mac else res}:
   for document in ('LICENSE', 'NOTICE.txt'):
    shutil.copy2(document, folder/document)
  app=res/'app';shutil.copytree(R/'app',app,ignore=shutil.ignore_patterns('__pycache__'))
  for pkg in (openpyxl,et_xmlfile):
   src=Path(pkg.__file__).parent
   shutil.copytree(src,app/src.name,ignore=shutil.ignore_patterns('__pycache__'))
   for info in src.parent.glob(src.name+'-*.dist-info'):
    shutil.copytree(info,app/info.name)
  for arch in (('aarch64-apple-darwin','x86_64-apple-darwin') if mac else ('x86_64-pc-windows-msvc',)):
   with tarfile.open(Path('portable/downloads')/(arch+'.tar.gz')) as tf:tf.extractall(res,filter='data')
   target=res/('runtime-'+arch.split('-')[0] if mac else 'runtime')
   (res/'python').rename(target)
  out=R/'release'/('Chinese_Review_Mac.zip' if mac else 'Chinese_Review_Windows_x64.zip')
  with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
   for f in sorted(base.rglob('*')):
    rel=f.relative_to(base).as_posix()
    if f.is_symlink():
     i=zipfile.ZipInfo(rel);i.create_system=3;i.external_attr=(stat.S_IFLNK|0o777)<<16;z.writestr(i,os.readlink(f))
    elif f.is_file():z.write(f,rel)
  with zipfile.ZipFile(out) as z:
   assert z.testzip() is None
   print(out,len(z.namelist()),out.stat().st_size)
with ThreadPoolExecutor() as ex:list(ex.map(build,[True,False]))
