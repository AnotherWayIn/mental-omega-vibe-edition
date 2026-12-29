# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the live Modern texture acknowledgements in a displayed game log."""
from pathlib import Path
import plistlib
import re


WORLD_RELEASES = ('39.4', '39.5', '39.6', '39.7')
WORLD_FOLDERS = tuple('ready'+build.replace('.', '') for build in WORLD_RELEASES)
LOADS = (
    'mo-atlas: loaded damage layer 2560x2048',
    'mo-atlas: loaded 448 turret projections 1536x2560',
    'mo-atlas: loaded 192 indexed headings and 30 rotating tower poses',
    'mo-atlas: loaded 358 moving assemblies 2048x2304',
)
PORT = re.compile(r'^ra2_port: (.+?\.app/Contents)/Resources/Game/gamemd\.exe \(size ', re.M)
FAILURE = re.compile(r'^mo-atlas: .*?(?:unavailable|failed|fallback|using standard)|'
                     r'standard upload|falling back to standard', re.M | re.I)


def bundle_version(contents):
    return str(plistlib.loads((contents/'Info.plist').read_bytes())['CFBundleVersion'])


def needs_art(text, *, executable=None, build=None):
    """Development copies report build 39. Check the stage as well as the version.

    For historical battle reports trust the recorded build, since an installed
    executable at the same path may have been replaced in the meantime.
    """
    paths = [Path(s) for s in PORT.findall(text)]
    if executable is not None:
        paths.append(Path(executable).parent.parent)
    if build in WORLD_RELEASES:
        return True
    for contents in paths:
        for part in contents.parts:
            stage = re.fullmatch(r'dev([1-9][0-9]*)', part)
            if ((stage and int(stage[1]) >= 144) or part in WORLD_FOLDERS or
                    re.fullmatch(r'trial39[45]-dev[1-9][0-9]*', part)):
                return True
        if build is None and (contents/'Info.plist').is_file() and bundle_version(contents) in WORLD_RELEASES:
            return True
    return False


def check_art(text):
    """Require an intact load sequence before the first live atlas.

    SDL can replace the instance map on resize without reloading static
    textures. A new static bank, however, must acknowledge all four again.
    """
    failure = FAILURE.search(text)
    if failure:
        raise ValueError('Modern artwork failed to load or upload: '+failure[0])
    pending = []
    accepted = active = False
    for line in re.findall(r'^mo-atlas: .*$', text, re.M):
        if line.startswith('mo-atlas: loaded '):
            pending.append(line)
        bank = re.fullmatch(r'mo-atlas: \d+ additional cells in \d+x\d+', line)
        live = re.fullmatch(r'mo-atlas: active [1-9]\d*x[1-9]\d*', line)
        if bank or (live and (pending or not accepted)):
            if tuple(pending) != LOADS:
                raise ValueError('Incomplete or unexpected Modern artwork loads: '+repr(pending))
            pending.clear()
            accepted = True
            # The previous texture cannot certify the next bank's upload.
            active = False
        if live:
            active = True
    if pending or not active:
        raise ValueError('Missing live Modern atlas or incomplete reload')
