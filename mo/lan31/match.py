# SPDX-License-Identifier: GPL-3.0-or-later
"""Play a Lost Alley match on loopback using the real lobby and two isolated profiles.

From the checkout, run python3 -B mo/lan31/match.py --lan --app "$MO_TEST_APP"
Use build 31 or later with a dedicated test port range. Both instances
use the LAN transport, including discovery. No relay or live invite is used.
"""
from pathlib import Path
import sys, argparse, re, tempfile, time, hashlib, subprocess, os
here=Path(__file__).resolve().parent
project=here.parents[1]
sys.path.insert(0,str(project/'yr/tests'))
import yr_lan_pair as lan

def config(name):
    return f"""[MultiPlayer]
Handle={lan.handle(name)}
Side={'Europeans' if name=='Alpha' else 'UnitedStates'}
Color={0 if name=='Alpha' else 2}
GameMode=1
[LAN]
GameMode=1
ScenIndex=2
GameSpeed=3
Credits=10000
UnitCount=10
ShortGame=yes
SuperWeaponsAllowed=no
BuildOffAlly=yes
MCVRepacks=yes
CratesAppear=no
Slot01=2,1,0
Slot02=4,3,-2
Slot03=5,4,-2
Slot04=2,-2,-2
Slot05=2,-2,-2
Slot06=2,-2,-2
Slot07=3,-2,-2
"""

def script(host,frames):
    if host:
        menu=['d1+3600 click '+lan.NETWORK, 'd2+3600 click '+lan.NEW,
              'd3+12000 click '+lan.CHAT]+lan.typed('d3',12500,'alphachat')+['d3+36000 click '+lan.START]
    else:
        menu=['d1+3600 click '+lan.NETWORK,'d2+9700 move '+lan.GAME_ROW,
              'd2+10500 click '+lan.GAME_ROW,'d2+12800 click '+lan.JOIN,
              'd3+6000 click '+lan.CHAT]+lan.typed('d3',6600,'bravochat')+['d3+13000 click '+lan.START]
    # Lost Alley assigns random starting positions. Give placement several
    # candidate cells around the starting yard. The GIs can block one or more.
    actions=['120 click @tab=0','144 click @cameo=GAPILE',
             '650 click @tab=0','675 click @cameo=GAPILE','682 move 382 301']
    spots=[(382,301),(145,289),(333,308),(178,294),(267,343),
           (385,255),(157,257),(218,368),(337,280)]
    actions += [f'{690+6*i} click {x} {y}' for i,(x,y) in enumerate(spots)]
    actions += ['747 rclick 330 300','795 click @tab=2','850 click @cameo=E1',
                '965 click @cameo=E1','1050 click @tab=0','1080 click @cameo=GAREFN']
    if host:actions.append(f'{frames} quit')
    else:
        actions=[s.replace('@cameo=E1','@cameo=ENGINEER') for s in actions]
        actions+=['1170 blur','1340 focus','1510 move 0 300','1522 move 799 300','1540 move 360 300']
    return menu+sorted(actions,key=lambda s:int(s.split()[0]))

def orders(host):
    events=['15 scenario','20 list','30 deploy AMCV','90 where GACNST','100 list',
                      '600 list','1150 list','1500 list','1800 list','1900 list',
                      '370 select E1 all','380 go 4 0','754 select E1 all','760 go -5 0','1420 select E1 all',
                      '1480 go 2 4','1690 go 0 -5','1790 go -1 0','1960 go 4 1']
    if not host:
        events+=['110 fire E1 CAOILD','825 fire E1 CAOILD','1350 fire E1 CAOILD',
                 '1530 fire E1 CAOILD','1620 enter ENGINEER CAOILD capture']
    events+=['1700 list','2000 list']
    return '; '.join(sorted(events,key=lambda event:int(event.split()[0])))
