# SPDX-License-Identifier: GPL-3.0-or-later
"""Run a private relay match, or test the Tailscale transport over local UDP only.

--tailscale-loopback uses two local sockets; no relay lookup or reservation.
--host-app supplies both the local executable and data for a loopback run.
--guest-app selects a second app for the guest. Otherwise it uses the host app.
--guest-first enters Network on Bravo before Alpha opens its lobby.
--mixed-displays pairs a classic 800x600 host with a 1440x900 modern guest.
"""
from pathlib import Path
import argparse,os,re,sys,subprocess,json,urllib.request,datetime,time
import hashlib,signal,struct,tempfile
from contextlib import nullcontext
from loopback_conditions import delayed_match
from loopback_inputs import sync_loopback_inputs
from vibe39.game_session import one_match
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'yr/tests'))
import yr_lan_pair as pair
address='149.28.164.124:50000'
def reserve(full=False):
    listing=subprocess.check_output(['/usr/bin/curl','-fsSL','--max-time','15','https://cncnet.org/master-list'],text=True)
    servers=[line.split(';') for line in listing.splitlines()[1:]]
    if not any(x[0]==address and len(x)>=11 and x[7]=='2' and x[10]=='2' and x[4]=='0' and int(x[6])-int(x[5])>=2 for x in servers):raise RuntimeError('Relay unavailable')
    with urllib.request.urlopen('http://'+address+'/request?clients=2',timeout=10) as response:
        ports=json.loads(response.read(128))
    if len(ports)!=2 or not all(type(i)==int and -2**31<=i<2**31 for i in ports):raise ValueError('Invalid server response')
    original=ports
    ports=[i&65535 for i in ports]
    if not all(ports) or ports[0]==ports[1]:raise ValueError('Invalid relay IDs')
    return original if full else ports

def loopback_scripts(guest_first,pings=False,mixed_displays=False,era=None):
    def in_game(frame,body):
        # Use actual key events to open the chat line, edit and submit it.
        keys=['Return']+['Space' if ch==' ' else ch for ch in body]+['x','Backspace','Return']
        return [f'{frame+5*i} key {key}' for i,key in enumerate(keys)]
    # Match the controls used by yr_choose_map.py. The map dialog is fourth,
    # so chat and start on the returning host screen use dialog five.
    attacks=['670 keydown Left_Alt','675 click 316 300','686 keyup Left_Alt',
             '695 dump','830 key Space','839 dump',
             '1150 keydown Left_Alt','1157 rclick 348 300','1172 keyup Left_Alt','1182 dump']
    defend_at='614 434' if mixed_displays else '314 300'
    defenses=['716 key Space','726 dump','780 keydown Left_Shift','781 keydown Left_Alt',
              '786 click '+defend_at,'800 keyup Left_Alt','801 keyup Left_Shift',
              '812 dump','1206 key Space','1218 dump']
    def host(frames):
        era_click=[f'd5+8000 click {661+15*(era-2)} 424'] if era else []
        return (['s1+1500 click '+pair.NETWORK,
                 'd2+4000 click '+pair.NEW,'d3+4500 click @ctl=1450',
                 # Network updates can keep repainting this list. Waiting for
                 # 250 ms of zero repaint activity can stall a scripted click.
                 'd4+6000 click @ctl=1363','d4+8000 click @ctl=1733',*era_click,
                 'd5+34000 click '+pair.CHAT]+pair.typed('d5',34500,'alphachat')+
                ['d5+64000 click '+pair.START]+in_game(160,'alpha ready 7')+['555 dump']+
                (attacks if pings else [])+[f'{frames} quit'])
    def guest():
        wait=41000 if guest_first else 27000
        # The dummy display may constrain the initial window to its desktop.
        resize=['100 window 1440 900','140 mapcheck'] if mixed_displays else []
        return (['s1+1500 click '+pair.NETWORK,f'd2+{wait} move '+pair.GAME_ROW,
                 f'd2+{wait+500} click '+pair.GAME_ROW,f'd2+{wait+2000} click '+pair.JOIN,
                 'd3+8000 click '+pair.CHAT]+pair.typed('d3',8500,'bravochat')+
                ['d3+20000 click '+pair.START]+resize+in_game(420,'bravo ready 8')+['555 dump']+
                (defenses if pings else []))
    return host,guest

