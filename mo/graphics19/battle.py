# SPDX-License-Identifier: GPL-3.0-or-later
"""Run two armies in the SROAD campaign map inside an isolated Retina window.

Use --normal for campaign speed and automatic pacing, --paced for accelerated
simulation with 60 Hz pacing, --dummy for simulation only, or --verify RUN to
recheck an existing result. --compare RUN requires matching speed, camera,
orders, simulation digests and damage history. Timings come from SDL returns.
"""
import argparse
import hashlib
import json
import re
from statistics import median, quantiles
from collections import Counter
from pathlib import Path
import sys

sys.dont_write_bytecode = True
import windowed as win
from windowed import check, interval, print_stats

# A near-full viewport. Rows face along the two diagonals of the map.
# Keep the first HTNK out of the added roster so all positions use the
# same original anchor. The battle is always staged before issuing orders.
ARMOUR = ('MTNK KTNK ETNK MGTK ROBO AHMV'.split(), 'GHTNK HTK QTNK YTNK STNK BOREK'.split())
TROOPS = ('E1 GGI'.split(), 'E2 SHK'.split())
SPAWN = 534
END = 680
CHECKS = (SPAWN, 604, 674)
# Exclude the mass creation and roster snapshots from both isolated phases.
# Overall includes the midpoint roster dump. Never exclude slow frames.
PHASES = dict(spawn=(530,540), opening=(540,600), engaged=(610,670), overall=(540,670))
SCRIPT = '2 move 324 200\n551 move 217 483\n'


def formations():
    for side in (0,1):
        sign = -1 if side == 0 else 1
        for rank in range(8):
            for file in range(12):
                yield side, ARMOUR[side][(rank+file)%6], sign*(rank+1), file-6
        for rank in range(2):
            for file in range(16):
                yield side, TROOPS[side][(rank+file)%2], sign*(rank+9), file-8


def commands():
    orders = ['+520/1 view', '530 select HTNK 0', '531 centermap']
    for side,name,x,y in formations():
        faction = ' enemy' if side else ''
        orders.append(f'{SPAWN} spawn {name}{faction} near HTNK {x} {y}')
    orders.extend([f'{SPAWN} list', '535 hunt'])
    for source,target in zip(ARMOUR[0], ARMOUR[1]):
        orders.append(f'536 fire {source} {target}')
    orders.extend(f'{f} list' for f in CHECKS[1:])
    return '; '.join(orders)


ORDERS = commands()


def combat(text):
    # Treat logged addresses as ephemeral IDs only within this process. Both
    # type and house must also agree before comparing two strength values.
    pattern = re.compile(r'^harness-spawn (\S+) h(\d+) @(-?\d+),(-?\d+) &(\S+)$', re.M)
    spawn = pattern.findall(text)
    expected = list(formations())
    check(len(spawn) == len(expected) and 'harness-spawn:' not in text, 'Incomplete spawns')
    by_id = {}
    roster = Counter()
    for (name,house,x,y,addr),(side,unit,_,_) in zip(spawn,expected):
        check(name==unit and addr not in by_id, 'Spawn type or identity mismatch')
        kind = 'vehicles' if name in ARMOUR[side] else 'infantry'
        by_id[addr] = (house,name,side,kind)
        roster[kind] += 1
    hunt = re.search(r'^harness-order 535 hunt: (\d+)$',text,re.M)
    check(hunt and int(hunt[1]) >= 128, 'Hunt order missed units')
    receipt = re.search(r'^harness-hunt attempted (\d+) queued (\d+)$',text,re.M)
    queued = int(receipt[2]) if receipt else None
    if receipt:
        check(receipt[1]==hunt[1] and 0 < queued <= int(hunt[1]), 'Hunt queue report differs from attempts')
    attacks = re.findall(r'^harness-fire (\S+) &(\S+) -> (\S+) h(\d+) &(\S+)$',text,re.M)
    check([(src,dst) for src,_,dst,_,_ in attacks] == list(zip(*ARMOUR)), 'Missing attack pairs')
    for src,who,dst,house,target in attacks:
        check(by_id[who][1:] == (src,0,'vehicles') and by_id[target] == (house,dst,1,'vehicles'),
              'Target was not one of the additional vehicles')
    print('Spawns',dict(roster),'in two equal armies, hunt attempts',int(hunt[1]),
          'queued',queued if receipt else 'unreported','direct attacks',len(attacks))
    lists = re.compile(r'^harness-list h(-?\d+)(p?) (\S+) r(\d+) s(-?\d+) @(-?\d+),(-?\d+) &(\S+)$')
    snapshot, strength, report = {}, {}, {}
    for line in text.splitlines():
        match = lists.fullmatch(line)
        if match:
            house,player,name,rtti,hp,x,y,addr = match.groups()
            if addr in by_id and by_id[addr][:2] == (house,name):
                _,_,side,kind = by_id[addr]
                check(bool(player)==(side==0) and rtti==('1' if kind=='vehicles' else '15'),
                      'Side or engine object type mismatch')
                snapshot[addr] = int(hp)
            continue
        end = re.fullmatch(r'harness-order (\d+) list: (\d+)', line)
        if not end:
            continue
        frame = int(end[1])
        if frame == SPAWN:
            check(snapshot.keys()==by_id.keys() and min(snapshot.values())>0, 'Incomplete initial roster')
            strength = snapshot
        report[frame] = {}
        for side,label in enumerate(('player','enemy')):
            seen = [a for a in snapshot if by_id[a][2]==side and snapshot[a]>0]
            hits = [strength[a]-snapshot[a] for a in seen if snapshot[a]<strength[a]]
            vehicles = sum(by_id[a][3]=='vehicles' for a in seen)
            report[frame][label] = dict(vehicles=vehicles, infantry=len(seen)-vehicles, absent=128-len(seen),
                                        damaged=len(hits), strength_lost=sum(hits))
        print('Added units at tick',frame,report[frame])
        snapshot = {}
    check(tuple(report)==CHECKS, 'Missing roster checkpoints')
    for side in ('player','enemy'):
        check(max(row[side]['damaged'] for row in report.values()) >= 2, f'No sustained damage to {side}')
    return dict(roster=roster, hunt=int(hunt[1]), hunt_queued=queued, direct_attacks=len(attacks), checkpoints=report)


