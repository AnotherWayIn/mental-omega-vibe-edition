# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare two visual runs of extended.py separately from their timing tests."""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from extended import CAPTURES, inspect


def result(log):
    summary=log.read_text()
    folder=Path(summary.splitlines()[0])
    assert 'PASS independent visual capture' in summary
    meta=json.loads((folder/'config.json').read_text())
    assert meta['sha256'] in summary
    with redirect_stdout(io.StringIO()):
        data=inspect(folder,'39',capture=True,digest=meta['sha256'])
    print(log.name,'build 39',meta['sha256'])
    return folder,data


def frame(folder,index):
    raw=(folder/f'shot.{index}.bmp').read_bytes()
    assert raw[:2]==b'BM'
    offset=struct.unpack_from('<I',raw,10)[0]
    assert struct.unpack_from('<iiHH',raw,18)==(2304,1440,1,32)
    assert len(raw)==offset+2304*1440*4
    return raw[:offset],raw[offset:]


def frozen(log):
    folder,_=result(log)
    raw=(folder/'run.log').read_text(errors='replace')
    assert 'mo-graphics: full shading, 8 halo samples, 3 shadow samples' in raw
    lines=[s for s in raw.splitlines() if s.startswith('mo-frozen ')]
    assert len(lines)==len(CAPTURES)
    changed_count=total=0
    for index,(line,tick) in enumerate(zip(lines,CAPTURES),1):
        match=re.fullmatch(r'mo-frozen (\d+) (\d+) (\d+) lights (\d+) pixels (\d+) changed (\d+) peak (\d+) beyond_one (\d+)',line)
        assert match, line
        n,t,enabled,lights,pixels,changed,peak,big=map(int,match.groups())
        assert (n,t,enabled,pixels)==(index,tick,3,2304*1440), line
        assert (lights==8 if index>=3 else lights==0), line
        print(line)
        assert peak<=1 and big==0 and changed<=pixels//10000
        changed_count+=changed
        total+=pixels
    print('PASS frozen Metal comparison',total,'pixels,',changed_count,
          'differed by one value, none by more than one')
    return True


def compare(first,second):
    left,data=result(first)
    right,other=result(second)
    assert data==other, 'Battle state, camera or damage differed'
    passed=True
    for i,tick in enumerate(CAPTURES,1):
        header,a=frame(left,i)
        other,b=frame(right,i)
        assert header==other, 'Capture format differs'
        if a==b:
            print('PASS',tick,'all 3,317,760 RGBA pixels match',sha256(a).hexdigest())
            continue
        passed=False
        count=big=maximum=0
        x0,y0,x1,y1=2304,1440,-1,-1
        for n,(c,d) in enumerate(zip(memoryview(a).cast('I'),memoryview(b).cast('I'))):
            if c==d: continue
            count+=1
            x=n%2304
            y=1439-n//2304
            x0,y0,x1,y1=min(x,x0),min(y,y0),max(x,x1),max(y,y1)
            delta=max(abs(a[k]-b[k]) for k in range(4*n,4*n+4))
            maximum=max(maximum,delta)
            big+=delta>1
        print('DIFF',tick,count,'pixels',big,'by >1, max channel change',maximum,
              'in bounding box',x0,y0,x1,y1)
    return passed


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    if len(sys.argv)==3 and sys.argv[1]=='--frozen':
        sys.exit(not frozen(Path(sys.argv[2])))
    sys.exit(not compare(*map(Path,sys.argv[1:])))
