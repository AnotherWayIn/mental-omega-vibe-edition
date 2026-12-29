# SPDX-License-Identifier: GPL-3.0-or-later
"""Two local UDP clients and six Normal AI in an eight-slot Standard match.

Run from NativeRetail with -B. Omit --visible for a simulation-only pilot.
    python3 -B mo/vibe39/diagnostics/large_lan.py --frames 10000 --visible --mixer
    python3 -B mo/vibe39/diagnostics/large_lan.py --frames 10000 --level 2 --mixer
    python3 -B mo/vibe39/diagnostics/large_lan.py --check <run-directory-or-report> --level 2 --mixer

For an installed app, pass the original report to --check after an upgrade.
Its recorded executable hashes identify the release used at capture time.

Use the real lobby and orders from pair.py. Sample the existing read-only
roster hook, never create units, edit the state, reveal terrain or move the
camera to follow opponents. Release builds can enumerate maps differently,
so check the actual scenario name on both Macs before accepting a run.
"""
import argparse
from collections import Counter, namedtuple
import hashlib
import json
from pathlib import Path
import plistlib
import re
import sys

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import pair
import run_clock
from verify_pair import Profile, pace
from diagnostics.artwork import WORLD_RELEASES, check_art, needs_art
from diagnostics.check_upgrade import IDENTITIES


MAP = 'cloverconflict.yrm'
INDEX = 141  # mo-index on the supplied builds, not the map's menu sort order
SIDES = (3, 4, 6, 7, 9, 10)
OTHER_SIDES = tuple(country for country in range(12) if country not in SIDES)
PLAYERS = ('Alpha', 'Bravo')
RELEASES = {'39.1':'ready','39.2':'ready392','39.3':'ready393'}
RELEASES.update({rev:'ready'+rev.replace('.','') for rev in WORLD_RELEASES})
# The handoff case repeatedly hits the end of training. The burst case
# exercises adding units to a live queue using the same 24 orders.
HANDOFF = ['2010 click @tab=2', *(f'{2050+75*i} click @cameo=E1' for i in range(24))]
DEFEND = ['2010 click @tab=2', *(f'{2050+530*i+8*j} click @cameo=E1' for i in range(4) for j in range(6))]
RATES = (60, 45, 30, 20, 15, 12, 10)
Unit = namedtuple('Unit', 'house kind rtti hp x y addr')
ROW = re.compile(r'^harness-list h([0-7])p? (\S+) r(\d+) s(-?\d+) @(-?\d+),(-?\d+) &(\S+)')
END = re.compile(r'^harness-order \+?(\d+) list: (\d+)')


def matched_release(lines, public_host=False):
    """Find a known release without assuming that installed apps have stayed put."""
    logged={}
    for index,player in enumerate(PLAYERS):
        role='public' if bool(index)!=public_host else 'private'
        [logged[role]]=[line.rsplit(' sha256 ',1)[1] for line in lines
                        if line.startswith(player+' exe ') and ' sha256 ' in line]
    for version,folder in RELEASES.items():
        proof=HERE/'patch'/folder/'evidence.json'
        if proof.exists():
            manifest=json.loads(proof.read_text())
            assert manifest['revision']==version
            if all(manifest['hashes'][k]==v for k,v in logged.items()):
                return version,logged
    return None,logged


def released_pair(lines, public_host=False):
    """Require both roles from exactly one locally packaged patch."""
    version,logged = matched_release(lines,public_host)
    if version is None:
        raise AssertionError('Expected two known, matching released clients')
    return version,logged


