# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the packaged single-player regressions and retain per-test reports.

Optionally pass --old-menu and --old-mission with incompatible save files.
The save tests copy these into throwaway profiles before exercising the UI.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import os
import subprocess
import sys
import tempfile
from solo_app import has_receipt, saved_games, selected_app
from vibe39.game_session import one_match

here = Path(__file__).resolve().parent

@one_match()
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, default=selected_app(),
                        help='Use this bundle for every executable, mission and rules file')
    parser.add_argument('--old-menu', type=Path)
    parser.add_argument('--old-mission', type=Path)
    parser.add_argument('--workers',type=int,default=1)
    args = parser.parse_args()
    if not __debug__ or args.workers < 1:
        parser.error('Use Python with assertions enabled and at least one worker')
    bundle = args.app.expanduser().resolve(strict=True)
    exe = bundle/'Contents/MacOS/MentalOmega'
    verify = ['/usr/bin/codesign','--verify','--strict','--deep',bundle]
    subprocess.run(verify,check=True)
    digest = sha256(exe.read_bytes()).hexdigest()
    reports = Path(tempfile.mkdtemp(dir=here,prefix='solo-'))
    print(reports,flush=True)
    print('App',bundle,flush=True)
    print('Executable SHA-256',digest,flush=True)
    def legacy(path):
        return ['--old-save',str(path.resolve(strict=True))] if path else []
    cases = [
        ('menu','test_saves.py','--dialog','--load-dialog',*legacy(args.old_menu)),
        ('mission','test_saves.py','--mission','EPEACE',*legacy(args.old_mission)),
        ('progression','test_progression.py','--jobs','1','all1','sov1','EPEACE','FNOBODY','AHAMARTIA','FREMNANT'),
        ('emp','test_saves.py','--emp'),
        ('effects','test_saves.py','--effects'),
        ('midmission','test_midmission.py'),
        ('actions','test_campaign_actions.py'),
        ('skirmish','test_skirmish_ai.py'),
        ('delivery','test_superweapons.py',str(exe),'--no-syntax'),
    ]
    env = {k:v for k,v in os.environ.items() if not k.startswith(('MO_','RA2_NATIVE_','PYTHONOPTIMIZE'))}
    env.update(MO_TEST_APP=str(bundle), MO_TEST_SHA256=digest)
    def run(case):
        name,*cmd = case
        path = reports/(name+'.log')
        with path.open('w') as output:
            p = subprocess.run([sys.executable,'-B','-u',*cmd],cwd=here,env=env,
                               stdout=output,stderr=subprocess.STDOUT)
        logs = path.read_text(errors='replace').splitlines()
        ok = (p.returncode==0 and sha256(exe.read_bytes()).hexdigest()==digest
              and has_receipt(logs, digest))
        print('PASS' if ok else 'FAIL',name,flush=True)
        return ok
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(run,cases))
    subprocess.run(verify,check=True)
    if not all(results):
        raise SystemExit(1)
    saved_games(reports, bundle, record=True)
    print('PASS saved-game receipts',flush=True)

if __name__=='__main__':
    main()
