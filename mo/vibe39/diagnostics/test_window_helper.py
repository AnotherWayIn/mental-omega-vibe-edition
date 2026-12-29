# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline window-helper checks. Never open a game or request focus."""
from contextlib import nullcontext
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from diagnostics import menu_resume, visibility
from diagnostics.window_helper import window_helper
import pair
import waves
import windowed


class WindowHelperTests(unittest.TestCase):
    def test_shared_builder(self):
        for driver in (pair, waves, visibility, menu_resume, windowed):
            self.assertIs(driver.window_helper, window_helper)

    def test_disabled_needs_no_compiler(self):
        with patch.object(subprocess, 'run') as compile_tool, window_helper(False) as helper:
            self.assertIsNone(helper)
            compile_tool.assert_not_called()

    def test_lan_selection_without_launching(self):
        with tempfile.TemporaryDirectory() as folder:
            binary = Path(folder) / 'probe'
            binary.write_bytes(b'RA2_NATIVE_TEST_LAN_LOOPBACK')
            for flags, index in (([], None), (['--visible'], 0), (['--visible', '--hide'], 0),
                                 (['--snap', '--show-guest'], 1)):
                args = ['pair.py', '--lan', '--binary', str(binary), *flags]
                with patch.object(sys, 'argv', args), patch.object(pair, 'run_match') as play, \
                        patch.object(pair, 'window_helper', return_value=nullcontext('stub')) as helper:
                    pair.run.__wrapped__()  # omit only the persistent test-session lock
                    helper.assert_called_once_with(index is not None)
                    self.assertEqual(play.call_args.args[-2:], (index, 'stub'))

    def test_failed_build_does_not_enter_workload(self):
        error = subprocess.CalledProcessError(1, 'clang++')
        with patch.object(subprocess, 'run', side_effect=error) as compile_tool:
            with self.assertRaises(subprocess.CalledProcessError), window_helper():
                self.fail('Workload started after compiler failure')
        self.assertFalse(Path(compile_tool.call_args.args[0][-1]).parent.exists())

    @unittest.skipUnless(sys.platform == 'darwin', 'AppKit requires macOS')
    def test_compiled_tool_rejects_invalid_and_unrelated_targets(self):
        with window_helper() as helper:
            self.assertTrue(os.access(helper, os.X_OK))
            fake = helper.parent / 'MentalOmega'
            for action in ('show', 'hide', 'unhide'):
                # This Python process is the helper's parent, never its sibling.
                for pid, status in (('0', 2), (str(os.getpid()), 3)):
                    result = subprocess.run([helper, action, pid, fake], capture_output=True, timeout=5)
                    self.assertEqual(result.returncode, status, result.stderr)
                    self.assertEqual(result.stdout, b'')
        self.assertFalse(helper.parent.exists())


if __name__ == '__main__':
    unittest.main()
