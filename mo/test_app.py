# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the bundled engine with its built-in game input harness and isolated home."""
import os,subprocess,tempfile,hashlib
from pathlib import Path
here=Path(__file__).resolve().parent
app=here.parents[1]/'Mental Omega Native.app'
exe=app/'Contents/MacOS/MentalOmega'
folder=Path(tempfile.mkdtemp(dir=here,prefix='mac-'))
print(folder,flush=True)
digest=hashlib.sha256(exe.read_bytes()).hexdigest()
print('Executable SHA-256',digest,flush=True)
script=folder/'play.script'
script.write_text((here/'produce.script').read_text()+'s3+51000 quit\n')
settings=folder/'Library/Application Support/Mental Omega Native/settings'
settings.parent.mkdir(parents=True)
settings.write_text('fullscreen=0\n')
env=dict(os.environ,HOME=str(folder),MO_DUMP_MAPS='1',RA2_NATIVE_LOG_STDERR='1',RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_WINDOW_DUMP=str(folder/'shots'/'win'),RA2_NATIVE_WINDOW_DUMP_MS='1400',RA2_NATIVE_PROGRESS_LOG='1',RA2_NATIVE_DIALOG_LOG='1',RA2_NATIVE_CRC_LOG='1')
(folder/'shots').mkdir()
for key in ['RA2_GAME_EXE','RA2_DATA_DIR','RA2_NATIVE_SETTINGS','MO_CNCNET_PAIR','WINEPREFIX']:env.pop(key,None)
with (folder/'app.log').open('w') as log:
    rc=subprocess.run([exe,'--input-script='+str(script)],cwd='/',env=env,stdout=log,stderr=subprocess.STDOUT,timeout=105).returncode
text=(folder/'app.log').read_text(errors='replace')
print('Return',rc,'Screens',len(list((folder/'shots').glob('*.bmp'))))
print(text[-540:])
assert rc==0 and str(app/'Contents/Resources/Game') in text
assert 'data_dir='+str(app/'Contents/Resources/Game') in settings.read_text()
gameplay=text.split('scenario: starting ',1)[1]
assert gameplay.count('progress: present')>250 and gameplay.count('event 768 ')>=2
assert gameplay.count('event 1025 ')>=3 and 'host: quitting' in gameplay
assert len(list((folder/'shots').glob('*.bmp')))>=25
subprocess.run(['codesign','--verify','--deep','--strict',app],check=True)

assert hashlib.sha256(exe.read_bytes()).hexdigest()==digest
print('PASS scripted windowed match in signed bundle')
