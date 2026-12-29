# SPDX-License-Identifier: GPL-3.0-or-later
"""Report the exact visible SHP frame, scoped to the engine's color draw."""

from pathlib import Path


_SOURCE = Path(__file__).resolve().parents[1] / 'vendor/ra2-decomp/src'

# Building ID, animation ID and physical sheet. Only these direct body images
# share an animation sheet without a custom replacement in mo_structure_list.
# In particular, leave the six custom gates and Foehn yard alone.
_BUILDING_IMAGES = (
    ('GAAIRC_D', 'GAAIRF_D', 'GGAIRF_D'),
    ('NANRCTUP', 'NANRCT_D', 'NGNRCT_D'),
    ('YAGVLT',   'YAGVLT',   'YGGVLT'),
    ('YACVLT',   'YACVLT',   'YGCVLT'),
    ('YAPVLT',   'YAPVLT',   'YGPVLT'),
    ('GAPOWRUP', 'GAPOWR_B', 'GGPOWR_B'),
    ('FACYBR_B', 'FACYBR_B', 'FGUPGR'),
    ('FACLDP_B', 'FACLDP_B', 'FGUPGR'),
    ('FANANO_B', 'FANANO_B', 'FGUPGR'),
    ('FABARR_D', 'FABARR_D', 'FGBARR_D'),
    ('FABARR_B', 'FABARR_B', 'FGBARR_B'),
    ('GAGATE_A', 'GAGATE_A', 'GGGATE_AX'),
)

# Keep the engine types in anim.cpp. Never resolve a lazy shape here: Draw_Shape
# owns that operation, including all the usual missing-data and clipping checks.
_HELPER = '''#if defined(__APPLE__)
void MO_ObserveEffect(void const *shape, char const *id, char const *file, int frame, unsigned flags)
{
    extern void MO_AnimFrame(void const *, char const *, char const *, int, unsigned, unsigned);
    if (!shape) {
        MO_AnimFrame(nullptr, nullptr, nullptr, 0, 0, 0);
        return;
    }
    auto shp = static_cast<SHPStruct const *>(shape);
    if (shp->Flags == -1) {
        auto filename = static_cast<SHPReference const *>(shp)->Filename;
        if (filename && *filename) file = filename;
    }
    if (!file || !*file) file = id;
    // Manifest suffixes are TSUNDL. The engine declares Desert before New Urban.
    unsigned theater = 6;
    if (Scen) {
        switch (Scen->Theater) {
            case THEATER_TEMPERATE: theater = 0; break;
            case THEATER_SNOW:      theater = 1; break;
            case THEATER_URBAN:     theater = 2; break;
            case THEATER_NEW_URBAN: theater = 3; break;
            case THEATER_DESERT:    theater = 4; break;
            case THEATER_LUNAR:     theater = 5; break;
            default: break;
        }
    }
    MO_AnimFrame(shape, id, file, frame, flags, theater);
}
#endif
'''


def _building_draw(change):
    # Techno_Draw_Object handles every kind of movable object as well. Restrict
    # this hook to VISUAL_NORMAL and the exact already-loaded building body.
    # A name match alone would paint its bib, doors, construction and shadows.
    code = (_SOURCE / 'techno.cpp').read_text(encoding='latin1')
    context = '''\t\tif (Map[Center_Coord().As_Cell()].Is_Shrouded()) {
\t\t\ttint = 0;
\t\t}

\t\tswitch (visual) {
\t\t\tcase VISUAL_NORMAL:
'''
    index = code.index(context) + len(context)
    draw = code[index:code.index('\n', index)]
    if '*converter, shapefile, shapenum, drawpoint, rect, ShapeFlags_Type(flags|SHAPE_CENTER|SHAPE_WIN_REL)' not in draw:
        raise RuntimeError('Techno_Draw_Object color draw changed')
    entries = '\n'.join(f'                        {{"{building}", "{anim}", "{sheet}.SHP"}},'
                        for building, anim, sheet in _BUILDING_IMAGES)
    declaration = '''#if defined(__APPLE__)
        extern void MO_ObserveEffect(void const *, char const *, char const *, int, unsigned);
        bool mo_bodyVisible = false;
#endif
'''
    check = '''#if defined(__APPLE__)
        else if (RTTI == RTTI_BUILDING && visual == VISUAL_NORMAL) {
            auto const *object = static_cast<BuildingClass const *>(this);
            auto const *type = object->Class;
            if (type && type->ImageData == shapefile && !object->IsFogged &&
                (type->PowersUpBuilding[0] || !stricmp("GAGATE_A", (char const *)type->IniName))) {
                static constexpr struct { char const *body, *anim, *file; } shared[] = {
''' + entries + '''
                };
                for (auto const &item : shared) {
                    if (stricmp(item.body, (char const *)type->IniName) ||
                        stricmp(item.file, type->TheaterImageFile)) continue;
                    if (IsDisguised() || IsBeingWarpedOut() || IsWarpingIn()) break;
                    MO_ObserveEffect(shapefile, item.anim, item.file, shapenum, flags|SHAPE_CENTER|SHAPE_WIN_REL);
                    mo_bodyVisible = true;
                    break;
                }
            }
        }
#endif
'''
    # Reuse the existing shroud check. The observer closes before shadows.
    guarded = context.replace('\n\t\tswitch (visual)', check + '\n\t\tswitch (visual)')
    reset = '''
#if defined(__APPLE__)
        if (mo_bodyVisible) MO_ObserveEffect(nullptr, nullptr, nullptr, 0, 0);
#endif'''
    change('src/techno.cpp', context + draw, declaration + guarded + draw + reset,
           'expose only uncovered building upgrade and gate sheets when rendered directly as a body.')


