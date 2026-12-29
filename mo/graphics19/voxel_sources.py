# SPDX-License-Identifier: GPL-3.0-or-later
"""Bake the locally supplied model roster. Run python3 -B mo/graphics19/voxel_sources.py.
A subset of image names after the command produces a separate preview.src.
No game process or graphics device is used.
"""
import argparse
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import zlib

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'mo'))
from content import Mix
import voxel_trim
sys.path.insert(0, str(ROOT / 'mo/graphics18'))
from coverage import audit

DEST = ROOT / 'mo/release100/vehicles.src'
SRC = HERE / 'voxel_draw.cpp'
HEADER = struct.Struct('<24sIHH')


def read_expansions(game):
    mods = [Mix(p) for p in sorted(game.glob('expandmd*.mix'), reverse=True)]

    def read(name):
        for mod in mods:
            data = mod.get(name)
            if data is not None:
                return data
        raise FileNotFoundError(name)
    return read


def sources(out, selected, game):
    read = read_expansions(game)
    # The game renders against a common palette. Many of these VXL files
    # ship with zero-filled embedded palettes. Use the real unit palette
    # from the installed expansion including its remap index range.
    pal = read('unittem.pal')
    remap = struct.unpack_from('<II', read('voxels.vpl'))
    if len(pal) != 768 or max(pal) != 63 or remap != (16, 31):
        raise ValueError('Unexpected unit palette format')
    out.write(struct.pack('<4sI', b'VX19', len(selected)))
    out.write(bytes((v << 2) | (v >> 4) for v in pal))
    # Use the matching authored normals for each VXL normal table type.
    tables = (ROOT / 'vendor/ra2-rebuild/src/voxlib.cpp').read_text('latin1')
    for table, count in enumerate((0, 16, 36, 64, 245)):
        values = []
        if table:
            text = tables.split(f'float VoxelNormals{table}[][3] = {{', 1)[1].split('};', 1)[0]
            values = [float(f) for f in re.findall(r'[-+.\deE]+', text)]
        if len(values) != count * 3:
            raise ValueError(f'Unexpected count for normals {table}: {len(values)}')
        out.write(struct.pack('<768f', *(values + [0.] * (768 - len(values)))))
    for name, record in selected.items():
        v = read(name + '.VXL')
        h = read(name + '.HVA')
        if len(name) >= 24 or name != name.upper() or not v.startswith(b'Voxel Animation'):
            raise ValueError(name)
        if struct.unpack_from('<II', h, 16) != (record['frames'], record['matrices']):
            raise ValueError(f'{name} animation changed')
        if struct.unpack_from('<I', v, 20)[0] != record['layers']:
            raise ValueError(f'{name} model changed')
        out.write(struct.pack('<24sII', name.encode('ascii'), len(v), len(h)))
        out.write(v)
        out.write(h)


def verify(path, selected, game, header=None):
    read = read_expansions(game)
    count = area = largest = 0
    stages = 0
    with path.open('rb') as stream:
        for name, record in selected.items():
            frames = []
            for i in range(record['frames'] * 32):
                raw, index, w, h = HEADER.unpack(stream.read(HEADER.size))
                if raw != name.encode('ascii').ljust(24, b'\0') or index != i or not (0 < w <= 384 and 0 < h <= 384):
                    raise ValueError((name, i, raw, index, w, h))
                count += 1
                area += w*h
                largest = max(w, h, largest)
                rgba = stream.read(w*h*4)
                if len(rgba) != w*h*4:
                    raise ValueError(f'Truncated {name}:{index}')
                frames.append((w, h, zlib.crc32(rgba)))
            # Several models intentionally repeat every other stage.
            # Verify the rendered cycle repeats exactly when the source
            # HVA matrices used by the corresponding VXL layers repeat.
            data = read(name + '.HVA')
            offset, step = 24 + 16*record['matrices'], 48*record['matrices']
            poses = []
            views = []
            for i in range(record['frames']):
                first = offset + i*step
                poses.append(data[first:first+48*record['layers']])
                views.append(frames[32*i:32*(i+1)])
                if poses.index(poses[-1]) != views.index(views[-1]):
                    raise ValueError(f'Animation stage mismatch for {name}:{i}')
                stages += 1
        if stream.tell() != path.stat().st_size:
            raise ValueError('Incorrect final offset')
    with tempfile.TemporaryDirectory(dir=HERE) as work:
        checker = Path(work)/'verify'
        subprocess.run(['clang++', '-O3', '-std=c++17', str(HERE/'voxel_review.cpp'), '-o', str(checker)], check=True)
        subprocess.run([str(checker), str(path)], check=True)
        if header:
            subprocess.run(['clang++', '-O2', '-std=c++17', '-I', str(header.parent),
                            str(HERE/'voxel_trim_test.cpp'), '-o', str(checker)], check=True)
            subprocess.run([str(checker)], check=True)
    print(f'{len(selected)} named VXL/HVA pairs, {stages} matching stages, {count} sprites, {area:,} RGBA pixels, largest side {largest}, {path.stat().st_size:,} bytes')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('names', nargs='*', type=str.upper)
    parser.add_argument('--jobs', type=int, default=min(6, os.cpu_count() or 1))
    parser.add_argument('--verify', action='store_true')
    parser.add_argument('--game', type=Path, default=ROOT / 'mo/Game')
    args = parser.parse_args()
    inventory = audit(args.game)['voxels']
    if not inventory:
        raise ValueError('No models found')
    selected = {n: inventory[n] for n in args.names} if args.names else dict(sorted(inventory.items()))
    dest = HERE / 'preview.src' if args.names else DEST
    if args.verify:
        verify(dest, selected, args.game, None if args.names else voxel_trim.TARGET)
        return
    if args.jobs < 1 or args.jobs > 32:
        raise ValueError('Choose 1 to 32 renderer threads')
    dest.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=HERE) as work:
        data, exe, stage = (Path(work)/n for n in ('source.bin', 'render', 'out.src'))
        with data.open('wb') as out:
            sources(out, selected, args.game)
        subprocess.run(['clang++', '-O3', '-std=c++17', '-pthread', str(SRC), '-o', str(exe)], check=True)
        layout = Path(work) / 'layout.bin'
        subprocess.run([str(exe), str(data), str(stage), str(args.jobs), str(layout)], check=True)
        header = None
        if not args.names:
            header = Path(work) / 'mo_trim.hpp'
            header.write_text(voxel_trim.header(layout.read_bytes(), selected))
        verify(stage, selected, args.game, header)
        if header:
            header.replace(voxel_trim.TARGET)
            print(voxel_trim.TARGET)
        stage.replace(dest)
        print(dest)


if __name__ == '__main__':
    main()
