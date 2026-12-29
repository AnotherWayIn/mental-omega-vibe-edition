// SPDX-License-Identifier: GPL-3.0-or-later
// Drive the actual Enhancements page against the Mac profile overlay in memory.
#include <algorithm>
#include <cassert>
#include <cstring>
#include <map>
#include <string>
#include "../../../platform/sdl/enhancements.cpp"

using Settings = std::map<std::string,std::string>;
static Settings saved;
static bool full=false, syncValue=false;
static int syncCalls=0, writes=0, saves=0;
bool ra2_host_touch() { return false; }
bool ra2_host_is_fullscreen() { return full; }
void ra2_host_set_fullscreen(bool on) { full=on; }
void ra2_host_set_vsync(bool on) { ++syncCalls; syncValue=on; }
void ra2_host_set_picture_scaling(int) {}
void ra2_host_set_menu_fill(int) {}
void ra2_host_set_touch_hold(int) {}
void ra2_host_set_touch_oneshot(bool) {}
static std::string enhancement_get(const char *key) {
    auto it=saved.find(key);
    return it==saved.end() ? "" : it->second;
}
static void enhancement_set(const Settings &updates) {
    ++saves;
    for (const auto &kv:updates) { ++writes; saved[kv.first]=kv.second; }
}
namespace ra2port { const char *write_dir() { return "mock"; } }
namespace app { void set_ini_resolution(const char *,const char *,int,int) {} }
struct SDL_Rect { int x,y,w,h; };
using SDL_DisplayID=unsigned;
static SDL_DisplayID SDL_GetPrimaryDisplay() { return 1; }
static void SDL_GetDisplayBounds(SDL_DisplayID,SDL_Rect *bounds) { *bounds={0,0,1440,900}; }
static void ra2port_set_play_mode(int,int) {}
#include "../../../platform/sdl/mo_display.inc"

