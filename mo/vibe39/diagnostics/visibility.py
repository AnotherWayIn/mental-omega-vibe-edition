# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise macOS Hide and Unhide on just one disposable menu process."""
import argparse
from pathlib import Path
import subprocess
import tempfile
import time
if __package__:
    from .window_helper import window_helper
else:
    from window_helper import window_helper

HERE = Path(__file__).resolve().parent


def exercise(app):
    root = Path(tempfile.mkdtemp(dir=HERE,prefix='visibility-'))
    print(root,flush=True)
    exe = (app/'Contents/MacOS/MentalOmega').resolve(strict=True)
    w = root/'w'
    w.mkdir()
    script=root/'test.script'
    script.write_text('d1+16500 quit\n')
    env=dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin',HOME=str(root),TMPDIR=str(root),
             SDL_AUDIO_DRIVER='dummy',RA2_NATIVE_SETTINGS=str(root/'settings'),
             RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_LOG_STDERR='1',RA2_NATIVE_WINDOW_SIZE='1152x720',
             RA2_NATIVE_NO_RELAUNCH='1',RA2_NATIVE_TEST_LAN_LOOPBACK='1',RA2_NATIVE_IPX_PORT='49424')
    cmd=[exe,'--data-dir',exe.parents[1]/'Resources/Game','--write-dir='+str(w),
         '--input-script='+str(script),'--game-args=-noaudio -CD.','--run-to=never','--run-seconds=110']
    log=root/'run.log'
    with window_helper() as helper, log.open('w') as out, subprocess.Popen(
            cmd,cwd=root,env=env,stdout=out,stderr=out,start_new_session=True) as game:
        try:
            limit=time.monotonic()+95
            while game.poll() is None:
                if time.monotonic()>limit:raise TimeoutError('Menu did not appear')
                if 'reached menu-settled' in log.read_text(errors='replace'):break
                time.sleep(.12)
            if game.poll() is not None:raise RuntimeError('Game closed before opening the menu')
            pid=str(game.pid)
            subprocess.run([helper,'show',pid,exe],check=True,timeout=5)
            for action in ['hide','unhide']:
                time.sleep(.55)
                subprocess.run([helper,action,pid,exe],check=True,timeout=5)
            print('PASS AppKit confirmed hide and restore on the isolated menu',flush=True)
        finally:
            if game.poll() is None:
                game.terminate()
                try:game.wait(timeout=3)
                except subprocess.TimeoutExpired:game.kill()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app',type=Path)
    exercise(parser.parse_args().app)
