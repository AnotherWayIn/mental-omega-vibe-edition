// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "mo_hud.hpp"
enum MOInterfaceStyle { MO_BODY, MO_MEDIUM, MO_HEADING, MO_TRACK, MO_CODE, MO_WORD, MO_SYMBOL, MO_ART, MO_HELP };
MOBitmap mo_interface_art(const uint16_t *,int style,int size,int width,int lines);
