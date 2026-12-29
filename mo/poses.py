# SPDX-License-Identifier: GPL-3.0-or-later
"""Scope presentation metadata to the main body of each visible sprite."""


def integrate(change):
    def wrap(unit, draw, before, reason):
        change('src/'+unit+'.cpp', draw, '''#if defined(__APPLE__)
        extern void MO_SpritePose(int, const char *, int, int, int, unsigned);
''' + before + '''
#endif
''' + draw + '''
#if defined(__APPLE__)
        MO_SpritePose(0, NULL, 0, 0, 0, 0);
#endif''', reason)

    # RemapColorRGB is the bright team colour already resolved by HouseClass.
    # Keep disguises and all special visibility/tint treatments in the engine.
    visible = '''        if (House && !tint && !IsDisguised() && !IsIronCurtained() &&
            !IsBeingWarpedOut() && !IsWarpingIn() && Visual_Character() == VISUAL_NORMAL'''
    team = '''
            RGBClass const &rgb = House->RemapColorRGB;
            unsigned team = (rgb.Get_Red() << 16) | (rgb.Get_Green() << 8) | rgb.Get_Blue();'''

    wrap('infantry', '''\t\t\tDraw_Object(shapefile, Shape_Number(), point + Point2D(0, -IonBlastYDrawOffset), cliprect, DIR_N, 256, _zadj, ZGRAD_90DEG, false, brightness, tint);''',
         visible + ') {' + team + '''
            // Match Shape_Number's target-facing exception. HumanShape indexes
            // counterclockwise from screen north, the HD atlas clockwise.
            int direction = PrimaryFacing.Current().As_Dir32();
            if (TarCom && !Class->JumpJetTurn && Is_JumpJet()) {
                direction = GetTargetDirection(TarCom).As_Dir32();
            }
            int facing = (8 - HumanShape[direction]) & 7;
            int action = Doing;
            if (Doing == DO_NOTHING) {
                action = Map[Get_Cell()].Land_Type() == LAND_WATER && !IsOnBridge ? 0x10 : DO_STAND_READY;
            }
            // Shape_Number takes its stage modulo this specific sequence's count.
            // Preserve both for the renderer, including single-frame holds.
            int count = action >= 0 && action < 42 ? Class->DoControls[action].Count : 1;
            if (count <= 0 || count > 32767) count = 1;
            int local = Animation.Fetch_Stage() % count;
            if (local < 0) local += count;
            extern char const *MO_Costume(char const *, char const *);
            char const *kit=MO_Costume((char const *)Class->IniName, Class->Graphic_Name());
            MO_SpritePose(2, kit, facing, action, (count << 16) | local, team);
            extern void MO_ShapeState(void const *,char const *,unsigned);
            MO_ShapeState(shapefile,Class->Graphic_Name(),team);
        }''', 'track the on-screen infantry direction and action without affecting parachutes or ground shadows.')

    wrap('building', '''\t\tTechno_Draw_Object(shapefile, shapenum, drawpoint, cliprect, DIR_N, 256,
\t\t                   zadjust - TacticalMap->Z_Lepton_To_Pixel(Height), ZGRAD_90DEG, true,
\t\t                   Map[cell].Brightness + Class->ExtraLight, tint, zshapefile, 0, zdrawpoint);''',
         visible + ''' && BState != BSTATE_CONSTRUCTION &&
            Mission != MISSION_CONSTRUCTION && Mission != MISSION_DECONSTRUCTION &&
            Mission != MISSION_UNLOAD) {''' + team + '''
            MO_SpritePose(1, (char const *)Class->IniName, 0, HealthRatio <= Rule->ConditionYellow, shapenum, team);
        }''', 'identify the static building body independently of its bib, doors and construction frames.')

    # AnimClass advances until stage >= Type->End. The renderer selects the
    # explosion IDs it supports, leaving all other effects on the usual path.
    for offset, gradient in ((3, 'ZGRAD_GROUND'), (2, 'ZGRAD_90DEG')):
        draw = f'''\t\t\t\tDraw_Shape(*LogicalSurface, *convert, shapefile, shapenum, point + Point2D(0, Type->YDrawOffset), cliprect, ShapeFlags_Type(flags | SHAPE_ZGRAD), 0, ZAdjust + Type->YDrawOffset - TacticalMap->Z_Lepton_To_Pixel(Height) - {offset}, {gradient}, brightness, tint, 0, 0, Point2D(0, 0));'''
        wrap('anim', draw, '''        if (!IsBuildingAnim && !UnderTemporal && !(flags & SHAPE_DARKEN) && Type->End > 0) {
            MO_SpritePose(3, (char const *)Type->IniName, 0, Type->End, Animation.Fetch_Stage(), 0);
        }''', 'report the visible effect frame and duration without its shadow or building overlays.')
