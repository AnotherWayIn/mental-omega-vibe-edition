# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the packaged SHP records into a palette-indexed geometry stream.

Each record is <24sIHH followed by exactly width*height palette indices.
The key is the graphic name and original frame number, never a unit alias.
No resampling, interpolation, remapping, trimming or colour conversion is
applied to the frame pixels. Only the separate palettes expand DAC values.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / 'graphics18'))
import coverage as audit

OUT = HERE.parent / 'release100'
STREAM = struct.Struct('<24sIHH')
FRAME = struct.Struct('<hhhhB11xI')
ACTIONS = audit.atlas()[2]


def read_native(app, names):
    """CCFileClass via the existing headless test harness, as in coverage.py."""
    contents = app.resolve(strict=True) / 'Contents'
    result = {}
    # Only the output must be a relative path. The step server splits commands
    # on spaces and we want no material left outside this temporary folder.
    with tempfile.TemporaryDirectory(prefix='shp-', dir=HERE) as directory:
        work = Path(directory)
        profile = work / 'profile'
        profile.mkdir()
        script = work / 'start.script'
        script.write_text('2 move 300 260\n')
        env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=directory, TMPDIR=directory,
                   SDL_VIDEO_DRIVER='dummy', SDL_AUDIO_DRIVER='dummy', MO_MISSION_ID='SROAD',
                   MO_DIFFICULTY='0', RA2_NATIVE_SETTINGS=str(work / 'settings'),
                   RA2_NATIVE_MOVIE_SKIP='1', RA2_NATIVE_SCRIPT_ONLY='1', RA2_NATIVE_IGNORE_FOCUS='1',
                   RA2_NATIVE_UNCAPPED='1', RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_SOAK_SEED='1',
                   RA2_NATIVE_STEP=str(work/'s'), RA2_NATIVE_SOAK='1', RA2_NATIVE_SOAK_END='3')
        cmd = [str(contents / 'MacOS/MentalOmega'), '--data-dir', str(contents / 'Resources/Game'),
               '--write-dir='+str(profile), '--input-script='+str(script), '--game-args=-noaudio -CD.',
               '--run-to=soak-end', '--run-seconds=60']
        with subprocess.Popen(cmd, cwd=work, env=env, stdout=subprocess.DEVNULL,
                              stderr=subprocess.STDOUT) as child:
            try:
                until = time.monotonic()+45
                while not (work/'s').exists() and child.poll() is None and time.monotonic() < until:
                    time.sleep(.1)
                if not (work/'s').exists():
                    raise ValueError('No native step server. Check the app and local Unix socket access.')
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                    client.settimeout(15)
                    client.connect(str(work/'s'))
                    with client.makefile('r') as replies:
                        for name in names:
                            # The step server writes a host path relative to its CWD.
                            client.sendall(f'mapfile item.tmp {name}\n'.encode())
                            reply = replies.readline().strip()
                            if not reply.startswith(f'mapfile {name} ') or replies.readline() != '.\n':
                                raise ValueError(f'Cannot load {name}: {reply}')
                            result[name] = (work / 'item.tmp').read_bytes()
                            if reply != f'mapfile {name} {len(result[name])} bytes -> item.tmp':
                                raise ValueError(reply)
                        client.sendall(b'quit\n')
                        if child.wait(timeout=10):
                            raise ValueError('Unexpected native step server exit')
            finally:
                if child.poll() is None:
                    child.kill()
    return result


def decode(data, start, width, height, flags):
    """Mirror SHPStruct::GetPixels, HasCompression and the RLE_Blit scanlines."""
    if not start or not width or not height:
        return b''
    if not (flags & 2):
        return data[start:start+width*height]
    out = bytearray(width*height)
    pos = start
    for row in range(height):
        end = pos + struct.unpack_from('<H', data, pos)[0]
        pos += 2
        if end < pos or end > len(data):
            raise ValueError('Bad row length')
        dst = row*width
        # The game passes only srect.Width to Blit. Some legacy rows include
        # a padding byte or a transparent run extending past the right edge.
        stop = dst+width
        while pos < end and dst < stop:
            color = data[pos]
            pos += 1
            if color:
                out[dst] = color
                dst += 1
            else:
                dst += data[pos]
                pos += 1
        if pos > end or dst < stop:
            raise ValueError(f'Invalid RLE row {row}: expected {width} columns, got {dst-row*width}')
        pos = end
    return out


