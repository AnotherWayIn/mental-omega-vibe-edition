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
        if (!adjacent(frame,v) || now<=last || gap>=40'000'000) {
            reset();
        } else if (reduced) {
            // Only try full resolution after five seconds of stable output.
            elapsed+=gap;
            if (++used==30) {
                stable=elapsed<=510'000'000 ? stable+1 : 0;
                used=elapsed=0;
                if (stable>=10) reset();
            }
        } else {
            // Require both halves of the last 12 intervals to miss budget.
            // Cap the evidence from any one hitch; retain all early returns.
            delays[cursor]=gap>26'000'000 ? 26'000'000 : std::uint32_t(gap);
            cursor=(cursor+1)%12;
            if (used<12) ++used;
            if (used==12) {
                std::uint32_t a=0,b=0;
                unsigned slow=0;
                for (unsigned i=0;i<6;++i) {
                    auto left=delays[(cursor+i)%12],right=delays[(cursor+i+6)%12];
                    a+=left;
                    b+=right;
                    slow+=(left>=17'200'000)+(right>=17'200'000);
                }
                if (slow>=8 && a>104'000'000 && b>104'000'000 && a+b>213'000'000) {
                    reduced=true;
                    used=0;
                }
            }
        }
        tick=frame; last=now;
        width=v.width; height=v.height;
        return reduced;
    }

private:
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
