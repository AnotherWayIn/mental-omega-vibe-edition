# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate the offline Standard tech guide from local, completed player orders.

No game launch, build, network or external Python packages. A level is the first
selectable match ceiling allowing the whole home-faction production path.
"""
import csv
import json
import re
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
MO = HERE.parents[1]
ORDERS = MO / 'production29'
GAME = HERE.parent / 'private/Mental Omega Vibe Edition.app/Contents/Resources/Game'
NO_SUPERS = MO.parents[1] / 'Mental Omega/Game/INI/Game Options/SWNone.ini'
BASELINE = HERE / 'test-zd5v6fl9'
SIDES = (
    ('UnitedStates', 'United States'), ('Europeans', 'European Alliance'), ('Pacific', 'Pacific Front'),
    ('USSR', 'Russia'), ('Latin', 'Latin Confederation'), ('Chinese', 'China'),
    ('PsiCorps', 'PsiCorps'), ('ScorpionCell', 'Scorpion Cell'), ('Headquaters', 'Headquarters'),
    ('Guild1', 'Haihead'), ('Guild2', 'Wings of Coronia'), ('Guild3', 'Last Bastion'),
)
YARDS = ('GACNST', 'NACNST', 'YACNST', 'FACNST')
DOCKS = ('GAYARD', 'NAYARD', 'YAYARD', 'FAYARD')


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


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


def tokens(value):
    return {s.strip() for s in value.split(',') if s.strip()}


def purchases(country, rows):
    # Check the paid production trace rather than trusting a sidebar inventory.
    log = (ORDERS / 'run-oxomk0xn' / country / 'review.log').read_text(errors='replace')
    clicks = re.findall(r'^CLICK (\S+) tab=\d tick=(\d+) factory=(\S+) country=(\S+) can=1$', log, re.M)
    results = re.findall(r'^RESULT (\S+) ok tick=(\d+) time=\d+ price=(\d+) paid=(\d+) ', log, re.M)
    require(len(rows) == len(clicks) == len(results) and 'host: quitting' in log, country)
    passed = {}
    for row, click, result in zip(rows, clicks, results):
        key = row['ID']
        require(click == (key, row['Order tick'], row['Producer'], country), (country, key, click))
        require(result[:3] == (key, row['Delivery tick'], row['Price']) and int(result[3]) > 0,
                (country, key, result))
        if key == 'REJU':  # Captured Secret Lab reward.
            continue
        require(row['Outcome'] in ('Placed', 'Installed', 'Delivered'), key)
        if key in passed:
            require((country, key) == ('Guild2', 'FABARR'), (country, key, 'duplicate'))
        passed[key] = row
    return passed


def cap_masks(country, dock):
    # A forced query isolates the numeric ceiling only. It is never treated
    # as proof that the human player can purchase the object.
    standard = BASELINE / f'{country}-10/run.log'
    text = standard.read_text(errors='replace')
    require('mo-era: match 10 mission 0' in text and 'host: quitting' in text, country)
    rows = re.findall(r'^audit-check 110 1 (\w+) (\d+) \d+ (\d+) \d+ 0$', text, re.M)
    values = {key: (int(level), int(mask)) for key, level, mask in rows}
    require(len(values) == 349 and dock not in values, 'Border Order yard rules changed')
    # All four yards are explicitly disabled on Border Order. Check the
    # same player's real, unforced result on a water map after buying a refinery.
    logfile = 'guarded25.log' if country.startswith('Guild') else (
        'repeat25.log' if country == 'ScorpionCell' else 'islands25.log')
    batch = Path((HERE.parent / logfile).read_text().splitlines()[0]).name
    path = HERE / batch / f'{country}-4/run.log'
    with path.open(errors='replace') as trace:
        for line in trace:
            if line.startswith(f'audit-check 420 1 {dock} '):
                require(line.strip().endswith(' 4 508 508 508 0'), (country, dock))
                values[dock] = (4, 508)
                break
    require(dock in values, (country, dock))
    return values


def reachable(rows, rules, groups, yard, disabled):
    # Add only structures whose own producer and full prerequisite route
    # are already reachable at this cap. Iteration handles out-of-order trees.
    levels = {}
    owned = {yard}

    def complete(value):
        return all(owned & groups.get(token, {token}) for token in tokens(value))

    for cap in range(2, 11):
        while True:
            new = set()
            for key, row in rows.items():
                r = rules[key]
                if key in levels or key in disabled or int(r['TECHLEVEL']) > cap:
                    continue
                if row['Producer'] not in owned or r.get('POWERSUPBUILDING', yard) not in owned:
                    continue
                if not (complete(r['PREREQUISITE']) or
                        ('PREREQUISITE.LIST1' in r and complete(r['PREREQUISITE.LIST1'])) or
                        (tokens(r.get('PREREQUISITEOVERRIDE', '')) & owned)):
                    continue
                levels[key] = cap
                if row['Category'] in ('building', 'upgrade'):
                    new.add(key)
            if not new:
                break
            owned.update(new)
    return levels


def kind(row, rules):
    category = row['Category']
    if category == 'building' and rules.get('BUILDCAT') == 'COMBAT':
        return 'Defence'
    if row['Producer'] in DOCKS:
        return 'Naval'
    if category == 'vehicle' and rules.get('MOVEMENTZONE') == 'FLY':
        return 'Aircraft'
    return category.capitalize()


def generate():
    from airfield import verify as verify_airfield
    # In the supplied rules the Dustdevil's Owner list conflicts with its
    # factory. Include it only with home-base orders at both adjacent limits.
    flight = HERE.parent/'airfield32.log'
    verify_airfield(HERE / Path(flight.read_text().splitlines()[0]).name)
    for filename in ('rulesmd.ini', 'ra2md.csf'):
        require(sha256((GAME / filename).read_bytes()).digest() ==
                sha256((ORDERS / 'Game' / filename).read_bytes()).digest(),
                'Recheck source orders and display names after changing ' + filename)
    rules = parse(GAME / 'rulesmd.ini')
    for key, fields in parse(GAME / 'momode01.ini').items():
        rules[key].update(fields)
    groups = {k: tokens(v) for k, v in rules['GENERICPREREQUISITES'].items()}
    groups.update({k[12:]: tokens(v) for k, v in rules['GENERAL'].items() if k.startswith('PREREQUISITE')})
    disabled = {k for k, r in parse(NO_SUPERS).items() if r.get('TECHLEVEL') == '11'}
    require(len(disabled) == 10, 'review the no-superweapons overlay')
    with (ORDERS / 'Orders.tsv').open(encoding='utf-8', newline='') as f:
        orders = list(csv.DictReader(f, delimiter='\t'))
    records = []
    total = 0
    for i, (country, display) in enumerate(SIDES):
        eligible = purchases(country, [r for r in orders if r['Country'] == display])
        total += len(eligible)
        masks = cap_masks(country, DOCKS[i//3])
        faction = country.upper()
        for key in list(eligible):
            r = rules[key]
            level = int(r['TECHLEVEL'])
            mask = 511 & (511 << max(0, level - 2))
            require(masks.get(key) == (level, mask) and 0 <= level <= 10, (country, key, 'tier'))
            require(r.get('BUILDLIMIT') != '0' and not r.get('PREREQUISITE.NEGATIVE') and
                    'AILOCK' not in r['PREREQUISITE'] and r.get('UNBUILDABLE') != 'YES', key)
            if any(faction not in tokens(r.get(field, faction)) for field in
                   ('OWNER', 'FACTORYOWNERS', 'REQUIREDHOUSES')) or faction in tokens(r.get('FORBIDDENHOUSES', '')):
                require(key=='DUST' and i//3==1 and level==6 and eligible[key]['Producer']=='NAAIR',
                        (country, key, 'ownership'))
        unrestricted = reachable(eligible, rules, groups, YARDS[i//3], set())
        require(unrestricted.keys() == eligible.keys(), (country, 'unresolved', eligible.keys()-unrestricted.keys()))
        ordinary = reachable(eligible, rules, groups, YARDS[i//3], disabled)
        for key, level in unrestricted.items():
            row = eligible[key]
            requires_sw = key not in ordinary
            require((level>=9 if requires_sw else ordinary[key]==level) and row['Name'].strip(),
                    (country, key, 'minimum'))
            facility = row['Producer']
            producer = 'Construction Yard' if facility==YARDS[i//3] else eligible[facility]['Name']
            records.append(dict(faction=display, id=key, name=row['Name'], kind=kind(row, rules[key]),
                                level=level, producer=producer, supers=requires_sw))
        print(display, len(unrestricted), 'entries, requiring Superweapons', sorted(unrestricted.keys()-ordinary.keys()))
    require(total == len(records) == 677 and len(records) == len({(r['faction'], r['id']) for r in records}), 'inventory')
    require(Counter(r['level'] for r in records if r['supers'])=={9:3,10:31}, 'superweapon gating changed')
    require(all(r['level']==6 and not r['supers'] for r in records if r['id']=='DUST'), 'Dustdevil route')
    require({(r['faction'], r['level']) for r in records} ==
            {(display, cap) for _, display in SIDES for cap in range(2, 11)}, 'incomplete level coverage')
    return sorted(records, key=lambda r: (r['faction'].casefold(), r['level'], r['kind'], r['name'].casefold(), r['id']))


if __name__ == '__main__':
    data = generate()
    HERE.joinpath('reference.json').write_text(json.dumps(data, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    print(len(data), 'entries', Counter(r['level'] for r in data), Counter(r['kind'] for r in data))
