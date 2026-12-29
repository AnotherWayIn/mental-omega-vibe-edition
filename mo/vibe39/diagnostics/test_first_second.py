# SPDX-License-Identifier: GPL-3.0-or-later
"""Boundary checks for first_second.py. No stored logs or Metal needed."""
import io
import unittest
from contextlib import redirect_stdout

from first_second import SECOND, count, first_second


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.stamps = [20_000_000 + i*18_000_000 for i in range(60)]

    def test_exclude_end(self):
        self.assertEqual(count([9, 10, 11, SECOND+9, SECOND+10], 10), 3)

    def run_window(self, stamps, offsets=(0, 100), anchor=50):
        with redirect_stdout(io.StringIO()):
            return first_second('test', 0, stamps, offsets, anchor)

    def test_at_floor(self):
        self.assertEqual(self.run_window(self.stamps[1:]), 54)

    def test_slow(self):
        with self.assertRaisesRegex(ValueError, 'below'):
            self.run_window(self.stamps[2:])

    def test_invalid_series(self):
        for stamps in (self.stamps[:-8], self.stamps[::-1], [self.stamps[0]]+self.stamps,
                       [0]+self.stamps, [], [0], [1]+self.stamps):
            with self.subTest(first=stamps[:2]), self.assertRaises(ValueError):
                self.run_window(stamps)

    def test_clock_boundary(self):
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            self.run_window(sorted(self.stamps+[SECOND+12]))
        with self.assertRaisesRegex(ValueError, 'anchor'):
            self.run_window(self.stamps, anchor=101)


if __name__ == '__main__':
    unittest.main()
