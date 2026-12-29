// SPDX-License-Identifier: GPL-3.0-or-later
// Local regression test for cursor updates during network play.
#include "../../../platform/sdl/mo_network_view.hpp"
#include <cassert>
#include <cstdio>
#include <initializer_list>
int main() {
    mo_network::View view;
    uint64_t time=1000000000;
    view.presented(time);
    assert(!view.coalesce(time));
    for (unsigned rate : {20u,30u,45u,60u}) {
        view={};
        int passes=0;
        for (unsigned tick=0;tick<rate*4;++tick) {
            // Three legitimate renders can share a simulation tick. An
            // internal tile cache rebuild is not a new battlefield image.
            int renders=(tick+1)*60/rate - tick*60/rate;
            for (int draw=0;draw<renders;draw++) {
                if (passes) {
                    assert(view.coalesce(time));
                    view.begin(true);
                    view.complete();
                    assert(view.coalesce(time+118000));
                }
                view.begin(false);
                view.complete();
                assert(!view.coalesce(time+120000));
                ++passes;
                time+=16666667;
                view.presented(time);
                for (uint64_t delta : {0u,43000u,118000u,3950000u,9999999u})
                    assert(view.coalesce(time+delta));
                assert(!view.coalesce(time+10000000));
                assert(!view.coalesce(time+16666667));
            }
        }
        assert(passes==240);
        view={}; // new match, display covered, or rendering mode changed
        assert(!view.coalesce(time));
        std::printf("PASS %u ticks/s, %d foreground passes and %d cursor intervals\n",rate,passes,passes*5);
    }
}
