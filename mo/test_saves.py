# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise a real MO save, a fresh-process reload, another save and a second reload.

Run with --dialog to exercise both in-game dialogs, or --mission EPEACE
to test the native campaign autosave and a separate manual save. Each test
uses an isolated profile and prints its location on the first line.
Use --load-app to make the first save on the specified source build and
perform all subsequent loads and the second save with a newer app.
"""
import os, re, subprocess, sys, tempfile, argparse, struct
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'tools'))
from original_save_compare import streams
from saves import VERSION
from solo_app import selected_app, verify_inputs

cli=argparse.ArgumentParser(description=__doc__)
if not __debug__:
    cli.error('Run with assertions enabled')
cli.add_argument('--app',type=Path,default=selected_app(),
                 help='Installed app used to create the save')
cli.add_argument('--binary',type=Path,help='Override the app executable')
cli.add_argument('--data',type=Path,help='Override the app game folder')
cli.add_argument('--load-app',type=Path,help='App for the load, re-save and second load when testing an upgrade')
cli.add_argument('--mission',help='Mission picker ID, e.g. EPEACE')
cli.add_argument('--dialog',action='store_true',help='Use skirmish Save Game and Load Game dialogs')
cli.add_argument('--load-dialog',action='store_true',help='Also load from a running skirmish through Options and Load Game')
cli.add_argument('--emp',action='store_true',help='Verify the Dragonfly EMP duration across both skirmish saves')
cli.add_argument('--effects',action='store_true',help='Verify intrinsic and temporary effects across both skirmish saves')
cli.add_argument('--legacy-build',action='store_true',help='Diagnostic for a build before the new layout revision was marked')
cli.add_argument('--old-save',type=Path,help='Also check that an incompatible old preview file cannot enter gameplay')
cli.add_argument('--first-frame',type=int,default=180)
cli.add_argument('--level',type=int,choices=range(2,10),help='Save a capped skirmish and reload it with an unrestricted setup')
cli.add_argument('--islands',action='store_true',help='Use a saved low preference on Casual Encounter and check its L4 shipyard limit')
cli.add_argument('--timeout',type=int,help='Game timeout in seconds for cold runs')
a=cli.parse_args()
app=a.app.resolve()/'Contents'
a.binary=(a.binary or app/'MacOS/MentalOmega').resolve()
a.data=(a.data or app/'Resources/Game').resolve()
if not a.binary.is_file() or not a.data.is_dir():
    cli.error('Supply an installed Vibe Edition bundle with --app, or set --binary and --data')
if a.islands and a.level not in (2,3,4):cli.error('--islands expects --level 2, 3 or 4')
expected_level=4 if a.islands else a.level
assert not (a.mission and a.dialog)
assert not (a.mission and a.level)
assert not a.emp or (not a.mission and not a.dialog and a.first_frame==180)
assert not a.effects or (not a.emp and not a.mission and not a.dialog and a.first_frame==180)
root=Path(tempfile.mkdtemp(prefix='save-roundtrip-',dir=here))
print(root,flush=True)
verify_inputs(a.binary, a.data)
reader=None
if a.load_app:
    import hashlib,plistlib
    reader=a.load_app.resolve(strict=True)/'Contents'
    source=a.binary.resolve(strict=True).parents[1]
    versions=[]
    for label,contents in [('Writer',source),('Reader',reader)]:
        plist=plistlib.loads((contents/'Info.plist').read_bytes())
        exe=contents/'MacOS/MentalOmega'
        assert (contents/'Resources/Game').is_dir() and exe.is_file()
        versions.append(plist['CFBundleVersion'])
        print(label,versions[-1],plist['CFBundleIdentifier'],hashlib.sha256(exe.read_bytes()).hexdigest(),flush=True)
    assert a.binary.resolve()==source/'MacOS/MentalOmega' and a.data.resolve()==source/'Resources/Game'
    assert versions[0]!=versions[1],versions
profile=root/'w'
profile.mkdir()
if a.level:
    scenario='GameMode=12\nScenIndex=365\nSlot01=4,3,-2\nSlot02=1,-2,-2\n' if a.islands else ''
    prefix='[MultiPlayer]\nSide=UnitedStates\nGameMode=12\n' if a.islands else ''
    (profile/'RA2MD.INI').write_text(prefix+f'[Skirmish]\nTechLevel={a.level}\n'+scenario)
version=178328 if a.legacy_build else VERSION
def run(name,script,extra,orders='',save=None,mission=None,folder=profile):
    path=root/(name+'.script')
    path.write_text(script)
    env=dict(os.environ,HOME=str(root),SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy',
             RA2_NATIVE_DIALOG_LOG='1',RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',
             RA2_NATIVE_CRASH_TRACE='1',RA2_NATIVE_ORDERS=orders,RA2_NATIVE_STG_LOG='1',
             RA2_NATIVE_SAVE_INDEX=str(root/(name+'.idx')))
    for key in ['MO_MISSION_ID','MO_CNCNET_PAIR','MO_SPAWN_DIR','RA2_NATIVE_SAVE_AT','RA2_NATIVE_TRAP_CONTINUE',
                'RA2_NATIVE_SCRIPT_AS_USER','RA2_NATIVE_FORCE_END']:
        env.pop(key,None)
    if save:env['RA2_NATIVE_SAVE_AT']=save
    if mission:env.update(MO_MISSION_ID=mission,MO_DIFFICULTY='2')
    if a.emp:env['MO_EMP_LOG']='1'
    if a.effects:env['MO_EFFECT_LOG']='1'
    if a.level:env.update(MO_CONSOLE_LOG='1',MO_ERA_LOG='1')
    if name=='load-dialog' or a.dialog and name=='save':env['RA2_NATIVE_SCRIPT_AS_USER']='1'
    seconds=a.timeout or (95 if name=='save' else 70)
    binary,game=a.binary.resolve(),a.data.resolve()
    env.update(RA2_NATIVE_SETTINGS=str(root/'settings'),TMPDIR=str(root),
               RA2_NATIVE_NO_RELAUNCH='1',RA2_NATIVE_TEST_LAN_LOOPBACK='1')
    if reader:
        if name!='save':
            binary,game=reader/'MacOS/MentalOmega',reader/'Resources/Game'
    cmd=[binary,'--data-dir',game,'--write-dir='+str(folder),
         '--game-args=-noaudio -CD.','--input-script='+str(path),'--run-seconds='+str(seconds),*extra]
    log=root/(name+'.log')
    with log.open('w') as out:
        subprocess.run(cmd,cwd='/',env=env,stdout=out,stderr=subprocess.STDOUT,timeout=seconds+50,check=True)
    text=log.read_text(errors='replace')
    if a.level:
        levels=[int(n) for n in re.findall(r'^mo-economy tick \d+ use \d+ output \d+ level (\d+)',text,re.M)]
        assert levels and levels[-1]==expected_level,(name,levels[-10:])
        if name=='save':
            assert f'mo-era: match {expected_level} mission 0' in text
            if a.islands:
                assert 'scenario: starting i_casualencounter.yrm' in text
                assert re.search('^mo-era: house [0-9]+ human 0 cap 4$',text,re.M)
            settings=profile/'RA2MD.INI'
            s=settings.read_text(encoding='latin1')
            assert f'TechLevel={a.level}' in s
            settings.write_text(s.replace(f'TechLevel={a.level}', 'TechLevel=10'),encoding='latin1')
        if name=='load-dialog':
            assert 10 in levels,(name,levels[:10])
        print('PASS',name,'observed live tech level',levels[-1],flush=True)
    hits=[line[:140] for line in text.splitlines() if re.search(
        r'^swizzle: |^original-save: (?:write: )?(?:no layout for|no original vtable)|stopped: (?:signal|trap|fault)|unrecovered ',line)]
    print(name,'log warnings',len(hits),*hits[:2],flush=True)
    return text,hits

def verify(file):
    assert file.is_file(),str(file)
    streams_by_name=streams(str(file))
    rev=struct.unpack('<I',streams_by_name['Internal Version'])[0]
    assert rev==version,(file.name,hex(rev))
    assert len(streams_by_name['CONTENTS'])>65536
    print('PASS',file.name,'version',hex(rev),'bytes',file.stat().st_size,flush=True)
    return streams_by_name

skirmish='\n'.join((here/'produce.script').read_text().splitlines()[:4])+'\n'
script=skirmish
orders='30 deploy AMCV; 110 list; 111 scenario'
if a.emp:
    orders+='; 115 spawn EDRN; 125 spawn MTNK near EDRN 3 0; 150 fire EDRN MTNK; 175 kill EDRN'
if a.effects:
    orders+='; 115 spawn NATBNKK; 120 spawn ETNK2; 140 spawn MTNK enemy near ETNK2 4 0; 150 fire ETNK2 MTNK; 185 kill ETNK2'
    a.first_frame=210
if a.mission:
    script='1 move 316 300\n'
    orders='20 list; 110 scenario'
    if a.old_save and re.fullmatch(r'[A-Za-z0-9_-]+',a.mission):
        prior=profile/(a.mission+'.sav')
        prior.write_bytes(a.old_save.read_bytes())
if a.dialog:
    # The confirmation dialog pauses the simulation clock. Quit using its UI timer.
    script+='180 key Escape\ns4+1500 click @ctl=1311\ns5+1500 click @ctl=1318\ns5+2000 key t\ns5+2200 key e\ns5+2400 key s\ns5+2600 key t\ns5+3000 click @ctl=1735\ns8+1200 quit\n'
    first,warnings=run('save',script,['--run-to=never'],orders)
    candidates=[p for p in profile.iterdir() if re.fullmatch('SAVE[0-9A-F]{4}\\.SAV',p.name,re.I)]
    assert len(candidates)==1,candidates
    save=candidates[0]
else:
    save=profile/'MOONE.SAV'
    stop=['--run-to=frames','--frames=400'] if a.emp or a.effects else ['--run-to=harness-save']
    first,warnings=run('save',script,stop,orders,str(a.first_frame)+','+save.name,a.mission)
    assert 'harness-save: frame %d: saved %s'%(a.first_frame,save.name) in first
metadata=verify(save)
fields=('Campaign','Scenario Number','GameType','Player House')
if a.dialog:
    title=metadata['Scenario Description'].decode('utf-16-le').rstrip('\0')
    assert title.lower().endswith('test'),title
    assert 'harness-save:' not in first and 'dialog shown #8 ' in first
    print('PASS in-game Save Game dialog wrote typed description',repr(title),flush=True)
def state(text):
    case=re.search(r'^harness-scenario (\S+)',text,re.M)
    if a.mission:
        assert case
        return case.group(1)
    base=re.search(r'^harness-list h\d+p GACNST .*? @(\d+,\d+) ',text,re.M)
    assert base,'Deployed construction yard missing'
    return ('GACNST',base.group(1))
initial=state(first)
def roster(text):
    # Retain side, unit type, health and cell. Ignore addresses, which change
    # every process, and mobile mission objects that move during the opening.
    if a.mission:
        pattern=r'^harness-list (h\d+p? \S+ r6 s\d+ @\d+,\d+) '
    else:
        pattern=r'^harness-list (h\d+p \S+ r\d+ s\d+ @\d+,\d+) '
    return sorted(re.findall(pattern,text,re.M))
original_roster=roster(first)
def check_state(text):
    assert re.search(r'^run-to:\s+milestone frames\s+\+\d+ ms\s+300$',text,re.M)
    assert state(text)==initial
    # The unedited EPEACE opening has fixed structures. Other campaign maps can
    # create or remove buildings in their opening scripts.
    if a.dialog or a.mission and initial.upper()=='EPEACE.MAP':
        current=roster(text)
        assert original_roster and current==original_roster,(len(original_roster),len(current))
        print('PASS restored owner, type, health and position of',len(current),
              'buildings' if a.mission else 'player units and buildings',flush=True)

if a.mission and not a.legacy_build:
    autosave=profile/(Path(initial).stem+'.MO%03X.sav'%(version & 0xffff))
    auto_info=verify(autosave)
    assert all(auto_info[key]==metadata[key] for key in fields)
    if a.old_save and re.fullmatch(r'[A-Za-z0-9_-]+',a.mission):
        assert prior.read_bytes()==a.old_save.read_bytes()
        print('PASS preserved earlier campaign autosave',prior.name,flush=True)
    # Load just the automatically created file in a fresh profile. Re-save it
    # and load again in a clean process independent of the manual save.
    folder=root/'auto'
    folder.mkdir()
    (folder/autosave.name).write_bytes(autosave.read_bytes())
    for label,filename in [('auto-reload',autosave.name),('auto-reload-again','MOAUTO.SAV')]:
        text,errors=run(label,'1 move 316 300\n',['--load-save='+filename,'--run-to=frames','--frames=300'],
                        '15 scenario; 20 list; 290 rects','50,MOAUTO.SAV' if label=='auto-reload' else None,
                        folder=folder)
        warnings+=errors
        assert 'resume: loaded '+filename in text and 'harness-order 290 rects: 1' in text
        assert 'run-to: reached frames' in text
        check_state(text)
        if label=='auto-reload':
            assert 'harness-save: frame 50: saved MOAUTO.SAV' in text
            new_info=verify(folder/'MOAUTO.SAV')
            assert all(new_info[key]==auto_info[key] for key in fields)
        print('PASS',label,filename,initial,'300 frames',flush=True)
if a.old_save:
    # A newer file with an old, incompatible layout must not displace the first valid row.
    old=profile/'MOOLD.SAV'
    old.write_bytes(a.old_save.read_bytes())
    assert struct.unpack('<I',streams(str(old))['Internal Version'])[0]!=version
if a.emp:
    impact=re.search(r'mo-emp f(\d+) EMPBEAMWH MTNK 0 -> 120',first)
    assert impact and 'harness-order 175 kill EDRN: 1' in first
    expires=int(re.search(r'mo-emp recovered f(\d+) MTNK',first)[1])
    assert abs(expires-int(impact[1])-120)<=1
def effects(text,verb):
    rows=re.findall(r'^mo-'+verb+r' effect (\S+) (-?\d+)$',text,re.M)
    assert {'BULLDOGPAINTERWH','NATBNKK'}<=set(dict(rows)),rows
    return rows
if a.effects:
    painted=re.findall(r'^mo-effect f(\d+) (?:apply|refresh) BULLDOGPAINTERWH MTNK ',first,re.M)
    assert painted and 'harness-order 185 kill ETNK2: 1' in first
    expires=int(re.search(r'mo-effect f(\d+) expire BULLDOGPAINTERWH MTNK speed 1 armor 1 ',first)[1])
    assert abs(expires-int(painted[-1])-150)<=1
    saved_effects=effects(first,'save')
if a.dialog or a.load_dialog:
    # Restore into a live game. The temporary light should vanish with its old scenario.
    script=skirmish+'180 key Escape\ns4+1500 click @ctl=1310\ns5+2000 click 300 137\ns5+2600 click @ctl=1039\ns6+3000 move 316 300\n'
    text,errors=run('load-dialog',script,['--run-to=frames','--frames=300'],
                    '155 lights add; 156 lights; 265 lights; 270 list; 280 scenario')
    warnings+=errors
    assert re.findall(r'^harness-lights (\d+)$',text,re.M)==['1','1','0']
    assert 'stg: load object ' in text and 'run-to: reached frames' in text
    assert re.search(r'^stg: open '+re.escape(save.name)+r' -> .* mode 20$',text,re.M)
    assert 'dialog shown #6 ' in text and 'resume: loaded' not in text
    check_state(text)
    print('PASS in-game Load Game dialog, restored',initial,flush=True)
for label in ('reload','reload-again'):
    text,errors=run(label,'1 move 316 300\n',['--load-save='+save.name,'--run-to=frames','--frames=300'],
                    '15 scenario; 20 list; 290 rects','50,MOTWO.SAV' if label=='reload' else None)
    warnings+=errors
    assert 'resume: loaded '+save.name in text and 'harness-order 290 rects: 1' in text and 'run-to: reached frames' in text
    check_state(text)
    print('PASS',label,'300 frames, state',initial,flush=True)
    if a.emp:
        recovered=re.search(r'mo-emp recovered f(\d+) MTNK',text)
        assert recovered and int(recovered[1])==expires
        print('PASS EMP recovery at original frame',recovered[1],flush=True)
    if a.effects:
        assert effects(text,'load')==saved_effects
        expired=re.search(r'mo-effect f(\d+) expire BULLDOGPAINTERWH MTNK speed 1 armor 1 ',text)
        assert expired and int(expired[1])==expires
        print('PASS restored',saved_effects,'and armor returned to normal at frame',expired[1],flush=True)
        if label=='reload':
            saved_effects=effects(text,'save')
    if label=='reload':
        save=profile/'MOTWO.SAV'
        assert 'harness-save: frame 50: saved MOTWO.SAV' in text
        new_info=verify(save)
        assert all(new_info[key]==metadata[key] for key in fields)
if a.old_save:
    text,errors=run('reject','s3+1500 quit\n',['--load-save='+old.name,'--run-to=frames','--frames=20'])
    warnings+=errors
    assert 'resume: loaded' not in text and 'run-to: reached frames' not in text
    assert 'native-save: unreadable or incompatible save revision' in text
    assert 'resume: could not load '+old.name in text and old.read_bytes()==a.old_save.read_bytes()
    print('PASS old version declined before gameplay')
assert not warnings,warnings[:3]
print('PASS save, fresh-process load, re-save and second fresh-process load')
