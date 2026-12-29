// SPDX-License-Identifier: GPL-3.0-or-later
#include "ccini.h"
#include "scenario.h"
struct MOBurst {
    char name[64];
    double radius,accuracy;
    bool split,around,self;
};
static MOBurst moBursts[1024];
static int moBurstCount;
void MO_ResetBursts() { moBurstCount=0; }
static MOBurst *MO_Burst(char const *name) {
    for (int i=0;i<moBurstCount;++i) if (!stricmp(moBursts[i].name,name)) return &moBursts[i];
    return NULL;
}
void MO_ReadBursts(CCINIClass &ini) {
    ini.Reset();
    for (auto *s=ini.SectionList.First();s && s->Is_Valid();s=s->Next()) {
        char const *name=s->Section;
        if (!name || strlen(name)>=sizeof moBursts[0].name) continue;
        bool found=false;
        for (auto *e=s->EntryList.First();e && e->Is_Valid();e=e->Next()) {
            char const *k=e->Entry;
            if (k && (!stricmp(k,"AirburstSpread") || !stricmp(k,"Splits") ||
                      !stricmp(k,"AroundTarget") || !stricmp(k,"RetargetSelf") ||
                      !stricmp(k,"RetargetAccuracy"))) { found=true; break; }
        }
        if (!found) continue;
        MOBurst *p=MO_Burst(name);
        if (!p) {
            if (moBurstCount>=1024) continue;
            p=&moBursts[moBurstCount++];
            strcpy(p->name,name);
            p->radius=1.5;
            p->accuracy=0.;
            p->split=p->around=ini.Get_Bool(name,"Splits",false);
            p->self=true;
        }
        p->split=ini.Get_Bool(name,"Splits",p->split);
        p->self=ini.Get_Bool(name,"RetargetSelf",p->self);
        p->around=ini.Get_Bool(name,"AroundTarget",p->around);
        p->accuracy=ini.Get_Float(name,"RetargetAccuracy",p->accuracy);
        double r=ini.Get_Float(name,"AirburstSpread",p->radius);
        if (r>=0. && r<=32.) p->radius=r;
    }
    ini.Reset();
}
static bool MO_Submunition(WeaponTypeClass *w,AbstractClass *target,TechnoClass *owner,Coord origin) {
    BulletClass *shot=Create_Bullet(w->Bullet,target,owner,w->Attack,w->WarheadPtr,w->MaxSpeed,w->IsBright);
    if (!shot) return false;
    shot->Set_Weapon_Type(w);
    TVelocity3D<double> velocity(DirType((Dir256)Random_Pick(DIR_MIN,DIR_NE)),DirType(DIR_S),w->MaxSpeed/10);
    if (!shot->Unlimbo(origin,velocity)) { shot->Release(); return false; }
    return true;
}
static AbstractClass *MO_SplitTarget(MOBurst const &d,Cell center,WeaponTypeClass *w,AbstractClass *victim,TechnoClass *owner) {
    if (victim && Scen->RandomNumber(0,9999)<d.accuracy*10000.) return victim;
    extern double MO_ArmorDamage(WarheadTypeClass const *, ObjectTypeClass const *);
    TechnoClass *selected=NULL;
    int seen=0;
    for (int i=0;i<Technos.Count();++i) {
        TechnoClass *t=Technos[i];
        if (!t || !t->IsActive || t->IsInLimbo || !t->IsDown || t->Strength<=0 || t==victim ||
            (!d.self && t==owner) || t->IsBeingWarpedOut() || t->IsIronCurtained()) continue;
        Cell at=t->Center_Coord().As_Cell();
        int x=at.X-center.X,y=at.Y-center.Y;
        if (x*x+y*y>4) continue;
        if (t->In_Air() ? !w->Bullet->IsAntiAircraft : !w->Bullet->IsAntiGround) continue;
        if (owner && owner->House && owner->House->Is_Ally(t->House) && !w->WarheadPtr->AffectsAllies) continue;
        if (!MO_ArmorDamage(w->WarheadPtr,t->Techno_Type_Class())) continue;
        if (Scen->RandomNumber(0,seen++)==0) selected=t;
    }
    if (selected) return selected;
    int dx=Scen->RandomNumber(-3,3);
    int dy=Scen->RandomNumber(-3,3);
    Cell landing(center.X+dx,center.Y+dy);
    return &Map[Map.In_Radar(landing)?landing:center];
}

