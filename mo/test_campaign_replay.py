# SPDX-License-Identifier: GPL-3.0-or-later
"""Play Juggernaut or Digital Demon on Easy, including fresh save transfers.

Only player orders, mouse input and observation requests are stored in routes/.
Never import a saved position, accelerate triggers or request a win. The original
mission files and rules come from the chosen installation. The terminal
condition must be a real victory with the expected story events.
"""
import argparse
import gzip
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time

from solo_app import check_campaign, selected_app
from test_demon import verify as verify_assembly, verify_finish
from vibe39.game_session import one_match


HERE = Path(__file__).resolve().parent
CONTROLS = {
    'SJUGGER': '9d74728f6220cfc02639d2ab6d23ca8a7d48e0f475091fef716d95a067d4ff18',
    'ADEMON': 'e90e4065921eef3e83e7970ab90af706afbaad875b739bb1329326ee0a15586b',
}
ORDER = re.compile(r'(?:\+\d+(?:/\d+)? (?:units|players|locals|list|view|money)|'
                   r'\d+ (?:clickplayer|moveplayer|where|deploy|select|centermap))( [A-Za-z0-9]+)*')
BUTTON = re.compile(r'\d+ ((r?click|move) (@(tab=\d|cameo=[A-Za-z0-9]+|=\d+,\d+|NAREFN)|\d+ \d+)|dump|quit)')
ERROR = re.compile(r'force-end:|unrecovered|signal \d|crash:|harness-spawn|mo-sync: state mismatch|'
                   r'EVA_MissionFailed|\[LOSE\]Congress_Destroyed|unmatched id', re.I)


def digest(path):
    with path.open('rb') as file:
        return file_digest(file, 'sha256').hexdigest()


def controls(mission):
    path = HERE/'routes'/(mission.lower()+'.json')
    assert digest(path) == CONTROLS[mission], 'Unexpected player recording'
    stages = json.loads(path.read_bytes())
    assert len(stages) == (3 if mission == 'SJUGGER' else 15)
    start = 0
    for n, stage in enumerate(stages, 1):
        assert set(stage) == {'stop', 'save_at', 'orders', 'script'}
        assert len(stage['orders']) < 2048
        assert all(ORDER.fullmatch(s) for s in stage['orders'])
        assert all(BUTTON.fullmatch(s) for s in stage['script'])
        delta = stage['save_at']
        if n == len(stages):
            assert delta == 0 and stage['stop'] > start
        else:
            assert delta > 0 and stage['stop'] == start+delta+(2 if mission == 'SJUGGER' else 10)
            start += delta
    return stages


def save_name(mission, index):
    return 'RD.SAV' if mission == 'ADEMON' else ('JUGGER.SAV', 'LATE.SAV')[index]


def milestones(events, sequence):
    expected = sequence.split()
    required = set(expected)
    selected = [(k, tick) for k, tick in events if k in required]
    assert [k for k, _ in selected] == expected, 'Repeated or out-of-order story events'
    times = [t for _, t in selected]
    assert times == sorted(set(times)), 'Simultaneous or nonsequential story events'
    return times


