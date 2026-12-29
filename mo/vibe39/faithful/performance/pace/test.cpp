// SPDX-License-Identifier: GPL-3.0-or-later
#include "mo_raster_clock.hpp"
#include <algorithm>
#include <cassert>
#include <cstdio>
#include <iostream>
#include <string>

using Clock=mo_motion::RasterClock;
constexpr Clock::View play{true,true,false,0,2304,1440};
constexpr std::uint64_t at60=16'666'667, hot=19'500'000;

struct Feed {
    Clock clock;
    int tick=1;
    std::uint64_t now=1;
    Feed() { assert(!clock.presented(tick,now,play)); }
    bool step(std::uint64_t dt,Clock::View v=play) {
        now+=dt;
        auto next=clock.presented(++tick,now,v);
        assert(next==clock.reduce(tick+1,v));
        return next;
    }
    void heat() {
        for (int i=0;i<11;i++) assert(!step(hot));
        assert(step(hot));
    }
};

void controls() {
    // No decision from a single delayed frame at any offset, two delayed
    // returns six frames apart, early catch-up, or isolated long stalls.
    Feed steady;
    for (int i=0;i<300;i++) assert(!steady.step(at60));
    for (unsigned ms: {23,32,39,40,42,85,360,720}) {
        for (int i=0;i<50;i++) assert(!steady.step(i==5||i==11?ms*1'000'000ULL:at60));
    }
    for (int i=0;i<90;i++) assert(!steady.step(i%2 ? 22'000'000 : 11'333'334));
    Feed threshold; for (int i=0;i<60;i++) assert(!threshold.step(17'750'000)); // exact threshold
    // The old average alone would have triggered in these controls.
    Feed brief;
    for (int i=0;i<6;i++) assert(!brief.step(at60));
    for (int i=0;i<7;i++) assert(!brief.step(22'000'000));
    for (int i=0;i<60;i++) assert(!brief.step(at60));
    for (auto speed: {17'750'001u,18'500'000u,20'000'000u,26'000'000u,33'333'334u}) {
        Feed f;
        for (int i=0;i<11;i++) assert(!f.step(speed));
        assert(f.step(speed));
    }
    // Exercise invalidation at both the decision and presentation boundary.
    for (int i=0;i<10;i++) {
        auto v=play;
        if (i==0) v.local=false;
        if (i==1) v.focused=false;
        if (i==2) v.capture=true;
        if (i==3) v.width=0;
        if (i==4) v.height=0;
        if (i==5) v.width=2112;
        if (i==6) v.height=1360;
        if (i==7) v.speed=1;
        if (i==8) v.speed=2;
        if (i==9) v.speed=-1;
        Feed f; f.heat();
        assert(!f.clock.reduce(f.tick+1,v));
        assert(!f.step(hot,v) && !f.clock.reduce(f.tick+1,play));
        assert(!f.step(hot));
        f.heat();
        if (!v.eligible()) for (int j=0;j<60;j++) assert(!f.step(hot,v));
    }
    for (int offset:{-4,-1,1,200}) {
        Feed f; f.heat(); f.tick+=offset;
        assert(!f.clock.reduce(f.tick+1,play));
        assert(!f.step(hot)); f.heat();
    }
    Feed bad; bad.heat();
    assert(!bad.step(0)); bad.heat();
    bad.now=1; assert(!bad.step(hot)); bad.heat();
    assert(!bad.step(45'000'000)); bad.heat();
    bad.clock.reset();
    assert(!bad.clock.reduce(bad.tick+1,play));
    assert(!bad.clock.presented(0,bad.now,play));

    Feed recover; recover.heat();
    for (int i=0;i<270;++i) assert(recover.step(at60));
    for (int i=0;i<30;++i) assert(recover.step(hot));
    for (int i=0;i<299;++i) assert(recover.step(at60));
    assert(!recover.step(at60)); recover.heat();
    std::puts("PASS isolated delay, jitter, activation, invalidation and stable recovery (300 intervals)");
}

void replay(const std::string &label, bool trace) {
    Clock clock;
    int tick=0,previous=0,start=0,changes=0,total=0,count=0;
    std::uint64_t now=0,last=0,initial=0,peak=0;
    std::uint64_t history[12]{};
    double evidence=0;
    bool prior=false;
    while (std::cin>>tick>>now) {
        assert(tick==previous+1 && now>last);
        if (!initial) initial=now;
        if (last) peak=std::max(peak,now-last);
        const bool reduced=clock.reduce(tick,play);
        if (trace && reduced!=prior) std::printf("RESET %d\n",tick);
        if (reduced) ++total;
        bool next=clock.presented(tick,now,play);
        if (next!=prior) {
            if (trace) std::printf("NEXT %d %d\n",tick+1,int(next));
            ++changes;
            if (!start) {
                start=tick;
                assert(tick>=13);
                evidence=(now-history[tick%12])/1e6;
            }
        }
        history[tick%12]=now;
        prior=next; last=now; previous=tick; ++count;
    }
    assert(count>0);
    std::printf("%-26s %4d returns, %6.3f/s, peak %7.3f ms, changes %d, first %d, evidence %.3f ms, next frames %d\n",
        label.c_str(),count,(count-1)*1e9/(last-initial),peak/1e6,changes,start,evidence,total);
    if (label=="stresstrialpublic174") assert(start==208 && changes==1 && total==838);
    if (label=="stress172" || label=="stresstrial174" || label=="stresstrialpublic174b" ||
        label=="waves172" || label=="waves172b" || label=="wavestrialpublic174")
        assert(!changes && !total);
}
int main(int argc,char **argv) {
    if (argc==1) controls();
    else replay(argv[1],argc==3 && std::string(argv[2])=="--events");
}
