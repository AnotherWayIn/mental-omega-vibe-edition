#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline regression checks for the sidebar, menu, preferences and presentation clock."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdl-source', type=Path, default=os.getenv('RA2_SDL_SOURCE') or ROOT / 'toolchains/SDL3-3.4.2')
    parser.add_argument('--sdl-library', type=Path, default=ROOT / 'build/mac/sdl3/libSDL3.0.dylib')
    parser.add_argument('--sanitize', action='store_true', help='Run with address and undefined behaviour checks')
    args = parser.parse_args()
    sdl = args.sdl_source.resolve() / 'include'
    lib = args.sdl_library.resolve()
    if not (sdl / 'SDL3/SDL.h').is_file() or not lib.is_file():
        parser.error('Supply SDL 3.4.2 source and a built library with --sdl-source and --sdl-library')
    flags = ['clang++', '-std=c++17', '-O1', '-Wall', '-Wextra', '-Wno-unused-parameter',
             '-I', ROOT / 'platform/sdl', '-I', ROOT / 'port/include']
    if args.sanitize:
        flags += ['-fsanitize=address,undefined', '-fno-sanitize-recover=all']
    with tempfile.TemporaryDirectory(prefix='vibe-check-') as folder:
        def run(name, source, *extra):
            output = Path(folder) / name
            subprocess.run([*flags, source, *extra, '-o', output], cwd=folder, check=True)
            subprocess.run([output], cwd=folder, check=True)
        run('preferences', HERE / 'preferences_test.cpp', '-DRA2_NATIVE_YR=1')
        run('clock', HERE.parent / 'faithful/performance/pace/test.cpp')
        run('overlay', HERE / 'overlay_test.cpp', '-I', sdl, lib, '-Xlinker', '-rpath', '-Xlinker', lib.parent)


if __name__ == '__main__':
    main()
