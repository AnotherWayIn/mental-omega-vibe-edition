# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit signed dev185 LAN traces in adjacent/matrix185, without starting a game.

From NativeRetail use ../.native-tools/bin/python3 -B mo/vibe39/diagnostics/automatic_lan.py
Optionally append scroll, paired or hide to check one complete report.
The default and --strict require positive callbacks through frame count minus five.
Use hide --appkit-edges to audit and report bounded AppKit transition zeros.
This permits up to three adjacent zero-time callbacks per transition, with
at most three submits through each response and 74.1 ms through its next
simulation start. The first actual display must still occur within 250 ms
of the first fresh draw. All visible runs retain the 54–66 FPS requirement.
"""
import argparse
from configparser import ConfigParser
from contextlib import redirect_stdout
from hashlib import file_digest, sha256
from io import StringIO
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace

sys.dont_write_bytecode = True
import fresh_pair as fresh
import check_return
from fresh_pair import require, one, pair, verify_pair

STAGE = 'patch/trial394-dev185'
MATRIX = fresh.VIBE/'adjacent/matrix185'
CASES = {'scroll': (60, 2860, 2), 'paired': (20, 2440, 4), 'hide': (60, 2440, 2)}
# Signed executable hashes recorded in trial394-dev185/trial.json.
HASH = {'Alpha': 'fdf301a8cce06c312bf6298d38031387c48ac8bcc4472d3629f0aed20593e4ea',
        'Bravo': '4f4b677ca892206d82ba9ef5860f341318714049085b9ad5e4fc2f36eeddf7ec'}
# The visible 2440-tick host script with exactly one extra 1790 mapcheck.
HIDE_INPUT = '6f1be1b928e292f792f93c7b62781fd98104a4f255a2544698a233185b77db6d'


def transitions(text, name, hidden):
    """A covered window skips submits. It deliberately keeps the interval."""
    require(fresh.sync_line(text, name) == 'off', name+' must begin with default sync off')
    markers = re.findall(r'^mo-network: (automatic window sync.*|match activity.*|display .*)$', text, re.M)
    expected = ['match activity began']
    if name == 'Alpha':
        expected.append('automatic window sync on')
    if hidden:
        states = pair.check_hidden(text)
        expected.extend(f'display {state} frame {tick}' for state, tick in states)
    require(markers == expected, f'{name} unexpected clock or visibility changes {markers}')
    if name == 'Bravo':
        require('mo-metal-submit ' not in text, 'Bravo has active Metal')
        return
    require(text.index('mo-network: automatic window sync on') < text.index('\nmo-present 1 '),
            'automatic interval did not engage before first gameplay present')
    if not hidden:
        return
    covered, visible = (n for _, n in states)
    start = text.index(f'mo-network: display covered frame {covered}\n')
    stop = text.index(f'mo-network: display visible frame {visible}\n')
    gap = text[start:stop]
    require('host: focus lost: network simulation continues' in gap and
            not re.search(r'^(?:mo-present|mo-metal-submit|mo-between) ', gap, re.M),
            'no focus loss or rendering continued while hidden')
    # A shown callback for a previously submitted frame can arrive during Hide.
    resumed = int(one(r'^mo-network: resumed battlefield frame (\d+)$', text, 'resume'))
    require(resumed <= visible <= resumed+1 and f'mo-network: resumed battlefield frame {resumed}\n' in gap and
            re.search(rf'^mo-step {resumed} drawn \d+$', gap, re.M), 'missing fresh foreground on return')
    return covered, visible


def helper(report, covered, visible):
    records = re.findall(r'^(?:Request |Visibility preflight |Confirmed ).*$', report, re.M)
    pid = one(r'^Confirmed hide for Alpha PID ([1-9]\d*)$', report, 'hide PID')
    require(len(records) == 6 and int(pid) > 1, 'extra or missing Hide actions')
    for i, (op, first, state) in enumerate((('hide', 1400, covered), ('unhide', 1695, visible))):
        request, preflight, confirmed = records[3*i:3*i+3]
        m = re.fullmatch(rf'Request {op} after CRC (\d+)', request)
        require(m and first <= int(m[1]) <= state and
                preflight.startswith(f'Visibility preflight {op} active {1-i} hidden {i} activation policy ') and
                confirmed == f'Confirmed {op} for Alpha PID {pid}', 'incorrect native '+op)
    require(one(r'^PASS native Hide and Unhide (.+)$', report, 'hide summary') ==
            repr([('covered', covered), ('visible', visible)]) and 'PASS hidden match resumed' not in report,
            'hidden interval differs from report')


# These are audit limits on observed callbacks, independent of SDL's GPU fence
# setting. Allow at most three adjacent pictures and one sampling interval
# to locate the next simulation start after a callback that carries no time.
EDGE = 3
BUDGET = fresh.SECOND // 54


def appkit_edges(profile, text, report, left, right, covered, visible, frames):
    """Prove zero-time callbacks belong to outstanding Hide or first Unhide presents."""
    timing = list(re.finditer(r'^mo-metal-submit (\d+) (\d+) (\d+)$', text, re.M))
    submissions = {int(m[1]): m for m in timing}
    ids = list(submissions)
    require(ids and len(ids) == len(timing) and ids == profile.submits == list(range(1, len(ids)+1)),
            'missing, duplicate or unordered Metal submit')
    returns = [s for n, s in profile.returns]
    require(returns and returns[0] and returns == ids[returns[0]-1:] and returns[0] <= 2,
            'missing or reordered SDL return')
    require(not profile.errors and not (profile.callbacks.keys() - submissions.keys()) and
            all(len(v) == 1 and v[0] >= 0 for v in profile.callbacks.values()),
            'orphan, repeated, malformed or negative Metal callback')

    # Explicitly account for launch and shutdown, outside the common 1..frames-5 window.
    pending = [k for k in ids if k not in profile.callbacks]
    ticks = {k:n for n, k in profile.returns}
    require(len(pending) <= EDGE and pending == ids[len(ids)-len(pending):] and
            all(frames-5 < ticks[k] < frames for k in pending),
            f'missing callback before final drain {pending[:8]}')
    zero = {k for k, v in profile.callbacks.items() if v == [0]}
    launch = [k for k in zero if ticks.get(k, 0) == 0]
    missed = [(n, k) for n, k in profile.returns if n and k in zero]
    print(f'Metal submits {ids[0]}–{ids[-1]} consecutive. Launch zero times {len(launch)} '
          f'(before SDL returns {sorted(zero - ticks.keys())}). Final drain pending {pending}')
    print('Gameplay zero times (tick, serial)', missed)
    require(all(0 <= n < frames for n, _ in profile.returns) and
            all(n <= m for (n,_),(m,_) in zip(profile.returns, profile.returns[1:])) and
            {n for n, _ in profile.returns if n} == set(range(1,frames)) -
            set(range(left[-1][0]+1,visible)), 'missing or disordered gameplay tick')
    before = [row for row in left if row[1] in zero]
    after = [row for row in right if row[1] in zero]
    require(missed == before + after and len(before) <= EDGE and len(after) <= EDGE and
            before == left[len(left)-len(before):] and after == right[:len(after)],
            'zero outside contiguous transition edges or too many edge pictures')
    first = right[len(after)]
    require(first[0] - visible <= EDGE and (not before or covered - before[0][0] <= EDGE),
            'edge spans too many gameplay ticks')
    # A confirmed AppKit transition, a continuously active swap interval and
    # no hidden submissions have already been checked in helper/transitions.
    hide = int(one(r'^Request hide after CRC (\d+)$', report, 'Hide request'))
    requested = text.index(f'\ncrc {hide} ')
    cover = text.index(f'mo-network: display covered frame {covered}\n')
    restore = text.index(f'mo-network: display visible frame {visible}\n')
    require(requested < cover < restore < submissions[first[1]].start(), 'unexpected Hide chronology')
    steps = dict(profile.steps)
    recovered = submissions[first[1]]
    require(0 <= int(recovered[2])-steps[visible] <= (EDGE+1)*BUDGET,
            'first displayable submission delayed after Unhide')
    for n, k in missed:
        submit = submissions[k]
        at = text.index(f'\nmo-metal-shown {k} 0\n')
        if n <= covered:
            require(requested < submit.start() < cover < at < restore and n >= hide
                    and 0 <= steps[covered]-int(submit[2]) <= EDGE*BUDGET,
                    f'zero {k} was not queued across Hide')
        else:
            shown = text.index(f'\nmo-metal-shown {first[1]} ')
            require(restore < submit.start() < recovered.start() and submit.start() < at < shown and
                    0 <= int(recovered[2])-int(submit[2]) <= EDGE*BUDGET,
                    f'zero {k} was not in the immediate restore sequence')
        following = re.search(r'^mo-step (\d+) start (\d+)$', text[at:], re.M)
        depth = text.count('\nmo-metal-submit ', submit.start()-1, at)
        age = int(following[2])-int(submit[2]) if following else -1
        require(1 <= depth <= EDGE and 0 <= age <= (EDGE+1)*BUDGET,
                f'edge callback {k} exceeded queue or duration bound')
        print(f'  tick {n}, serial {k}, zero time, {depth} submissions including this one '
              f'before response, age at next step {age/1e6:.2f} ms')
    # Coverage remains strict right up to the validated boundaries. A zero
    # does not count towards FPS. The corresponding gap is reported above.
    visible_runs = (left[:len(left)-len(before)], right[len(after):])
    failures = []
    for run in visible_runs:
        times = [(n, profile.callbacks[k][0]) for n, k in run]
        fresh.pace(f'Alpha displayed {run[0][0]}–{run[-1][0]}', times, 60, failures)
    require(not failures, '\n'.join(failures))
    print(f'Alpha {len(left)+len(right)-len(missed)} positive display timestamps of '
          f'{len(left)+len(right)} audited gameplay returns, {len(missed)} at zero')
    return visible_runs


def hidden_display(profile, covered, visible, frames, *, appkit=None):
    """Validate every visible tick on either side of the actual Hide gap."""
    rows = [(n, k) for n, k in profile.returns if 1 <= n <= frames-5]
    require(not any(covered < n < visible for n, _ in rows), 'SDL presented during Hide')
    left = [p for p in rows if p[0] <= covered]
    right = [p for p in rows if p[0] >= visible]
    require(left and right and rows == left + right and left[-1][0] >= covered-1 and
            right[0][0] == visible, 'stalled before Hide or missing first visible frame')
    a, b = left[-1][1], right[0][1]
    require(a and b == a+1, 'missing serial across Hide')
    if appkit:
        left, right = appkit_edges(profile, *appkit, left, right, covered, visible, frames)
    else:
        print('Strict gameplay zero times (tick, serial)',
              [(n, k) for n, k in rows if profile.callbacks.get(k) == [0]])
    verify_pair.coverage(profile, 1, left[-1][0], 60)
    verify_pair.coverage(profile, right[0][0], frames-5, 60)
    require(profile.callbacks[right[0][1]][0] > profile.callbacks[left[-1][1]][0],
            'lost Metal serial or reordered callback across Hide')
    verify_pair.check_visible_segments(profile, frames, 60)


def hidden_host(folder, text, exe, env):
    """Hide uses real focus events and an extra map check. Reject any additional overrides."""
    expected = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(folder), TMPDIR=str(folder),
                    RA2_NATIVE_SETTINGS=str(folder/'settings'), RA2_NATIVE_IPX_PORT=env['RA2_NATIVE_IPX_PORT'],
                    RA2_NATIVE_ORDERS=pair.actions(True), SDL_AUDIO_DRIVER='dummy', MO_GRAPHICS='modern',
                    RA2_NATIVE_WINDOW_SIZE='1152x720', RA2_NATIVE_USABLE_POINTS='1440x900', MO_DISPLAY_MODE='auto')
    for prefix, keys in [('MO_', 'PHASE_TIME PRESENT_TIMING LAN_TIMING DUMP_MAPS ERA_LOG WINDOW_STATS METAL_TIMING'),
                         ('RA2_NATIVE_', 'MOVIE_SKIP DIALOG_LOG MSG_LOG LIST_LOG CRC_LOG SCRIPT_AS_USER '
                          'TEST_LAN_LOOPBACK FOCUS_PAUSE NET_LOG NO_RELAUNCH AUDIO_LOG')]:
        expected.update({prefix+key:'1' for key in keys.split()})
    require(env == expected and sha256((folder/'input.script').read_bytes()).hexdigest() == HIDE_INPUT,
            'wrong hidden host environment or command sequence')
    require(fresh.PORT.findall(text) == [str(exe.parent.parent)] and
            one(r'^run-to: writes go to (.+)$', text, 'writes') == str(folder/'w') and
            one(r'^input-script: \d+ events from (.+)$', text, 'inputs') == str(folder/'launch.fifo'),
            'mismatched hidden profile')
    ini = ConfigParser(interpolation=None)
    ini.read_string((folder/'w/RA2MD.INI').read_text(encoding='latin-1'))
    require([ini.getint('LAN', k) for k in ('GameMode','GameSpeed','ScenIndex','TechLevel')] == [1,0,2,3]
            and one(r'^scenario: starting (.+)$', text, 'scenario') == 'lostalley.yrm'
            and one(r'^mo-era: match (.+)$', text, 'level') == '3 mission 0'
            and re.findall(r'^mo-era: house (\d+) human (\d+) cap (\d+)', text, re.M) ==
            [(str(i), str(int(i < 2)), '3') for i in range(4)], 'wrong hidden match')
    require(one(r'^mo-lan: frame 0 (.+)$', text, 'speed') == 'speed 0 target 60 ticks/s' and
            set(re.findall(r'^mo-(?:lan: frame|network: tick) \d+ .*?target (\d+)', text, re.M)) == {'60'}
            and re.findall(r'^harness-order (\d+) go -?\d+ -?\d+: [1-9]\d*$', text, re.M) ==
            ['380','760','1480','1690','1790','1960'] and
            len(re.findall(r'^audio: mixed \d+ frames, [1-9]\d* of \d+ buffers playing, peak [1-9]\d*', text, re.M)) > 1
            and 'host: quitting' in text and not re.search(r'crash:|mo-sync: state mismatch|unrecovered|signal \d+', text),
            'incomplete hidden host match')
    # transitions() already validated exactly one expected covered marker.
    # Check all original window and lighting records without treating Hide as accidental.
    fresh.graphics(re.sub(r'^mo-network: display covered frame \d+\n', '', text, flags=re.M))
    return int(env['RA2_NATIVE_IPX_PORT']), one(r'^mo-network: host start send (\d+) ahead (\d+)$', text, 'role')


def audit(case, *, edges=False):
    require(__debug__, 'Assertions must be enabled')
    path = MATRIX/f'default-{case}.log'
    records = {path:fresh.fingerprint(path)}
    report = path.read_text()
    root = Path(report.splitlines()[0])
    require(root.parent == fresh.VIBE/'repro' and re.fullmatch(r'run-[a-z0-9_]{8}', root.name)
            and 'Traceback' not in report and report.count('Test application activation accepted') == 1,
            'expected one complete local pair report')
    rate, frames, scenario = CASES[case]
    args = SimpleNamespace(report=path, stage=STAGE, rate=rate, frames=frames, map=scenario,
                           mixer=True, sweep=case=='scroll')
    print('Checking', case, root.name)
    failures, checksums, starts = [], [], []
    for name in fresh.PEERS:
        folder = root/name
        exe, digest, _ = fresh.executable(report, name, STAGE)
        require(digest == HASH[name], 'unexpected signed executable '+name)
        log = folder/'run.log'
        for p in (exe, log, folder/'env.json', folder/'input.script', folder/'w/RA2MD.INI'):
            records[p] = fresh.fingerprint(p)
        require(one(rf'^{name} trace bytes saved after play (\d+)$', report, name+' length')
                == str(records[log][2]), 'incomplete trace '+name)
        env = json.loads((folder/'env.json').read_text(), object_pairs_hook=fresh.unique_env)
        require(not (folder/'settings').exists() and not (folder/'settings').is_symlink() and
                'RA2_NATIVE_UNCAPPED' not in env and 'MO_WINDOW_PACE' not in env, 'profile or pacing override')
        text = log.read_text(errors='replace')
        bounds = transitions(text, name, case == 'hide' and name == 'Alpha')
        if case != 'hide':
            continue
        with exe.open('rb') as stream:
            require(file_digest(stream, 'sha256').hexdigest() == digest, 'executable changed '+name)
        profile = verify_pair.Profile(log)
        fresh.simulation(name, profile, text, args, failures)
        checksums.append([profile.crcs.get(i) for i in range(frames)])
        for lo, hi in ((1280,1900), (1450,1680)):
            fresh.pace(f'{name} {lo}–{hi}', [r for r in profile.steps if lo <= r[0] <= hi], 60, failures)
        if name == 'Alpha':
            helper(report, *bounds)
            starts.append(hidden_host(folder, text, exe, env))
            hidden_display(profile, *bounds, frames, appkit=(text, report) if edges else None)
        else:
            starts.append((fresh.environment(env, folder, args), fresh.metadata(folder, text, exe, args)))
    if case == 'hide':
        require(starts[0] == starts[1] and checksums[0] == checksums[1], 'peer negotiation or CRC mismatch')
        replay = StringIO()
        with redirect_stdout(replay):
            pair.verify(root, frames, scenario)
        require(report.count(replay.getvalue()) == 1 and all(
            report.count(f'PASS {name} technology level 3 players 4') == 1 for name in fresh.PEERS),
            'gameplay or CRC summary differs from report')
        require(not failures, '\n'.join(failures))
        print(replay.getvalue(), end='')
        check_return.check(path)
    else:
        fresh.run(args)
    require(all(fresh.fingerprint(p) == record for p, record in records.items()), 'inputs changed while reading')
    print('PASS automatic window sync', case, 'with bounded AppKit edges' if edges else 'strict')
    return root


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('case', nargs='?', choices=CASES)
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--strict', action='store_true', help='Reject all gameplay zero timestamps (default)')
    options.add_argument('--appkit-edges', action='store_true', help='Check bounded native Hide transitions separately')
    args = parser.parse_args()
    selection = args.case
    if args.appkit_edges and selection not in ('hide', None):
        parser.error('--appkit-edges applies only to the native Hide case')
    try:
        cases = [selection] if selection else CASES
        roots = {audit(case, edges=args.appkit_edges and case == 'hide') for case in cases}
        require(len(roots) == len(cases), 'reused trace directory')
    except (ValueError, OSError, AssertionError, KeyError, IndexError, RuntimeError, TypeError) as exc:
        raise SystemExit('FAIL '+str(exc)) from None

