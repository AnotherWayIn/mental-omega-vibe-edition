# SPDX-License-Identifier: GPL-3.0-or-later
"""Default-speed combat through the actual mission defeat, including the locked camera."""
import argparse
from pathlib import Path
import plistlib
from types import SimpleNamespace
import sys
sys.dont_write_bytecode=True
import battle
import windowed

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app',type=Path,default=windowed.benchmark.APP)
    parser.add_argument('--verify',type=Path)
    parser.add_argument('--compare',type=Path,default=windowed.baseline('sustained'),
                        help='Build 18 baseline with the full defeat camera and all 1041 ticks')
    args=parser.parse_args()
    battle.END=1160
    battle.CHECKS=(534,604,674,840,1010,1150)
    battle.ORDERS=battle.commands()
    # Retain the original script even though 1150 falls after the defeat.
    battle.CHECKS=battle.CHECKS[:-1]
    battle.PHASES=dict(spawn=(530,540), opening=(540,600), engaged=(610,670),
                       unlocked=(540,802), late=(802,1040), overall=(540,1040), including_spawn=(530,1040))
    profile=SimpleNamespace(app=args.app,normal=True,dummy=False,paced=False)
    version = (windowed.read(args.verify/'config.json')['build'] if args.verify else
               plistlib.loads((args.app/'Contents/Info.plist').read_bytes())['CFBundleVersion'])
    if str(version) in windowed.WORLD_RELEASES:
        sys.path.insert(0, str(windowed.HERE.parent/'vibe39'))
        from normal394 import run
        run(args, profile)
    else:
        battle.verify(args.verify or windowed.launch(profile,battle=battle),args.compare,through_defeat=True)
