# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the single-player suite's app selection without running a game."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import content
from saves import VERSION
from solo_app import (blast_errors, catalog_errors, has_receipt, mission_data, saved_games, selected_app,
                      verify_inputs, write_test_map)


class MissionStarts(unittest.TestCase):
    def test_stays_on_requested_mission_and_difficulty(self):
        trace = (
            'scenario: starting Test.map\nmo-level player 2 cpu 0\nmo-level player 2 cpu 0\n'
            'harness-order 30 rects: 1\nsoak-digest 120 123456ab technos 56 player 3\n'
            'harness-order 120 rects: 1\nhost: quit requested\nhost: quitting\n'
        )

        def errors(log, code=0):
            return catalog_errors(log, 'TEST.MAP', 2, [30, 120], code)

        self.assertEqual(errors(trace), [])
        for bad in (trace+'scenario: starting Other.map\n', trace+'mo-level player 0 cpu 2\n',
                    trace.replace('soak-digest 120', 'soak-digest 240'),
                    trace.replace('30 rects: 1', '30 rects: 10'),
                    trace.replace('host: quit requested', 'interrupted'),
                    trace+'unrecovered error\n', trace+'mo-airburst\n', trace+'force-end: win\n',
                    trace+'crash: terminated\n', trace+'mo-sync: state mismatch\n',
                    trace+'resume: loaded PREVIOUS.SAV\n', trace+'soak-end TEST.MAP lost at frame 85\n'):
            with self.subTest(log=bad):
                self.assertTrue(errors(bad))
        self.assertTrue(errors(trace, 1))


class MissionEffects(unittest.TestCase):
    def test_campaign_specific_radii(self):
        first = 'mo-spread f60 SP_LibraHealWH radius 20\n'
        second = 'mo-spread f270 GanzirShieldWH radius 66\nmo-spread f270 BabelShieldWH radius 255\n'
        self.assertFalse(blast_errors(first, 'EREALITY'))
        self.assertFalse(blast_errors(second, 'EMIGDAL'))
        self.assertTrue(blast_errors(first, 'EMIGDAL'))
        self.assertTrue(blast_errors(second, 'EREALITY'))
        self.assertTrue(blast_errors(second.replace('255', '25'), 'EMIGDAL'))
        self.assertTrue(blast_errors(second.replace('f270', 'f271'), 'EMIGDAL'))

    def test_patrol_warning_only_on_confirmed_loss(self):
        trace = (
            'mo-allies PsiCorps House h6 mask 20000040\nmo-allies Tesla House h29 mask 20000040\n'
            'harness-order 10 units ESDR: 5\nharness-order 31 units ESDR: 5\n'
            'harness-order 359 units ESDR: 5\nmo-spread f390 PatrolDroneWarningWH radius 18\n'
            'harness-kill ESDR result 4\nharness-order 390 kill ESDR: 1\nharness-order 480 units ESDR: 4\n'
        )
        self.assertFalse(blast_errors(trace, 'FCAPSULE'))
        for old, new in [('h6 mask 20000040', 'h6 mask 00000040'), ('h29 mask 20000040', 'h29 mask 20000000'),
                         ('31 units ESDR: 5', '31 units ESDR: 4'), ('f390', 'f30'), ('radius 18', 'radius 17'),
                         ('result 4', 'result 1'), ('kill ESDR: 1', 'kill ESDR: -1'),
                         ('480 units ESDR: 4', '480 units ESDR: 5'), ('PatrolDroneWarningWH', 'OtherWH'),
                         ('mo-spread', 'mo-spread f30 PatrolDroneWarningWH radius 18\nmo-spread')]:
            with self.subTest(change=(old, new)):
                self.assertTrue(blast_errors(trace.replace(old, new), 'FCAPSULE'))


