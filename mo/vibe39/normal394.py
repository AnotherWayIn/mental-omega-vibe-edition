# SPDX-License-Identifier: GPL-3.0-or-later
"""Normal-speed 39.4 through 39.7 with the unchanged SROAD workload."""
from bisect import bisect_right
from hashlib import sha256
import json
from pathlib import Path
import plistlib
import re

import battle
import display
import windowed as win
from windowed import check
from diagnostics.artwork import WORLD_RELEASES, check_art
from game_session import one_match
import run_clock

HERE = Path(__file__).resolve().parent
# Trust the independently sealed trial, never the version string by itself.
# Add a new receipt only after both signed trial executables are checked.
TRIALS = {
    'dev184': 'c0d716aaf66e18a06cb9639344cd15aa282317eeb8bf70451b7808b7ffacdf0a',
    'dev185': 'e199d3926fc71174fd82d171a2b793389a29c83df08d9a9ecacbb3bdc9b2cff8',
}
CARD_TRIAL = '29f6dd4aaf3c913aa4a90a40907e7ac1c629a9e9e752e909d78a86966986ccd6'
# Newest first. Each code-only update links the current executable to its predecessor.
HOST_TRIALS = (
    ('39.7', '39.6', 'patch/review397/candidate', '388c9925d82e3fe71a42b8ff2c7b8de2e6f72e1c756d580a4dc57d79562bc83c'),
    ('39.6', '39.5', 'branding/candidate', 'b91a3eebb158fd1f91053b1238e2a21ddd7c0b66eb22b96f206b1b07769a8208'),
)
APPROVED_SHEET = 'f9e8edb4923a91b484e559139fca30ab18f1bd8371f9c7cdca24451616a43af0'
ROLES = {'local.mo.arm64': 'private', 'local.mo.native.public': 'public'}


def authenticate(app):
    contents = app.resolve(strict=True)/'Contents'
    info = plistlib.loads((contents/'Info.plist').read_bytes())
    role = ROLES.get(info.get('CFBundleIdentifier'))
    version = info['CFBundleVersion']
    check(role and version in WORLD_RELEASES and info['CFBundleExecutable']=='MentalOmega'
          and not info.get('LSEnvironment'), 'Unexpected app identity or launch overrides')
    exe = contents/'MacOS/MentalOmega'
    digest = sha256(exe.read_bytes()).hexdigest()
    source = digest
    revision = version
    for trial, previous, folder, expected in HOST_TRIALS:
        if revision != trial:
            continue
        path = HERE/folder/'trial.json'
        check(path.resolve(strict=True)==path, f'Missing {trial} trial')
        data = path.read_bytes()
        check(sha256(data).hexdigest()==expected, f'Changed {trial} trial receipt')
        modern = json.loads(data)
        check(modern['revision']==trial and modern['hashes'][role]==source, f'Unexpected {trial} renderer')
        source = modern['sources'][role]
        revision = previous
    check(revision in ('39.4','39.5'), 'Missing signed trial chain')
    if revision == '39.5':
        path = HERE/'patch/trial395-dev185/trial.json'
        check(path.resolve(strict=True)==path, 'Missing 39.5 trial')
        data = path.read_bytes()
        check(sha256(data).hexdigest()==CARD_TRIAL, 'Changed 39.5 trial receipt')
        cards = json.loads(data)
        sheet = contents/'Resources/Interface/Architecture.png'
        check(cards['revision']=='39.5' and cards['stage']=='dev185' and
              cards['hashes'][role]==source and
              sha256(sheet.read_bytes()).hexdigest()==cards['architecture']==APPROVED_SHEET,
              'Unexpected 39.5 executable or building cards')
        source = cards['sources'][role]
    for stage, trusted in TRIALS.items():
        if revision == '39.5' and stage!='dev185':
            continue
        path = HERE/'patch'/('trial394-'+stage)/'trial.json'
        if not path.is_file() or path.is_symlink():
            continue
        data = path.read_bytes()
        check(sha256(data).hexdigest()==trusted, 'Changed signed trial receipt')
        proof = json.loads(data)
        if proof['stage']==stage and proof['revision']=='39.4' and proof['hashes'][role]==source:
            check(set(proof['art'])=={'structures.png','structures-damage.png','fixed-heads.png','spindles.png'},
                  'Incomplete artwork manifest')
            for filename, expected in proof['art'].items():
                sheet = contents/'Resources/HDArt'/filename
                check(sha256(sheet.read_bytes()).hexdigest()==expected, 'Different artwork: '+filename)
            return exe, digest, stage, version
    raise ValueError('Unrecognised signed trial executable')


