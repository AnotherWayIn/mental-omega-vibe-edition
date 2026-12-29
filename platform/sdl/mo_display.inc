// SPDX-License-Identifier: GPL-3.0-or-later
// Mac edition only. The shell has its own 800x600 mode. Select the play
// surface before WinMain reads the profile, as on the touch host.
extern "C" int ra2_enh_sidebar_rows_for(int height);
namespace mo_display {
struct Display {
    int points_w = 0, points_h = 0, lines = 0;
    std::string sidebar;
    bool modern = false, performance = false;
};
static Display current;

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
    const bool original = enhancement_get("enh_hdvehicles") == "off" &&
                          enhancement_get("enh_menufill") == "off" &&
                          enhancement_get("enh_scaling") == "sharp" &&
                          enhancement_get("enh_mapzoom") == "1" &&
                          enhancement_get("enh_uisize") == "1";
    if (value.empty() || original) {
        if (!strcmp(key, "enh_hdvehicles")) return "2";
        if (!strcmp(key, "enh_menufill")) return "backdrop";
    }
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
    ra2_enhancements_store(setting, test ? nullptr : enhancement_set);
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
