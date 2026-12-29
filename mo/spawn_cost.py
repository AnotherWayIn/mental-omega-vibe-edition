# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep repeated shroud lookups local during unit placement and movement."""
from pathlib import Path


def integrate(change):
    # Keep the original mask construction, access order and table. In particular,
    # an invalid cell read updates InvalidCell.CellID in MapClass::operator[].
    source = Path('vendor/ra2-decomp/src/tactical.cpp').read_text(encoding='latin1')
    first = source.index('CellClass const * cellptr = &Map[cell];', source.index('int Tactical::Cell_Shadow('))
    original = source[first:source.index('return(value);', first)]
    if original.count('Map[c]') != 16:
        raise ValueError('Review Cell_Shadow neighbour accesses before applying the fast path')
    lookup = '''// Placement and movement check every cell within sight. Match the
    // MapClass cell overload for valid slots without nine cross-unit calls.
    auto shadow_cell = [](Cell const &at) -> CellClass const & {
        const int slot = at.X + at.Y * MAP_CELL_H;
        if ((unsigned)slot < MAP_CELL_TOTAL) {
            CellClass const *found = Map.Array[slot];
            if (found != NULL) return *found;
        }
        return Map[at];
    };
    '''
    changed = original.replace('Map[cell]', 'shadow_cell(cell)').replace('Map[c]', 'shadow_cell(c)')
    change('src/tactical.cpp', original, lookup + changed,
           'inline valid cell lookups while retaining the original shroud and fog rules at map edges.')

    timer='\t\tif (FrameTimer) {\n\t\t\tWait_Blit();'
    change('src/mainloop.cpp', timer, """#if defined(__APPLE__)
        extern bool MO_FinishTactical();
        bool const scheduled=MO_FinishTactical();
#else
        bool const scheduled=false;
#endif
        if (FrameTimer && !scheduled) {
            Wait_Blit();""", 'use the local display clock when a completed tactical picture is queued for the next interval.')

    for line in ['Wipe_Depth(fullredraw, xoffset, yoffset, bounds);',
                 'Render_Shroud(xpanrect, ypanrect, bounds, fullredraw);',
                 'Render_Tiles(xpanrect, ypanrect, fullredraw);',
                 'Render_Overlays(xpanrect, ypanrect, fullredraw);',
                 'Render_Tile_Shadows(xpanrect, ypanrect, fullredraw);']:
        change('src/tactical.cpp',line,line+"""
#if defined(__APPLE__)
                extern void MO_CadencePoll();
                MO_CadencePoll();
#endif""",'service any completed picture between terrain passes without exposing unfinished surfaces.')
