# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless LAN lobby regression for a disappearing, highlighted game.

From NativeRetail, python -B -u mo/vibe39/test_join_restart.py --lan --app "$app"
Use --fresh instead for two clean installations with no configured player name.
Only the game processes launched here are stopped. No relay, external peer or save.
"""
import argparse
from contextlib import ExitStack
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from game_session import one_match

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/'yr/tests'))
import yr_lan_pair as lan


@one_match()
def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lan', action='store_true', required=True)
    parser.add_argument('--app', required=True, type=Path)
    parser.add_argument('--port', type=int, default=36470)
    parser.add_argument('--fresh', action='store_true')
    args = parser.parse_args()
    if not 27000 <= args.port <= 65524:
        parser.error('Choose an isolated range of 11 UDP ports starting at 27000..65524')
    app = args.app.resolve(strict=True)/'Contents'
    exe = app/'MacOS/MentalOmega'
    payload = exe.read_bytes()
    if b'RA2_NATIVE_TEST_LAN_LOOPBACK' not in payload:
        parser.error('Loopback-only LAN hook is required')
    work = Path(tempfile.mkdtemp(dir=HERE, prefix='test_join-'))
    print(work)
    print('Executable', exe, hashlib.sha256(payload).hexdigest())
    del payload

    with ExitStack() as stack:
        def launch(label, name, script, port):
            folder = work/label
            writable = folder/'w'
            writable.mkdir(parents=True)
            if not args.fresh:
                (writable/'RA2MD.INI').write_text('[MultiPlayer]\nHandle='+lan.handle(name)+'\n')
            inputs = folder/'input.script'
            inputs.write_text('\n'.join(script)+'\n')
            env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(folder), TMPDIR=str(folder),
                       RA2_NATIVE_SETTINGS=str(folder/'settings'), RA2_NATIVE_MOVIE_SKIP='1',
                       RA2_NATIVE_IGNORE_FOCUS='1', RA2_NATIVE_DIALOG_LOG='1', RA2_NATIVE_MSG_LOG='1',
                       RA2_NATIVE_LIST_LOG='1', RA2_NATIVE_NET_LOG='1', RA2_NATIVE_IPX_PORT=str(port),
                       RA2_NATIVE_SCRIPT_AS_USER='1', RA2_NATIVE_TEST_LAN_LOOPBACK='1',
                       SDL_VIDEO_DRIVER='dummy', SDL_AUDIO_DRIVER='dummy')
            cmd = [exe, '--data-dir', app/'Resources/Game', '--run-to=never', '--run-seconds=210',
                   '--write-dir='+str(writable), '--input-script='+str(inputs), '--game-args=-noaudio -CD.']
            log = stack.enter_context((folder/'run.log').open('w'))
            return stack.enter_context(lan.game_process.Popen(cmd, env=env, cwd=folder, stdout=log,
                                                             stderr=subprocess.STDOUT))

        def wait(label, process, pattern, timeout=80):
            start = time.monotonic()
            while time.monotonic()-start < timeout:
                log = (work/label/'run.log').read_text(errors='replace')
                if process.poll() is not None or re.search(r'crash:|unrecovered|signal \d+', log):
                    raise RuntimeError(f'{label} ended unexpectedly, see its run.log')
                if label == 'Bravo' and 'list text id 1343: Request denied.' in log:
                    raise RuntimeError('The host rejected the join, see Bravo/run.log')
                if re.search(pattern, log, re.M):
                    return log
                time.sleep(.2)
            raise TimeoutError(f'{label} did not reach {pattern!r} in {timeout} s')

        host_script = ['d1+3600 click '+lan.NETWORK, 'd2+3600 click '+lan.NEW]
        alpha = launch('Alpha', 'Alpha', host_script, args.port)
        wait('Alpha', alpha, '"GUI:HostScreen"')
        guest_script = ['d1+3600 click '+lan.NETWORK, 'd2+7800 move '+lan.GAME_ROW,
                        'd2+8600 click '+lan.GAME_ROW]
        join_at = 10900
        if not args.fresh:
            # Stay in the same Network dialog while the host is relaunched.
            guest_script += ['d2+42000 move '+lan.GAME_ROW, 'd2+42700 click '+lan.GAME_ROW]
            join_at = 44900
        guest_script += [f'd2+{join_at} click '+lan.JOIN, 'd3+4000 click '+lan.CHAT]
        guest_script += lan.typed('d3', 4500, 'joined')
        bravo = launch('Bravo', 'Bravo', guest_script, args.port)
        selection = r'ListBox id 1353 tmpl 0: 0x186 1 0'
        first = wait('Bravo', bravo, selection)
        if args.fresh:
            print('Fresh profiles, initial room', re.findall('list text id 1353: (.*)', first)[-1])
            host = 'Alpha'
        else:
            if "list text id 1353: Alpha's Game" not in first:
                raise RuntimeError('Initial selected room missing')
            alpha.end(grace=.5)
            host = 'Reopened'
            # The original and reopened IPX ranges overlap, so the guest
            # discovers both via loopback without reusing the old endpoint.
            alpha = launch(host, 'Alpha', host_script, args.port+2)
            wait(host, alpha, '"GUI:HostScreen"')
            print('Host reopened under the same name in a different port range')
        log = wait('Bravo', bravo, '"GUI:JoinScreen"', 42 if not args.fresh else 24)
        if not args.fresh:
            sequence = [selection, 'list text id 1343: Room closed', "list text id 1353: Alpha's Game",
                        selection, r': 0x111 6cd ', fr'net: send 127\.0\.0\.1:{args.port+2} ', '"GUI:JoinScreen"']
            if not re.search('.*?'.join(sequence), log, re.S):
                raise RuntimeError('Expected expired listing, reselection, then Join addressed to the reopened host')
        joined = wait(host, alpha, r'list text id 1343: \[.+\] joined', 24)
        if args.fresh:
            name = re.search(r"^list text id 1353: (.+)'s Game$", first, re.M)[1]
            guest = re.search(r'^list text id 1343: \[(.+)\] joined$', joined, re.M)[1]
            if name == guest or not all(re.fullmatch(r'Player[0-9]{6}', s) for s in (name, guest)):
                raise RuntimeError('Both installs should have distinct display names')
            for label, text in [('Alpha',name),('Bravo',guest)]:
                saved = (work/label/'w/RA2MD.INI').read_text(encoding='latin1')
                if ('Handle='+lan.handle(text)).lower() not in saved.lower().splitlines():
                    raise RuntimeError(f'{label} display name was not saved')
            print('PASS distinct, persisted player names')
        print('PASS guest seated and chat received with clean profiles' if args.fresh else
              'PASS guest stayed in lobby, selected refreshed host and sent chat after restart')


if __name__ == '__main__':
    run()
