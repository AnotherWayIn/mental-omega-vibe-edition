# SPDX-License-Identifier: GPL-3.0-or-later
"""Grant a second visible power on a disposable copy to verify two distinct PCX images."""
from test_powers import play,app,folder
from content import data
import subprocess,re
game=folder/'Game'
subprocess.run(['/bin/cp','-cR',app/'Resources/Game',game],check=True)
text=data('SJUGGER.MAP')
key=b'[CASTRF]'
extra=b'SuperWeapons=InstantShelterSpecial'
if key.lower() in text.lower():
    text=re.sub(rb'(?im)^\[CASTRF\]',key+b'\r\n'+extra,text,count=1)
else:
    text+=b'\r\n'+key+b'\r\n'+extra+b'\r\n'
(game/'SJUGGER.MAP').write_bytes(text)

controls = """1 move 316 300
1720 move @tab=1
1732 click @tab=1
1770 move @cameo=MaintenanceSpecial
1862 move 170 80
"""
def verify(t):
    lines=[line for line in t.splitlines() if line.startswith('mo-icon ')]
    print(*lines,sep='\n',flush=True)
    assert any('MaintenanceSpecial minticon.pcx 60 x 48' in line for line in lines)
    assert any('InstantShelterSpecial gbnkicon.pcx 60 x 48' in line for line in lines)
verify(play('SJUGGER',[],1930,game=game,inputs=controls))
print('PASS separate full-color support icons drawn in Juggernaut')
