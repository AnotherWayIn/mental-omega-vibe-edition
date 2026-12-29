# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the Dustdevil order on home territory either side of the L6 cap."""
import argparse
from pathlib import Path
import json
import re
import tempfile

from run import HERE, countries, contents, digest, run_one, slot_name


def verify(root):
    meta=json.loads((root/'meta.json').read_text())
    assert meta['reference_text']==meta['relink_text']
    for side in (3,4,5):
        for level in (5,6):
            name=countries[side]+'-'+str(level)
            log=(root/name/'run.log').read_text(errors='replace')
            assert 'host: quitting' in log and f'mo-era: match {level} mission 0' in log
            assert 'scenario: starting borderorder.yrm' in log
            built=re.findall(r'^audit-build \d+ (\w+) level (\d+) can (\d+) factory (\d+) result (-?\d+) ready (\d+) placed (\d+) paid (-?\d+)',log,re.M)
            assert [row[0] for row in built]==['NAPOWR','NAREFN','NAHAND','E2','NAPOWR','NAPRIS','NAAIR','DUST'], (name,built)
            assert all(v[2:4]==('1','1') and v[5:7]==('1','1') and int(v[7])>0 for v in built[:-1])
            assert 'audit-check 680 1 DUST 6 496 496 496 0' in log, name
            last=built[-1]
            assert last[1]=='6'
            if level==5:
                assert last[2]=='0' and last[5:]==('0','0','0'), (name,last)
            else:
                assert last[2:4]==('1','1') and last[5:7]==('1','1') and int(last[7])>0,(name,last)
                assert re.search(r'^audit-onmap 820 1 DUST 6$',log,re.M), name
            print('PASS',name,'paid',last[-1],'placed',last[-2])


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--slot',type=slot_name,default='v32')
    cli.add_argument('--verify', type=Path)
    args=cli.parse_args()
    if args.verify: verify(args.verify)
    else:
        meta=json.loads((HERE/args.slot/'build.json').read_text())
        app=contents(meta['stage'])
        assert digest(HERE/args.slot/'probe')==meta['probe'] and digest(app/'MacOS/MentalOmega')==meta['reference']
        root=Path(tempfile.mkdtemp(dir=HERE,prefix='airfield-'))
        print(root,flush=True)
        (root/'meta.json').write_text(json.dumps(meta,indent=2))
        for side in (3,4,5):
            for level in (5,6):
                assert run_one(root,side,level,840,app,1,args.slot,first_port=41100,
                               production_orders=['530 capcheck build NAPRIS','610 capcheck build NAAIR',
                                                  '680 capcheck probe','720 capcheck build DUST'])
        verify(root)
