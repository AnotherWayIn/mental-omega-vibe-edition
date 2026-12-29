#!/bin/zsh
# SPDX-License-Identifier: GPL-3.0-or-later
# Open a throwaway test app explicitly. It never claims the game's URL scheme.
set -eu
cd "${0:A:h}/.."
scratch="$(mktemp -d "$PWD/mo/invite-probe-XXXXXXXX")"
app="$scratch/Probe.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Frameworks"
cp build/mac/sdl3/libSDL3.0.dylib "$app/Contents/Frameworks/"
clang++ -fobjc-arc -std=c++17 -framework AppKit -framework Foundation \
    -Itoolchains/SDL3-3.4.2/include -Lbuild/mac/sdl3 -lSDL3 -Wl,-rpath,@executable_path/../Frameworks \
    mo/test_invite_launch.mm -o "$app/Contents/MacOS/Probe"
cat >"$app/Contents/Info.plist" <<'END'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>Probe</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleIdentifier</key><string>local.mo.test.launch</string>
<key>CFBundleName</key><string>Probe</string>
</dict></plist>
END
codesign --force --sign - "$app"
echo "$scratch"
if [[ "${1:-}" == --build-only ]]; then exit 0; fi
version="$(awk '/^#define MO_EDITION_VERSION / {gsub(/"/,"",$3);print $3}' platform/sdl/mo_edition.hpp)"
link="mo-native://join/$version/100.64.0.25/1234567890abcdef1234567890abcdef"
touch "$scratch/progress"
open -n -a "$app" "$link/Host"
for count in {1..125}; do
    if grep -q 'Ready for warm URL' "$scratch/progress"; then break; fi
    sleep 0.1
done
if ! grep -q 'Ready for warm URL' "$scratch/progress"; then tail -8 "$scratch/progress";exit 1;fi
open -a "$app" "$link/Guest%20C"
for count in {1..120}; do
    if grep -q 'PASS confirmed' "$scratch/progress"; then break; fi
    sleep 0.1
done
cat "$scratch/progress"
grep -q 'PASS confirmed' "$scratch/progress"
