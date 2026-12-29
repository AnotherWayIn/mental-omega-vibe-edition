# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare native match initialization to existing Windows game logs, offline.

Pass a direct-pair output folder (the first line of a test_spawn report).
The reference logs do not record per-frame CRCs. This comparison cannot
establish Windows gameplay sync.
"""
from pathlib import Path
import re,sys
here=Path(__file__).resolve().parent
windows=here.parents[1]/'Mental Omega/Tests'

def compare(folder):
    pairs=[]
    for index,who in enumerate(('One','Two')):
        src=windows/who
        dest=Path(folder)/who
        assert (src/'spawnmap.ini').read_bytes()==(dest/'spawnmap.ini').read_bytes()
        old=(src/'debug/debug.log').read_text(errors='replace')
        new=(dest/'run.log').read_text(errors='replace')
        assert 'Player Count: 2' in old and 'Received FRAMESYNC packet' in old
        seed=int(re.findall('^Seed is ([0-9a-fA-F]+)$',old,re.M)[-1],16)
        roll=int(re.search('Finished unit generation. Random number is (\\d+)',old)[1])
        pts=re.findall(r'Multiplayer start waypoint found at cell (\d+,\d+)',old)
        assert len(pts)>=2 and pts[0]!=pts[1] and set(pts)==set(pts[:2])
        assert 'seed %d,'%seed in new
        for p,point in enumerate(pts[:2]):
            assert 'scenario: start waypoint %d at cell %s'%(p,point) in new
        assert 'mo-spawn: post-generation roll %d\n'%roll in new
        assert re.search(r'harness-list h%dp [AS]MCV .*? @%s '%(index,pts[index]),new)
        pairs.append((seed,roll,pts[:2]))
    assert pairs[0]==pairs[1]
    print('PASS both Windows reference logs and native initializations agree on map bytes, seed %d, post-generation roll %d and start cells %s'%tuple(pairs[0]))
    print('Windows per-frame checksums are unavailable. This comparison covers recorded Windows initialization only.')

if __name__=='__main__':compare(Path(sys.argv[1]))
