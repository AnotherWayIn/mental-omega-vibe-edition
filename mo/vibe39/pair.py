# SPDX-License-Identifier: GPL-3.0-or-later
# Local LAN regression, derived from mo/lan31/match.py. Keep using the
# lobby and the normal UDP path, restricting discovery to this machine.
import json
from configparser import ConfigParser
from pathlib import Path
import os, sys, argparse, re, tempfile, time, hashlib, subprocess
from game_session import one_match
from diagnostics.window_helper import window_helper
here=Path(__file__).resolve().parent
project=here.parents[1]
sys.path.insert(0,str(project/'yr/tests'))
import yr_lan_pair as lan


sys.path.insert(0,str(here.parent/'lan31'))
from match import config,script,orders
sys.path.append(str(here.parent))
from loopback_inputs import sync_loopback_inputs

def check_hidden(log):
    # This test uses native application Hide, never the window's minimize path.
    assert not re.search(r'^input-script: frame \d+: (minimize|restore) ',log,re.M)
    assert re.search(r'^host: mapcheck .* 0 come back as another',log,re.M)
    states=[(state,int(t)) for state,t in re.findall(
        r'^mo-network: display (covered|visible) frame (\d+)',log,re.M) if int(t)>=1300]
    assert len(states)==2 and states[0][0]=='covered' and states[1][0]=='visible',states
    assert 1400<=states[0][1]<1450 and 1695<=states[1][1]<1790,states
    return states


def chat(i):
    frame, body = (420,'bravo ready 8') if i else (160,'alpha ready 7')
    keys=['Return'] + ['Space' if c==' ' else c for c in body] + ['x','Backspace','Return']
    return [f'{frame+5*j} key {key}' for j,key in enumerate(keys)]


def actions(host):
    probes=[f'{f} chat read' for f in (190,255,285,325,450,515,545,590)]
    # Synchronized order at 380. Observe the time of first visible movement.
    probes+= [f'{f} where E1' for f in range(376,420)]
    return '; '.join(sorted(orders(host).split('; ')+probes,key=lambda s:int(s.split()[0])))