def inventory(game):
    report = audit.audit(game)
    if not report['ok']:
        raise ValueError(report['errors'])
    config = audit.parse((game / 'artmd.ini').read_bytes())
    units = defaultdict(lambda: defaultdict(set))
    for kind, rows in report['base'].items():
        for row in rows:
            if row['format'] == 'shp':
                units[row['image']][kind].add(row['id'])
    for row in report['map_variants']:
        if row['format'] == 'shp':
            units[row['image']][row['kind']].add(row['id'])
    # The alternate winter and desert uniforms have their own SHP files.
    for image, cfg in config.items():
        if 'SEQUENCE' in cfg and image not in units and image[:-1] in units and image[-1] in 'AD':
            units[image] = units[image[:-1]]
    return units, config, report['summary']


def references(config, image, aliases):
    """Use the same frame strides as InfantryClass and UnitClass."""
    cfg = config[image]
    indices = set()
    if 'infantry' in aliases:
        for action in ACTIONS:
            value = config[cfg['SEQUENCE']].get(action.upper())
            if not value:
                continue
            start, count, jump = map(int, value.split(',')[:3])
            for direction in range(8):
                i = start + direction*max(0, jump)
                indices.update(range(i, i+count))
    if 'vehicles' in aliases:
        firing = int(cfg.get('FIRINGFRAMES', 0))
        standing = int(cfg.get('STANDINGFRAMES', int(firing > 0)))
        walk = int(cfg.get('WALKFRAMES', 12))
        facings = int(cfg.get('FACINGS', 8 if firing else 1))
        for key, start, count in (
            ('WALK', 0, walk*facings),
            ('STAND', walk*facings, standing*facings),
            ('FIRING', (walk+standing)*facings, firing*facings),
            ('DEATH', (walk+firing+1)*facings, int(cfg.get('DEATHFRAMES', 0))),
        ):
            start = int(cfg.get('START'+key+'FRAME', start))
            indices.update(range(start, start+count))
    return indices


def ranges(values):
    """Inclusive ranges of original indices, including isolated frames."""
    result = []
    for n in sorted(values):
        if result and result[-1][1] == n-1:
            result[-1][1] = n
        else:
            result.append([n, n])
    return result


def extract(output, name, data, aliases, cfg, totals):
    marker, width, height, count = struct.unpack_from('<4H', data)
    first = 8 + FRAME.size*count
    key = name.encode('ascii')
    if marker or not width or not height or first > len(data) or not 0 < len(key) < 24:
        raise ValueError(f'Bad SHP header {name}')
    refs = references(cfg, name, aliases)
    if not refs <= set(range(count)):
        raise ValueError(f'Out of range frame in {name}: {max(refs)} of {count}')
    included, blank, shadow, tail = set(), set(), set(), set()
    start = output.tell()
    for index in range(count):
        x, y, w, h, flags, pos = FRAME.unpack_from(data, 8+index*FRAME.size)
        if w < 0 or h < 0 or (pos and not first <= pos < len(data)):
            raise ValueError(f'Bad frame {name}:{index}')
        try:
            pixels = decode(data, pos, w, h, flags)
        except (IndexError, struct.error, ValueError) as ex:
            raise ValueError(f'{name}:{index} {ex}') from ex
        if pos and len(pixels) != w*h:
            raise ValueError(f'Short frame {name}:{index}')
        if not any(pixels):
            blank.add(index)
            continue
        # Techno_Draw_Object adds Count/2 for shadows. Preserve all explicitly
        # referenced second-half frames and non-mask data in unpaired sheets.
        if index >= count//2:
            if index not in refs and len(set(pixels)-{0}) == 1:
                shadow.add(index)
                continue
            tail.add(index)
        included.add(index)
        output.write(STREAM.pack(key, index, w, h))
        output.write(pixels)
        totals['pixels'] += len(pixels)
    totals.update(frames=count, blank=len(blank), shadow_only=len(shadow), records=len(included),
                  declared=len(refs), declared_blank=len(refs & blank), declared_records=len(refs & included))
    return dict(aliases={k:sorted(v) for k,v in aliases.items()}, canvas=[width,height],
                frames=count, records=len(included), offset=start, size=output.tell()-start,
                source_sha256=hashlib.sha256(data).hexdigest(), palette=cfg[name].get('PALETTE','UNIT'),
                included=ranges(included), declared=ranges(refs), blank=ranges(blank),
                shadow_only=ranges(shadow), included_second_half=ranges(tail))


