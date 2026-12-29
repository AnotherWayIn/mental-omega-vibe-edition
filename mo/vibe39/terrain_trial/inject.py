# SPDX-License-Identifier: GPL-3.0-or-later
"""Refine the private --trace-cost timeline without changing any game state.

Inside build.py's private args.trace_cost block after inject_cost.instrument:
    from terrain_trial.inject import instrument as instrument_terrain
    instrument_terrain(generated, commands, PROJECT, OBJ)

Only the temporary tactical unit changes. Existing mo-thread output keeps its
original events so diagnostics/thread_costs.py still works on the same logs.
"""
from pathlib import Path


MARKER = r'''
#include <time.h>
#include <stdio.h>
#include <stdlib.h>
extern "C" int ra2port_last_frame(void);
static void Vibe_TerrainMark(const char *phase,int full=0,int areas=0,int cells=0,
                             int ground=0,int dx=0,int dy=0)
{
    static const bool active = getenv("MO_THREAD_COST") != nullptr;
    if (!active) return;
    int n = ra2port_last_frame();
    if (!(n%30==0 || (n>=116 && n<=126) || (n>=506 && n<=540) ||
          (n>=655 && n<=667) || (n>=802 && n<=814))) return;
    const auto cpu=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID);
    fprintf(stderr,"mo-terrain %d %s %llu %d %d %d %d %d %d\n",n,phase,
            (unsigned long long)cpu,full,areas,cells,ground,dx,dy);
}
'''


def swap(text,a,b):
    if text.count(a)!=1:
        raise ValueError((a,text.count(a)))
    return text.replace(a,b)


def transform(text):
    begin='void Tactical::Render(Surface * surface, bool fullredraw, int drawpass)\n{'
    text=swap(text,begin,MARKER+begin+'''
    Vibe_TerrainMark(drawpass==DRAW_PASS_PAN ? "pan" :
        drawpass==DRAW_PASS_FOREGROUND ? "foreground" : "background",
        int(fullredraw),DirtyAreas.Count(),CellRedrawCount,DisplayClass::Layer[LAYER_GROUND].Count(),
        LastTacPixelX-TacPixelX,LastTacPixelY-TacPixelY);''')
    for anchor,phase in (
        ('Register_Dirty_Buildings(Rect(TacticalRect.X - 64,','register'),
        ('void * mo_bits=TileSurface->Lock();','maskTiles'),
        ('Render_Shroud(xpanrect, ypanrect, bounds, fullredraw);','shroud'),
        ('Render_Tiles(xpanrect, ypanrect, fullredraw);','tiles'),
        ('Render_Fogged_Objects(xpanrect, ypanrect, fullredraw);','fogged'),
        ('Render_Overlays(xpanrect, ypanrect, fullredraw);','overlays'),
        ('Render_Terrain(xpanrect, ypanrect, fullredraw);','trees'),
        ('Render_Tile_Shadows(xpanrect, ypanrect, fullredraw);','shadows'),
        ('Render_Buildings(xpanrect, ypanrect, fullredraw);','buildings'),
        ('int index = DirtyAreas.Count() - 1;','cleanup'),
        ('LogicalSurface->Blit_From(TacticalRect, *TileSurface, TacticalRect);','blit'),
        ('Add_Buildings_To_Selectable(TacticalRect);','select'),
        ('void * mo_bits=surface->Lock();','maskFrame'),
    ):
        text=swap(text,anchor,'Vibe_TerrainMark("'+phase+'");\n                '+anchor)
    anchor='Wipe_Depth(fullredraw, xoffset, yoffset, bounds);'
    text=swap(text,anchor,'''Vibe_TerrainMark("depth",int(fullredraw),DirtyAreas.Count(),
                    CellRedrawCount,DisplayClass::Layer[LAYER_GROUND].Count(),xoffset,yoffset);
                '''+anchor)
    anchor='LogicalSurface->Blit_From(TacticalRect, *TileSurface, TacticalRect);'
    return swap(text,anchor,anchor+'\n                Vibe_TerrainMark("sidebar");')


def instrument(generated, commands, project, obj):
    key='gen-yr/units/tactical.cpp'
    source=generated.get(key,project/'build/mac'/key)
    target=obj/'timing/tactical.cpp'
    text=transform(source.read_text())
    target.parent.mkdir(exist_ok=True,parents=True)
    if not target.is_file() or target.read_text()!=text:
        target.write_text(text)
    generated[key]=target


if __name__=='__main__':
    source=Path(__file__).resolve().parents[3]/'build/mac/gen-yr/units/tactical.cpp'
    text=transform(source.read_text())
    print('Read-only marker check',text.count('Vibe_TerrainMark(')-1,'sites')