def verify(profile,frames,scenario,coop=False):
    logs=[(profile/n/'run.log').read_text(errors='replace') for n in ['Alpha','Bravo']]
    crcs=[dict((int(f),v) for f,v in lan.CRC.findall(s)) for s in logs]
    both=sorted(crcs[0].keys()&crcs[1].keys())
    bad=[t for t in both if crcs[0][t]!=crcs[1][t]]
    print('shared frames',len(both),'last',both[-1:] or None,'first mismatch',bad[:1] or None)
    failures=[]
    startup=[]
    if bad or list(profile.glob('*/w/SYNC*.TXT')):failures.append('out of sync')
    for n,s,record in zip(('Alpha','Bravo'),logs,crcs):
        clock=re.findall(r'^mo-network: (?:host|guest) start send (\d+) ahead (\d+)',s,re.M)
        if clock: startup.append(clock)
        missing=sorted(set(range(frames))-record.keys())
        if missing:failures.append(f'{n} missing {len(missing)} CRCs beginning at {missing[0]}')
        if 'scenario: starting '+{2:'lostalley',4:'borderorder',52:'i_entwined',760:'coop_ala'}[scenario]+'.yrm' not in s:failures.append(f'{n} wrong scenario')
        if coop:
            if not re.search(r'mo-mission: coop_ala.yrm mode=3 humans=2 enemies=\d+',s):failures.append(f'{n} missing mission')
            continue
        if not re.search(r'^harness-list h[01]p GACNST .* @[1-9]\d*,[1-9]\d* ',s,re.M):
            failures.append(f'{n} missing construction yard')
        if not all(re.search(rf'^harness-list h{i} NACNST ',s,re.M) for i in [2,3]):
            failures.append(f'{n} missing Soviet AI')
        if not re.search(r'^harness-order 380 go 4 0: [1-9]',s,re.M):
            failures.append(f'{n} first group move missing')
        if frames>680 and not re.search(r'^harness-list h[01]p GAPILE ',s,re.M):
            failures.append(f'{n} barracks not queued')
        for peer in ('Alpha','Bravo'):
            if f'list text id 1343: [{peer}] {peer.lower()}chat' not in s:
                failures.append(f'{n} missing {peer} chat')
            if frames>=590:
                body=peer.lower()+' ready '+('7' if peer=='Alpha' else '8')
                if not re.search(rf'^harness-chat label \d+ {peer}:{body}\s*$',s,re.M):
                    failures.append(f'{n} missing in-match message from {peer}')
        # The factory's pending object can have coordinates such as 1,1.
        # All four starting positions on Lost Alley are well inside the map.
        placed=bool(re.search(r'^harness-list h[01]p GAPILE .* @[1-9]\d+,[1-9]\d+ ',s,re.M))
        if frames>1190 and not placed:failures.append(f'{n} barracks not placed')
        if frames>1190:
            # Verify actual deliveries on the map, excluding a pending queue
            # object at a placeholder coordinate such as 1,0.
            armies = re.split(r'^harness-order \d+ list:',s,flags=re.M)
            def counts(kind):
                return [len(re.findall(rf'^harness-list h[01]p {kind} .* @[1-9]\d+,[1-9]\d+ ',row,re.M))
                        for row in armies]
            kind='E1' if n=='Alpha' else 'ENGINEER'
            units=counts(kind)
            if max(units)<=units[0]:failures.append(f'{n} no new {kind}, snapshots {units}')
            print(n,kind,'on map at start',units[0],'peak',max(units))
        if frames>1190 and scenario==4 and n=='Bravo':
            if not re.search(r'^harness-list h1p GAREFN ',s,re.M):
                failures.append('Guest refinery was not queued')
        moves=re.findall(r'^harness-go ([1-9]\d*) units',s,re.M)
        dropped=sorted(set(re.findall(r'no point for (\S+)',s)))
        if dropped:failures.append(f'{n} missing click targets {dropped}')
        print(n, 'group moves',len(moves),'barracks placed',placed,'unavailable click targets',dropped)
    if startup:
        if len(startup)!=2 or startup[0]!=startup[1] or len(startup[0])!=1:
            failures.append(f'host and guest timing differs {startup}')
        else: print('PASS shared start send interval and delay',startup[0][0])
    if failures:raise RuntimeError('; '.join(failures))
    print('PASS Co-Op launch and matching CRCs' if coop else 'PASS LAN, chat, AI, group orders and matching CRCs')

