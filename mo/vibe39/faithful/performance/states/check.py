#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build only the offline SDL mock in an isolated working directory."""
import argparse
import os
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parents[4] / "platform/sdl"
SDL = Path(os.environ.get("RA2_SDL_SOURCE") or HERE.parents[4] / "toolchains/SDL3-3.4.2").resolve()


def extract(filename, start, stop=None):
    source = (SRC / filename).read_text()
    assert source.count(start) == 1, f"ambiguous source marker in {filename}: {start}"
    body = source[source.index(start):]
    return body[:body.index(stop)] if stop else body


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sanitize", action="store_true")
    args = parser.parse_args()
    if not (SDL / "include/SDL3/SDL.h").is_file():
        parser.error("Set RA2_SDL_SOURCE to an SDL 3.4.2 source directory")
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        out = Path(tmp)
        # Pull the exact implementations and program strings, avoiding the game,
        # SDL and the host platform macros. Preserve nested shader includes.
        (out / "lighting.inc").write_text(extract("mo_world.hpp", "struct Light {", "struct Spark {"))
        (out / "binding.inc").write_text(extract("mo_atlas_binding.hpp", "namespace mo_atlas {"))
        metal = extract("mo_metal.hpp", "namespace mo_metal {").rsplit("#endif", 1)[0]
        draw = extract(
            "host.cpp", "    auto draw_picture = [&](bool with_hd) {",
            "#ifdef MO_MAC_METAL\n    static const bool paced=")
        (out / "metal.inc").write_text(metal)
        (out / "draw.inc").write_text(draw)
        (out / "region.inc").write_text(extract("host.cpp", "struct Region {").splitlines()[0] + "\n")
        env = dict(os.environ, TMPDIR=tmp)
        flags = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"] if args.sanitize else []
        # Also exercise the path through Pipeline once it calls the experiment.
        if "raster.render(" in metal + draw:
            flags.append("-DTEST_RASTER_WIRED")
            if "metal.raster.begin(" in (SRC / "host.cpp").read_text():
                flags.append("-DTEST_RASTER_CLOCK")
                (out / "cadence.inc").write_text(extract("mo_motion.hpp", "struct Clock {", "\n};")+"\n};\n")
                # Only the independent user-preference reader is mocked. Pull
                # the actual renderer and presentation guards, including the
                # call sites with their full menu and visibility predicates.
                (out / "presentation.inc").write_text(
                    extract("host.cpp", "bool fastSync=false, clockWarm=false;", "bool automaticNetworkSync()") +
                    extract("host.cpp", "bool synchronizedNetworkView()", "struct PendingView {"))
                parts = {
                    "observe": ("    static const bool paced=[] {", "    int playArea[4]{};"),
                    "activity": ("static bool mo_activity_live=false;", "#endif"),
                    "eligibility": ("        allowNetworkSync=renderer", "#endif"),
                    "visibility": ("    const bool obscured=window", "    const bool covered="),
                    "option": ("void ra2_host_set_vsync(bool on)\n{", "// Menu fill:"),
                    "mode": ("        case SDL_EVENT_DISPLAY_CURRENT_MODE_CHANGED:", "#endif"),
                    "release": ("    cadence={};\n    fastSync=clockWarm=false;", "    metal.release();"),
                    "shown": ("    if (mo_activity_live) {\n        if (swapped && pixels", "#else"),
                    "cursor": ("    if (mo_activity_live && synchronizedNetworkView()",
                               "    const bool sameScene ="),
                }
                for name, (start, stop) in parts.items():
                    (out / (name + ".inc")).write_text(extract("host.cpp", start, stop))
        subprocess.run(["clang++", "-std=c++17", "-Wall", "-Wextra", *flags,
                        "-I", tmp, "-I", SRC, "-I", SDL / "include", HERE / "check.cpp", "-o", out / "states"],
                       cwd=tmp, env=env, check=True)
        result = subprocess.run([out / "states"], cwd=tmp, env=env, stderr=subprocess.PIPE)
        if result.returncode:
            print(result.stderr.decode(errors="replace"))
            result.check_returncode()


if __name__ == "__main__":
    main()
