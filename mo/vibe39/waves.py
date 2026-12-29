# SPDX-License-Identifier: GPL-3.0-or-later
"""A longer Skirmish stress test for the installed Vibe Edition.

This uses the normal setup screens and a disposable profile. Reinforcements
are scripted. Their movement, damage, animations and AI run in the game.
Use --pilot to check map placement and gameplay without collecting FPS.
"""
import argparse
from collections import Counter
from diagnostics.artwork import check_art, needs_art
from diagnostics.window_helper import window_helper
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from extended import HERE, battle
import run_clock
from game_session import one_match


START = 300
INTERVAL = 600
END = 3980
WAVES = tuple(range(START, END-300, INTERVAL))


def orders():
    result = ['1 scenario', '20 list', '30 deploy AMCV', '190 list', '+200/30 view']
    for number, t in enumerate(WAVES):
        for side, unit, x, y in battle.formations():
            if number and (abs(x)>4 or unit in battle.TROOPS[side]):
                continue
            party = ' enemy' if side else ''
            result.append(f'{t} spawn {unit}{party} near GACNST {12+x} {y}')
        result.append(f'{t} list')
        if not number:
            result.extend([f'{t+2} select MTNK 0',f'{t+3} centermap'])
        for source,target in zip(*battle.ARMOUR):
            result.append(f'{t+4} fire {source} {target}')
        # Exercise actual group selections instead of asking the diagnostic
        # hunt command to put hundreds of individual events into one tick.
        kinds=battle.ARMOUR[0]+(battle.TROOPS[0] if number==0 else [])
        for column, unit in enumerate(kinds):
            stamp=t+12+column*7
            result.extend([f'{stamp} select {unit} all',f'{stamp+1} go {5 if number%2==0 else -3} {column%3-1}'])
        for delay in (90,280,530):
            if t+delay<END: result.append(f'{t+delay} list')
    result.extend([f'{END-10} list',f'{END-5} scenario'])
    assert len(result)<2048
    return '; '.join(result)


@one_match()
def execute(opts):
    app=opts.app.resolve(strict=True)/'Contents'
    exe=app/'MacOS/MentalOmega'
    directory=Path(tempfile.mkdtemp(dir=HERE,prefix='wave-'))
    print(directory,flush=True)
    w=directory/'w'
    w.mkdir()
    script=directory/'battle.script'
    script.write_text('d1+2600 click @ctl=1667\nd2+2300 click @ctl=1401\nd3+2700 click @ctl=1559\n'
                      f'5 move 325 375\n{END+65} quit\n')
    (w/'RA2MD.INI').write_text("""[Video]
ScreenWidth=800
ScreenHeight=600
AllowHiResModes=yes
[MultiPlayer]
Side=UnitedStates
SideEx=-1
GameMode=1
[Skirmish]
GameMode=1
ScenIndex=4
TechLevel=10
GameSpeed=0
Credits=10000
ShortGame=no
UnitCount=10
Slot01=4,3,-2
Slot02=1,-2,-2
CratesAppear=no
""")
    env=dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin',HOME=str(directory),TMPDIR=str(directory),
             RA2_NATIVE_SETTINGS=str(directory/'settings'),RA2_NATIVE_NO_RELAUNCH='1',SDL_AUDIO_DRIVER='dummy',
             RA2_NATIVE_IPX_PORT='49204',RA2_NATIVE_TEST_LAN_LOOPBACK='1',
             RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_UNCAPPED='1',RA2_NATIVE_IGNORE_FOCUS='1',
             RA2_NATIVE_SOAK='1',RA2_NATIVE_SOAK_SEED='1',RA2_NATIVE_SOAK_SPEED='0',
             RA2_NATIVE_SCRIPT_AS_USER='1',RA2_NATIVE_ORDERS=orders(),RA2_NATIVE_CRASH_TRACE='1',
             MO_ERA_LOG='1',MO_WINDOW_STATS='1',MO_DISPLAY_MODE='auto',MO_GRAPHICS='modern',
             RA2_NATIVE_WINDOW_SIZE='1152x720',RA2_NATIVE_USABLE_POINTS='1440x900',
             RA2_NATIVE_LOG_STDERR='1',RA2_NATIVE_AUDIO_LOG='1')
    if opts.scaling:
        env['RA2_NATIVE_ENHANCEMENTS']='scaling='+opts.scaling
    if opts.pilot:
        env.update(SDL_VIDEO_DRIVER='dummy',MO_TEST_RENDER_BATCH='1')
    else:
        env.update(MO_WINDOW_PACE='60',MO_PRESENT_TIMING='1',MO_PHASE_TIME='1',MO_METAL_TIMING='1',
                   MO_FRAME_STATS='1',MO_VEHICLE_TIMING='1',RA2_NATIVE_FPS_LOG='1')
    cmd=[exe,'--data-dir',app/'Resources/Game','--write-dir='+str(w),
         '--input-script='+str(script),'--game-args=-CD.','--run-to=never','--run-seconds=320']
    sha=hashlib.sha256(exe.read_bytes()).hexdigest()
    print('Executable',sha,'pilot',opts.pilot,'waves',WAVES,flush=True)
    (directory/'config.json').write_text(json.dumps(dict(sha256=sha,environment=env,
        script=script.read_text(),start=START,end=END,waves=WAVES),indent=2))
    raw=directory/'run.log'
    if not opts.pilot and os.environ.get('MO_TEST_LAUNCH_SERVICES')=='1':
        # Launch a new instance in the current desktop like a Finder open.
        # Preserve the exact game flags and the isolated profile.
        raw.touch()
        launch=['/usr/bin/open','-n','-W','--stderr',str(raw)]
        for key,value in env.items():
            launch.extend(['--env',key+'='+str(value)])
        subprocess.run([*launch,app.parent,'--args',*cmd[1:]],check=True,cwd=directory,timeout=370)
        return directory
    with window_helper(not opts.pilot) as helper, raw.open('w') as out, subprocess.Popen(
            cmd,env=env,cwd=directory,stdout=out,stderr=subprocess.STDOUT) as game:
        try:
            if not opts.pilot:
                # Bring forward just the newly launched benchmark window.
                limit=time.monotonic()+160
                with raw.open(errors='replace') as trace:
                    while game.poll() is None and time.monotonic()<limit:
                        if 'mo-window: windowed' in trace.read():
                            subprocess.run([helper,'show',str(game.pid),exe],timeout=8,check=True)
                            break
                        time.sleep(.2)
            assert game.wait(timeout=370)==0
        finally:
            if game.poll() is None:game.kill()
    return directory


