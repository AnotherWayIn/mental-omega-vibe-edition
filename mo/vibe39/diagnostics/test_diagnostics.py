# SPDX-License-Identifier: GPL-3.0-or-later
"""Fast local checks for the window and LAN test tools. No game required."""
from pathlib import Path
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import hashlib
import plistlib
import signal
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from check_armies import ownership, alternate_forms, order_restrictions, tech_entries
from check_screen import check, locked, timer_warning
from check_series import check_environment, check_samples, clock_gap
from large_lan import (Unit, presentations, verify_graphics, PLAYERS, DEFEND, SIDES, OTHER_SIDES, setup,
                       defended_script, HANDOFF, handoff_script, opening, verify_defence, released_pair, trial_pair)
from diagnostics.artwork import LOADS, check_art, needs_art
import run_clock
from lan_report import counters, render, PLACE
from trace_buffer import TraceBuffer
from verify_pair import artwork_version, window_conditions, coverage
from game_session import one_match
from handoff.retest import run_case


class MatchSessionTests(unittest.TestCase):
    def test_second_driver_cannot_open_a_second_match(self):
        with tempfile.TemporaryDirectory() as directory:
            lock=Path(directory)/'test.lock'
            command=[sys.executable,'-B','-c',
                     'from game_session import one_match\nfrom pathlib import Path\n'
                     f'with one_match(Path({str(lock)!r})): print("entered")']
            with one_match(lock):
                result=subprocess.run(command,cwd=Path(__file__).resolve().parents[1],
                                      capture_output=True,text=True,timeout=10)
                self.assertNotEqual(result.returncode,0)
                self.assertIn('No game started',result.stderr)
                self.assertNotIn('entered',result.stdout)
            with one_match(lock):
                pass

    def test_cancel_cleans_up_and_restores_handler(self):
        with tempfile.TemporaryDirectory() as directory:
            lock=Path(directory)/'test.lock'
            previous=signal.getsignal(signal.SIGTERM)
            cleanup=[]
            with self.assertRaises(SystemExit) as raised,one_match(lock):
                try:
                    signal.getsignal(signal.SIGTERM)(signal.SIGTERM,None)
                finally:
                    cleanup.append('closed')
            self.assertEqual(raised.exception.code,143)
            self.assertEqual(cleanup,['closed'])
            self.assertEqual(signal.getsignal(signal.SIGTERM),previous)
            with one_match(lock):
                pass

    def test_cancelled_case_stops_the_group(self):
        with tempfile.TemporaryFile() as output:
            with self.assertRaises(SystemExit) as raised:
                run_case([sys.executable,'-c','raise SystemExit(143)'],output)
            self.assertEqual(raised.exception.code,143)


