# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify both players' simulation, deliveries and Metal pacing in an isolated match.

Usage: python -B mo/vibe39/verify_pair.py mo/vibe39/paired.log 20 2440 --mixer
       python -B mo/vibe39/verify_pair.py mo/vibe39/hide.log 60 2120 --map 2 --hidden

Use --check-coverage to audit a prior run's full presentation stream without
requiring newer artwork. Versions from 39.4 and dev144+ require both checks.
"""
import argparse
from bisect import bisect_right
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

here=Path(__file__).resolve().parent
# Import this build's delivery checks before adding the older tools. The
# latter directory also contains a pair.py with a different action script.
from pair import verify as actions, check_hidden
from diagnostics.artwork import WORLD_FOLDERS, WORLD_RELEASES, bundle_version, check_art, needs_art
sys.path.insert(0,str(here.parent/'lan37'))
import verify
from metrics import Profile


def pace(stamps):
    assert stamps and all(b>a for a,b in zip(stamps,stamps[1:]))
    worst=max((b-a)*1e-6 for a,b in zip(stamps,stamps[1:]))
    minimum=min(bisect_right(stamps,t+10**9)-i-1 for i,t in enumerate(stamps) if t+10**9<=stamps[-1])
    mean=(len(stamps)-1)*1e9/(stamps[-1]-stamps[0])
    return mean,minimum,worst


def movement(text,steps):
    points={int(t):(int(x),int(y)) for x,y,t in re.findall(
        r'^harness-where E1 px(\d+),(\d+) .+\nharness-order (\d+) where E1: 1',text,re.M)}
    # A moving subject or an incomplete pixel trace is not a valid observation.
    if set(points)!=set(range(376,420)) or len({points[i] for i in range(376,381)})!=1:
        return
    tick=next((k for k in range(381,420) if points[k]!=points[380]),None)
    if tick is not None:
        print('First visible host GI movement',tick-380,'ticks, %.1f ms after order'%((steps[tick]-steps[380])/1e6))


def artwork_version(executable, digest, patch_dir=here/'patch'):
    """Label an archived capture by hash, even when its app has since changed."""
    receipts = [(rev, patch_dir/folder/'evidence.json') for rev, folder in zip(WORLD_RELEASES, WORLD_FOLDERS)]
    receipts.append(('39.5', patch_dir/'trial395-dev185/trial.json'))
    receipts.extend(('39.4', trial) for trial in patch_dir.glob('trial394-dev*/trial.json'))
    for revision, receipt in receipts:
        if not receipt.is_file():
            continue
        data = json.loads(receipt.read_bytes())
        if data.get('revision') == revision and any(
                data['hashes'].get(role) == digest for role in ('private', 'public')):
            return revision
    # A clean checkout has no local release receipts. The installed version
    # applies only when the executable still matches the original recording.
    contents = executable.parent.parent
    if ((contents/'Info.plist').is_file() and executable.is_file() and
            sha256(executable.read_bytes()).hexdigest() == digest):
        build = bundle_version(contents)
        if build in WORLD_RELEASES:
            return build
    return None


def window_conditions(text,allow_hidden=False,*,executable=None):
    """A startup window log alone cannot establish a windowed match."""
    windows=re.findall(r'^mo-window: (.*)$', text,re.M)
    assert windows and all(w.startswith('windowed ') for w in windows), 'Display mode changed'
    assert not re.search(r'^host: fullscreen\b',text,re.M), 'Entered fullscreen during test'
    if not allow_hidden:
        assert not re.search(r'^mo-network: display covered frame ',text,re.M), 'Display was covered'
    assert set(re.findall(r'^mo-graphics: (.*shading.*)$',text,re.M))=={
        'full shading, 8 halo samples, 3 shadow samples'}, 'Missing or reduced shading'
    assert 'mo-atlas: active' in text and 'enhancements: vsync on' in text
    modern = needs_art(text, executable=executable)
    if modern:
        check_art(text)
    return modern


def coverage(profile,first,last,rate):
    """Check the full inclusive interval, separately for each visible period."""
    assert first<=last and rate>0 and not profile.errors, 'Invalid timing trace'
    rows=[(n,k) for n,k in profile.returns if first<=n<=last]
    size=last-first+1
    assert len(rows)>=.9*size*60/rate, 'Too few Metal presentations'
    assert len({n for n,_ in rows})==size, 'Missing visible simulation tick'
    assert all(k and len(profile.callbacks.get(k,()))==1 and profile.callbacks[k][0]>0
               for _,k in rows), 'Skipped, missing or duplicate Metal callback'
    assert all(b>=a and j==i+1 and profile.callbacks[j][0]>profile.callbacks[i][0]
               for (a,i),(b,j) in zip(rows,rows[1:])), 'Metal serial, tick or time discontinuity'
    print(f'Alpha ticks {first}–{last}: {len(rows)} consecutive displayed Metal presentations')


def check_visible_segments(p,frames,rate):
    # Measure actual Metal presentations separately on either side of Hide.
    # The game intentionally has no visible frames while hidden.
    for lo,hi in [(45,1390),(1800,frames-5)]:
        shown=[p.callbacks[k][0] for n,k in p.returns if lo<=n<hi and k and
               len(p.callbacks[k])==1 and p.callbacks[k][0]>0]
        assert len(shown)>=.9*(hi-lo)*60/rate,(lo,hi,len(shown))
        mean,minimum,worst=pace(shown)
        print(f'Alpha visible {lo}–{hi} {mean:.3f} FPS, lowest second {minimum}, longest interval {worst:.2f} ms')
        assert 54<=mean<=66 and minimum>=54


def run(a):
    result=a.report.read_text()
    directory=Path(result.splitlines()[0])
    assert 'PASS LAN, chat, AI, group orders and matching CRCs' in result and 'Traceback' not in result
    assert 'PASS shared start send interval and delay' in result
    actions(directory,a.frames,a.map)
    [(alpha, alpha_hash)]=re.findall(r'^Alpha exe (.+) sha256 ([a-f0-9]{64})$',result,re.M)
    modern=window_conditions((directory/'Alpha/run.log').read_text(errors='replace'),
                             allow_hidden=a.hidden or a.minimized,executable=alpha)
    if modern:
        release=artwork_version(Path(alpha), alpha_hash)
        label = release + ' ' if release else ''
        print(f'PASS all four {label}Modern artwork acknowledgements and live atlas')
    if a.hidden:
        assert 'PASS native Hide and Unhide' in result and 'PASS hidden match resumed' not in result
        ops=re.findall(r'^Confirmed (hide|unhide) for Alpha PID (\d+)$',result,re.M)
        assert len(ops)==2 and ops[0][0]=='hide' and ops[1]==('unhide',ops[0][1]),ops
    elif not a.minimized:
        verify.check(a.report,a.rate,a.frames)
    else:
        assert 'PASS hidden match resumed' in result
    for name in ('Alpha','Bravo'):
        p=Profile(directory/name/'run.log')
        text=p.path.read_text(errors='replace')
        exe,digest=re.search('^'+name+r' exe (.+) sha256 ([a-f0-9]{64})$',result,re.M).groups()
        assert sha256(Path(exe).read_bytes()).hexdigest()==digest
        assert 'mo-network: match activity began' in text
        assert not re.search(r'crash:|mo-sync: state mismatch|unrecovered|signal \d+',text)
        times=dict(p.steps)
        values=[times[k] for k in range(1,a.frames)]
        mean,minimum,worst=pace(values)
        print(f'{name} {mean:.3f} ticks/s, lowest rolling second {minimum}, longest interval {worst:.2f} ms')
        assert .9*a.rate<=mean<=1.1*a.rate
        if a.minimized or a.hidden:
            interval=pace([times[k] for k in range(1450,1681)])
            state='hidden' if a.hidden else 'minimized'
            print(f'{name} {state} segment {interval[0]:.3f} ticks/s, lowest second {interval[1]}, max {interval[2]:.2f} ms')
            assert interval[0]>=.9*a.rate
        if a.hidden:
            assert not p.errors and all(len(p.crcs[i])==1 for i in range(a.frames))
            assert [k for k,_ in p.steps if 1<=k<a.frames]==list(range(1,a.frames))
            assert {int(s) for s in re.findall(r'^mo-lan: frame \d+ .*?target (\d+)',text,re.M)}=={a.rate}
            # Include both actual transitions so even a fast hidden interval
            # cannot conceal the half-second stall seen with Dock minimize.
            span=pace([times[k] for k in range(1280,1901)])
            print(f'{name} including transitions {span[0]:.3f} ticks/s, lowest second {span[1]}, max {span[2]:.2f} ms')
            assert .9*a.rate<=span[0]<=1.1*a.rate and span[1]>=.9*a.rate
            assert .9*a.rate<=interval[0]<=1.1*a.rate and interval[1]>=.9*a.rate
        if a.mixer:
            mixes=re.findall(r'^audio: mixed \d+ frames, [1-9]\d* of \d+ buffers playing, peak ([1-9]\d*)',text,re.M)
            assert len(mixes)>1
            print(name,'audio samples',len(mixes),'highest peak',max(map(int,mixes)))
        if name=='Alpha':
            movement(text,times)
            if modern or getattr(a,'check_coverage',False):
                if a.hidden:
                    coverage(p,45,1389,a.rate)
                    coverage(p,1800,a.frames-6,a.rate)
                elif a.minimized:
                    coverage(p,1800,a.frames-6,a.rate)
                else:
                    coverage(p,1,a.frames-5,a.rate)
            if a.hidden:
                states=check_hidden(text)
                assert not [i for i,_ in p.returns if states[0][1]<i<states[1][1]]
                check_visible_segments(p,a.frames,a.rate)
            elif a.minimized:
                assert not [k for frame,k in p.returns if 1450<=frame<1680]
                shown=[k for frame,k in p.returns if 1800<=frame<a.frames-5 and k and
                       len(p.callbacks[k])==1 and p.callbacks[k][0]]
                assert len(shown)>=.9*(a.frames-1805)*60/a.rate
    print('PASS paired match')


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser()
    parser.add_argument('report',type=Path)
    parser.add_argument('rate',type=int)
    parser.add_argument('frames',type=int)
    parser.add_argument('--map',type=int,default=4,choices=(2,4))
    parser.add_argument('--mixer',action='store_true')
    parser.add_argument('--check-coverage',action='store_true',
                        help='Also check full Metal serial and tick coverage on earlier builds')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--minimized',action='store_true')
    mode.add_argument('--hidden',action='store_true',help='Verify the native app Hide test, separately from minimize')
    run(parser.parse_args())