def verify_chat(folder,trace,size=(800,600)):
    # Get_Message(id) returns only the first matching label. A second
    # player can be drawn with a color outside the range of the label
    # probe, or use a duplicate ID. Verify the actual pixels too. These
    # masks come from both clients in loopback-20261220-110710-349069,
    # with both messages confirmed independently by the text probe.
    expected=[
        ('Alpha:alpha ready 7',2,'1cf762660e36917538249e48a6558e0d2077962f8d82dad63fa2f58718d45037'),
        ('Bravo:bravo ready 8',21,'1a4c69e551734146d69412951c795038e6245c7246afb4f40d6ecdcd50a8b229')]
    b=(folder/'chat.1.bmp').read_bytes()
    offset=struct.unpack_from('<I',b,10)[0]
    width,height=size
    assert b[:2]==b'BM' and struct.unpack_from('<iiHHI',b,18)==(width,height,1,24,0)
    stride=(width*3+3)&~3
    assert len(b)>=offset+stride*height
    assert re.search(r'^harness-chat frame (515|545|590) edit 0 messages 2$',trace,re.M)
    for label,top,fingerprint in expected:
        mask=bytearray()
        for y in range(top,top+15):
            start=offset+(height-1-y)*stride
            for x in range(2,116):
                k=start+3*x
                mask.append(int(any(b[k:k+3])))
        assert hashlib.sha256(mask).hexdigest()==fingerprint,(folder,label)
    print('PASS',folder.name,'displayed both in-game messages, all rendered characters matched')

def verify_process(name,proc,expected,stopped):
    argv=proc.args
    assert argv.count('--data-dir')==1, name
    inputs=Path(argv[0]).resolve(strict=True),Path(argv[argv.index('--data-dir')+1]).resolve(strict=True)
    assert inputs==tuple(p.resolve(strict=True) for p in expected), (name,inputs)
    print(name,'executable',inputs[0],'data',inputs[1],'exit',proc.returncode,flush=True)
    if name=='Alpha':
        assert name not in stopped and proc.returncode==0, 'Host failed to exit normally'
    else:
        # The parent driver closes the guest after the host exits.
        assert proc.returncode==0 or (name in stopped and proc.returncode==-signal.SIGTERM), 'Guest failed'