def verify(profile,frames):
    logs=[(profile/n/'run.log').read_text(errors='replace') for n in ['Alpha','Bravo']]
    crcs=[dict((int(f),v) for f,v in lan.CRC.findall(s)) for s in logs]
    both=sorted(crcs[0].keys()&crcs[1].keys())
    bad=[t for t in both if crcs[0][t]!=crcs[1][t]]
    print('shared frames',len(both),'last',both[-1:] or None,'first mismatch',bad[:1] or None)
    failures=[]
    if bad or list(profile.glob('*/w/SYNC*.TXT')):failures.append('out of sync')
    for n,s,record in zip(('Alpha','Bravo'),logs,crcs):
        missing=sorted(set(range(frames))-record.keys())
        if missing:failures.append(f'{n} missing {len(missing)} CRCs beginning at {missing[0]}')
        if 'scenario: starting lostalley.yrm' not in s:failures.append(f'{n} wrong scenario')
        if not re.search(r'^harness-list h[01]p GACNST .* @[1-9]\d*,[1-9]\d* ',s,re.M):
            failures.append(f'{n} missing construction yard')
        if not all(re.search(rf'^harness-list h{i} NACNST ',s,re.M) for i in [2,3]):
            failures.append(f'{n} missing Soviet AI')
        if not re.search(r'^harness-order 380 go 4 0: [1-9]',s,re.M):
            failures.append(f'{n} first group move missing')
        if not re.search(r'^harness-list h[01]p GAPILE ',s,re.M):
            failures.append(f'{n} barracks not queued')
        for peer in ('Alpha','Bravo'):
            if f'list text id 1343: [{peer}] {peer.lower()}chat' not in s:
                failures.append(f'{n} missing {peer} chat')
        # The factory's pending object can have coordinates such as 1,1.
        # All four starting positions on Lost Alley are well inside the map.
        placed=bool(re.search(r'^harness-list h[01]p GAPILE .* @[1-9]\d+,[1-9]\d+ ',s,re.M))
        if not placed:failures.append(f'{n} barracks not placed')
        moves=re.findall(r'^harness-go ([1-9]\d*) units',s,re.M)
        dropped=sorted(set(re.findall(r'no point for (\S+)',s)))
        if dropped:failures.append(f'{n} missing click targets {dropped}')
        print(n, 'group moves',len(moves),'barracks placed',placed,'unavailable click targets',dropped)
    if failures:raise RuntimeError('; '.join(failures))
    print('PASS Lost Alley deployment, AI, construction queue, group orders and matching CRCs')

def run():
    parser=argparse.ArgumentParser()
    parser.add_argument('--app',type=Path,default=os.environ.get('MO_TEST_APP') or project.parent/'Mental Omega Vibe Edition.app')
    parser.add_argument('--frames',type=int,default=2200)
    parser.add_argument('--port',type=int,default=29566)
    parser.add_argument('--timeout',type=int,default=405)
    parser.add_argument('--binary',type=Path)
    parser.add_argument('--lan',action='store_true',required=True,help='Use LAN sockets with localhost-only discovery. Requires the app loopback test hook.')
    a=parser.parse_args()
    app=a.app.resolve()/'Contents'
    binary=a.binary.resolve() if a.binary else app/'MacOS/MentalOmega'
    if b'RA2_NATIVE_TEST_LAN_LOOPBACK' not in binary.read_bytes():
        parser.error('--lan needs a binary with RA2_NATIVE_TEST_LAN_LOOPBACK')
    if not 27000<=a.port<=65527:
        parser.error('select a private test range starting at port 27000..65527')
    (here/'repro').mkdir(exist_ok=True)
    profile=Path(tempfile.mkdtemp(dir=here/'repro',prefix='run-'))
    print(profile,flush=True)
    print('sha256',hashlib.sha256(binary.read_bytes()).hexdigest(),flush=True)
    players=[]
    try:
        for i,name in enumerate(['Alpha','Bravo']):
            d=profile/name
            w=d/'w'
            w.mkdir(parents=True)
            (w/'RA2MD.INI').write_text(config(name))
            s=d/'input.script'
            s.write_text('\n'.join(script(i==0,a.frames))+'\n')
            env=dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin',HOME=str(d),TMPDIR=str(d),RA2_NATIVE_SETTINGS=str(d/'settings'),
                     RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_DIALOG_LOG='1',
                     RA2_NATIVE_MSG_LOG='1',RA2_NATIVE_LIST_LOG='1',RA2_NATIVE_CRC_LOG='1',RA2_NATIVE_IPX_PORT=str(a.port),
                     RA2_NATIVE_SCRIPT_AS_USER='1',RA2_NATIVE_ORDERS=orders(i==0),
                     RA2_NATIVE_TEST_LAN_LOOPBACK='1',RA2_NATIVE_FOCUS_PAUSE='1',
                     SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy',RA2_NATIVE_NET_LOG='1')
            cmd=[binary,'--data-dir',app/'Resources/Game','--run-to=never',f'--run-seconds={a.timeout}',
                 '--write-dir='+str(w),'--input-script='+str(s),'--game-args=-noaudio -CD.']
            with (d/'run.log').open('w') as f:players.append(lan.game_process.Popen(cmd,env=env,cwd=d,stdout=f,stderr=subprocess.STDOUT))
            time.sleep(2)
        start=time.monotonic()
        last=0
        while time.monotonic()-start<a.timeout and all(p.poll() is None for p in players):
            time.sleep(2)
            if list(profile.glob('*/w/SYNC*.TXT')):
                time.sleep(3)
                break
            t=lan.frames_logged(profile/'Alpha/run.log')
            if t>=last+300: print('frame',t,flush=True);last=t
            if not t and time.monotonic()-start>115:break
    finally:
        for p in players:
            if p.poll() is None:p.end()
    verify(profile,a.frames)
if __name__=='__main__':run()
