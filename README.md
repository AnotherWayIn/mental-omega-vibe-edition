# Mental Omega Vibe Edition

Play campaigns, skirmishes and Mac multiplayer on Apple silicon. Vibe Edition runs on Metal and lets you switch between the original Classic look and Modern HD.

**[Download the Mac installer](https://github.com/AnotherWayIn/mental-omega-vibe-edition/releases/download/v0.10.0-39.7/Install-Vibe-Edition-39.7.zip)** · [Release notes and checksums](https://github.com/AnotherWayIn/mental-omega-vibe-edition/releases/tag/v0.10.0-39.7) · [Installation](#play-on-your-mac) · [Play online with Tailscale](#play-online-with-tailscale)

**0.10.0 build 39.7** · Apple silicon · macOS 13 or later · 6.42 GB download · 23 GB free during installation

[![Armoured columns attack a snowbound base, with fire and smoke spreading across the front and the infantry panel open on the right](docs/screenshots/battle.jpg)](docs/screenshots/battle.jpg)

*A staged campaign battle in Modern HD. All five screenshots come from build 39.7. Select any image to see it at full size.*

## Screenshots

The same Allied base in both graphics modes. Compare the terrain around the tanks, the roofs of the buildings and the production sidebar. New profiles start in **Modern HD**. Switch modes in **Graphics & Display → Graphics**.

| Classic | Modern HD |
| --- | --- |
| [![Classic terrain and buildings with the blue Allied sidebar](docs/screenshots/classic.jpg)](docs/screenshots/classic.jpg) | [![The same base with detailed ground textures, shaded buildings and a redesigned production sidebar](docs/screenshots/modern-hd.jpg)](docs/screenshots/modern-hd.jpg) |

| Main menu | Skirmish setup |
| --- | --- |
| [![Vibe Edition main menu with a tank overlooking a city at dusk](docs/screenshots/main-menu.jpg)](docs/screenshots/main-menu.jpg) | [![Border Order skirmish setup with the Tech Era set to 2000, level 7](docs/screenshots/tech-era.jpg)](docs/screenshots/tech-era.jpg) |

In **Skirmish**, use the arrows under **Tech Era** to limit which units and buildings players can unlock. The year and description show what each level adds.

## Play on your Mac

No GitHub account, Wine or build tools are needed.

1. [Download the installer](https://github.com/AnotherWayIn/mental-omega-vibe-edition/releases/download/v0.10.0-39.7/Install-Vibe-Edition-39.7.zip) and open the ZIP if needed.
2. Open **Install Vibe Edition** and click **Install & Play**. Leave the installer open while it downloads the three game files, checks them and opens the game.
3. Next time, open **Mental Omega Vibe Edition** from your home folder’s **Applications** folder or the destination you chose. You can delete the three `.vibe` downloads after the game opens.

The installer and game have ad hoc signatures without a Developer ID or notarization. If macOS blocks first launch, [review Apple’s instructions](https://support.apple.com/en-us/102445) and only approve a copy you trust.

If a download stops, click **Install & Play** again. The installer reuses verified files. You can also save the three `.vibe` files from the [release page](https://github.com/AnotherWayIn/mental-omega-vibe-edition/releases/tag/v0.10.0-39.7) in one folder and select it under **Downloads**. To keep an existing app and install a second copy, choose another destination.

## Play with another Mac

Use the same Vibe Edition build on both Macs. On the same Wi-Fi or LAN, choose **Play Offline or LAN → Network**. One player hosts and the other joins. Tailscale is optional.

### Play online with Tailscale

Tailscale lets two Macs play over the internet. The game has no preset account, network or opponent. If both Macs are already on the same Tailscale network, skip to [Start a match](#start-a-match).

#### One-time setup

**Both players** follow these steps to [share just their gaming Macs](https://tailscale.com/docs/features/sharing) with each other.

1. [Download Tailscale for Mac](https://tailscale.com/download/mac), run the installer and open Tailscale. Allow its network extension and VPN configuration if prompted.
2. Sign in with your personal account. Open [Machines](https://console.tailscale.com/admin/machines) and find your Mac.
3. Click **… → Share → Share by email** beside your Mac. Enter your friend’s email and click **Share**.
4. Accept your friend’s Tailscale email invitation in your browser. Click the Tailscale icon in the menu bar and look for their Mac. Leave Tailscale connected.

Only share with someone you trust. Sharing can give them access to other services on that Mac until you [revoke access](https://tailscale.com/docs/features/sharing#revoke-an-invite).

#### Start a match

1. **Host** — In the Vibe Edition launcher, choose **Tailscale → Host Game**, enter a display name and click **Copy Link and Wait**. Send the game link privately and keep the window open. The link contains your Tailscale address and expires in five minutes.
2. **Guest** — In the launcher, choose **Tailscale → Join via Link**. Paste the full game link, click **Review Invite**, check the host and click **Join Game**.
3. **Both** — When **Macs connected** appears, click **Open Game**.
4. **Host** — Choose **Network → New** and pick a map.
5. **Guest** — Open **Network**, select the room and click **Join**, then **Accept**.
6. **Host** — Click **Start Game**.

**Trouble connecting?** Check both Macs are online in Tailscale and try a fresh game link. Custom Tailscale rules must allow UDP port 26308 between the Macs.

## Contribute

See [the contributor guide](CONTRIBUTING.md) for prerequisites, source checks, and how to make a separate test app using your existing 39.7 installation. The build leaves that installation intact. You can run source checks without game data.

```sh
python3 -B tools/check_tree.py
python3 -B tests/test_vibe_build.py
```

Keep local game files, release packages, keys, invitations, profiles, logs and test captures out of commits.

## Credits and licensing

The engine is based on [meastes/redalert2-modern at c1d0ff4](https://github.com/meastes/redalert2-modern/tree/c1d0ff42e00b035d3626a554c0434dad165c89d4). See [LICENSE](LICENSE), [THIRD_PARTY.md](THIRD_PARTY.md) and the vendor notices. [UPSTREAM.md](UPSTREAM.md) documents the upstream project and its other build targets. The source checkout and GitHub’s automatic source archives omit game content and upstream app icon images.
