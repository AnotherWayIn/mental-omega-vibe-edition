# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare a real cannon's mission timer and shot across a save boundary.
Only this fixture places extra buildings and grants powers.
"""
import re
from test_powers import play

orders=['50 spawn NAPOWR', '55 spawn NAPOWR', '60 spawn NAPOWR', '65 spawn NAPOWR',
        '70 spawn GATECH', '75 spawn GAMERC', '100 super MercurySpecial home 10 0',
        '136 super BackwarpSpecial home 10 0', '198 rects']
def shots(text,site):
    return [(int(f),event) for f,event in re.findall(r'^mo-cannon f(\d+) '+site+r' (.+)$',text,re.M)]
before=play('SJUGGER',orders,230)
for site,delay in [('GATECH',32),('GAMERC',0)]:
    lines=shots(before,site)
    print(site,lines,flush=True)
    assert len(lines)==2 and lines[0][1]=='charging '+str(delay) and lines[1][1].startswith('fired ')
    assert lines[1][0]-lines[0][0]==delay
    assert 'unresolved' not in before
after=play('SJUGGER',['200 rects'],230,True)
assert 'resume: loaded BLAST.SAV' in after
assert shots(before,'GATECH')[1:]==shots(after,'GATECH')
assert not shots(after,'GAMERC')
chain=re.findall(r'^mo-burst f168 BackwarpP(\d+) BackwarpWeapon(\d+) spread 0.25 count 1 at (.+)$',before,re.M)
assert chain==[(str(i),str(i+1),'146,85') for i in range(1,5)],chain
assert chain==re.findall(r'^mo-burst f168 BackwarpP(\d+) BackwarpWeapon(\d+) spread 0.25 count 1 at (.+)$',after,re.M)
print('PASS four follow-up projectiles stayed on the target through reload')
print('PASS zero-delay and 32-frame cannon fire, saved during charge, same projectile, cell and frame after reload')
