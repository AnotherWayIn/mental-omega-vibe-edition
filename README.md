# Mental Omega Vibe Edition

This is the macOS source snapshot for **0.10.0 build 39.6**, with multiplayer compatibility number 39. It includes the Apple silicon game host, Metal renderer, gameplay extensions, LAN support and developer tests.

## Playing with the new artwork

The launcher starts fresh profiles in **Modern**. Choose **Graphics & Display → Graphics → Modern** to switch back from a previously saved preference. In a match, **Options → Enhancements → Picture scaling** controls sampling. Sharp, Smooth and Nearest all use the Modern artwork. Classic remains available.

## Checking the source

From the project root, use Python 3.12 and the macOS command line tools. The last command renders the launcher and HUD in a temporary directory and needs a logged-in graphical session.

```sh
python3 -B tools/check_tree.py
python3 -B mo/vibe39/diagnostics/test_diagnostics.py
/bin/zsh mo/vibe39/branding/check_ui.sh
```

To exercise the renderer without running the game, set `RA2_SDL_SOURCE` to your SDL source directory and run `python3 -B mo/vibe39/faithful/performance/states/check.py --sanitize`.

For the live comparison, install Pillow, use a visible 1440 × 900 point Retina desktop and quit any running game. Supply both app bundles and a new output folder outside this checkout. The test runs one match at a time, uses temporary player settings and keeps all captures local. The previous build is the control.

```sh
python3 -B mo/vibe39/branding/capture_sprites.py "$APP_395" "$APP_396" "$RUNS"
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

The engine target alone produces a development executable. A playable app also needs separately supplied game data, the Vibe interface and HD art, a matching SDL framework and the bundle layout. The local incremental staging scripts in `mo/vibe39` use prior build inputs. A clean checkout does not include those inputs, prebuilt apps, archives, signing identities, saves, network configuration or player profiles.

On a Mac with limited storage, set `RA2_LAYOUT_CACHE=0` in the build environment to skip retaining the compiler's intermediate layout dumps. This trades extra work on a subsequent rebuild for several hundred MiB of free space.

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
