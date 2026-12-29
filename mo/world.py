# SPDX-License-Identifier: GPL-3.0-or-later
"""Expose only the visible sprite writes to the Mac presentation layer."""

def integrate(change):
    def hook(unit, old, new, reason):
        change('src/'+unit+'.cpp', old, new, reason)

    # Both surfaces are locked by Tactical::Render. Borrow that exact pointer
    # until Unlock and never change the game's color or depth buffers.
    for obj,bg,first,last in (
        ('TileSurface',True,'TileSurface->Lock();','Render_Buildings(xpanrect, ypanrect, fullredraw);'),
        ('surface',False,'surface->Lock();\n\t\tSurface * savedlogical = LogicalSurface;', 'Draw_Sparkles(TacticalRect, TacticalRect);')):
        statement=obj+'->Lock();'
        start='''#if defined(__APPLE__)
        extern void MO_WorldPass(void *,void *,int,int,int,int,int,int,int,int,bool,bool);
        void * mo_bits='''+statement+'''
        MO_WorldPass('''+obj+''',mo_bits,'''+obj+'''->Stride(),'''+obj+'''->Bytes_Per_Pixel(),
                     '''+obj+'''->Get_Width(),'''+obj+'''->Get_Height(),
                     TacticalRect.X+TacticalRect.Width,TacticalRect.Y+TacticalRect.Height,TacPixelX-TacticalRect.X, TacPixelY-TacticalRect.Y,
                     '''+('true' if bg else 'false')+''',fullredraw);
#else
        '''+statement+'''
#endif'''
        hook('tactical',first,first.replace(statement,start),
             'track the tactical '+('tile cache' if bg else 'foreground')+' and camera position during its existing surface lock.')
        hook('tactical',last,last+'''
#if defined(__APPLE__)
        extern void MO_WorldEnd();
        MO_WorldEnd();
#endif''','release the borrowed surface before the engine unlocks it.')

    old='\t\t\tDraw_It(point, cliprect);'
    hook('object',old,'''#if defined(__APPLE__)
            extern int MO_WorldKind(int,char const *,int);
            AnimClass const *mo_anim=RTTI==RTTI_ANIM ? (AnimClass const *)this : NULL;
            int mo_kind=RTTI==RTTI_BUILDING ? 1 : RTTI==RTTI_INFANTRY ? 2 :
                        mo_anim ? (mo_anim->IsBuildingAnim ? 144 : 3) :
                        (RTTI==RTTI_UNIT || RTTI==RTTI_AIRCRAFT) ? 4 : 0;
            int mo_previous=MO_WorldKind(mo_kind, mo_anim && mo_anim->Type ? (char const *)mo_anim->Type->IniName : (char const *)NULL,
                                         mo_anim ? mo_anim->Animation.Fetch_Stage() : 0);
#endif
'''+old+'''
#if defined(__APPLE__)
            MO_WorldKind(mo_previous,NULL,0);
#endif''','record which visible sprite is currently drawing, including animated building parts.')
    # BuildingClass overrides ObjectClass::Render. Its static base is drawn
    # in the tiled pass, separate from the animated parts above.
    old='\t\t\t\tDraw_It(point, rect);'
    hook('building',old,'''#if defined(__APPLE__)
                extern int MO_WorldKind(int,char const *,int);
                int mo_previous=MO_WorldKind(1,NULL,0);
#endif
'''+old+'''
#if defined(__APPLE__)
                MO_WorldKind(mo_previous,NULL,0);
#endif''','capture static building bases during full and partial terrain redraws.')
    old='if (shp->HasCompression(shapenum)) {'
    hook('draw',old,'''#if defined(__APPLE__)
    {
        extern bool MO_WorldBefore(void *,int,int,int,int,int,int,int,int,bool);
        extern void MO_ShapeFrame(void const *,int,int,int,int,int);
        if (!(flags & (SHAPE_DARKEN|SHAPE_PREDATOR|SHAPE_TRANSLUCENT75|SHAPE_ALPHA_BLEND)))
            MO_ShapeFrame(shapefile,shapenum,x,y,rect.Width,rect.Height);
        bool mo_track=MO_WorldBefore(&surface,bounds.X,bounds.Y,bounds.Width,bounds.Height,
                                     x,y,rect.Width,rect.Height,(flags & SHAPE_DARKEN)!=0);
#endif
    '''+old,'sample only the clipped sprite rectangle before either compressed or uncompressed blits.')
    old='done:\n\tif (z_shape != NULL) {'
    hook('draw',old,'''#if defined(__APPLE__)
        extern void MO_WorldAfter();
        if (mo_track) MO_WorldAfter();
    }
#endif
'''+old,'keep stamps for changed pixels only, after transparency, lighting and depth tests.')
