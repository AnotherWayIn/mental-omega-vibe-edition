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
    'EREALITY': '7c1c7ff6b8f360426bf70c5c28db2efc77385c8a8fe920cc40f4face1e0ec9f9',
    'EMIGDAL': '5779609b6a2b6a8d124960928b6d0b7e44a8e2bc5b9369c52cd4e6c9cfd56441',
    'FCAPSULE': '84178d86e5ef93241980b9167297209edf6a1a0460b88a94a0a4a7d220a4ed6b',
    'ETACI': 'a3f40b5fb0f2efc332e5399ccc708d3327f0c759294b10053fba5df7b5601790',
    'SROAD': '93351dff6f18cb6f107fa0bd065b13a5c6e8c2b60a729256e099ea501aeadd83',
    'AREDDAWN': 'e911e2bde0d52dafa9cf37abae01146752f572734b325519e9fee16aeeb0b182',
    'SBLEED': '7eb76358e606c1f80521d4750fc565e55b179a1fb5795409805fb0b53f41a575',
    'EPEACE': 'f8e4df65ca81437c8a4fa390e8c393de227b75702dfe2539ba4eafe26e22dd9c',
    'FNOBODY': '419becab0151bb0dee50517d7760713976a292b538800e6d750075f7754a8e86',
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


def blast_errors(trace, mission):
    """Check the intended warhead and radius, independently of the opening checks."""
    events = re.findall(r'^mo-spread f(\d+) (\S+) radius (\d+)$', trace, re.M)
    if mission != 'FCAPSULE':
        required = {
            'EREALITY': {('60', 'SP_LibraHealWH', '20')},
            'EMIGDAL': {('270', 'GanzirShieldWH', '66'), ('270', 'BabelShieldWH', '255')},
        }[mission]
        return [f'missing {name} radius {radius} at {tick}'
                for tick, name, radius in sorted(required.difference(events))]

    # The two allied guards are close enough to attack each other if the
    # map's long house lists were truncated. Check both directions.
    errors = []
    houses = {}
    for name, index, mask in re.findall(r'^mo-allies (PsiCorps House|Tesla House) h(\d+) mask ([\da-f]+)$',
                                         trace, re.M):
        houses[name] = int(index), int(mask, 16)
    if len(houses) != 2:
        errors.append('missing patrol alliances')
    else:
        psi, tesla = houses['PsiCorps House'], houses['Tesla House']
        if (psi[0] == tesla[0] or max(psi[0], tesla[0]) >= 32 or
                not psi[1] & (1 << tesla[0]) or not tesla[1] & (1 << psi[0])):
            errors.append('patrol alliances differ')
    orders = re.findall(r'^harness-order (\d+) (units|kill) ESDR: (-?\d+)$', trace, re.M)
    if orders != [('10', 'units', '5'), ('31', 'units', '5'), ('359', 'units', '5'),
                  ('390', 'kill', '1'), ('480', 'units', '4')]:
        errors.append('unexpected patrol counts or orders')
    warnings = [event for event in events if event[1] == 'PatrolDroneWarningWH']
    if warnings != [('390', 'PatrolDroneWarningWH', '18')]:
        errors.append('expected exactly one radius-18 patrol warning on tick 390')
    if not re.search(r'^mo-spread f390 PatrolDroneWarningWH radius 18\n'
                     r'harness-kill ESDR result 4\nharness-order 390 kill ESDR: 1$', trace, re.M):
        errors.append('the patrol warning did not accompany destruction of the selected drone')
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
