// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
// Included in clockChecks. Only SDL calls and the pre-read profile decision
// are simulated here. Each inc file is taken verbatim from the current host.
void rendererOpened() {
#include "eligibility.inc"
}
void rendererReleased() {
#include "release.inc"
}
void modeChanged(SDL_EventType type=SDL_EVENT_DISPLAY_CURRENT_MODE_CHANGED) {
    switch (type) {
#include "mode.inc"
        default: abort();
    }
}
void afterPresent(bool swapped,bool pixels=true) {
#include "shown.inc"
}
void tryCursor(Uint64 now,bool &pending) {
#include "cursor.inc"
    pending=false;
}
bool deferred(Uint64 now) {
    bool pending=true;
    tryCursor(now,pending);
    return pending;
}
void expectIntervals(std::initializer_list<int> expected) {
    assert(intervals==std::vector<int>(expected));
    intervals.clear();
}
// A second copy of the function-local once-only environment check.
bool disabledClock(bool pixels=true,int ow=2304,int oh=1440) {
#include "visibility.inc"
#include "observe.inc"
    return pace;
}
void lan(bool pixels=true) {
    ++frame;
    assert(!observe(pixels) && !cadence.due && cadence.speed==-1);
    assert(!fastSync && !clockWarm && !metal.raster.queued && !metal.raster.active);
}
void checkNetwork() {
    rendererReleased();
    intervals.clear();
    modeReads=0;
    network=true;
    clockRate=-1; // mo_local_game_speed reports -1 throughout network games.
    profileAllows=false;
    rendererOpened();
    assert(!allowNetworkSync);
    update_network_activity(true);
    lan();
    profileAllows=true;
    auto *saved=metal.state;
    metal.state=nullptr;
    rendererOpened();
    assert(!allowNetworkSync);
    metal.state=saved;
    rendererOpened();
    assert(allowNetworkSync);
    setenv("MO_WINDOW_PACE","0",1);
    assert(!disabledClock() && !networkSync);
    setenv("MO_WINDOW_PACE","60",1);
    network=false; lan(); network=true;
    update_network_activity(false); lan(); update_network_activity(true);
    for (auto *skip : {&menu,&dialog,&movie,&fullscreen}) {
        *skip=true; lan(); *skip=false;
    }
    playing=false; lan(); playing=true;
    for (auto flag : {SDL_WINDOW_HIDDEN,SDL_WINDOW_MINIMIZED,SDL_WINDOW_OCCLUDED}) {
        visibility=flag; lan(); visibility=0;
    }
    assert(!networkSync && !modeReads);
    expectIntervals({});

    // Display removal, unsupported refresh rates and failed queries leave
    // the network presentation alone. A transient mode failure must retry.
    monitor=0; lan(); assert(!modeReads);
    for (float hz : {50.f, 59.8f, 60.2f, 75.f, 120.f, 144.f}) {
        ++monitor; mode.refresh_rate=hz; lan();
        assert(!networkSync && clockDisplay==monitor);
        unsigned reads=modeReads; lan(); assert(modeReads==reads);
    }
    ++monitor; mode.refresh_rate=59.94f; modeAvailable=false;
    lan(); assert(!clockDisplay && !networkSync);
    expectIntervals({});
    modeAvailable=true;
    intervalOK=false; lan();
    assert(!networkSync && !synchronizedNetworkView() && clockDisplay==monitor);
    intervalOK=true; lan();
    assert(networkSync && synchronizedNetworkView() && !picture_vsync);
    expectIntervals({1,1});
    unsigned cached=modeReads;
    lan(); lan(false);
    assert(networkSync && modeReads==cached);
    expectIntervals({});

    // Only a successfully displayed foreground permits cursor coalescing.
    const Uint64 shown=elapsedNS, limit=shown+mo_network::View::grace;
    networkView.begin(true); networkView.complete(); afterPresent(true);
    assert(!deferred(shown));
    networkView.begin(false); networkView.complete(); afterPresent(true);
    assert(deferred(shown) && deferred(limit-1) && !deferred(limit));
    for (auto *skip : {&menu,&dialog,&movie,&fullscreen}) {
        *skip=true; assert(!deferred(shown)); *skip=false;
    }
    networkView.begin(false); networkView.complete(); assert(!deferred(shown));
    afterPresent(true); afterPresent(false); assert(!deferred(shown));
    networkView.begin(false); networkView.complete(); afterPresent(true,false);
    assert(!deferred(shown));
    // A covered game is still live. Draining the swap chain here can hold
    // up both peers, even if the window was covered by a menu transition.
    for (auto flag : {SDL_WINDOW_HIDDEN,SDL_WINDOW_MINIMIZED,SDL_WINDOW_OCCLUDED}) {
        visibility=flag; menu=true; lan(); assert(networkSync);
        visibility=0; menu=false; lan(); assert(networkSync);
    }
    expectIntervals({});
    networkView.begin(false); networkView.complete(); afterPresent(true);
    assert(networkView.shownAt==shown);
    mode.refresh_rate=120.f;
    modeChanged(); assert(!clockDisplay);
    intervalOK=false; lan(); assert(networkSync);
    intervalOK=true; lan(); assert(!networkSync && !networkView.shownAt);
    expectIntervals({0,0});
    mode.refresh_rate=60.f;
    modeChanged(SDL_EVENT_DISPLAY_DESKTOP_MODE_CHANGED);
    lan(); assert(networkSync);
    monitor=0; lan(); assert(!networkSync && !clockDisplay);
    monitor=1; lan(); assert(networkSync);
    expectIntervals({1,0,1});
    for (auto *skip : {&menu,&dialog,&movie,&fullscreen}) {
        *skip=true; lan(); assert(!networkSync);
        *skip=false; lan(); assert(networkSync);
        expectIntervals({0,1});
    }

    // The existing hardware interval is shared by opening, fast local
    // and LAN. Handing ownership over must not drain and re-enable it.
    update_network_activity(false); network=false; clockRate=2; frame=0;
    assert(observe() && clockWarm && !networkSync && !fastSync);
    clockRate=0; ++frame;
    assert(observe() && fastSync && startingFrames==3 && !clockWarm && !networkSync);
    metal.raster.cancel();
    nextDrawable=elapsedNS+1234;
    network=true; clockRate=-1; update_network_activity(true); lan();
    assert(networkSync && !startingFrames && !nextDrawable);
    expectIntervals({});
    update_network_activity(false); network=false; clockRate=0; ++frame;
    assert(observe() && fastSync && !networkSync && startingFrames==3);
    metal.raster.cancel();
    clockRate=2; ++frame; assert(observe() && !fastSync);
    network=true; clockRate=-1; update_network_activity(true); lan();
    expectIntervals({0,1});

    // Explicit Off must supersede automatic sync even when the user's
    // picture setting already read Off. Explicit On keeps ordinary sync.
    assert(allowNetworkSync && networkSync && !picture_vsync);
    ra2_host_set_vsync(false);
    assert(!allowNetworkSync && networkSync && !picture_vsync);
    expectIntervals({});
    lan();
    assert(!networkSync && !synchronizedNetworkView());
    expectIntervals({0});
    lan(); assert(!networkSync); expectIntervals({});
    rendererOpened(); lan(); assert(networkSync);
    ra2_host_set_vsync(true);
    assert(!allowNetworkSync && picture_vsync && !networkSync && synchronizedNetworkView());
    lan(); rendererOpened(); assert(!allowNetworkSync);
    networkView.begin(false); networkView.complete(); afterPresent(true);
    assert(deferred(shown));
    ra2_host_set_vsync(false); lan();
    assert(!allowNetworkSync && !networkView.shownAt && !synchronizedNetworkView());
    expectIntervals({1,1,0});
    rendererOpened(); lan();
    networkView.begin(false); networkView.complete(); afterPresent(true);
    update_network_activity(false); assert(!networkView.shownAt);
    lan(); assert(!networkSync);
    update_network_activity(true); lan(); assert(networkSync);
    rendererReleased();
    assert(!fastSync && !clockWarm && !networkSync && !allowNetworkSync &&
           !clockDisplay && !nextDrawable && !cadence.due);
    expectIntervals({1,0,1});
    update_network_activity(false); network=false; clockRate=0;
    puts("PASS automatic LAN clock, display changes, failed enable/release, cursor, hidden and local handovers");
}
