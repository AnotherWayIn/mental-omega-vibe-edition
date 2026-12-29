# SPDX-License-Identifier: GPL-3.0-or-later
"""Run one group of the 39.2 production regression suite on a fresh build.

Use each group once. Each game gets disposable profiles. Three LAN groups
use separate local port ranges. Existing results are never overwritten.
After the four groups finish, run check_build.py against the same devNN
directory to recheck raw traces, balances, saves and executable hashes.
"""
import argparse
from pathlib import Path
import re
import signal
import subprocess
import sys


HERE = Path(__file__).resolve().parent
VIBE = HERE.parent
ROOT = VIBE.parents[2]
APP = 'Mental Omega Vibe Edition.app'


def run_case(command, output):
    """Cancel the active driver before leaving the suite. Never start the next test on cancellation."""
    def stop(signum, frame):
        raise SystemExit(128+signum)
    previous=signal.signal(signal.SIGTERM,stop)
    try:
        child=subprocess.Popen(command,cwd=VIBE.parents[1],stdout=output,stderr=subprocess.STDOUT)
        try:
            code=child.wait()
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait()
    finally:
        signal.signal(signal.SIGTERM,previous)
    if code<0 or code in (128+signal.SIGINT,128+signal.SIGTERM):
        raise SystemExit(code if code>=0 else 128-code)
    return code


def cases(n, group):
    stage = 'dev' + n
    current = VIBE / stage
    first, second = (current / role / APP for role in ('private', 'public'))
    if group == 'local':
        for case in ('options', 'solo', 'controls', 'pause', 'vehicles', 'ships',
                     'long_hold', 'hold_save', 'shift_cancel'):
            args = ['--app', first]
            if case == 'solo':
                args.append('--exact')
            yield case+n, case, args
    elif group == 'timing':
        for case in ('both', 'mixedOldHost', 'mixedOldGuest', 'slower',
                     'phase0dev', 'phase1dev', 'phase2dev'):
            host = ROOT / APP if case == 'mixedOldHost' else first
            peer = ROOT / 'Public' / APP if case == 'mixedOldGuest' else second
            args = ['--app', host, '--peer', peer, '--port', '29827']
            args.extend(['--speed', '3'] if case == 'slower' else ['--exact'])
            if case.startswith('mixed'):
                args.extend(['--legacy', 'Alpha' if host != first else 'Bravo'])
            elif case.startswith('phase'):
                args.extend(['--phase', case[5]])
            yield case+n, 'orders', args
    elif group == 'sequence':
        for mode in ('', 'mirror', 'boundary', 'staged', 'edge'):
            yield 'sequence'+n+mode, 'sequence', ['--build', stage]+(['--'+mode] if mode else [])
    elif group == 'refund':
        for name, test, opts in [('credit', 'credit_pause', []), ('zero', 'credit_pause', ['--zero']),
                                 ('delay', 'delay_orders', []), ('shiftlan', 'ready_cancel', ['--shift']),
                                 ('cancel', 'ready_cancel', []), ('resume', 'ready_cancel', ['--resume'])]:
            yield name+n, test, ['--build', stage]+opts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage')
    parser.add_argument('group', choices=('local', 'timing', 'sequence', 'refund'))
    parser.add_argument('--only', nargs='+', help='Selected report stems, e.g. controls47')
    parser.add_argument('--list', action='store_true')
    args = parser.parse_args()
    if not __debug__ or not re.fullmatch('dev[1-9][0-9]*', args.stage) or int(args.stage[3:]) < 46:
        parser.error('Use an unoptimized Python interpreter and dev46 or later')
    tests = list(cases(args.stage[3:], args.group))
    if args.only:
        tests = [test for test in tests if test[0] in args.only]
        if len(tests) != len(args.only):
            parser.error('Select distinct reports in this group')
    for name, script, options in tests:
        print(name, script, flush=True)
        if not args.list and (HERE/(name+'.log')).exists():
            parser.error('Report exists. Use --only for missing reports.')
    if args.list:
        return
    failures = []
    for name, script, options in tests:
        path = HERE / (name+'.log')
        with path.open('x') as output:
            code = run_case([sys.executable, '-B', '-u', HERE/(script+'.py'), *options],output)
        print(name, 'exit', code, flush=True)
        if code:
            failures.append(name)
    if failures:
        raise SystemExit('Check reports '+', '.join(failures))
    print('Completed', len(tests), 'reports. Use check_build.py to verify the raw files.')


if __name__ == '__main__':
    main()