class ArtworkTests(unittest.TestCase):
    HEADER = ('mo-window: windowed 91,93 1152x720 usable 0,30 1440x819 density 2.00\n'
              'mo-graphics: full shading, 8 halo samples, 3 shadow samples\n'
              'enhancements: vsync on, scaling sharp\n')
    ACTIVE = 'mo-atlas: active 1230x868\n'
    BANK = 'mo-atlas: 368 additional cells in 4435x4795\n'
    EXE = 'private/Mental Omega Vibe Edition.app/Contents/MacOS/MentalOmega'

    def test_build_and_stage_are_both_checked(self):
        old = self.HEADER+self.ACTIVE
        for folder in ('dev53','dev143','dev144backup','trial393-dev53','ready393'):
            self.assertFalse(window_conditions(old,executable=Path(folder)/self.EXE))
        for folder in ('dev144','dev150','trial394-dev107','trial394-dev144','ready394',
                       'trial395-dev185','ready395','ready396','ready397'):
            with self.assertRaises(ValueError):
                window_conditions(old,executable=Path(folder)/self.EXE)
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory)/self.EXE
            exe.parent.parent.mkdir(parents=True)
            (exe.parent.parent/'Info.plist').write_bytes(plistlib.dumps({'CFBundleVersion':'39.4'}))
            self.assertTrue(needs_art('',executable=exe))
            self.assertFalse(needs_art('',executable=exe,build='38'))
            self.assertTrue(needs_art('',build='39.4'))
            self.assertTrue(needs_art('',build='39.5'))
            self.assertTrue(needs_art('',build='39.6'))
            self.assertTrue(needs_art('',build='39.7'))
            (exe.parent.parent/'Info.plist').write_bytes(plistlib.dumps({'CFBundleVersion':'39.7'}))
            self.assertTrue(needs_art('',executable=exe))
            (exe.parent.parent/'Info.plist').write_bytes(plistlib.dumps({'CFBundleVersion':'39.6'}))
            self.assertTrue(needs_art('',executable=exe))
            (exe.parent.parent/'Info.plist').write_bytes(plistlib.dumps({'CFBundleVersion':'39.5'}))
            self.assertTrue(needs_art('',executable=exe))
            self.assertTrue(needs_art('',executable=Path('trial395-dev185')/self.EXE))
            self.assertTrue(needs_art('',executable=Path('ready395')/self.EXE))
            self.assertFalse(needs_art('',executable=exe,build='39.3'))
            self.assertTrue(needs_art('',executable=Path('dev144')/self.EXE,build='39'))

    def test_artwork_label_tracks_recorded_executable(self):
        from hashlib import sha256
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            exe=root/self.EXE
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b'new build')
            (exe.parent.parent/'Info.plist').write_bytes(plistlib.dumps({'CFBundleVersion':'39.7'}))
            current=sha256(exe.read_bytes()).hexdigest()
            self.assertEqual(artwork_version(exe,current,root),'39.7')
            for name,version,role in [('ready394','39.4','private'), ('trial395-dev185','39.5','public'),
                                      ('ready396','39.6','public'), ('ready397','39.7','private')]:
                digest=sha256(name.encode()).hexdigest()
                path=root/name/('trial.json' if name.startswith('trial') else 'evidence.json')
                path.parent.mkdir()
                path.write_text(json.dumps({'revision':version,'hashes':{role:digest,'archive':'a'*64}}))
                self.assertEqual(artwork_version(exe,digest,root),version)
            self.assertIsNone(artwork_version(exe,'a'*64,root))

    def test_live_loads_required_and_fallback_forbidden(self):
        live = '\n'.join(LOADS)+'\n'+self.BANK+self.ACTIVE
        self.assertTrue(window_conditions(self.HEADER+live,executable=Path('dev144')/self.EXE))
        check_art(live+self.ACTIVE+live)
        check_art(live+self.ACTIVE)
        with self.assertRaises(ValueError):
            check_art(live+live.removesuffix(self.ACTIVE))
        for marker in LOADS:
            for mutation in ('',marker+' stale',marker+'\n'+marker):
                with self.assertRaises(ValueError):
                    check_art(live.replace(marker,mutation))
        for tail in (self.BANK+self.ACTIVE,LOADS[0]+'\n','mo-atlas: upload failed (GPU)',
                     'mo-atlas: terrain unavailable (SDL), using standard art',
                     'mo-graphics: falling back to standard presentation (GPU)', 'host: standard upload'):
            with self.assertRaises(ValueError):
                check_art(live+tail)
        with self.assertRaises(ValueError):
            check_art(live.replace(self.ACTIVE,''))
        with self.assertRaises(ValueError):
            check_art(self.ACTIVE+live)

    def test_large_lan_uses_runtime_path(self):
        prefix = 'ra2_port: /test/dev144/private/Vibe.app/Contents/Resources/Game/gamemd.exe (size 1)\n'
        rows = ''.join(f'mo-voxel: frame {n} mode standard draws 10 work 0.100 ms limited 0 next standard\n'
                       for n in range(1,5))
        for loads,valid in [(LOADS,True), (LOADS[:-1],False), ([],False)]:
            issues = []
            with redirect_stdout(StringIO()):
                verify_graphics(prefix+self.HEADER+'\n'.join(loads)+'\n'+self.ACTIVE+rows,10,issues,60)
            self.assertEqual(not issues,valid)

    def test_complete_visible_periods(self):
        events = [(4,7),(5,8),(5,9),(6,10)]
        good = {k:[k*16_666_667] for _,k in events}
        def measure(rows,callbacks):
            with redirect_stdout(StringIO()):
                coverage(SimpleNamespace(returns=rows,callbacks=callbacks,errors=0),4,6,60)
        measure([(1,None),*events,(7,None)],good)
        for rows,times in ((events[1:],good),(events[:-1],good),
                           ([(4,7),(4,8),(6,9),(6,10)],good),
                           (events[:1]+events[2:],good),(events,{**good,8:[0]}),
                           (events,{**good,8:[]}), (events,{**good,8:[15,16]}),
                           (events,{**good,9:good[8]}),(events+[(6,10)],good)):
            with self.assertRaises(AssertionError):
                measure(rows,times)


