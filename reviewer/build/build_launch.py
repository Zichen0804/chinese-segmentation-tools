# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import subprocess as sp,struct
out=Path('reviewer/build')
w=Path('portable/build/win.c').read_text().replace('voting_window.py','review_window.py').replace('Chinese Voting','Chinese Review')
(out/'win.c').write_text(w)
m=Path('portable/build/mac.c').read_text().replace('voting_window.py','review_window.py').replace('/runtime/bin/', '/runtime-" ARCH "/bin/').replace('Chinese Voting','Chinese Review')
(out/'mac.c').write_text(m)
zig='portable/downloads/zig/ziglang/zig'
sp.run([zig,'cc','-target','x86_64-windows-gnu','-Os','-s','-municode','-Wl,--subsystem,windows',out/'win.c','-o',out/'Review.exe'],check=True)
parts=[]
for arch,cpu,sub in [('x86_64',0x01000007,3),('aarch64',0x0100000c,0)]:
 p=out/arch
 sp.run([zig,'cc','-target',arch+'-macos.12.0-none','-DARCH="'+arch+'"','-Os',out/'mac.c','-o',p],check=True)
 parts.append((cpu,sub,p.read_bytes()))
head=struct.pack('>II',0xcafebabe,2); body=b'';size=48
for cpu,sub,data in parts:
 off=(size+16383)//16384*16384
 head+=struct.pack('>IIIII',cpu,sub,off,len(data),14)
 body+=b'\0'*(off-size)+data;size=off+len(data)
(out/'ReviewMac').write_bytes(head+body);(out/'ReviewMac').chmod(0o755)