def trial_pair(stage):
    """Bind both roles to a single, unambiguous signed local trial."""
    assert re.fullmatch(r'dev[1-9][0-9]*',stage)
    trials = [(root,version) for version in ('39.2','39.3','39.4')
              if (root := HERE/'patch'/('trial'+version.replace('.','')+'-'+stage)).is_dir()]
    assert len(trials)==1, f'Expected one signed trial for {stage}'
    root,version = trials[0]
    proof = root/'trial.json'
    assert proof.resolve(strict=True)==proof
    manifest = json.loads(proof.read_text())
    assert manifest['revision']==version and manifest['stage']==stage
    hashes = manifest['hashes']
    apps, digests = [], []
    for role in ('private','public'):
        app = root/role/'Mental Omega Vibe Edition.app'
        info = app/'Contents/Info.plist'
        exe = app/'Contents/MacOS/MentalOmega'
        assert exe.resolve(strict=True)==exe and info.resolve(strict=True)==info
        props = plistlib.loads(info.read_bytes())
        assert props['CFBundleIdentifier']==IDENTITIES[role] and props['CFBundleExecutable']==exe.name
        assert str(props['CFBundleVersion'])==version
        assert hashlib.sha256(exe.read_bytes()).hexdigest()==hashes[role]
        apps.append(app)
        digests.append(hashes[role])
    return apps, digests


def setup(name, original=pair.config, *, sides=SIDES):
    assert sides in (SIDES, OTHER_SIDES)
    ini = original(name).replace('ScenIndex=2\n', f'ScenIndex={INDEX}\n')
    for slot, country in enumerate(sides, 2):
        ini = re.sub(rf'^Slot{slot:02}=.*$', f'Slot{slot:02}=5,{country},-2', ini, flags=re.M)
    assert 'Slot01=2,' in ini and ini.count('=5,') == 6
    return ini


def actions(host, original=pair.actions):
    # Additional read-only samples are tied to the same scenario tick.
    return original(host) + '; +2100/150 list'


def defended_script(host,frames,original=pair.script):
    # Preserve the opening, then buy infantry in the normal queue.
    return original(host,frames) + DEFEND


def handoff_script(host,frames,original=pair.script):
    return original(host,frames) + HANDOFF


def opening(root):
    extra=[]
    for name in PLAYERS:
        events = (root/name/'input.script').read_text().splitlines()
        extra.append([e for e in events if e.split()[0].isdigit() and int(e.split()[0])>=2000
                      and not e.endswith(' quit')])
    if extra==[[],[]]:
        return 'original'
    if extra==[HANDOFF,HANDOFF]:
        return 'handoff'
    if extra!=[DEFEND,DEFEND]:
        raise ValueError('Unexpected or incomplete late sidebar orders')
    return 'defended'


def verify_defence(folder,log,name,failures,orders=DEFEND):
    env = json.loads((folder/'env.json').read_text())
    issued = [int(t) for t in re.findall(r'^mo-eva f(\d+) produced E1 ',log,re.M) if int(t)>2050]
    print(name,'additional GI deliveries',len(issued),'first and last',issued[:1],issued[-1:])
    if (env.get('MO_EVA_LOG')!='1' or env.get('RA2_NATIVE_SCRIPT_AS_USER')!='1'
            or len(issued)!=len(orders)-1 or issued!=sorted(set(issued))
            or any(t<=int(click.split()[0]) or f'mo-eva f{t} request EVA_UnitReady\n' not in log
                   for click,t in zip(orders[1:],issued))):
        failures.append(name+' additional infantry production incomplete')


def snapshots(log):
    # A list ends with its order result. Ignore neutral/civilian houses,
    # dead objects and off-map placeholders (queued objects at 0,0 or 1,1).
    rows = []
    for line in log.splitlines():
        if m := ROW.match(line):
            h, name, rtti, hp, x, y, addr = m.groups()
            if int(hp) > 0 and min(int(x), int(y)) > 1:
                rows.append(Unit(int(h), name, int(rtti), int(hp), int(x), int(y), addr))
        elif m := END.match(line):
            yield int(m[1]), rows
            rows = []


