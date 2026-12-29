# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage only the Bink 1 format data used by port/src/bink_video.cpp."""
import argparse
from hashlib import sha256
from pathlib import Path
import struct
import tempfile

NAME = 'BINK1.TBL'
SIZE = 9320
SHA256 = '2aecf0089b98f978d4eba11dd590362b9c3259c369ce037e8f64de4d93656ff7'


def extract(source):
    """Recognize the same four table anchors as the native reader."""
    with Path(source).open('rb') as stream:
        data = stream.read(4 * 1024 * 1024 + 1)
    if len(data) > 4 * 1024 * 1024:
        raise ValueError('Unexpected Bink 1 source size')

    def locate(marker, count, label):
        start = data.find(marker)
        if (start < 0 or start + count > len(data) or
                data.find(marker, start + 1) >= 0):
            raise ValueError(f'Unexpected or missing Bink 1 {label}')
        return start

    codes = locate(bytes(range(16)), 256, 'Huffman codes')
    scan = locate(bytes.fromhex('00 01 08 09 02 03 0A 0B 04 05 0C 0D 06 07 0E 0F'), 64, 'DCT order')
    patterns = locate(bytes.fromhex('00 08 10 18 20 28 30 38 39 31 29 21 19 11 09 01'), 1024, 'patterns')
    quant = locate(struct.pack('<II', 0x10000, 0x16315), 3 * 4096, 'quantizers')
    if (sha256(data[codes:codes + 160]).hexdigest() != '19c8f676c1d3187c404474d65d58a11dd040aa9ce68de4bfe7af1ccd01287d54' or
            sha256(data[scan:scan + 64]).hexdigest() != '7290925a52320422aade3a45e377c0f3f7c402a6aeab49fbb41f651ceb608b1c'):
        raise ValueError('Bink 1 source differs from the known native decoder tables')

    # Omit the ten built-in trees, scan order, and the unrelated matrix
    # between the intra and inter quantizers. The two matrices are little-endian.
    payload = (b'BINKTB01' + data[codes + 160:codes + 256] +
               data[patterns:patterns + 1024] + data[quant:quant + 4096] +
               data[quant + 8192:quant + 12288])
    if len(payload) != SIZE or sha256(payload).hexdigest() != SHA256:
        raise ValueError('Unsupported Bink 1 code, pattern or quantizer data')
    return payload


def install(source, game):
    """Write a validated, non-executable table to a staged Game directory."""
    payload = extract(source)
    target = Path(game) / NAME
    with tempfile.TemporaryDirectory(dir=target.parent) as temporary:
        staged = Path(temporary) / NAME
        staged.write_bytes(payload)
        staged.chmod(0o644)
        staged.replace(target)
    return target


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Locally supplied BINKW32.DLL')
    parser.add_argument('game', type=Path, help='Staged Game directory')
    args = parser.parse_args()
    print(install(args.source, args.game), SIZE, SHA256)
