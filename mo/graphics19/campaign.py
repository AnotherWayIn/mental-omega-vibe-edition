# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure normal-speed Modern campaign play in the Retina window.

From NativeRetail use ../.native-tools/bin/python -B -u mo/graphics19/campaign.py
with --app PATH if testing a staged bundle. Recheck offline with --verify RUN.
No speed, pacing or detail overrides are passed to the game.
"""
import argparse
import json
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
from windowed import HERE, SHA18, benchmark, check, interval, print_stats, read, report, baseline as prior_run, launch

BETWEEN = re.compile(r'^\d+ mo-between (\d+) (\d+)$', re.M)
NO_OVERRIDES = {'RA2_NATIVE_SOAK_SPEED', 'RA2_NATIVE_UNCAPPED', 'MO_WINDOW_PACE',
                'MO_VEHICLE_DETAIL', 'MO_VEHICLE_BUDGET_MS', 'RA2_NATIVE_HD_BUDGET_MS'}


def camera(text):
    first, last = report.SECTIONS['overall']
    rows = [(int(f), int(t), int(x), int(y)) for t,x,y,f in report.VIEW.findall(text)
            if first <= int(f) <= last]
    check([row[0] for row in rows] == list(range(first,last+1)), 'Missing or repeated camera records')
    return {f:(t,x,y) for f,t,x,y in rows}


def timing(text, views, issues):
    # The harness stamps the end of each simulation tick at the pipe reader.
    # Both kinds of SDL return carry device timestamps from SDL_GetTicksNS.
    # Never subtract a device timestamp from a pipe timestamp.
    frames = [tuple(map(int, row)) for row in report.PRESENT.findall(text)]
    extras = [(int(f),int(t)) for f,t in BETWEEN.findall(text)]
    check(len(frames) == text.count(' mo-present ') and len(extras) == text.count(' mo-between '),
          'Unexpected SDL timing format')
    check(all(list(p[1:]) == sorted(p[1:]) for p in frames), 'Unordered primary timing fields')
    first, last = report.SECTIONS['overall']
    primary = {}
    for p in frames:
        primary.setdefault(p[0],p[-1])
    missing = [f for f in range(first,last+1) if f not in primary]
    # Presentations can be deferred by the SDL host to the next loop.
    # Report missing labels even if an equal number appear on the next frame.
    deferred = [f for f in missing if sum(row[0]==f+1 for row in frames)>=2]
    print('Missing frame labels',missing,'with extra submission on following tick',deferred)
    if missing!=deferred:
        issues.append(f'Unaccounted missing frame labels {sorted(set(missing)-set(deferred))}')
    misplaced = [f for f,t in extras if first < f <= last and f-1 in primary and f in primary
                 and not primary[f-1] < t < primary[f]]
    if misplaced:
        issues.append(f'Interpolation outside adjacent primary returns at {misplaced[:8]}')
    result = dict(game={}, primary={}, between={}, present={}, counts={}, missing_labels=missing, deferred=deferred)
    for phase,(a,b) in report.SECTIONS.items():
        result['game'][phase] = interval([views[f][0] for f in range(a,b+1)])
        # Same primary-to-primary window for both streams. A late cursor
        # update can reuse a frame label. Distinct SDL return times count.
        check(a in primary and b in primary, f'Missing timing boundary in {phase}')
        start, stop = primary[a], primary[b]
        normal = [p[-1] for p in frames if start <= p[-1] <= stop]
        interpolated = [t for f,t in extras if start <= t <= stop]
        moving = sum(views[f-1][1:] != views[f][1:] for f,t in extras if a < f <= b and start <= t <= stop)
        unique = sorted(set(normal+interpolated))
        duplicates = len(normal)+len(interpolated)-len(unique)
        if duplicates:
            issues.append(f'{phase} has {duplicates} duplicate SDL timestamps')
        result['primary'][phase] = interval(sorted(set(normal)))
        if len(set(interpolated)) >= 3:
            result['between'][phase] = interval(sorted(set(interpolated)))
        result['present'][phase] = interval(unique)
        result['counts'][phase] = dict(primary=len(normal), between=len(interpolated), unique=len(unique),
                                       moving_between=moving, duplicate_timestamps=duplicates,
                                       labels=b-a+1, elapsed_ms=(stop-start)/1e6)
        print(f'{phase:10} {len(unique)} unique SDL returns, {len(normal)} primary, '
              f'{len(interpolated)} interpolated, {b-a+1} simulation labels')
    if result['counts']['overall']['primary']<last-first+1:
        issues.append('Fewer actual primary submissions than game ticks')
    for key,label in [('game','simulation'), ('primary','primary SDL'), ('between','between SDL'), ('present','all SDL')]:
        if result[key]:
            print_stats(label,result[key])
    print('Interpolated returns during actual camera movement', result['counts']['scroll']['moving_between'])
    if not result['counts']['scroll']['moving_between']:
        issues.append('No interpolated SDL presentations during camera motion')
    return result


def verify(path, fast=None):
    path = path.resolve(strict=True)
    check(path.parent == HERE, 'Expected a campaign run under graphics19')
    cfg = read(path/'config.json')
    env = cfg['environment']
    check(cfg['case'] == 'campaign' and str(cfg['build']) == '19' and not NO_OVERRIDES.intersection(env),
          'Expected build 19 with normal campaign timing')
    text = (path/'timed.log').read_text(errors='replace')
    check('scenario: starting SROAD.MAP' in text and 'host: quitting' in text, 'Wrong mission or incomplete run')
    check('mo-display: 1440x900 points, play 1398x900, sidebar 720 rows, modern' in text and
          set(report.WINDOW.findall(text)) == {('windowed','1152x720','2.00')}, 'Unexpected display')
    before = text.partition('mo-present 540 ')[0]
    check('mo-graphics: Metal pipeline ready on metal' in before and 'mo-atlas: active 1230x868' in before
          and 'Metal field 1230x868' in before, 'Expected active Metal with Modern artwork')
    check(not re.search(r'host: window dump|unrecovered|standard upload|falling back to standard|mismatched [1-9]|'
                        r'mo-atlas: .*?(?:unavailable|failed)|mo-art(?:17|18|19)?: |mo-world: origin |crash:|signal \d+|'
                        r'mo-motion: direct display|unknown key|cannot read line', text),
          'Abnormal run, fallback or expensive diagnostics')
    issues = []
    pace = re.findall(r'mo-pace: 60 Hz[^\n]*\bspeed[ =]+2\b[^\n]*',text)
    print('Window pacing', pace[:2] or 'no speed 2 announcement')
    if not pace:
        issues.append('No 60 Hz campaign speed 2 pacing announcement')
    views = camera(text)
    current = timing(text,views,issues)
    changes = {phase:sum(views[i][1:] != views[i+1][1:] for i in range(a,b))
               for phase,(a,b) in report.SECTIONS.items()}
    if changes['steady'] or changes['scroll'] < 235:
        issues.append(f'Unexpected camera movement {changes}')
    controls = re.findall(r'harness-fire HTNK &\S+ -> GHTNK h\d+ &(\S+)',text)
    if len(controls) < 5 or 'harness-where HTNK px615,434' not in text:
        issues.append('Combat fixture or recentring failed')
    ref = prior_run('campaign')
    prior = read(ref/'config.json')
    check(prior['case']=='campaign' and str(prior['build'])=='18' and not NO_OVERRIDES.intersection(prior['environment']),
          'Expected previous release at the same normal game speed')
    check(read(ref/'summary.json')['sha256']==prior['sha256']==SHA18,'Wrong reference executable')
    check(cfg['script'] == (path/'mission.script').read_text() == prior['script'] == benchmark.SCRIPT,
          'Script differs from reference')
    for key in ('RA2_NATIVE_ORDERS','RA2_NATIVE_SOAK_SEED','MO_DIFFICULTY','MO_MISSION_ID','MO_DISPLAY_MODE','MO_GRAPHICS'):
        check(env[key] == prior['environment'][key], f'{key} differs from reference')
    old = (ref/'timed.log').read_text(errors='replace')
    expected = camera(old)
    drift = [f for f in views if views[f][1:] != expected[f][1:]]
    print('Camera changes',changes, 'matched',len(views)-len(drift),'of',len(views),'samples from',ref.name)
    # Compare simulation only at equal speed. An optional same-binary
    # uncapped replay also verifies the camera under different pacing.
    exact = None
    if fast:
        checkpoint = camera((fast/'timed.log').read_text(errors='replace'))
        check(read(fast/'config.json')['sha256']==cfg['sha256'],'Fast reference differs from campaign code')
        exact=sum(views[f][1:]==checkpoint[f][1:] for f in views)
        check(exact==len(views),'Camera positions differ at different speeds on this build')
    distance=max(max(abs(i-j) for i,j in zip(views[f][1:],expected[f][1:])) for f in views)
    print('Maximum difference from build 18 in pixels',distance)
    if distance>1:
        issues.append(f'Camera diverged at {len(drift)} samples, max {distance} pixels')
    digest = re.compile(r'soak-digest (\d+) (\w+)')
    actual, baseline = digest.findall(text), digest.findall(old)
    check([int(f) for f,_ in baseline] == list(range(100,1201,100)), 'Incomplete baseline simulation')
    differing = [int(f) for f,d in baseline if dict(actual).get(f) != d]
    if actual != baseline:
        issues.append(f'Checkpoint divergence at {differing} or missing/duplicated simulation records')
    print('Simulation checkpoints matched',len(baseline)-len(differing),'of',len(baseline))
    current.update(build=cfg['build'], sha256=cfg['sha256'], reference=ref.name, reference_sha256=prior['sha256'],
                   case='campaign', pace=pace, changes=changes, camera_drift=drift, camera_max=distance, fast_match=exact, digests=actual,
                   digest_drift=differing, issues=issues)
    (path/'summary.json').write_text(json.dumps(current,indent=2))
    print('Campaign issues', issues or 'none')
    check(not issues, ' | '.join(issues))
    print('PASS normal campaign at speed 2, Metal, real camera movement and matching simulation',path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app',type=Path,default=benchmark.APP)
    parser.add_argument('--verify',type=Path,help='Recheck a completed campaign profile without opening a window')
    parser.add_argument('--fast-reference',type=Path,help='Also check camera against a build 19 uncapped Modern run')
    args = parser.parse_args()
    verify(args.verify or launch(args,campaign=True), args.fast_reference)
