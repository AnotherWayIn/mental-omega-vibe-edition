# SPDX-License-Identifier: GPL-3.0-or-later
"""Windowed production checks in disposable skirmishes. No network or live saves."""
import sys,os,re,hashlib,subprocess,tempfile,concurrent.futures
from pathlib import Path
here=Path(__file__).resolve().parent
app=Path(os.environ.get('TEST_APP') or os.environ.get('MO_TEST_APP') or
         here.parents[2]/'Mental Omega Vibe Edition.app').expanduser().resolve()/'Contents'
countries='UnitedStates Europeans Pacific USSR Latin Chinese PsiCorps ScorpionCell Headquaters Guild1 Guild2 Guild3'.split()
assets=['AMCV GAPOWR GAPILE GAREFN GAWEAP E1','SMCV NAPOWR NAHAND NAREFN NAWEAP E2','PCV YAPOWR YABRCK YARIREFN YAWEAP INIT','FMCV FATRAP FABARR FAREFN FAWEAP KNIGHT']
def run(i,mode='live',pages=None):
    country=countries[i]
    mcv,power,barracks,ref,war,troop=assets[i//3].split()
    root=Path(tempfile.mkdtemp(dir=here,prefix=mode+'-'+country+'-'))
    print('start',root,flush=True)
    w=root/'w';w.mkdir()
    (w/'RA2MD.INI').write_text('[Video]\nScreenWidth=800\nScreenHeight=600\nAllowHiResModes=yes\n[MultiPlayer]\nSide='+country+'\nSideEx=-1\n')
    script=root/'input.script'
    controls=['d1+3000 click @ctl=1667','d2+2400 click @ctl=1401','d3+2700 click @ctl=1559','5 move 325 375']
    orders=[f'30 deploy {mcv}',f'110 spawn {power} 4 0',f'118 spawn {power} 1 -4',f'125 spawn {barracks} 0 4',f'140 spawn {power} 5 -5']
    binary=app/'MacOS/MentalOmega'; game=app/'Resources/Game'
    if mode=='live':
        orders += [f'350 spawn {ref} -5 0',f'365 spawn {war} -5 5','380 list']
        controls += f"""170 dump
180 move @cameo={barracks}
190 click @cameo={barracks}
201 move 315 370
223 dump
240 rclick @cameo={barracks}
254 move 315 370
268 dump
278 rclick @cameo={barracks}
294 move 315 370
330 dump
400 move @tab=2
416 click @tab=2
429 move 315 370
448 dump
455 move @cameo={troop}
470 click @cameo={troop}
480 move 315 370
492 dump
501 rclick @cameo={troop}
513 move 315 370
522 dump
534 rclick @cameo={troop}
545 move 315 370
564 dump
580 move @tab=3
590 click @tab=3
605 move 315 370
618 dump
630 move @tab=1
642 click @tab=1
654 move 315 370
666 dump
675 quit""".splitlines()
    else:
        from matrix import setup
        game,binary=setup(i,root,controls,orders,pages)
    script.write_text('\n'.join(controls)+'\n')
    (root/'orders').write_text('; '.join(orders))
    (root/'sha').write_text(hashlib.sha256(binary.read_bytes()).hexdigest())
    env=dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin',HOME=str(root),TMPDIR=str(root),RA2_NATIVE_SETTINGS=str(root/'settings'),
        SDL_AUDIO_DRIVER='dummy',RA2_NATIVE_NO_RELAUNCH='1',RA2_NATIVE_MOVIE_SKIP='1',RA2_NATIVE_UNCAPPED='1',
        RA2_NATIVE_IGNORE_FOCUS='1',RA2_NATIVE_WINDOW_DUMP=str(root/'shot'),RA2_NATIVE_WINDOW_DUMP_MS='9999999',
        RA2_NATIVE_WINDOW_SIZE='1152x720',RA2_NATIVE_USABLE_POINTS='1440x900',MO_GRAPHICS='modern',MO_DISPLAY_MODE='auto',
        MO_CONSOLE_LOG='1',RA2_NATIVE_SCRIPT_AS_USER='1',RA2_NATIVE_SOAK_SPEED='0',RA2_NATIVE_SOAK='25',
        RA2_NATIVE_SOAK_SEED='1',RA2_NATIVE_ORDERS='; '.join(orders),MO_ART_PATH=str(app/'Resources/HDArt'),RA2_NATIVE_CRASH_TRACE='1')
    with (root/'review.log').open('w') as stream:
        res=subprocess.run([binary,'--data-dir',game,'--write-dir='+str(w),'--input-script='+str(script),
            '--game-args=-noaudio -CD.','--run-to=never','--run-seconds=220'],env=env,cwd='/',stdout=stream,stderr=subprocess.STDOUT,timeout=245)
    log=(root/'review.log').read_text(errors='replace')
    print('done',country,root.name,res.returncode,re.findall('^Side=.*',(w/'RA2MD.INI').read_text(),re.M),re.findall('harness-order 30 deploy .*',log),log.count('host: window dump'),log.count('no point for'),flush=True)
    return root
if __name__=='__main__':
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(run,map(int,sys.argv[1:])))