def inspect(mission, stage, index, start, trace, events):
    """Measure orders up to the save, excluding ticks played after that checkpoint."""
    assert not ERROR.search(trace), 'Forced outcome, pending defeat or runtime error'
    scenario = mission+'.MAP'
    outcomes = re.findall(r'^soak-end (\S+) (\w+) at frame (\d+)$', trace, re.M)
    assert len(outcomes) == 1 and outcomes[0][0] == scenario, (
        f'Stage {index+1} has no complete, unique outcome for {scenario}', outcomes)
    _, result, tick = outcomes[0]
    if index:
        assert 'scenario: starting' not in trace
        assert re.findall(r'^resume: loaded (\S+)$', trace, re.M) == [save_name(mission, index-1)]
        first = re.search(r'^harness-order \+(\d+) ', trace, re.M)
        assert first and int(first[1]) == start+1, 'Unexpected restart tick'
    else:
        assert 'resume: loaded' not in trace and 'mo-level player 0 cpu 2' in trace
        assert re.findall(r'^scenario: starting (\S+)', trace, re.M) == [scenario]
    if stage['save_at']:
        marker = f"harness-save: frame {stage['save_at']}: saved {save_name(mission, index)}"
        assert trace.count(marker) == 1 and result == 'played' and int(tick) == stage['stop'], outcomes
        segment = trace.split(marker)[0]
        end = start+stage['save_at']
    else:
        assert result == 'won', outcomes
        end = int(tick)
        assert start < end <= stage['stop']
        segment = trace
    observed = re.findall(r'^harness-order (\d+) (.*): (-?\d+)$', segment, re.M)
    planned = [s for s in stage['orders'] if not s.startswith('+') and int(s.split()[0])+start <= end]
    issued = [f'{t} {action}' for t, action, _ in observed if int(t)+start <= end]
    if issued != planned:
        first_difference = next((i for i, (a, b) in enumerate(zip(issued, planned)) if a != b),
                                min(len(issued), len(planned)))
        raise ValueError(f'Order {first_difference+1} differs in stage {index+1} '
                         f'({len(issued)} issued, {len(planned)} planned)')
    fired = [(k, int(t)) for t, k in re.findall(r'^soak-trigger (\d+) gone (\d+) ', segment, re.M)]
    assert all(start <= tick <= end for _, tick in fired)
    events.extend(fired)
    if mission == 'SJUGGER':
        if not index:
            assert 'harness-order 2670 deploy SMCV: 1' in segment
            assert 'CAACAD -> SHOCK rank 1.000' in segment
            for kind in ('NACNST', 'NAREFN', 'NAPOWR', 'NAHAND', 'NAWEAP', 'NAPRIS'):
                assert re.search(r'^harness-list h3p '+kind+r' r6 s[1-9]\d* @1\d\d,\d+ ', segment, re.M), kind
        if result == 'won':
            sequence = '01000004 01000117 01000130 01000529 01000650 01001278 01001341 01001604 01001606 01001610'
            times = milestones(events, sequence)
            assert (times[3]-times[2], times[7]-times[6], times[9]-times[8]) == (17850, 22500, 150)
            hp = re.findall(r'^harness-list h5 CASING r6 s(\d+) @141,82 ', segment, re.M)
            assert hp and min(map(int, hp)) > 0, 'Congress lost'
    else:
        if not index:
            verify_assembly(trace, 'C', stage['stop'])
        gone = dict(fired)
        assert '01000130' not in gone, 'Defeat pending'
        for death, escape, flag in [('01000217', '01000608', 20), ('01000215', '01000582', 18)]:
            if death in gone:
                assert escape in gone or re.search(rf'^harness-locals .* {flag}:1\b', segment, re.M)
        if result == 'won':
            assert verify_finish(segment) == end
            sequence = '01000140 01000082 01000066 01000310 01000342 01000450 01000442 01000561 01000610'
            times = milestones(events, sequence)
            completed = dict(events)
            for key in ('01000128', '01000536', '01000470', '01000217', '01000582'):
                assert completed[key] < times[-1]
    return end, len(issued)


def record(args, env, target):
    """Keep one stage in memory until its compressed log is safely written."""
    try:
        raw = subprocess.run(args, cwd='/', env=env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, check=True, timeout=3660).stdout
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        if error.stdout:
            with gzip.open(target, 'xb', compresslevel=3) as output:
                output.write(error.stdout)
        raise
    with gzip.open(target, 'xb', compresslevel=3) as output:
        output.write(raw)
    return raw


def launch(app, mission, index, stage, folder, checkpoint, target):
    game = app/'Contents/Resources/Game'
    profile = folder/'w'
    profile.mkdir()
    args = ['/usr/bin/nice', '-n', '12', str(app/'Contents/MacOS/MentalOmega'),
            '--data-dir', str(game), '--write-dir='+str(profile),
            '--input-script='+str(folder/'play.script'), '--run-to=soak-end',
            '--run-seconds=3600', '--game-args=-noaudio -CD.']
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(folder), TMPDIR=str(folder),
               RA2_NATIVE_SETTINGS=str(folder/'settings'), RA2_NATIVE_NO_RELAUNCH='1',
               RA2_NATIVE_TEST_LAN_LOOPBACK='1', RA2_NATIVE_IPX_PORT='49628',
               SDL_VIDEO_DRIVER='dummy', SDL_AUDIO_DRIVER='dummy',
               RA2_NATIVE_SOAK='250', RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_SOAK_END=str(stage['stop']),
               RA2_NATIVE_MOVIE_SKIP='1', RA2_NATIVE_UNCAPPED='1', RA2_NATIVE_IGNORE_FOCUS='1',
               RA2_NATIVE_CRASH_TRACE='1', MO_TEST_RENDER_BATCH='1', MO_ACTION_LOG='1',
               RA2_NATIVE_ORDERS='; '.join(stage['orders']))
    if mission == 'SJUGGER':
        # Recorded on the classic controls, with single-unit queue clicks and a 1x camera.
        env.update(RA2_NATIVE_ENHANCEMENTS='vsync=off,scaling=sharp,uisize=1,mapzoom=1,'
                   'menufill=off,queuefive=off,controls=classic',
                   RA2_NATIVE_SOAK='250' if index == 2 else '500',
                   MO_REPAIR_LOG='1', MO_ACADEMY_LOG='1', MO_SPREAD_LOG='1', MO_ERA_LOG='1')
        if not index:
            env['MO_EVENT_LOG'] = '1'
        if index < 2:
            env['MO_FOUNDATION_LOG'] = '1'
    else:
        env.update(MO_CREW_LOG='1', MO_EVA_LOG='1', MO_SAVE_LOG='1')
    incoming = None
    if not index:
        assert checkpoint is None
        env.update(MO_MISSION_ID=mission, RA2_NATIVE_SOAK_SEED='1', MO_DIFFICULTY='0')
    else:
        name = save_name(mission, index-1)
        assert checkpoint
        with (profile/name).open('xb') as output:
            output.write(checkpoint)
        incoming = digest(profile/name)
        assert incoming == sha256(checkpoint).hexdigest()
        args.append('--load-save='+name)
        env['MO_SAVE_LOG'] = '1'
    if stage['save_at']:
        env['RA2_NATIVE_SAVE_AT'] = f"{stage['save_at']},{save_name(mission, index)}"
    (folder/'play.script').write_text('\n'.join(stage['script'])+'\n')
    raw = record(args, env, target)
    outgoing = None
    if stage['save_at']:
        outgoing = (profile/save_name(mission, index)).read_bytes()
        assert len(outgoing) > 65536 and outgoing != checkpoint
    return incoming, outgoing, raw


