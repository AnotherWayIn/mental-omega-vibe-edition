# SPDX-License-Identifier: GPL-3.0-or-later
"""Extend the mission event dispatcher using the Ares event identifiers."""
def integrate(change):
    change('hdr/tevent.hh','TEVENT_FIRST=0','TEVENT_FIRST=0,\n    MO_EVENT_LAST=88','allow Ares event IDs in the enum without changing the base table size.')
    change('src/tevent.cpp','case 60: {','''case 81:
        case 82:
        case 86: {
            if (Event != 86 && !house) return false;
            TechnoTypeClass *wanted=NULL;
            for (int k=TechnoTypes.Count()-1; k>=0; --k) {
                if (String==TechnoTypes[k]->IniName) { wanted=TechnoTypes[k]; break; }
            }
            if (!wanted) return false;
            int count=0;
            for (int j=Technos.Count()-1; j>=0; --j) {
                TechnoClass *t=Technos[j];
                if (!t || !t->IsActive || t->Strength<=0 || (Event!=86 && t->House!=house)) continue;
                if (t->Techno_Type_Class()==wanted) ++count;
            }
            if (getenv("MO_EVENT_LOG") && Frame%60==0)
                fprintf(stderr,"mo-event %d f%d %s h%d count %d target %d\\n",(int)Event,Frame,wanted->Name(),house?house->HeapID:-1,count,Data.Value);
            if (Event==86) return count<=Data.Value;
            // The supplied TEventClass_HasOccured inverts the test for
            // at least (threshold + 1) on both 82 and 86.
            if (Event==82) return count<=Data.Value;
            return count>=Data.Value;
        }
        case 60: {''','evaluate situational faction and world unit counts, including zero-count loss conditions.')
    change('src/tevent.cpp','case 60:\n\t\tcase 61:', 'case 81: case 82: case 86:\n        case 60:\n\t\tcase 61:', 'parse the count and type name and poll general mission conditions.')
    _incidentals(change)
    _superweapon(change)
    _abduction(change)

def _incidentals(change):
    # These events must never pass during the engine's periodic TEVENT_ANY
    # polling. Only the specific notification can satisfy an incidental event.
    change('src/tevent.cpp','case 81:\n        case 82:',r'''case 62: case 63: case 64: case 65:
            if (event!=Event || !object || !object->Is_Techno() || !object->IsActive) return false;
            if ((static_cast<TechnoClass const *>(object)->EMPLockRemaining>0)!=(Event<=63)) return false;
            if (Event==62 || Event==64) return true;
            return source && source->House && source->House->HeapID==Data.House;
        case 71: case 73: case 83:
            return event==Event && object && object->IsActive;
        case 72: case 74: case 84: case 85:
            return event==Event && object && object->IsActive &&
                source && source->House && source->House->HeapID==Data.House;
        case 75: case 76: case 77: {
            if (event!=Event || !moLaunch || moLaunch->owner!=house) return false;
            if (Event!=77) return Data.Value==moLaunch->index;
            if (!Scen || !Scen->Is_Valid_Waypoint(Data.Value) ||
                moLaunch->cell==CELL_NONE || stricmp((char const *)String,moLaunch->name)) return false;
            Coord target(moLaunch->cell);
            Coord point(Scen->Get_Waypoint_Coord(Data.Value));
            target.Z=point.Z;
            return target.Distance_To(point)<=CELL_LEPTON_W*5;
        }
        case 81:
        case 82:''','match only the exact notification with the correct source, owner and launch target.')
    old='case 1: case 2: case 3: case 4: case 6: case 7:'
    change('src/tevent.cpp',old,'''case 62: case 63: case 64: case 65:
        case 71: case 72: case 73: case 74: case 75: case 76: case 77:
        case 83: case 84: case 85:
        '''+old,'classify one-off interactions separately from unit count conditions.')
    old='case 1: case 6: case 31: case 44: case 59:'
    change('src/tevent.cpp',old,'''case 62: case 63: case 64: case 65:
        case 71: case 72: case 73: case 74: case 83: case 84:
        '''+old,'remember launches and destruction but do not latch transient EMP, abduction or attack notifications.')
    old='NeedType Event_Needs(TEventType event)\n{\n\tswitch (event) {'
    change('src/tevent.cpp',old,old+'''
        case 63: case 65: case 72: case 74: case 84: case 85: return NEED_HOUSE;
        case 75: case 76: return NEED_NUMBER;
        case 77: return NEED_NUMBER_AND_TECHNO;''','retain the superweapon type name when serializing a waypoint condition.')
    change('src/tevent.cpp','case TEVENT_FIRST_DAMAGED_ANY:', '''case 62: case 63: case 64: case 65:
        case 71: case 72: case 73: case 74: case 83: case 84: case 85:
        case TEVENT_FIRST_DAMAGED_ANY:''','route target-specific incidents through object tags.')
    old='case TEVENT_LOW_POWER:\n\t\tcase TEVENT_EVAC_CIVILIAN:'
    change('src/tevent.cpp',old,'case 75: case 76: case 77:\n        '+old,'register launch conditions with the trigger owner.')
    old='int pretag_strength = Strength;'
    change('src/object.cpp',old,old+r'''
        if (Tag && IsActive && damage>0) {
            if (source) Tag->Spring((TEventType)84,this,CELL_NONE,false,source);
            if (IsActive && Tag) Tag->Spring((TEventType)83,this,CELL_NONE,false,source);
            if (!IsActive) return RESULT_ALREADY_DESTROYED;
        }''','notify house-specific then generic damage tags, including fatal hits.')
    old='if (Strength == 0) {\n\t\t\t\t\tif (source) {'
    change('src/object.cpp',old,'''if (Strength == 0) {
                    if (source && Tag) Tag->Spring((TEventType)85,this,CELL_NONE,false,source);
                    if (!IsActive) return RESULT_ALREADY_DESTROYED;
                    if (source) {''','signal destruction by the specific attacker before generic destruction.')

