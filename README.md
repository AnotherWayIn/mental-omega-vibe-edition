# Mental Omega Vibe Edition

**0.10.0 build 39.7** runs on Apple silicon Macs with macOS 13 or later. It includes the Metal renderer, Modern and Classic artwork options, campaigns, skirmish and Mac multiplayer.

## Play on your Mac

1. Get the separate **Mental Omega Vibe Edition 0.10.0 build 39.7.zip** from the maintainer. The GitHub source download contains no game files, maps or artwork.
2. Open the release ZIP in Finder. Drag **Mental Omega Vibe Edition.app** to Applications and open it. Use a trusted, signed release for distribution. If macOS blocks the app, ask the maintainer for a signed and notarized copy.
3. Choose **Single Player** for a mission or skirmish. New profiles use **Modern HD**. Change the artwork in **Graphics & Display → Graphics**.

For a LAN game, use matching builds on the same network. Open **Network**, have one player host and have the other join the room. For a private remote match, connect both Macs to the same Tailscale network and use **Tailscale → Join via Link** on the joining Mac. Share the invitation privately. It expires after five minutes.

## Contribute

See [the contributor guide](CONTRIBUTING.md) for prerequisites, source checks, and how to make a separate test app using your existing 39.7 installation. The build leaves that installation intact. You can run source checks without game data.

```sh
python3 -B tools/check_tree.py
python3 -B tests/test_vibe_build.py
```

Keep local game files, release packages, keys, invitations, profiles, logs and test captures out of commits.

## Credits and licensing

The engine is based on [meastes/redalert2-modern at c1d0ff4](https://github.com/meastes/redalert2-modern/tree/c1d0ff42e00b035d3626a554c0434dad165c89d4). See [LICENSE](LICENSE), [THIRD_PARTY.md](THIRD_PARTY.md) and the vendor notices. [UPSTREAM.md](UPSTREAM.md) documents the upstream project and its other build targets. This repository does not include game content or upstream app icon images.
