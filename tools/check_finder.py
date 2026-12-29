# SPDX-License-Identifier: GPL-3.0-or-later
"""Use the app's normal relative game discovery and an isolated macOS user folder."""
import os,subprocess,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
app=root.parent/'Red Alert 2 Native.app'
exe=app/'Contents/MacOS/RA2'
folder=Path(tempfile.mkdtemp(dir=root/'private',prefix='finder-'))
print(folder,flush=True)
script=folder/'menu.script'
script.write_text('s1+3000 click @ctl=1667\ns2+2200 click @ctl=1672\ns3+3000 quit\n')
settings=folder/'Library/Application Support/Red Alert 2 Native/settings'
settings.parent.mkdir(parents=True)
settings.write_text('fullscreen=0\n')
env=dict(os.environ,HOME=str(folder),RA2_NATIVE_LOG_STDERR='1',RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_WINDOW_DUMP=str(folder/'screen'),RA2_NATIVE_WINDOW_DUMP_MS='1100',RA2_NATIVE_LAN='0',SDL_AUDIO_DRIVER='dummy')
for key in ['RA2_GAME_EXE','RA2_DATA_DIR','RA2_NATIVE_SETTINGS']:
    env.pop(key,None)
with (folder/'app.log').open('w') as log:
    rc=subprocess.run([exe,'--input-script='+str(script)],cwd='/',env=env,stdout=log,stderr=subprocess.STDOUT,timeout=70).returncode
print('Returned',rc)
text=(folder/'app.log').read_text(errors='replace')
print(text[-680:])
assert rc==0 and str(app/'Contents/Resources/Game') in text
assert 'data_dir='+str(app/'Contents/Resources/Game') in settings.read_text()
subprocess.run(['codesign','--verify','--deep','--strict',app],check=True)
