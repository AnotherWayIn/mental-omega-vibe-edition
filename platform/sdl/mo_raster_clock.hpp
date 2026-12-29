// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <cstdint>

namespace mo_motion {
// Presentation only. Times are successive successful primary SDL returns in
// nanoseconds, never a simulation clock, midpoint, callback or CPU duration.
struct RasterClock {
    struct View {
        bool local;    // fast local window, paced 60 Hz, modern tactical scene
        bool focused;  // active and focused, no resize or window transition
        bool capture;  // reading or comparing the full-size picture
        int speed, width, height;
        bool eligible() const {
            return local && focused && !capture && speed==0 && width>0 && height>0;
        }
    };
    void reset() { *this={}; }

    // Query before drawing. Do not enable a scaled frame across a gap or
    // window change, even if the last completed frame requested one.
    bool reduce(int frame,View v) const {
        return reduced && v.eligible() && adjacent(frame,v);
    }
    // Returns the recommendation for the next consecutive eligible frame.
    bool presented(int frame,std::uint64_t now,View v) {
        if (frame<=0 || !v.eligible() || !now) { reset(); return false; }
        auto gap=now-last;
        if (!adjacent(frame,v) || now<=last || gap>=60'000'000) {
            // A pause breaks the sequence even under sustained pressure.
            reset();
        } else if (reduced && gap>=stall && !underLoad(true)) {
            // An isolated stall is not evidence of a slow renderer. Only
            // keep the smaller target if the preceding swaps justify it.
            reset();
        } else {
            // Keep the same bounded history at either resolution. Otherwise
            // repeated three-refresh swaps restore the costliest target.
            delays[cursor]=std::uint32_t(gap);
            cursor=(cursor+1)%12;
            if (!reduced) {
                reduced=underLoad(false);
            } else if (gap>=stall) {
                elapsed=used=stable=0;
            } else {
                // Only try full resolution after five seconds of stable output.
                elapsed+=gap;
                if (++used==30) {
                    stable=elapsed<=510'000'000 ? stable+1 : 0;
                    used=elapsed=0;
                    if (stable>=10) reset();
                }
            }
        }
        tick=frame; last=now;
        width=v.width; height=v.height;
        return reduced;
    }

private:
    static constexpr std::uint32_t stall=40'000'000, cap=26'000'000;
    bool underLoad(bool extended) const {
        if (!delays[cursor]) return false; // fewer than 12 positive intervals
        std::uint32_t halves[2]{};
        unsigned slow=0,capped=0;
        for (unsigned i=0;i<12;++i) {
            const auto dt=delays[(cursor+i)%12];
            halves[i/6]+=dt>cap ? cap : dt;
            slow+=dt>=17'200'000;
            capped+=dt>=cap;
            extended|=dt>=stall;
        }
        // Keep both six-swap budget tests. In a window containing a stall,
        // require eight delays at the cap, not eight ordinary slow swaps.
        return (extended ? capped : slow)>=8 && halves[0]>104'000'000 &&
               halves[1]>104'000'000 && halves[0]+halves[1]>213'000'000;
    }
    bool adjacent(int frame,View v) const {
        return last && frame>0 && tick==frame-1 && width==v.width && height==v.height;
    }
    std::uint64_t last=0,elapsed=0;
    std::uint32_t delays[12]{};
    int tick=0,width=0,height=0;
    unsigned cursor=0,used=0,stable=0;
    bool reduced=false;
};
}
