# SPDX-License-Identifier: GPL-3.0-or-later
"""Scope a local radiation light fade to the tiles whose drawers changed."""

def replace_one(src, before, after):
    if src.count(before)!=1:
        raise ValueError('Unexpected radiation light source, expected one '+before)
    return src.replace(before,after)


def transform(name,src):
    if name=='ramfile.cpp':
        start=src.index('void RadSiteClass::DecreaseLight(void)')
        a=src.index('LightSource->ChangeLevels(',start)
        b=src.index(';',a)+1
        return src[:a]+'''// Identify only a stationary radiation site's periodic fade.
    // Initial activation, removal and global lighting still redraw in full.
    extern LightSourceClass *MO_FadingLight;
    auto *previous=MO_FadingLight;
    MO_FadingLight=LightSource;
    '''+src[a:b]+'''
    MO_FadingLight=previous;'''+src[b:]
    if name!='light.cpp':
        raise ValueError(name)
    src=replace_one(src,'#include "tracker.h"', '''#include "tracker.h"
#include "_rect.h"
#include "_tactica.h"
#include "tactical.h"

LightSourceClass *MO_FadingLight=nullptr;
extern bool MO_AcceleratedView();''')
    src=replace_one(src,'Cell center = Position.As_Cell();','''// Recalculate exactly the original set of cells. Only the cached
        // background invalidation below depends on the display mode.
        const bool local=!defer && MO_FadingLight==this && TacticalMap && MO_AcceleratedView();
        Rect area(0,0,0,0);
        Cell center = Position.As_Cell();''')
    src=replace_one(src,'Map[test_cell].Init_Drawer();','''Map[test_cell].Init_Drawer();
                            if (local) {
                                // Enclose both the flat tile and its elevated artwork.
                                // Include neighbouring props, roof overhangs and shadows.
                                Point2D flat, surface;
                                TacticalMap->Coord_To_Pixel(cell_coord, flat);
                                TacticalMap->Coord_To_Pixel(Map[test_cell].Center_Coord(), surface);
                                Rect box=Union(Rect(flat.X-180,flat.Y-300,360,450),
                                               Rect(surface.X-180,surface.Y-300,360,450));
                                area=area.Is_Valid() ? Union(area,box) : box;
                            }''')
    a=src.index('Map.Flag_To_Redraw(GS_REDRAW_TACTICAL);',src.index('void LightSourceClass::Recalculate_Affected_Cells'))
    return src[:a]+'''if (local && area.Is_Valid() && !Intersect(area,TacticalRect-TacticalRect.TopLeft).Is_Valid()) {
            // No cached tile can change. A camera pan repaints its newly
            // exposed strips with the updated cell drawers. Keep the full
            // redraw for visible lights and any pending larger invalidation.
            Map.Flag_To_Redraw(GS_REDRAW_DIRTY);
            Map.Increment_Redraw_Counter();
            if (getenv("MO_LIGHT_STATS"))
                fprintf(stderr,"mo-relight %d %d %d %d\\n",area.X,area.Y,area.Width,area.Height);
            return;
        }
        '''+src[a:]
