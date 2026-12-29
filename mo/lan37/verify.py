# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify local paired simulation and the visible host in a sealed LAN build.

Usage: python -B mo/lan37/verify.py mo/lan37/patched.log 20 1640
"""
from pathlib import Path
from bisect import bisect_right
import sys, re, hashlib
from metrics import Profile

def check(path,rate,count):
    report=path.read_text()
    root=Path(report.splitlines()[0])
    peers=[root/name/'run.log' for name in ('Alpha','Bravo')]
    p,q=[Profile(log) for log in peers]
    assert not list(root.glob('*/w/SYNC*.TXT'))
    assert all(p.crcs.get(i)==q.crcs.get(i) and len(p.crcs.get(i,[]))==1 for i in range(count))
    print(count,'consecutive matching simulation checksums')
    for u in (p,q):
        name=u.path.parent.name
        text=u.path.read_text(errors='replace')
        exe,digest=re.search('^'+name+r' exe (.+) sha256 ([a-f0-9]{64})$',report,re.M).groups()
        assert hashlib.sha256(Path(exe).read_bytes()).hexdigest()==digest
        assert 'scenario: starting ' in text
        assert 'mo-lan: frame 0 speed ' in text
        assert set(map(int,re.findall(r'^mo-lan: frame \d+ .*?target (\d+)',text,re.M)))=={rate}
        assert not re.search(r'crash:|mo-sync: state mismatch|unrecovered|signal \d+',text)
        if name=='Bravo' and count>1370:
            assert 'focus lost: network simulation continues' in text
        steps=[(i,t) for i,t in u.steps if 1<=i<count]
        assert [i for i,t in steps]==list(range(1,count))
        times=dict(steps)
        for a,b in [(1,count-1),(45,235),(300,500),(600,1050),(1180,1330),(1380,count-1)]:
            if b>=count or a>=b: continue
            r=(b-a)*1e9/(times[b]-times[a])
            gap=max(times[i+1]-times[i] for i in range(a,b))/1e6
            print(f'{name} {a}–{b} {r:.3f} ticks/s, max {gap:.2f} ms')
            assert .9*rate<=r<=1.1*rate
    t=p.path.read_text(errors='replace')
    assert 'mo-graphics: full shading, 8 halo samples, 3 shadow samples' in t
    assert 'mo-atlas: active' in t and 'enhancements: vsync on' in t
    # End before the scripted quit so Metal can finish reporting callbacks.
    selected=[k for frame,k in p.returns if 1<=frame<count-4]
    assert selected and all(k and len(p.callbacks[k])==1 for k in selected)
    ts=[p.callbacks[k][0] for k in selected]
    assert all(t>0 for t in ts) and all(t2>t1 for t1,t2 in zip(ts,ts[1:]))
    minimum=min(bisect_right(ts,t+10**9)-i-1 for i,t in enumerate(ts) if t+10**9<=ts[-1])
    fps=(len(ts)-1)*1e9/(ts[-1]-ts[0])
    print(f'Host {len(ts)} Metal presentations, {fps:.3f} FPS, lowest full second {minimum}')
    assert minimum>=54 and 54<=fps<=66
    print('PASS visible LAN presentation and simulation timing')
if __name__=='__main__':
    assert __debug__
    check(Path(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3]))
