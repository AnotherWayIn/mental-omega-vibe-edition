# SPDX-License-Identifier: GPL-3.0-or-later
"""Controlled native paradrop checks on unchanged campaign terrain.

The harness grants and charges the powers to isolate their dispatch and
landing mechanics. These runs are separate from mission playthroughs.
"""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import tempfile

here = Path(__file__).resolve().parent
app = here.parents[1] / 'Mental Omega Native.app/Contents'

SOVIET = {
    'TankDropSpecial': ('PDPLANE3', 2, ['TNKKIL','HCAN']),
    'RepairDronesSpecial': ('MIGSPY', 2, ['SDRN']),
    'ParaDropSpecial': ('PDPLANE3', 1, ['E2']*8 + ['FLAKT']*4),
    'ReinfoPadSpecial': ('PDPLANE3', 1, ['HTNK','SCAR','DRON','DRON']),
    'AmericanParaDropSpecial': ('PDPLANE3', 1, ['E1']*6 + ['GGI']*4),
    'HijackersSpecial': ('PDPLANE3', 1, ['HIJACKER']*3),
}
PACIFIC = {'ReinfoPadSpecial': ('PDPLANE2', 1, ['KTNK','TENGU','AHMV','AHMV'])}
ORDERS = [
    '75 money', '80 super TankDropSpecial home -135 -84', '90 money',
    '100 super TankDropSpecial home -2 3', '110 money',
    '150 super RepairDronesSpecial home 2 2', '200 super ParaDropSpecial home 4 -2',
    '300 super ReinfoPadSpecial home -4 -5', '400 super AmericanParaDropSpecial home 5 -6',
    '500 super HijackersSpecial home -5 -2', '510 money',
]


def play(binary, game, directory, name, orders, limit, save=False, resume=False):
    f = directory / name
    f.mkdir(exist_ok=True)
    script = f/'play.script'
    script.write_text(f'{limit+10} quit\n')
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(f), TMPDIR=str(f),
               RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_SOAK='100', RA2_NATIVE_MOVIE_SKIP='1',
               RA2_NATIVE_SOAK_SEED='1', RA2_NATIVE_SOAK_END=str(limit), RA2_NATIVE_UNCAPPED='1',
               MO_DIFFICULTY='0', MO_ACTION_LOG='1', MO_AIRLIFT_LOG='1',
               RA2_NATIVE_IGNORE_FOCUS='1', RA2_NATIVE_ORDERS='; '.join(orders),
               RA2_NATIVE_CRASH_TRACE='1', SDL_VIDEO_DRIVER='dummy', SDL_AUDIO_DRIVER='dummy')
    if os.environ.get('MO_TEST_RENDER_BATCH'):
        env['MO_TEST_RENDER_BATCH']='1'
    cmd = [binary, '--data-dir', game, '--write-dir='+str(f/'w'), '--input-script='+str(script),
           '--run-to=soak-end', '--run-seconds=240', '--game-args=-noaudio -CD.']
    if resume:
        cmd.append('--load-save=FLIGHTS.SAV')
    else:
        env['MO_MISSION_ID']=name
    if save:
        env['RA2_NATIVE_SAVE_AT']='325,FLIGHTS.SAV'
    log = f/('resume.log' if resume else 'run.log')
    print(log,flush=True)
    with log.open('w') as stream:
        subprocess.run(cmd,env=env,cwd='/',stdout=stream,stderr=subprocess.STDOUT,timeout=255,check=True)
    trace=log.read_text(errors='replace')
    assert not re.search(r'force-end:|unrecovered|signal \d|crash:',trace,re.I), log
    assert 'soak-end '+name+'.MAP played' in trace, log
    if resume:
        assert 'resume: loaded FLIGHTS.SAV' in trace, log
    return trace


def verify(trace, expected, owner):
    flights = re.findall(r'^mo-flight f(\d+) (\w+) (\d+)/(\d+) (\w+) id(\d+) cargo (\d+) owner (\w+) ',trace,re.M)
    drops = re.findall(r'^mo-airdrop f(\d+) plane (\d+) (\w+) id(\d+) at \d+,\d+ height (\d+) left (\d+)$',trace,re.M)
    landings = re.findall(r'^mo-touchdown f(\d+) (\w+) id(\d+) at \d+,\d+ height 0$',trace,re.M)
    ids=set()
    planes=set()
    for power,(air,count,manifest) in expected.items():
        selected=[f for f in flights if f[1]==power and f[7]==owner]
        assert len(selected)==count,(power,selected)
        for n,(frame,_,index,total,aircraft,pid,size,_) in enumerate(selected,1):
            assert (aircraft,int(index),int(total),int(size))==(air,n,count,len(manifest)),selected
            assert pid not in planes
            planes.add(pid)
            cargo=[drop for drop in drops if drop[1]==pid]
            assert [c[2] for c in cargo]==manifest,(power,pid,cargo)
            for left,(at,_,unit,uid,height,remaining) in enumerate(cargo,1):
                assert int(at)>int(frame) and int(height)>0 and int(remaining)==len(manifest)-left,(pid,unit)
                ground=[int(t) for t,u,i in landings if i==uid and u==unit]
                assert len(ground)==1 and ground[0]>int(at),(power,unit,uid,ground)
                assert uid not in ids
                ids.add(uid)
    print(f'PASS {owner} sent {len(planes)} aircraft and all {len(ids)} passengers landed',flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary',type=Path,nargs='?',default=app/'MacOS/MentalOmega')
    parser.add_argument('--data-dir',type=Path,default=app/'Resources/Game')
    parser.add_argument('--resume',action='store_true',help='Also check an in-flight save and reload')
    args=parser.parse_args()
    binary,game=args.binary.resolve(),args.data_dir.resolve()
    folder=Path(tempfile.mkdtemp(dir=here,prefix='airlift-'))
    print('Executable SHA-256',sha256(binary.read_bytes()).hexdigest(),flush=True)
    t=play(binary,game,folder,'SJUGGER',ORDERS,1550,save=args.resume)
    assert 'mo-flight-rejected f80 TankDropSpecial at 1,1 ready 1 shots 0' in t
    assert re.findall(r'^harness-money (\d+)$',t,re.M)==['90000','90000','87600','84200']
    assert 'mo-airlift f100 TankDropSpecial planes 2' in t
    print('PASS invalid target retained charge, valid two-plane flight paid once',flush=True)
    verify(t,SOVIET,'USSR')
    if args.resume:
        resumed=play(binary,game,folder,'SJUGGER',[],1550,resume=True)
        # Only include the launches and drops that actually preceded the save.
        before='\n'.join(line for line in t.splitlines() if
                         (hit:=re.match(r'^mo-(?:flight|airdrop|touchdown) f(\d+) ',line)) and int(hit[1])<325)
        verify(before+'\n'+resumed,{name:SOVIET[name] for name in list(SOVIET)[:4]},'USSR')
    t=play(binary,game,folder,'ADEMON',['1170 super ReinfoPadSpecial home 4 4'],2100)
    verify(t,PACIFIC,'Pacific')


if __name__=='__main__':
    main()