def verify_loopback(directory,frames,guest_first,endpoints,mixed_displays=False,check_selection=False):
    scenarios=[]
    first_click=[]
    records=[]
    host_port,guest_port=sorted(endpoints)
    for name,remote,screen in [('Alpha',endpoints[host_port],'HostScreen'),('Bravo',endpoints[guest_port],'JoinScreen')]:
        trace=(directory/name/'run.log').read_text(errors='replace')
        assert not re.search(r'mo-sync: state mismatch|mo-recovery mismatch|stopped: time limit|'
                             r'main thread at the time limit|force-end:',trace,re.I), name
        if name=='Alpha':
            assert re.findall(r'^host: (quit requested|quitting)$',trace,re.M)==['quit requested','quitting']
        assert f'net: tailscale send 127.0.0.1:{remote} ' in trace,name
        assert f'net: recv 127.0.0.1:{remote} ' in trace,name
        assert not any(word in trace for word in ('CnCNet v2 private relay','net: broadcast','net: relay send')),name
        assert 'GUI:Lobby' in trace and 'GUI:'+screen in trace,name
        first_click.append(int(re.search(r'input-script: t\d+ event 1025 \(steady (\d+) ms\)',trace)[1]))
        scenario=re.findall(r'^harness-scenario (\S+)',trace,re.M)
        assert len(scenario)==1, (name,scenario)
        scenarios.append(scenario[0].lower())
        if check_selection and name=='Alpha':
            chosen=re.findall(r'^mo-map-use .* file (\S+)$',trace,re.M)
            assert [s.lower() for s in chosen]==scenarios, (chosen,scenarios)
        raw=pair.CRC.findall(trace)
        assert len(raw)>=frames and all(int(k)==i for i,(k,_) in enumerate(raw)),(name,len(raw),frames)
        records.append(raw[:frames])
        assert re.search(r'^harness-go [1-9]\d* units',trace,re.M),name
        wide=mixed_displays and name=='Bravo'
        if mixed_displays:
            mode=('1440x900 points, play 1398x900, sidebar 720 rows, modern' if wide else
                  '800x600 points, play 800x600, sidebar 600 rows, classic')
            assert 'mo-display: '+mode in trace,(name,mode)
            assert ('map view 1230x868' if wide else 'map view 632x568') in trace,name
            if wide:
                assert 'hd-vehicles: 2x for this game' in trace
                assert 'sidebar 720 of 900 screen rows (interface 1.25x)' in trace
                mapped=re.search(r'^host: mapcheck .*?: (\d+) pixels, largest error ([\d.]+), (\d+) come back',trace,re.M)
                assert mapped and int(mapped[1])>0 and float(mapped[2])<.01 and int(mapped[3])==0
                print('PASS',mapped[1],'tactical points mapped back to the same pixel')
                stats=re.findall(r'^hd-vehicles: renders \d+ .*?shown (\d+), mismatched (\d+);',trace,re.M)
                assert stats and any(int(shown)>0 for shown,_ in stats)
                assert all(int(bad)==0 for _,bad in stats)
                print('PASS 2x vehicle rendering,',len(stats),'samples with no mismatched pixels')
            else:
                assert 'hd vehicles off' in trace
            print('PASS',name,mode)
        verify_chat(directory/name,trace,(1440,900) if wide else (800,600))
    assert records[0]==records[1], 'Consecutive simulation records differ'
    assert scenarios[0]==scenarios[1] and scenarios[0]!='bloodfeudredux.yrm',scenarios
    if guest_first:
        guest_opened=int(re.search(r'^dialog shown #2 .* t(\d+)$',trace,re.M)[1])
        assert first_click[0]>guest_opened>=first_click[1],(first_click,guest_opened)
        print('PASS guest opened Network before host by',first_click[0]-first_click[1],'ms')
    print('PASS loopback UDP only, chosen map',scenarios[0],', lobby, chat, join, accept, start, group orders and',frames,'matching consecutive frames')

def verify_features(directory, outage, pings, frames):
    traces=[(directory/u/'run.log').read_text(errors='replace') for u in ('Alpha','Bravo')]
    if outage:
        checksums=[dict(pair.CRC.findall(t)) for t in traces]
        totals=[]
        for trace in traces:
            # The guest may wait for the closed host after the last shared tick.
            events=re.findall(r'^mo-recovery (paused|verified|resumed) frame (\d+)',trace,re.M)
            assert [kind for kind,tick in events if int(tick)<frames]==['paused','verified','resumed'],events
            paused=re.search(r'^mo-recovery paused frame (\d+) ',trace,re.M)
            common=re.search(r'^mo-recovery verified frame (\d+) crc ([0-9a-f]{8})$',trace,re.M)
            resumed=re.search(r'^mo-recovery resumed frame (\d+) sent (\d+) remote (\d+) of (\d+)$',trace,re.M)
            assert paused and common and resumed and paused.start()<common.start()<resumed.start()
            # FRAMEINFO names the command count *before* the compressed
            # group in this packet. Compare the final total with the other
            # client's actual outbound count, including the recovered group.
            assert int(paused[1])>=860 and paused[1]==resumed[1] and int(resumed[3])>=int(resumed[4])
            totals.append((int(resumed[2]),int(resumed[3])))
            assert all(crc[common[1]]==common[2] for crc in checksums)
            assert int(common[1])<=int(paused[1])
            assert 'mo-recovery mismatch' not in trace
        assert totals[0]==totals[1][::-1],totals
        print('PASS reciprocal sent and received totals',totals)
        print('PASS both clients paused, confirmed a shared frame and resumed with all announced orders')
    if pings:
        signals=[re.findall(r'^mo-ping (send|receive|center) f\d+ kind (\d+) cell (\d+,\d+)$',t,re.M)
                 for t in traces]
        for kind,sender in [('1',0),('2',1),('3',0)]:
            cells=[c for event,k,c in signals[sender] if event=='send' and k==kind]
            assert len(cells)==1,signals
            assert [(event,c) for event,k,c in signals[1-sender] if k==kind]==[
                ('receive',cells[0]),('center',cells[0])],signals
        print('PASS attack, defend and help each received once and centered with Space on the other Mac client')

