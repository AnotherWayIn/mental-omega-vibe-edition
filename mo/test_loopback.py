# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise local multiplayer receipts without opening sockets or launching the game."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import signal
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pair


class LocalPair(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name).resolve()
        self.enterContext(redirect_stdout(StringIO()))
        for name in ('Alpha', 'Bravo'):
            (self.directory/name).mkdir()

    def test_only_guest_can_be_stopped_by_runner(self):
        exe = self.directory/'test'
        exe.touch()
        data = self.directory/'Alpha'
        expected = (exe, data)
        proc = SimpleNamespace(args=[str(exe), '--data-dir', str(data)], returncode=0)
        pair.verify_process('Alpha', proc, expected, set())
        with self.assertRaises(AssertionError):
            pair.verify_process('Alpha', proc, expected, {'Alpha'})
        with self.assertRaises(AssertionError):
            pair.verify_process('Bravo', proc, (exe, self.directory/'Bravo'), set())
        proc.returncode = -signal.SIGTERM
        pair.verify_process('Bravo', proc, expected, {'Bravo'})
        for name in ('Alpha', 'Bravo'):
            with self.assertRaises(AssertionError):
                pair.verify_process(name, proc, expected, set())

    def test_match_compares_every_record_in_order(self):
        def receipt(screen, port):
            return (f'net: tailscale send 127.0.0.1:{port} 100\nnet: recv 127.0.0.1:{port} 100\n'
                    f'GUI:Lobby GUI:{screen}Screen\ninput-script: t1 event 1025 (steady 50 ms)\n'
                    'mo-map-use id 1 session 3 index 2 file test.yrm\nharness-scenario TEST.YRM\n'
                    'harness-go 5 units\ncrc 0 01234567\ncrc 1 01234568\n'
                    'host: quit requested\nhost: quitting\n')

        host = receipt('Host', 8110)
        guest = receipt('Join', 8120)
        self.enterContext(patch.object(pair, 'verify_chat'))

        def check(a, b):
            (self.directory/'Alpha/run.log').write_text(a)
            (self.directory/'Bravo/run.log').write_text(b)
            pair.verify_loopback(self.directory, 2, False, {1: 8110, 2: 8120}, check_selection=True)

        check(host, guest)
        for bad in (host.split('host: quit')[0], host+'mo-sync: state mismatch\n',
                    host+'run-to: target never; stopped: time limit (300 s)\n',
                    host.replace('file test.yrm', 'file different.yrm'),
                    host.replace('01234567', 'aaaaaaaa'),
                    host.replace('01234567', 'aaaaaaaa\ncrc 0 01234567')):
            with self.subTest(host=bad), self.assertRaises(AssertionError):
                check(bad, guest)
        with self.assertRaises(AssertionError):
            check(host, guest+'mo-recovery mismatch at frame 1\n')

    def test_recovery_distinguishes_teardown_from_interrupted_play(self):
        log = ('crc 866 aabbccdd\nmo-recovery paused frame 868 sent 6 remote 6 of 6\n'
               'mo-recovery verified frame 866 crc aabbccdd\n'
               'mo-recovery resumed frame 868 sent 6 remote 6 of 6\n')
        (self.directory/'Alpha/run.log').write_text(log)
        guest = self.directory/'Bravo/run.log'
        extra = 'mo-recovery paused frame {} sent 7 remote 6 of 6\n'
        guest.write_text(log+extra.format(2210))
        pair.verify_features(self.directory, 8, False, 2200)
        guest.write_text(log+extra.format(1460))
        with self.assertRaises(AssertionError):
            pair.verify_features(self.directory, 8, False, 2200)


if __name__ == '__main__':
    unittest.main()
