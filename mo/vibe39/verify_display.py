# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify real Metal presentations and simulation parity without launching.

    python -B mo/vibe39/verify_display.py --tolerance --app "$app" mo/vibe39/battle.log

Without --tolerance require every refresh to take between 13 and 20 ms.
The optional --baseline file must be the build 38 --reference report.
"""
import argparse
from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import sys

from extended import HERE, BUILD, inspect
from diagnostics.artwork import bundle_version, check_art, needs_art
import run_clock
import display

# Retain the existing reviewed contiguous-tick and rolling-second calculations.
spec = importlib.util.spec_from_file_location('display35', HERE.parent/'vibe35/verify_display.py')
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def report_data(report):
    raw = display.locate(report)
    check(raw != report and raw.name=='run.log', 'Pass a report produced by extended.py')
    summary = report.read_text(errors='replace')
    meta = json.loads((raw.parent/'config.json').read_text())
    build, digest = meta['build'], meta['sha256']
    check(build in BUILD and re.fullmatch('[0-9a-f]{64}', digest), 'Unexpected build or executable hash')
    check(f'Build {build} {digest} executable '+meta['argv'][0] in summary.splitlines(), 'Executable mismatch')
    reference = 'PASS speed 0 through defeat, build 38 reference' in summary
    if reference:
        check(build=='38', 'Only build 38 can be the reference')
    else:
        check('PASS speed 0 through defeat, matched build 38 simulation, camera and damage history' in summary,
              'Incomplete simulation run or visual-only capture')
    with redirect_stdout(io.StringIO()):
        simulation = inspect(raw.parent, build)
    return build, digest, reference, raw, simulation


def visibility_hint(records, stop):
    gameplay = [r for r in records if r.kind=='present' and 1<=r.frame<=stop]
    if gameplay and all(r.status=='skipped' for r in gameplay):
        print('No gameplay frame received a display timestamp. FPS cannot be measured. '
              'Unlock the Mac and keep the game window visible in front for the entire test.')


def detail_check(lines, stop):
    shaders = {line for line in lines if line.startswith('mo-graphics: ') and 'shading' in line}
    check(shaders=={'mo-graphics: full shading, 8 halo samples, 3 shadow samples'},
          f'Expected continuous full shading. Recorded {shaders}')
    voxels = [line.split() for line in lines if line.startswith('mo-voxel: frame ')]
    live = [row for row in voxels if 1<=int(row[2])<=stop]
    check([int(row[2]) for row in live]==list(range(1,stop+1)), 'Missing or duplicate vehicle records')
    bad = [int(row[2]) for row in live if row[3:5]!=['mode','standard'] or
           row[10:]!=['limited','0','next','standard']]
    check(not bad, f'Vehicle rendering reduced or throttled on ticks {gate.ranges(bad)}')
    check(sum(int(row[6]) for row in live)>0, 'No vehicles were rendered')
    print('PASS full shading, no vehicle detail reductions over',stop,'ticks')


def verify(raw, tolerance):
    check(run_clock.uninterrupted(raw.parent), run_clock.INTERRUPTED)
    lines = raw.read_text(errors='replace').splitlines()
    windows = [s for s in lines if s.startswith('mo-window: ')]
    check(windows and all(re.match(r'^mo-window: windowed .* 1152x720 .* density 2\.00$', s)
                          for s in windows), 'Expected only 1152×720 point Retina windows')
    check(any(s.startswith('mo-atlas: active ') for s in lines), 'Modern art did not load')
    check('mo-pace: hardware clock on' in lines, 'Missing swap interval')
    detail_check(lines,gate.END)
    totals = [s for s in lines if s.startswith('mo-animation: totals ')]
    check(totals==['mo-animation: totals draws 75666 building 10410 variants 88 absent 0 failures 0'],
          f'Animation coverage mismatch {totals}')
    # display.parse refuses duplicate submissions, callbacks and nonmonotonic SDL time.
    records = display.parse(lines)
    visibility_hint(records, gate.END)
    submissions, callbacks = {}, set()
    for number, line in enumerate(lines, 1):
        event = display.RECORD.match(line)
        if event and event[1]=='metal-submit':
            submissions[int(event[2].split()[0])] = number
        elif event and event[1]=='metal-shown':
            callbacks.add(int(event[2].split()[0]))
    orphans = callbacks - submissions.keys()
    check(not orphans, f'Orphan Metal callbacks {gate.ranges(orphans)}')
    print('10% tolerance, minimum 54 FPS per rolling second' if tolerance else 'Strict 60 Hz check')
    checks = [gate.verify_segment(name, start, end, records, submissions, orphans, tolerance)
              for name, start, end in [('spawn',530,540), ('battle',530,gate.END), ('full run',1,gate.END)]]
    return all(checks)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('--app', type=Path, help='Require this exact executable')
    parser.add_argument('--baseline', type=Path, default=HERE/'reference.log')
    parser.add_argument('--tolerance', action='store_true')
    args = parser.parse_args()
    try:
        build, digest, reference, raw, simulation = report_data(args.report)
        print('Build', build, digest)
        if args.app:
            check(bundle_version(args.app/'Contents')==build, 'Selected application version differs from measured build')
            check(hashlib.sha256((args.app/'Contents/MacOS/MentalOmega').read_bytes()).hexdigest()==digest,
                  'Selected application differs from measured executable')
            if needs_art('', executable=args.app.resolve()/'Contents/MacOS/MentalOmega', build=build):
                check_art(raw.read_text(errors='replace'))
        check(len(simulation[0])==gate.END, f'Expected defeat at tick {gate.END}')
        if not reference:
            base = report_data(args.baseline)
            check(base[2] and base[4]==simulation, 'Check the build 38 reference, simulation, camera and damage history')
            print('PASS all 1,046 tick digests, 527 camera samples and five damage checkpoints matched build 38')
        return 0 if verify(raw, args.tolerance) else 1
    except (AssertionError, KeyError, OSError, RuntimeError, TypeError, ValueError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    sys.exit(main())
