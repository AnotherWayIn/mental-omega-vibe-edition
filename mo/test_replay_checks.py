# SPDX-License-Identifier: GPL-3.0-or-later
"""Negative controls for the campaign verifier, with no game or save required."""
import gzip
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import solo_app
from test_campaign_replay import controls, inspect, milestones, record


class Replays(unittest.TestCase):
    def test_log_preserves_output_and_nonzero_status(self):
        with TemporaryDirectory() as folder:
            for status in [0, 9]:
                target = Path(folder)/f'{status}.log.gz'
                command = [sys.executable, '-IBc', f'import sys; print("stage"); sys.exit({status})']
                if status:
                    with self.assertRaises(subprocess.CalledProcessError) as error:
                        record(command, os.environ, target)
                    self.assertEqual(error.exception.returncode, status)
                else:
                    self.assertEqual(record(command, os.environ, target), b'stage\n')
                self.assertEqual(gzip.decompress(target.read_bytes()), b'stage\n')

    def test_only_unmodified_campaign_files_are_accepted(self):
        expected = sha256(b'test fixture').hexdigest()
        with TemporaryDirectory() as tmp, \
                patch.object(solo_app, 'SCENARIOS', {'TEST': expected}), \
                patch.object(solo_app, 'CAMPAIGN_FILES', {'rulesmd.ini': expected}), \
                patch.object(solo_app, 'mission_data', return_value=b'test fixture') as read:
            game = Path(tmp)
            rules = game/'rulesmd.ini'
            rules.write_bytes(b'test fixture')
            self.assertEqual(solo_app.check_campaign(game, 'TEST'), expected)
            rules.write_bytes(b'different rules')
            with self.assertRaises(ValueError):
                solo_app.check_campaign(game, 'TEST')
            rules.write_bytes(b'test fixture')
            read.return_value = b'changed map'
            with self.assertRaises(ValueError):
                solo_app.check_campaign(game, 'TEST')
            read.return_value = b'test fixture'
            (game/'Test.Map').touch()
            with self.assertRaises(ValueError):
                solo_app.check_campaign(game, 'TEST')

    def test_inputs_are_only_orders_probes_and_mouse_controls(self):
        for mission, count in [('ADEMON', 15), ('SJUGGER', 3)]:
            self.assertEqual(len(controls(mission)), count)

    def test_milestones_reject_duplicates_and_permutations(self):
        events = [('one', 12), ('two', 13)]
        self.assertEqual(milestones(events, 'one two'), [12, 13])
        for invalid in [events+events, events[::-1], events[:1], [('one', 2), ('two', 2)]]:
            with self.assertRaises(AssertionError):
                milestones(invalid, 'one two')

    def test_restarted_segment(self):
        first = '3 moveplayer TEST 0 2 4'
        second = '3 moveplayer TEST all 2 5'
        stage = dict(orders=[first, second], stop=22, save_at=10)
        lines = [
            'resume: loaded JUGGER.SAV',
            'harness-order +11 list: 1',
            'harness-order '+first+': 1',
            'harness-order '+second+': 1',
            'harness-save: frame 10: saved LATE.SAV',
            'soak-end SJUGGER.MAP played at frame 22',
        ]

        def check(log):
            return inspect('SJUGGER', stage, 1, 10, '\n'.join(log)+'\n', [])

        self.assertEqual(check(lines), (20, 2))
        with self.assertRaisesRegex(ValueError, 'Order 1 differs'):
            check(lines[:2]+[lines[3], lines[2]]+lines[4:])
        for bad in [['harness-order +9 list: 1']+lines,
                    lines[1:], lines[:-2]+lines[-1:],
                    lines+['force-end: win'], lines+['EVA_MissionFailed'],
                    lines[:-1]+[lines[-1].replace('played', 'lost')]]:
            with self.assertRaises(AssertionError):
                check(bad)


if __name__ == '__main__':
    unittest.main()