def timing(text, paced, normal=False):
    before = text.partition('mo-present 530 ')[0]
    check('mo-atlas: active 1230x868' in before and 'Metal field 1230x868' in before
          and 'mo-graphics: Metal pipeline ready on metal' in before, 'No live Modern Metal atlas')
    windows = re.findall(r'^mo-window: (\w+) [-\d]+,[-\d]+ (\d+x\d+) usable .* density ([\d.]+)$',text,re.M)
    check(set(windows) == {('windowed','1152x720','2.00')}, 'Window size or density changed')
    check(('mo-pace: 60 Hz' in before)==paced, 'Unexpected pacing')
    if normal:
        speeds = re.findall(r'^mo-pace: 60 Hz[^\n]*\bspeed[ =]+(\d+)\b',text,re.M)
        check(set(speeds)=={'2'}, f'Expected normal campaign pacing at speed 2, got {speeds}')
    frames = [tuple(map(int,r)) for r in win.PRESENT.findall(text)]
    between = [(int(f),int(t)) for f,t in re.findall(r'^mo-between (\d+) (\d+)$',text,re.M)]
    check(len(frames)==text.count('mo-present ') and len(between)==text.count('mo-between '),
          'Unrecognised SDL timing record')
    check(all(list(row[1:])==sorted(row[1:]) for row in frames), 'Invalid timestamp sequence')
    first = {}
    for row in frames:
        first.setdefault(row[0],row[-1])
    draw_records = [(int(f),int(n),mode) for f,mode,n,*_ in win.VOXEL.findall(text)]
    results = dict(present={}, counts={}, visible_draws={}, spikes={}, simulation={}, issues=[])
    results['spawn_ticks'] = win.spawn_intervals(frames, between)
    a,b = PHASES['spawn'][0], PHASES['overall'][1]
    labels = Counter(row[0] for row in frames if a<=row[0]<=b)
    missing = [f for f in range(a,b+1) if not labels[f]]
    extras = {f:n for f,n in labels.items() if n>1}
    results.update(missing_labels=missing, repeated_labels=extras)
    print('Missing primary labels', missing, 'repeated labels and their counts', extras)
    unsupported = [f for f in missing if f+1 not in extras]
    if unsupported:
        results['issues'].append(f'Missing primary labels without a duplicate on the following tick {unsupported}')
    print('Presentation issues', results['issues'] or 'none')
    for phase,(a,b) in PHASES.items():
        check(a in first and b in first, f'Missing timing boundary in {phase}')
        lo,hi = first[a],first[b]
        primary = [(r[-1],r[0]) for r in frames if lo<=r[-1]<=hi]
        extra = [(t,f) for f,t in between if lo<=t<=hi]
        series = sorted(primary+extra)
        results['present'][phase] = interval([t for t,f in series])
        results['counts'][phase] = dict(primary=len(primary), between=len(extra), elapsed_ms=(hi-lo)/1e6,
                                        ticks=b-a, missing_labels=[f for f in range(a,b+1) if f not in first])
        results['simulation'][phase] = (b-a)*1e9/(hi-lo)
        # All SDL returns count, including multiple submissions in one simulation tick.
        results['spikes'][phase] = [(f,round((s-t)/1e6,3)) for (t,_),(s,f) in zip(series,series[1:])
                                     if 3*(s-t)>100000000]
        sample = [(n,mode) for f,n,mode in draw_records if a<=f<=b]
        check(sample, f'No tactical draw counts in {phase}')
        counts = [n for n,_ in sample]
        results['visible_draws'][phase] = dict(n=len(counts), minimum=min(counts), median=median(counts),
            p95=quantiles(counts,n=100,method='inclusive')[94], maximum=max(counts),
            modes=dict(Counter(mode for _,mode in sample)))
    # Measure stages over all intervals in the combat result.
    # A gap includes the next simulation and software rendering, not just AI.
    # Processing an intermediate return also consumes part of a primary interval.
    a,b = PHASES['overall']
    full = [r for r in frames if first[a]<=r[-1]<=first[b]]
    check(all(q[1]>=r[-1] for r,q in zip(full,full[1:])), 'Overlapping SDL primary records')
    stages = {'before host': win.report.stats([q[1]-r[-1] for r,q in zip(full,full[1:])])}
    for i,name in enumerate(('scene+upload','HD overlay','draw submit','present call'), start=1):
        stages[name] = win.report.stats([r[i+1]-r[i] for r in full[1:]])
    results['primary_stages'] = stages
    print_stats('SDL return',results['present'])
    print_stats('Primary CPU',stages)
    for phase in PHASES:
        totals, stats = results['counts'][phase], results['present'][phase]
        print(f"{phase:10} {totals['ticks']} simulation ticks at {results['simulation'][phase]:.2f}/s, "
              f"{totals['primary']} primary + {totals['between']} interpolated SDL returns, "
              f"{stats['fps']:.2f} FPS, p95 {stats['p95']:.2f} ms")
        print(phase, 'vehicle and aircraft draws per tactical pass', results['visible_draws'][phase])
        print(phase, 'largest spikes >33⅓ ms (end tick, ms)', sorted(results['spikes'][phase],
              key=lambda pair: -pair[1])[:5] or 'none')
    check(results['visible_draws']['opening']['maximum']>=140, 'Too few actual visible vehicle draws')
    return results


