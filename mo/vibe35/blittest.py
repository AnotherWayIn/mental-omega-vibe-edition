# SPDX-License-Identifier: GPL-3.0-or-later
"""Differential and synthetic timing tests, no native game process or GPU.
Run from NativeRetail via python3 -B mo/vibe35/blittest.py
"""
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from blit import transform

here = Path(__file__).resolve().parent
header = here / 'generated' / 'hdr' / 'blitblit.h'
if not header.exists():
    header = here.parent / 'vibe34' / 'generated' / 'hdr' / 'blitblit.h'
original = header.read_text()
candidate = transform(original)
assert candidate != original and transform(candidate) == candidate
assert candidate.count('Vibe: contiguous voxel scanline.') == 1


def body(text):
    class_start = text.index('class BlitTransXlatAlphaZRead : public Blitter {')
    signature = text.index('virtual void BlitForward(', class_start)
    start = text.index('{', signature)
    end = text.index('virtual void BlitBackward(', start)
    return text[start:end]


assert original.replace(body(original), body(candidate), 1) == candidate
src = (here / "blittest.cpp").read_text()
src = src.replace('/* BEFORE */', body(original)).replace('/* AFTER */', body(candidate))
for mode in ('sanitize', 'release'):
    # Build in a transient file here, leaving generated headers untouched.
    with tempfile.TemporaryDirectory(dir=here, prefix='blittest.') as temp:
        exe = Path(temp) / 'blittest'
        flags = (['-O1', '-fsanitize=address,undefined', '-fno-sanitize-recover=all']
                 if mode == 'sanitize' else ['-O3'])
        subprocess.run(['clang++', '-std=c++17', '-Wall', '-Wextra', '-Werror', *flags,
                        '-x', 'c++', '-', '-o', exe], input=src, text=True, check=True)
        subprocess.run([exe, mode], check=True)