def combat(samples, failures):
    previous = {}
    peaks = Counter()
    yards = {}
    contacts = []
    damage = []
    totals = []
    # Sampled health loss near an opponent is evidence of contact. It
    # cannot identify the attacker or count blows between observations.
    for tick, rows in samples:
        bases = Counter(u.house for u in rows if u.rtti == 6)
        for u in rows:
            if u.kind in ('GACNST', 'NACNST', 'YACNST', 'FACNST'):
                yards.setdefault(u.house, (tick, u.kind))
        peaks |= bases
        humans = [u for u in rows if u.house < 2]
        mobile = [u for u in rows if u.house >= 2 and u.rtti != 6]
        totals.append((len(mobile), tick, sum(bases[h] for h in range(2, 8))))
        for u in humans:
            close = [v for v in mobile if (v.x-u.x)**2 + (v.y-u.y)**2 <= 12**2]
            if close:
                contacts.append((tick, u.house, u.kind, u.x, u.y, len(close)))
                old = previous.get((u.house, u.kind, u.addr))
                if old and old.hp > u.hp:
                    damage.append((tick, u.house, u.kind, old.hp, u.hp, close[0].kind))
        previous = {(u.house, u.kind, u.addr): u for u in humans}
    print('First observed yards by house', sorted(yards.items()))
    print('Peak sampled buildings per house', sorted(peaks.items()))
    print('Snapshots', len(samples), 'peak AI mobile objects / tick / buildings', max(totals, default=None))
    if len(yards) != 8 or any(peaks[h] < 2 for h in range(2, 8)):
        failures.append('did not observe all eight yards and six expanding AI bases')
    for h, name in enumerate(PLAYERS):
        near = [c for c in contacts if c[1] == h]
        hit = [c for c in damage if c[1] == h]
        print(name, 'first within 12 cells (tick, house, type, x, y, opponents)', near[:1],
              'samples with contact', len({c[0] for c in near}))
        print(name, 'observed HP decreases near AI (tick, house, type, from, to, nearby)',
              len(hit), 'first', hit[:1])
    if not damage:
        failures.append('no sampled human HP decrease near an AI mobile unit')
    return damage[0][0] if damage else None


def timing(name, values, target, contact, failures):
    if len(values) < 2 or values[-1][1] - values[0][1] <= 10**9:
        failures.append(name + ' insufficient timing data')
        return
    for label, start in [('overall', 1), ('late', 5000), ('contact', contact)]:
        if start is None:
            continue
        sample = [t for i, t in values if i >= start]
        if len(sample) < 2 or sample[-1] - sample[0] <= 10**9:
            continue
        mean, low, gap = pace(sample)
        print(f'{name} {label} from {start} mean {mean:.3f}, lowest rolling second {low}, max gap {gap:.2f} ms')
        if not .9 * target <= mean <= 1.1 * target or low < .9 * target:
            failures.append(f'{name} {label} below pacing requirement')


def early_finish(root, target, require_return):
    # An ended match can be checked separately, but never reported as
    # having completed the full benchmark.
    checks = []
    for name in PLAYERS:
        log = (root/name/'run.log').read_text(errors='replace')
        end = 'mo-network: match activity ended'
        score = '"GUI:MultiplayerScore"'
        assert log.count(end)==log.count(score)==1, name
        game,after = log.split(end)
        assert score in after and '"GUI:Continue"' in after
        assert not re.search(r'^crc ',after,re.M)
        if require_return:
            page,menu = re.split(r'^dialog shown #\d+',after.split(score)[1],flags=re.M)[:2]
            assert re.search(r'^click \d+,\d+ -> 0x[\da-f]+ id 1745$',page,re.M),name
            assert all(f'"GUI:{word}"' in menu for word in ('Join','New','MainMenu','Games')),name
            print(name,'Continue returned to the Network game list')
        seq = re.findall(r'^crc (\d+) ([a-fA-F0-9]+)$',game,re.M)
        assert 5001<len(seq)<target and all(int(n)==i for i,(n,_) in enumerate(seq))
        checks.append(seq)
    assert checks[0]==checks[1]
    print('Separate score check, both games ended at tick',len(checks[0])-1,
          'before the',target,'tick benchmark goal')
    return len(checks[0])


