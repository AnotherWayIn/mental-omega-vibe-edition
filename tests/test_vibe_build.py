#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check packaging boundaries with tiny fixtures. No game or signing key needed."""
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import build_vibe as build
from check_tree import local_artifact


class AppTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.app = root / "A local installation.app"
        self.out = root / "My first build.app"
        self.contents = self.app / "Contents"
        self.resources = self.contents / "Resources"
        self.engine = root / "compiler output"
        for part in ("Game/Missions.tsv", "Game/rulesmd.ini", "Game/artmd.ini", "HDArt/structures.png"):
            self.write(self.resources / part)
        self.write(self.contents / "MacOS/MentalOmega")
        self.write(self.contents / "Frameworks" / build.SDL)
        self.write(self.engine / "yr-native", b"new engine")
        self.write(self.engine / "sdl3" / build.SDL, b"new library")
        self.configure()

    def write(self, file, data=b"original"):
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)

    def configure(self, bundle="local.mo.native.public", version="39.7"):
        self.write(self.contents / "Info.plist", plistlib.dumps({
            "CFBundleIdentifier": bundle, "CFBundleExecutable": "MentalOmega", "CFBundleVersion": version
        }))
        if bundle in build.EDITIONS:
            _, bank, signature = build.EDITIONS[bundle]
            self.write(self.resources / "HDArt" / bank, signature)

    def test_edition_requires_its_own_bank(self):
        for bundle, (edition, bank, _) in build.EDITIONS.items():
            with self.subTest(edition=edition):
                self.configure(bundle)
                self.assertEqual(build.identify(self.app), (bundle, edition))
                self.write(self.resources / "HDArt" / bank, b"wrong")
                with self.assertRaises(ValueError):
                    build.identify(self.app)

    def test_rejects_other_apps_or_revisions(self):
        for options in ({"bundle": "other.app"}, {"version": "39.6"}):
            self.configure(**options)
            with self.assertRaises(ValueError):
                build.identify(self.app)

    def test_incomplete_or_linked_input(self):
        rules = self.resources / "Game/rulesmd.ini"
        rules.unlink()
        with self.assertRaisesRegex(ValueError, "rulesmd.ini"):
            build.identify(self.app)
        rules.symlink_to(self.resources / "Game/artmd.ini")
        with self.assertRaisesRegex(ValueError, "self-contained"):
            build.identify(self.app)

    def test_does_not_replace_or_write_inside_apps_or_source(self):
        self.out.symlink_to(self.app.parent / "absent")
        for dest in (self.app, self.app / "nested.app", self.out, self.app.parent / "no-suffix",
                     build.ROOT / "tools/build.app"):
            with self.subTest(dest=dest), self.assertRaises(ValueError):
                build.check_destination(self.app, dest)
        build.check_destination(self.app, self.app.parent / "separate.app")

    def test_failed_verification_keeps_original_and_discards_staging(self):
        def fail_verification(tool, *args):
            if tool == "/bin/cp":
                shutil.copytree(args[-2], args[-1])
            if "--verify" in args:
                raise subprocess.CalledProcessError(1, tool)

        before = set(self.app.parent.iterdir())
        with patch.object(build, "run", fail_verification), self.assertRaises(subprocess.CalledProcessError):
            build.package(self.app, self.out, self.engine, build.identify(self.app))
        self.assertEqual(set(self.app.parent.iterdir()), before)
        self.assertEqual((self.contents / "MacOS/MentalOmega").read_bytes(), b"original")
        self.assertEqual((self.contents / "Frameworks" / build.SDL).read_bytes(), b"original")

    def test_unwanted_git_paths(self):
        for file in ("Demo.app/Contents/Info.plist", "dist/manifest", "local.ZIP", "frames.sjf",
                     "archive.VIBE", "test.vibe.download/Info.plist", "test.vibe.part", "test.vibe.crdownload",
                     "frames.mof", "AuthKey.p8", ".env.local", "tailscaled.state", "slot.SAV"):
            self.assertTrue(local_artifact(Path(file)), file)
        for file in ("mo/extend.py", "yr/fixups.json", "tools/build_vibe.py", "vendor/example/PIN"):
            self.assertFalse(local_artifact(Path(file)), file)


if __name__ == "__main__":
    unittest.main()
