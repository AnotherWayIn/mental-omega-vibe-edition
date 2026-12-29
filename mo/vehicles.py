# SPDX-License-Identifier: GPL-3.0-or-later
"""Track visible Mac vehicle bodies and reuse the unit shadow source lock."""


def integrate(change):
    def hook(unit, old, new, reason):
        change('src/'+unit+'.cpp', old, new, reason)

    # HD sampling replays the same view at several subpixel offsets.
    # Transform each sample from its unmodified model-space shadow origin.
    hook('voxlib', '\tvoxel.ShadowX = voxel.ShadowX + center.X;\n\tvoxel.ShadowY = voxel.ShadowY + center.Y;',
         '\tint const mo_left = int(voxel.ShadowX + center.X);\n\tint const mo_top = int(voxel.ShadowY + center.Y);',
         'transform the original shadow origin only once for every supersample.')
    hook('voxlib','Draw_Shadow(&arg, voxel.ShadowSurface, voxel.ShadowX, voxel.ShadowY);',
         'Draw_Shadow(&arg, voxel.ShadowSurface, mo_left, mo_top);',
         'use the same origin for a fresh render and a cached shadow replay.')

    # Draw_Shadow tests two neighbouring pixels of the assembled hull for
    # each occupied voxel column. Only the game's 256² 8-bit BSurface has
    # this known layout. Leave the separate no-surface branch untouched.
    start='\tif (surface) {\n\t\tfor (row = 0; row < state->YSize; row++) {'
    hook('voxlib',start,'''\tif (surface) {
#if defined(__APPLE__)
        extern Surface *EightBitSurface;
        bool mo_borrow=surface==EightBitSurface && surface->Bytes_Per_Pixel()==1 &&
            surface->Get_Width()==256 && surface->Get_Height()==256 && surface->Stride()==256;
        unsigned char const *mo_hull=mo_borrow ? (unsigned char const *)surface->Lock() : NULL;
#endif
\t\tfor (row = 0; row < state->YSize; row++) {''',
         'borrow the unit composite once per voxel shadow instead of once per tested pixel.')
    reads='''\t\t\t\t\tint pixel = surface->Get_Pixel(Point2D(pixel_x, pixel_y));
\t\t\t\t\tint next = surface->Get_Pixel(Point2D(pixel_x + 1, pixel_y));'''
    hook('voxlib',reads,'''                    int pixel, next;
#if defined(__APPLE__)
                    if (mo_borrow) {
                        pixel=next=0;
                        if (mo_hull && pixel_x<256 && pixel_y<256) {
                            unsigned char const *pair=mo_hull+pixel_y*256+pixel_x;
                            pixel=pair[0];
                            if (pixel_x<255) next=pair[1];
                        }
                    } else
#endif
                    {
                        pixel=surface->Get_Pixel(Point2D(pixel_x,pixel_y));
                        next=surface->Get_Pixel(Point2D(pixel_x+1,pixel_y));
                    }''',
         'clip shadow samples at the edge of the unit buffer and preserve the engine path for other surfaces.')
    # BSurface::Lock increments XSurface::LockCount before returning the
    # backing pointer, so balance every attempt, including a null pointer.
    end='\t\t\tstate->StartIndex = state->StrideY + row_index;\n\t\t}\n\t} else {'
    hook('voxlib',end,'''\t\t\tstate->StartIndex = state->StrideY + row_index;
\t\t}
#if defined(__APPLE__)
        if (mo_borrow) surface->Unlock();
#endif
\t} else {''','release the borrowed composite after the entire shadow traversal.')

    # An outer ObjectClass draw may include shadows, cargo, selection pips,
    # targeting lines and animations. Scope the material to the body instead.
    # Draw calls below are never skipped, including special visibility effects.
    visible = '''!tint && !IsDisguised() && !IsIronCurtained() &&
            !IsBeingWarpedOut() && !IsWarpingIn() && Visual_Character()==VISUAL_NORMAL'''

    def before(condition, kind, name, target, area):
        layer = ("        extern void MO_VXLPart(int,int,int,int);\n"
                 "        if ((RTTI==RTTI_UNIT || RTTI==RTTI_AIRCRAFT) && !(flags & SHAPE_DARKEN)) MO_VXLPart("+area+");\n"
                 if target=="LogicalSurface" else
                 "        extern void MO_ComposeFrame(int,int);\n"
                 "        MO_ComposeFrame(UnitCompositeDirtyRect.X,UnitCompositeDirtyRect.Y);\n")
        return '''#if defined(__APPLE__)
''' + layer + '''        extern int MO_WorldKind(int,char const *,int);
        extern bool MO_WorldBefore(void *,int,int,int,int,int,int,int,int,bool);
        int mo_vehicle_prior=-1;
        bool mo_vehicle_track=false;
        if (''' + condition + ''' &&
            !(flags & (SHAPE_DARKEN|SHAPE_PREDATOR|SHAPE_TRANSLUCENT75|SHAPE_ALPHA_BLEND)) &&
            ''' + visible + ''') {
            mo_vehicle_prior=MO_WorldKind(''' + kind + ''',(char const *)''' + name + ''',0);
            mo_vehicle_track=MO_WorldBefore(''' + target + ''',cliprect.X,cliprect.Y,
                cliprect.Width,cliprect.Height,''' + area + ''',false);
        }
#endif
'''

    after = '''
#if defined(__APPLE__)
        extern void MO_WorldAfter();
        if (mo_vehicle_track) MO_WorldAfter();
        if (mo_vehicle_prior>=0) MO_WorldKind(mo_vehicle_prior,NULL,0);
#endif'''

    # Both voxel units and turret-equipped SHP units assemble the hull, turret,
    # barrel and special parts on EightBitSurface. The original dirty rectangle
    # covers both depth passes even when the bridge/factory case splits it.
    start='\tif (fudge && UnitCompositeDirtyRect.Height > 16) {'
    hook('unit',start,
         before('surface && surface!=EightBitSurface','Class->IsVoxel ? 112 : 120',
                'Class->IniName','surface','rect.X,rect.Y,rect.Width,rect.Height')+start,
         'sample the final assembled vehicle once before any split depth blits.')
    end='''\t\tBit_Blit(*surface, cliprect, rect, *LogicalSurface, LogicalSurface->Get_Rect(), UnitCompositeDirtyRect, *blitter, Get_Z_Adjust(), Get_Z_Gradient(), brightness, tint, predoffset);
\t}'''
    hook('unit',end,end+after,
         'stamp only the changed RGB565 pixels after all assembled vehicle blits.')

    # Non-turret SHPs skip the intermediate surface. Draw_Shape already
    # supplies the exact frame rectangle via world.py, including the bridge
    # variant which returns immediately after drawing.
    for depth in ('-16, ZGRAD_GROUND','0, Get_Z_Gradient()'):
        draw=('Draw_Object(shapefile, shapenum, xdrawpoint, xcliprect, DIR_N, 256, '+depth+
              ', false, brightness, 0, NULL, 0, Point2D(0, 0), SHAPE_NORMAL);')
        hook('unit',draw,'''#if defined(__APPLE__)
        extern int MO_WorldKind(int,char const *,int);
        int mo_shp_prior=-1;
        if (''' + visible + ''')
            mo_shp_prior=MO_WorldKind(120,(char const *)Class->IniName,shapenum);
#endif
        ''' + draw + '''
#if defined(__APPLE__)
        if (mo_shp_prior>=0) MO_WorldKind(mo_shp_prior,NULL,0);
#endif''', 'mark direct vehicle SHP frames without a second readback or an extra shadow pass.')

    # Aircraft draw directly to the tactical surface. A warm voxel-cache
    # entry uses RLE_Blit instead of Blit_Block. The cache also holds shadows,
    # so check the final flags on *both* paths. Reject unit staging draws.
    for draw, area in (
        ('''\tBlit_Block(*LogicalSurface, *converter, *VoxelDrawSystem::Get_Surface(), region.Bounds, region.Point + point, cliprect, NULL, converter->Blitter_From_Flags(flags), Get_Z_Adjust(), Get_Z_Gradient(), brightness, tint, predoffset);''',
         'region.Point.X+point.X,region.Point.Y+point.Y,region.Bounds.Width,region.Bounds.Height'),
        ('''\t\tRLE_Blit(*LogicalSurface, cliprect, Rect(entry.X + point.X, entry.Y + point.Y, entry.Width, entry.Height), bsurface, bsurface.Get_Rect(), bsurface.Get_Rect(), *blitter, Get_Z_Adjust(), Get_Z_Gradient(), brightness, predoffset, NULL, Point2D(0, 0), tint);''',
         'entry.X+point.X,entry.Y+point.Y,entry.Width,entry.Height')):
        hook('techno',draw,
             before('LogicalSurface!=EightBitSurface && (RTTI==RTTI_AIRCRAFT || RTTI==RTTI_UNIT)',
                    'RTTI==RTTI_AIRCRAFT ? 128 : 112','Techno_Type_Class()->IniName',
                    'LogicalSurface',area)+draw+after,
             'track the clipped colour blit for cached and freshly rendered airborne and direct voxel bodies.')
