// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
// Both installations have the same visible identity. Keep existing profiles,
// registered invitation schemes and installed art formats independent.
#define MO_EDITION_TITLE "Mental Omega — Vibe Edition"
#define MO_BADGE_TITLE "Mental Omega"
#define MO_BADGE_SUBTITLE "VIBE EDITION"
#define MO_HUD_TITLE "        MENTAL OMEGA   /   VIBE EDITION"
#if defined(MO_PUBLIC_BUILD)
#define MO_BUNDLE_ID "local.mo.native.public"
#define MO_PROFILE_DIR "Mental Omega Native Public"
#define MO_LAUNCH_SCHEME "mo-native-public"
#define MO_FRAMES_FILE "/frames.mof"
#define MO_FRAMES_MAGIC "MOFRM01"
#else
#define MO_BUNDLE_ID "local.mo.arm64"
#define MO_PROFILE_DIR "Mental Omega Native"
#define MO_LAUNCH_SCHEME "mo-native"
#define MO_FRAMES_FILE "/frames.sjf"
#define MO_FRAMES_MAGIC "SJFRM01"
#endif
#define MO_EDITION_VERSION "0.10.0"
// LAN wire compatibility value consumed by mo/lan_sync.py, independent of CFBundleVersion.
#define MO_EDITION_BUILD "39"
