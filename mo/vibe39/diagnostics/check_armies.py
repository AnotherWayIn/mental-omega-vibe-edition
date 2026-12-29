# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect both copies of real, sampled AI rosters in the eight-player LAN test.

Run large_lan.py --check separately for timing, player delivery and chat.
This check describes observed forces, not every order an AI might have made.
"""
from collections import Counter, defaultdict
from configparser import ConfigParser
import argparse
import json
from pathlib import Path
import re
import os

from large_lan import released_pair, trial_pair, HERE, INDEX, MAP, PLAYERS, SIDES, OTHER_SIDES, snapshots
COUNTRIES = ('United States', 'European Alliance', 'Pacific Front',
             'Russia', 'Latin Confederation', 'China',
             'PsiCorps', 'Scorpion Cell', 'Headquarters',
             'Haihead', 'Wings of Coronia', 'Last Bastion')
YARDS = ('GACNST', 'NACNST', 'YACNST', 'FACNST')

ECONOMY = (('GAPILE', 'GAPOWR', 'GAREFN', 'CMIN'),
           ('NAHAND', 'NAPOWR', 'NAREFN', 'HARV'),
           ('YABRCK', 'YAPOWR', 'YARIREFN', 'YMIN'),
           ('FABARR', 'FATRAP', 'FAREFN', 'NMIN'))


def tech_entries(public):
    """Use the offline release guide. Parse only its JSON data, without running scripts."""
    guide = Path(os.environ.get('VIBE_TECH_GUIDE') or public / 'Vibe Edition - Tech Era Guide.html').expanduser()
    if not guide.is_file():
        raise ValueError('Set VIBE_TECH_GUIDE to the local Vibe Edition Tech Era Guide HTML file.')
    _, marker, data = guide.read_text(encoding='utf-8').partition('window.vibeTechReference=')
    if not marker:
        raise ValueError('The selected guide does not contain the tech reference.')
    entries, _ = json.JSONDecoder().raw_decode(data.lstrip())
    if not isinstance(entries, list) or any(
            not isinstance(r, dict) or not {'faction', 'level', 'id', 'supers'} <= r.keys() for r in entries):
        raise ValueError('Unexpected tech reference format.')
    return entries


def parse(path):
    data = defaultdict(dict)
    section = None
    for raw in path.read_bytes().removeprefix(b'\xef\xbb\xbf').decode('latin1').splitlines():
        s = raw.partition(';')[0].strip().upper()
        if s.startswith('[') and s.endswith(']'):
            section = s[1:-1].strip()
        elif section and '=' in s:
            key, val = s.split('=', 1)
            data[section][key.strip()] = val.strip()
    return data


def alternate_forms(rules):
    """Find reversible AI variants using the actual mode and map rules.

    Reference entries count purchasable icons. The roster also includes
    alternate deployment states. Require equivalent type restrictions and
    a reciprocal link, and keep the base icon's effective cap and switch.
    """
    result = {}
    for kind, row in rules.items():
        target = row.get('CONVERT.DEPLOY')
        base = rules.get(target)
        if not base or base.get('CONVERT.DEPLOY') != kind:
            continue
        required = base.get('PREREQUISITE')
        if not required or 'AILOCK' in required or row.get('PREREQUISITE') != required+',AILOCK':
            continue
        if not all(base.get(key) for key in ('UINAME', 'COST', 'TECHLEVEL', 'OWNER')):
            continue
        if any(base.get(key) != row.get(key) for key in
               ('UINAME', 'COST', 'TECHLEVEL', 'OWNER', 'REQUIREDHOUSES', 'FORBIDDENHOUSES')):
            continue
        raw=base['TECHLEVEL']
        if raw.isdecimal() and int(raw)>0:
            result[kind] = (target,int(raw))
    return result


def order_restrictions(faction, observed, caps, switches, forms, level):
    """Report original roster identifiers even when the priced form differs."""
    over,disabled,other,variants=[],[],[],[]
    for kind in sorted(observed):
        # Prefer explicit purchase records. For the AI-only form apply the
        # stricter of the current raw level and ordinary production path.
        base,raw = forms.get(kind,(kind,0))
        if (faction,kind) in caps:
            base=kind
        if (faction,base) not in caps:
            other.append(kind)
            continue
        cap=max(caps[faction,base],raw)
        if cap>level:
            over.append(kind)
        if (faction,base) in switches:
            disabled.append(kind)
        if base!=kind:
            variants.append((kind,base,cap))
    return over,disabled,other,variants


def ownership(samples):
    """Match a building across successive lists within the same game process."""
    prior = {}
    events, captured = set(), set()
    for tick,rows in samples:
        current = {}
        for unit in rows:
            if unit.rtti!=6:
                continue
            key = (unit.addr,unit.kind,unit.x,unit.y)
            assert key not in current
            old = prior.get(key)
            transferred = False
            if old:
                last,owner,hp,transferred = old
                if owner!=unit.house:
                    transferred = True
                    events.add((last,tick,owner,unit.house,unit.kind,unit.x,unit.y,hp,unit.hp))
            if transferred:
                captured.add((tick,unit.house,unit.kind,unit.x,unit.y))
            current[key] = (tick,unit.house,unit.hp,transferred)
        prior = current
    return events,captured


def check(report, level, frames, trial_stage=None, *, sides=SIDES):
    assert sides in (SIDES, OTHER_SIDES)
    record = report.read_text().splitlines()
    folder = Path(record[0])
    if trial_stage is None:
        revision, hashes = released_pair(record)
        print('Verified both game executables from release',revision)
        public = HERE.parents[2]/'Public'
    else:
        apps,digests = trial_pair(trial_stage)
        hashes = dict(zip(('private','public'),digests))
        for player,app,digest in zip(PLAYERS,apps,digests):
            exe = app/'Contents/MacOS/MentalOmega'
            assert [s for s in record if s.startswith(player+' exe ')]==[
                f'{player} exe {exe} sha256 {digest}']
        public = apps[1].parent
        print('Verified both isolated trial executables',trial_stage)
    entries = tech_entries(public)
    caps = {(r['faction'], r['id']): r['level'] for r in entries}
    needs_switch = {(r['faction'], r['id']) for r in entries if r['supers']}
    assert len(needs_switch)==34
    game = public/'Mental Omega Vibe Edition.app/Contents/Resources/Game'
    rules = parse(game/'rulesmd.ini')
    scenario = parse(game/MAP)
    for overlay in (parse(game/'momode01.ini'),scenario):
        for kind,row in overlay.items():
            rules[kind].update(row)
    forms = alternate_forms(rules)
    neutral = set()
    for raw in scenario['STRUCTURES'].values():
        owner,kind,hp,x,y,*rest = raw.split(',')
        if owner=='NEUTRAL':
            neutral.add((kind,int(x),int(y)))
    copies, transfers = [], []
    for side, player in enumerate(PLAYERS):
        role = 'public' if side else 'private'
        assert any(s.startswith(player+' exe ') and s.endswith(' sha256 '+hashes[role]) for s in record)
        log = (folder/player/'run.log').read_text(errors='replace')
        assert f'scenario: starting {MAP}' in log and f'mo-era: match {level} mission 0' in log
        assert 'mo-era: supers 0 mode 1 ' in log
        actual = re.findall(r'^mo-era: house (\d+) human (\d+) cap (\d+)', log, re.M)
        assert sorted(actual)==[(str(i),str(int(i<2)),str(level)) for i in range(8)]
        conf = ConfigParser(interpolation=None,strict=False)
        conf.read(folder/player/'w/RA2MD.INI',encoding='latin1')
        assert conf.getint('LAN','TechLevel') == (10 if side else level)
        assert conf.getint('Skirmish','TechLevel')==10
        if not side:
            assert conf.getint('LAN','ScenIndex')==INDEX
            for slot,country in enumerate(sides,2):
                assert conf['LAN'][f'Slot{slot:02d}']==f'5,{country},-2'
        samples = [(tick,rows) for tick,rows in snapshots(log) if tick<frames]
        transfers.append(ownership(samples))
        copies.append([(tick, Counter(r[:-1] for r in rows if r.house>=2)) for tick,rows in samples])
    assert copies[0]==copies[1] and copies[0][-1][0]>=frames-155
    assert transfers[0]==transfers[1]
    events,captured = transfers[0]
    for start,end,owner,new,kind,x,y,hp,last in sorted(events):
        print(f'Both clients observed transfer of {kind} at {x},{y} from house {owner} at tick {start} '
              f'to house {new} at tick {end}, HP {hp} to {last}')
    print('PASS all eight players at level',level,'on both clients, independent settings,',
          len(copies[0]),'matching AI snapshots')
    flags = []
    opening = dict(copies[0])
    for slot,country in enumerate(sides,2):
        faction = COUNTRIES[country]
        basics = ECONOMY[country//3]
        # A starting MCV is a grant. Verify it becomes this house's yard in
        # the same location before excluding that one observation. Further
        # MCV observations must pass the same cap check as other units.
        start = [key for key,amount in opening[20].items()
                 if key[0]==slot and rules[key[1]].get('DEPLOYSINTO')==YARDS[country//3]]
        assert len(start)==1 and opening[20][start[0]]==1, (slot,start)
        _,mcv,_,_,mx,my = start[0]
        assert any(h==slot and kind==YARDS[country//3] and (x,y)==(mx+1,my+1)
                   for h,kind,_,_,x,y in opening[100]), (slot,mcv)
        observed = set()
        occupied = set()
        peaks = Counter()
        for tick,group in copies[0]:
            counts = Counter()
            for (h,kind,rtti,hp,x,y),number in group.items():
                if h != slot:
                    continue
                if tick==20 and kind==mcv:
                    continue
                if rtti==6 and (tick,h,kind,x,y) in captured:
                    assert number==1
                    continue
                # The map stores the foundation origin, the roster the centre.
                if rtti==6 and any(t==kind and 0<=x-a<=2 and 0<=y-b<=2 for t,a,b in neutral):
                    occupied.add(kind)
                    continue
                counts[kind]+=number
                observed.add(kind)
            peaks |= counts
        missing = sorted(set(basics)-observed)
        # Construction yards come from MCVs. Refinery miners and captured map
        # buildings are separate from unlocking a sidebar production order.
        assert rules[basics[2]]['FREEUNIT']==basics[-1]
        exceptions = {YARDS[country//3], basics[-1]}
        if 'CYCL' in observed and rules['CYCL'].get('INITIALPAYLOAD.TYPES')=='CYCL_1':
            exceptions.add('CYCL_1')
        if 'NARADR' in observed and rules['NARADR'].get('SUPERWEAPON')=='SPYPLANESPECIAL':
            assert rules['SPYP']['SPAWNED']=='YES'
            exceptions.add('SPYP')
        over,disabled,other,variants = order_restrictions(
            faction,observed-exceptions,caps,needs_switch,forms,level)
        for kind,base,cap in variants:
            print(slot,faction,'alternate form',kind,'checked against',base,'effective minimum',cap)
        print(slot,faction,mcv,'deployed, peak counts (barracks, power, refinery, miner)',
              [peaks[k] for k in basics],'above cap',over,'disabled',disabled,'unlisted',other,'map',sorted(occupied))
        if missing or over or disabled or other:
            flags.append((faction,missing,over,disabled,other))
    assert not flags, flags
    print('PASS six observed AI economies and no above-cap ordinary home orders among sampled types')


if __name__ == '__main__':
    if not __debug__: raise RuntimeError('Use assertions')
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('report',type=Path)
    cli.add_argument('--level',type=int,choices=range(2,11),required=True)
    cli.add_argument('--frames',type=int,default=10000)
    cli.add_argument('--other-sides',action='store_true')
    cli.add_argument('--trial-stage',help='Only verify isolated 39.2, 39.3 or 39.4 trial apps, e.g. dev144')
    args=cli.parse_args()
    check(args.report,args.level,args.frames,args.trial_stage,
          sides=OTHER_SIDES if args.other_sides else SIDES)
