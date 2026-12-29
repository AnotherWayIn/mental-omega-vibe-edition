# Mental Omega Vibe Edition

**0.10.0 build 39.7** runs on Apple silicon Macs with macOS 13 or later. It includes the Metal renderer, Modern and Classic artwork options, campaigns, skirmish and Mac multiplayer.

## Play on your Mac

**[Download the Mac installer](https://github.com/AnotherWayIn/mental-omega-vibe-edition/releases/download/v0.10.0-39.7/Install-Vibe-Edition-39.7.zip)** · [Build 39.7 release and checksums](https://github.com/AnotherWayIn/mental-omega-vibe-edition/releases/tag/v0.10.0-39.7)

You need an Apple silicon Mac with macOS 13 or later, about 23 GB free during installation and access to this repository. No build tools are needed.

1. Sign in to GitHub in your default browser, download the installer above and open the ZIP if necessary.
2. Open **Install Vibe Edition** and click **Install & Play**. Allow the three game files (6.42 GB total) to download into the same folder. Leave the installer open while it checks the files, installs the game and opens it.
3. Next time, open **Mental Omega Vibe Edition** from your home folder’s **Applications** folder or the destination you chose. You can delete the three `.vibe` downloads after the game opens.

The installer and game have ad hoc signatures without a Developer ID or notarization. If macOS blocks first launch, [review Apple’s instructions](https://support.apple.com/en-us/102445) and only approve a copy you trust.

If a download stalls, check your browser for prompts and confirm your account has access. You can also download all three `.vibe` files from the release page, choose their folder under **Downloads** in the installer and click **Install & Play**. The installer leaves existing apps untouched. Pick another destination to keep two copies.

Choose **Single Player** for a mission or skirmish. New profiles use **Modern HD**. Change the artwork in **Graphics & Display → Graphics**.

For a LAN game, use matching builds on the same network. Open **Network**, have one player host and have the other join the room. For a private remote match, connect both Macs to the same Tailscale network and use **Tailscale → Join via Link** on the joining Mac. Share the invitation privately. It expires after five minutes.

## Contribute

See [the contributor guide](CONTRIBUTING.md) for prerequisites, source checks, and how to make a separate test app using your existing 39.7 installation. The build leaves that installation intact. You can run source checks without game data.

```sh
python3 -B tools/check_tree.py
python3 -B tests/test_vibe_build.py
```

Keep local game files, release packages, keys, invitations, profiles, logs and test captures out of commits.

## Credits and licensing

The engine is based on [meastes/redalert2-modern at c1d0ff4](https://github.com/meastes/redalert2-modern/tree/c1d0ff42e00b035d3626a554c0434dad165c89d4). See [LICENSE](LICENSE), [THIRD_PARTY.md](THIRD_PARTY.md) and the vendor notices. [UPSTREAM.md](UPSTREAM.md) documents the upstream project and its other build targets. The source checkout and GitHub’s automatic source archives omit game content and upstream app icon images.
