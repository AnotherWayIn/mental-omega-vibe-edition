# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the actual in-engine map catalog with the unmodified source files."""
import re,hashlib
from pathlib import Path
here=Path(__file__).resolve().parent
project=here.parents[1]
source=project/'Mental Omega/Game/MapsMO/Standard'
bundle=project/'Mental Omega Native.app/Contents/Resources/Game'
report=(here/'finder051.log').read_text()
digest=hashlib.sha256((bundle.parents[1]/'MacOS/MentalOmega').read_bytes()).hexdigest()
assert digest in report and 'PASS scripted windowed match' in report
profile=Path(report.splitlines()[0])
log=(profile/'app.log').read_text(errors='replace')
rows={name.lower():(int(lo),int(hi),modes.strip()) for name,lo,hi,modes in re.findall(r'^mo-map (\S+) (\d+) (\d+) (.*)$',log,re.M)}
assert len(rows)==720,len(rows)
assert len(list(source.glob("*.map")))==720
standard=0
for original in source.glob('*.map'):
    key=original.stem.lower()+'.yrm'
    binary=original.read_bytes()
    assert binary==(bundle/key).read_bytes(),key
    text=binary.decode('latin1').lower()
    def field(pattern,default):
        m=re.search(r'^'+pattern+r'\s*=\s*([^;\r\n]+)',text,re.M)
        return m[1].strip() if m else default
    lo=int(field('minplayers?','2'))
    hi=int(field('maxplayers?','4'))
    modes=field('gamemode','')
    assert rows[key]==(lo,hi,modes),(key,rows[key],lo,hi,modes)
    if 'standard' in map(str.strip,modes.split(',')):standard+=1
print('PASS',len(rows),'original map files match the native catalog and packaged bytes,',standard,'list Standard mode')
