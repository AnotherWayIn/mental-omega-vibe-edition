# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit the build 19 roster, SHP frame ranges and all projected VXL stages.

Run python3 -B mo/graphics19/coverage.py [--app Game.app] [--core-shp] [--json].
The normal check is offline. --core-shp additionally reads the three legacy
headers through the game's native headless test server.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
RELEASE = HERE.parent / 'release100'
SOURCE = runpy.run_path(str(HERE.parent / 'graphics18/coverage.py'))
ENTRY = struct.Struct('<24sIHHII')
VOXEL = 0x80000000


def compare_pack(path, report):
    manifest = json.loads((RELEASE/'sprites.json').read_text())
    sheets = manifest['images']
    aliases = list(report['map_variants'])
    for group in report['base'].values():
        aliases.extend(group)
    wanted = {row['image'] for row in aliases if row['format']=='shp'}
    wanted.update(('SEALA','SEALD','TANYCA'))
    if set(sheets) != wanted:
        raise ValueError(f'SHP inventory mismatch {sorted(wanted ^ set(sheets))}')
    for row in aliases:
        if row['format']=='shp' and row['frames'] is not None:
            if row['frames'] != sheets[row['image']]['frames']:
                raise ValueError(f'Source frame count changed for {row["image"]}')
    actual = [defaultdict(set), defaultdict(set)]
    pixels = 0
    size = path.stat().st_size
    with path.open('rb') as stream:
        header = stream.read(16)
        magic, count, reserved = struct.unpack('<8sII',header)
        pos = 16+count*ENTRY.size
        expected_magic=b'MOFRM01\0' if path.suffix=='.mof' else b'SJFRM01\0'
        if magic!=expected_magic or reserved or not 0<count<=500000 or not pos<=size<=0xffffffff:
            raise ValueError('Invalid directory header')
        directory = stream.read(pos-16)
        if len(directory)!=pos-16:
            raise ValueError('Truncated directory')
        previous = None
        for key, code, w, h, offset, length in ENTRY.iter_unpack(directory):
            name = key.rstrip(b'\0').decode('ascii')
            idx = code & ~VOXEL
            kind = code >> 31
            if (not name or len(name)>=24 or name!=name.upper() or '\0' in name or
                    (previous and previous >= (name,code)) or offset!=pos or not length or
                    idx>=65536 or not (0<w<=2048 and 0<h<=2048) or
                    (kind and max(w,h)>384) or (not kind and (w%4 or h%4))):
                raise ValueError(f'Invalid frame {name} {code} at offset {offset}')
            previous = (name,code)
            actual[kind][name].add(idx)
            pos += length
            pixels += w*h
        if pos != size:
            raise ValueError('Incorrect payload extent')
        digest = hashlib.sha256(header)
        digest.update(directory)
        for chunk in iter(lambda:stream.read(1024*1024),b''):
            digest.update(chunk)

    def indices(ranges):
        return {i for first,last in ranges for i in range(first,last+1)}

    shapes, models = actual
    if set(shapes)!=wanted or set(models)!=set(report['voxels']):
        raise ValueError(f'Pack SHP delta {sorted(set(shapes)^wanted)}, '
                         f'VXL delta {sorted(set(models)^set(report["voxels"]))}')
    for name, frames in shapes.items():
        row = sheets[name]
        expected = indices(row['included'])
        blank = indices(row['blank'])
        declared = indices(row['declared'])
        if frames!=expected or not declared <= frames|blank or frames&blank:
            raise ValueError(f'Incomplete pose inventory for {name}')
    for name, frames in models.items():
        if frames!=set(range(32*report['voxels'][name]['frames'])):
            raise ValueError(f'Incomplete HVA stages or facings for {name}')
    return dict(pack_shp_images=len(shapes), pack_shp_records=sum(map(len,shapes.values())),
                pack_vxl_images=len(models), pack_vxl_records=sum(map(len,models.values())),
                pack_records=count, pack_rgba_bytes=4*pixels, pack_bytes=size, pack_sha256=digest.hexdigest())


def audit(game, core=None):
    report = SOURCE['audit'](game,core)
    packs=[p for p in (game.parent/'HDArt/frames.sjf', game.parent/'HDArt/frames.mof') if p.is_file()]
    if len(packs)!=1: raise ValueError('Expected one frame pack')
    report['summary'].update(compare_pack(packs[0],report))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, default=HERE.parents[2]/'Mental Omega Native.app')
    parser.add_argument('--core-shp', action='store_true', help='also check DLPH, SQD and DNOB via the native test server')
    parser.add_argument('--json', action='store_true')
    options = parser.parse_args()
    try:
        core = SOURCE['core_headers'](options.app) if options.core_shp else None
        report = audit(options.app/'Contents/Resources/Game', core)
    except (OSError, ValueError, KeyError, IndexError, struct.error, subprocess.TimeoutExpired) as error:
        report = dict(ok=False, errors=[str(error)])
    if options.json:
        print(json.dumps(report, sort_keys=True))
    else:
        for title, values in report.get('summary', {}).items():
            print(title, json.dumps(values, sort_keys=True))
        for error in report['errors']:
            print('ERROR', error)
        print('PASS' if report['ok'] else 'FAIL', 'roster and animation metadata, SHP and VXL directory',
              '(native core check)' if options.core_shp else '(static)')
    return 0 if report['ok'] else 1


if __name__=='__main__':
    sys.exit(main())