def _superweapon(change):
    # TagClass::Spring carries object and source only. Scope the weapon
    # context to synchronous dispatch, restoring it after a nested launch.
    old='#include "vector.h"'
    change('src/tevent.cpp',old,old+r'''
#include "tag.h"
struct MOLaunchContext {
    HouseClass *owner;
    int index;
    char const *name;
    Cell cell;
};
static MOLaunchContext const *moLaunch=NULL;
void MO_Notify_Super(HouseClass *owner,int index,char const *name,Cell cell,bool firing)
{
    if (!owner || !name) return;
    MOLaunchContext context={owner,index,name,cell};
    MOLaunchContext const *previous=moLaunch;
    moLaunch=&context;
    if (getenv("MO_EVENT_LOG"))
        fprintf(stderr,"mo-launch %d f%d %s id%d h%d at %d,%d\n",firing ? 75 : 76,Frame,name,index,(int)owner->HeapID,cell.X,cell.Y);
    for (int pass=0;pass<(firing ? 2 : 1);++pass) {
        TEventType kind=(TEventType)(firing ? (pass==0 ? 75 : 77) : 76);
        for (int i=owner->HouseTags.Count()-1;i>=0;--i) {
            if (i>=owner->HouseTags.Count()) continue;
            TagClass *tag=owner->HouseTags[i];
            if (tag) tag->Spring(kind,NULL,CELL_NONE,false,NULL);
        }
    }
    moLaunch=previous;
}''','forward synchronous launch metadata without changing game object layouts.')
    old='bool SuperClass::Discharged(bool player, Cell const & cell)'
    change('src/super.cpp',old,'extern void MO_Notify_Super(HouseClass *,int,char const *,Cell,bool);\n'+old,'declare the launch notification dispatcher.')
    old='void SuperClass::Launch(Cell const & cell, bool player)\n{'
    change('src/super.cpp',old,old+'\n    MO_Notify_Super(House,(int)Class->HeapID,Class->Name(),cell,true);','notify mission scripts on actual launch, including automatic and scripted launches.')
    for old in ['Control = Charge_Time(this) - Control.Value() / Rule->ChargeToDrainRatio;',
                'ChargeDrainState = CHARGING;\n\t\t\t\t\t\tControl = (CustomChargeTime == -1) ? Class->RechargeTime : CustomChargeTime;']:
        change('src/super.cpp',old,old+'\n                MO_Notify_Super(House,(int)Class->HeapID,Class->Name(),CELL_NONE,false);','notify manual or depleted charge-drain shutdown.')