def timing(text):
    from verify_display import display,gate,visibility_hint,detail_check
    lines=text.splitlines()
    windows=[s for s in lines if s.startswith('mo-window: ')]
    assert windows and all(re.match(r'^mo-window: windowed .* 1152x720 .* density 2\.00$',s)
                           for s in windows),windows
    assert any(s.startswith('mo-atlas: active ') for s in lines)
    assert 'mo-pace: hardware clock on' in lines
    detail_check(lines,END)
    # A direct Skirmish quit does not run the campaign's post-defeat totals
    # callback. Require the live, cumulative stats to cover the whole test.
    animation=[]
    tick=0
    for line in lines:
        if line.startswith('soak-digest '): tick=int(line.split()[1])
        if line.startswith(('mo-animation: draws ','mo-animation: totals draws ')):
            assert line.endswith(' absent 0 failures 0'),line
            animation.append((tick,line))
    assert re.search(r'^audio: mixed .* peak [1-9]\d*$',text,re.M)
    print('Full shading, 8 halo samples, 3 shadow samples, active mixer,',animation[-1])
    records=display.parse(lines)
    visibility_hint(records,END)
    submissions,callbacks={},set()
    for line_number,s in enumerate(lines,1):
        item=display.RECORD.match(s)
        if item and item[1]=='metal-submit': submissions[int(item[2].split()[0])]=line_number
        if item and item[1]=='metal-shown': callbacks.add(int(item[2].split()[0]))
    orphans=callbacks-submissions.keys()
    assert submissions and not orphans
    spans=[(f'wave {i}',t-5,t+5) for i,t in enumerate(WAVES,1)]
    spans.extend([('waves',START,END),('full',1,END)])
    checks=[gate.verify_segment(tag,lo,hi,records,submissions,orphans,True) for tag,lo,hi in spans]
    assert animation[0][0]<=60 and animation[-1][0]>=END,'Animation coverage incomplete'
    assert all(0<=t1-t0<=60 for (t0,_),(t1,_) in zip(animation,animation[1:])),'Gap in animation stats'
    assert all(checks),'Outside 10% tolerance or discontinuous frames'