def check(root, frames, rate, visible, mixer=False, level=10, *, score=None,
          executable=None, build=None):
    failures, snapshots_by_side, traces, clocks = [], [], [], []
    plan = opening(root)
    print('Scripted opening',plan)
    print('Expected Standard tech level', level, 'for two people and six computer opponents')
    if f'{frames} quit' not in (root/'Alpha/input.script').read_text().splitlines():
        failures.append('requested tick count does not match the launch script')
    if score:
        frames = early_finish(root,frames,score=='return')
    for side, name in enumerate(PLAYERS):
        path = root / name / 'run.log'
        p = Profile(path)
        traces.append(p)
        log = path.read_text(errors='replace')
        if plan!='original':
            verify_defence(root/name,log,name,failures,DEFEND if plan=='defended' else HANDOFF)
        print(name, 'last CRC', max(p.crcs, default=None), 'requested through', frames-1,
              'score screen', '"GUI:MultiplayerScore"' in log, 'activity ended', 'match activity ended' in log)
        houses = re.findall(r'^mo-era: house (\d+) human (\d+) cap (\d+)', log, re.M)
        if (f'scenario: starting {MAP}' not in log or 'mo-era: supers 0 mode 1 ' not in log or
                f'mo-era: match {level} mission 0' not in log or
                sorted(houses) != [(str(i), str(int(i < 2)), str(level)) for i in range(8)]):
            failures.append(f'{name} unexpected scenario, mode or houses {houses}')
        if p.errors or re.search(r'crash:|mo-sync: state mismatch|unrecovered|signal \d+|harness-spawn|no point for ', log):
            failures.append(name + ' trace errors or missing controls')
        for peer, suffix in zip(PLAYERS, ('7', '8')):
            if (f'list text id 1343: [{peer}] {peer.lower()}chat' not in log or
                    f'{peer}:{peer.lower()} ready {suffix}' not in log):
                failures.append(f'{name} missing chat from {peer}')
        clocks.append(re.findall(r'^mo-network: (?:host|guest) start send (\d+) ahead (\d+)', log, re.M))
        # The guest can advance a few frames beyond the host's scripted quit.
        samples = [(i, rows) for i, rows in snapshots(log) if i < frames]
        snapshots_by_side.append(samples)
        unit = ('E1', 'ENGINEER')[side]
        counts = [Counter(u.kind for u in rows if u.house == side) for _, rows in samples]
        moves = len(re.findall(r'^harness-go [1-9]', log, re.M))
        print(name, 'group moves', moves, 'fire orders', log.count('harness-fire E1 '),
              unit, 'start and peak', (counts[0][unit], max(c[unit] for c in counts)) if counts else None)
        if (not moves or not counts or not any(c['GAPILE'] for c in counts) or
                max(c[unit] for c in counts) <= counts[0][unit]):
            failures.append(name + ' group movement or construction/delivery missing')
        if side and 'harness-fire E1 ' not in log:
            failures.append('Bravo did not issue a fire order')
        if set(re.findall(r'^mo-lan: frame \d+ .*?target (\d+)', log, re.M)) != {str(rate)}:
            failures.append(name + ' unexpected negotiated tick target')
        if mixer:
            peaks = re.findall(r'^audio: mixed \d+ frames, [1-9]\d* of \d+ buffers playing, peak ([1-9]\d*)', log, re.M)
            print(name, 'nonzero mixer samples', len(peaks), 'highest peak', max(map(int,peaks), default=0))
            if len(peaks) < 2 or '(driver dummy,' not in log:
                failures.append(name + ' did not mix active sound into silent output')
        if visible and not side:
            verify_graphics(log,frames,failures,rate,executable=executable,build=build)
    a, b = traces
    print('Negotiated send and lead', clocks)
    if len(clocks[0]) != 1 or clocks[0] != clocks[1]:
        failures.append('different or missing network clocks')
    bad = [i for i in range(frames) if len(a.crcs.get(i, [])) != 1 or a.crcs.get(i) != b.crcs.get(i)]
    print('Matching unique CRCs', frames-len(bad), '/', frames, 'first missing or unequal', bad[:1])
    if bad or list(root.glob('*/w/SYNC*.TXT')):
        failures.append('incomplete or divergent simulation')
    def roster(samples):
        return [(tick, Counter(u[:-1] for u in rows)) for tick, rows in samples]
    if roster(snapshots_by_side[0]) != roster(snapshots_by_side[1]):
        failures.append('sampled player and AI rosters differ')
    if not snapshots_by_side[0] or snapshots_by_side[0][-1][0] < frames-155:
        failures.append('late roster samples missing')
    contact = combat(snapshots_by_side[0], failures)
    for name, p in zip(PLAYERS, traces):
        steps = [(i, t) for i, t in p.steps if 1 <= i < frames]
        if [i for i, _ in steps] != list(range(1, frames)):
            failures.append(name + ' missing or repeated simulation steps')
        timing(name+' ticks/s', steps, rate, contact, failures)
    if visible:
        shown = presentations(a,frames,rate,failures)
        if shown:
            timing('Alpha FPS', shown, 60, contact, failures)
    else:
        print('Headless pilot, no display FPS measured')
    if not run_clock.uninterrupted(root):
        failures.append(run_clock.INTERRUPTED)
    if failures:
        raise SystemExit('FAIL ' + ' / '.join(failures))
    if score:
        print('PASS synchronized gameplay to both score screens. Full-duration benchmark incomplete.')
    else:
        print('PASS eight-player Standard LAN, sampled combat, synchronized simulation and pacing')


