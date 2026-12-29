#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply the two Mach-O link fixups to private copies of the compiler outputs.

Ninja records the modification times of those outputs with their header
dependencies. Changing them in place forces another compile on every build.
Keep the original link order, including host, runtime and library arguments.
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent


def prepare(inputs, command, folder):
    # The existing tools use the original input order to resolve duplicate
    # symbols, and distinguish the generated units from the glue by directory.
    mapping = {}
    sources = [Path(row) for row in inputs.read_text().splitlines() if row.endswith('.o')]
    originals = {src.resolve() for src in sources}
    if not sources or len(originals) != len(sources):
        raise ValueError('Missing or duplicate Mach-O inputs')
    for subdir in ('gen-yr/units', 'yr/glue'):
        (folder/subdir).mkdir(parents=True)
    for src in sources:
        group = Path(*src.parts[-3:-1])
        if group.as_posix() not in ('gen-yr/units', 'yr/glue'):
            raise ValueError('Unexpected Mac link input '+src.name)
        dst = folder/group/src.name
        if dst.exists():
            raise ValueError('Duplicate staged filename '+src.name)
        shutil.copyfile(src, dst)
        mapping[src.resolve()] = dst
    link = list(command)
    seen = set()
    for i, arg in enumerate(link):
        if arg.endswith('.o'):
            src = Path(arg).resolve()
            if src in mapping:
                if src in seen:
                    raise ValueError('Repeated link argument '+src.name)
                link[i] = str(mapping[src])
                seen.add(src)
    if seen != originals:
        raise ValueError('The Mac link command does not match the object list')
    paths = folder/'inputs.txt'
    paths.write_text(''.join(str(p)+'\n' for p in mapping.values()))
    return paths, link


def main(inputs, command):
    with tempfile.TemporaryDirectory(dir=inputs.parent, prefix='link-') as temp:
        copies, link = prepare(inputs, command, Path(temp))
        subprocess.run([sys.executable, '-B', HERE.parents[1]/'tools/weaken_duplicates.py',
                        '--inputs', copies, '--report', inputs.parent/'duplicates.json'], check=True)
        subprocess.run([sys.executable, '-B', HERE/'defer_initializers.py', '--inputs', copies], check=True)
        subprocess.run(link, check=True)


if __name__ == '__main__':
    main(Path(sys.argv[1]), sys.argv[2:])
