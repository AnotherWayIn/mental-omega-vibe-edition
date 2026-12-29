# SPDX-License-Identifier: GPL-3.0-or-later
"""Private test of a pass-local broad phase for terrain and building redraws.

Call instrument(generated, commands, PROJECT, OBJ) immediately after
generated_units() and before any optional trace instrumentation. The only
target is a temporary copy of tactical.cpp. There is no persistent render
state, pixel caching, clip merging or change to draw-order dependencies.
"""
from pathlib import Path


def transform(text):
    for kind in ('Terrain', 'Buildings'):
        draw='Draw_'+kind
        start=text.index('void Tactical::Render_'+kind+'(')
        begin=text.index('\n{\n', start)+3
        end=text.index('\n}', begin)
        body=text[begin:end]
        if body.count(draw+'(')!=5 or body.count(draw+'(true,')!=5:
            raise ValueError('unexpected region loop in '+kind)
        # Preserve the exact layer order, filter, render call, flag reset and
        # per-object clip copy of the currently generated source. Check for
        # unexpected changes in the small routines before transforming.
        dstart=text.index('void Tactical::'+draw+'(')
        dstart=text.index('\n{\n',dstart)+3
        dend=text.index('\n}',dstart)
        drawbody=text[dstart:dend]
        first='\tRect inter = Intersect(area, cliprect);\n'
        overlap='\t\t\tif (render.Is_Overlapping(inter)) {'
        close='\n\t\t\t}\n\t\t}\n\t}'
        if (not drawbody.startswith(first) or not drawbody.endswith(close) or
            drawbody.count(overlap)!=1 or drawbody.count('obj->Get_Render_Rect()')!=1):
            raise ValueError('unexpected object scan in '+kind)
        scan,paint=drawbody[len(first):-len(close)].split(overlap)
        if (paint.strip().splitlines()[0]!='Rect clip = cliprect;' or
            'obj->Render(clip, forced, false);' not in paint or
            'obj->IsToDisplay = false;' not in paint):
            raise ValueError('unexpected drawing code in '+kind)
        # Only use the broad phase when many dirty areas share one camera
        # and layer. The envelope is merely an accelerator. Any clip extending
        # beyond it uses the original scan, even if entirely offscreen.
        code='''
    struct VibeEntry { ObjectClass *object; Rect bounds; };
    VibeEntry entries[512];
    int used = -1;
    const int layerSize = DisplayClass::Layer[LAYER_GROUND].Count();
    const Rect envelope(TacticalRect.X - ISO_TILE_PIXEL_W, TacticalRect.Y - ISO_TILE_PIXEL_H,
        TacticalRect.Width + 2 * ISO_TILE_PIXEL_W, TacticalRect.Height + 2 * ISO_TILE_PIXEL_H);
    bool enabled = CellRedrawCount + DirtyAreas.Count() >= 8;
    auto paintRegion = [&](bool forced, Rect const &area, Rect const &cliprect) {
        if (layerSize != DisplayClass::Layer[LAYER_GROUND].Count()) enabled = false;
        const Rect inter = Intersect(area, cliprect);
        if (!enabled || !inter.Is_Valid() || inter.X < envelope.X || inter.Y < envelope.Y ||
            inter.X + inter.Width > envelope.X + envelope.Width ||
            inter.Y + inter.Height > envelope.Y + envelope.Height) {
            @DRAW@(forced, area, cliprect);
            return;
        }
        if (used < 0) {
            used = 0;
@SCAN@
                    if (render.Is_Overlapping(envelope)) {
                        if (used == 512) {
                            enabled = false;
                            @DRAW@(forced, area, cliprect);
                            return;
                        }
                        entries[used++] = {obj, render};
                    }
                }
            }
        }
        for (int j = 0; j < used; ++j) {
            if (entries[j].bounds.Is_Overlapping(inter)) {
                ObjectClass *obj = entries[j].object;@PAINT@
            }
        }
    };
'''.replace('@DRAW@',draw).replace('@SCAN@', '\n'.join('        '+line.expandtabs(4) for line in scan.splitlines())).replace('@PAINT@',paint.expandtabs(4))
        text=text[:begin]+code+body.replace(draw+'(', 'paintRegion(')+text[end:]
    return text


def instrument(generated, commands, project, obj):
    key='gen-yr/units/tactical.cpp'
    source=generated.get(key,project/'build/mac'/key)
    target=obj/'terrain_trial/tactical.cpp'
    from adjacent.repaint_pan import transform as align_camera
    text=align_camera(transform(source.read_text()))
    target.parent.mkdir(exist_ok=True,parents=True)
    if not target.is_file() or target.read_text()!=text:
        target.write_text(text)
    generated[key]=target


if __name__=='__main__':
    source=Path(__file__).resolve().parents[3]/'build/mac/gen-yr/units/tactical.cpp'
    text=transform(source.read_text())
    print('Read-only broad phase check',text.count('paintRegion(true,'),'call sites')