class Selection(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.app = self.root/'Public/Mental Omega Vibe Edition.app'
        self.exe = self.app/'Contents/MacOS/MentalOmega'
        self.data = self.app/'Contents/Resources/Game'
        self.exe.parent.mkdir(parents=True)
        self.data.mkdir(parents=True)
        self.exe.write_bytes(b'public')
        self.digest = sha256(b'public').hexdigest()
        env = patch.dict(os.environ, MO_TEST_APP=str(self.app), MO_TEST_SHA256=self.digest)
        env.start()
        self.addCleanup(env.stop)

    def test_default_and_override(self):
        self.assertEqual(selected_app(), self.app)
        del os.environ['MO_TEST_APP']
        self.assertEqual(selected_app(), Path(__file__).resolve().parents[2]/'Mental Omega Vibe Edition.app')

    def test_receipt_requires_matching_app_and_data(self):
        output = StringIO()
        with redirect_stdout(output):
            verify_inputs(self.exe, self.data)
        self.assertEqual(output.getvalue().splitlines(), ['Verified app SHA-256 '+self.digest])
        other = self.root/'other'
        other.write_bytes(self.exe.read_bytes())
        for exe, data in [(other, self.data), (self.exe, self.root)]:
            with self.assertRaises(ValueError):
                verify_inputs(exe, data)
        self.exe.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            verify_inputs(self.exe, self.data)

    def test_developer_overrides_remain_available(self):
        del os.environ['MO_TEST_SHA256']
        verify_inputs(self.root/'development', self.data)

    def test_receipt_must_be_unique(self):
        marker = 'Verified app SHA-256 '+self.digest
        for group in [[], [marker, marker], [marker, 'Verified app SHA-256 other']]:
            self.assertFalse(has_receipt(group, self.digest))

    def test_relaunch_rejects_incomplete_or_mixed_saves(self):
        reports = self.root/'solo-logs'
        reports.mkdir()
        for case, sample in [('menu', 'w/SAVE0001.SAV'),
                             ('mission', f'w/EPEACE.MO{VERSION & 0xffff:03X}.sav'),
                             ('midmission', 'profile/WATCH.SAV')]:
            folder = self.root/case
            path = folder/sample
            path.parent.mkdir(parents=True)
            path.write_bytes(case.encode())
            (reports/(case+'.log')).write_text(f'{folder}\nVerified app SHA-256 {self.digest}\n')
        with self.assertRaises(ValueError):
            saved_games(reports, self.app)
        expected = saved_games(reports, self.app, record=True)
        self.assertEqual(saved_games(reports, self.app), expected)
        other = self.root/'Other.app'
        binary = other/'Contents/MacOS/MentalOmega'
        binary.parent.mkdir(parents=True)
        binary.write_bytes(self.exe.read_bytes())
        with self.assertRaises(ValueError):
            saved_games(reports, other)
        expected[0][1].write_bytes(b'changed')
        with self.assertRaises(ValueError):
            saved_games(reports, self.app)

    def test_override_cannot_replace_an_existing_map_or_follow_links(self):
        write_test_map(self.data, 'OK.MAP', b'ok')
        source = self.data/'OK.MAP'
        (self.data/'COPY.MAP').symlink_to(source)
        for name in ['OK.MAP', 'COPY.MAP']:
            with self.assertRaises(FileExistsError):
                write_test_map(self.data, name, b'wrong')
        link = self.root/'linked'
        link.symlink_to(self.data)
        with self.assertRaises(ValueError):
            write_test_map(link, 'OTHER.MAP', b'wrong')
        self.assertEqual(source.read_bytes(), b'ok')
        self.assertFalse((self.data/'OTHER.MAP').exists())

    def test_mission_uses_installed_priority(self):
        for n, payload in [(96, b'earlier'), (97, b'current')]:
            raw = struct.pack('<IHIIII', 0, 1, len(payload), content.file_id('TEST.MAP'), 0, len(payload))
            (self.data/f'expandmd{n}.mix').write_bytes(raw+payload)
        with patch.object(content, 'source_mixes', side_effect=AssertionError):
            self.assertEqual(mission_data(self.data, 'TEST.MAP'), b'current')
            with self.assertRaises(FileNotFoundError):
                mission_data(self.data, 'ABSENT.MAP')


if __name__ == '__main__':
    unittest.main()