def inspect(directory, app, reference):
    text=(directory/'run.log').read_text(errors='replace')
    meta=json.loads((directory/'config.json').read_text())
    enhancement=meta['environment'].get('RA2_NATIVE_ENHANCEMENTS')
    if enhancement:
        match=re.fullmatch(r'scaling=(sharp|smooth|nearest)',enhancement)
        assert match and re.search(r'^enhancements: vsync \w+, scaling '+match[1]+',',text,re.M)
        print('PASS picture scaling', match[1])
    assert hashlib.sha256((app/'Contents/MacOS/MentalOmega').read_bytes()).hexdigest()==meta['sha256']
    assert 'scenario: starting borderorder.yrm' in text and 'mo-era: match 10 mission 0' in text
    assert 'host: quitting' in text and meta['environment']['RA2_NATIVE_ORDERS']==orders()
    requested=sum(' spawn ' in order for order in orders().split('; '))
    spawned=len(re.findall(r'^harness-spawn \w+ h\d+ @',text,re.M))
    selected=list(map(int,re.findall(r'^harness-select \w+ all: (\d+)',text,re.M)))
    moves=list(map(int,re.findall(r'^harness-go (\d+) units ',text,re.M)))
    ticks=re.findall(r'^soak-digest (\d+) (\S+)',text,re.M)
    cameras=re.compile(r'^harness-view (-?\d+),(-?\d+) locked ([01]) zoom 1\.000 frame (\d+)$',re.M)
    views=cameras.findall(text)
    views=[v for v in views if int(v[3])<=END]
    assert [int(v[3]) for v in views]==list(range(200,END+1,30)),'Camera sampling changed'
    fire=re.compile(r'^harness-order (\d+) fire (\w+) (\w+): (-?\d+)$',re.M)
    shots=fire.findall(text)
    assert shots==[(str(t+4),src,dst,'1') for t in WAVES for src,dst in zip(*battle.ARMOUR)],'A fire order failed or was missing'
    print('Simulation records',len(ticks),'spawned',spawned,'requested',requested,'groups',moves)
    rows=[]; snapshots={}; hits=[]
    for s in text.splitlines():
        if s.startswith('harness-list '):
            match=re.match(r'^harness-list h(\d+)p? (\S+) r(\d+) s(\d+) @(-?\d+),(-?\d+) &(\S+)',s)
            if match: rows.append(match.groups())
        if s.startswith('harness-order ') and ' list:' in s:
            frame=int(s.split()[1])
            live={(h,kind,addr):int(hp) for h,kind,r,hp,x,y,addr in rows
                  if h in ('0','1') and int(hp)>0 and int(x)>0 and int(y)>0}
            if snapshots:
                before=next(reversed(snapshots.values()))
                hits.append(sum(addr in before and before[addr]>hp for addr,hp in live.items()))
            snapshots[frame]=live
            counts=Counter(h for h,_,_ in live)
            print('Roster',frame,counts['0'],counts['1'],'sampled health decreases',hits[-1] if hits else 0)
            rows=[]
    assert spawned==requested and 'harness-spawn:' not in text
    assert len(moves)==len(WAVES)*len(battle.ARMOUR[0])+len(battle.TROOPS[0]), moves
    assert len(selected)==len(moves) and all(0<n<=n0<128 for n,n0 in zip(moves,selected)),(moves,selected)
    assert len(ticks)>=END and all(int(k)==i for i,(k,_) in enumerate(ticks[:END],1))
    assert f'harness-order {END-5} scenario: 1' in text
    expected=[int(cmd.split()[0]) for cmd in orders().split('; ') if cmd.endswith(' list')]
    assert list(snapshots)==expected,'Missing roster checkpoint'
    decreases=dict(zip(expected[1:],hits))
    assert all(decreases[t+90]>0 for t in WAVES),'Expected combat after each wave'
    assert decreases[END-10]>0,'Combat stopped before the final sample'
    print('PASS complete reinforcement drill,',len(shots),'fire orders,',len(moves),
          'group moves,',len(views),'camera samples,',sum(hits),'sampled health decreases')
    if reference:
        original=(reference/'run.log').read_text(errors='replace')
        compare=re.findall(r'^soak-digest (\d+) (\S+)',original,re.M)
        assert compare[:END]==ticks[:END],'Simulation differed between the test and reference'
        assert views==[v for v in cameras.findall(original) if int(v[3])<=END],'Camera differed between the test and reference'
        assert shots==fire.findall(original),'Fire orders differed between the test and reference'
        assert moves==list(map(int,re.findall(r'^harness-go (\d+) units ',original,re.M))),'Group sizes differed'
        print('PASS all', END,'simulation records, camera samples and orders match the reference')
    if meta['environment'].get('SDL_VIDEO_DRIVER')!='dummy':
        assert 'MO_TEST_RENDER_BATCH' not in meta['environment']
        if needs_art(text, executable=app/'Contents/MacOS/MentalOmega'):
            check_art(text)
            print('PASS all four Modern world sheets and live atlas')
        if not run_clock.uninterrupted(directory):
            raise SystemExit(run_clock.INTERRUPTED)
        timing(text)


if __name__=='__main__':
    if not __debug__:raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app',type=Path)
    parser.add_argument('--pilot',action='store_true')
    parser.add_argument('--verify',type=Path)
    parser.add_argument('--reference',type=Path)
    parser.add_argument('--scaling',choices=('sharp','smooth','nearest'),
                        help='Select an SDL sampling filter for this temporary match only')
    args=parser.parse_args()
    folder = args.verify
    if not folder:
        initial = run_clock.start()
        folder = execute(args)
        run_clock.finish(folder, initial)
    inspect(folder,args.app,args.reference)
