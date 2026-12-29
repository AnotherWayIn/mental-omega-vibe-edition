# Contributing to Vibe Edition

Use a branch for your changes. Describe the problem, what you changed and how to test it. For graphics or performance work, include the display mode, resolution, workload and measured frame times. Remove personal paths, usernames, invitations and network details from reports.

## Make a Mac development app

Use an Apple silicon Mac, Xcode Command Line Tools, native Python 3.12, CMake 3.24 or newer and Ninja. Extract the SDL 3.4.2 source and llvm-mingw 20261020 macOS universal toolchain locally. See [upstream prerequisites](UPSTREAM.md#building). The following commands use example locations for those folders.

Run from the checkout root. Set `APP` to your own intact **39.7** application. The public and personal bundles have different identifiers and artwork formats. The build reads the selected bundle, chooses the matching engine target, compiles the executable and SDL from source and packages them with a copy of the local resources. No old staging folders are needed.

```sh
export RA2_SDL_SOURCE="$HOME/Developer/SDL3-3.4.2"
export RA2_LLVM_MINGW="$HOME/Developer/llvm-mingw-20261020-ucrt-macos-universal"
APP="$HOME/Applications/Mental Omega Vibe Edition.app"
python3 -B tools/build_vibe.py "$APP"
```

Open the resulting app from Finder. For an ordinary public install the output is `dist/public/Mental Omega Vibe Edition.app`. A personal install produces `dist/personal/Mental Omega Vibe Edition.app`. The script verifies the input, signs the output ad hoc and checks its signature. This signature is for local testing. It does not provide Developer ID signing or notarization.

The test copy keeps the same bundle identifier as the selected installation. Launching it normally can use the same settings and saves. Quit the installed game before testing, and use the isolated checks below for experiments. The script refuses to overwrite an existing app. For another build, pass a new output name. The compiler reuses the build directory for that edition.

```sh
python3 -B tools/build_vibe.py "$APP" --jobs 4 --output "$PWD/dist/Another build.app"
```

Keep `build/` and `dist/` local. To reclaim disk space, remove the development apps and compiler output you created there. Keep the original app and extracted prerequisites.

### Engine only

Compiling the engine needs the same tools and no installed app. This example selects the public edition with `frames.mof`. Use `-DMO_PUBLIC_BUILD=OFF` in a separate build directory for a personal app with `frames.sjf`.

```sh
cmake -S . -B build/vibe-public -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_OSX_DEPLOYMENT_TARGET=13.0 \
  -DRA2_NATIVE_YR=ON -DMO_PUBLIC_BUILD=ON -DRA2_SDL_SOURCE="$RA2_SDL_SOURCE" \
  -DPython3_EXECUTABLE="$(command -v python3)"
RA2_LAYOUT_CACHE=0 cmake --build build/vibe-public --target yr-native --parallel 4
```

### Mac release installer

Players can use the [prebuilt installer](README.md#play-on-your-mac). To work on the installer itself, use Xcode Command Line Tools and the public release app at `$APP`. The build reads the verified icon and version from your app. It produces an ad hoc installer ZIP under `dist/` and refuses to overwrite an existing ZIP.

```sh
python3 -B packaging/vibe/build_installer.py "$APP"
```

Run the offline checks from the repository root. Only the optional full installation test needs the released game files.

```sh
mkdir -p build
xcrun swiftc -swift-version 5 -target arm64-apple-macos13.0 -parse-as-library -O \
  packaging/vibe/InstallerCore.swift packaging/vibe/InstallerTests.swift -o build/test-installer
build/test-installer packaging/vibe/Release.json
```

For a full test, append the folder containing the three `.vibe` files and a new, empty output folder to the last command. The test verifies the restored app without launching it. Allow 16 GB of free space in addition to the downloads.

`packaging/vibe/Release.json` pins the tag, ordered part sizes and SHA-256 digests, the complete ZIP and the app’s signed files. The parts are consecutive byte ranges of the release ZIP in manifest order. For a new build, generate the checksums from the exact files you plan to publish and test the whole install before tagging. Keep the ZIP, parts and any local credentials out of commits.

### Editing generated gameplay rules

The build uses the committed `yr/fixups.json`. Only regenerating the Mental Omega block requires the original 3.3.6 Game folder with its INI files and MIX archives as well as an installed 39.7 app. To check for drift without writing anything, run the following from the checkout root.

```sh
export MO_SOURCE_GAME="$HOME/Games/Mental Omega/Game"
export MO_TEST_APP="$APP"
python3 -B mo/extend.py --check
```

After an intentional rule change, run the command without `--check`, review the diff and repeat the check. Leave the manually maintained entries on either side of the generated block in their existing order.

## Before submitting

Use the checks relevant to your changes. The first group uses local source files. The C++ tests need the Mac command line tools.

```sh
python3 -B tools/check_tree.py
python3 -B tests/test_vibe_build.py
python3 -B yr/tools/test_mac_link.py
python3 -B mo/test_solo_app.py
python3 -B mo/test_replay_checks.py
python3 -B mo/test_loopback.py
python3 -B mo/vibe39/test_join.py
python3 -B mo/vibe39/diagnostics/test_diagnostics.py
python3 -B mo/vibe39/diagnostics/test_window_helper.py
python3 -B mo/vibe39/diagnostics/test_first_second.py
python3 -B mo/vibe39/diagnostics/test_automatic_lan.py
python3 -B mo/vibe39/diagnostics/test_fresh_pair.py
git diff --check
git diff --cached --check
git status --short
```

For the next group use the build folder and app from the same edition. The UI test needs a logged-in graphical session. It checks the dialogs offscreen. The save tests simulate failed writes and verify the previous slot is readable.

```sh
BUILD="$PWD/build/vibe-public"
APP="$PWD/dist/public/Mental Omega Vibe Edition.app"
export MO_TEST_APP="$APP"
ctest --test-dir "$BUILD" -L static --output-on-failure
python3 -B mo/vibe39/save_test.py --sanitize
python3 -B mo/vibe39/faithful/performance/states/check.py --sanitize
python3 -B mo/vibe39/branding/check_rendering.py --sanitize --sdl-library "$BUILD/sdl3/libSDL3.0.dylib"
VIBE_MISSION_INDEX="$APP/Contents/Resources/Game/Missions.tsv" /bin/zsh mo/vibe39/branding/check_ui.sh
```

## Test a playable app

Quit any running game. Keep test clients, reports and profiles local. Run each command separately. The save test checks a level 2 skirmish across fresh game processes. The LAN test uses two isolated clients on localhost. It checks the lobby, chat and simulation. A physical two-Mac game needs separate testing.

```sh
python3 -B mo/test_saves.py --app "$APP" --dialog --load-dialog --level 2
python3 -B mo/vibe39/pair.py --app "$APP" --lan --frames 2200
```

For comparisons, use `--load-app` with the save test or `--peer` with the LAN test. For the optional army composition diagnostic, set `VIBE_TECH_GUIDE` to the path to the release’s offline Tech Era Guide HTML file. Keep it outside the checkout.

### Recovering a private match

To exercise the game's Tailscale connection on one Mac, set `OTHER_APP` to the public bundle or the same app as `APP`. This test runs a host and guest on localhost. It uses no Tailscale account, invitation or external relay.

```sh
MO_FRAMES=2400 python3 -B mo/pair.py --tailscale-loopback \
  --host-app "$APP" --guest-app "$OTHER_APP" --guest-first --mixed-displays \
  --simulate-delay --reorder-load --outage 8 --pings --era 4
```

The two clients use different display settings. The test delays packets, drops every hundredth packet outside a simulated interruption and sends a late loading update. It checks that both clients recover after eight seconds without traffic, then compares their simulation records. It also checks chat, map signals and the tech limit. The frame numbers refer to simulation ticks. A live network and visible display need separate tests.

### Map menus and previews

These two checks open Customize Battle with disposable settings, muted audio and hidden video. The first visits all 21 Skirmish modes. The second uses a local LAN lobby to visit all 25 modes and load every map preview. Neither needs a second player.

```sh
python3 -B mo/vibe39/search_test.py --app "$APP" --all-modes
python3 -B mo/vibe39/search_test.py --app "$APP" --previews
```

The tests expect the supplied catalog of 766 release maps and 12 extras. They compare the map files, mode assignments, labels and row order. They exercise search, keyboard navigation, preview loading, Cancel and Use Map. Skirmish omits No Rush and the three co-op difficulties.

To review a saved run, use `--verify "$REPORT"` in place of `--app "$APP"` and keep the other flags. Set `REPORT` to the printed folder. This checks the log only. Run against the app again to verify the current files.

### Single-player checks

Use the same Vibe Edition app for the executable, maps and rules. These checks use isolated profiles, dummy audio and video, and one game process at a time by default. Run on an APFS volume with space for temporary data and saves.

```sh
export MO_TEST_APP="$APP"
python3 -B mo/test_progression.py --graph-only
python3 -B mo/test_solo.py --app "$APP"
python3 -B mo/test_relaunch.py "$REPORTS" --app "$APP"
```

Set `REPORTS` to the first line printed by `test_solo.py` before running the last command. It checks the recorded executable, reports and three saves before loading them through Single Player. To try another reader, use `--app "$OTHER_APP" --source-app "$APP"`. Keep the reports and temporary profiles in their original locations.

The suite verifies saves, effect timers, AI expansion and scripted mission actions. Its score-screen checks trigger victories to exercise transitions.

To check the first 300 simulation ticks of all 97 entries on Normal, use the same `MO_TEST_APP`. The catalog check makes a temporary copy of the signed app with macOS file cloning. Keep the app and checkout on the same APFS volume.

```sh
MO_ONLY= MO_WORKERS=1 MO_FRAMES=300 MO_DIFFICULTY=1 MO_TEST_RENDER_BATCH=1 python3 -B mo/test_mission_catalog.py
```

Set `MO_ONLY=all1,sov1,EPEACE,FNOBODY` to check just the four campaign openings. Each run checks the scenario, difficulty, simulation samples, input checkpoints and clean exit. The test retains logs and discards each temporary profile. Passing this check establishes that missions start and advance. The longer tests below check specific objectives and victories.

### Checking campaign views and effects

Run each check separately with the app closed and `MO_TEST_APP` set as above. The opening view check needs Pillow.

```sh
python3 -B mo/test_missions.py
python3 -B mo/test_mission_fixes.py "$MO_TEST_APP/Contents/MacOS/MentalOmega"
python3 -B mo/test_objectives.py --mission ETACI
```

The four Hard opening tests centre the test pointer and inspect the battlefield at tick 2,100. The saved pictures come from the hidden 800 × 600 software display. They can identify a blank view. Use a visible window to check Metal shading and frame rate.

The effect tests check the expected warheads and their radii on three supplied missions. In Time Capsule, five allied drones should survive the idle opening. A diagnostic command then destroys one drone at tick 390 to test its warning. The game must emit exactly one radius-18 warning and keep running through tick 600. This controlled check leaves the mission files untouched.

The Taciturn test follows three Adepts until they find the spy and the pursuit starts. It stops at the first objective.

### Playing missions to victory

These longer tests use the unmodified 3.3.6 missions shipped in Vibe Edition. Each starts on Easy with a fixed seed and requires the game to award victory. Leave the app closed. Run one command at a time after setting `MO_TEST_APP` to the installed bundle.

```sh
python3 -B mo/test_gardener.py --continue-campaign
python3 -B mo/test_campaign_replay.py SJUGGER
python3 -B mo/test_campaign_replay.py ADEMON
python3 -B mo/test_objectives.py --mission SROAD
```

| Mission | What the test checks |
| --- | --- |
| The Gardener | Four scientists evacuate, the transport reaches the portal and Continue opens Panic Cycle. |
| Juggernaut | Congress survives the timed defence across two saves and three game processes. |
| Digital Demon | The assembly objectives, escort and evacuation complete across fourteen saves and fifteen game processes. |
| Road to Nowhere | Defend the western approach, cover the last landing in the east, and complete the countdown and departure sequence. |

For a shorter Road to Nowhere check, add `--defense-checkpoint`. It requires both launchers at full health entering the final wave and stops before victory.

The [player inputs](mo/routes) contain orders, clicks and observation requests. The runner verifies the mission and rules, loads only saves it has just made and rejects a forced outcome. A unit can be unavailable when a scheduled order arrives. The checks compare the exact order sequence and require the objective events and victory.

Juggernaut and Digital Demon print a report folder. To check an existing report, repeat the command with `--verify "$REPORT"` and the same app. Compressed logs and checkpoint hashes stay local. The temporary saves are discarded. These hidden tests skip movies and sound and measure simulation behaviour only.

## Source map

| Area | Location |
| --- | --- |
| Graphics, launcher, Metal and input | [platform/sdl](platform/sdl) |
| Networking, storage and host integration | [port](port) |
| Engine configuration and rules | [yr](yr) and [mo/extend.py](mo/extend.py) |
| LAN and performance tests | [mo/vibe39](mo/vibe39) |
| Launcher and rendering tests | [mo/vibe39/branding](mo/vibe39/branding) |
| Packaging and source checks | [tools](tools) |

Keep game data, release archives, signing material, machine-specific settings and player files out of commits. Preserve the vendor pins, licensing notices and source headers. Review both tracked and untracked files before submitting.
