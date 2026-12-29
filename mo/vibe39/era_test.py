# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the setup rail and verify the resulting game in a new local profile."""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from game_session import one_match
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'factionicons'))
from play import countries,assets


def x_for(n):
    return 661+15*(n-2)


@one_match()
def run(args):
    root=Path(tempfile.mkdtemp(prefix="era-",dir=here))
    app=args.app.resolve()/'Contents'
    exe=app/'MacOS/MentalOmega'
    print(root,flush=True)
    digest=hashlib.sha256(exe.read_bytes()).hexdigest()
    print(digest,flush=True)
    w=root/'w'
    w.mkdir()
    solo=not args.lan
    level=args.level
    pref=level if args.saved else 10
    island_pick=getattr(args,'island_pick',None)
    if island_pick:
        assert args.roundtrip and args.reopen and not args.saved and not args.toggle_supers
    # A mismatched saved index exercises the change of mode fallback.
    index=733 if args.mission else (576 if args.stale else 365) if args.mode==12 else 4
    mode=21 if args.mission else args.mode
    observer=getattr(args,'observer',None)
    if observer:
        assert args.lan and args.snap and level==2 and mode==1 and args.saved
        assert not (args.cycle or args.roundtrip or args.reopen or args.hover or args.toggle_supers)
        if observer=='full':index=141
    (w/'RA2MD.INI').write_text(f"""[Video]
ScreenWidth=800
ScreenHeight=600
AllowHiResModes=yes
[MultiPlayer]
Side={countries[args.country]}
SideEx=-1
GameMode={mode}
[{'Skirmish' if solo else 'LAN'}]
GameMode={mode}
ScenIndex={index}
TechLevel={pref}
SuperWeaponsAllowed=yes
GameSpeed=2
Credits=10000
UnitCount=10
Slot01=4,3,-2
Slot02=3,-2,-2
""")
    script=['d1+2900 click @ctl=1667','d2+2700 click @ctl=1401'] if solo else ['d1+2900 click @ctl=1400','d2+2700 click @ctl=1740']
    dialog,t=3,3200
    def emit(cmd, wait=260):
        nonlocal t
        script.append(f'd{dialog}+{t} {cmd}')
        t+=wait
    if args.snap: emit('dump')
    if observer:
        # Clicking once must leave 1939 on the card even if the cursor
        # stays over the next arrow. The second capture exercises the
        # warning about opening the spare observer seat on Border Order.
        emit('click 780 389',650)
        emit('dump',480)
        emit('move 155 231',530)
        emit('dump',480)
        if observer=='spare':
            emit('click 209 231',550)
            emit('dump',460)
            emit('click 148 253',780)
            emit('dump',480)
    if args.cycle:
        emit('click 663 389')
        emit('click 780 389')
        for k in range(9,1,-1):
            emit('click 663 389')
        emit('click 663 389')
        for k in range(3,11):
            emit('click 780 389')
        emit('click 780 389')
        emit('ldown 662 389')
        emit('lup 702 352')
        for k in range(2,11):
            emit(f'click {x_for(k)} 424')
    if not args.saved or args.mission or mode==12: emit(f'click {x_for(level)} 424')
    if args.toggle_supers:emit('click @ctl=1690')
    if args.hover:
        for k in (4,8):
            emit(f'move {x_for(k)} 424',400)
            if args.snap:emit('dump',350)
    if args.roundtrip:
        assert mode==1 and not args.mission and level==2
        for row,term in ((10 if solo else 11,'casual encounter'),(0,'border order')):
            emit('click @ctl=1450')
            dialog,t=dialog+1,2500
            emit(f'click 160 {135+19*row}',700)
            if not row: emit('key Home',400)
            for c in term:
                emit('key '+('Space' if c==' ' else c),175)
            emit('click @ctl=1733')
            dialog,t=dialog+1,2650
            if row:
                # Below the Islands minimum. Neither mark nor arrow
                # may change the saved Standard preference.
                emit(f'click {x_for(3)} 424')
                emit('click 663 389')
                # Clicking the selected minimum is also a no-op. A different
                # valid choice should replace the earlier land preference.
                if island_pick:
                    emit(f'click {x_for(4)} 424')
                    emit(f'click {x_for(island_pick)} 424')
            if args.snap:emit('dump',450)
    if args.reopen:
        emit('click @ctl=1472' if solo else 'click @ctl=2')
        dialog,t=dialog+1,2600
        emit('click @ctl=1401' if solo else 'click @ctl=1740')
        dialog,t=dialog+1,2650
    emit('move 620 335',420)
    if args.snap:emit('dump',450)
    mcv,power,barracks,refinery,factory,infantry=assets[args.country//3].split()
    orders='10 scenario; 20 list; 120 list'
    if args.lan:emit('quit')
    else:
        emit('click @ctl=1559')
        script+=['5 move 325 375']
        if not args.mission and not args.start_only:
            orders+=f'; 30 deploy {mcv}; 110 spawn {power} 4 0; 118 spawn {power} 1 -4; 125 spawn {barracks} 0 4; 140 spawn {power} 5 -5; 160 list'
            if args.low_power:orders=re.sub(r'; \d+ spawn '+power+r' -?\d+ -?\d+','',orders)
            if args.snap:script+=['175 dump']
            script+=['190 click @tab=2','216 move 315 370']
            if args.snap:script+=['238 dump']
            script+=['250 click @tab=0','259 move 315 370']
            orders+=f'; 275 spawn {refinery} -5 0; 320 list'
            if args.snap:script+=['332 dump']
            script+=['360 quit']
        else:script+=['155 quit']
    (root/'script').write_text('\n'.join(script)+'\n')
    env=dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin',HOME=str(root),TMPDIR=str(root),RA2_NATIVE_SETTINGS=str(root/'settings'),
        RA2_NATIVE_NO_RELAUNCH='1',SDL_AUDIO_DRIVER='dummy',RA2_NATIVE_IPX_PORT=str(args.port),RA2_NATIVE_TEST_LAN_LOOPBACK='1',
        RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_UNCAPPED='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_SOAK='25',
        RA2_NATIVE_SOAK_SEED='1',RA2_NATIVE_SOAK_SPEED='0',RA2_NATIVE_SCRIPT_AS_USER='1',RA2_NATIVE_DIALOG_LOG='1',
        RA2_NATIVE_MSG_LOG='1',MO_GRAPHICS=args.graphics,MO_DISPLAY_MODE='auto',RA2_NATIVE_WINDOW_SIZE=args.window,
        RA2_NATIVE_USABLE_POINTS='1440x900',MO_ERA_LOG='1',MO_ACTION_LOG='1',MO_CONSOLE_LOG='1',MO_CONTROL_LOG='1',
        RA2_NATIVE_CRASH_TRACE='1',RA2_NATIVE_ORDERS=orders,MO_DUMP_MAPS='1')
    if args.snap:env.update(RA2_NATIVE_WINDOW_DUMP=str(root/'shot'),RA2_NATIVE_WINDOW_DUMP_MS='999999',RA2_NATIVE_WINDOW_DUMP_LOG='1')
    if getattr(args,'trace_roof',False):
        assert args.snap and args.visible and not args.lan and not args.start_only
        env['MO_ROOF_TRACE']='1'
    if not args.visible:env['SDL_VIDEO_DRIVER']='dummy'
    cmd=[exe,'--data-dir',app/'Resources/Game','--write-dir='+str(w),'--input-script='+str(root/'script'),
        '--game-args=-noaudio -CD.','--run-to=never','--run-seconds=170']
    # Cold app verification can precede the game's own timer. Menu scripts
    # still use the same per-dialog timestamps, input and assertions.
    with (root/'run.log').open('w') as out:subprocess.run(cmd,env=env,cwd=root,stdout=out,stderr=subprocess.STDOUT,check=True,timeout=410)
    log=(root/'run.log').read_text(errors='replace')
    assert digest==hashlib.sha256(exe.read_bytes()).hexdigest()
    for line in log.splitlines():
        if line.startswith(('mo-era:','mo-mission:','scenario: starting','host: quitting','host: window dump','unrecovered','crash:')):print(line[:138])
    assert 'host: quitting' in log and 'no point for' not in log
    if args.roundtrip:
        changes=re.findall(r'^mo-map-use id (\d+) session \d+ index \d+ file (\S+)',log,re.M)
        assert changes==[('12','i_casualencounter.yrm'),('1','borderorder.yrm')],changes
        assert 'mo-preview i_casualencounter.yrm ' in log
        assert re.search(r'^mo-c 1448 .*Casual Encounter',log,re.M)
        if solo: assert 'scenario: starting borderorder.yrm' in log
        print('PASS Islands and Standard mode round trip')
    final_level=island_pick or level
    if island_pick:
        between=log.split('mo-map-use id 12 ',1)[1].split('mo-map-use id 1 ',1)[0]
        assert re.findall(r'^mo-era: choose (\d+) role (\d+)$',between,re.M)==[
            (str(island_pick),'1' if solo else '2')]
        print('PASS changed level on Islands to',island_pick)
    if args.reopen:
        setup_log=re.findall(r'^mo-era: setup (\d+) single (\d+) host (\d+)',log,re.M)
        assert setup_log[-1]==(('1',str(final_level),'10') if solo else ('2','10',str(final_level))),setup_log
        print('PASS local preference after Back and reopen')
    seq=[int(x) for x in re.findall('^mo-era: choose (\\d+)',log,re.M)]
    expected=([9,10]+list(range(9,1,-1))+list(range(3,11))+list(range(2,11))) if args.cycle else []
    if observer:
        expected=[3]
        initial,after=log.split('host: window dump 3',1)
        assert re.search(r'^mo-c 1042 k5 .* Easy Enemy$',initial,re.M)
        if observer=='spare':
            assert re.search(r'^mo-c 1048 k5 .* s1/2 .*drop0 Closed$',initial,re.M)
            assert re.search(r'^mo-c 1048 k5 .* s1/2 .*drop1 Closed$',after,re.M)
            final=after.split('host: window dump 4',1)[1]
            values=lambda slot:re.findall(r'^mo-c '+slot+r' k5 .*drop0 (.+)$',final,re.M)
            assert values('1048')[-1]=='Open Observer',values('1048')[-3:]
            assert values('1042')[-1]=='Closed',values('1042')[-3:]
            print('PASS opening the spare observer seat removed the AI opponent')
        else:
            assert re.search(r'^mo-c 1047 k5 .*drop0 ',initial,re.M)
            assert re.search(r'^mo-c 1048 k5 .* s\d+/[5-9] .*drop0 ',initial,re.M)
            print('PASS eighth player seat available on the eight-player map')
    if not args.saved and level!=10 and (mode!=12 or level>=4): expected+=[level]
    if island_pick: expected+=[island_pick]
    assert seq==([] if args.mission else expected),(seq,expected)
    if solo:
        chosen=10 if args.mission else max(final_level,4) if mode==12 else final_level
        if mode==12:
            from configparser import ConfigParser
            catalog=ConfigParser(interpolation=None)
            catalog.read(app/'Resources/Game/moindex.ini')
            actual=re.search('^scenario: starting (\\S+)',log,re.M)[1].lower()
            assert 'm12' in catalog[actual]['Modes'].split(','),actual
            if not args.stale: assert actual=='i_casualencounter.yrm',actual
        assert f'mo-era: match {chosen} mission {int(args.mission)}' in log
        houses=re.findall('^mo-era: house (\\d+) human (\\d+) cap (\\d+)',log,re.M)
        assert len(houses)>=2 and {int(m[2]) for m in houses}=={chosen},houses
        assert set(m[1] for m in houses)=={'0','1'},houses
        if not args.mission and not args.start_only:
            assert f' {mcv} ' in log and f' {refinery} ' in log
            assert 'harness-order 320 list' in log
            if args.low_power:
                assert re.search(r'^mo-economy tick \d+ use [1-9]\d* output 0 ',log,re.M)
        settings=(w/'RA2MD.INI').read_text(errors='replace')
        if not args.mission:
            assert f'TechLevel={final_level}' in settings.split('[Skirmish]',1)[1].split('[',1)[0].splitlines()
            off=args.toggle_supers and final_level>=9
            if mode in (1,12):
                sites=' '.join(f'{key}={11 if off else 10}' for key in ('GAWEAT','NAMISL','YAPPET','FAELEV'))
                assert f'mo-era: supers {int(not off)} mode {mode} {sites} FABTRC={11 if off else 9} GAAIRC=5 FACYBR=5' in log
    print('PASS',countries[args.country], 'setup and active match' if solo else 'host setup')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('app',type=Path)
    for name in ('snap','visible','cycle','saved','mission','lan','toggle-supers','start-only','low-power','stale','roundtrip','hover','reopen'):
        parser.add_argument('--'+name,action='store_true')
    parser.add_argument('--graphics',default='modern',choices=('modern','performance','classic'))
    parser.add_argument('--mode',type=int,default=1,choices=(1,5,7,9,12,15,16))
    parser.add_argument('--window',default='1152x720')
    parser.add_argument('--level',type=int,default=3,choices=range(2,11))
    parser.add_argument('--island-pick',type=int,choices=range(5,11),
                        help='Change era on Islands during a 1914 round trip with reopen')
    parser.add_argument('--country',type=int,default=0,choices=range(12))
    parser.add_argument('--port',type=int,default=36799)
    parser.add_argument('--observer',choices=('spare','full'))
    parser.add_argument('--trace-roof',action='store_true',help='Collect layers from a local --trace-roof diagnostic build')
    run(parser.parse_args())