def installed_inputs(path):
    contents=path.expanduser().resolve(strict=True)/'Contents'
    exe=contents/'MacOS/MentalOmega'
    game=contents/'Resources/Game'
    if not exe.is_file() or not (game/'gamemd.exe').is_file():
        raise ValueError('Expected a complete installed Mac app')
    return exe,game

def run():
    ap=argparse.ArgumentParser(description=__doc__)
    if not __debug__:ap.error('Use Python with assertions enabled')
    ap.add_argument('--tailscale-loopback',action='store_true')
    ap.add_argument('--host-app',type=Path,help='Use one installed Mac app for the host engine and data')
    ap.add_argument('--era',type=int,choices=range(2,11),help='Select a technology cap in the host setup panel and verify both simulations')
    ap.add_argument('--loopback-port',type=int,default=8054,help='Use this port and the next one for this local pair')
    ap.add_argument('--guest-first',action='store_true')
    ap.add_argument('--mixed-displays',action='store_true',help='Classic 800x600 host, modern 1440x900 guest with 125%% sidebar')
    ap.add_argument('--guest-app',type=Path,help='Run Bravo from a second extracted Mac app with its own data')
    ap.add_argument('--reorder-load',action='store_true',help='Send a stale loading update just after the completion packet')
    ap.add_argument('--outage',type=int,default=0,help='Black out both directions for 4–120 seconds during a group order')
    ap.add_argument('--pings',action='store_true',help='Send three map signals and jump to each on the other client')
    ap.add_argument('--simulate-delay', action='store_true',
                    help='Add 32–48 ms per direction and omit every hundredth datagram on loopback')
    opt=ap.parse_args()
    if opt.era and not opt.tailscale_loopback:ap.error('--era requires --tailscale-loopback')
    if opt.outage and (not opt.simulate_delay or not 4<=opt.outage<=120):
        ap.error('--outage needs --simulate-delay and a duration of 4–120 seconds')
    if opt.pings and not opt.tailscale_loopback:ap.error('--pings requires --tailscale-loopback')
    if opt.guest_first and not opt.tailscale_loopback:ap.error('--guest-first requires --tailscale-loopback')
    if opt.host_app and not opt.tailscale_loopback:ap.error('--host-app requires --tailscale-loopback')
    if opt.mixed_displays and not opt.tailscale_loopback:ap.error('--mixed-displays requires --tailscale-loopback')
    if opt.guest_app and not opt.tailscale_loopback:ap.error('--guest-app requires --tailscale-loopback')
    if opt.reorder_load and not opt.simulate_delay:ap.error('--reorder-load requires --simulate-delay')
    if opt.simulate_delay and not opt.tailscale_loopback:ap.error('--simulate-delay requires --tailscale-loopback')
    with (one_match() if opt.tailscale_loopback else nullcontext()):
        return run_match(opt,ap)

