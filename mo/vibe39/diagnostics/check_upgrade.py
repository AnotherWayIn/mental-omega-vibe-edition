# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-check the five test_saves.py --load-app runs against the local release."""
import argparse
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import plistlib
import re


HERE = Path(__file__).resolve().parents[1]
READY = HERE/'patch/ready'
IDENTITIES = {'private': 'local.mo.arm64', 'public': 'local.mo.native.public'}
PLAN = {
    '1914': ('private', 2, 11),
    'Islands': ('public', 4, 9),
    'Campaign': ('public', None, 447),
    'EMPCap': ('private', 6, None),
    'EffectsCap': ('public', 3, None),
}


@lru_cache(maxsize=None)
def identity(contents):
    meta = plistlib.loads((contents/'Info.plist').read_bytes())
    exe = contents/'MacOS'/meta['CFBundleExecutable']
    with exe.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return f"{meta['CFBundleVersion']} {meta['CFBundleIdentifier']} {digest}"


def main():
    if not __debug__:
        raise RuntimeError('Run without -O for validation')
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--to',choices=('39.1','39.2'),default='39.1')
    cli.add_argument('--trial-stage',help='Compare isolated 39.2 test bundles, e.g. dev46')
    args=cli.parse_args()
    if args.trial_stage and (args.to!='39.2' or not re.fullmatch(r'dev[1-9][0-9]*',args.trial_stage)):
        cli.error('--trial-stage requires --to 39.2 and devNN')
    evidence = json.loads((READY/'evidence.json').read_text())
    target=args.to
    if target=='39.1':
        source='39'
        old, new = evidence['original'], evidence['hashes']
        prefix='upgrade'
    else:
        if args.trial_stage:
            folder=HERE/'patch'/('trial392-'+args.trial_stage)
            second=json.loads((folder/'trial.json').read_text())
            assert second['stage']==args.trial_stage and folder.resolve(strict=True)==folder
        else:
            second=json.loads((HERE/'patch/ready392/evidence.json').read_text())
        assert second['revision']==target and evidence['revision']=='39.1'
        source=evidence['revision']
        old, new=evidence['hashes'],second['hashes']
        prefix='upgradeTrial'+args.trial_stage[3:] if args.trial_stage else 'upgrade392'
    total = 0
    roots = set()
    for label, (role, cap, roster) in PLAN.items():
        report = (HERE/f'{prefix}{label}.log').read_text().splitlines()
        assert report[-1] == 'PASS save, fresh-process load, re-save and second fresh-process load'
        root = Path(report[0]).resolve(strict=True)
        assert root.parent == HERE.parent and root.name.startswith('save-roundtrip-')
        assert root not in roots
        roots.add(root)
        writer = f"{source} {IDENTITIES[role]} {old[role]}"
        reader = f"{target} {IDENTITIES[role]} {new[role]}"
        assert report[1:3] == ['Writer '+writer, 'Reader '+reader]
        stages = ['save', 'reload', 'reload-again']
        if label == 'Campaign':
            stages.extend(['auto-reload', 'auto-reload-again'])
        elif roster:
            stages.append('load-dialog')
            assert all(any(l.startswith('PASS in-game '+k+' Game dialog') for l in report) for k in ('Save','Load'))
        assert sorted(f.stem for f in root.glob('*.log')) == sorted(stages)
        for stage in stages:
            log = (root/(stage+'.log')).read_text(errors='replace')
            match = re.search(r'^ra2_port: (.*?\.app/Contents)/Resources/Game/gamemd\.exe \(size ', log, re.M)
            assert match, (label, stage)
            recorded=Path(match[1])
            if stage!='save' and args.trial_stage:
                assert recorded==folder/role/'Mental Omega Vibe Edition.app/Contents'
            assert identity(recorded) == (writer if stage=='save' else reader), (label, stage)
            assert f'{stage} log warnings 0' in report
            if cap is not None:
                levels = re.findall(r'^mo-economy tick \d+ use \d+ output \d+ level (\d+)', log, re.M)
                assert levels and int(levels[-1])==cap, (label, stage)
                if stage=='load-dialog':
                    assert '10' in levels and levels.index('10') < len(levels)-1
            if stage!='save':
                assert re.search(r'^run-to:\s+milestone frames\s+\+\d+ ms\s+300$', log, re.M)
                total += 1
        if roster:
            assert sum(line.startswith(f'PASS restored owner, type, health and position of {roster} ')
                       for line in report) == len(stages)-1
        elif label=='EMPCap':
            assert report.count('PASS EMP recovery at original frame 272') == 2
        else:
            assert sum(line.endswith('armor returned to normal at frame 314') for line in report)==2
        print('PASS', label, role, 'level', cap or 'mission', len(stages)-1, 'loads')
    if args.trial_stage:
        print('Verified isolated trial bundles',args.trial_stage)
    print('PASS', len(roots), f'separate profiles, {source} writers, {target} readers,', total, 'fresh launches through tick 300')


if __name__ == '__main__':
    main()
