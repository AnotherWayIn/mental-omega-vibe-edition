# Mental Omega Vibe Edition

This is the macOS source for **0.10.0 build 39.7**, with multiplayer compatibility number 39. It includes the Apple silicon game host, Metal renderer, gameplay extensions, LAN support and developer tests. The repository contains source only. A playable installation needs the separately supplied game data and artwork.

## Playing with the new artwork

The launcher starts fresh profiles in **Modern HD** and shows the selected graphics and window mode. To switch artwork, choose **Graphics & Display → Graphics → Modern** or **Classic**. In a match, **Options → Enhancements → Picture scaling** controls sampling. Sharp, Smooth and Nearest all keep Modern artwork when selected. The in-game **Original** preset changes controls and display options. Use the launcher to change artwork.

At 800 × 600, the sidebar stays at 100%. Choosing a larger battlefield restores your previous size. Changing zoom, sidebar size or scaling with a saved Original profile keeps the Modern vehicle detail and menu backdrop. Selecting Off in Modern still takes effect. Other edits leave automatic LAN display timing intact.

## Changes in 39.7

* **Choose Mission** searches the supplied index by title, faction or ID. Changing the filter keeps the current mission when it matches. Clearing an empty search restores the list. Normal remains the default difficulty.
* **Tailscale → Join via Link** accepts either Mac edition’s complete invitation. You can edit an invalid pasted link and review the sender before connecting. The host’s invitation lasts five minutes. A guest waits up to 30 seconds per attempt.
* The sidebar restores the pointer between build cards, beside the radar and over the opaque trim. A failed menu or card texture upload is retried after 12 draws. The original live radar and tactical map keep their game cursors.
* Accelerated windowed play keeps the existing lighting, effects and vehicle detail. Sustained slow frames can keep the existing 7/8 battlefield scale through a short stall. Isolated stalls, real pauses and focus changes reset the timing history. This adjustment never changes simulation time.

## Checking the source

From the project root, use Python 3.12 and the macOS command line tools. The last command checks the launcher and HUD offscreen in a temporary directory and needs a logged-in graphical session.

```sh
python3 -B tools/check_tree.py
python3 -B mo/vibe39/diagnostics/test_diagnostics.py
python3 -B mo/vibe39/diagnostics/test_window_helper.py
python3 -B yr/tools/test_mac_link.py
python3 -B mo/test_solo_app.py
/bin/zsh mo/vibe39/branding/check_ui.sh
```

To test the installed mission list, set `VIBE_MISSION_INDEX` to the path of `Contents/Resources/Game/Missions.tsv` inside your app before running the UI check. This verifies every ID, filter and difficulty selection. Campaign progression needs separate gameplay testing.

To exercise the renderer without opening a game, set `RA2_SDL_SOURCE` to your SDL source directory. The second command uses the built SDL library from the CMake instructions below. For a custom build folder, append `--sdl-library /path/to/libSDL3.0.dylib`.

```sh
python3 -B mo/vibe39/faithful/performance/states/check.py --sanitize
python3 -B mo/vibe39/branding/check_rendering.py --sanitize
```

For a live comparison, install Pillow, use a visible 1440 × 900 point Retina desktop and quit any running game. Set `APP_395` to the archival 39.5 app, `APP` to the current app and `RUNS` to a new output folder outside this checkout. The comparison needs 39.5 because it still shows the old sprites with Smooth selected. The test runs one match at a time, uses temporary settings and keeps all captures local.

```sh
python3 -B mo/vibe39/branding/capture_sprites.py "$APP_395" "$APP" "$RUNS"
python3 -B mo/vibe39/branding/verify_sprites.py "$RUNS"
```

The verification step also works on existing captures. It checks the recorded match state, Metal presentation timestamps and pixels in the construction yard, barracks and infantry. The scripted matches provide the launcher's profile choice explicitly. The separate UI test checks what the launcher selects with no preferences.

## Building the engine