def run_match(opt,ap):
    frames=int(os.environ.get('MO_FRAMES','2400'))
    executable=Path(os.environ.get('MO_BINARY',here.parent/'build/mac/yr-native'))
    data=Path(os.environ.get('MO_DATA',here/'Game'))
    if opt.host_app:
        executable,data=installed_inputs(opt.host_app)
    if opt.guest_app:
        guest_exe,guest_data=installed_inputs(opt.guest_app)
    if opt.tailscale_loopback:
        if frames<1500:ap.error('At least 1500 frames are needed for group orders')
        host_port=opt.loopback_port
        if not 1024<=host_port<65535:ap.error('Invalid pair of loopback ports')
        p=[host_port,host_port+1]
        print('Tailscale transport over loopback UDP only, ports',p[0],'and',p[1],flush=True)
    else:
        p=reserve()
        print('Reserved CnCNet Australia slots for this native test',flush=True)
    original=pair.game_process.Popen
    clients={}
    stopped=set()
    startup_timeout=150
    def start(*args,**kw):
        env=kw['env']
        env.pop('MO_TAILSCALE_PAIR',None)
        if opt.tailscale_loopback:
            for key in ('MO_CNCNET_PAIR','MO_TAILSCALE_KEY','MO_SPAWN_DIR','MO_MISSION_ID'):
                env.pop(key,None)
            env['MO_TAILSCALE_PAIR']=f'127.0.0.1:127.0.0.1:{p[0]}:{endpoints[p[0]]}'
            env['MO_NATIVE_ROLE']='host' if p[0]==host_port else 'guest'
            guest=env['MO_NATIVE_ROLE']=='guest'
            folder=directory/('Bravo' if guest else 'Alpha')
            env.update(HOME=str(folder),TMPDIR=str(folder),RA2_NATIVE_SETTINGS=str(folder/'settings'),
                       RA2_NATIVE_NO_RELAUNCH='1')
            if opt.host_app:env['MO_DUMP_MAPS']='1'
            if opt.era:env.update(MO_ERA_LOG='1',MO_LAN_TIMING='1')
            if opt.mixed_displays:
                size='1440x900' if guest else '800x600'
                for key in ('MO_SIDEBAR_SCALE','RA2_NATIVE_ENHANCEMENTS','RA2_NATIVE_WINDOW_ZOOM','RA2_NATIVE_WIDESCREEN'):
                    env.pop(key,None)
                env.update(MO_DISPLAY_MODE='auto' if guest else 'classic',MO_GRAPHICS='modern' if guest else 'classic',
                           RA2_NATIVE_USABLE_POINTS=size,RA2_NATIVE_WINDOW_SIZE=size,RA2_NATIVE_HD_STATS='1')
            if opt.guest_app and guest:
                command=args[0]
                command[0]=str(guest_exe)
                command[command.index('--data-dir')+1]=str(guest_data)
            env['RA2_NATIVE_WINDOW_DUMP']=str(directory/('Alpha' if p[0]==host_port else 'Bravo')/'chat')
            env['RA2_NATIVE_WINDOW_DUMP_MS']='9999999'
            probes='; '.join(f'{i} chat read' for i in (190,255,285,325,450,515,545,590))
            env['RA2_NATIVE_ORDERS']='30 scenario; '+probes+'; '+env['RA2_NATIVE_ORDERS']
        else:
            env['MO_CNCNET_PAIR']=f'{address}:{p[0]}:{p[1]}'
        # Mental Omega's US starting force consists of E1 infantry plus an MCV.
        # The upstream YR test selects tanks, which this ruleset does not spawn.
        env['RA2_NATIVE_ORDERS']=env['RA2_NATIVE_ORDERS'].replace('select * all','select E1 all')
        env['RA2_NATIVE_NET_LOG']='1'
        env['SDL_VIDEO_DRIVER']=env['SDL_AUDIO_DRIVER']='dummy'
        p.reverse()
        if not opt.tailscale_loopback:return original(*args,**kw)
        name='Alpha' if env['MO_NATIVE_ROLE']=='host' else 'Bravo'
        script=directory/name/'input.script'
        fifo=script.with_name('input.pipe')
        os.mkfifo(fifo,0o600)
        command=args[0]
        command[command.index('--input-script='+str(script))]='--input-script='+str(fifo)
        try:
            proc=original(*args,**kw)
        except BaseException:
            fifo.unlink(missing_ok=True)
            raise
        clients[name]=proc,fifo,script
        end=proc.end
        def stop_client(*args,**kwargs):
            if proc.poll() is None:stopped.add(name)
            return end(*args,**kwargs)
        proc.end=stop_client
        if name=='Bravo':
            try:
                sync_loopback_inputs(clients,opt.guest_first,time.monotonic()+startup_timeout)
            except BaseException:
                # The outer pair harness owns Alpha but has not yet received Bravo.
                proc.end()
                raise
        return proc
    old_host,old_guest,old_argv=pair.host_script,pair.guest_script,sys.argv
    if opt.tailscale_loopback:
        # The upstream runner clears its work path. Give it a fresh child
        # inside an isolated directory excluded from source control.
        reports=here/'vibe39/repro'
        reports.mkdir(exist_ok=True)
        directory=Path(tempfile.mkdtemp(dir=reports,prefix='loopback-'))/'match'
    else:
        directory=here/('network-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    print(directory,flush=True)
    if opt.tailscale_loopback:
        hashes={executable:hashlib.sha256(executable.read_bytes()).hexdigest()}
        print('Executable SHA-256',hashes[executable],flush=True)
        if opt.guest_app:
            if guest_exe not in hashes:
                hashes[guest_exe]=hashlib.sha256(guest_exe.read_bytes()).hexdigest()
            print('Guest SHA-256',hashes[guest_exe],flush=True)
    try:
        pair.game_process.Popen=start
        if opt.tailscale_loopback:
            pair.host_script,pair.guest_script=loopback_scripts(opt.guest_first,opt.pings,opt.mixed_displays,opt.era)
        seconds=140+frames//10+opt.outage+(startup_timeout if opt.tailscale_loopback else 0)
        sys.argv=[sys.argv[0],'--binary',str(executable),'--data-dir',str(data),'--work',str(directory),
                  '--frames',str(frames),'--seconds',str(seconds)]
        with (delayed_match(tuple(p),opt.reorder_load,opt.outage) if opt.simulate_delay else nullcontext({p[0]:p[1],p[1]:p[0]})) as endpoints:
            status=pair.main()
    finally:
        for _,fifo,_ in clients.values():fifo.unlink(missing_ok=True)
        pair.game_process.Popen=original
        pair.host_script,pair.guest_script,sys.argv=old_host,old_guest,old_argv
    if status==0 and opt.tailscale_loopback:
        for binary,expected in hashes.items():
            assert hashlib.sha256(binary.read_bytes()).hexdigest()==expected, 'App changed during loopback'
        for name in ('Alpha','Bravo'):
            expected=(guest_exe,guest_data) if name=='Bravo' and opt.guest_app else (executable,data)
            verify_process(name,clients[name][0],expected,stopped)
        verify_loopback(directory,frames,opt.guest_first,endpoints,opt.mixed_displays,bool(opt.host_app))
        if opt.era:
            timing=[]
            for role,name in [('host','Alpha'),('guest','Bravo')]:
                t=(directory/name/'run.log').read_text(errors='replace')
                assert f'mo-era: match {opt.era} mission 0' in t
                houses=re.findall(r'^mo-era: house (\d+) human (\d+) cap (\d+)',t,re.M)
                assert sum(int(h[1]) for h in houses)==2 and {int(h[2]) for h in houses}=={opt.era},houses
                timing.append(re.findall(r'^mo-network: '+role+r' start send (\d+) ahead (\d+)',t,re.M))
            assert len(timing[0])==1 and timing[0]==timing[1],timing
            print('PASS both sides using L',opt.era,'and shared initial timing',timing[0])
        if opt.outage or opt.pings:verify_features(directory,opt.outage,opt.pings,frames)
    return status
if __name__=='__main__':sys.exit(run())
