// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <stdint.h>

namespace mo_network {

// Main thread only. The cursor timer can unlock the primary surface while
// SDL is waiting for a drawable. Re-presenting that scene immediately
// after the swap makes the next input pump wait another whole refresh.
// Keep the request pending until the next completed world pass. A short
// timeout lets an idle scene repaint even if a peer stops responding.
struct View {
    static constexpr uint64_t grace = 10000000; // 10 ms after swap return
    uint64_t shownAt = 0;
    bool world = false;
    bool foreground = false;

    void begin(bool tiles) { foreground = !tiles; }
    void complete() {
        if (foreground) {
            world = true;
            shownAt = 0;
        }
        foreground = false;
    }
    void presented(uint64_t now) { shownAt = world ? now : 0; }
    bool coalesce(uint64_t now) const {
        return shownAt && now - shownAt < grace;
    }
};

} // namespace mo_network