def play(app, mission, stages, report, binary):
    events = []
    start = 0
    checkpoint = None
    results = []
    for index, stage in enumerate(stages):
        n = index+1
        assert digest(app/'Contents/MacOS/MentalOmega') == binary
        began = time.monotonic()
        print(f'Stage {n} of {len(stages)} from tick {start}', flush=True)
        with tempfile.TemporaryDirectory(dir=report) as tmp:
            folder = Path(tmp)
            incoming, checkpoint, raw = launch(app, mission, index, stage, folder, checkpoint,
                                               report/f'{n:02d}.log.gz')
            assert digest(app/'Contents/MacOS/MentalOmega') == binary
            trace = raw.decode(errors='replace')
            end, count = inspect(mission, stage, index, start, trace, events)
            if results:
                assert incoming and incoming == results[-1]['saved']
            results.append(dict(start=start, end=end, orders=count, input=incoming,
                                saved=sha256(checkpoint).hexdigest() if checkpoint else None,
                                log=sha256(raw).hexdigest(), seconds=round(time.monotonic()-began, 2)))
            print('PASS', n, 'through tick', end, 'orders checked', count,
                  'time', results[-1]['seconds'], 'seconds', flush=True)
            start = end
            pending = report/'result.tmp'
            pending.write_text(json.dumps(
                dict(mission=mission, binary=binary, controls=CONTROLS[mission], stages=results),
                indent=2)+'\n')
            pending.replace(report/'result.json')


def verify(report, mission, stages, binary):
    result = json.loads((report/'result.json').read_bytes())
    assert result['mission'] == mission and result['binary'] == binary
    assert result['controls'] == CONTROLS[mission] and len(result['stages']) == len(stages)
    events = []
    start, total, saved = 0, 0, None
    for index, stage in enumerate(stages):
        row = result['stages'][index]
        with gzip.open(report/f'{index+1:02d}.log.gz', 'rb') as file:
            raw = file.read()
        assert sha256(raw).hexdigest() == row['log']
        assert row['input'] == saved and row['start'] == start
        start, count = inspect(mission, stage, index, start, raw.decode(errors='replace'), events)
        assert row['end'] == start and row['orders'] == count
        total += count
        saved = row['saved']
        assert bool(saved) == bool(stage['save_at'])
    print(f'PASS {mission} won on Easy at tick {start}, {total} scheduled orders checked, '
          f'{len(stages)-1} fresh save transfers')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mission', choices=CONTROLS)
    parser.add_argument('--app', type=Path, default=selected_app())
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--inputs-only', action='store_true', help='Check recorded commands without an app')
    action.add_argument('--verify', type=Path, help='Recheck a completed report without playing')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Use Python with assertions enabled')
    stages = controls(args.mission)
    print('PASS', len(stages), 'stages of recorded controls for', args.mission)
    if args.inputs_only:
        return
    app = args.app.expanduser().resolve(strict=True)
    exe = app/'Contents/MacOS/MentalOmega'
    check_campaign(app/'Contents/Resources/Game', args.mission)
    binary = digest(exe)
    print('Executable SHA-256', binary, flush=True)
    report = args.verify
    if not report:
        with one_match():
            subprocess.run(['/usr/bin/codesign', '--verify', '--strict', '--deep', app], check=True)
            report = Path(tempfile.mkdtemp(dir=HERE, prefix='campaign-run-'))
            print('Report', report, flush=True)
            play(app, args.mission, stages, report, binary)
            check_campaign(app/'Contents/Resources/Game', args.mission)
    verify(report, args.mission, stages, binary)


if __name__ == '__main__':
    main()
