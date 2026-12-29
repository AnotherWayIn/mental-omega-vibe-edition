# SPDX-License-Identifier: GPL-3.0-or-later
"""Test configured ejection at both endpoints in an isolated skirmish fixture."""
from pathlib import Path
import argparse, hashlib, os, re, subprocess, tempfile

here = Path(__file__).resolve().parent
app = here.parents[1] / 'Mental Omega Native.app/Contents'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--binary', type=Path, default=app/'MacOS/MentalOmega')
args = parser.parse_args()
binary = args.binary.resolve()
print('Executable SHA-256', hashlib.sha256(binary.read_bytes()).hexdigest(), flush=True)
source=app/'Resources/Game'
for rate in [100,0]:
    root=Path(tempfile.mkdtemp(dir=here,prefix='survivors-'))
    print(root,flush=True)
    game=root/'Game'
    game.mkdir()
    for path in source.iterdir():
        if path.suffix.lower()=='.yrm':
            if path.name!='duelingislands.yrm': continue
            # This is the only altered file. The tank starts with three
            # passengers and the native combat engine handles its loss.
            extra=f"""
[GHTNK]
Strength=5
Armor=light
Survivor.RookiePassengerChance={rate}%
Survivor.VeteranPassengerChance=37
Survivor.ElitePassengerChance=54%
"""
            (game/path.name).write_bytes(path.read_bytes()+extra.encode())
        else:
            os.link(path,game/path.name)
    script=root/'play.script'
    script.write_text('\n'.join((here/'produce.script').read_text().splitlines()[:4])+'\n640 quit\n')
    orders='30 deploy AMCV; 120 spawn HTNK; 140 spawn GHTNK enemy near HTNK 4 0; 142 units GHTNK; 150 fire HTNK GHTNK; 600 units KNIGHT; 620 list'
    env=dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin',HOME=str(root),TMPDIR=str(root),MO_CREW_LOG='1',
        SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy',RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_UNCAPPED='1',
        RA2_NATIVE_SOAK_SPEED='0',RA2_NATIVE_SOAK='100',RA2_NATIVE_SOAK_SEED='1',
        RA2_NATIVE_ORDERS=orders,RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_CRASH_TRACE='1')
    log=root/'run.log'
    with log.open('w') as out:
        subprocess.run([binary,'--data-dir',game,'--write-dir='+str(root/'w'),'--input-script='+str(script),
                        '--run-to=never','--run-seconds=175','--game-args=-noaudio -CD.'],env=env,
                        cwd='/',stdout=out,stderr=subprocess.STDOUT,timeout=190,check=True)
    s=log.read_text(errors='replace')
    assert 'host: quitting' in s and 'signal ' not in s and 'unrecovered' not in s
    assert re.search(r'^harness-units GHTNK .* cargo 3 ',s,re.M)
    events=re.findall(r'^mo-survivor f\d+ GHTNK KNIGHT rank 0 chance (\d+) survived (\d+)$',s,re.M)
    assert events==[(str(rate), str(int(rate==100)))]*3,events
    survivors=re.findall(r'^harness-units KNIGHT .* limbo 0 ',s,re.M)
    assert len(survivors)==(3 if rate==100 else 0),survivors
    print('PASS',rate,'percent, three passenger decisions after an ordinary tank attack',flush=True)
