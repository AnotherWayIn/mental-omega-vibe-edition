# SPDX-License-Identifier: GPL-3.0-or-later
"""Attach Ares firing phases to the engine's serialized building mission."""
from pathlib import Path


def integrate(change):
    def edit(old,new,reason,unit='super'):
        change('src/'+unit+'.cpp',old,new,reason)
    edit('bool generic, pulse, self, linked, hunter, para, manualOff;',
         '''bool generic, pulse, self, linked, hunter, para, manualOff;
    int pulseDelay;
    char pulseBall[64];
    bool water, randomOnly;''','keep optional pulse effects and terrain requirements per power.')
    edit('moSW[s].maximum=1;', '''moSW[s].maximum=1; moSW[s].pulseDelay=32;
        strcpy(moSW[s].pulseBall,"PULSBALL");''','default to the stock EMP charge time and animation.')
    edit('def.land=!stricmp(text,"land");','''def.land=!stricmp(text,"land");
            def.water=!stricmp(text,"water");''','read water-only targeting.')
    edit('if (def.land && Map[cell].Land_Type()==LAND_WATER) return false;',
         '''bool water=Map[cell].Land_Type()==LAND_WATER && !Map[cell].IsUnderBridge;
    if ((def.land && water) || (def.water && !water)) return false;''','respect water and bridge decks when validating a launch.')
    edit('def.self=ini.Get_Bool(key,"EMPulse.TargetSelf",def.self);','''def.self=ini.Get_Bool(key,"EMPulse.TargetSelf",def.self);
        def.pulseDelay=ini.Get_Int(key,"EMPulse.PulseDelay",def.pulseDelay);
        MO_List(ini,key,"EMPulse.PulseBall",def.pulseBall,sizeof def.pulseBall);
        def.randomOnly=ini.Get_Bool(key,"HunterSeeker.RandomOnly",def.randomOnly);''',
        'allow a cannon to customize the flash and delay independently of its superweapon timer.')
    old='static bool MO_Cannon(SuperClass *sw,Cell cell,bool commit) {'
    edit(old,Path(__file__).with_suffix('.inc').read_text()+old,
        'rotate turrets, charge, and launch real projectiles including airburst or chained payloads.')
    text=Path(__file__).with_name('powers.inc').read_text()
    start=text.index('            if (d.self || w->Bullet->IsInvisible)')
    end=text.index('            if (++fired',start)
    edit(text[start:end],'''            if (d.self) {
                Explosion_Damage(base,w->Attack,b,w->WarheadPtr,false,h);
            } else if (b->Class->IsEMPulseCannon) {
                sw->ChronoMapCoords=target;
                // Keep the stock nuclear indexes and -1 sentinel distinct.
                b->LastSuperWeaponIndex=-2-id;
                b->QueueMission(MISSION_MISSILE,false);
                b->Commence();
            } else if (!MO_FireCannon(b,w,target)) continue;
''','let actual EMP cannons use their charge mission while target-self remains immediate.')
    edit('if (d.cannons[0] ?','''if (!d.self && (b->Get_Mission()==MISSION_MISSILE ||
                b->Get_Mission()==MISSION_CONSTRUCTION || b->Get_Mission()==MISSION_DECONSTRUCTION)) continue;
            if (d.cannons[0] ?''','exclude unavailable launch sites during preflight and dispatch.')
    marker='int BuildingClass::Do_MISSION_MISSILE(void)\n{'
    edit(marker,marker+'''
    if (LastSuperWeaponIndex<=-2) {
        extern int MO_ChargeCannon(BuildingClass *,int,int &);
        int wait=MO_ChargeCannon(this,-2-LastSuperWeaponIndex,Status);
        if (wait>0) return wait;
        LastSuperWeaponIndex=-1;
        QueueMission(MISSION_GUARD,false);
        return 1;
    }''','drive the serialized mission state through charge, discharge and return to guard.','building')
    edit('if (unused_61==0xb7) { crc(MO_Wait(this));',
         '''if (Class && (unsigned)Class->HeapID<MO_SW_MAX && moSW[Class->HeapID].pulse) {
        crc((int)ChronoMapCoords.X); crc((int)ChronoMapCoords.Y);
    }
    if (unused_61==0xb7) { crc(MO_Wait(this));''','include the active cannon target in the lockstep state.')
