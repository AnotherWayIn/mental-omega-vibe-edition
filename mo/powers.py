# SPDX-License-Identifier: GPL-3.0-or-later
"""Extensions for the support powers used in the supplied campaign data."""
from pathlib import Path


def integrate(change):
    def edit(old, new, why, unit='super'):
        change('src/'+unit+'.cpp',old,new,why)

    decl='struct MOSuperDefinition {'
    edit(decl,decl+'''
    bool generic, pulse, self, linked, hunter, para, manualOff;
    int damage, delay, cost, maximum, altitude;
    double minimum;
    char warhead[64], cannons[256], hunterType[64], pads[256], animation[64], audio[64];
    char aux[256], required[256], forbidden[256], designators[256], inhibitors[256];
    char paraTypes[256], paraNums[160], aircraft[48];''','retain native support weapon definitions in the scenario registry.')
    edit('memset(moSW,0,sizeof moSW);','''memset(moSW,0,sizeof moSW);
    for (int s=0;s<MO_SW_MAX;++s) { moSW[s].maximum=1; moSW[s].distance=-1.; }''','use the original default launch count and weapon range.')
    old='def.pod=!stricmp(text,"DropPod");'
    edit(old,old+'''
            def.generic=!stricmp(text,"GenericWarhead");
            def.pulse=!stricmp(text,"EMPulse");
            def.hunter=!stricmp(text,"HunterSeeker");
            def.para=!stricmp(text,"ParaDrop") || !stricmp(text,"AmerParaDrop");''','identify additional Ares power types before stock type dispatch.')
    strings={'SW.Warhead':'warhead','EMPulse.Cannons':'cannons','HunterSeeker.Type':'hunterType',
             'HunterSeeker.Buildings':'pads','SW.Animation':'animation','SW.Sound':'audio',
             'SW.AuxBuildings':'aux','SW.RequiredHouses':'required','SW.ForbiddenHouses':'forbidden',
             'SW.Designators':'designators','SW.Inhibitors':'inhibitors','ParaDrop.Types':'paraTypes',
             'ParaDrop.Num':'paraNums','ParaDrop.Aircraft':'aircraft','SW.NegBuildings':'negative'}
    read='\n'.join(f'        MO_List(ini,key,"{tag}",def.{name},sizeof def.{name});' for tag,name in strings.items())
    edit('''if (ini.Is_Present(key,"SW.NegBuildings"))
            ini.Get_String(key,"SW.NegBuildings","",def.negative,sizeof def.negative);''',read+'''
        def.self=ini.Get_Bool(key,"EMPulse.TargetSelf",def.self);
        def.linked=ini.Get_Bool(key,"EMPulse.Linked",def.linked);
        def.manualOff=!ini.Get_Bool(key,"SW.ManualFire",!def.manualOff);
        def.cost=ini.Get_Int(key,"Money.Amount",def.cost);
        def.maximum=ini.Get_Int(key,"SW.MaxCount",def.maximum);
        def.damage=ini.Get_Int(key,"SW.Damage",def.damage);
        def.delay=ini.Get_Int(key,"SW.Deferment",def.delay);
        def.altitude=ini.Get_Int(key,"SW.AnimationHeight",def.altitude);
        def.minimum=ini.Get_Float(key,"SW.RangeMinimum",def.minimum);
        if (def.para) MO_ReadPara(ini,key,s);''','read mission-specific targeting, price, effect, launch site and payload settings.')
    code=Path(__file__).with_suffix('.inc').read_text()
    edit('void MO_ReadSupers(CCINIClass &ini) {',code.split('// ---- dispatch')[0]+'''
void MO_ReadSupers(CCINIClass &ini) {
    MO_ReadRadii(ini);''','load side-specific paradrop manifests and targeting radii before dispatch.')
    edit('memset(moGranted,0,sizeof moGranted);','''memset(moGranted,0,sizeof moGranted);
    extern void MO_ClearManifests(); MO_ClearManifests();''','avoid sharing a scenario-specific manifest with another campaign.')
    edit('return (unsigned)id<MO_SW_MAX && moSW[id].delivery;', '''return (unsigned)id<MO_SW_MAX && (moSW[id].delivery || moSW[id].generic ||
        moSW[id].pulse || moSW[id].hunter || moSW[id].pod || MO_ParaDefined(id));''','use the common checks and shot accounting for all implemented custom launches.')
    edit('return (unsigned)id<MO_SW_MAX && moSW[id].custom;', '''return (unsigned)id<MO_SW_MAX && moSW[id].custom && !moSW[id].self && !moSW[id].hunter;''',
         'do not require a terrain click for self-targeted cannon and seeker launches.')
    edit('return (unsigned)id>=MO_SW_MAX || !moSW[id].hidden;', '''return (unsigned)id>=MO_SW_MAX || (!moSW[id].hidden && !moSW[id].manualOff);''','keep automatic-only powers off the action bar.')
    edit('if (def.distance<=0 || dx*dx+dy*dy<=def.distance*def.distance) return true;',
         '''if (def.pulse || def.hunter || ((def.distance<=0 || dx*dx+dy*dy<=def.distance*def.distance) &&
                    (def.minimum<=0 || dx*dx+dy*dy>=def.minimum*def.minimum))) return true;''',
         'check delivery bounds separately from the actual cannon firing range.')
    edit('if (!CanFire() || !MO_Deliver(this,cell)) return false;',
         'if (!CanFire() || !MO_FirePower(this,cell)) return false;',
         'only consume valid support launches and send their native mission events.')
    edit('extern Cell DAT_00B0C038[9];',code.split('// ---- dispatch')[1]+'\nextern Cell DAT_00B0C038[9];',
         'dispatch timed warheads, pulse cannons, hunter seekers and aircraft with synchronized targets.')
    edit('memset(unused_41,0,sizeof unused_41);','''memset(unused_41,0,sizeof unused_41);
    unused_61=unused_66[0]=unused_66[1]=0;''','initialize reserved timer state in new superweapon objects.')
    edit('if (MO_ShotsUsed(this)) crc(MO_ShotsUsed(this));','''if (MO_ShotsUsed(this)) crc(MO_ShotsUsed(this));
    if (unused_61==0xb7) { crc(MO_Wait(this)); crc((int)ChronoMapCoords.X); crc((int)ChronoMapCoords.Y); }''',
         'include deferred launch timers and targets in the synchronized game state.')
    old='bool SuperClass::AI(bool player)\n{'
    edit(old,old+'''
    MO_PowerTick(this);''','advance launch timers even if the source building has since been lost.')
    edit('extern bool MO_CanShowSuper(int);','''extern bool MO_CanShowSuper(int);
extern bool MO_Allowed(HouseClass *,int);''','expose the shared superweapon requirements to grant processing.','house')
    edit('if (!MO_ShotsLeft(SuperWeapon[s])) continue;',
         'if (!MO_ShotsLeft(SuperWeapon[s]) || !MO_Allowed(this,s)) continue;',
         'enforce house and building prerequisites for primary and secondary powers too.','house')
    edit('if (!present && SuperWeapon[s]->Lose() && PlayerPtr != NULL) {',
         'if ((!present || !MO_Allowed(this,s)) && SuperWeapon[s]->Lose() && PlayerPtr != NULL) {',
         'withdraw powers when the player loses a required building.','house')
    edit('MO_CheckCrew(this);','''MO_CheckCrew(this);
    extern bool MO_Seek(UnitClass *);
    if (Class->IsHunterSeeker && MO_Seek(this)) return;''','direct seeker aircraft to live enemies and trigger their death weapon on contact.','unit')
    old='InfantryTypeClass * itype = InfantryTypes[passenger];'
    edit(old,'''TechnoTypeClass * itype = NULL;
            if (passenger>=0 && passenger<InfantryTypes.Count()) itype=InfantryTypes[passenger];
            else if (passenger<=-2 && passenger>=-1-UnitTypes.Count()) itype=UnitTypes[-passenger-2];''',
        'load vehicle manifests into reinforcement aircraft as well as infantry.','reinf')

    edit('bool generic, pulse, self, linked, hunter, para, manualOff;', '''bool generic, pulse, self, linked, hunter, para, manualOff;
    bool battery, wall, unstoppable;
    double drain;
    char boosts[256];''','track charge-drain effect type and the set of allied guns to boost.')
    edit('def.generic=!stricmp(text,"GenericWarhead");','''def.generic=!stricmp(text,"GenericWarhead");
            def.battery=!stricmp(text,"Battery");
            def.wall=!stricmp(text,"Firestorm");''','map powered defenses to charge-drain state.')
    edit('def.cost=ini.Get_Int(key,"Money.Amount",def.cost);','''def.cost=ini.Get_Int(key,"Money.Amount",def.cost);
        def.drain=ini.Get_Float(key,"SW.ChargeToDrainRatio",def.drain);
        def.unstoppable=ini.Get_Bool(key,"SW.Unstoppable",def.unstoppable);
        MO_List(ini,key,"Battery.Overpower",def.boosts,sizeof def.boosts);''','honor the custom active duration and defense list.')
    edit('!moSW[id].self && !moSW[id].hunter;', '!moSW[id].self && !moSW[id].hunter && !moSW[id].battery && !moSW[id].wall;',
         'activate battery and wall powers directly from the sidebar.')
    anchor='bool SuperClass::Discharged(bool player, Cell const & cell)\n{'
    edit(anchor,r'''static double MO_Ratio(SuperClass const *p) {
    int id=p->Class->HeapID;
    double ratio=(unsigned)id<MO_SW_MAX?moSW[id].drain:0.;
    return ratio>0.?ratio:Rule->ChargeToDrainRatio;
}
bool MO_BatteryBoost(BuildingClass *b) {
    HouseClass *h=b->House;
    if (!MO_Usable(b,h) || !h) return false;
    for (int k=0;k<h->SuperWeapon.Count() && k<MO_SW_MAX;++k) {
        if (!moSW[k].battery) continue;
        SuperClass *sw=h->SuperWeapon[k];
        if (sw && sw->IsPresent && !sw->IsSuspended && sw->ChargeDrainState==SuperClass::FIRESTORM_ON &&
            MO_Contains(moSW[k].boosts,b->Class->Name())) return true;
    }
    return false;
}
''' + anchor + r'''
    if (Class->UseChargeDrain && (unsigned)Class->HeapID<MO_SW_MAX) {
        MOSuperDefinition const &d=moSW[Class->HeapID];
        if (d.wall || d.battery) {
            if (!IsPresent || IsSuspended || !House) return false;
            if (ChargeDrainState==FIRESTORM_ON) {
                if (d.unstoppable) return false;
                if (d.wall) House->FirestormDefenseActivated=false;
                ChargeDrainState=CHARGING;
                IsReady=false;
                Control=Charge_Time(this)-(int)(Control.Value()/MO_Ratio(this));
                MO_Notify_Super(House,Class->HeapID,Class->Name(),CELL_NONE,false);
                return true;
            }
            if (ChargeDrainState!=READY || !IsReady || (d.cost<0 && House->Available_Money() < -d.cost)) return false;
            if (d.cost<0) House->Spend_Money(-d.cost);
            if (d.cost>0) House->Refund_Money(d.cost);
            ChargeDrainState=FIRESTORM_ON;
            int active=(int)(Charge_Time(this)*MO_Ratio(this)+0.5);
            Control=active>0?active:1;
            if (d.wall) House->FirestormDefenseActivated=true;
            if (getenv("MO_ACTION_LOG")) fprintf(stderr,"mo-drain f%d %s start %d\n",Frame,Class->Name(),active);
            MO_Notify_Super(House,Class->HeapID,Class->Name(),CELL_NONE,true);
            return true;
        }
    }''','apply the Ares ratio, price and unstoppable defense activation rules.')
    edit('Charge_Time(this) * Rule->ChargeToDrainRatio', 'Charge_Time(this) * MO_Ratio(this)',
         'measure the sidebar charge meter against each custom discharge time.')
    edit('ChargeDrainState = CHARGING;\n\t\t\t\t\t\tControl =',r'''ChargeDrainState = CHARGING;
                        IsReady=false;
                        if ((unsigned)Class->HeapID<MO_SW_MAX && moSW[Class->HeapID].wall)
                            House->FirestormDefenseActivated=false;
                        if (getenv("MO_ACTION_LOG")) fprintf(stderr,"mo-drain f%d %s end\n",Frame,Class->Name());
                        Control =''','turn off the defense at depletion and restart charging.')
    edit('bool SuperClass::Lose(void)\n{','''bool SuperClass::Lose(void)
{
    if (House && Class && (unsigned)Class->HeapID<MO_SW_MAX && moSW[Class->HeapID].wall)
        House->FirestormDefenseActivated=false;''','clear the active wall when the owner loses the grant.')
    edit('int count = Overpowerers.Count();\n\tif (count >= 3 ||','''extern bool MO_BatteryBoost(BuildingClass *);
    if (MO_BatteryBoost(this)) { IsOverpowered=true; return; }
    int count = Overpowerers.Count();
    if (count >= 3 ||''','let battery powers use the original secondary weapons on boosted defenses.','building')

    # A drop uses the stock piggyback locomotor, which serializes the
    # infantry's original locomotor and restores it after landing.
    old='static bool MO_Place(TechnoTypeClass *type,HouseClass *h,Cell center,int veteran,int radius)'
    edit(old,old[:-1]+',Cell *reserved=NULL,int prior=0)',
         'reserve distinct landing cells until each pod reaches the ground.')
    old='TechnoClass *t=(TechnoClass *)type->Create_One_Of(h);'
    edit(old,'''if (reserved) {
                    if (type->RTTI!=RTTI_INFANTRYTYPE && type->RTTI!=RTTI_UNITTYPE) continue;
                    int i=0;
                    while (i<prior && reserved[i]!=here) ++i;
                    if (i<prior) continue;
                }
                '''+old,'reject duplicate landing points within one drop.')
    old='if (!t->Unlimbo(point,DIR_N)) {'
    edit(old,r'''if (reserved) {
                    FootClass *passenger=(FootClass *)t;
                    if (veteran>=2) t->Veterancy.Set_Elite(true);
                    else if (veteran==1) t->Veterancy.Set_Veteran(true);
                    passenger->Link_DropPod();
                    passenger->Locomotion->Move_To(point);
                    if (t->IsInLimbo) {
                        if (getenv("MO_ACTION_LOG")) fprintf(stderr,"mo-pod blocked approach %d,%d\n",here.X,here.Y);
                        t->Delete_Me(); continue;
                    }
                    reserved[prior]=here;
                    if (getenv("MO_ACTION_LOG")) fprintf(stderr,"mo-pod f%d %s descent %d,%d height %d\n",
                        Frame,type->Name(),here.X,here.Y,(int)t->HeightAGL);
                    return true;
                }
                '''+old,'start the native ballistic descent rather than revealing troops immediately.')
    edit('int n=Scen->RandomNumber(pods.podMin,pods.podMax);',
         'Cell reserved[MO_LIST_MAX]; int delivered=0; int n=Scen->RandomNumber(pods.podMin,pods.podMax);',
         'allocate one landing set per reinforcement beacon.')
    edit('if (MO_Place(chosen,power->House,cell,pods.veteran,4)) ++placed;',
         'if (MO_Place(chosen,power->House,cell,pods.veteran,4,reserved,delivered)) { ++placed; ++delivered; }',
         'place automatic reinforcement beacons using the same pod path.')
    edit('int n=Scen->RandomNumber(d.podMin,d.podMax);',
         'Cell reserved[MO_LIST_MAX]; int n=Scen->RandomNumber(d.podMin,d.podMax);',
         'reserve cells for direct drop pod launches.')
    edit('if (MO_Place(type,sw->House,cell,d.veteran,4)) ++placed;',
         'if (MO_Place(type,sw->House,cell,d.veteran,4,reserved,placed)) ++placed;',
         'use the original landing sequence for stand-alone drops.')
    old='linked->HeightAGL = 0;\n\t\tcoord = linked->Position;'
    edit(old,'''linked->HeightAGL = 0;
        coord=DestinationCoord;''','land on the selected free cell after discrete descent steps.','droppod')
    old='linked->Enter_Idle_Mode();'
    edit(old,r'''if (getenv("MO_ACTION_LOG")) fprintf(stderr,"mo-pod f%d %s landed %d,%d height %d\n",
                Frame,linked->Techno_Type_Class()->Name(),coord.As_Cell().X,coord.As_Cell().Y,(int)linked->HeightAGL);
            '''+old,'trace real pod touchdown after the passenger resumes normal locomotion.','droppod')
    old='if (Frame % 3 == 0) {'
    edit(old,'if (Frame % 3 == 0 && weapon->WarheadPtr && weapon->Attack && weapon->Sound.Count()) {',
         'do not select a random report from an empty dummy weapon during descent.','droppod')
    old='new AnimClass(AnimTypes[AnimTypeClass::From_Name("SMOKEY")], smoke_coord);'
    edit(old,'''int smoke=AnimTypeClass::From_Name("SMOKEY");
                if (smoke>=0 && smoke<AnimTypes.Count()) new AnimClass(AnimTypes[smoke], smoke_coord);''',
         'allow a pod to travel without the optional stock smoke animation.','droppod')

    # Re-evaluate a moving victim during flight. Drop speed on final
    # approach so a fast seeker does not circle beyond its turn radius.
    old='Physics(coord, LinkedTo->PrimaryFacing.Current());'
    edit(old,'''if (ttype->IsHunterSeeker && LinkedTo->TarCom && (LinkedTo->TarCom->AbstractFlags&1)) {
            Coord victim=LinkedTo->TarCom->Center_Coord();
            DestinationCoord=victim;
            Coord planar=coord; planar.Z=victim.Z;
            int left=planar.Distance_To(victim);
            extern int MO_SeekApproach();
            if (left<MO_SeekApproach()) {
                FlightLevel=0;
                LinkedTo->PrimaryFacing.Set(Direction(coord,victim));
                if (CurrentSpeed>.35) CurrentSpeed=.35;
            }
        }
        '''+old,'track mobile targets during flight and begin a controlled terminal approach.','fly')
    edit('if (IsElevating && dist < CELL_LEPTON * 3) {','''extern int MO_SeekApproach();
    if (LinkedTo->TClass->IsHunterSeeker && dist<MO_SeekApproach()) FlightLevel=0;
    else if (IsElevating && dist < CELL_LEPTON * 3) {''',
        'respect the configured descent proximity while homing.','fly')
    old='static void MO_ReadRadii(CCINIClass &ini) {'
    edit(old,'''static int moDetonate=150,moApproach=700;
int MO_SeekApproach() { return moApproach; }
'''+old+'''
    moDetonate=ini.Get_Int("General","HunterSeekerDetonateProximity",moDetonate);
    moApproach=ini.Get_Int("General","HunterSeekerDescendProximity",moApproach);''',
        'read proximity limits from the expansion general rules.')
    edit('if (c.Distance_To(t)>256) {','''if (c.Distance_To(t)>moDetonate) {
        if (getenv("MO_SEEK_LOG") && Frame%60==0) fprintf(stderr,"mo-track %d %d,%d -> %d,%d distance %d height %d\\n",
            Frame,c.X,c.Y,t.X,t.Y,c.Distance_To(t),(int)u->HeightAGL);''','use the mod-specific detonation distance.')
    edit('int dmg=u->Strength+1;', '''u->Set_Height_AGL(0);
    int dmg=u->Strength+1;''','detonate the seeker payload near its ground target.')
