# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the bundled ARM64 executable using only the data in its bundle."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess,sys,os,datetime
root=Path(__file__).resolve().parents[1]
runs=root/'private'/('checks-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
runs.mkdir(parents=True)
print(runs,flush=True)
app=root.parent/'Red Alert 2 Native.app'/'Contents'
game=app/'Resources/Game'
binary=app/'MacOS/RA2'
assert binary.is_file()
def check(name):
    if name.startswith(('all','sov')):
        cmd=['ra2/tests/ra2_campaign.py','--replay','ra2/tests/campaign/'+name+'.replay','--side','allied' if name.startswith('all') else 'soviet','--mission',str(int(name[3:]))]
    else:
        cmd=['ra2/tests/ra2_routes.py','--route',name]
    cmd+=['--binary',str(binary),'--data-dir',str(game),'--game-exe',str(game/'game.exe'),'--work',str(runs/name)]
    home=runs/(name+'-home')
    home.mkdir()
    env=dict(os.environ,HOME=str(home),SDL_VIDEO_DRIVER='dummy',SDL_AUDIO_DRIVER='dummy',SDL_RENDER_DRIVER='software',RA2_NATIVE_LAN='0')
    log=runs/(name+'.log')
    with log.open('w') as f:
        rc=subprocess.run([sys.executable,'-B']+cmd,cwd=root,env=env,stdout=f,stderr=subprocess.STDOUT).returncode
    print(name,rc,log.read_text(errors='replace')[-500:],flush=True)
    return rc
with ThreadPoolExecutor(max_workers=3) as pool:
    results=list(pool.map(check,sys.argv[1:] or ['skirmish','production','all01','sov01','audio','save','combat','exit']))
sys.exit(int(any(results)))
