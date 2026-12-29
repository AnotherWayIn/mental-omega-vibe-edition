# SPDX-License-Identifier: GPL-3.0-or-later
"""Confirm that unsupported pregame configurations fail before sending any game data."""
from pathlib import Path
import configparser,os,subprocess,tempfile
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parent
app=root.parents[1]/'Mental Omega Native.app/Contents'
binary=Path(os.environ.get('MO_BINARY',app/'MacOS/MentalOmega')).resolve()
data=Path(os.environ.get('MO_DATA',app/'Resources/Game')).resolve()
source=root.parents[1]/'Mental Omega/Tests/One'
folder=Path(tempfile.mkdtemp(prefix='spawn-invalid-',dir=root))
print(folder,flush=True)
def check(case):
    name,section,entry,value=case
    d=folder/name
    d.mkdir()
    cfg=configparser.ConfigParser(interpolation=None)
    cfg.optionxform=str
    cfg.read(source/'spawn.ini')
    cfg['Settings']['Port']='37201'
    cfg['Other1']['Port']='14599'
    cfg['Tunnel']['Ip']='127.0.0.1'
    cfg['Tunnel']['Port']='50000'
    cfg[section][entry]=value
    with (d/'spawn.ini').open('w') as f: cfg.write(f,space_around_delimiters=False)
    (d/'spawnmap.ini').write_bytes((source/'spawnmap.ini').read_bytes())
    env=dict(os.environ,HOME=str(d),SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy',
        RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_CRASH_TRACE='1',
        RA2_NATIVE_NET_LOG='1',MO_SPAWN_DIR=str(d),MO_CNCNET_PAIR='127.0.0.1:50000:37201:14599')
    cmd=[binary,'--data-dir',data,'--write-dir='+str(d),'--run-to=never',
         '--run-seconds=55','--game-args=-noaudio -CD.']
    with (d/'run.log').open('w') as log:
        subprocess.run(cmd,env=env,cwd='/',stdout=log,stderr=subprocess.STDOUT,timeout=80)
    s=(d/'run.log').read_text(errors='replace')
    assert 'mo-spawn: unsupported or invalid two-player handoff' in s,name
    assert all(x not in s for x in ['net: relay send','scenario: starting','signal ','unrecovered']),name
    print('PASS rejected',name,flush=True)
with ThreadPoolExecutor(max_workers=2) as pool:
    list(pool.map(check,[('slot-mismatch','Other1','Port','47987'),('spectator','Other1','IsSpectator','Yes'),
                         ('missing-waypoint','SpawnLocations','Multi1','6'),('unsupported-protocol','Settings','Protocol','0'),
                         ('different-map-name','Settings','Scenario','custom.map'),('extra-players','Settings','PlayerCount','4')]))