def verify(path, compare=None, *, through_defeat=False):
    path = path.resolve(strict=True)
    check(path.parent==win.HERE, 'Expected run under graphics19')
    cfg = win.read(path/'config.json')
    env = cfg['environment']
    check(cfg['case']=='battle' and str(cfg['build']) in ('19','24','25','26','27','28','29','30','32','33','34','35','36'), 'Unexpected application or case')
    check(cfg['script']==SCRIPT==(path/'mission.script').read_text() and env['RA2_NATIVE_ORDERS']==ORDERS,
          'Different battle script')
    check(env['MO_MISSION_ID']=='SROAD' and env['MO_DIFFICULTY']=='0' and env['RA2_NATIVE_SOAK_SEED']=='1',
          'Different simulation setup')
    normal = not any(k in env for k in win.TIMING_OVERRIDES)
    if normal:
        check('SDL_VIDEO_DRIVER' not in env and env.get('MO_VEHICLE_TIMING')=='1' and
              set(win.OVERRIDES).intersection(env)=={'MO_VEHICLE_TIMING'}, 'Unexpected campaign override')
    else:
        check(env.get('RA2_NATIVE_SOAK_SPEED')=='0' and env.get('RA2_NATIVE_UNCAPPED')=='1'
              and env.get('MO_WINDOW_PACE') in ('0','60'), 'Unexpected simulation speed or pacing')
    text = (path/'run.log').read_text(errors='replace')
    # The extended orders trigger the scripted defeat camera at 803.
    last = 1041 if through_defeat else END
    result_word='lost' if through_defeat else 'played'
    check(f'soak-end SROAD.MAP {result_word} at frame {last}' in text and
          'mo-display: 1440x900 points, play 1398x900, sidebar 720 rows, modern' in text, 'Wrong scene')
    check(not re.search(r'host: window dump|unrecovered|standard upload|falling back to standard|mismatched [1-9]|'
                        r'mo-atlas: .*?(?:unavailable|failed)|crash:|signal \d+|unknown key|cannot read line', text),
          'Abnormal termination, rendering fallback or script errors')
    dummy = env.get('SDL_VIDEO_DRIVER')=='dummy'
    paced = normal or env['MO_WINDOW_PACE']=='60'
    result = dict(build=cfg['build'],sha256=cfg['sha256'],case=cfg['case'],dummy=dummy,paced=paced,normal=normal,
                  overrides={k:env[k] for k in win.OVERRIDES if k in env})
    result.update(combat(text))
    digest = re.findall(r'^soak-digest (\d+) (\w+)',text,re.M)
    check([int(k) for k,_ in digest]==list(range(1,last+1)),'Incomplete simulation digests')
    if through_defeat:
        views=re.findall(r'^harness-view (-?\d+),(-?\d+) locked ([01]) zoom 1\.000 frame (\d+)$',text,re.M)
        check([int(f) for x,y,lock,f in views]==list(range(520,last+1)), 'Incomplete defeat camera')
        check(all((x,y,lock)==(('-60','3120','0') if int(f)<803 else ('210','3045','1'))
                  for x,y,lock,f in views if int(f)>=532),'Unexpected camera movement')
        check(digest[-1][1]=='f5db34ae','Final battle outcome diverged')
        print('Scripted defeat camera at 803, completed at 1041. All presentations included through 1040.')
    else:
        views = re.findall(r'^harness-view (-?\d+),(-?\d+) locked 0 zoom 1\.000 frame (\d+)$',text,re.M)
        check([int(f) for x,y,f in views] == list(range(520,END)), 'Camera trace incomplete')
        check({(x,y) for x,y,f in views if int(f)>=532}=={('-60','3120')}, 'Battle not centred on first HTNK')
    identity = [ORDERS,SCRIPT,digest,views,result['checkpoints']]
    result['fingerprint'] = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    result.update(digest_count=len(digest), final_digest=digest[-1][1], views=len(views))
    print(len(digest), 'simulation digests, final',digest[-1][1],len(views),'camera samples')
    if not dummy:
        result.update(timing(text,paced,normal))
    if compare is None and paced and not normal and not dummy:
        compare = win.baseline('battle')
    if compare:
        compare = compare.resolve(strict=True)
        ref = win.read(compare/'summary.json')
        old_cfg = win.read(compare/'config.json')
        check(ref['build']=='18' and ref['case']=='battle' and ref['sha256']==old_cfg['sha256']==win.SHA18,
              'Expected the released build 18 battle')
        check(ref.get('normal',False)==normal, 'Compare battle runs at the same simulation speed')
        check(old_cfg['script']==SCRIPT==(compare/'mission.script').read_text() and
              old_cfg['environment']['RA2_NATIVE_ORDERS']==ORDERS, 'Build 18 inputs differ')
        prior = (compare/'run.log').read_text(errors='replace')
        expected = re.findall(r'^soak-digest (\d+) (\w+)',prior,re.M)
        check([int(f) for f,_ in expected]==list(range(1,last+1)), 'Incomplete reference digests')
        mismatch = [int(f) for (f,d),(_,old) in zip(digest,expected) if d!=old]
        check(not mismatch, f'Build 18 simulation diverged at {len(mismatch)} ticks, first {mismatch[:8]}')
        check(re.findall(r'^harness-view .*$',text,re.M)==re.findall(r'^harness-view .*$',prior,re.M),
              'Build 18 camera trace differs')
        check(ref['fingerprint']==result['fingerprint'], 'Simulation, camera or battle history differs')
        result['reference'] = compare.name
        result.update(reference_sha256=ref['sha256'], matched_digests=len(expected), matched_views=len(views))
        print('Matched all',len(expected),'simulation digests,',len(views),'camera samples, damage and orders against',compare.name)
        if not dummy and not ref['dummy'] and ref['paced']==paced:
            previous = [tuple(map(int,r)) for r in win.PRESENT.findall(prior)]
            extras = [(int(f),int(t)) for f,t in re.findall(r'^mo-between (\d+) (\d+)$',prior,re.M)]
            result['reference_spawn_ticks'] = win.spawn_intervals(previous, extras, title='Build 18 spawn')
            print('Change relative to build 18')
            for phase in PHASES:
                print(phase, ' '.join(f"{k} {100*(result['present'][phase][k]/ref['present'][phase][k]-1):+.1f}%"
                                      for k in ('fps','p95','worst')))
    (path/'summary.json').write_text(json.dumps(result,indent=2))
    mode = 'simulation only' if dummy else 'normal campaign Metal' if normal else 'paced Metal' if paced else 'uncapped Metal'
    print('PASS',cfg['build'],mode,path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app',type=Path,default=win.benchmark.APP)
    parser.add_argument('--verify',type=Path,help='Recheck an existing profile offline')
    parser.add_argument('--compare',type=Path,help='Require an identical simulation against this profile')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--normal',action='store_true',help='Use the normal campaign speed and automatic pacing')
    mode.add_argument('--paced',action='store_true',help='Enable 60 Hz pacing')
    mode.add_argument('--dummy',action='store_true',help='No GUI, simulation only with cached standard vehicles')
    args = parser.parse_args()
    verify(args.verify or win.launch(args,battle=sys.modules[__name__]),args.compare)