@one_match()
def run():
    parser=argparse.ArgumentParser()
    parser.add_argument('--app',type=Path,default=project.parent/'Mental Omega Vibe Edition.app')
    parser.add_argument('--frames',type=int,default=2200)
    parser.add_argument('--port',type=int,default=29566)
    parser.add_argument('--timeout',type=int,default=405)
    parser.add_argument('--binary',type=Path)
    parser.add_argument('--lan',action='store_true',required=True,help='Use LAN sockets with localhost-only discovery. Requires the app loopback test hook.')
    parser.add_argument('--speed',type=int,default=3,choices=range(7))
    parser.add_argument('--visible',action='store_true')
    parser.add_argument('--show-guest',action='store_true',help='Use a real guest window for non-timed lobby screenshots')
    parser.add_argument('--map',type=int,default=4,choices=(2,4,52))
    parser.add_argument('--fullscreen',action='store_true')
    parser.add_argument('--vsync',action='store_true')
    parser.add_argument('--peer',type=Path)
    parser.add_argument('--coop',action='store_true')
    parser.add_argument('--fixed-yards',action='store_true',
                        help='Disable the normal MCV Repacks lobby option for placement tests')
    parser.add_argument('--mixer',action='store_true')
    parser.add_argument('--production-log',action='store_true',
                        help='Record local production and announcement events on each client')
    parser.add_argument('--vehicle-log',action='store_true',
                        help='Record vehicle detail on the visible client only')
    parser.add_argument('--tab-log',action='store_true',
                        help='Trace press and release events inside each isolated test profile')
    parser.add_argument('--buffer-trace', action='store_true',
                        help='Keep timing output in memory until both clients finish')
    parser.add_argument('--observe-usage',action='store_true',
                        help='Record CPU and memory for the two local clients with --buffer-trace')
    parser.add_argument('--lobby-hold',type=int,default=0,metavar='SECONDS',
                        help='Delay the mixer test Start click by 0–30 seconds to separate process age from simulation age')
    parser.add_argument('--standard-score-exit', action='store_true',
                        help='Continue from an early Standard score screen and quit from the lobby')
    parser.add_argument('--level',type=int,choices=range(2,11),default=10)
    parser.add_argument('--change-level',type=int,choices=range(2,11))
    parser.add_argument('--late',action='store_true',help='First ready, then change the cap, then ready again')
    parser.add_argument('--switch-islands',action='store_true',help='Change a ready land lobby to Islands without clicking the era control')
    parser.add_argument('--landing-log',action='store_true',help='Compare the logged landing orders and loaded boats during an Islands match')
    parser.add_argument('--through-score', action='store_true',
                        help='Play Entwined to the score screen, check Continue on both peers and capture the next menu')
    parser.add_argument('--snap',action='store_true',help='Capture the two setup screens in a non-timed run')
    parser.add_argument('--placement',action='store_true',help='Non-timed capture of barracks and infantry placement')
    visibility=parser.add_mutually_exclusive_group()
    visibility.add_argument('--minimize',action='store_true',help='Exercise minimize and restore on the visible host during a match')
    visibility.add_argument('--hide',action='store_true',help='Exercise native app Hide and Unhide on the visible Alpha host only')
    parser.add_argument('--guest-level',type=int,choices=range(2,11),default=10)
    parser.add_argument('--sweep',action='store_true',help='Move the host pointer every tick, then scroll at both edges')
    a=parser.parse_args()
    if a.sweep and (not a.visible or a.frames<2600 or a.hide or a.minimize or a.coop or a.switch_islands):
        parser.error('--sweep needs a visible Standard host and at least 2600 ticks')
    if a.show_guest and (a.visible or a.fullscreen or not a.snap):
        parser.error('--show-guest requires --snap and a headless host')
    visible_index = 1 if a.show_guest else 0 if a.visible else None
    if a.minimize and (not a.visible or a.fullscreen or a.frames<2000):
        parser.error('--minimize requires a visible windowed host and 2000+ frames')
    if a.hide:
        if not __debug__ or not a.visible or a.fullscreen or a.coop or a.frames<2000:
            parser.error('--hide needs assertions, a visible windowed standard match and 2000+ frames')
    if a.late and (not a.change_level or a.change_level==a.level or a.coop):
        parser.error('--late needs a change of level in a standard match')
    if a.switch_islands:
        if a.level>=4 or a.change_level or a.coop or a.late:
            parser.error('--switch-islands needs an initial land level of 2 or 3')
        a.map=52
    if a.landing_log and (a.map!=52 or a.coop or (a.change_level or a.level)>4):
        parser.error('--landing-log requires a level 4 Islands match')
    if a.through_score and (not a.switch_islands or not a.landing_log or not a.snap
                            or (a.level, a.guest_level) != (2, 8) or a.frames < 16000):
        parser.error('--through-score requires --switch-islands --landing-log --snap --level 2 --guest-level 8 and a 16000+ frame safety cutoff')
    if a.coop:a.map=760
    app=a.app.resolve()/'Contents'
    binary=a.binary.resolve() if a.binary else app/'MacOS/MentalOmega'
    if b'RA2_NATIVE_TEST_LAN_LOOPBACK' not in binary.read_bytes():
        parser.error('--lan needs a binary with RA2_NATIVE_TEST_LAN_LOOPBACK')
    if not 27000<=a.port<=65527:
        parser.error('select a private test range starting at port 27000..65527')
    if a.observe_usage and not a.buffer_trace:
        parser.error('--observe-usage requires --buffer-trace')
    if a.lobby_hold and (not 0<a.lobby_hold<=30 or not a.mixer or a.switch_islands or a.late or a.coop):
        parser.error('--lobby-hold requires a standard --mixer match and 0–30 seconds')
    with window_helper(visible_index is not None) as helper:
        return run_match(a, app, binary, visible_index, helper)


