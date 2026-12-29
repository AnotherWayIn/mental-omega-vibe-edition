// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
// Pull the actual host eligibility and primary swap, with a fake clock.
// No deadline wait or drawable acquisition.
#include "mo_network_view.hpp"

static int clockRate=0;
static bool swapOk=true;
static SDL_DisplayMode mode{};
static SDL_DisplayID monitor=1;
static SDL_WindowFlags visibility=0;
static bool modeAvailable=true,intervalOK=true;
static std::vector<int> intervals;
static unsigned modeReads=0;
int mo_local_game_speed() { return clockRate; }
SDL_DisplayID SDL_GetDisplayForWindow(SDL_Window *) { return monitor; }
const SDL_DisplayMode *SDL_GetCurrentDisplayMode(SDL_DisplayID id) {
    assert(id==monitor && id);
    ++modeReads;
    return modeAvailable ? &mode : nullptr;
}
SDL_WindowFlags SDL_GetWindowFlags(SDL_Window *) { return visibility; }
SDL_PropertiesID SDL_GetWindowProperties(SDL_Window *) { return 1; }
bool SDL_SetRenderVSync(SDL_Renderer *r,int value) {
    assert(r==renderer && (value==0 || value==1));
    intervals.push_back(value);
    return intervalOK;
}
bool SDL_SetNumberProperty(SDL_PropertiesID,const char *,Sint64) { return true; }
bool SDL_ClearProperty(SDL_PropertiesID,const char *) { return true; }
bool SDL_RenderPresent(SDL_Renderer *) { assert(!bound && !target && !clipped); return swapOk; }
namespace mo_motion {
#include "cadence.inc"
}
namespace clockChecks {
static auto *window=&::window;
static mo_motion::Clock cadence;
static bool window_focused=true,game_active=true,picture_vsync=false,network=false;
static bool fullscreen=false,playing=true,profileAllows=true;
static std::string window_dump_to;
static const char *window_dump=nullptr;
static int frame=0;
bool is_fullscreen() { return fullscreen; }
bool ra2_enh_game_in_play() { return playing; }
bool ra2_native_network_game() { return network; }
int ra2port_last_frame() { return frame; }
void mo_network_activity(bool) {}
bool automaticNetworkSync() { return profileAllows; }
#include "activity.inc"
#include "presentation.inc"
#include "option.inc"
bool observe(bool pixels=true,int ow=2304,int oh=1440) {
#include "visibility.inc"
#include "observe.inc"
    return pace;
}
#include "network.hpp"
void check() {
    setenv("MO_WINDOW_PACE","60",1);
    unsetenv("RA2_NATIVE_WINDOW_DUMP");
    mode.refresh_rate=60.f;
    auto &raster=metal.raster;
    for (frame=1;frame<=14;++frame) {
        assert(observe() && raster.queued && raster.active==(frame==14));
        cadence.due=elapsedNS+16'666'667;
        elapsedNS+=19'500'000;
        assert(pacedWindowPresent(true) && !raster.queued);
        // One same-tick cursor repaint plus a no-pixel redraw. Neither
        // advances the primary clock or cancels an otherwise valid decision.
        assert(!observe() && !raster.queued && pacedWindowPresent(false));
        assert(!observe(false) && !raster.queued && pacedWindowPresent(false));
        assert(raster.active==(frame==14));
    }
    assert(observe() && raster.active);
    swapOk=false; assert(!pacedWindowPresent(true) && !raster.queued && !raster.active);
    swapOk=true;
    for (int i=0;i<8;++i) {
        ++frame;
        game_active=i!=0; window_focused=i!=1; network=i==2; menu=i==3;
        clockRate=i==4?2:0;
        window_dump_to=i==5?"test":"";
        picture_vsync=i==6;
        window_dump=i==7?"diagnostic":nullptr;
        bool timed=observe();
        assert(!raster.queued && !raster.active && pacedWindowPresent(timed));
    }
    window_dump=nullptr; picture_vsync=false; ++frame;
    assert(observe() && raster.queued && !raster.active);
    raster.cancel();
    puts("PASS host primary cadence, repeated draws and local-only eligibility");
    checkNetwork();
}
}
