# SPDX-License-Identifier: GPL-3.0-or-later
"""Support the wide area-damage rings used by Mental Omega mission warheads."""

# The retail count table only covers radii 0 through 10. Its cell order
# (especially the first ring) must remain intact for ordinary explosions.
# Beyond 10, advance through each annulus in row-major order. A cell's
# radius is max(abs(x),abs(y)) + floor(min(abs(x),abs(y))/2).
# This permits O(radius²) iteration without a per-blast allocation.
iterator=r'''struct MOWideSpread {
    int ring=11, y=-11, x=-1;
    static int extent(int radius,int row) {
        if (row>radius) return -1;
        int a=radius-row/2, b=2*(radius-row)+1;
        return a<b ? a : b;
    }
    bool next(int last,Cell &offset) {
        while (ring<=last) {
            const int row=y<0 ? -y : y;
            const int inside=extent(ring-1,row);
            if (inside>=0 && x>=-inside && x<=inside) x=inside+1;
            if (x<=extent(ring,row)) {
                offset=Cell(x,y);
                ++x;
                return true;
            }
            if (++y>ring) { ++ring; y=-ring; }
            x=-extent(ring,y<0 ? -y : y);
        }
        return false;
    }
};

'''

def integrate(change):
    change('src/combat.cpp','struct DamageGroup {',iterator+'struct DamageGroup {',
           'enumerate extended CellSpread rings using the retail distance metric.')
    old='''int rings = (int)(warhead->SpreadFactor + 0.99);

\tint m = 0; for(; m < DAT_007ED3D0[rings]; m++) {
\t\tCell tcell = cell + Unsorted::CellSpreadTable[m];
\t\tcptr = &Map[tcell];'''
    new=r'''int rings = (int)(warhead->SpreadFactor + 0.99);
    // The backing map is 512 by 512. No valid pair of cells can be
    // further apart than 511 + floor(511 / 2) in the ring metric.
    if (rings<0) rings=0;
    if (rings>766) rings=766;
    const int stockCount=DAT_007ED3D0[rings<=10 ? rings : 10];
    MOWideSpread extra;
    if (rings>10 && getenv("MO_SPREAD_LOG"))
        fprintf(stderr,"mo-spread f%d %s radius %d\n",Frame,warhead->Name(),rings);
    int m=0;
    for (;;++m) {
        Cell offset;
        if (m<stockCount) offset=Unsorted::CellSpreadTable[m];
        else if (!extra.next(rings,offset)) break;
        Cell tcell=cell+offset;
        if (m>=stockCount && ((unsigned)tcell.X>=512 || (unsigned)tcell.Y>=512)) continue;
        cptr=&Map[tcell];
        if (m>=stockCount && cptr->CellID!=tcell) continue;'''
    change('src/combat.cpp',old,new,
           'apply large mission explosions without reading past stock ring counts or wrapping rows.')
    old='WeaponTypeClass * weapon = Class->AirburstWeapon;'
    change('src/bullet.cpp',old,old+r'''
        if (!weapon || !weapon->Bullet || !weapon->WarheadPtr) {
            if (getenv("MO_SPREAD_LOG"))
                fprintf(stderr,"mo-airburst f%d unresolved %s child %s\n",Frame,Class->Name(),weapon ? weapon->Name() : "(unset)");
            return;
        }''','keep the parent detonation and do not construct an invalid airburst child.')
    # Read_INI on a projectile may register weapons referenced by that
    # projectile but absent from [WeaponTypes]. Continue only from the two
    # previous cursors. A cycle of references cannot re-read existing types.
    old='''int proj = 0; for(; proj < BulletTypes.Count(); proj++) {
\t\tBulletTypes[proj]->Read_INI(ini);
\t}'''
    new=r'''int proj=0;
    while (proj<BulletTypes.Count()) {
        while (proj<BulletTypes.Count()) {
            BulletTypes[proj++]->Read_INI(ini);
        }
        while (windex<Weapons.Count()) {
            WeaponTypeClass *child=Weapons[windex++];
            if (!child || !ini.Is_Present(child->Name())) continue;
            child->Read_INI(ini);
            if (getenv("MO_SPREAD_LOG"))
                fprintf(stderr,"mo-child %s projectile %s warhead %s\n",child->Name(),
                    child->Bullet ? child->Bullet->Name() : "(none)",
                    child->WarheadPtr ? child->WarheadPtr->Name() : "(none)");
        }
    }'''
    change('src/rules.cpp',old,new,
           'load late child weapon sections referenced by projectiles before reading warhead definitions.')

    # The 21 houses in Digital Demon have up to 262 bytes of comma-separated
    # allies. Truncating them makes the escorts attack the extraction truck.
    for signature in ['int CCINIClass::Get_Houses(char const * section, char const * entry, int defvalue) const',
                      'bool CCINIClass::Put_Houses(char const * section, char const * entry, int value)']:
        old=signature+'\n{\n\tchar buffer[128];'
        change('src/ccini.cpp',old,old.replace('[128]','[2048]'),'keep long lists of allied campaign houses intact.')
    change('src/ccini.cpp','ownable |= (1 << FUN_0050C170(name));',r'''while (*name==' ' || *name=='\t') ++name;
            char *end=name+strlen(name);
            while (end>name && (end[-1]==' ' || end[-1]=='\t')) *--end=0;
            int h=FUN_0050C170(name);
            if ((unsigned)h<32 && h<Houses.Count()) ownable |= (1u << h);''',
           'skip unresolved house identifiers instead of shifting by an invalid index.')
    change('src/ccini.cpp','if ((value & (1 << ptr->HeapID)) != 0) {',
           '''if ((unsigned)ptr->HeapID<32 && (value & (1u << ptr->HeapID)) != 0) {
            if (strlen(buffer)+strlen(ptr->IniName)+2>sizeof buffer) return false;''',
           'bound the serialized ally list.')
    old='int owners = ini.Get_Houses(name, "Allies", 0);'
    change('src/house.cpp',old,old+r'''
    if (getenv("MO_CREW_LOG")) fprintf(stderr,"mo-allies %s h%d mask %08x\n",name,(int)HeapID,(unsigned)owners);''',
           'trace parsed campaign alliances in opt-in mission diagnostics.')

    # Optional batch testing. Input, fog, timing, ordering and all simulation
    # work run every frame. The normal Mac app always draws the whole frame.
    old='Update_Fogged_Objects();\n\t\t\tMap.Render();'
    change('src/mainloop.cpp',old,'''Update_Fogged_Objects();
            static bool const batch=getenv("MO_TEST_RENDER_BATCH") && getenv("RA2_NATIVE_SOAK") &&
                getenv("SDL_VIDEO_DRIVER") && !strcmp(getenv("SDL_VIDEO_DRIVER"),"dummy");
            if (!batch || Frame%12==0 || Frame<12) Map.Render();''',
           'allow opt-in headless campaign checks to redraw once per twelve ticks.')

    # Both blocked exits can run during Stun -> Stop_Driver. Transition
    # before damage dispatch, and never alias the unit's HP as in/out damage.
    for tail in [');\n\t\t\t\t\tDestinationCoord = COORD_NONE;', ', NULL);\n\t\t\t\treturn;']:
        old='LinkedTo->Take_Damage(LinkedTo->Strength, 0, Rule->C4Warhead, NULL, true, true'+tail
        change('src/tunnel.cpp',old,r'''State = STATE_PRE_DIG_OUT;
                    DestinationCoord = COORD_NONE;
                    int damage=LinkedTo->Strength;
                    if (damage>0 && LinkedTo->IsActive) {
                        if (getenv("MO_ACTION_LOG"))
                            fprintf(stderr,"mo-tunnel f%d blocked exit id%d\n",Frame,LinkedTo->ID);
                        LinkedTo->Take_Damage(damage,0,Rule->C4Warhead,NULL,true,true,NULL);
                    }
                    return;''','finish the blocked tunnel stop before dispatching lethal damage to avoid recursion.')
