# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure the first displayed LAN scene after AppKit reactivation.

Use --before for an older recording from before the repaint fix.
"""
import argparse
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from verify_pair import Profile


def check(report, before=False):
    raw=report.read_text()
    root=Path(raw.splitlines()[0])
    host=Profile(root/'Alpha/run.log')
    assert not host.errors
    log=host.path.read_text(errors='replace')
    confirmed=re.findall(r'^Confirmed (hide|unhide) for Alpha PID (\d+)$',raw,re.M)
    assert len(confirmed)==2 and confirmed==[('hide',confirmed[0][1]),('unhide',confirmed[0][1])]
    request=int(re.search(r'^Request unhide after CRC (\d+)$',raw,re.M)[1])
    steps=dict(host.steps)
    assert 1695<=request<1730
    draws=[(int(f),int(t)) for f,t in re.findall(r'^mo-step (\d+) drawn (\d+)$',log,re.M)]
    [(previous,n,redrawn)]=[(a,b,t) for (a,_),(b,t) in zip(draws,draws[1:]) if b>request and b-a>150]
    assert previous<1450 and n<1790
    [resume]=[int(x) for x in re.findall(r'^mo-network: display visible frame (\d+)$',log,re.M) if int(x)>request]
    frame,key=next((f,k) for f,k in host.returns if f>=n and k and len(host.callbacks[k])==1 and host.callbacks[k][0]>0)
    # The submit log records the SDL tick and host clock for the same
    # drawable. Convert its positive Metal timestamp to the tick timeline.
    [(ticks,clock)]=re.findall(rf'^mo-metal-submit {key} (\d+) (\d+)$',log,re.M)
    shown=host.callbacks[key][0]-int(clock)+int(ticks)
    assert shown>=int(ticks)>=redrawn
    delay=(shown-redrawn)/1e6
    print('Unhide requested after',request,'first fresh draw',n,'renderer visible',resume,
          'first displayed tick',frame,'Metal serial',key)
    print(f'First fresh draw to display {delay:.2f} ms, request tick to display {(shown-steps[request])/1e6:.2f} ms')
    if before:
        assert delay>1000
        print('REPRO baseline held the completed picture for over one second')
    else:
        assert 'PASS native Hide and Unhide' in raw
        assert re.findall(r'^mo-network: resumed battlefield frame (\d+)$',log,re.M).count(str(n))==1
        assert n<=resume<=n+1 and frame<=n+10 and delay<250
        print('PASS resumed on the first foreground pass, actual presentation within 250 ms')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report',type=Path)
    parser.add_argument('--before',action='store_true')
    args=parser.parse_args()
    check(args.report,args.before)
