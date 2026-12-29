# SPDX-License-Identifier: GPL-3.0-or-later
"""Syntax-check the modified translation units without overwriting a live build."""
from pathlib import Path
import sys, shlex, subprocess, tempfile
here=Path(__file__).resolve().parent
root=here.parent
sys.path.insert(0,str(root/'yr/tools'))
import yr_units
import events
import json
with tempfile.TemporaryDirectory(dir=here) as tmp:
    # Apply only this module's deltas to the existing unrelated native fixups.
    rows=json.loads((root/'yr/fixups.json').read_text())['fixups']
    rows=[row for row in rows if not (row.get('why','').startswith('Mental Omega 3.3.6: ') and row['file'] in ['hdr/tevent.hh','src/tevent.cpp','src/super.cpp','src/object.cpp','src/bullet.cpp'])]
    events.integrate(lambda file,old,new,why:rows.append(dict(file=file,old=old,new=new,why=why)))
    p=Path(tmp)/'changes.json'
    p.write_text(json.dumps(dict(fixups=rows)))
    yr_units.FIXUPS_PATH=p
    fixes=yr_units.load_fixups()
    commands=subprocess.check_output([root.parent/'.native-tools/bin/ninja','-C',root/'build/mac','-t','commands','yr-native'],text=True).splitlines()
    for unit in ['tevent.cpp','super.cpp','object.cpp','bullet.cpp']:
        cmd=next(x for x in commands if x.endswith('/gen-yr/units/'+unit))
        args=shlex.split(cmd)
        orig=yr_units.read(root/'vendor/ra2-decomp/src'/unit)
        modified=yr_units.native_units.port(yr_units.apply_fixups('src/'+unit,orig,fixes))
        src=Path(tmp)/unit
        src.write_text(modified)
        subprocess.run(args[:args.index('-MD')]+['-fsyntax-only',src],check=True,cwd=root/'build/mac')
        print('PASS syntax',unit)
    for r in fixes:
        if r.get('file') in ('src/tevent.cpp','src/super.cpp','src/bullet.cpp','src/object.cpp') and r.get('why') and not r['hits']:
            raise ValueError(r.get('old'))

# Optional gameplay check when given the path to a built executable.
if len(sys.argv)>1:
    import os,re
    binary=Path(sys.argv[1]).resolve()
    source=here.parents[1]/'Mental Omega Native.app/Contents/Resources/Game'
    out=Path(tempfile.mkdtemp(dir=here,prefix='extra-events-'))
    print(out,flush=True)
    game=out/'Game'
    game.mkdir()
    for f in source.iterdir():
        if f.suffix!='.yrm' or f.name=='duelingislands.yrm':os.link(f,game/f.name)
    script=out/'play.script'
    script.write_text('\n'.join((here/'produce.script').read_text().splitlines()[:4])+'\n500 quit\n')
    orders=['30 deploy AMCV','120 spawn CHRP','135 spawn FV enemy near CHRP 3 1',
            '140 fire CHRP FV','240 weapon CHRP','265 list',
            '300 super IronCurtainSpecial home','460 weapon CHRP','490 rects']
    env=dict(os.environ,HOME=str(out),RA2_NATIVE_ORDERS='; '.join(orders),
        SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy',RA2_NATIVE_MOVIE_SKIP='1',
        RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_CRASH_TRACE='1',MO_EVENT_LOG='1')
    with (out/'run.log').open('w') as log:
        p=subprocess.run([binary,'--data-dir',game,'--write-dir='+str(out/'w'),
            '--input-script='+str(script),'--run-to=never','--run-seconds=56','--game-args=-noaudio -CD.'],
            env=env,cwd='/',stdout=log,stderr=subprocess.STDOUT,timeout=75)
    trace=(out/'run.log').read_text(errors='replace')
    for line in trace.splitlines():
        if line.startswith(('mo-abduct','mo-launch','harness-weapon','harness-order','harness-super')):print(line)
    assert 'harness-order 490 rects: 1' in trace and 'signal ' not in trace and 'unrecovered' not in trace
    assert re.search(r'mo-abduct f\d+ CHRP victim FV owner \d+ cargo 1',trace)
    assert re.search(r'harness-list h\d+p FV ',trace)
    assert re.search(r'harness-weapon CHRP .* cargo 1 ',trace)
    assert re.search(r'mo-launch 75 f\d+ IronCurtainSpecial id1 ',trace,re.I)
    print('PASS abducted an enemy vehicle, transferred ownership, held cargo and dispatched launch')

    # A disposable mission variant makes an actual tag react to the launch.
    # The stock scenario activates trigger 01000091 before frame 1100.
    if '--campaign' in sys.argv:
        from content import data
        orig=data('epeace.map')
        trigger=b'01000091=3,82,2,0,YURI,13,0,5,82,2,0,YURIPR'
        assert orig.count(trigger)==1
        with (game/'epeace.map').open('xb') as f:
            f.write(orig.replace(trigger,b'01000091=1,75,0,1'))
        env.update(MO_MISSION_ID='EPEACE',MO_DIFFICULTY='2',
            RA2_NATIVE_ORDERS='1100 rects; 1200 super IronCurtainSpecial home; 1480 rects; 1700 rects')
        with (out/'launch.log').open('w') as log:
            subprocess.run([binary,'--data-dir',game,'--write-dir='+str(out/'launch-w'),
                '--run-to=never','--run-seconds=80','--game-args=-noaudio -CD.'],
                env=env,cwd='/',stdout=log,stderr=subprocess.STDOUT,timeout=99)
        s=(out/'launch.log').read_text(errors='replace')
        assert 'mo-launch 75 f1200 IronCurtainSpecial id1 h6 ' in s
        assert 'harness-order 1100 rects' in s and 'harness-order 1480 rects' not in s
        assert 'reached menu-settled' in s and 'signal ' not in s and 'unrecovered' not in s
        print('PASS controlled campaign loss condition tied to the launch of Iron Curtain')