def run_match(a, app, binary, visible_index, helper):
    host=binary
    (here/'repro').mkdir(exist_ok=True)
    profile=Path(tempfile.mkdtemp(dir=here/'repro',prefix='run-'))
    print(profile,flush=True)
    print('sha256',hashlib.sha256(binary.read_bytes()).hexdigest(),flush=True)
    observer=None
    players=[]
    buffers={}
    clients={}
    try:
        for i,name in enumerate(['Alpha','Bravo']):
            d=profile/name
            w=d/'w'
            w.mkdir(parents=True)
            initial=4 if a.switch_islands else a.map
            ini=config(name).replace('ScenIndex=2','ScenIndex='+str(initial)).replace('GameSpeed=3','GameSpeed='+str(a.speed))
            ini=ini.replace('[LAN]',f'[LAN]\nTechLevel={a.guest_level if i else a.level}')
            if initial==52:
                ini=ini.replace('GameMode=1','GameMode=12')
            if a.fixed_yards:ini=ini.replace('MCVRepacks=yes','MCVRepacks=no')
            if a.coop:
                ini=ini.replace('GameMode=1','GameMode=3').replace('Slot02=4,3,-2','Slot02=3,-2,-2').replace('Slot03=5,4,-2','Slot03=3,-2,-2')
            (w/'RA2MD.INI').write_text(ini)

            s=d/'input.script'
            events=script(i==0,a.frames)
            if a.switch_islands:
                if i:
                    events.append('d3+54000 click '+lan.START)
                else:
                    # First try to start as soon as Customize Battle closes.
                    # This should fail until the guest sees the new cap and accepts.
                    events.remove('d3+36000 click '+lan.START)
                    events.extend(['d3+30200 click @ctl=1450','d4+2400 click 160 344'])
                    events.extend(f'd4+{3200+j*200} key {key}' for j,key in enumerate('entwined'))
                    events.extend(['d4+5350 click @ctl=1733','d5+1100 click '+lan.START,
                                   'd5+47000 click '+lan.START])
            if (a.mixer or a.late) and not i:
                when = 62000 + a.lobby_hold*1000
                events=[event.replace("d3+36000",f"d3+{when}") for event in events]
            if a.late and i: events.append('d3+35800 click '+lan.START)
            if a.late and not i:
                # Try to start immediately after changing tech, before the
                # guest's second confirmation. This must leave us in setup.
                events.append('d3+30500 click '+lan.START)
            if a.change_level:
                # Change settings after room discovery. The attempted guest
                # edit in the same area must never change their game rules.
                at, level=(9250, a.guest_level) if i else (30200 if a.late else 16750, a.change_level)
                k=next(k for k,text in enumerate(events) if text.startswith('d3+') and int(text.split()[0][3:])>at)
                events.insert(k,f'd3+{at} click {661+(level-2)*15} 424')
            # Camera clipping varies between the four random spawn points.
            # Use offsets from the live yard, still clicking the real map.
            # Keep fallback clicks outside its foundation so a successful
            # placement can't end by selecting and repacking the yard.
            offsets=[(78,96),(-78,96),(143,26),(-143,26),(146,-12),
                     (-146,-12),(65,-76),(-65,-76),(14,112)]
            targets={690+6*k:val for k,val in enumerate(offsets)}
            targets[682]=offsets[0]
            targets[747]=(156,90)
            def relative(line):
                parts=line.split()
                if parts[0].isdigit() and int(parts[0]) in targets and len(parts)==4:
                    dx,dy=targets[int(parts[0])]
                    return f'{parts[0]} {parts[1]} @unit=GACNST/{dx},{dy}'
                return line
            events=list(map(relative,events))
            if a.coop:
                events=[s for s in events if s.startswith('d') or s.endswith(' quit')]
            elif a.visible and not i:
                # Split production between the host (infantry) and guest (refinery).
                events.remove('1050 click @tab=0')
                events[events.index('1080 click @cameo=GAREFN')]='1080 click @cameo=E1'
            if a.visible and not i:
                if a.fullscreen:
                    events.insert(0,'d1+1900 key cmd+Return')
            if not a.coop:
                events+=chat(i)
            if a.snap:
                if a.switch_islands:
                    events+=['d3+16600 dump','d3+44500 dump','d3+59000 dump'] if i else ['d3+27200 dump','d5+5900 dump','d5+40000 dump']
                else:
                    slots=([17400,31600,39400] if i else [26200,36600,50200]) if a.late else ([11800] if i else [23300])
                    events += [f'd3+{at} dump' for at in slots]
            if a.placement:
                events += [f'{t} dump' for t in [638,680,686,695,718,742,816,989]]
            if a.through_score:
                page = 4 if i else 6
                events.extend([f'd{page}+3800 dump',f'd{page}+5900 click @ctl=1745',
                               f'd{page+1}+2850 dump',f'd{page+1}+5800 quit'])
            elif a.standard_score_exit:
                # A defeat stops scenario ticks. Use the dialog clock to
                # reach Continue, then quit from the Network game list.
                assert not (a.coop or a.switch_islands or a.late)
                events.extend(['d4+3500 click @ctl=1745', 'd4+12000 quit'])
            if a.minimize and not i:
                events += ['1400 minimize', '1695 restore', '1790 mapcheck']
            if a.hide and not i:
                events.append('1790 mapcheck')
            if a.sweep and not i:
                # Use SDL desktop pointer input. Avoid edge scrolling during
                # the initial pass so ordinary cursor motion is isolated.
                import math
                for t in range(600):
                    x=304+round(205*math.sin(t*math.tau/111))
                    y=296+round(167*math.sin(t*math.tau/79))
                    events.append(f'{1720+t} move {x} {y}')
                # Native match coordinates cover 1398 columns in this
                # configuration. The setup screen has only 800 columns.
                events+=['2320 move 0 300','2410 move 1397 300','2500 move 330 285','2520 mapcheck']
            events.sort(key=lambda event: (1,int(event.split()[0])) if event[0].isdigit() else
                        (0,*map(int,event.split()[0][1:].split('+'))))
            s.write_text('\n'.join(events)+'\n')
            env=dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin',HOME=str(d),TMPDIR=str(d),RA2_NATIVE_SETTINGS=str(d/'settings'),
                     RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_DIALOG_LOG='1',
                     RA2_NATIVE_MSG_LOG='1',RA2_NATIVE_LIST_LOG='1',RA2_NATIVE_CRC_LOG='1',RA2_NATIVE_IPX_PORT=str(a.port),
                     RA2_NATIVE_SCRIPT_AS_USER='1',RA2_NATIVE_ORDERS=actions(i==0),
                     RA2_NATIVE_TEST_LAN_LOOPBACK='1',RA2_NATIVE_FOCUS_PAUSE='1',
                     SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy',RA2_NATIVE_NET_LOG='1')
            env.update(RA2_NATIVE_NO_RELAUNCH='1',MO_PHASE_TIME='1',MO_PRESENT_TIMING='1',MO_LAN_TIMING='1',MO_DUMP_MAPS='1')
            if a.sweep and not i:
                env['RA2_NATIVE_ORDERS']+='; +1690/15 view'
            if a.coop:env.update(MO_ACTION_LOG='1',MO_EVENT_LOG='1',RA2_NATIVE_ORDERS='15 scenario; 30 list; 150 list; 700 list; 1080 list')
            if a.landing_log:
                observations=[f'{t} teams Beachhead; {t+1} units SAPC' for t in range(2500,a.frames-2,150)]
                env['RA2_NATIVE_ORDERS']+='; '+'; '.join(observations)
            if a.mixer:env['RA2_NATIVE_AUDIO_LOG']='1'
            if a.production_log:env['MO_EVA_LOG']='1'
            if a.tab_log:env['MO_TAB_TRACE']='1'
            if a.snap or a.placement:env.update(RA2_NATIVE_WINDOW_DUMP=str(d/'shot'),RA2_NATIVE_WINDOW_DUMP_MS='999999',
                                 RA2_NATIVE_WINDOW_DUMP_LOG='1',RA2_NATIVE_WINDOW_SIZE='1152x720')
            if a.placement:env.update(MO_ACTION_LOG='1',MO_CONSOLE_LOG='1')
            if a.minimize and not i:env['MO_TEST_ASYNC_VISIBILITY']='1'
            if a.hide and not i:del env['RA2_NATIVE_IGNORE_FOCUS']
            env.update(MO_ERA_LOG='1',MO_GRAPHICS='modern')
            if a.vsync: env['RA2_NATIVE_ENHANCEMENTS']='vsync=on'
            if i == visible_index:
                del env['SDL_VIDEO_DRIVER']
                if a.vehicle_log:
                    env['MO_VEHICLE_TIMING']='1'
                env.update(MO_DISPLAY_MODE='auto',MO_GRAPHICS='modern',MO_WINDOW_STATS='1',MO_METAL_TIMING='1',
                           RA2_NATIVE_WINDOW_SIZE='1152x720',RA2_NATIVE_USABLE_POINTS='1440x900')
            if i and a.peer:
                app=a.peer.resolve()/'Contents'
                binary=app/'MacOS/MentalOmega'
            (d/'env.json').write_text(json.dumps(env))
            print(name, 'exe',str(binary),'sha256',hashlib.sha256(binary.read_bytes()).hexdigest(),flush=True)
            # Hold each reader until the other process is through cold start.
            # The original timed mouse/keyboard inputs and assertions stay in place.
            fifo=d/'launch.fifo'
            os.mkfifo(fifo,0o600)
            cmd=[binary,'--data-dir',app/'Resources/Game','--run-to=never',f'--run-seconds={a.timeout}',
                 '--write-dir='+str(w),'--input-script='+str(fifo),'--game-args=-noaudio -CD.']
            if a.mixer:cmd[-1]='--game-args=-CD.'
            if a.buffer_trace:
                from diagnostics.trace_buffer import TraceBuffer
                buffers[name]=TraceBuffer(d/'run.log')
                writer=buffers[name].writer
            else:
                writer=(d/'run.log').open('w')
            with writer as f:
                players.append(lan.game_process.Popen(cmd,env=env,cwd=d,stdout=f,stderr=subprocess.STDOUT))
            clients[name]=(players[-1],fifo,s)
        if a.observe_usage:
            from diagnostics.client_usage import Observe
            observer=Observe(clients,buffers,profile/'usage.txt')
        sync_loopback_inputs(clients,False,time.monotonic()+min(a.timeout,235))
        start=time.monotonic()
        last=0
        activated=False
        pending=[(1400,'hide'),(1695,'unhide')] if a.hide else []
        t=0
        while time.monotonic()-start<a.timeout and all(p.poll() is None for p in players):
            # Only tighten polling near the two transitions. Read recent CRCs
            # without repeatedly scanning the whole timing log during play.
            near=pending and pending[0][0]-t<=180
            time.sleep(.06 if near else 2)
            if list(profile.glob('*/w/SYNC*.TXT')):
                time.sleep(3)
                break
            if buffers:
                rows=lan.CRC.findall(buffers['Alpha'].tail())
                if rows:t=int(rows[-1][0])
            elif near:
                with (profile/'Alpha/run.log').open('rb') as log:
                    log.seek(max(0,log.seek(0,2)-16384))
                    rows=lan.CRC.findall(log.read().decode(errors='replace'))
                if rows:t=int(rows[-1][0])
            else:
                t=lan.frames_logged(profile/'Alpha/run.log')
            if pending and t>=pending[0][0]:
                _,op=pending.pop(0)
                if players[0].poll() is not None:raise RuntimeError('Host exited during visibility test')
                print('Request',op,'after CRC',t,flush=True)
                subprocess.run([helper,op,str(players[0].pid),host.resolve()],check=True,timeout=5)
            if visible_index is not None and not activated and not t:
                name=('Alpha','Bravo')[visible_index]
                if buffers:
                    ready=buffers[name].menu_ready()
                else:
                    log=(profile/name/'run.log').read_text(errors='replace')
                    ready='mo-window: windowed' in log and 'dialog shown #1 ' in log
                if ready:
                    visible_binary = binary if visible_index else host
                    result=subprocess.run([helper,'show',str(players[visible_index].pid),visible_binary],timeout=10)
                    activated=result.returncode==0
            if t>=last+300: print('frame',t,'time',time.monotonic()-start,flush=True);last=t
            if not t and time.monotonic()-start>164:break
    finally:
        for p in players:
            if p.poll() is None:p.end()
        if observer:
            observer.finish()
        for fifo in profile.glob('*/launch.fifo'):fifo.unlink(missing_ok=True)
        for name,buffer in buffers.items():
            print(name,'trace bytes saved after play',buffer.finish(),flush=True)
    if a.through_score:
        from check_score import result
        result(profile, require_return=True)
    else:
        verify(profile,a.frames,a.map,a.coop)
    if a.landing_log:
        traces=[]
        for n in ('Alpha','Bravo'):
            log=(profile/n/'run.log').read_text(errors='replace')
            orders=re.findall(r'^mo-landing: (.*)$',log,re.M)
            boats=re.findall(r'^harness-units SAPC @(\d+),(\d+) .* limbo 0 cargo ([1-9]\d*) link \d team Beachhead ',log,re.M)
            teams=re.findall(r'^harness-team Beachhead .+$',log,re.M)
            print(n,'formation samples',len(teams),'loaded samples',len(boats),'landing orders',orders)
            traces.append((orders,sorted(boats),sorted(teams)))
        assert traces[0]==traces[1],'Peers observed different landing orders or positions'
        assert traces[0][1] and any(x.startswith('approach ') for x in traces[0][0]),'No loaded crossing observed'
        print('PASS identical landing orders and loaded ship positions')
    if a.hide:
        assert not pending,pending
        states=check_hidden((profile/'Alpha/run.log').read_text(errors='replace'))
        print('PASS native Hide and Unhide',states)
    if a.minimize:
        log=(profile/'Alpha/run.log').read_text(errors='replace')
        for event in ('minimize','restore'):
            assert re.search(rf'^input-script: frame \d+: {event} ',log,re.M)
        assert re.search(r'^host: mapcheck .* 0 come back as another',log,re.M)
        visibility=re.findall(r'^mo-network: display (covered|visible) frame (\d+)',log,re.M)
        assert any(state=='covered' and 1400<=int(t)<1530 for state,t in visibility),visibility
        assert any(state=='visible' and 1690<=int(t)<1800 for state,t in visibility),visibility
        print('PASS hidden match resumed',visibility)
    if profile and (app/'Info.plist').is_file():
        import plistlib
        build=str(plistlib.loads((app/'Info.plist').read_bytes())['CFBundleVersion'])
        # The Mac patch number is separate from the LAN protocol number.
        assert re.fullmatch(r'\d+(?:\.\d+){0,2}',build),build
        if int(build.split('.')[0])>=39:
            assert 'mo-network: host start' in (profile/'Alpha/run.log').read_text(errors='replace')
    if a.level!=10 or a.change_level or a.guest_level!=10:
        saved_host=a.level if a.coop else (a.change_level or a.level)
        chosen=10 if a.coop else max(4 if a.map==52 else 2,saved_host)
        for name in ('Alpha','Bravo'):
            log=(profile/name/'run.log').read_text(errors='replace')
            if a.map==52:assert re.search(r'^mo-era: supers [01] mode 12 ',log,re.M)
            assert f'mo-era: match {chosen} mission {int(a.coop)}' in log
            houses=re.findall(r'^mo-era: house (\d+) human (\d+) cap (\d+)',log,re.M)
            assert len(houses)>=2 and {int(m[2]) for m in houses}=={chosen},houses
            assert sum(int(m[1]) for m in houses)==2,houses
            if name=='Bravo': assert 'mo-era: choose' not in log
            config_file=ConfigParser(interpolation=None,strict=False)
            config_file.read(profile/name/'w/RA2MD.INI',encoding='latin-1')
            saved=a.guest_level if name=='Bravo' else saved_host
            assert config_file.getint('LAN','TechLevel')==saved,(name,saved,config_file.get('LAN','TechLevel'))
            assert config_file.getint('Skirmish','TechLevel')==10
            if a.switch_islands:
                assert 'mo-era: choose' not in log
                if name=='Bravo':
                    assert 'mo-era: received '+str(a.level) in log and 'mo-era: received 4' in log
            if a.late or a.switch_islands:
                ready=re.findall(r'^mo-ready: (\d) of 2 local (\d)',log,re.M)
                wait='0' if name=='Bravo' else '1'
                assert ready[-4:]==[('1',wait),('2','1'),('1',wait),('2','1')],(name,ready)
                if name=='Alpha':
                    assert log.rfind('mo-ready: 2 of 2 local 1') < log.index('mo-network: host start')
                    assert log.count('mo-era: confirmation current')>=2
                print('PASS',name,'ready, reset and reconfirm')
            print('PASS',name,'technology level',chosen,'players',len(houses))
if __name__=='__main__':run()
