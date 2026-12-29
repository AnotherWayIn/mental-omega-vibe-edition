// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
// Dialog-space geometry shared by the Mac menu and USER32 input dispatch.
// Keep these controls between the game's Customize Battle and Back buttons.
namespace mo_era {
constexpr int x=645, y=340, w=154, h=174;
constexpr int track=x+9, step=15, first=2, last=10;
constexpr int previous= -1, next= -2;
constexpr int years[]={1914,1939,1945,1960,1980,2000,2050,2100};
constexpr int year(int level) {
    return level>=first && level<last ? years[level-first] : 0;
}
inline int target(int px,int py) {
    if (px<x || px>=x+w || py<y || py>=y+h) return 0;
    if (py>=y+26 && py<y+71) {
        if (px<x+38) return previous;
        if (px>=x+w-38) return next;
    }
    if (py>=y+71 && py<y+99 && px>=track && px<track+step*(last-first+1))
        return first+(px-track)/step;
    return 0;
}
inline int change(int current,int target) {
    if (current<first || current>last) return current;
    if (target==previous) return current>first ? current-1 : current;
    if (target==next) return current<last ? current+1 : current;
    return target>=first && target<=last ? target : current;
}
}