static void launch(const char *graphics) {
    loaded=false;
    current.clear();
    pending.clear();
    setenv("MO_GRAPHICS",graphics,1);
    mo_display::configure("mock",true,false);
    ra2_enhancements_start();
    ra2_enh_begin();
    syncCalls=writes=saves=0;
}
static void selectOption(const char *key,const char *choice) {
    for (int i=0;i<ra2_enh_rows();++i) {
        auto &r=row_at(i);
        if (strcmp(key,r.key)) continue;
        for (int k=0;k<ra2_enh_value_count(i);++k)
            if (r.values[k]==choice) { ra2_enh_set_value(i,k);return; }
    }
    assert(false);
}
int main() {
    for (auto name : {"RA2_NATIVE_ENHANCEMENTS","RA2_NATIVE_USABLE_POINTS","MO_SIDEBAR_SCALE"})
        unsetenv(name);
    setenv("MO_DISPLAY_MODE","auto",1);
    for (auto preset : {"classic","performance","modern"}) {
        saved.clear();
        launch(preset);
        assert(current.at("uisize")=="1.25");
        selectOption("queuefive","on");
        ra2_enh_accept();
        assert((saved==Settings{{"enh_queuefive","on"}}));
        assert(writes==1 && !syncCalls);
        launch("modern");
        assert(current.at("hdvehicles")=="2" && current.at("menufill")=="backdrop");
        assert(ra2_enh_queue_five());
    }
    saved={{"enh_hdvehicles","3"},{"enh_scaling","smooth"},{"enh_menufill","fit"}};
    const auto custom=saved;
    launch("classic");
    assert(current.at("hdvehicles")=="off" && current.at("scaling")=="sharp");
    selectOption("controls","modern");
    ra2_enh_begin(); // Cancel discards edits.
    selectOption("fullscreen","on");
    ra2_enh_accept();
    assert(saved==custom && !writes && !syncCalls && full);
    launch("modern");
    assert(current.at("hdvehicles")=="3" && current.at("scaling")=="smooth" && current.at("menufill")=="fit");
    selectOption("vsync","off"); // Explicit Off must still supersede automatic LAN sync.
    ra2_enh_accept();
    assert(!syncValue && syncCalls==1 && writes==1 && saved.at("enh_vsync")=="off");
    launch("modern");
    ra2_enh_set_preset(1);
    selectOption("scaling","nearest");
    ra2_enh_accept();
    assert(syncValue && syncCalls==1 && saves==1 && writes==int(preset_values(true).size()));
    assert(saved.at("enh_scaling")=="nearest" && saved.at("enh_hdvehicles")=="2");
    launch("classic");
    ra2_enh_set_preset(0);
    ra2_enh_accept();
    for (auto &kv:preset_values(false)) assert(saved.at("enh_"+kv.first)==kv.second);
    const auto legacy=saved;
    for (auto profile:{"classic","performance","modern"}) {
        for (auto option:{"mapzoom","uisize","scaling"}) {
            saved=legacy;
            launch(profile);
            selectOption(option,!strcmp(option,"scaling") ? "smooth" : "1.25");
            ra2_enh_accept();
            assert(!syncCalls && saves==1);
            launch("modern");
            assert(current.at("hdvehicles")=="2" && current.at("menufill")=="backdrop");
        }
        saved=legacy;
        launch(profile);
        selectOption("mapzoom","1");
        ra2_enh_accept();
        assert(saved==legacy);
    }
    saved=legacy;
    launch("performance");
    assert(current.at("hdvehicles")=="off" && current.at("menufill")=="backdrop");
    selectOption("menufill","off");
    ra2_enh_accept();
    launch("performance");
    assert(current.at("hdvehicles")=="off" && current.at("menufill")=="off");
    launch("modern");
    assert(current.at("hdvehicles")=="2" && current.at("menufill")=="off");
    saved=legacy;
    launch("modern");
    assert(current.at("hdvehicles")=="2" && current.at("menufill")=="backdrop");
    selectOption("scaling","smooth");
    ra2_enh_accept();
    assert(writes==3 && saves==1);
    launch("modern");
    assert(current.at("scaling")=="smooth" && current.at("hdvehicles")=="2" && current.at("menufill")=="backdrop");
    saved=legacy;
    launch("modern");
    selectOption("queuefive","on");
    ra2_enh_accept();
    assert(writes==1 && saved.at("enh_hdvehicles")=="off" && saved.at("enh_menufill")=="off");
    for (bool scaling : {false,true}) {
        saved=legacy;
        launch("modern");
        selectOption("hdvehicles","off");
        if (scaling) selectOption("scaling","nearest");
        ra2_enh_accept();
        launch("modern");
        assert(current.at("hdvehicles")=="off" && current.at("menufill")=="backdrop");
        assert(current.at("scaling")==std::string(scaling ? "nearest" : "sharp"));
    }
    saved=legacy;
    launch("modern");
    selectOption("menufill","off");
    selectOption("hdvehicles","off");
    ra2_enh_accept();
    launch("modern");
    assert(current.at("hdvehicles")=="off" && current.at("menufill")=="off");
    const auto explicitOff=saved;
    for (auto profile:{"classic","performance"}) {
        saved=explicitOff;
        launch("modern");
        ra2_enh_set_preset(1);
        ra2_enh_accept();
        launch(profile);
        ra2_enh_set_preset(0);
        ra2_enh_accept();
        launch("modern");
        assert(current.at("hdvehicles")=="2" && current.at("menufill")=="backdrop");
    }
    saved=legacy;
    auto snapshot=saved;
    setenv("RA2_NATIVE_ENHANCEMENTS","vsync=on,hdvehicles=3",1);
    launch("modern");
    assert(current.at("hdvehicles")=="3" && syncValue);
    selectOption("scaling","smooth");
    ra2_enh_accept();
    assert(!writes && saved==snapshot);
    puts("PASS original profile migration, Modern and explicit Off persist, automatic LAN sync, one save per edit");
}
