# SPDX-License-Identifier: GPL-3.0-or-later
"""Expose only visible tree, wall and barricade body draws to the Mac atlas."""


# Only the renderer uses this mapping. No cell, object or shape is changed.
# The two groups of sixteen use the same indices in both tactical passes.
_trees = '''
static int MO_TreeCell(char const *name, TheaterType theater)
{
    if (strnicmp(name,"TREE",4)) return -1;
    bool snow=theater==THEATER_SNOW;
    bool desert=theater==THEATER_DESERT;
    if (!stricmp(name,"TREEJP02")) return 22;
    if (!stricmp(name,"TREEJP04")) return 23;
    if (!stricmp(name,"TREEN21") || !stricmp(name,"TREEN23")) return 26;
    if (!stricmp(name,"TREEN22")) return 27;
    if (!stricmp(name,"TREEB01") || !stricmp(name,"TREEB02")) return 21;
    if (!strnicmp(name,"TREEH0",6) && name[6]>='1' && name[6]<='6' && !name[7]) return 20;
    if (name[4]<'0' || name[4]>'9' || name[5]<'0' || name[5]>'9' || name[6]) return -1;
    int n=(name[4]-'0')*10+name[5]-'0';
    if (n<1 || n>53) return -1;
    if ((n>=16 && n<=19) || n>=52) return snow ? 19 : desert ? 17 : 18;
    if (n>=34 && n<=36) return snow ? 14 : 15;
    // Snow uses its own SHPs. In particular TREE20..28 in SROAD are firs,
    // although the generic rules call several of those trees palms or cacti.
    if (snow) {
        if (n==21 || n==24) return 28;
        if (n>=20 && n<=33) return n&3;
        return n%3==0 ? 14 : n%3==1 ? 29 : 24;
    }
    if (n==1 || n==9) return 7;  // Narrow upright urban varieties.
    if (n<=15) return 8+((n-1)&3);
    if (n<=24 || (n>=31 && n<=33)) return 12+(n&1);
    if (n<=27) return 4+((n-25)&3);
    if (n<=30) return 16;
    if (n<=42) return 24;
    if (n<=46) return 25;
    return 22+(n&1);
}
'''


_walls = '''
static int MO_WallStyle(char const *name, unsigned &team)
{
    // Preserve house colours on remappable fortifications. Some maps have
    // no owner for a preplaced overlay, so use the faction trim in that case.
    if (!stricmp(name,"GAWALL")) { if (!team) team=0x4385db; return 0; }
    if (!stricmp(name,"NAWALL")) { if (!team) team=0xcc3023; return 0; }
    if (!stricmp(name,"GAFWLL")) { if (!team) team=0xaf68d7; return 0; }
    if (!stricmp(name,"FAWALL")) { if (!team) team=0x39c9cb; return 0; }
    team=0;
    if (!stricmp(name,"GASAND")) return 1;
    if (!stricmp(name,"CABARB") || !stricmp(name,"CAFNCB") || !stricmp(name,"CAFNCW") ||
        !stricmp(name,"CAFNCP") || !stricmp(name,"BARB") || !stricmp(name,"FENC") ||
        !stricmp(name,"WOOD")) return 2;
    // Oil pipes and destructible rocks also have Wall=yes in the rules.
    if (!stricmp(name,"CAOPIP") || !stricmp(name,"CACRCK")) return -1;
    return 0;
}
'''


