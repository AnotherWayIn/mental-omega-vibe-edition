# SPDX-License-Identifier: GPL-3.0-or-later
"""Controlled test only. Halve starting riflemen's HP on a disposable map."""
from test_powers import play,app,folder
from content import data
import re,subprocess
game=folder/'Game'
subprocess.run(['/bin/cp','-cR',app/'Resources/Game',game],check=True)
text=data('SJUGGER.MAP')
assert b'USSR House,E2,256,' in text
(game/'SJUGGER.MAP').write_bytes(text.replace(b'USSR House,E2,256,',b'USSR House,E2,128,'))
orders=['100 super WonderDrugsSpecial home 7 5','128 health','142 health','188 health','215 health','222 rects']
t=play('SJUGGER',orders,240,game=game)
assert 'mo-repair f100 REGEN start RegenHealWH E2' in t
pulses=re.findall(r'^mo-repair f(\d+) REGEN E2 id(\d+) hp(\d+)->(\d+)$',t,re.M)
print(len(pulses),'repair pulses',pulses[:3])
assert len(pulses)>2 and all(0<int(hp)-int(old)<=3 for f,uid,old,hp in pulses)
u=play('SJUGGER',['212 health'],240,True,game)
continued=re.findall(r'^mo-repair f(\d+) REGEN E2 id(\d+) hp(\d+)->(\d+)$',u,re.M)
assert continued and continued==[r for r in pulses if int(r[0])>150],continued[:4]
print('PASS same repair cadence and health values after saving while regeneration is active')
print('PASS attached regeneration restored damaged infantry without exceeding the configured rate')
