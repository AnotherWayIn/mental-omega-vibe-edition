#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the small, ad hoc Mac installer for a pinned Vibe release using only local files."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import shutil
import stat
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
SPEC = HERE / "Release.json"
ROOT = HERE.parents[1]
BINARY = "InstallVibe"


def build(game, target, release):
    contents = game / "Contents"
    metadata = (contents / "Info.plist").read_bytes()
    info = plistlib.loads(metadata)
    icon = contents / "Resources" / "RA2.icns"
    if (info.get("CFBundleIdentifier") != "local.mo.native.public"
            or info.get("CFBundleVersion") != release["version"]
            or hashlib.sha256(metadata).hexdigest() != release["infoSHA256"]
            or hashlib.sha256(icon.read_bytes()).hexdigest() != release["iconSHA256"]):
        raise SystemExit("Use the unmodified public app matching Release.json.")
    if target.suffix != ".zip" or target.exists() or target.is_symlink() or game in target.parents:
        raise SystemExit("Choose an unused ZIP path outside the app.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="vibe-setup-", dir=target.parent) as folder:
        staging = Path(folder)
        app = staging / "Install Vibe Edition.app"
        binary = app / "Contents" / "MacOS" / BINARY
        resources = app / "Contents" / "Resources"
        binary.parent.mkdir(parents=True)
        resources.mkdir()
        plist = dict(
            CFBundleDevelopmentRegion="en",
            CFBundleDisplayName=app.stem,
            CFBundleExecutable=BINARY,
            CFBundleIconFile="Vibe",
            CFBundleIdentifier="local.mo.vibe.installer",
            CFBundleInfoDictionaryVersion="6.0",
            CFBundleName=app.stem,
            CFBundlePackageType="APPL",
            CFBundleShortVersionString=info["CFBundleShortVersionString"],
            CFBundleVersion=release["version"] + ".1",
            LSFileQuarantineEnabled=True,
            LSMinimumSystemVersion="13.0",
            NSDownloadsFolderUsageDescription="Save and verify the three Vibe Edition game files in your Downloads folder.",
            NSHighResolutionCapable=True,
            NSPrincipalClass="NSApplication",
        )
        (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps(plist))
        shutil.copyfile(icon, resources / "Vibe.icns")
        shutil.copyfile(SPEC, resources / SPEC.name)
        shutil.copyfile(ROOT / "LICENSE", resources / "LICENSE")
        subprocess.run([
            "/usr/bin/xcrun", "swiftc", "-swift-version", "5", "-parse-as-library",
            "-target", "arm64-apple-macos13.0", "-O", "-whole-module-optimization",
            "-module-name", "VibeInstaller", "-module-cache-path", staging / "swift-cache",
            "-file-prefix-map", f"{ROOT}=/source", "-debug-prefix-map", f"{ROOT}=/source",
            "InstallerCore.swift", "Installer.swift", "-o", binary,
        ], cwd=HERE, check=True)
        subprocess.run(["/usr/bin/strip", "-S", "-x", binary], check=True)
        subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", "--timestamp=none", app], check=True)
        subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", app], check=True)
        details = subprocess.check_output(["/usr/bin/codesign", "-dvv", app], stderr=subprocess.STDOUT)
        if b"Signature=adhoc" not in details or b"Authority=" in details or b"TeamIdentifier=not set" not in details:
            raise SystemExit("Unexpected installer signature.")
        # Store only the bundle files and their executable bits. Omit local paths,
        # extra attributes, account metadata and timestamps from the ZIP.
        archive = staging / "installer.zip"
        with zipfile.ZipFile(archive, "x") as out:
            for file in sorted(app.rglob("*")):
                if file.is_symlink():
                    raise SystemExit("Unexpected link in the installer bundle.")
                if file.is_file():
                    entry = zipfile.ZipInfo(file.relative_to(staging).as_posix())
                    entry.create_system = 3
                    entry.external_attr = (stat.S_IFREG | (0o755 if file == binary else 0o644)) << 16
                    out.writestr(entry, file.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
        # Atomic, and refuse to replace a file created during the build.
        target.hardlink_to(archive)
    print(f"{hashlib.sha256(target.read_bytes()).hexdigest()}  {target.name}")


def main():
    release = json.loads(SPEC.read_text(encoding="utf-8"))
    default = ROOT / "dist" / f"Install-Vibe-Edition-{release['version']}.zip"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path, help="matching public .app, used for the verified icon and version")
    parser.add_argument("--output", type=Path, default=default, help="new installer ZIP (defaults to dist/)")
    args = parser.parse_args()
    target = args.output.expanduser()
    build(args.game.expanduser().resolve(), target.parent.resolve() / target.name, release)


if __name__ == "__main__":
    main()
