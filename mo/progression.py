# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the native map selector's inputs against the supplied MO campaigns."""
from configparser import ConfigParser
import re


def parse_ini(blob):
    ini = ConfigParser(interpolation=None, inline_comment_prefixes=(';',))
    ini.read_string(blob.decode('cp1252'))
    return ini


def verify_progression(battle, mapsel, read_map):
    """Return each campaign's actual route, including its unlisted epilogue."""
    battles = parse_ini(battle)
    stages = parse_ini(mapsel)
    playable = [battles[key]['scenario'].lower() for key in battles['Battles'].values()]
    routes, seen = {}, set()
    for side, count in [('GDI', 24), ('Nod', 24), ('ThirdSide', 24), ('FourthSide', 6)]:
        # MapChoice loads a contiguous side index. MapStage follows the value
        # of the numbered choice, not the side index (Allied 3 and 4 differ).
        entries = {int(k): v for k, v in stages[side].items() if k.isdigit()}
        if sorted(entries) != list(range(1, len(entries) + 1)):
            raise ValueError(f'{side} has a gap in its stage index')
        choices = {}
        for name in entries.values():
            row = stages[name]
            filename = row['scenario'].lower()
            if filename in seen:
                raise ValueError(f'Duplicate stage for {filename}')
            seen.add(filename)
            blob = read_map(filename)
            basic = re.search(rb'(?im)^\[basic\][^\[]*', blob or b'')
            if not basic:
                raise ValueError(f'Missing map or Basic section in {filename}')
            flags = {k for k, v in parse_ini(basic[0].lower())['basic'].items()
                     if v in ('yes', 'true', '1', 'on')}
            targets = [v for k, v in row.items() if k.isdigit()]
            if 'endofgame' in flags:
                if targets:
                    raise ValueError(f'Terminal map {filename} has a successor')
                continue
            if 'onetimeonly' in flags or 'skipmapselect' in flags:
                raise ValueError(f'{filename} cannot reach map selection')
            if len(targets) != 1 or targets[0] not in entries.values() or not row.get('mapvq'):
                raise ValueError(f'Invalid outgoing choice for {filename}: {targets}')
            choices[name] = targets[0]
        route = []
        name = entries[1]
        while name:
            route.append(stages[name]['scenario'].lower())
            if len(route) > count + 1:
                raise ValueError(f'{side} campaign is cyclic or longer than expected')
            name = choices.get(name)
        if len(route) != count + 1 or len(choices) != count:
            raise ValueError(f'Incomplete campaign for {side}')
        routes[side] = route
    if len(seen) != 101 or sorted(seen) != sorted(playable):
        raise ValueError('Map selector and Battles list disagree')
    return routes