Use an Apple silicon Mac with Xcode command line tools, CMake, Ninja, Python 3.12, the llvm-mingw headers and SDL 3.4.2 source. See [the upstream prerequisites](UPSTREAM.md#building). Set `RA2_LLVM_MINGW` and `RA2_SDL_SOURCE` to the local folders. The engine target uses the checked-in fixups.

```sh
cmake -S . -B build/mac -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_OSX_DEPLOYMENT_TARGET=13.0 -DRA2_NATIVE_YR=ON \
  -DRA2_SDL_SOURCE="$RA2_SDL_SOURCE"
cmake --build build/mac --target yr-native
```

For the public bundle, include `-DMO_PUBLIC_BUILD=ON` on the CMake configuration command. Use a separate build folder if you need both editions. The executable and frame bank must match.

The default macOS Ninja release build applies link fixes to temporary object copies. An unchanged second build should report `no work to do`. To check, repeat the build command after the first successful link. An older build folder may need one final recompile.

| CMake option | Frame bank in HDArt | Profile and invitation scheme |
| --- | --- | --- |
| `OFF` (default) | `frames.sjf` | Personal · `mo-native` |
| `ON` | `frames.mof` | Public · `mo-native-public` |

The engine target produces a development executable. A playable app also needs the game data, Vibe interface and HD art, a matching SDL library and the bundle layout. The earlier incremental staging and handoff scripts in `mo/vibe39` use local build inputs and archived test drivers. The CMake steps above work independently. A clean checkout excludes prebuilt apps, archives, signing identities, saves, network configuration and player profiles.

On a Mac with limited storage, set `RA2_LAYOUT_CACHE=0` in the build environment to skip retaining the compiler's intermediate layout dumps. This trades extra work on a subsequent rebuild for several hundred MiB of free space.

## Testing with installed apps

Set `APP` and `OLDER_APP` to the full paths of the matching current and previous Vibe Edition bundles. Quit the game before testing. The first command saves a level 2 skirmish in the previous build, then loads and saves it again in the new build. The second runs two isolated clients on loopback. Use `--peer "$OTHER_APP"` to test the second edition on the same Mac.

```sh
python3 -B mo/test_saves.py --app "$OLDER_APP" --load-app "$APP" --dialog --load-dialog --level 2
python3 -B mo/vibe39/pair.py --app "$APP" --lan --frames 2200
```

The clients use temporary test profiles and local logs. A loopback run checks the lobby, chat and simulation consistency. A match across two physical Macs needs separate verification.

### Single-player checks

Use the same Vibe Edition app for the executable, maps and rules. These checks use isolated profiles, dummy audio and video, and one game process at a time by default. Run on an APFS volume with space for temporary data and saves.

```sh
export MO_TEST_APP="$APP"
python3 -B mo/test_progression.py --graph-only
python3 -B mo/test_solo.py --app "$APP"
python3 -B mo/test_relaunch.py "$REPORTS" --app "$APP"
```

Set `REPORTS` to the first line printed by `test_solo.py` before running the last command. It checks the recorded executable, reports and three saves before loading them through Single Player. To try another reader, use `--app "$OTHER_APP" --source-app "$APP"`. Keep the reports and temporary profiles in their original locations.

The suite verifies saves, effect timers, AI expansion and scripted mission actions. Its score-screen checks trigger victories to exercise transitions. For a separate launch check of all 97 entries, run `python3 -B mo/test_mission_catalog.py` with the same `MO_TEST_APP`. Set `MO_ONLY=all1,sov1,EPEACE,FNOBODY` for just the four campaign openings. These checks do not establish that every campaign can be completed.

## Source map

| Area | Location |
| --- | --- |
| Graphics preferences, Metal drawing, input and macOS launcher | [platform/sdl](platform/sdl) |
| Networking, storage and host integration | [port](port) |
| Engine changes and generated source configuration | [yr](yr) and [mo/extend.py](mo/extend.py) |
| Build scripts, LAN checks and frame timing | [mo/vibe39](mo/vibe39) |
| Developer tests for graphics and identity | [mo/vibe39/branding](mo/vibe39/branding) |

## Provenance

The engine is based on [meastes/redalert2-modern at c1d0ff4](https://github.com/meastes/redalert2-modern/tree/c1d0ff42e00b035d3626a554c0434dad165c89d4). This snapshot starts a fresh history. See [LICENSE](LICENSE), [THIRD_PARTY.md](THIRD_PARTY.md) and the vendor notices. The upstream README is preserved in [UPSTREAM.md](UPSTREAM.md). Its packaging examples refer to the upstream project. Game content and upstream application icon images are excluded.
