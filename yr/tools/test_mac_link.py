# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the release linker's staging without a compiler or a game install."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import mac_link


class LinkStaging(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='link test ')
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.unit = self.root/'gen-yr/units/example.cpp.o'
        self.glue = self.root/'yr/glue/example.cpp.o'
        for i, path in enumerate((self.unit, self.glue)):
            path.parent.mkdir(parents=True)
            path.write_bytes(bytes([i]))
        self.inputs = self.root/'link_inputs.txt'
        self.inputs.write_text(f'{self.unit}\n{self.glue}\nlibra2_port.a\n')
        self.args = ['c++', 'keep.o', str(self.glue), str(self.unit), 'libra2_port.a', '-o', 'game']

    def test_changes_touch_only_copies(self):
        times = [p.stat().st_mtime_ns for p in (self.unit, self.glue)]
        paths, cmd = mac_link.prepare(self.inputs, self.args, self.root/'stage')
        unit, glue = map(Path, paths.read_text().splitlines())
        self.assertEqual(cmd, ['c++', 'keep.o', str(glue), str(unit), 'libra2_port.a', '-o', 'game'])
        self.assertEqual(unit.read_bytes(), b'\0')
        self.assertEqual(glue.read_bytes(), b'\1')
        self.assertIn('/gen-yr/units/', str(unit))
        self.assertNotIn('/gen-yr/units/', str(glue))
        unit.write_bytes(b'changed')
        self.assertEqual(self.unit.read_bytes(), b'\0')
        self.assertEqual(times, [p.stat().st_mtime_ns for p in (self.unit, self.glue)])

    def test_inconsistent_inputs_fail_before_link(self):
        for args in (self.args[:3], self.args+[str(self.unit)]):
            with patch('mac_link.subprocess.run') as run, self.assertRaises(ValueError):
                mac_link.main(self.inputs, args)
            run.assert_not_called()
        self.assertFalse(list(self.root.glob('link-*')))

    def test_failure_aborts_and_cleans_up(self):
        with patch('mac_link.subprocess.run', side_effect=subprocess.CalledProcessError(1, 'test')) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                mac_link.main(self.inputs, self.args)
            self.assertEqual(run.call_count, 1)
        self.assertFalse(list(self.root.glob('link-*')))


if __name__ == '__main__':
    unittest.main()
