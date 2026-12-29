# SPDX-License-Identifier: GPL-3.0-or-later
"""Recover or verify the exact shader submitted by the dev167 private client."""
from argparse import ArgumentParser
from hashlib import sha256
import mmap
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
CLIENT = HERE.parents[1] / 'dev167/private/Mental Omega Vibe Edition.app/Contents/MacOS/MentalOmega'
PIN = HERE / 'dev167.metal'
CLIENT_SHA = '7da30aedd20b0fafeb36b95907dd261b5b76193ad1fb25c18cb0180c13cfe87c'
MSL_SHA = 'caa09ac1ef1de0e4fb657bd802f8945bb86785d973d617af4777b2c3f073ad61'
START = b'\n#include <metal_stdlib>\nusing namespace metal;\nstruct Input {\n'


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def checked(raw):
    require(len(raw) == 426340 and sha256(raw).hexdigest() == MSL_SHA, 'Wrong dev167 shader')
    return raw.decode('utf-8')


def extract():
    # The executable embeds the C++ concatenation, including all generated
    # includes and expanded macros. Exclude the terminating NUL, as install does.
    with CLIENT.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as client:
        require(sha256(client).hexdigest() == CLIENT_SHA, 'Wrong dev167 client')
        a = client.find(START)
        require(a > 0 and not client[a-1] and client.find(START, a+1) < 0, 'Ambiguous dev167 MSL')
        b = client.find(b'\0', a)
        require(b > a, 'Missing MSL terminator')
        raw = client[a:b]
        checked(raw)
        return raw


def signature(source):
    def one(pattern):
        matches = re.findall(pattern, source, re.S)
        require(len(matches) == 1, 'Missing or ambiguous Metal layout: ' + pattern)
        return ' '.join(matches[0].split())
    return (one(r'struct Input\s*\{[^}]+\};'), one(r'struct Params\s*\{[^}]+\};'),
            one(r'fragment float4 main0\([^{]+\)\s*\{'))


def reference(metal, atlas):
    ref = checked(PIN.read_bytes())
    require(signature(metal.split('struct Pipeline {', 1)[0]) == signature(ref), 'Changing the fragment ABI needs a new comparison')
    require('info.num_samplers = 12;' in metal and 'info.num_uniform_buffers = 1;' in metal
            and 'static_assert(sizeof(Params)==896,' in metal and 'desc.num_sampler_bindings = 11;' in atlas,
            'Expected dev167 SDL shader layout')
    return ref


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--pin', action='store_true', help='Create a missing local pin, never replace one')
    args = parser.parse_args()
    blob = extract()
    if args.pin and not PIN.exists():
        with PIN.open('xb') as file:
            file.write(blob)
    require(PIN.read_bytes() == blob, 'Pinned shader differs from dev167')
    print('PASS dev167', CLIENT_SHA, 'MSL', MSL_SHA, len(blob), 'bytes')
