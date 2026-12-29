# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep single-player checks on one installed build, even with older apps nearby."""
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re


def selected_app():
    default = Path(__file__).resolve().parents[2] / 'Mental Omega Vibe Edition.app'
    return Path(os.environ.get('MO_TEST_APP') or default).expanduser().resolve()


def verify_inputs(binary, data):
    """The suite pins both paths and the executable. Standalone tests allow overrides."""
    expected = os.environ.get('MO_TEST_SHA256')
    if expected is None:
        return
    contents = selected_app() / 'Contents'
    if (binary.resolve(strict=True) != contents / 'MacOS/MentalOmega' or
            data.resolve(strict=True) != contents / 'Resources/Game'):
        raise ValueError('The test executable and data must come from the selected app')
    with binary.open('rb') as stream:
        actual = file_digest(stream, 'sha256').hexdigest()
    if actual != expected:
        raise ValueError('The selected executable changed during the test')
    print('Verified app SHA-256', actual, flush=True)


def mission_data(directory, name):
    """Use the same expansion precedence as the campaign progression test."""
    from content import Mix
    for path in sorted(directory.glob('expandmd*.mix'), reverse=True):
        data = Mix(path).get(name)
        if data is not None:
            return data
    raise FileNotFoundError(f'{name} is missing from the selected app expansions')


# Original 3.3.6 inputs used when recording these orders. No second installation needed.
SCENARIOS = {
    'AGARDENER': 'bbd07a9d8f3a367a2e9ab8fb7eef3d8ed1c2c5e67e86c40f59d444d6c013bca5',
    'SJUGGER': '3d3a3d5cfbc632ec478fa2247b486c61e5d2e805016a002d0464351df97c6e6b',
    'ADEMON': '2f64a3908b957c35627177d8c1e8d0e95c60944b9f44361fe48c4def77c57822',
}
CAMPAIGN_FILES = {
    'rulesmd.ini': '8607e14e36a3bfeef16427f739123605baa92d094b8370a5f47253dfda29b747',
    'aimd.ini': '37eb28e4881f740ccf499a9ba7613f147bdee154f3a28122ec2068f88e6fabf5',
    'artmd.ini': 'f60a56801c3b78cd773ea706e7fb99d0ede44c8db881c7c83b104693c60b9b72',
}


def check_campaign(game, mission):
    name = mission+'.MAP'
    if any(file.name.upper() == name for file in game.iterdir()):
        raise ValueError('Loose map override of '+name)
    actual = sha256(mission_data(game, name)).hexdigest()
    if actual != SCENARIOS[mission]:
        raise ValueError('Unexpected stock map for '+mission)
    for key, expected in CAMPAIGN_FILES.items():
        with (game/key).open('rb') as stream:
            if file_digest(stream, 'sha256').hexdigest() != expected:
                raise ValueError('Unexpected campaign data in '+key)
    return actual


def has_receipt(lines, digest):
    receipts = [line for line in lines if line.startswith('Verified app SHA-256 ')]
    return receipts == ['Verified app SHA-256 '+digest]


def catalog_errors(trace, scenario, level, checkpoints, exit_code):
    """A successful start must stay on the chosen scenario and difficulty."""
    errors = []
    starts = re.findall(r'^scenario: starting (\S+)', trace, re.M)
    if [name.upper() for name in starts] != [scenario.upper()]:
        errors.append(f'expected only {scenario}, got {starts}')
    levels = set(re.findall(r'^mo-level (.*)$', trace, re.M))
    if levels != {f'player {level} cpu {2-level}'}:
        errors.append('missing or inconsistent campaign difficulty')
    probes = re.findall(r'^harness-order (\d+) rects: (.*)$', trace, re.M)
    if probes != [(str(frame), '1') for frame in checkpoints]:
        errors.append(f'expected checkpoints {checkpoints}, got {probes}')
    # A UI probe alone does not demonstrate that the world was simulated.
    end = checkpoints[-1]
    ticks = re.findall(r'^soak-digest (\d+) [0-9a-f]{8} technos \d+ ', trace, re.M)
    if [int(t) for t in ticks if int(t) <= end] != list(range(120, end+1, 120)):
        errors.append('missing or repeated simulation sample')
    if 'mo-airburst' in trace:
        errors.append('unresolved airburst weapon')
    if exit_code:
        errors.append(f'exit {exit_code}')
    if re.findall(r'^host: (quit requested|quitting)$', trace, re.M) != ['quit requested', 'quitting']:
        errors.append('no scripted exit')
    fault = re.search(r'^.*(?:signal \d+|unrecovered|assertion failed|fatal error|crash:|'
                      r'force-end:|mo-sync: state mismatch|^resume: loaded|^soak-end ).*$', trace, re.M | re.I)
    if fault:
        errors.append(fault.group(0)[:140])
    return errors


def write_test_map(directory, name, payload):
    """Only add overrides to a real disposable directory, never through a copied link."""
    if directory.resolve(strict=True) != directory or Path(name).name != name:
        raise ValueError('Unexpected map override path')
    with (directory/name).open('xb') as stream:
        stream.write(payload)


def saved_games(reports, writer, *, record=False):
    """Bind the three cold-launch samples to one successful single-player suite."""
    from saves import VERSION
    reports = reports.resolve(strict=True)
    writer = writer.resolve(strict=True)
    digest = sha256((writer/'Contents/MacOS/MentalOmega').read_bytes()).hexdigest()
    proof = {'app': str(writer), 'sha256': digest, 'logs': {}, 'saves': {}}
    cases = []
    for report, scenario, pattern in [
        ('menu', 'BLOODFEUDREDUX.YRM', 'w/SAVE????.SAV'),
        ('mission', 'EPEACE.MAP', f'w/EPEACE.MO{VERSION & 0xffff:03X}.sav'),
        ('midmission', 'SROAD.MAP', 'profile/WATCH.SAV'),
    ]:
        raw = (reports/(report+'.log')).read_bytes()
        lines = raw.decode(errors='replace').splitlines()
        if not has_receipt(lines, digest):
            raise ValueError(f'Missing, duplicate or mismatched app receipt for {report}')
        folder = Path(lines[0]).resolve(strict=True)
        if folder.parent != reports.parent:
            raise ValueError('Unexpected test profile outside the reports folder tree')
        save, = folder.glob(pattern)
        if save.resolve(strict=True) != save:
            raise ValueError('Unexpected symlink in a test save path')
        proof['logs'][report] = sha256(raw).hexdigest()
        with save.open('rb') as stream:
            proof['saves'][scenario] = file_digest(stream, 'sha256').hexdigest()
        cases.append((scenario, save))
    path = reports/'verified.json'
    if record:
        with path.open('x') as output:
            json.dump(proof, output, indent=2)
    elif not path.is_file() or json.loads(path.read_bytes()) != proof:
        raise ValueError('Use an intact test_solo.py report and its original writer app')
    return cases
