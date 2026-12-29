// SPDX-License-Identifier: GPL-3.0-or-later
// Isolated USER32 checks. No SDL, game process, user profile or map data.
// c++ -std=c++17 -Iport/include -Wl,-dead_strip mo/vibe39/search_unit.cpp -o /tmp/search-test
#include "../../port/src/user32.cpp"
#include <cassert>

namespace ra2port {
HandleObject *handle_get(HANDLE h, int) { return static_cast<Window *>(h); }
}
static int currentLevel, missionMode;
extern "C" int mo_mission_info(int *) { return missionMode; }
extern "C" int mo_tech_era() { return currentLevel; }
extern "C" void mo_choose_era(int level) {
    assert(currentLevel>0 && !missionMode && level>=2 && level<=10);
    currentLevel=level;
}

int main()
{
    Window mainWindow, dialog, maps, modes, use, edit, overlay;
    main_hwnd = &mainWindow;
    dialog.parent = main_hwnd;
    dialog.is_dialog = dialog.visible = true;
    dialog.children = {&maps, &modes, &use, &edit};
    dialog_windows = {&dialog};
    for (auto &item : dialog.children) {
        Window *w = win(item);
        w->parent = &dialog;
        w->visible = true;
    }
    maps.id = 1363;
    modes.id = 1771;
    use.id = 1733;
    edit.cls = "NewEdit";
    maps.cls = modes.cls = "ListBox";
    maps.proc = modes.proc = listbox_proc;
    maps.rect = {0, 0, 100, 32}; // two rows on screen
    maps.items = {{"", 101, u"(4) Red Shore"}, {"", 102, u"(2) Dunes"},
                  {"", 103, u"(2) Fjord"}, {"", 104, u"(4) Red Shore"}};
    maps.cursel = 1;
    focus_hwnd = &dialog;
    auto send = [&](UINT message, WPARAM key) {
        MSG event{};
        event.message = message;
        event.wParam = key;
        return chooser_search(&dialog, event);
    };
    auto type = [&](WPARAM key) { return send(0x0102, key); };
    auto press = [&](WPARAM key) { return send(0x0100, key); };
    auto check = [&](int row, int rank, int count) {
        uint16_t text[65]{};
        int hits = 0;
        assert(maps.cursel == row);
        assert(mo_map_query(text, 65, row, &hits) == rank && hits == count);
        assert(maps.items[row].data == 101 + row);
    };
    setenv("MO_GRAPHICS", "classic", 1);
    assert(!type('x'));
    setenv("MO_GRAPHICS", "modern", 1);
    focus_hwnd = &edit;
    assert(!type('x')); // edit fields retain their own text
    focus_hwnd = &dialog;
    use.id = 42;
    assert(!type('x')); // unrelated menu reusing the list IDs
    use.id = 1733;
    overlay.visible = true;
    dialog_windows.push_back(&overlay);
    assert(!type('x')); // modal on top
    dialog_windows.pop_back();
    assert(!type(9) && !press(9) && !type(13) && !press(13));
    assert(!type(27) && !press(27));
    assert(type('S') && type('h') && type('O'));
    assert(focus_hwnd == &maps && maps.top == 0);
    check(0, 1, 2);
    assert(press(0x26) && maps.top == 2);
    check(3, 2, 2);
    assert(type('r') && type('e')); // narrowing retains the exact duplicate
    check(3, 2, 2);
    assert(type('x'));
    check(3, 0, 0);
    assert(press(8) && type(8));
    check(3, 2, 2);
    assert(press(0x28) && maps.top == 0);
    check(0, 1, 2);
    assert(press(27) && type(27));
    check(0, -1, 0);
    assert(!press(0x28));
    setenv("MO_GRAPHICS", "performance", 1);
    assert(type('f') && type('j'));
    check(2, 1, 1);
    assert(!press(0x24));
    check(2, -1, 0);
    assert(type('d') && type('u'));
    check(1, 1, 1);
    // Dispatch through the host's actual keyboard and mouse routing, too.
    auto dispatch = [&](UINT message, WPARAM key) {
        MSG event{main_hwnd, message, key, 0, 0, {}};
        return DispatchMessageA(&event);
    };
    capture_hwnd = &maps;
    dispatch(0x0201, 0);
    capture_hwnd = nullptr;
    check(1, -1, 0); // first visible row after scrolling
    dispatch(0x0102, 's');
    dispatch(0x0100, 0x28);
    check(3, 3, 3); // Dunes also contains 's'
    dispatch(0x0100, 0x1B);
    dispatch(0x0102, 0x1B);
    check(3, -1, 0);
    dispatch(0x0100, 0x24); // ordinary Home
    check(0, -1, 0);
    edit.proc = [](HWND, UINT m, WPARAM k, LPARAM) -> LRESULT {
        return m == 0x0102 ? k : 0;
    };
    set_focus(&edit);
    assert(dispatch(0x0102, 'j') == 'j');
    check(0, -1, 0);
    set_focus(&modes);
    dispatch(0x0102, 'f');
    check(2, 1, 1);
    SendMessageA(&maps, 0x0184, 0, 0);
    assert(maps.mapQuery.empty() && maps.mapMatches.empty() && maps.items.empty());
    puts("PASS duplicate rows, selection, history, controls, focus isolation and skin gating");

    // Give the same dialog a nonzero origin and the setup controls used by
    // the real lobby. Keep the existing children out of the selector area.
    dialog.rect={86,31,886,631};
    maps.id=1942;
    modes.id=1697;
    use.id=1690;
    auto mouse=[&](UINT message,int x,int y) {
        MSG event{main_hwnd,message,0,(x+86)|((y+31)<<16),0,{}};
        DispatchMessageA(&event);
    };
    auto click=[&](int x,int y) {
        mouse(0x201,x,y);
        mouse(0x202,x,y);
    };
    currentLevel=10;
    click(661,424);
    assert(currentLevel==2 && mission_locked(&use));
    click(780,389);
    assert(currentLevel==3);
    mouse(0x201,661,424);
    mouse(0x202,766,424);
    assert(currentLevel==9 && !mission_locked(&use));
    mouse(0x201,663,389);
    mouse(0x202,780,389);
    assert(currentLevel==9);
    mouse(0x201,663,389);
    dispatch(0x1c,0);
    dispatch(0x1c,1);
    mouse(0x202,663,389);
    assert(currentLevel==9);
    missionMode=1;
    click(661,424);
    assert(currentLevel==9);
    missionMode=0;
    currentLevel=-4;
    click(780,389);
    assert(currentLevel==-4 && mission_locked(&use));
    puts("PASS setup offset, rail drag, cancellation on focus loss, mission and guest locks");
}