def cadence(text):
    """Compare physical Metal timestamps and actual game ticks independently."""
    records = display.parse(text.splitlines())
    def at(n):
        return next(i for i, r in enumerate(records) if r.frame==n and r.kind=='present')
    rows = records[at(530):at(1040)+1]
    check([r.frame for r in rows if r.kind=='present']==list(range(530,1041)),
          'Missing or repeated primary display tick')
    check(all(r.status=='shown' for r in rows), 'Skipped or unpaired Metal presentation')
    check(all(b.submit.serial==a.submit.serial+1 for a,b in zip(rows,rows[1:])),
          'Nonconsecutive Metal submissions')
    times = [r.submit.shown for r in rows]
    check(all(b>a for a,b in zip(times,times[1:])), 'Nonmonotonic Metal timestamps')
    fps = (len(times)-1)*1e9/(times[-1]-times[0])
    low = min(bisect_right(times,t+10**9)-i-1 for i,t in enumerate(times) if t+10**9<=times[-1])
    steps = [(int(n),int(t)) for n,t in re.findall(r'^mo-step (\d+) start (\d+)$', text, re.M)
             if 530<=int(n)<=1040]
    check([n for n,_ in steps]==list(range(530,1041)) and
          all(b[1]>a[1] for a,b in zip(steps,steps[1:])), 'Missing or out-of-order simulation ticks')
    sim = 510e9/(steps[-1][1]-steps[0][1])
    print(f'Normal speed 530–1040: {len(steps)} primary, {len(rows)-len(steps)} intermediate, '
          f'{fps:.3f} displayed FPS, lowest second {low}, {sim:.3f} simulation ticks/s')
    check(54<=fps<=66 and low>=54 and 27<=sim<=33, 'Outside normal speed or display tolerance')
    return dict(fps=fps, lowest_second=low, simulation_hz=sim, shown=len(rows))


