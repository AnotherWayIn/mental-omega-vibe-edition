#!/bin/zsh
# SPDX-License-Identifier: GPL-3.0-or-later
# Exercise the real Mac launcher, settings reader and HUD with no game or private profile.
set -eu -o pipefail
cd "${0:A:h}/../../.."
tmp="$(mktemp -d "${TMPDIR:-/tmp}/vibe-ui.XXXXXXXX")"
echo "Rendering the interface in $tmp"
for role in local public; do
    folder="$tmp/$role"
    mkdir -p "$folder"
    settings=()
    badge=()
    if [[ "$role" == public ]]; then
        settings+=(-DMO_PUBLIC_BUILD)
    else
        badge+=(-DMO_TEST_LOCAL_EDITION)
    fi
    compile=(/usr/bin/clang++ -std=c++17 -fobjc-arc -framework AppKit -framework Foundation)
    "${compile[@]}" "${settings[@]}" mo/vibe39/branding/defaults.mm -o "$folder/defaults"
    "${compile[@]}" "${badge[@]}" mo/public_release/check_ui.mm -o "$folder/badge"
    (cd "$folder"; ./defaults; ./badge)
done
for image in compact wide hud; do
    cmp "$tmp/local/$image.png" "$tmp/public/$image.png"
done
echo "PASS both profiles default to Modern, identical Vibe Edition badges and HUD"
