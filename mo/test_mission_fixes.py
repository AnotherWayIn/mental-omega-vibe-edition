# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the blast iterator. Pass the installed executable to exercise three mission effects."""
import argparse
from hashlib import file_digest
from pathlib import Path
import re
import subprocess
import tempfile
from mission_fixes import iterator
from solo_app import blast_errors, catalog_errors, check_campaign, selected_app, verify_inputs
from vibe39.game_session import one_match

SOURCE = r'''
#include <algorithm>
#include <cassert>
#include <cstdlib>
#include <cstdio>
struct Cell { int X,Y; Cell(int x=0,int y=0):X(x),Y(y){} };
'''+iterator+r'''
int main() {
    int count=0;
    for (int radius : {10,11,12,18,127,200,225,255,512,766}) {
        MOWideSpread it;
        Cell c;
        int lastRing=10,lastY=0,lastX=0,expected=0,actual=0;
        for(int y=-radius;y<=radius;++y) for(int x=-radius;x<=radius;++x) {
            int r=std::max(abs(x),abs(y))+std::min(abs(x),abs(y))/2;
            expected+=(r>10 && r<=radius);
        }
        while(it.next(radius,c)) {
            int x=abs(c.X),y=abs(c.Y);
            int r=std::max(x,y)+std::min(x,y)/2;
            assert(r>10 && r<=radius);
            assert(r>lastRing || (r==lastRing && (c.Y>lastY || (c.Y==lastY && c.X>lastX))));
            lastRing=r; lastY=c.Y; lastX=c.X;
            ++actual;
        }
        assert(actual==expected);
        count+=actual;
    }
    printf("PASS %d extended offsets across ten radii, no gaps or repeats\n",count);
}
'''


def check(binary, game, root, key):
    verify_inputs(binary, game)
    print(key, 'map SHA-256', check_campaign(game, key), flush=True)
    folder = root/key
    folder.mkdir()
    checkpoints = [30, 120, 360]
    orders = [f'{tick} rects' for tick in checkpoints]
    if key == 'FCAPSULE':
        # The warning is a DeathWeapon. Observe the intact patrol through
        # the opening, then test one controlled loss on the original map.
        orders = ['10 units ESDR', '30 rects', '31 units ESDR', '120 rects',
                  '359 units ESDR', '360 rects', '390 kill ESDR', '480 units ESDR', '600 rects']
        checkpoints.append(600)
    script = folder/'play.script'
    script.write_text(f'{checkpoints[-1]+2} quit\n')
    with tempfile.TemporaryDirectory(dir=folder) as profile, (folder/'run.log').open('w') as log:
        env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=profile, TMPDIR=profile,
                   RA2_NATIVE_SETTINGS=str(Path(profile)/'settings'),
                   SDL_VIDEO_DRIVER='dummy', SDL_AUDIO_DRIVER='dummy',
                   RA2_NATIVE_MOVIE_SKIP='1', RA2_NATIVE_IGNORE_FOCUS='1', RA2_NATIVE_CRASH_TRACE='1',
                   RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_SOAK='120', RA2_NATIVE_SOAK_SEED='1',
                   RA2_NATIVE_UNCAPPED='1', RA2_NATIVE_ORDERS='; '.join(orders),
                   MO_MISSION_ID=key, MO_DIFFICULTY='2', MO_SPREAD_LOG='1', MO_ACTION_LOG='1',
                   MO_CREW_LOG='1')
        proc = subprocess.run([binary, '--data-dir', game, '--write-dir='+str(Path(profile)/'w'),
                               '--input-script='+str(script), '--run-to=never', '--run-seconds=84',
                               '--game-args=-noaudio -CD.'], env=env, cwd='/', stdout=log,
                              stderr=subprocess.STDOUT, timeout=105)
    trace = (folder/'run.log').read_text(errors='replace')
    errors = catalog_errors(trace, key+'.MAP', 2, checkpoints, proc.returncode)
    errors.extend(blast_errors(trace, key))
    events = re.findall(r'^mo-spread f\d+ (\S+ radius \d+)$', trace, re.M)
    print('FAIL' if errors else 'PASS', key, 'extended blasts', len(events), sorted(set(events)),
          ', '.join(errors) if errors else f'through frame {checkpoints[-1]}', flush=True)
    return not errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', nargs='?', type=Path, help='Game executable for the campaign checks')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as scratch:
        cpp = Path(scratch)/'spread.cpp'
        cpp.write_text(SOURCE)
        probe = Path(scratch)/'spread'
        subprocess.run(['clang++', '-std=c++17', '-O2', cpp, '-o', probe], check=True)
        subprocess.run([probe], check=True)
    if args.binary is None:
        return
    binary = args.binary.resolve(strict=True)
    game = selected_app()/'Contents/Resources/Game'
    root = Path(tempfile.mkdtemp(dir=Path(__file__).resolve().parent, prefix='spread-check-'))
    print(root, flush=True)
    with binary.open('rb') as stream:
        print('Executable SHA-256', file_digest(stream, 'sha256').hexdigest(), flush=True)
    with one_match():
        ok = [check(binary, game, root, key) for key in ('EREALITY', 'EMIGDAL', 'FCAPSULE')]
    if not all(ok):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
