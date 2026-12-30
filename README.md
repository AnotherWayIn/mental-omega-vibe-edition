# Mental Omega Vibe Edition

Play campaigns, skirmishes and Mac multiplayer on Apple silicon. Vibe Edition runs on Metal and lets you switch between the original Classic look and Modern HD.

**[Download the Mac installer](https://github.com/AnotherWayIn/mental-omega-vibe-edition/releases/download/v0.10.0-39.7/Install-Vibe-Edition-39.7.zip)** · [Release notes and checksums](https://github.com/AnotherWayIn/mental-omega-vibe-edition/releases/tag/v0.10.0-39.7) · [Installation](#play-on-your-mac) · [Play online with Tailscale](#play-online-with-tailscale)

**0.10.0 build 39.7** · Apple silicon · macOS 13 or later · 6.42 GB download · 23 GB free during installation

[![Armoured columns attack a snowbound base, with fire and smoke spreading across the front and the infantry panel open on the right](docs/screenshots/battle.jpg)](docs/screenshots/battle.jpg)

*A staged campaign battle in Modern HD. The gallery shows build 39.7. Select any screenshot to see it at full size.*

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

Tailscale lets two Macs play over the internet. The game has no preset account, network or opponent. If your Macs can already reach each other through Tailscale, skip to [Start a match](#start-a-match). Select any screenshot to enlarge it.

#### One-time setup

**Both players** install Tailscale and [share just their gaming Macs](https://tailscale.com/docs/features/sharing) with each other.

1. On the [Tailscale download page](https://tailscale.com/download/mac), choose **macOS** and click **Download Tailscale for macOS**. Run the installer and open Tailscale.
2. Allow the [network extension](https://tailscale.com/docs/concepts/macos-sysext) and VPN configuration if prompted. Sign in with your own account.

<p align="center">
  <a href="docs/screenshots/tailscale/mac-download.png"><img src="docs/screenshots/tailscale/mac-download.png" width="456" alt="The macOS tab selected above the Download Tailscale for macOS button"></a>
  <a href="docs/screenshots/tailscale/sign-in.png"><img src="docs/screenshots/tailscale/sign-in.png" width="192" alt="Tailscale sign-in screen with an empty email field and a choice of sign-in providers"></a>
</p>

3. Open [Machines](https://console.tailscale.com/admin/machines). Beside your gaming Mac, click **… → Share → Share by email**. Enter your friend’s email and click **Share**.
4. Accept your friend’s Tailscale email invitation in your browser. Click the Tailscale icon in the menu bar and check that you can see their Mac. Leave Tailscale connected.

Only share with someone you trust. Sharing can give them access to other services on that Mac until you [revoke access](https://tailscale.com/docs/features/sharing#revoke-an-invite).

#### Start a match

Both players open the Vibe Edition launcher and click **Tailscale**. Pick one person to host. The host creates a fresh **game link** for each match. This link is separate from the Tailscale setup email.

<details>
<summary>Show where to click in the launcher</summary>

<p align="center">
  <a href="docs/screenshots/tailscale/launcher.png"><img src="docs/screenshots/tailscale/launcher.png" width="210" alt="Vibe Edition launcher with Tailscale as the third button, below Choose Mission"></a>
  <a href="docs/screenshots/tailscale/choose-role.png"><img src="docs/screenshots/tailscale/choose-role.png" width="270" alt="Play over Tailscale with Host Game above Join via Link"></a>
</p>

</details>

**Host** — Choose **Host Game**, enter a display name and click **Copy Link and Wait**. Send the link privately to your friend and keep the window open. The link contains your Tailscale address and expires in **five minutes**.

**Guest** — Choose **Join via Link**. Paste the full game link, click **Review Invite**, check the host and click **Join Game**.

<p align="center">
  <a href="docs/screenshots/tailscale/host-game.png"><img src="docs/screenshots/tailscale/host-game.png" width="326" alt="Host window with a sample display name above Copy Link and Wait"></a>
  <a href="docs/screenshots/tailscale/join-link.png"><img src="docs/screenshots/tailscale/join-link.png" width="408" alt="Guest window with an empty game link field above Review Invite"></a>
</p>

When **Macs connected** appears, both players click **Open Game**, then choose **Network** on the main menu.

<p align="center">
  <a href="docs/screenshots/tailscale/connected.png"><img src="docs/screenshots/tailscale/connected.png" width="258" alt="The guest sees Macs connected and a blue Open Game button"></a>
  <a href="docs/screenshots/tailscale/network.png"><img src="docs/screenshots/tailscale/network.png" width="358" alt="The Network button highlighted just below Internet on the main menu"></a>
</p>

In the screenshots, **Alpha** hosts and **Bravo** joins. Look for your host’s name under **Games**.

1. **Host** — Click **New** and pick a map.
2. **Guest** — Select the host’s room and click **Join**.

<p align="center">
  <a href="docs/screenshots/tailscale/new-room.png"><img src="docs/screenshots/tailscale/new-room.png" width="398" alt="Alpha in the Network lobby with New highlighted"></a>
  <a href="docs/screenshots/tailscale/join-room.png"><img src="docs/screenshots/tailscale/join-room.png" width="398" alt="Bravo selects Alpha’s Game with Join highlighted"></a>
</p>

3. **Guest** — Click **Accept** when ready.
4. **Host** — Wait for **2 of 2 ready**, then click **Start Game**.

<p align="center">
  <a href="docs/screenshots/tailscale/accept.png"><img src="docs/screenshots/tailscale/accept.png" width="398" alt="Guest screen with 1 of 2 ready and Accept highlighted"></a>
  <a href="docs/screenshots/tailscale/start-game.png"><img src="docs/screenshots/tailscale/start-game.png" width="398" alt="Host screen with 2 of 2 ready and Start Game highlighted"></a>
</p>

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
