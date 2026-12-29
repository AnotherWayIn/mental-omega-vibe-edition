#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
set -eu
cd "$(dirname "$0")"
clang++ -std=c++17 -fobjc-arc -framework AppKit -framework Foundation test_tailnet.mm -o test_tailnet
clang++ -std=c++17 -fobjc-arc -framework AppKit -framework Foundation -DMO_LOCAL_PANEL_TEST test_tailnet.mm -o test_tailnet_panel
