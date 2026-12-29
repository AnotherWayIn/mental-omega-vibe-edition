#!/bin/zsh
# SPDX-License-Identifier: GPL-3.0-or-later
# Exercise the real Mac launcher, settings reader and HUD with no game or private profile.
set -eu -o pipefail
cd "${0:A:h}/../../.."
tmp="$(mktemp -d "${TMPDIR:-/tmp}/vibe-ui.XXXXXXXX")"
trap '/bin/rm -rf -- "$tmp"' EXIT
echo "Checking launcher controls and rendering temporary HUD samples"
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
    for test in defaults mission_test invite_test; do
        "${compile[@]}" "${settings[@]}" "mo/vibe39/branding/$test.mm" -o "$folder/$test"
        args=()
        if [[ "$test" == mission_test && -n "${VIBE_MISSION_INDEX:-}" ]]; then
            args=("${VIBE_MISSION_INDEX:A}")
        fi
        (cd "$folder"; "./$test" "${args[@]}")
    done
    "${compile[@]}" "${badge[@]}" mo/public_release/check_ui.mm -o "$folder/badge"
    (cd "$folder"; ./badge)
done
for image in compact wide hud; do
    cmp "$tmp/local/$image.png" "$tmp/public/$image.png"
done
echo "PASS both profiles default to Modern, identical Vibe Edition badges and HUD"