def verify(report, path):
    """Reopen every record, verify its key and account for all frame slots."""
    data = path.read_bytes()
    pos = 0
    extra = Counter()
    digest = hashlib.sha256(data).hexdigest()
    if report.get('stream_sha256', digest) != digest:
        raise ValueError('Geometry stream digest mismatch')
    report['stream_sha256'] = digest
    report['classifications'] = {
        'declared': 'Action ranges from artmd.ini plus engine SHP vehicle defaults.',
        'blank': 'Missing SHP data or transparent frame. No record emitted.',
        'shadow_only': 'Unreferenced single-colour mask at or above Count/2. No record emitted.',
        'possible_shadow': 'Unreferenced multicolour frame at or above Count/2, preserved for inspection.',
        'body_candidates': 'Included first half plus every nonblank declared frame, even across Count/2.',
        'included': 'All records in the binary stream, including possible_shadow.',
    }
    for name, row in report['images'].items():
        def unpack(key):
            return {i for a,b in row[key] for i in range(a, b+1)}
        included, declared = unpack('included'), unpack('declared')
        blank, shadow = unpack('blank'), unpack('shadow_only')
        if (pos != row['offset'] or len(included) != row['records'] or
                included | blank | shadow != set(range(row['frames'])) or
                len(included)+len(blank)+len(shadow) != row['frames'] or
                not declared <= included | blank):
            raise ValueError(f'Incorrect frame inventory for {name}')
        possible = {i for i in included-declared if i >= row['frames']//2}
        row['possible_shadow'] = ranges(possible)
        row['body_candidates'] = ranges(included-possible)
        extra.update(possible_shadow=len(possible), body_candidates=len(included-possible))
        for i in sorted(included):
            key, index, w, h = STREAM.unpack_from(data, pos)
            if key != name.encode('ascii').ljust(24, b'\0') or index != i or not w*h:
                raise ValueError(f'Invalid record at byte {pos}')
            pos += STREAM.size+w*h
        if pos != row['offset']+row['size']:
            raise ValueError(f'Invalid extent of {name}')
    if pos != len(data) or pos != STREAM.size*report['totals']['records']+report['totals']['pixels']:
        raise ValueError('Incorrect stream size')
    report['totals'].update(extra)
    print(f"Checked {len(report['images'])} SHPs, {report['totals']}, sha256 {digest}")


def run(app):
    game = app / 'Contents/Resources/Game'
    units, cfg, summary = inventory(game)
    files = [name+'.SHP' for name in sorted(units)] + ['UNITTEM.PAL', 'YUNRUTEM.PAL']
    data = read_native(app, files)
    OUT.mkdir(exist_ok=True)
    totals = Counter()
    images = {}
    draft = OUT / 'sprites.src.part'
    with draft.open('wb') as output:
        for image, aliases in sorted(units.items()):
            images[image] = extract(output, image, data[image+'.SHP'], aliases, cfg, totals)
    for name in ['UNIT', 'YUNRU']:
        raw = data[name+'TEM.PAL']
        if len(raw) != 768 or max(raw) > 63:
            raise ValueError(f'Bad {name} palette')
        (OUT / (name.lower()+'.pal')).write_bytes(bytes((v*255+31)//63 for v in raw))
    report = dict(format='<24sIHH followed by w*h palette indices', ranges='inclusive',
                  source='CCFileClass, native step server', static_inventory=summary, totals=dict(totals),
                  palettes={'unit.pal':'UNITTEM.PAL', 'yunru.pal':'YUNRUTEM.PAL'}, images=images)
    verify(report, draft)
    draft.replace(OUT / 'sprites.src')
    (OUT / 'sprites.json').write_text(json.dumps(report, indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', type=Path, default=ROOT.parent / 'Mental Omega Native.app')
    parser.add_argument('--verify', action='store_true', help='check the existing stream without launching the game')
    options = parser.parse_args()
    if options.verify:
        verify(json.loads((OUT / 'sprites.json').read_text()), OUT / 'sprites.src')
    else:
        run(options.app)
