# SPDX-License-Identifier: GPL-3.0-or-later
"""Run local, isolated Skirmish checks. Never build, write to profiles or use a relay."""
import argparse, concurrent.futures, json, tempfile, subprocess, time, sys
from pathlib import Path
from build import HERE, contents, digest, slot_name
sys.path.insert(0,str(HERE.parents[1]/'factionicons'))
from play import countries,assets


def run_one(run, i, level, end, app, mode, slot, map_index=None, seconds=180, landing_trace=False, guarded=False, save_at=None,
            *, production_orders=None, first_port=38900, relocate=None):
    # Saved scenario IDs use the engine index. Map list order is separate.
    if map_index is None:map_index=365 if mode==12 else 4
    country=countries[i]
    mcv,power,barracks,refinery,factory,troop=assets[i//3].split()
    folder=run/(country+'-'+str(level))
    w=folder/'w'
    w.mkdir(parents=True)
    (w/'RA2MD.INI').write_text(f"""[Video]
ScreenWidth=800
ScreenHeight=600
AllowHiResModes=yes
[MultiPlayer]
Side={country}
SideEx=-1
GameMode={mode}
[Skirmish]
GameMode={mode}
ScenIndex={map_index}
TechLevel={level}
GameSpeed=2
Credits=10000
UnitCount=10
Slot01=4,{i},-2
Slot02=1,-2,-2
CratesAppear=no
""")
    orders=['10 capcheck show',f'30 deploy {mcv}','110 capcheck probe']
    for t,item in [(130,power),(200,refinery),(270,barracks),(340,troop)]:
        orders.append(f'{t} capcheck build {item}')
    orders+=['420 capcheck probe']
    if (level>=3 or mode==12) and mode!=7: orders+=['460 capcheck build '+power,'540 capcheck build '+factory]
    orders += [f'{frame} capcheck show' for frame in range(620,end-35,350)]
    orders += [f'{end-20} capcheck probe']
    if mode==7:
        # A disabled purchase should be refused before a queue or charge.
        yard=['GAYARD','NAYARD','YAYARD','FAYARD'][i//3]
        orders += ['460 capcheck build '+factory,'540 capcheck build '+yard]
        orders.sort(key=lambda order:int(order.split()[0]))
    if mode==12:
        # Read-only observations. Never move a unit, inject a ship or create a team.
        sea,transport=[('DEST','LCRF'),('SUB','SAPC'),('SLED','YHVR'),('SWORD','SEAT')][i//3]
        orders += ['11 list',f'12 zonemap 1 1 240 240 {mcv}']
        for t in range(620,end-35,150):
            orders += [f'{t+1} units {sea}',f'{t+2} units {transport}',f'{t+3} list']
        if guarded:
            # Buy human defensive structures normally. Foehn can win with
            # amphibious Jackals before its first transport would be ready.
            defence=('GAPILL','NALASR','YAGGUN','FASONI')[i//3]
            orders += [f'{t} capcheck build {defence}' for t in (720,850,980,1110)]
        if landing_trace:
            tank='ETNK MTNK KTNK HTNK JTNK CTNK LTNK QTNK STNK CYCL DRACO ROACH'.split()[i]
            for t in range(620,end-35,150):
                orders += [f'{t+4} teams Beachhead',f'{t+5} units {tank}']
        # Include a few ship and dock prerequisite checks after startup.
        for t in (3200,6500,12000,18000,24000,30000):
            if t<end-35: orders.append(f'{t+6} capcheck probe')
        orders.sort(key=lambda order:int(order.split()[0]))
    if production_orders is not None:
        assert mode==1 and not (landing_trace or guarded or save_at) and end>650
        orders=[o for o in orders if int(o.split()[0])<=460]
        orders.extend(production_orders)
        if relocate is not None:
            # Real move and deploy commands for a coastal start. The unit has
            # to drive there itself. No grants, teleporting or map overrides.
            dx,dy,delay=relocate
            assert end>650+delay
            orders=[orders[0], '11 list', f'12 move {mcv} {dx} {dy}', f'{delay+20} units {mcv}']+[
                f'{int(t)+delay} {cmd}' for t,cmd in (order.split(' ',1) for order in orders[1:])]
        orders.extend([f'{end-20} capcheck probe'])
        orders.sort(key=lambda order:int(order.split()[0]))
    assert len(orders)<2048
    (folder/'orders').write_text('; '.join(orders))
    script = folder/'play.script'
    script.write_text('d1+2600 click @ctl=1667\nd2+2300 click @ctl=1401\nd3+2700 click @ctl=1559\n5 move 325 375\n%d quit\n'%end)
    env=dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin',HOME=str(folder),TMPDIR=str(folder),
        RA2_NATIVE_SETTINGS=str(folder/'settings'),RA2_NATIVE_NO_RELAUNCH='1',SDL_AUDIO_DRIVER='dummy',
        RA2_NATIVE_IPX_PORT=str(first_port+i*16),RA2_NATIVE_TEST_LAN_LOOPBACK='1',SDL_VIDEO_DRIVER='dummy',
        RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_UNCAPPED='1',RA2_NATIVE_IGNORE_FOCUS='1',
        RA2_NATIVE_SOAK='100', RA2_NATIVE_SOAK_SEED='1',RA2_NATIVE_SOAK_SPEED='0',RA2_NATIVE_SCRIPT_AS_USER='1',
        MO_ERA_LOG='1',MO_TEST_RENDER_BATCH='1',RA2_NATIVE_ORDERS='; '.join(orders),RA2_NATIVE_CRASH_TRACE='1')
    if save_at:
        env.update(MO_SAVE_LOG='1',RA2_NATIVE_SOAK='1',RA2_NATIVE_SAVE_AT=f'{save_at},BOARD.SAV')
    start=time.monotonic()
    cmd=[HERE/slot/'probe','--data-dir',app/'Resources/Game','--write-dir='+str(w),
         '--input-script='+str(script),'--game-args=-noaudio -CD.','--run-to=never',f'--run-seconds={seconds}']
    # The requested quit tick can be beyond the natural end of a game.
    # Stop only this child once its real match ends and it returns to the menu.
    defeat=False
    with (folder/'run.log').open('w') as out, (folder/'run.log').open(errors='replace') as trace:
        with subprocess.Popen(cmd,cwd=folder,env=env,stdout=out,stderr=subprocess.STDOUT) as proc:
            try:
                while proc.poll() is None:
                    records=trace.read()
                    if '0:<human player> defeated' in records:
                        defeat=True
                    if defeat and 'host: layout: menu' in records:
                        proc.terminate()
                        proc.wait(timeout=12)
                        break
                    # The game owns its run timer. Allow time for host setup and teardown.
                    if time.monotonic()-start>seconds+38: raise TimeoutError(folder.name)
                    time.sleep(.25)
            finally:
                if proc.poll() is None:proc.kill()
    log=(folder/'run.log').read_text(errors='replace')
    states=' '.join(s for s in log.splitlines() if s.startswith(f'audit-state {end-20} '))
    print(f"{folder.name} {proc.returncode} {time.monotonic()-start:.2f}s {log.count('audit-check ')} checks {log.count('placed 1')} placed {states}",flush=True)
    if save_at and f'harness-save: frame {save_at}: saved BOARD.SAV' not in log:return False
    return proc.returncode==0 and 'host: quitting' in log and (f'audit-state {end-20} ' in log or defeat)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--mode',type=int,default=1,choices=(1,7,9,12))
    parser.add_argument('--map-index',type=int)
    parser.add_argument('--end',type=int,default=2200)
    parser.add_argument('--seconds',type=int,default=180,
                        help='game timeout in seconds (default 180), plus 38 seconds host grace')
    parser.add_argument('--level',type=int,nargs='+',default=[2],choices=range(2,11))
    parser.add_argument('--save-at',type=int,help='Capture an actual save after the opening and trace every simulation tick')
    parser.add_argument('--guarded',action='store_true',help='Buy four early defensive structures for the Islands test player')
    parser.add_argument('--landing-trace',action='store_true',help='Observe live landing teams and armour every 150 ticks')
    parser.add_argument('--sides',type=int,nargs='+',default=list(range(12)),choices=range(12))
    parser.add_argument('--jobs',type=int,default=2,choices=(1,2))
    parser.add_argument('--slot',default='.',type=slot_name)
    args=parser.parse_args()
    if args.save_at and not 1150<=args.save_at<args.end:
        parser.error('Choose a save inside the game after all setup purchases')
    if args.mode!=12 and (args.guarded or args.landing_trace):parser.error('Landing diagnostics require Islands mode')
    if args.seconds<1:parser.error('--seconds must be positive')
    assert args.end>=650
    meta=json.loads((HERE/args.slot/'build.json').read_text())
    assert digest(HERE/args.slot/'probe')==meta['probe']
    app=contents(meta.get('stage','dev2'))
    assert digest(app/'MacOS/MentalOmega')==meta.get('reference',meta.get('dev2'))
    run=Path(tempfile.mkdtemp(dir=HERE,prefix='test-'))
    print(run,flush=True)
    meta['args']=vars(args)
    (run/'meta.json').write_text(json.dumps(meta,indent=2))
    jobs=[(i,l) for l in args.level for i in args.sides]
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results=list(pool.map(lambda x:run_one(run,*x,args.end,app,args.mode,args.slot,args.map_index,args.seconds,args.landing_trace,args.guarded,args.save_at),jobs))
    if not all(results):raise SystemExit('One or more runs did not reach the end')
if __name__=='__main__':main()
