# SPDX-License-Identifier: GPL-3.0-or-later
"""Test the native CnCNet handoff using local Windows setup files and two native processes."""
from pathlib import Path
import configparser,os,re,socket,struct,subprocess,tempfile,threading,time
root=Path(__file__).resolve().parent
app=root.parents[1]/'Mental Omega Native.app/Contents'
binary=Path(os.environ.get('MO_BINARY',app/'MacOS/MentalOmega')).resolve()
data=Path(os.environ.get('MO_DATA',app/'Resources/Game')).resolve()
base=root.parents[1]/'Mental Omega/Tests'
folder=Path(tempfile.mkdtemp(prefix='spawn-pair-',dir=root))
print(folder,flush=True)
frames=int(os.environ.get('MO_FRAMES','900'))
assert 350<=frames<=18000
ids=(37612,16277)
done=threading.Event()
live=os.environ.get('MO_TEST_CNCNET')=='1'
if live:
    from pair import reserve,address
    slots=reserve(full=True)
    ids=tuple(n&65535 for n in slots)
    for who in ('One','Two'):(folder/who).mkdir()
    import secrets
    invitation=f'{slots[0]&0xffffffff} {slots[1]&0xffffffff} {1+secrets.randbelow(0x7ffffffe)}\n'
    subprocess.run([root/'test_direct',data/'actionreaction.yrm',folder/'One',folder/'Two'],check=True,input=invitation,text=True)
    ip,port=address.split(':')
    print("Using freshly reserved CnCNet Australia slots",flush=True)
else:
    ip='127.0.0.1'
    relay=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    relay.bind((ip,0))
    relay.settimeout(.2)
    port=relay.getsockname()[1]
counts=[0,0]
def forward():
    peers={}
    while not done.is_set():
        try: packet,addr=relay.recvfrom(1500)
        except socket.timeout:continue
        if len(packet)<=4:continue
        src,dst=struct.unpack('!HH',packet[:4])
        if (src,dst) not in (ids,ids[::-1]):continue
        peers[src]=addr
        if dst in peers:
            relay.sendto(packet,peers[dst])
            counts[ids.index(src)]+=1
thread=threading.Thread(target=forward,daemon=True)
if not live:thread.start()
combat=os.environ.get('MO_TEST_ARES')=='1'
def orders(ix):
    if not combat:return '100 list; 200 hunt; 300 rects'
    # Create the same units at the same cells on both machines. Only the
    # owner queues the actual attack. The peer must receive it over the wire.
    def create(f,kind,x,y):
        role,dx,dy=('enemy near SMCV',76,-16) if ix else ('near AMCV',0,0)
        return f'{f} spawn {kind} {role} {x+dx} {y+dy}'
    both=['100 list',create(105,'EDRN',4,3),create(115,'MTNK',7,3),
          '250 kill EDRN','300 rects',create(400,'SIEG',4,3),'555 kill SIEG','700 rects']
    if not ix:both+=['150 fire EDRN MTNK','440 fire SIEG MTNK']
    if frames>=4500:
        for step in range(8):
            when=800+step*390
            dx,dy=[(3,0),(0,3),(-3,0),(0,-3)][step%4]
            both.extend([f'{when} select E{ix+1} all',f'{when+50} go {dx} {dy}',f'{when+210} go {-dx} {-dy}'])
        both.extend([f'3960 select E{ix+1} all','4000 hunt'])
    return '; '.join(sorted(both,key=lambda s:int(s.split()[0])))
runs=[]
try:
    for ix,name in enumerate(['One','Two']):
        d=folder/name
        local,other=ids[ix],ids[1-ix]
        if not live:
            d.mkdir()
            cfg=configparser.ConfigParser(interpolation=None)
            cfg.optionxform=str
            cfg.read(base/name/'spawn.ini')
            cfg['Settings']['Port']=str(local)
            cfg['Other1']['Port']=str(other)
            cfg['Tunnel']['Ip']=ip
            cfg['Tunnel']['Port']=str(port)
            with (d/'spawn.ini').open('w') as f: cfg.write(f,space_around_delimiters=False)
            (d/'spawnmap.ini').write_bytes((base/name/'spawnmap.ini').read_bytes())
        script=d/'play.script'
        script.write_text(f'{frames+ix*2} quit\n')
        env=dict(os.environ,HOME=str(d),SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy',
            RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_CRASH_TRACE='1',
            RA2_NATIVE_NET_LOG='1',RA2_NATIVE_CRC_LOG='1',MO_SPAWN_DIR=str(d),
            MO_CNCNET_PAIR=f'{ip}:{port}:{local}:{other}',
            RA2_NATIVE_ORDERS=orders(ix),MO_EMP_LOG='1',MO_EFFECT_LOG='1')
        cmd=[binary,'--data-dir',data,'--write-dir='+str(d),'--input-script='+str(script),
            '--run-to=never','--run-seconds='+str(40+frames//15),'--game-args=-noaudio -CD.']
        with (d/'run.log').open('w') as log:
            runs.append(subprocess.Popen(cmd,env=env,cwd='/',stdout=log,stderr=subprocess.STDOUT))
    for p in runs:p.wait(timeout=65+frames//15)
finally:
    for p in runs:
        if p.poll() is None:p.terminate()
    done.set()
    if not live:
        thread.join(2)
        relay.close()
        print('UDP datagrams forwarded',counts)
logs=[(folder/n/'run.log').read_text(errors='replace') for n in ['One','Two']]
crc=[]
for s in logs:
    print('\n'.join(l for l in s.splitlines() if l.startswith(('mo-spawn','harness-order','scenario: starting','signal '))))
    crc.append({int(i):v for i,v in re.findall(r'^crc (\d+) ([0-9a-f]{8})$',s,re.M)})
common=sorted(set(crc[0]) & set(crc[1]))
bad=[i for i in common if crc[0][i]!=crc[1][i]]
print('Shared frames',len(common),'mismatches',len(bad),'first',bad[:4])
if not live:assert min(counts)>10
for i,s in enumerate(logs):
    assert 'mo-spawn: local side %d color %d'%(i*3,i) in s
    assert 'starts 0/1, seed 908, rate 4 ahead 24' in s and 'mo-spawn: post-generation roll 58306' in s
    assert 'scenario: starting spawnmap.ini' in s
    assert ('harness-list h0p AMCV r1 s2000 @110,64 ' if i==0 else 'harness-list h1p SMCV r1 s2000 @34,80 ') in s
    assert 'net: recv '+ip+':' in s and 'net: relay send '+ip+':' in s
    if not combat:assert 'harness-order 200 hunt:' in s
    assert 'harness-order 300 rects: 1' in s and 'signal ' not in s
assert len(common)>=frames and common[:frames]==list(range(frames)) and not bad
if combat:
    def activity(trace):
        return [l for l in trace.splitlines() if l.startswith(('mo-emp ','mo-effect ')) and 'MTNK' in l]
    a,b=map(activity,logs)
    print(*a[:12],sep='\n')
    assert a and a==b
    assert any('recovered' in l for l in a) and any('expire SIEGFRIEDWH' in l for l in a)
    assert 'harness-fire ' in logs[0] and 'harness-fire ' not in logs[1]
    if frames>=4500:
        for trace in logs:
            assert len(re.findall(r'^harness-go [1-9]\d* units',trace,re.M))==16
            assert re.search(r'harness-order 4000 hunt: [1-9]',trace)
        print('PASS 16 group moves and hunt by both players')
    print('PASS identical EMP and attached effect histories across peers, only One sent attack commands')
print('PASS two native clients started from supplied 3.3.6 Windows spawn fixtures with matching checksums')
