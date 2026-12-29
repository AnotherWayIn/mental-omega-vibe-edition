// SPDX-License-Identifier: GPL-3.0-or-later
static bool MO_FireCannon(BuildingClass *b, WeaponTypeClass *w, Cell target) {
    if (!w || !w->Bullet || !w->WarheadPtr || !Map.In_Radar(target)) return false;
    BulletClass *shot=Create_Bullet(w->Bullet,&Map[target],b,w->Attack,w->WarheadPtr,w->MaxSpeed,w->IsBright);
    if (!shot) return false;
    TVelocity3D<double> v;
    v.Set(0,0,0);
    Coord muzzle=b->Fire_Coord(0,Coord(0,0,0));
    shot->Set_Weapon_Type(w);
    if (!shot->Unlimbo(muzzle,v)) { shot->Release(); return false; }
    if (w->Sound.Count()) VocClass::PlayAt(w->Sound.Pick(NonCriticalRandomNumber),muzzle,NULL);
    if (getenv("MO_ACTION_LOG")) fprintf(stderr,"mo-cannon f%d %s fired %s at %d,%d\n",
        Frame,b->Class->Name(),w->Name(),target.X,target.Y);
    return true;
}
int MO_ChargeCannon(BuildingClass *b,int id,int &phase) {
    HouseClass *h=b->House;
    if (!h || (unsigned)id>=MO_SW_MAX || id>=h->SuperWeapon.Count() || !h->SuperWeapon[id] ||
        !moSW[id].pulse || !MO_Usable(b,h)) return 0;
    MOSuperDefinition const &d=moSW[id];
    Cell target=h->SuperWeapon[id]->ChronoMapCoords;
    if (!Map.In_Radar(target)) return 0;
    if (phase==0) {
        if (b->Is_Turret_Equipped()) {
            DirType aim=b->Aim_Direction(&Map[target]);
            if (b->PrimaryFacing.Current()!=aim) {
                b->PrimaryFacing.Set_Desired(aim);
                return 1;
            }
        }
        MO_FX(d.pulseBall,b->Fire_Coord(0,Coord(0,0,0)),0);
        phase=1;
        if (getenv("MO_ACTION_LOG")) fprintf(stderr,"mo-cannon f%d %s charging %d\n",
            Frame,b->Class->Name(),d.pulseDelay);
        if (d.pulseDelay>0) return d.pulseDelay;
    }
    MO_FireCannon(b,b->Get_Primary_Weapon(),target);
    return 0;
}
