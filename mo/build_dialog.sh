#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
set -eu
cd "$(dirname "$0")"
dir=panel-test.app/Contents
mkdir -p "$dir/MacOS" "$dir/Resources/Game"
cp '../../Mental Omega Native.app/Contents/Resources/Game/Missions.tsv' "$dir/Resources/Game/"
cp '../../Mental Omega Native.app/Contents/Resources/Game/actionreaction.yrm' "$dir/Resources/Game/"
clang++ -fobjc-arc -std=c++17 -framework AppKit -framework Foundation -o "$dir/MacOS/test" test_dialog.mm
