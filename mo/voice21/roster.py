# SPDX-License-Identifier: GPL-3.0-or-later
"""Inventory factory completion classes from the installed rules and scenarios.

A candidate has a tech level of 0–10 and a nonzero build limit in at least
one ruleset. This intentionally includes special unlocks, ownerless types,
and AI-only units. It does not predict a player's available sidebar choices.
The returned .rules and .source give the first candidate definition for an ID,
or the first registered definition for a noncandidate. .variants contains
only local map changes, so two maps cannot lend one another their overrides.
"""
import argparse
from collections import Counter
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from content import Mix
from solo_app import selected_app
DEFAULT_GAME = selected_app() / 'Contents/Resources/Game'

KINDS = {'INFANTRYTYPES': 'infantry', 'VEHICLETYPES': 'vehicle',
         'AIRCRAFTTYPES': 'aircraft', 'BUILDINGTYPES': 'building'}
HEADERS = re.compile(rb'(?m)^[ \t]*\[([^\r\n\]]+)\]')


def blocks(raw):
    """Preserve exact names and values in the source INI for test fixtures."""
    headers = list(HEADERS.finditer(raw))
    for i, header in enumerate(headers):
        end = headers[i+1].start() if i+1 < len(headers) else len(raw)
        yield header[1].decode('latin1').strip().upper(), raw[header.start():end]


def parse(raw, only=None):
    """Read sections case-insensitively without treating comments as data."""
    values = {}
    for section, body in blocks(raw):
        if only is not None and section not in only:
            continue
        fields = values.setdefault(section, {})
        for line in body.decode('latin1').splitlines()[1:]:
            k, sep, v = line.partition(';')[0].partition('=')
            if sep:
                fields[k.strip().upper()] = v.strip().upper()
    return values


def missions(game):
    battle = parse((game / 'battlemd.ini').read_bytes())
    mods = [Mix(path) for path in sorted(game.glob('expandmd*.mix'), reverse=True)]
    for row in (game / 'Missions.tsv').read_text().splitlines():
        name = battle[row.split('\t', 1)[0].upper()]['SCENARIO']
        for mod in mods:
            data = mod.get(name)
            if data is not None:
                yield name, data
                break
        else:
            raise ValueError(f'Missing campaign mission {name}')


def candidate(rules):
    return 0 <= int(rules.get('TECHLEVEL', 255)) <= 10 and int(rules.get('BUILDLIMIT', 1)) != 0


@dataclass
class Entry:
    kind: str
    rules: dict
    source: str
    registered: bool
    base: bool
    candidate: bool
    variants: dict = field(default_factory=dict)

    @property
    def event(self):
        return 'EVA_ConstructionComplete' if self.kind == 'building' else 'EVA_UnitReady'


def roster(game=None, maps=True):
    game = Path(game or DEFAULT_GAME)
    base = parse((game / 'rulesmd.ini').read_bytes())
    entries = {}
    for table, kind in KINDS.items():
        for name in base[table].values():
            if name in entries:
                raise ValueError(f'Duplicate base registration {name}')
            fields = base[name]
            enabled = candidate(fields)
            entries[name] = Entry(kind, fields, 'rulesmd.ini', True, enabled, enabled)
    if not maps:
        return entries

    def scenarios():
        yield from missions(game)
        for path in sorted(game.glob('*.yrm')):
            yield path.name, path.read_bytes()

    known = set(entries)
    for source, raw in scenarios():
        # Read only type declarations and relevant sections. Avoid decoding
        # encoded map tiles or treating the map's own [Units] list as types.
        upper = raw.upper()
        listed = parse(raw, KINDS) if any(t.encode() in upper for t in KINDS) else {}
        local = {n: kind for t, kind in KINDS.items() for n in listed.get(t, {}).values()}
        edits = parse(raw, known | local.keys())
        for name in sorted(edits.keys() | local.keys()):
            fields = edits.get(name, {})
            effective = base.get(name, {}) | fields
            enabled = candidate(effective)
            if name not in entries:
                entries[name] = Entry(local[name], effective, source, False, False, enabled)
            item = entries[name]
            if name in local and local[name] != item.kind:
                raise ValueError(f'Conflicting type for {name} in {source}')
            item.variants[source] = fields
            if enabled and not item.candidate:
                item.rules, item.source, item.candidate = effective, source, True
    return entries


def check(game, entries):
    sounds = parse((game / 'soundmd.ini').read_bytes())
    base = parse((game / 'rulesmd.ini').read_bytes())
    effects = {}
    for name, entry in entries.items():
        definitions = dict(entry.variants)
        if entry.registered:
            definitions['rulesmd.ini'] = base[name]
        for source, fields in definitions.items():
            custom = [k for k in fields if k in ('EVA.READY', 'EVA.UNITREADY', 'EVA.CONSTRUCTIONCOMPLETE')]
            if custom:
                raise ValueError(f'Check production EVA override for {name} in {source}: {custom}')
            effect = fields.get('CREATESOUND')
            if effect:
                if not sounds.get(effect, {}).get('SOUNDS'):
                    raise ValueError(f'Missing creation sound {effect} for {name} in {source}')
                effects.setdefault(effect, set()).add(name)

    print('Scanned', len(list(missions(game))), 'missions and', len(list(game.glob('*.yrm'))), 'skirmish maps')
    for title, include in [('Registered in rules', lambda e: e.registered),
                           ('Registered in maps only', lambda e: not e.registered),
                           ('Base candidates', lambda e: e.base),
                           ('Base candidates with Owner', lambda e: e.base and e.rules.get('OWNER')),
                           ('All candidates including scenario changes', lambda e: e.candidate)]:
        counts = Counter(e.kind for e in entries.values() if include(e))
        print(title, sum(counts.values()), dict(counts))
    print('No per-type EVA completion overrides')
    print('Additional creation effects', {key: sorted(ids) for key, ids in effects.items()})
    print('Completion events', dict(Counter(e.event for e in entries.values() if e.candidate)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=DEFAULT_GAME)
    parser.add_argument('--json', action='store_true', help='Output one JSON record for every distinct type ID')
    parser.add_argument('--ids', action='store_true', help='Print the candidate IDs separated by commas')
    args = parser.parse_args()
    entries = roster(args.data_dir)
    if args.json:
        print(json.dumps({name: dict(kind=e.kind, event=e.event, source=e.source,
                                      registered=e.registered, base=e.base, candidate=e.candidate,
                                      owners=e.rules.get('OWNER', ''), effect=e.rules.get('CREATESOUND', ''))
                          for name, e in entries.items()}, indent=2))
    elif args.ids:
        print(','.join(n for n, e in entries.items() if e.candidate))
    else:
        check(args.data_dir, entries)


if __name__ == '__main__':
    main()