def _abduction(change):
    from payload import sections
    import re
    weapons=[]
    immune=[]
    for name,fields in sorted(sections.items()):
        if fields.get('abductor')=='YES':
            pct=round(float(fields.get('abductor.abductbelowpercent','1'))*100)
            anim=fields.get('abductor.anim','')
            assert 0<pct<=100 and re.fullmatch('[A-Z0-9_]+',name) and re.fullmatch('[A-Z0-9_]+',anim)
            assert not fields.get('abductor.temporal') and not fields.get('abductor.maxhealth')
            assert fields.get('abductor.changeowner')=='YES'
            weapons.append('if (!stricmp(weapon->Name(),"%s")) { threshold=%d; anim="%s"; }'%(name,pct,anim))
        if fields.get('immunetoabduction')=='YES':
            assert re.fullmatch('[A-Z0-9_]+',name)
            immune.append('"'+name+'"')
    assert len(weapons)==3 and immune
    old='void BulletClass::Detonate(Coord const & coord)\n{'
    change('src/bullet.cpp',old,r'''static bool MO_Try_Abduct(WeaponTypeClass const *weapon, TechnoClass *carrier, FootClass *victim)
{
    if (!weapon || !carrier || !victim || victim==carrier || !carrier->IsActive || !victim->IsActive ||
        !carrier->House || !victim->House || victim->IsInLimbo || victim->Strength<=0 ||
        carrier->IsInLimbo || carrier->Strength<=0 || victim->Transporter) return false;
    int threshold=0;
    char const *anim=NULL;
    '''+'\n    else '.join(weapons)+r'''
    if (!threshold) return false;
    TechnoTypeClass const *transport=carrier->Techno_Type_Class();
    TechnoTypeClass const *type=victim->Techno_Type_Class();
    if (!transport || !type || type->Size>transport->SizeLimit || transport->MaxPassengers<=0 ||
        100LL*victim->Strength>static_cast<long long>(threshold)*type->MaxStrength ||
        victim->IsIronCurtained() || victim->IsBeingWarpedOut()) return false;
    bool byCount=!stricmp(transport->Name(),"CHRP");
    if (byCount ? carrier->Cargo.How_Many()>=transport->MaxPassengers :
        (carrier->Cargo.GetTotalSize()+type->Size)>transport->MaxPassengers) return false;
    static char const *const immune[]={'''+','.join(immune)+r'''};
    for (auto excluded:immune) if (!stricmp(type->Name(),excluded)) return false;
    Coord pos=victim->Center_Coord();
    // Deliver both sides' conditions before transferring ownership, so the
    // specified house means the original victim's house for event 74.
    if (victim->Tag) victim->Tag->Spring((TEventType)72,victim,CELL_NONE,false,carrier);
    if (victim->IsActive && victim->Tag) victim->Tag->Spring((TEventType)71,victim,CELL_NONE,false,carrier);
    if (!carrier->IsActive || !victim->IsActive) return true;
    if (carrier->Tag) carrier->Tag->Spring((TEventType)74,carrier,CELL_NONE,false,victim);
    if (carrier->IsActive && carrier->Tag) carrier->Tag->Spring((TEventType)73,carrier,CELL_NONE,false,victim);
    if (!carrier->IsActive || !victim->IsActive || victim->IsInLimbo) return true;
    if (victim->MindControlledBy && victim->MindControlledBy->CaptureManager)
        victim->MindControlledBy->CaptureManager->FreeUnit(victim);
    if (!victim->IsActive || !carrier->IsActive) return true;
    if (!type->ImmuneToPsionics && victim->House!=carrier->House) victim->Captured(carrier->House,false);
    if (!victim->IsActive || !carrier->IsActive) return true;
    victim->Assign_Target(NULL);
    victim->Assign_Destination(NULL,true);
    victim->IsOnBridge=false;
    carrier->AddPassenger(victim);
    victim->Transporter=carrier;
    if (transport->OpenTopped) carrier->EnteredOpenTopped(victim);
    if (anim) {
        int id=AnimTypeClass::From_Name(anim);
        if (id>=0 && id<AnimTypes.Count()) new AnimClass(AnimTypes[id],pos,0,1);
    }
    if (getenv("MO_EVENT_LOG"))
        fprintf(stderr,"mo-abduct f%d %s victim %s owner %d cargo %d\n",Frame,transport->Name(),type->Name(),(int)victim->House->HeapID,carrier->Cargo.How_Many());
    return true;
}

'''+old+r'''
    if (MO_Try_Abduct(WeaponType,Payback,As_Foot(TarCom))) return;''','apply the three standard abduction weapons before ordinary detonation, falling back to damage for ineligible targets.')
