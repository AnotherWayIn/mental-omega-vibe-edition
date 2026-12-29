# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep single-player checks on one installed build, even with older apps nearby."""
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path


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


def has_receipt(lines, digest):
    receipts = [line for line in lines if line.startswith('Verified app SHA-256 ')]
    return receipts == ['Verified app SHA-256 '+digest]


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