def integrate(change):
    def hook(unit, old, code, reason):
        change('src/'+unit+'.cpp', old, code, reason)

    def helper(unit, header, code):
        anchor='#include "'+header+'.h"'
        hook(unit, anchor, anchor+'\n#if defined(__APPLE__)\n'+code+'#endif',
             'select scenery from the visible theater and object identity in '+unit+'.')

    def body(unit, draw, before, reason):
        hook(unit, draw, '''#if defined(__APPLE__)
        extern int MO_WorldKind(int,char const *,int);
        extern void MO_SpritePose(int,char const *,int,int,int,unsigned);
        int mo_prior=-1;
''' + before + '''
#endif
''' + draw + '''
#if defined(__APPLE__)
        if (mo_prior>=0) {
            MO_SpritePose(0,NULL,0,0,0,0);
            MO_WorldKind(mo_prior,NULL,0);
        }
#endif''', reason)

    helper('terrain','terrtype',_trees)
    for unit in ('cell','building'):
        helper(unit,'overtype',_walls)

    # Animated ore sources, crumbling frames and the subsequent shadow draw
    # stay on the original renderer. A tree can be burning before it crumbles.
    body('terrain', '''\t\tDraw_Shape(*LogicalSurface, *drawer, shapedata, shapenum, drawpoint, cliprect, flags, NULL, zadjust - 12, ZGRAD_90DEG, tint);''',
         '''        if (Scen && !Class->IsAnimated && !Class->IsTiberiumSpawn && !IsCrumbling) {
            char const *mo_id=Class->IniName;
            int mo_tree=MO_TreeCell(mo_id,Scen->Theater);
            if (mo_tree>=0) {
                if (IsOnFire) mo_tree=30;
                else if (shapenum && Class->MaxStrength>1) mo_tree=31;
                mo_prior=MO_WorldKind(64,NULL,0);
                MO_SpritePose(5,mo_id,mo_tree,mo_tree>=30,0,0);
            }
        }''', 'identify static trees and shrubs without replacing their shadow or collapse animation.')

    # Wall_Update already includes eligible adjacent gates and towers. Its N,
    # E, S, W bits project to upper right, lower right, lower left, upper left.
    body('cell', '''\t\tDraw_Shape(*DSurface::Temp, *ColorSchemes[PlayerPtr->Scheme]->Converter, shape, OverlayData, point, cliprect, flags, 0, -2 - yoffset, ZGRAD_90DEG, Brightness);''',
         '''        char const *mo_id=otype->IniName;
        unsigned mo_team=0;
        if ((unsigned)Owner<(unsigned)Houses.Count() && Houses[Owner]) {
            RGBClass const &mo_rgb=Houses[Owner]->RemapColorRGB;
            mo_team=(mo_rgb.Get_Red()<<16)|(mo_rgb.Get_Green()<<8)|mo_rgb.Get_Blue();
        }
        int mo_style=MO_WallStyle(mo_id,mo_team);
        if (mo_style>=0) {
            mo_prior=MO_WorldKind(80,NULL,0);
            MO_SpritePose(6,mo_id,OverlayData & OVERLAYDATA_WALL_FRAME_MASK,
                          OverlayData >> OVERLAYDATA_WALL_DAMAGE_SHIFT,mo_style,mo_team);
        }''', 'track connected wall overlays, their damage stage and owner without touching bridge or ore draws.')

    # Run after poses.integrate. Reuse its visibility, construction, shield
    # and disguise checks, and its existing reset immediately after the body.
    declare='        extern void MO_SpritePose(int, const char *, int, int, int, unsigned);'
    hook('building',declare,declare+'''
        extern int MO_WorldKind(int,char const *,int);
        int mo_prior=-1;''','scope the scenery material to the main building shape.')
    select='MO_SpritePose(1, (char const *)Class->IniName, 0, HealthRatio <= Rule->ConditionYellow, shapenum, team);'
    hook('building', select, '''char const *mo_id=Class->IniName;
            int mo_style=-1, mo_cell=0, mo_damage=HealthRatio<=Rule->ConditionYellow;
            unsigned mo_team=0;
            if (Class->IsWall) {
                mo_team=team;
                mo_style=MO_WallStyle(mo_id,mo_team);
                CellClass const &mo_here=Map[cell];
                if (Class->ToOverlay && mo_here.Overlay==Class->ToOverlay->HeapID) {
                    mo_cell=mo_here.OverlayData & OVERLAYDATA_WALL_FRAME_MASK;
                    int mo_stage=mo_here.OverlayData >> OVERLAYDATA_WALL_DAMAGE_SHIFT;
                    if (mo_stage>mo_damage) mo_damage=mo_stage;
                } else if (mo_style>=0) {
                    for (int mo_i=0;mo_i<4;++mo_i) {
                        FacingType mo_face=FacingType(mo_i*FACING_90);
                        CellClass const &mo_side=mo_here.Adjacent_Cell(mo_face);
                        BuildingClass *mo_next=mo_side.Cell_Building();
                        if ((mo_next && mo_next!=this && mo_next->Class==Class) ||
                            (Class->ToOverlay && mo_side.Has_Wall_Or_Gate(Class->ToOverlay->HeapID,mo_face)))
                            mo_cell|=1<<mo_i;
                    }
                }
            } else if (!stricmp(mo_id,"CABARR01") || !stricmp(mo_id,"CABARR02")) {
                mo_style=3; mo_cell=mo_id[7]-'1';
            } else if (!strnicmp(mo_id,"CARDBK0",7) && mo_id[7]>='1' && mo_id[7]<='4' && !mo_id[8]) {
                mo_style=4; mo_cell=mo_id[7]-'1';
            } else if (!stricmp(mo_id,"FARWALA")) {
                mo_style=5;
            } else if (!stricmp(mo_id,"FARWALB") || !stricmp(mo_id,"CARUS11") || !stricmp(mo_id,"CAJAPA06")) {
                mo_style=5; mo_cell=1;
            } else if (!stricmp(mo_id,"FARWALC") || !stricmp(mo_id,"CARUS10")) {
                mo_style=5; mo_cell=2;
            } else if (!stricmp(mo_id,"CARUS02C") || !stricmp(mo_id,"CARUS02E")) {
                mo_style=0; mo_cell=10;
            } else if (!stricmp(mo_id,"CARUS02D") || !stricmp(mo_id,"CARUS02F")) {
                mo_style=0; mo_cell=5;
            } else if (!stricmp(mo_id,"CARUS02H")) {
                mo_style=0;
                CellClass const &mo_here=Map[cell];
                for (int mo_i=0;mo_i<4;++mo_i) {
                    BuildingClass *mo_next=mo_here.Adjacent_Cell(FacingType(mo_i*FACING_90)).Cell_Building();
                    if (mo_next && !strnicmp(mo_next->Class->IniName,"CARUS02",7)) mo_cell|=1<<mo_i;
                }
            }
            if (mo_style>=0) {
                mo_prior=MO_WorldKind(80,NULL,0);
                MO_SpritePose(6,mo_id,mo_cell,mo_damage,mo_style,mo_team);
            } else '''+select,'resolve wall buildings, hedgehogs and road barriers under normal building visibility checks.')
    reset='        MO_SpritePose(0, NULL, 0, 0, 0, 0);'
    hook('building',reset,reset+'''
        if (mo_prior>=0) MO_WorldKind(mo_prior,NULL,0);''',
         'restore the building material before drawing any accessories or doors.')
