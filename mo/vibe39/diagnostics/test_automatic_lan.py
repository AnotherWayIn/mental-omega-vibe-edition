# SPDX-License-Identifier: GPL-3.0-or-later
"""Small in-memory controls for automatic_lan.py. No file, client or GPU access."""
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import automatic_lan as check

TRACE = """enhancements: vsync off, scaling sharp, controls classic, hd vehicles 2
mo-network: match activity began
mo-network: automatic window sync on
mo-present 1 1 2 3 4 5
mo-network: display covered frame 1406
host: focus lost: network simulation continues
mo-metal-shown 1405 10000000
mo-network: resumed battlefield frame 1710
mo-step 1710 drawn 12345
mo-network: display visible frame 1710
host: mapcheck at map zoom 1, 0 come back as another
"""
REPORT = """Request hide after CRC 1400
Visibility preflight hide active 1 hidden 0 activation policy 0
Confirmed hide for Alpha PID 77
Request unhide after CRC 1696
Visibility preflight unhide active 0 hidden 1 activation policy 0
Confirmed unhide for Alpha PID 77
PASS native Hide and Unhide [('covered', 1406), ('visible', 1710)]
"""


class Transitions(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))

    def test_keep_interval_during_hide(self):
        self.assertEqual(check.transitions(TRACE, 'Alpha', True), (1406, 1710))
        check.helper(REPORT, 1406, 1710)
        for trace in (TRACE.replace('window sync on', 'window sync off'),
                      TRACE.replace('sync off,', 'sync on,'),
                      TRACE.replace('display covered', 'automatic window sync off\nmo-network: display covered'),
                      TRACE.replace('mo-metal-shown', 'mo-metal-submit'),
                      TRACE.replace('resumed battlefield frame 1710', 'resumed battlefield frame 1770'),
                      TRACE.replace('mo-step 1710 drawn', 'mo-step 1711 drawn'),
                      TRACE.replace('host: focus lost', 'host: focus back')):
            with self.assertRaises((AssertionError, ValueError)):
                check.transitions(trace, 'Alpha', True)

    def test_visibility_and_headless(self):
        start = TRACE.split('mo-network: display covered')[0]
        check.transitions(start, 'Alpha', False)
        check.transitions(start.split('mo-network: automatic')[0], 'Bravo', False)
        with self.assertRaises(ValueError):
            check.transitions(start, 'Bravo', False)
        with self.assertRaises(ValueError):
            check.transitions(TRACE, 'Alpha', False)
        for record in (REPORT.replace('PID 77', 'PID 78', 1), REPORT.replace('1696', '1496'),
                       REPORT.replace('covered', 'visible'), REPORT + 'Confirmed hide for Alpha PID 77\n'):
            with self.assertRaises(ValueError):
                check.helper(record, 1406, 1710)

    def test_camera_gap_and_dropped_present(self):
        rows = [(n, serial) for serial, n in enumerate((*range(1, 1406), *range(1710, 2436)), 11)]
        p = SimpleNamespace(errors=0, returns=rows,
                            callbacks={k:[round(n*10**9/60)] for n, k in rows})
        check.hidden_display(p, 1406, 1710, 2440)
        for broken in (rows[:1405]+rows[1406:], rows[:1405]+[(1500,1416)]+rows[1405:],
                       rows[:1500]+rows[1501:]):
            p.returns = broken
            with self.assertRaises((AssertionError, ValueError)):
                check.hidden_display(p, 1406, 1710, 2440)
        p.returns = rows
        _, first = rows[1405]
        for times in ([], [0], [1], [1, 2]):
            p.callbacks[first] = times
            with self.assertRaises((AssertionError, ValueError)):
                check.hidden_display(p, 1406, 1710, 2440)


def appkit_fixture(zeros=(1405, 1710, 1711, 1712)):
    """Small deterministic stand-in for the parser's records and event ordering."""
    p = SimpleNamespace(errors=0, steps=[], returns=[], submits=[], callbacks={})
    lines = ['start']
    for n in range(1, 2440):
        stamp = round(n*10**9/60)
        p.steps.append((n, stamp))
        lines.extend([f'mo-step {n} start {stamp}', f'crc {n} abcdef01'])
        if n == 1406:
            lines.append('mo-network: display covered frame 1406')
            lines.extend(f'mo-metal-shown {k} 0' for tick, k in p.returns if tick in zeros)
        if 1406 <= n < 1710:
            continue
        if n == 1710:
            lines.append('mo-network: display visible frame 1710')
        k = len(p.submits)+1
        p.returns.append((n, k))
        p.submits.append(k)
        callback = 0 if n in zeros else stamp+10**7
        p.callbacks[k] = [callback]
        lines.append(f'mo-metal-submit {k} {stamp+1000} {stamp+1000}')
        if callback or n >= 1710:
            lines.append(f'mo-metal-shown {k} {callback}')
    return p, '\n'.join(lines)+'\n'


