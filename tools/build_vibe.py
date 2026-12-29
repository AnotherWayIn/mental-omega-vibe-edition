#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build an Apple silicon development app with a local Vibe Edition 39.7 installation."""

import argparse
import os
from pathlib import Path
import platform
import plistlib
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
APP_NAME = "Mental Omega Vibe Edition.app"
SDL = "libSDL3.0.dylib"
EDITIONS = {
    "local.mo.native.public": ("public", "frames.mof", b"MOFRM01\0"),
    "local.mo.arm64": ("personal", "frames.sjf", b"SJFRM01\0"),
}


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def identify(app):
    if not app.is_dir() or app.suffix.lower() != ".app":
        raise ValueError("Choose the installed Vibe Edition .app folder.")
    if any(p.is_symlink() for p in app.rglob("*")):
        raise ValueError("Choose the unmodified app with self-contained resources.")
    contents = app / "Contents"
    with (contents / "Info.plist").open("rb") as file:
        info = plistlib.load(file)
    bundle_id = info.get("CFBundleIdentifier")
    if (not isinstance(bundle_id, str) or bundle_id not in EDITIONS or info.get("CFBundleVersion") != "39.7"
            or info.get("CFBundleExecutable") != "MentalOmega"):
        raise ValueError("Choose the public or personal Vibe Edition 39.7 app.")
    edition, bank, magic = EDITIONS[bundle_id]
    for binary in ("MacOS/MentalOmega", "Frameworks/" + SDL):
        if not (contents / binary).is_file():
            raise ValueError(f"The app is missing {binary}.")
    data = contents / "Resources"
    for name in ("Game/Missions.tsv", "Game/rulesmd.ini", "Game/artmd.ini", "HDArt/structures.png"):
        if not (data / name).is_file():
            raise ValueError(f"The app is missing {name}.")
    with (data / "HDArt" / bank).open("rb") as file:
        if file.read(len(magic)) != magic:
            raise ValueError(f"The {edition} app requires a matching {bank}.")
    return bundle_id, edition


def build_engine(edition, jobs):
    sdl = Path(os.environ.get("RA2_SDL_SOURCE") or ROOT / "toolchains/SDL3-3.4.2").expanduser().resolve()
    if not (sdl / "include/SDL3/SDL.h").is_file():
        raise ValueError("Set RA2_SDL_SOURCE to the extracted SDL 3.4.2 source folder.")
    build = ROOT / "build" / f"vibe-{edition}"
    if build.resolve() != build:
        raise ValueError("Use a local build directory without symbolic links.")
    run("cmake", "-S", ROOT, "-B", build, "-G", "Ninja",
        "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_OSX_ARCHITECTURES=arm64",
        "-DCMAKE_OSX_DEPLOYMENT_TARGET=13.0", "-DRA2_NATIVE_YR=ON",
        "-DCMAKE_BUILD_WITH_INSTALL_RPATH=ON", "-DCMAKE_INSTALL_RPATH=@executable_path/../Frameworks",
        f"-DPython3_EXECUTABLE={sys.executable}", f"-DRA2_SDL_SOURCE={sdl}",
        "-DMO_PUBLIC_BUILD=" + ("ON" if edition == "public" else "OFF"))
    run("cmake", "--build", build, "--target", "yr-native", "--parallel", str(jobs),
        env={**os.environ, "RA2_LAYOUT_CACHE": "0"})
    return build


def check_destination(app, output):
    if output.parent.resolve() != output.parent:
        raise ValueError("Choose an output folder without symbolic links.")
    if output.suffix.lower() != ".app":
        raise ValueError("The output must have a .app extension.")
    if output.exists() or output.is_symlink():
        raise ValueError(f"{output} already exists. Choose a new --output path.")
    if any(p.suffix.lower() == ".app" for p in output.parents) or app in output.parents:
        raise ValueError("Choose an output location outside the installed app.")
    if ROOT in output.parents and ROOT / "dist" not in output.parents:
        raise ValueError("Keep generated apps in dist/ or outside this checkout.")


def package(app, output, build, identity):
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="vibe-", dir=output.parent) as staging:
        product = Path(staging) / APP_NAME
        # macOS cp shares unchanged blocks on APFS and falls back to a normal copy.
        run("/bin/cp", "-cpR", app, product)
        contents = product / "Contents"
        exe = contents / "MacOS/MentalOmega"
        library = contents / "Frameworks" / SDL
        for src, dest in ((build / "yr-native", exe), (build / "sdl3" / SDL, library)):
            if dest.resolve() != dest or not dest.is_file():
                raise ValueError(f"Unexpected app layout at {dest}.")
            dest.unlink()
            shutil.copy2(src, dest)
        run("/usr/bin/install_name_tool", "-change", "@rpath/" + SDL,
            "@executable_path/../Frameworks/" + SDL, exe)
        for file in (library, product):
            run("/usr/bin/codesign", "--force", "--sign", "-", "--timestamp=none", file)
        run("/usr/bin/codesign", "--verify", "--deep", "--strict", product)
        if identify(product) != identity:
            raise ValueError("The new app does not match the selected edition.")
        check_destination(app, output)
        product.rename(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path, help="Existing .app with the local resources")
    parser.add_argument("--output", type=Path, help="New .app path, default dist/<edition>/" + APP_NAME)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    if sys.platform != "darwin" or platform.machine() != "arm64":
        parser.error("Use an Apple silicon Mac with a native Python installation.")
    if args.jobs < 1:
        parser.error("--jobs must be positive.")
    try:
        app = args.app.expanduser().resolve(strict=True)
        identity = identify(app)
        output = (args.output or ROOT / "dist" / identity[1] / APP_NAME).expanduser()
        output = output.absolute()
        if args.output:
            output = output.parent.resolve() / output.name
        check_destination(app, output)
        run("/usr/bin/codesign", "--verify", "--deep", "--strict", app)
        build = build_engine(identity[1], args.jobs)
        package(app, output, build, identity)
    except (OSError, ValueError, plistlib.InvalidFileException, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Build stopped. {exc}\n")
    print(f"Verified {identity[1]} development app at {output}")


if __name__ == "__main__":
    main()
