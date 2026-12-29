// SPDX-License-Identifier: GPL-3.0-or-later
// Mac edition only. The shell has its own 800x600 mode. Select the play
// surface before WinMain reads the profile, as on the touch host.
#include <iterator>
extern "C" int ra2_enh_sidebar_rows_for(int height);
namespace mo_display {
struct Display {
    int points_w = 0, points_h = 0, lines = 0;
    std::string sidebar;
    bool modern = false, performance = false;
};
static Display current;

using Edits = std::map<std::string, std::string>;
static constexpr std::pair<const char *, const char *> original[] = {
    {"enh_hdvehicles", "off"}, {"enh_menufill", "off"}, {"enh_scaling", "sharp"},
    {"enh_mapzoom", "1"}, {"enh_uisize", "1"}
};

static bool original_values(const Edits &edits = {})
{
    for (const auto &[key, expected] : original) {
        auto it = edits.find(key);
        if ((it == edits.end() ? enhancement_get(key) : it->second) != expected) return false;
    }
    return true;
}

static void save_settings(const Edits &edits)
{
    unsigned visual_edits = 0;
    for (const auto &kv : original) visual_edits += edits.count(kv.first);
    if (!visual_edits) return enhancement_set(edits);
    const bool modern = current.modern && !current.performance;
    const bool marked = enhancement_get("enh_modern_choices") == "1";
    const bool full_reset = !modern && visual_edits == std::size(original) && original_values(edits);
    Edits updates = edits;
    if (full_reset || marked) {
        // A complete Original preset outside Modern restores eligibility
        // for Modern defaults, even after deliberate Off choices.
        if (full_reset && marked) updates["enh_modern_choices"] = "0";
        return enhancement_set(updates);
    }

    // Old Original profiles stored all five rows. Changing scaling or zoom
    // in any mode must not expose stale Off values next time Modern starts.
    if (original_values()) {
        // Performance overrides the vehicles only. Its menu fill is still
        // a real choice, even when Off matches the old saved value.
        const bool chose_detail = (modern && edits.count("enh_hdvehicles")) ||
                                  (current.modern && edits.count("enh_menufill"));
        if (!chose_detail && original_values(edits)) return enhancement_set(edits);
        updates.emplace("enh_hdvehicles", "2");
        updates.emplace("enh_menufill", "backdrop");
    }
    // A player may deliberately choose both Off values again. Remember
    // that decision even if it exactly matches the old preset.
    if (original_values(updates)) updates["enh_modern_choices"] = "1";
    enhancement_set(updates);
}

static std::string setting(const char *key)
{
    // Apply the launcher profile for this session without rewriting the
    // saved Enhancements. Classic always returns to the original pixels.
    if (!strcmp(key, "enh_uisize")) return current.sidebar;
    std::string value = enhancement_get(key);
    if (current.performance && !strcmp(key, "enh_hdvehicles")) return "off";
    if (!current.modern) {
        if (!strcmp(key, "enh_hdvehicles") || !strcmp(key, "enh_menufill")) return "off";
        if (!strcmp(key, "enh_scaling")) return "sharp";
        return value;
    }
    // Accepting the old Original preset stored every visual default. Let
    // Modern replace that set as a whole, while retaining custom combinations.
    const bool vehicles = !strcmp(key, "enh_hdvehicles");
    if ((vehicles || !strcmp(key, "enh_menufill")) &&
        (value.empty() || (enhancement_get("enh_modern_choices") != "1" && original_values())))
        return vehicles ? "2" : "backdrop";
    return value;
}

static Display choose(int width, int height, const char *mode, const char *sidebar, const char *graphics)
{
    Display d;
    d.modern = !graphics || strcmp(graphics, "classic");
    d.performance = graphics && !strcmp(graphics, "performance");
    if (mode && !strcmp(mode, "classic")) {
        d.lines = 600;
        d.sidebar = "1";
        return d;
    }
    if (width < 320 || height < 240) { width = 1440; height = 900; }
    d.points_w = width;
    d.points_h = height;
    // One game row per macOS point leaves the backing pixels for HD voxels.
    // Bound the CPU-rendered surface even on a 4K desktop in unscaled mode.
    d.lines = std::clamp(height, 720, 1440) & ~1;
    if (mode && !strcmp(mode, "compact")) d.lines = 720;
    if (mode && !strcmp(mode, "hd")) d.lines = 1080;
    if (mode && !strcmp(mode, "qhd")) d.lines = 1440;
    d.sidebar = d.lines >= 1260 ? "2" : d.lines >= 990 ? "1.5" : d.lines >= 810 ? "1.25" : "1";
    for (const char *scale : {"1", "1.25", "1.5", "2"})
        if (sidebar && !strcmp(sidebar, scale)) d.sidebar = sidebar;
    return d;
}

static int play_width(const Display &d, int rows)
{
    if (!d.points_h) return 800;
    // Account for the actual split sidebar, including the extra rows the
    // game sometimes reserves to fit the bottom buttons. The YR driver
    // supports even widths (including 1366) with no padding in a 16-bit row.
    const double aspect = std::clamp(double(d.points_w) / d.points_h, 4.0 / 3.0, 8.0 / 3.0);
    const double extra = rows > 0 && rows < d.lines ? 168.0 * (double(d.lines) / rows - 1.0) : 0;
    return std::max(800, 2 * int((d.lines * aspect - extra) / 2 + 0.5));
}

static void configure(const char *data, bool bundle, bool test)
{
    // Script coordinates in earlier regression runs refer to an 800x600
    // match. Display tests opt in explicitly, including --run-to.
    const char *mode = getenv("MO_DISPLAY_MODE");
    if ((!mode || !*mode) && (!bundle || test || getenv("RA2_NATIVE_INPUT_SCRIPT"))) return;
    const char *writes = ra2port::write_dir();
    if (!writes || !*writes) return;
    SDL_Rect display{};
    if (SDL_DisplayID id = SDL_GetPrimaryDisplay()) SDL_GetDisplayBounds(id, &display);
    if (const char *hint = getenv("RA2_NATIVE_USABLE_POINTS")) {
        int w, h;
        if (sscanf(hint, "%dx%d", &w, &h) == 2 && w > 0 && h > 0) {
            display.w = w;
            display.h = h;
        }
    }
    current = choose(display.w, display.h, mode, getenv("MO_SIDEBAR_SCALE"), getenv("MO_GRAPHICS"));
    ra2_enhancements_store(setting, test ? nullptr : save_settings);
    const int rows = ra2_enh_sidebar_rows_for(current.lines);
    const int width = play_width(current, rows);
    fprintf(stderr, "mo-display: %dx%d points, play %dx%d, sidebar %d rows, %s\n",
            display.w, display.h, width, current.lines, rows, current.performance ? "performance" : current.modern ? "modern" : "classic");
    app::set_ini_resolution(writes, data, width, current.lines);
    ra2port_set_play_mode(width, current.lines);
}
} // namespace mo_display

// The first window belongs to the shell. Give it the gameplay aspect before
// fit_window clamps to the usable display area, then respect manual resizing.
void mo_display_window(int &w, int &h)
{
    const auto &d = mo_display::current;
    if (d.points_h == 0 || getenv("RA2_NATIVE_WINDOW_SIZE") || getenv("RA2_NATIVE_WINDOW_ZOOM")) return;
    w = int(d.points_w * 0.91 + 0.5);
    h = int(d.points_h * 0.91 + 0.5);
}
