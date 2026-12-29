# SPDX-License-Identifier: GPL-3.0-or-later
"""Native delivery targeting and payload timing. Apply after powers and cannon."""
def integrate(change):
    def patch(old,new,why):
        change('src/super.cpp',old,new,why)
    patch('bool water, randomOnly;', '''bool water, randomOnly;
    bool noAI,noPlayer,atSource;
    char recipient[32];''', 'track the issuer, owner and delivery placement separately.')
    patch('def.delivery=!stricmp(text,"UnitDelivery");','''def.delivery=!stricmp(text,"UnitDelivery");
            if (def.delivery) def.delay=20;''','default the Ares unit delivery timer to twenty simulation frames.')
    marker='def.delay=ini.Get_Int(key,"SW.Deferment",def.delay);'
    patch(marker,marker+'''
        def.noAI=!ini.Get_Bool(key,"SW.AllowAI",!def.noAI);
        def.noPlayer=!ini.Get_Bool(key,"SW.AllowPlayer",!def.noPlayer);
        MO_List(ini,key,"Deliver.Owner",def.recipient,sizeof def.recipient);
        if (ini.Get_String(key,"SW.AITargeting","",text,sizeof text)) def.atSource=!stricmp(text,"Self");''',
        'read ownership and automatic source selection from rules or the mission override.')
    patch('return (!d.required[0] || MO_Country(h,d.required)) &&',
        '''if (d.delivery && (h->Is_Human_Player()?d.noPlayer:d.noAI)) return false;
    return (!d.required[0] || MO_Country(h,d.required)) &&''',
        'respect the player and AI restrictions on delivery powers.')
    marker='static bool MO_Deliver(SuperClass *power,Cell const &cell) {\n    if (!MO_CanDeliver(power,cell)) return false;'
    patch(marker,'''static HouseClass *MO_Recipient(SuperClass *sw) {
    char const *who=moSW[sw->Class->HeapID].recipient;
    if (!*who || !stricmp(who,"invoker")) return sw->House;
    for (int i=0;i<Houses.Count();++i) {
        HouseClass *h=Houses[i];
        if (h && h->Class && (!stricmp(h->Class->Name(),who) ||
            (!stricmp(who,"civilian") && h->Class->IsMultiplayPassive))) return h;
    }
    return NULL;
}
static bool MO_DeliveryReady(SuperClass *sw,Cell cell) {
    MOSuperDefinition const &d=moSW[sw->Class->HeapID];
    TechnoTypeClass *cargo[MO_LIST_MAX];
    int count=MO_Payload(d.payload,cargo);
    HouseClass *dest=MO_Recipient(sw);
    if (!dest) return false;
    if (!count) return !d.payload[0] && d.cost>0;
    if (count!=1 || cargo[0]->RTTI!=RTTI_BUILDINGTYPE) return true;
    return !Map[cell].Cell_Occupier() && !Map[cell].Cell_Bridge_Occupier() &&
           cargo[0]->Legal_Placement(cell,dest);
}
static bool MO_Deliver(SuperClass *power,Cell const &cell,bool delayed=false) {
    HouseClass *dest=MO_Recipient(power);
    if (!dest || !Map.In_Radar(cell)) return false;
    if (!moSW[power->Class->HeapID].payload[0] && moSW[power->Class->HeapID].cost>0) return true;''',
      'validate the recipient and launch site before payment, preserving delayed locations across lost grants.')
    for old in ['MO_Place(chosen,power->House,cell,','MO_Place(type,power->House,cell,']:
        patch(old,old.replace('power->House','dest'),'assign each passenger to the requested house.')
    patch('MO_ShotsUsed(power)+(placed!=0)','MO_ShotsUsed(power)+(!delayed && placed!=0)',
          'log the committed shot without counting a delayed payload twice.')
    patch('else if (d.delivery) ok=MO_Deliver(sw,cell);',
          'else if (d.delivery) ok=d.delay>0?MO_DeliveryReady(sw,cell):MO_Deliver(sw,cell);',
          'check delayed placement independently of eventual arrival.')
    patch('d.delay>0 && (d.generic || d.pulse)','d.delay>0 && (d.generic || d.pulse || d.delivery)',
          'store the arrival tick and target in the existing saved superweapon.')
    patch('sw->unused_61==0xb7 && (d.generic || d.pulse)','sw->unused_61==0xb7 && (d.generic || d.pulse || d.delivery)',
          'process pending deliveries after reload and after consuming a final shot.')
    patch('else MO_Cannon(sw,sw->ChronoMapCoords,true);',r'''else if (d.delivery) {
                if (getenv("MO_ACTION_LOG")) fprintf(stderr,"mo-arrival f%d %s\n",Frame,sw->Class->Name());
                MO_Deliver(sw,sw->ChronoMapCoords,true);
            } else MO_Cannon(sw,sw->ChronoMapCoords,true);''','deploy only when the scheduled delay expires.')
    patch('else if (d.para || d.pod) {','else if (d.para || d.pod || (d.delivery && d.atSource)) {',
          'issue self-targeted delivery orders from operational source buildings.')
    marker='IsReady = true;\n\t\t\t\tif (player) {'
    patch(marker,'''IsReady = true;
                if ((unsigned)Class->HeapID<MO_SW_MAX && moSW[Class->HeapID].delivery &&
                    moSW[Class->HeapID].automatic && moSW[Class->HeapID].atSource) {
                    MO_PowerTick(this);
                    if (!IsReady) return true;
                }
                if (player) {''','let one-shot beacons fire on the charge completion tick before the marker expires.')
    # Damage on a marker's final animation frame can remove the source in
    # the same tick as charge completion, before the house checks powers.
    marker='extern Cell DAT_00B0C038[9];'
    patch(marker,r'''void MO_BeaconTick(BuildingClass *b) {
    if (!b || !b->Class || !b->House || !b->Class->IsInsignificant || b->Class->IsSelectable) return;
    int id=b->Class->SuperWeapon;
    if ((unsigned)id>=MO_SW_MAX || id>=b->House->SuperWeapon.Count()) return;
    MOSuperDefinition const &d=moSW[id];
    if (!d.delivery || !d.automatic || !d.atSource) return;
    SuperClass *sw=b->House->SuperWeapon[id];
    if (getenv("MO_DELIVERY_LOG") && sw)
        fprintf(stderr,"mo-marker f%d %s hp %d charge %d\n",Frame,b->Class->Name(),b->Strength,sw->Control.Value());
    if (!sw || !sw->IsPresent || sw->IsSuspended || !sw->Control.Is_Active() ||
        sw->Control.Value()!=0 || sw->unused_61==0xb7 || !MO_Usable(b,b->House)) return;
    sw->IsReady=true;
    sw->Discharged(false,b->Center_Coord().As_Cell());
}

'''+marker,'fire a fully charged automatic delivery before its marker is removed on the same tick.')
    marker='void BuildingClass::AI(void)\n{'
    change('src/building.cpp',marker,marker+'''
    extern void MO_BeaconTick(BuildingClass *);
    if (Class && Class->IsInsignificant) MO_BeaconTick(this);''',
      'process automatic marker expiry before applying its self-destruct animation damage.')
