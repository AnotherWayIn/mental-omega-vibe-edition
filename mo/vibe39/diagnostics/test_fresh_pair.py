# SPDX-License-Identifier: GPL-3.0-or-later
"""Small in-memory checks for fresh_pair.py. No clients or live traces."""
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
import unittest

import fresh_pair as check


def fixture(rate=60):
    # Three seconds and the same four drain ticks as the real check.
    args = SimpleNamespace(rate=rate, frames=rate*3+5, sweep=False)
    rows = [(1+i*rate//60, 500+i) for i in range(180)]
    times = {k: [check.SECOND + round(i*check.SECOND/60)] for i, (_, k) in enumerate(rows)}
    starts = [(n, n*check.SECOND//rate) for n in range(1, args.frames)]
    log = 'mo-network: tick 5 send 2 ahead 4 target %d\n' % rate
    log += ''.join(f'mo-step {n} orders {t-10}\n' for n, t in starts)
    profile = SimpleNamespace(returns=rows, callbacks=times, errors=0, steps=starts,
                              crcs={n: ['abcdef01'] for n in range(args.frames)})
    return profile, args, log


class FreshTests(unittest.TestCase):
    def inspect(self, p, a):
        failures = []
        with redirect_stdout(StringIO()) as output:
            check.display(p, a, failures)
        return failures, output.getvalue()

    def test_three_repaints_or_one(self):
        for rate in (20, 60):
            p, a, _ = fixture(rate)
            self.assertEqual(self.inspect(p, a)[0], [])
            p.returns.extend([(a.frames-i, None) for i in range(4, 0, -1)])
            self.assertEqual(self.inspect(p, a)[0], [])
            p.returns[-4] = (a.frames-5, None)
            self.assertTrue(self.inspect(p, a)[0])

    def test_every_return_requires_one_positive_time(self):
        for times in ([], [0], [-1], [100, 200]):
            p, a, _ = fixture(20)
            p.callbacks[501] = times
            errors, counts = self.inspect(p, a)
            self.assertTrue(errors)
            self.assertIn('displayed ticks 60/60', counts)
            self.assertIn('positive callbacks 179', counts)

    def test_tick_hole_despite_normal_fps(self):
        p, a, _ = fixture()
        p.returns[1] = (1, 501)
        errors, counts = self.inspect(p, a)
        self.assertTrue(errors)
        self.assertIn('unshown ticks 1 [2]', counts)
        self.assertIn('60.000/s', counts)

    def test_serial_and_time_must_advance(self):
        p, a, _ = fixture()
        p.returns[0] = (1, 490)
        p.callbacks[490] = p.callbacks.pop(500)
        self.assertTrue(self.inspect(p, a)[0])
        p, a, _ = fixture()
        p.callbacks[501] = p.callbacks[500]
        self.assertTrue(self.inspect(p, a)[0])

    def test_complete_rolling_second_even_with_good_mean(self):
        issues = []
        times = [(n, 1 + n*check.SECOND//53) for n in range(54)]
        times += [(53+n, check.SECOND+1+n*check.SECOND//64) for n in range(1, 129)]
        with redirect_stdout(StringIO()):
            check.pace('display', times, 60, issues)
        self.assertIn('low 53', str(issues))
        issues.clear()
        times = [(n, 1 + (n*check.SECOND+53)//54) for n in range(163)]
        with redirect_stdout(StringIO()):
            check.pace('display', times, 60, issues)
        self.assertEqual(issues, [])

    def test_incomplete_peer_counts_before_failure(self):
        p, a, log = fixture()
        p.steps[15] = p.steps[14]
        failures = []
        with redirect_stdout(StringIO()) as output:
            check.simulation('Bravo', p, log, a, failures)
        self.assertTrue(failures)
        self.assertIn('unique ticks 183/184, missing 1 [16], repeated 1', output.getvalue())

    def test_unforced_setting_must_be_observed_once(self):
        start = 'enhancements: vsync off, scaling sharp, interface 1.25x, hd vehicles 2\n'
        with redirect_stdout(StringIO()):
            for setting in ('on', 'off'):
                self.assertEqual(check.sync_line(start.replace('off', setting), 'Alpha'), setting)
        for invalid in ('', start*2, start+'enhancements: accepted vsync on\n',
                        start.replace('off', 'auto'), start.replace('vehicles 2', 'vehicles off')):
            with self.assertRaises(ValueError):
                check.sync_line(invalid, 'Alpha')
        with self.assertRaises(AssertionError):
            check.verify_pair.window_conditions(
                start+'mo-window: windowed 1\nmo-atlas: active 1230x868\n'
                'mo-graphics: full shading, 8 halo samples, 3 shadow samples\n')

    def test_override_and_duplicate_keys_rejected(self):
        for name in check.PEERS:
            for key in ('RA2_NATIVE_ENHANCEMENTS', 'SDL_RENDER_VSYNC'):
                with self.assertRaisesRegex(ValueError, 'override'):
                    check.environment({key: 'vsync=off'}, check.VIBE/name, None)
        with self.assertRaises(ValueError):
            check.unique_env([('NAME', '1'), ('NAME', '2')])

    def test_mixed_edition_or_stage_rejected(self):
        stage = 'patch/trial394-dev184'
        sha = 'a'*64
        exe = check.VIBE/stage/'private/Mental Omega Vibe Edition.app/Contents/MacOS/MentalOmega'
        report = f'sha256 {sha}\nAlpha exe {exe} sha256 {sha}\n'
        self.assertEqual(check.executable(report, 'Alpha', stage), (exe, sha, stage))
        for invalid in (report*2, report.replace('/private/', '/public/'),
                        report.replace('dev184', 'dev183'), report.replace(sha, 'b'*64, 1)):
            with self.assertRaises(ValueError):
                check.executable(invalid, 'Alpha', stage)


if __name__ == '__main__':
    unittest.main()