class ScreenTests(unittest.TestCase):
    def test_window_must_remain_visible_and_fully_shaded(self):
        normal=('mo-window: windowed 91,93 1152x720 usable 0,30 1440x819 density 2.00\n'
                'mo-graphics: full shading, 8 halo samples, 3 shadow samples\n'
                'mo-atlas: active\nenhancements: vsync on\n')
        interrupted=normal+'mo-network: display covered frame 1328\nmo-network: display visible frame 1363\n'
        window_conditions(normal)
        window_conditions(interrupted,allow_hidden=True)
        with self.assertRaises(AssertionError):
            window_conditions(interrupted)
        for addition in ('host: fullscreen\nhost: windowed\n','mo-window: fullscreen 1440x900\n',
                         'mo-graphics: reduced shading\n'):
            with self.assertRaises(AssertionError):
                window_conditions(normal+addition,allow_hidden=True)

    def test_coverage_with_extra_presentation(self):
        # A valid extra presentation must never be counted in place of a
        # skipped event, dropped tick, or a second callback for the same ID.
        rows = [(n,n) for n in range(1,13)]+[(12,13)]
        callbacks = {n:[n*16_667_000] for n in range(1,14)}
        def measure(events, times):
            failures=[]
            with redirect_stdout(StringIO()):
                shown = presentations(SimpleNamespace(returns=events,callbacks=times),18,60,failures)
            return len(shown),failures
        self.assertEqual(measure(rows,callbacks),(13,[]))
        for events,times in ((rows[1:],callbacks), (rows[:5]+rows[6:],callbacks),
                             (rows[:-2],callbacks), (rows,{**callbacks,1:[0]}),
                             (rows,{**callbacks,13:[0]}), (rows,{**callbacks,11:[]}),
                             (rows,{**callbacks,8:[1,2]}), (rows+[(12,13)],callbacks),
                             (rows[:-1]+[(12,14)],{**callbacks,14:[300_000_000]}),
                             (rows,{**callbacks,10:callbacks[9]})):
            self.assertEqual(measure(events,times),(0,['incomplete Metal timing']))

    def test_slower_simulation_allows_extra_draws(self):
        data = SimpleNamespace(returns=[(i//3+1,i+1) for i in range(12)],
                               callbacks={k:[k*16_666_700] for k in range(1,13)})
        problems=[]
        with redirect_stdout(StringIO()):
            self.assertEqual(len(presentations(data,10,20,problems)),12)
        self.assertEqual(problems,[])

    def test_lan_graphics(self):
        example = ('mo-window: windowed 320,138 1152x720 usable 0,30 1440x818 density 2.00\n'
                   'enhancements: vsync on, scaling sharp\nmo-atlas: active 1230x868\n'
                   'mo-graphics: full shading, 8 halo samples, 3 shadow samples\n')
        example += ''.join(f'mo-voxel: frame {n} mode standard draws 10 work 0.100 ms limited 0 next standard\n'
                           for n in range(1,5))
        with redirect_stdout(StringIO()):
            problems = []
            verify_graphics(example, 10, problems, 60)
            self.assertEqual(problems, [])
            for a,b in [('vsync on','vsync off'), ('2.00','1.00'), ('windowed','fullscreen'),
                        ('8 halo','4 halo'), ('atlas: active','atlas: unavailable'),
                        ('draws 10','draws 0'), ('frame 3','frame 6'), ('limited 0','limited 1'),
                        ('next standard','next reduced')]:
                problems = []
                verify_graphics(example.replace(a,b), 10, problems, 60)
                self.assertTrue(problems, a)

    def test_timer_warning(self):
        self.assertFalse(timer_warning([1.2] * 22 + [21, 17]))
        self.assertTrue(timer_warning([1.2] * 21 + [21, 17, 18]))
        self.assertTrue(timer_warning([7.5] * 24))

    @patch('check_screen.wake_times', return_value=[21] * 24)
    @patch('check_screen.display_asleep', return_value=True)
    @patch('check_screen.session_locked', return_value=False)
    def test_headless_can_run_with_screen_asleep_and_late_timers(self, lock, asleep, wake):
        with redirect_stderr(StringIO()) as warnings, redirect_stdout(StringIO()):
            self.assertEqual(check(headless=True), 0)
            lock.assert_not_called()
            asleep.assert_not_called()
            self.assertIn('timers are running late', warnings.getvalue())
            self.assertEqual(check(), 2)
            self.assertIn('displays are asleep', warnings.getvalue())
            asleep.return_value = False
            self.assertEqual(check(), 0)
            lock.return_value = True
            self.assertEqual(check(), 2)
            self.assertEqual(wake.call_count, 2)

    def test_only_foreground_session_counts(self):
        def session(active, flag):
            return {'kCGSSessionOnConsoleKey': active, 'CGSSessionScreenIsLocked': flag}

        self.assertFalse(locked([]))
        self.assertFalse(locked({}))
        self.assertFalse(locked([{'IOConsoleUsers':[session(False,True),session(True,False)]}]))
        self.assertTrue(locked({'IOConsoleUsers':[session(False,False),session(True,True)]}))


class SeriesTests(unittest.TestCase):
    def test_complementary_ai_rooms(self):
        self.assertEqual(sorted(SIDES+OTHER_SIDES),list(range(12)))
        for name in PLAYERS:
            normal=setup(name)
            other=setup(name,sides=OTHER_SIDES)
            self.assertEqual(normal,setup(name,sides=SIDES))
            for countries,ini in ((SIDES,normal),(OTHER_SIDES,other)):
                self.assertEqual(len(countries),6)
                for index,country in enumerate(countries,2):
                    self.assertIn(f'Slot{index:02}=5,{country},-2',ini.splitlines())
            self.assertEqual([r for r in normal.splitlines() if not r.startswith('Slot0')],
                             [r for r in other.splitlines() if not r.startswith('Slot0')])

    def test_extra_defenders_are_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory)
            for player in PLAYERS:
                (folder/player).mkdir()
                (folder/player/'input.script').write_text('795 click @tab=2\n10000 quit\n')
            self.assertEqual(opening(folder),'original')
            for i,player in enumerate(PLAYERS):
                entries = defended_script(i==0,10000)
                self.assertEqual(entries[-25:],DEFEND)
                self.assertEqual(sum(s.endswith('@cameo=E1') for s in DEFEND),24)
                (folder/player/'input.script').write_text('\n'.join(entries))
                if i==0:
                    with self.assertRaises(ValueError):
                        opening(folder)
            self.assertEqual(opening(folder),'defended')

    def test_repeated_orders_require_both_players_and_delivery(self):
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            folder=Path(directory)
            expected=[2050+75*i for i in range(24)]
            for i,player in enumerate(PLAYERS):
                home=folder/player
                home.mkdir()
                clicks=handoff_script(i==0,10000)
                self.assertEqual(clicks[-25:],HANDOFF)
                self.assertEqual([int(e.split()[0]) for e in clicks[-24:]],expected)
                (home/'input.script').write_text('\n'.join(clicks))
            self.assertEqual(opening(folder),'handoff')
            second=folder/PLAYERS[1]/'input.script'
            for invalid in [HANDOFF[:-1],DEFEND,[],HANDOFF+[HANDOFF[-1]]]:
                second.write_text('\n'.join(invalid))
                with self.assertRaises(ValueError):
                    opening(folder)
            (folder/'env.json').write_text(json.dumps(dict(MO_EVA_LOG='1',RA2_NATIVE_SCRIPT_AS_USER='1')))
            def delivered(t):
                return f'mo-eva f{t} produced E1 radar=1\nmo-eva f{t} request EVA_UnitReady\n'
            valid=[delivered(t+77) for t in expected]
            for receipts,ok in [(valid,True),(valid[::2],False),(valid+[valid[0]],False),
                                ([delivered(2051),delivered(2125)]+valid[2:],False),
                                ([valid[0].replace('EVA_UnitReady','EVA_ConstructionComplete')]+valid[1:],False)]:
                problems=[]
                verify_defence(folder,''.join(receipts),'Alpha',problems,HANDOFF)
                self.assertEqual(not problems,ok)

    def test_only_one_released_revision_per_match(self):
        with tempfile.TemporaryDirectory() as directory, patch('large_lan.HERE',Path(directory)):
            for number,(where,rev) in enumerate([('ready','39.1'),('ready392','39.2'),('ready393','39.3'),
                                                  ('ready394','39.4'),('ready395','39.5'),('ready396','39.6'),
                                                  ('ready397','39.7')]):
                path=Path(directory)/'patch'/where
                path.mkdir(parents=True)
                hashes=dict(private=f'{2*number+1:x}'*64,public=f'{2*number+2:x}'*64)
                (path/'evidence.json').write_text(json.dumps(dict(revision=rev,hashes=hashes)))
                def lines(a,b):
                    return [f'{p} exe test sha256 {h}' for p,h in zip(PLAYERS,[a,b])]
                a,b=hashes['private'],hashes['public']
                self.assertEqual(released_pair(lines(a,b)),(rev,hashes))
                self.assertEqual(released_pair(lines(b,a),True),(rev,hashes))
                with self.assertRaises(AssertionError):
                    released_pair(lines(a,a))
            with self.assertRaises(AssertionError):
                released_pair(lines('1'*64,'4'*64))
            with self.assertRaises(AssertionError):
                released_pair(lines('3'*64,'6'*64))
            with self.assertRaises(AssertionError):
                released_pair(lines('7'*64,'6'*64))
            with self.assertRaises(AssertionError):
                released_pair(lines('9'*64,'8'*64))
            with self.assertRaises(AssertionError):
                released_pair(lines('b'*64,'a'*64))
            with self.assertRaises(AssertionError):
                released_pair(lines('d'*64,'c'*64))

    def test_trial_edition_and_version_pins(self):
        with tempfile.TemporaryDirectory() as directory, patch('large_lan.HERE',Path(directory).resolve()):
            for version,stage in [('39.2','dev50'),('39.3','dev53'),('39.4','dev144')]:
                root = Path(directory)/'patch'/('trial'+version.replace('.','')+'-'+stage)
                hashes = {}
                for role,bundle in [('private','local.mo.arm64'),('public','local.mo.native.public')]:
                    contents = root/role/'Mental Omega Vibe Edition.app/Contents'
                    exe = contents/'MacOS/MentalOmega'
                    exe.parent.mkdir(parents=True)
                    exe.write_bytes(role.encode())
                    hashes[role] = hashlib.sha256(exe.read_bytes()).hexdigest()
                    info = dict(CFBundleVersion=version, CFBundleIdentifier=bundle, CFBundleExecutable='MentalOmega')
                    (contents/'Info.plist').write_bytes(plistlib.dumps(info))
                manifest = root/'trial.json'
                proof = dict(stage=stage,revision=version,hashes=hashes)
                manifest.write_text(json.dumps(proof))
                self.assertEqual(trial_pair(stage)[1],list(hashes.values()))
                for wrong in (dict(stage='dev1'),dict(revision='39'),dict(hashes=dict(hashes,public=hashes['private']))):
                    manifest.write_text(json.dumps(dict(proof,**wrong)))
                    with self.assertRaises(AssertionError):
                        trial_pair(stage)
                manifest.write_text(json.dumps(proof))
                for wrong in (dict(CFBundleVersion='39'),dict(CFBundleIdentifier='local.mo.arm64'),
                              dict(CFBundleExecutable='unrelated')):
                    (contents/'Info.plist').write_bytes(plistlib.dumps(dict(info,**wrong)))
                    with self.assertRaises(AssertionError):
                        trial_pair(stage)
            (root.parent/'trial393-dev144').mkdir()
            with self.assertRaises(AssertionError):
                trial_pair('dev144')

    def test_defenders_require_delivery_and_announcement(self):
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            folder=Path(directory)
            (folder/'env.json').write_text(json.dumps(dict(MO_EVA_LOG='1',RA2_NATIVE_SCRIPT_AS_USER='1')))
            receipts=[f'mo-eva f{t} produced E1 radar=0\nmo-eva f{t} request EVA_UnitReady\n'
                      for t in [2128+530*i+77*j for i in range(4) for j in range(6)]]
            problems=[]
            verify_defence(folder,''.join(receipts),'Alpha',problems)
            self.assertEqual(problems,[])
            for bad in (receipts[:-1],receipts+[receipts[0]],receipts[::-1],
                        [receipts[0].replace('EVA_UnitReady','EVA_Building'),*receipts[1:]]):
                problems=[]
                verify_defence(folder,''.join(bad),'Alpha',problems)
                self.assertTrue(problems)

    def test_launch_clocks(self):
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            folder = Path(directory)
            self.assertIsNone(run_clock.read(folder))
            with patch('run_clock.start', return_value=(5_010_000_000,9_020_000_000)):
                run_clock.finish(folder,(10_000_000,4_000_000_000))
                with self.assertRaises(FileExistsError):
                    run_clock.finish(folder,(1,2))
            self.assertEqual(run_clock.read(folder),(5_000_000_000,5_020_000_000))
            self.assertTrue(run_clock.uninterrupted(folder))
            self.assertAlmostEqual(clock_gap(folder/'test.log',folder),.02)
            (folder/'test-timers.tsv').write_text('Elapsed_s\tWall_elapsed_s\n3.00\t4.25\n')
            self.assertAlmostEqual(clock_gap(folder/'test.log',folder),1.25)

    def test_reject_sleep_or_clock_change(self):
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            folder = Path(directory)
            for ns in (0,-1,3_000_000_000,5_000_000_000,900_000_000_000):
                (folder/run_clock.FILE).write_text(json.dumps({'monotonic_ns':4_000_000_000,'wall_ns':ns}))
                self.assertFalse(run_clock.uninterrupted(folder))
            for bad in ['{}','[]','{"monotonic_ns":true,"wall_ns":2}',
                        '{"monotonic_ns":1,"wall_ns":NaN}','{"monotonic_ns":-1,"wall_ns":2}']:
                (folder/run_clock.FILE).write_text(bad)
                with self.assertRaises(ValueError):
                    run_clock.uninterrupted(folder)

    def test_clock_interruption(self):
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory)/'match.log'
            table = Path(directory)/'match-timers.tsv'
            self.assertIsNone(clock_gap(report))
            table.write_text('Elapsed_s\tSamples\n10.00\t5\n')
            self.assertIsNone(clock_gap(report))
            header = 'Elapsed_s\tWall_elapsed_s\n'
            table.write_text(header+'10.00\t10.01\n20.10\t20.12\n')
            self.assertAlmostEqual(clock_gap(report),.02)
            table.write_text(header+'10.00\t10.01\n20.10\t220.10\n')
            self.assertEqual(clock_gap(report),200)
            for row in ('10\tNaN\n', '12\t12\n10\t13\n', ''):
                table.write_text(header+row)
                with self.assertRaises(AssertionError):
                    clock_gap(report)

    def test_local_pair_required(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            values = dict(RA2_NATIVE_TEST_LAN_LOOPBACK='1', SDL_VIDEO_DRIVER='dummy',
                          SDL_AUDIO_DRIVER='dummy', RA2_NATIVE_IPX_PORT='41230',
                          RA2_NATIVE_ENHANCEMENTS='vsync=on')
            for player in ('Alpha', 'Bravo'):
                (root/player).mkdir()
                (root/player/'env.json').write_text(json.dumps(values))
            check_environment(root)
            for key, bad in [('RA2_NATIVE_TEST_LAN_LOOPBACK', '0'), ('SDL_VIDEO_DRIVER', 'cocoa'),
                             ('SDL_AUDIO_DRIVER', 'coreaudio'), ('RA2_NATIVE_IPX_PORT', '41231'),
                             ('RA2_NATIVE_ENHANCEMENTS', 'vsync=off')]:
                (root/'Bravo'/'env.json').write_text(json.dumps({**values, key: bad}))
                with self.assertRaises(AssertionError):
                    check_environment(root)

    def test_sample_schedule(self):
        ticks = [20, 100, 600, 1150, 1500, 1700, 1800, 1900, 2000, *range(2100, 9901, 150)]
        self.assertEqual(len(ticks), 62)
        check_samples(ticks, 10000)
        check_samples(ticks[:59], 9471)
        for wrong in (ticks[:-1], ticks[:-1]+[9901], ticks+[9900], ticks[::-1]):
            with self.assertRaises(AssertionError):
                check_samples(wrong, 10000)


class ReportTests(unittest.TestCase):
    start = b'mo-lan: frame 0 speed 3 target 20 ticks/s'
    row = (b'mo-lan: frame 190 target 20 actual 19.00 ticks/s, max work 2.32 ms, '
           b'max queue 77.10 ms, late 5, extra draws 221')

    def test_numeric_snapshot_round_trip(self):
        private = b'ExamplePlayerTestOnly'
        mismatch = b'mo-sync: state mismatch reported at 194, compared 175, local 1234abcd, peer abc12345'
        stream = [self.row, self.start, self.row, self.row, b'chat '+private, self.row+b' '+private,
                  mismatch, self.start, self.row, self.start]
        reports = counters(stream)
        self.assertEqual(len(reports), 2)
        self.assertEqual(reports[0][1], [(190,20,19.,2.32,77.1,5,221)])
        self.assertEqual(reports[0][2], 194)
        self.assertIsNone(reports[1][2])
        html = render(reports)
        self.assertNotIn(private.decode(), html)
        self.assertNotIn('1234abcd', html)
        body = html.split(PLACE)[1].split('</script>')[0].encode()
        self.assertEqual(counters(body.splitlines()), reports)

    def test_malformed_or_unfinished_records(self):
        self.assertFalse(counters([self.row, self.start, self.row[:-1]+b'?', self.row+b' address',
                                   self.row.replace(b'target 20',b'target 0'),
                                   self.row.replace(b'19.00',b'NaN'), b'mo-lan: frame 1']))


class TechGuideTests(unittest.TestCase):
    def test_read_json_only(self):
        entry = dict(faction='China', level=2, id='EXAMPLE', supers=False)
        with tempfile.TemporaryDirectory() as folder:
            guide = Path(folder) / 'guide.html'
            guide.write_text('<script>window.vibeTechReference= ' + json.dumps([entry]) +
                             '; throw new Error("ignore this script")</script>', encoding='utf-8')
            with patch.dict('os.environ', VIBE_TECH_GUIDE=str(guide)):
                self.assertEqual(tech_entries(Path(folder)), [entry])
                guide.write_text('window.vibeTechReference=[{}]', encoding='utf-8')
                with self.assertRaises(ValueError):
                    tech_entries(Path(folder))
                guide.unlink()
                with self.assertRaisesRegex(ValueError, 'VIBE_TECH_GUIDE'):
                    tech_entries(Path(folder))


class AlternateFormTests(unittest.TestCase):
    def setUp(self):
        common={'TECHLEVEL':'3','OWNER':'A,B','REQUIREDHOUSES':'A','UINAME':'NAME:X','COST':'800'}
        self.rules={'X':{**common,'PREREQUISITE':'FACT,LAB','CONVERT.DEPLOY':'Y'},
                    'Y':{**common,'PREREQUISITE':'FACT,LAB,AILOCK','CONVERT.DEPLOY':'X'}}
        self.forms=alternate_forms(self.rules)
        self.assertEqual(self.forms,{'Y':('X',3)})

    def test_preserve_effective_level_and_switch(self):
        caps={('A','X'):6}
        for level in range(2,11):
            over,disabled,unknown,variants=order_restrictions('A',{'Y','Z'},caps,set(caps),self.forms,level)
            self.assertEqual(over,['Y'] if level<6 else [])
            self.assertEqual((disabled,unknown,variants),(['Y'],['Z'],[('Y','X',6)]))
        self.assertEqual(order_restrictions('B',{'Y'},caps,set(),self.forms,10)[2],['Y'])

    def test_direct_reference_wins(self):
        caps={('A','X'):6,('A','Y'):9}
        self.assertEqual(order_restrictions('A',{'Y'},caps,set(),self.forms,7),(['Y'],[],[],[]))

    def test_current_rule_can_raise_minimum(self):
        for row in self.rules.values():
            row['TECHLEVEL']='10'
        result=order_restrictions('A',{'Y'},{('A','X'):5},set(),alternate_forms(self.rules),9)
        self.assertEqual(result,(['Y'],[],[],[('Y','X',10)]))
        for value in ('-1','0','invalid'):
            for row in self.rules.values():
                row['TECHLEVEL']=value
            self.assertEqual(alternate_forms(self.rules),{})

    def test_reject_inexact_deploy_pairs(self):
        for key in (*self.rules['Y'],'FORBIDDENHOUSES'):
            with self.subTest(key=key):
                changed={**self.rules['Y'],key:'different'}
                self.assertEqual(alternate_forms({**self.rules,'Y':changed}),{})
        self.assertEqual(alternate_forms({'Y':self.rules['Y']}),{})


class OwnershipTests(unittest.TestCase):
    old = Unit(1,'GAPILE',6,158,171,83,'0x40')
    new = old._replace(house=3)

    def test_transfer_ends_when_object_disappears(self):
        events,exclusions = ownership([(100,[self.old]),(250,[self.new]),(400,[self.new]),
                                       (550,[]),(700,[self.new])])
        self.assertEqual(events,{(100,250,1,3,'GAPILE',171,83,158,158)})
        self.assertEqual(exclusions,{(tick,3,'GAPILE',171,83) for tick in (250,400)})

    def test_foreign_building_without_transfer_is_not_excluded(self):
        for change in ({'addr':'0x60'}, {'x':172}, {'kind':'NAHAND'}, {'rtti':1}):
            with self.subTest(change=change):
                self.assertEqual(ownership([(100,[self.old]),(250,[self.new._replace(**change)])]),
                                 (set(),set()))
        self.assertEqual(ownership([(100,[self.old]),(250,[]),(400,[self.new])]),(set(),set()))


class TraceTests(unittest.TestCase):
    def test_preserves_every_byte_without_touching_disk_during_play(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace=TraceBuffer(Path(tmp)/'run.log')
            prefix=b'mo-window: windowed\ndialog shown #1 a\n'
            record=b'crc 9999 0000ccba\n'
            data=prefix+b'x'*1048576+b'\n'+record
            with trace.writer as sink:
                for i in range(0,len(data),1297):
                    sink.sendall(data[i:i+1297])
            self.assertFalse(trace.path.exists())
            self.assertEqual(trace.finish(),len(data))
            self.assertEqual(trace.path.read_bytes(),data)
            self.assertTrue(trace.menu_ready())
            self.assertTrue(trace.tail().endswith(record.decode()))

    def test_overflow_cannot_pass_with_a_short_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            trace=TraceBuffer(Path(tmp)/'run.log',limit=32)
            with trace.writer as sink:
                sink.sendall(b'x'*128)
            with self.assertRaisesRegex(RuntimeError,'exceeded'):
                trace.finish()
            self.assertFalse(trace.path.exists())


if __name__=='__main__':
    unittest.main()
