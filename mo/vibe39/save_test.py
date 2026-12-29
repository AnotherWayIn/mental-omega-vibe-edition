# SPDX-License-Identifier: GPL-3.0-or-later
"""Run storage regressions with real files in a disposable directory on macOS.

    python3 -B mo/vibe39/save_test.py [--sanitize]
"""
import argparse
from pathlib import Path
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sanitize", action="store_true", help="Enable AddressSanitizer and UBSan")
    args = parser.parse_args()
    here = Path(__file__).resolve().parent
    root = here.parents[1]
    with tempfile.TemporaryDirectory(prefix="save-test-", dir=here) as run:
        exe = Path(run) / "save_test"
        flags = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all"] if args.sanitize else []
        subprocess.run([
            "clang++", "-std=c++17", "-Wno-deprecated-declarations", "-Iport/include",
            *flags, here / "save_test.cpp", "port/src/port_core.cpp", "port/src/os_apple.cpp",
            "-o", exe,
        ], cwd=root, check=True)
        subprocess.run([exe], cwd=run, check=True)


if __name__ == "__main__":
    main()