class AppKitEdges(unittest.TestCase):
    def setUp(self):
        self.output = self.enterContext(redirect_stdout(StringIO()))

    def audit(self, profile, text):
        check.hidden_display(profile, 1406, 1710, 2440, appkit=(text, REPORT))

    def test_boundaries_and_strict_mode(self):
        p, text = appkit_fixture()
        self.audit(p, text)
        self.assertIn('4 at zero', self.output.getvalue())
        with self.assertRaises(AssertionError):
            check.hidden_display(p, 1406, 1710, 2440)
        self.audit(*appkit_fixture(()))

    def test_steady_or_excess_zeros(self):
        for zeros in ((1200,), (1721,), (1710, 1712), (1402,1403,1404,1405),
                      (1710,1711,1712,1713), (2436,)):
            with self.subTest(zeros=zeros), self.assertRaises(ValueError):
                self.audit(*appkit_fixture(zeros))

    def test_missing_or_bad_callback(self):
        for tick in (1200, 1405, 1710, 1800):
            for bad in (None, [-1], [0, 0]):
                p, text = appkit_fixture()
                k = dict(p.returns)[tick]
                if bad is None:
                    del p.callbacks[k]
                else:
                    p.callbacks[k] = bad
                with self.subTest(tick=tick, bad=bad), self.assertRaises(ValueError):
                    self.audit(p, text)

    def test_serial_and_tick_gaps(self):
        p, text = appkit_fixture()
        p.submits[399] += 1
        with self.assertRaises(ValueError):
            self.audit(p, text)
        p, text = appkit_fixture()
        del p.returns[107]
        with self.assertRaises(ValueError):
            self.audit(p, text)
        p, text = appkit_fixture()
        p.returns[107] = (107, p.returns[107][1])
        with self.assertRaises(ValueError):
            self.audit(p, text)

    def test_unproven_or_stalled_queue(self):
        p, text = appkit_fixture()
        boundary = 'mo-network: display covered frame 1406\n'
        late = 'mo-metal-shown 1405 0\n'
        for bad in (text.replace(boundary+late, late+boundary),
                    text.replace(late, '').replace('mo-step 1418 start', late+'mo-step 1418 start'),
                    text.replace('mo-metal-shown 1406 0\n', '').replace('mo-metal-shown 1409 ',
                        'mo-metal-shown 1406 0\nmo-metal-shown 1409 ')):
            with self.assertRaises(ValueError):
                self.audit(p, bad)
        p.steps[1709] = (1710, p.steps[1709][1]-100_000_000)
        with self.assertRaises(ValueError):
            self.audit(p, text)

    def test_slow_steady_display(self):
        p, text = appkit_fixture()
        for n, k in p.returns:
            if n >= 1713:
                p.callbacks[k] = [round(n*10**9/50)]
        with self.assertRaises(ValueError):
            self.audit(p, text)

    def test_bounded_shutdown(self):
        p, text = appkit_fixture()
        for k in p.submits[-3:]:
            del p.callbacks[k]
        self.audit(p, text)
        del p.callbacks[p.submits[-4]]
        with self.assertRaises(ValueError):
            self.audit(p, text)

    def test_first_visible_deadline(self):
        report = SimpleNamespace(read_text=lambda: '/synthetic\n'+REPORT)
        log = ('mo-step 1405 drawn 101\nmo-step 1710 drawn 1000100\n'
               'mo-network: resumed battlefield frame 1710\nmo-network: display visible frame 1710\n'
               'mo-metal-submit 7 1000200 1000200\n')
        p = SimpleNamespace(errors=0, path=SimpleNamespace(read_text=lambda **kwargs: log),
                            steps=[(1696, 20)], returns=[(1713, 7)], callbacks={7:[251000099]})
        with patch.object(check.check_return, 'Profile', return_value=p):
            check.check_return.check(report)
            p.callbacks[7] = [251000100]
            with self.assertRaises(AssertionError):
                check.check_return.check(report)


if __name__ == '__main__':
    unittest.main()