def integrate(change):
    def before(anchor, code, reason):
        change('src/anim.cpp', anchor, '#if defined(__APPLE__)\n' + code + '\n#endif\n' + anchor, reason)

    signature = 'void AnimClass::Draw_It(Point2D const & point, Rect const & cliprect) const'
    change('src/anim.cpp', signature, _HELPER + signature,
           'resolve the selected SHP reference name and theater variant without loading it again.')
    before('\t\t\tWORD tint = 0;', '''
            bool mo_effectVisible = !UnderTemporal && !IsFogged &&
                !(flags & (SHAPE_DARKEN | SHAPE_PREDATOR | SHAPE_ALPHA_BLEND |
                           SHAPE_ALPHA_WRITE | SHAPE_ALPHA_WRITE_MULT)) &&
                (!OwnerObject || !OwnerObject->IsDisguised());''',
           'keep cloaking, temporal distortion and non-color passes in the original renderer.')
    before('\t\t\t\t\tif (building->Airstrike != NULL) {', '''
                    if (building->IsDisguised()) mo_effectVisible = false;''',
           'reuse the building already resolved for tinting to exclude disguised structures.')
    shroud = '\t\t\tif (Map[Cell(Center_Coord())].Is_Shrouded()) {'
    change('src/anim.cpp', shroud, shroud + '''
#if defined(__APPLE__)
                mo_effectVisible = false;
#endif''', 'preserve the original shrouded effect and suppress any owner information.')

    def wrap(unit, match, args, reason, *, visible='', count=1):
        # Use the complete upstream line as an exact anchor. Both existing
        # MO_SpritePose scopes remain outside these shorter per-frame scopes.
        lines = (_SOURCE / (unit + '.cpp')).read_text(encoding='latin1').splitlines()
        draws = [line for line in lines if line.lstrip().startswith('Draw_Shape(')
                 and match in line and 'SHAPE_DARKEN' not in line]
        if len(draws) != count or len(set(draws)) != count:
            raise RuntimeError(f'{unit}: expected {count} distinct SHP color draws for {match!r}')
        start = '''#if defined(__APPLE__)
        extern void MO_ObserveEffect(void const *, char const *, char const *, int, unsigned);
'''
        if visible and visible != 'mo_effectVisible':
            start += f'        bool const mo_effectVisible = {visible};\n'
        guard = 'if (mo_effectVisible) ' if visible else ''
        start += f'        {guard}MO_ObserveEffect({args});\n#endif\n'
        stop = f'#if defined(__APPLE__)\n        {guard}MO_ObserveEffect(nullptr, nullptr, nullptr, 0, 0);\n#endif'
        for draw in draws:
            change('src/' + unit + '.cpp', draw, start + draw + '\n' + stop, reason)

    wrap('anim', 'ShapeFlags_Type(flags | SHAPE_ZGRAD)',
         '''shapefile, (char const *)Type->IniName, Type->Graphic_Name(),
                        shapenum, flags | SHAPE_ZGRAD''',
         'capture the final raw animation index and compositing flags on every tiled, flat or upright draw.',
         visible='mo_effectVisible', count=3)
    wrap('fog', '*animconvert, shape, shapenum,',
         '''shape, (char const *)anim->IniName, anim->Graphic_Name(),
                        shapenum, SHAPE_CENTER|SHAPE_WIN_REL|SHAPE_ALPHA|SHAPE_ZGRAD''',
         'use only the stored building animation in a fog snapshot.', count=2)
    wrap('unit', '*AnimDrawer, harvesting_shape,',
         'harvesting_shape, "OREGATH", "OREGATH.SHP", row * 15 + (Frame + TotalFramesWalked) % 15, 0x2a00',
         'keep the separate harvesting effect synchronized with the selected facing strip.', visible='!IsDisguised()')
    wrap('particle', '*AnimDrawer, shape, shapenum,',
         '''shape, nullptr, Class->Graphic_Name(), shapenum,
                        flags|SHAPE_CENTER|SHAPE_WIN_REL|SHAPE_ALPHA''',
         'match particle images shared with animation sheets and retain their current translucency.')
    wrap('bullet', '*drawer, shapeptr, shapenum,',
         '''shapeptr, nullptr, Class->Graphic_Name(), shapenum,
                        SHAPE_CENTER|SHAPE_WIN_REL|SHAPE_ALPHA|SHAPE_ZGRAD''',
         'match visible projectile sheets with shared animation images, excluding voxel and shadow passes.',
         visible='!Payback || !Payback->IsDisguised()')
    wrap('techno', 'ObjectTypeClass::TalkBubbleShapes, TalkBubbleType - 1,',
         '''ObjectTypeClass::TalkBubbleShapes, nullptr, "TALKBUBL.SHP",
                        TalkBubbleType - 1, SHAPE_CENTER|SHAPE_WIN_REL''',
         'capture direct talk bubble shapes at the exact frame selected by the notification.', visible='!IsDisguised()')
    _building_draw(change)