def presentations(profile,frames,rate,failures):
    # Leave five ticks before quit for Metal callbacks. A second present
    # on a tick is valid, but cannot replace an absent or skipped callback.
    last = frames-6
    rows = [(i,k) for i,k in profile.returns if 1 <= i <= last]
    shown = [(i,profile.callbacks[k][0]) for i,k in rows if k and
             len(profile.callbacks.get(k,())) == 1 and profile.callbacks[k][0] > 0]
    ticks = {i for i,_ in shown}
    print('Host Metal presentations',len(shown),'unshown or unmatched',len(rows)-len(shown),
          'covered ticks',len(ticks),'of',last)
    if (len(shown)!=len(rows) or len(shown)<.9*last*60/rate or not {1,last}<=ticks
            or (rate==60 and len(ticks)!=last)
            or any(k2!=k1+1 or i2<i1 for (i1,k1),(i2,k2) in zip(rows,rows[1:]))
            or any(t2<=t1 for (_,t1),(_,t2) in zip(shown,shown[1:]))):
        failures.append('incomplete Metal timing')
        return []
    return shown


def verify_graphics(log,frames,failures,rate,*,executable=None,build=None):
    if needs_art(log,executable=executable,build=build):
        try:
            check_art(log)
            print('PASS all four Modern artwork acknowledgements and live atlas')
        except ValueError as exc:
            failures.append(str(exc))
    windows = re.findall(r'^mo-window: (.+)$',log,re.M)
    shaders = set(re.findall(r'^mo-graphics: (.*shading.*)$',log,re.M))
    if re.search(r'^(?:host: fullscreen\b|mo-network: display covered frame )',log,re.M):
        failures.append('host left visible windowed mode')
    if (not windows or any(not re.match(r'windowed .* 1152x720 .* density 2\.00$',s) for s in windows)
            or shaders != {'full shading, 8 halo samples, 3 shadow samples'}
            or 'mo-atlas: active' not in log or 'enhancements: vsync on' not in log):
        failures.append('missing windowed Retina, vsync, full shading or Modern graphics')
    detail = re.findall(r'^mo-voxel: frame (\d+) mode (\S+) draws (\d+) work \S+ ms limited (\d+) next (\S+)$',log,re.M)
    measured = [(t,m,n,limit,next_mode) for t,m,n,limit,next_mode in detail if 1<=int(t)<frames-5]
    reduced = [t for t,m,n,limit,next_mode in measured if limit!='0' or m!='standard' or next_mode!='standard']
    print('Vehicle samples',len(measured),'draws',sum(int(row[2]) for row in measured),'limited or changed',len(reduced))
    ticks = {int(row[0]) for row in measured}
    if (not {1,frames-6}<=ticks or (rate==60 and len(ticks)!=frames-6)
            or not any(int(row[2]) for row in measured) or reduced):
        failures.append('vehicle detail unavailable or reduced')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path)
    parser.add_argument('--peer', type=Path)
    parser.add_argument('--frames', type=int, default=10000)
    parser.add_argument('--speed', type=int, default=0, choices=range(7))
    parser.add_argument('--level', type=int, choices=range(2,11), default=10,
                        help='Host tech cap. The guest keeps an independent full-tech preference.')
    parser.add_argument('--port', type=int, default=29786)
    orders = parser.add_mutually_exclusive_group()
    orders.add_argument('--defend', action='store_true', help='Queue four groups of six GIs per player after tick 2,000')
    orders.add_argument('--handoff', action='store_true', help='Order 24 GIs per player in 75-tick intervals')
    parser.add_argument('--timeout', type=int)
    parser.add_argument('--visible', action='store_true')
    parser.add_argument('--mixer', action='store_true')
    parser.add_argument('--buffer-trace', action='store_true', help='Save logs after play to avoid synchronous disk I/O')
    parser.add_argument('--other-sides', action='store_true', help='Use the complementary six AI factions')
    parser.add_argument('--check', type=Path, help='Repeat the original --frames, --speed, --level, --mixer and --visible flags')
    parser.add_argument('--score', choices=('finish','return'),
                        help='Supplementary --check only for an early match end. Excluded from the full series.')
    args = parser.parse_args()
    if not __debug__ or not 6000 <= args.frames <= 15000:
        parser.error('use assertions and 6000–15000 ticks')
    rate = RATES[args.speed]
    app = (args.app or HERE.parents[2]/'Mental Omega Vibe Edition.app').resolve()
    executable = app/'Contents/MacOS/MentalOmega'
    if args.check:
        report = [] if args.check.is_dir() else args.check.read_text().splitlines()
        root = Path(report[0]) if report else args.check
        version = None
        if report and args.visible:
            [executable] = [s[len('Alpha exe '):].rsplit(' sha256 ',1)[0]
                            for s in report if s.startswith('Alpha exe ')]
            version = matched_release(report)[0] or matched_release(report,True)[0]
        elif not args.app:
            executable = None  # Raw directory only. Inspect the recorded game path.
        return check(root, args.frames, rate, args.visible, args.mixer, args.level,
                     score=args.score,executable=executable,build=version)
    if args.score: parser.error('--score requires --check')
    # Keep pair.py's local profiles, IPX discovery, UI scripts and launcher.
    # Replace just its four-player configuration and map-specific verifier.
    sides = OTHER_SIDES if args.other_sides else SIDES
    pair.config = lambda name: setup(name, sides=sides)
    pair.actions = actions
    if args.defend:
        pair.script = defended_script
    if args.handoff:
        pair.script = handoff_script
    initial = run_clock.start()
    def verify_run(root,frames,*_):
        run_clock.finish(root, initial)
        # Ticks stop on defeat. Check an early result including Continue, and
        # state explicitly that another run is needed for the full duration.
        if all(b'"GUI:MultiplayerScore"' in (root/n/'run.log').read_bytes() for n in PLAYERS):
            check(root,frames,rate,args.visible,args.mixer,args.level,score='return',executable=executable)
            raise SystemExit('Match ended early. Repeat the test to measure the full duration.')
        check(root,frames,rate,args.visible,args.mixer,args.level,executable=executable)
    pair.verify = verify_run
    sys.argv = [str(pair.__file__), '--lan', '--fixed-yards', '--vsync', '--standard-score-exit', '--frames', str(args.frames),
                '--port', str(args.port), '--speed', str(args.speed),
                '--level', str(args.level), '--guest-level', '10',
                '--timeout', str(args.timeout or (230 + args.frames * 2 // rate))]
    if args.app: sys.argv.extend(['--app', str(args.app)])
    if args.peer: sys.argv.extend(['--peer', str(args.peer)])
    if args.visible: sys.argv.extend(['--visible','--vehicle-log'])
    if args.mixer: sys.argv.append('--mixer')
    if args.defend or args.handoff: sys.argv.append('--production-log')
    if args.buffer_trace: sys.argv.append('--buffer-trace')
    pair.run()


if __name__ == '__main__':
    main()