def verify(folder, app, seal, reference):
    check(folder.parent==win.HERE and reference==win.baseline('sustained'), 'Unexpected normal fixture')
    cfg = win.read(folder/'config.json')
    env = cfg['environment']
    exe, digest, stage, version = seal
    check(cfg['case']=='battle' and cfg['build']==version and cfg['sha256']==digest
          and cfg['argv'][0]==str(exe) and cfg['argv'][1:3]==['--data-dir',str(exe.parents[1]/'Resources/Game')]
          and '--write-dir='+str(folder) in cfg['argv'], 'Different app or test profile')
    check(not set(env).intersection((*win.TIMING_OVERRIDES,'RA2_NATIVE_ENHANCEMENTS',
          'RA2_NATIVE_WINDOW_DUMP','SDL_VIDEO_DRIVER')) and
          set(env).intersection(win.OVERRIDES)=={'MO_VEHICLE_TIMING'}, 'Unexpected overrides')
    expected = dict(HOME=str(folder), RA2_NATIVE_SETTINGS=str(folder/'settings'), MO_MISSION_ID='SROAD',
                    MO_DIFFICULTY='0', RA2_NATIVE_SOAK_SEED='1', MO_GRAPHICS='modern', MO_DISPLAY_MODE='auto',
                    MO_METAL_TIMING='1', MO_PRESENT_TIMING='1', MO_VEHICLE_TIMING='1', MO_PHASE_TIME='1')
    check(all(env.get(k)==v for k,v in expected.items()), 'Different Modern setup')
    check(run_clock.read(folder) and run_clock.uninterrupted(folder), 'Interrupted timing')
    text = (folder/'run.log').read_text(errors='replace')
    check(f'ra2_port: {exe.parents[1]}/Resources/Game/gamemd.exe ' in text and
          'enhancements: vsync off' in text and 'mo-display: 1440x900 points, play 1398x900, sidebar 720 rows, modern' in text
          and 'mo-graphics: split field and buildings' in text and
          'mo-graphics: full shading, 8 halo samples, 3 shadow samples' in text, 'Unexpected app, display or shading')
    check(not re.search(r'host: window dump|host: fullscreen|unrecovered|mismatched [1-9]|crash:|signal \d+|'
                        r'unknown key|cannot read line|mo-graphics: single pass after|mo-pace: battlefield |'
                        r'mo-pace: restoring native|enhancements: (accepted )?vsync on', text), 'Runtime error or fallback')
    check_art(text)
    check(re.findall(r'^soak-end (.*)$',text,re.M)==['SROAD.MAP lost at frame 1041'], 'Incorrect defeat')
    result = battle.combat(text)
    # The speed-2 defeat is five ticks earlier than the speed-0 demonstration.
    # Preserve every original comparison against the speed-2 build 18 run.
    old = win.read(reference/'config.json')
    prior = win.read(reference/'summary.json')
    check(prior['build']=='18' and prior['case']=='battle' and prior['normal'] and
          prior['sha256']==old['sha256']==win.SHA18, 'Wrong normal-speed build 18 reference')
    check(old['script']==cfg['script']==battle.SCRIPT==(folder/'mission.script').read_text()
          ==(reference/'mission.script').read_text() and
          old['environment']['RA2_NATIVE_ORDERS']==env['RA2_NATIVE_ORDERS']==battle.ORDERS,
          'Different input script or orders')
    original = (reference/'run.log').read_text(errors='replace')
    ticks = re.findall(r'^soak-digest (\d+) (\w+)',text,re.M)
    views = re.findall(r'^harness-view (-?\d+),(-?\d+) locked ([01]) zoom 1\.000 frame (\d+)$',text,re.M)
    check([int(n) for n,_ in ticks]==list(range(1,1042)) and ticks[-1][1]=='f5db34ae' and
          ticks==re.findall(r'^soak-digest (\d+) (\w+)',original,re.M), 'Build 18 simulation differs')
    check([int(row[-1]) for row in views]==list(range(520,1042)) and
          all((x,y,lock)==(('-60','3120','0') if int(f)<803 else ('210','3045','1'))
              for x,y,lock,f in views if int(f)>=532) and
          re.findall(r'^harness-view .*$',text,re.M)==re.findall(r'^harness-view .*$',original,re.M),
          'Build 18 camera differs')
    identity = [battle.ORDERS,battle.SCRIPT,ticks,views,result['checkpoints']]
    fingerprint = sha256(json.dumps(identity).encode()).hexdigest()
    check(fingerprint==prior['fingerprint'], 'Simulation, camera, orders or damage history changed')
    result.update(battle.timing(text, True, True))
    result.update(display=cadence(text), stage=stage, build=version, sha256=digest, case='battle',
                  normal=True, dummy=False, paced=True, fingerprint=fingerprint,
                  reference=reference.name, reference_sha256=prior['sha256'], matched_digests=len(ticks),
                  matched_views=len(views), digest_count=len(ticks), final_digest=ticks[-1][1], views=len(views))
    old_frames = [tuple(map(int,r)) for r in win.PRESENT.findall(original)]
    old_between = [(int(f),int(t)) for f,t in re.findall(r'^mo-between (\d+) (\d+)$',original,re.M)]
    result['reference_spawn_ticks'] = win.spawn_intervals(old_frames, old_between, title='Build 18 spawn')
    for phase in battle.PHASES:
        print('Build 18 comparison',phase,' '.join(
              f"{k} {100*(result['present'][phase][k]/prior['present'][phase][k]-1):+.1f}%"
              for k in ('fps','p95','worst')))
    (folder/'summary.json').write_text(json.dumps(result,indent=2))
    print('PASS',version,'normal',stage,'all 1041 digests, 522 views, damage, Modern art and Metal timing')


def run(args, profile):
    if args.verify:
        folder = args.verify.resolve(strict=True)
        app = Path(win.read(folder/'config.json')['argv'][0]).parents[2]
        print(folder)
        seal = authenticate(app)
    else:
        app = args.app
        seal = authenticate(app)
        with one_match():
            initial = run_clock.start()
            folder = win.launch(profile,battle=battle)
            run_clock.finish(folder,initial)
        check(authenticate(app)==seal, 'Trial changed during measurement')
    verify(folder,app,seal,args.compare.resolve(strict=True))
