# SPDX-License-Identifier: GPL-3.0-or-later
"""Pair the exact current Scene::after with trial functions, no SDL or game.

python3 -B terrain_trial/check_stamps.py
python3 -B terrain_trial/check_stamps.py --sanitize
python3 -B terrain_trial/check_stamps.py --timing
"""
import argparse
from pathlib import Path
import subprocess
import tempfile

import stamps


HERE=Path(__file__).resolve().parent
SDL=HERE.parents[2]/'platform/sdl'


def fixture():
    text=(SDL/'mo_world.hpp').read_text()
    # Allow repeated independent checks once the preferred path is included.
    if text.count(stamps.COMPACT)==1:
        text=text.replace(stamps.COMPACT,stamps.ROW)
    head='    void after() {'
    tail='    // Carry material alongside color'
    assert text.count(head)==text.count(tail)==1
    # Two additional methods share the original Scene storage and helpers.
    # Omit the unrelated SDL texture upload routines from the fixture.
    code=text[:text.index(tail)]
    for variant in ('direct','special','compact'):
        s=stamps.transform(text,variant)
        code+=s[s.index(head):s.index(tail)].replace(head,'    void '+variant+'() {')
    code+='\n};\n}\n'
    return code+(HERE/'stamps_fixture.cpp').read_text()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--sanitize',action='store_true')
    mode.add_argument('--timing',action='store_true')
    args=parser.parse_args()
    flags=['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer',
           '-fno-sanitize-recover=all'] if args.sanitize else ['-O3']
    with tempfile.TemporaryDirectory(dir=HERE) as d:
        out=Path(d)/'stamps'
        subprocess.run(['c++','-std=c++17','-Wno-pragma-once-outside-header','-I',SDL,
                        *flags,'-x','c++','-','-o',out],input=fixture(),text=True,check=True)
        subprocess.run([out,'time' if args.timing else 'check'],check=True)
