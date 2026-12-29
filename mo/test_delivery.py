# SPDX-License-Identifier: GPL-3.0-or-later
"""Controlled delayed delivery and self-activating minefield tests."""
from test_powers import play
import re
orders=['75 spawn GACRYOS 8 0', '138 super MotorAmbushSpecial home 5 3','146 units MOTOR','165 units MOTOR','185 units GACRYO','195 units GACRYOS','285 units GACRYO','290 units GACRYOS','295 rects']
t=play('SJUGGER',orders,300)
assert 'mo-power f138 MotorAmbushSpecial' in t and 'mo-arrival f158 MotorAmbushSpecial' in t
assert re.search('mo-delivery MotorAmbushSpecial .*placed 3 ',t)
u=play('SJUGGER',['165 units MOTOR','200 rects'],225,True)
assert u.count('mo-arrival f158 MotorAmbushSpecial')==1 and re.search('mo-delivery MotorAmbushSpecial .*placed 3 ',u)
print('PASS 20-frame arrival, all three units deployed once after reloading')
assert 'mo-power f83 CryomineSpawn' in t and 'mo-arrival f98 CryomineSpawn' in t
assert len(re.findall('mo-delivery CryomineSpawn .*placed 4 ',t))==1
print('PASS one automatic deployment of four mines')
