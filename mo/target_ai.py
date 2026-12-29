# SPDX-License-Identifier: GPL-3.0-or-later
"""Route support weapons to the native AI target selector named by the INI."""
def integrate(change):
    def patch(old,new,why,unit='super'):
        change('src/'+unit+'.cpp',old,new,why)
    marker="bool noAI,noPlayer,atSource;"
    patch(marker,marker+'''
    char targetAI[40],aiHouse[40];''','preserve manual, automatic and computer-controlled targeting modes separately.')
    marker='if (ini.Get_String(key,"SW.AITargeting","",text,sizeof text)) def.atSource=!stricmp(text,"Self");'
    patch(marker,marker+'''
        if (ini.Is_Present(key,"SW.AITargeting"))
            ini.Get_String(key,"SW.AITargeting","",def.targetAI,sizeof def.targetAI);
        MO_List(ini,key,"SW.AIRequiresHouse",def.aiHouse,sizeof def.aiHouse);''',
        'honor scenario overrides to the computer targeting strategy.')
    marker='extern Cell DAT_00B0C038[9];'
    patch(marker,'''int MO_TargetMode(SuperClass const *sw) {
    if (!sw || !sw->Class || (unsigned)sw->Class->HeapID>=MO_SW_MAX) return 0;
    MOSuperDefinition const &d=moSW[sw->Class->HeapID];
    if (d.automatic || d.noAI || !stricmp(d.targetAI,"None")) return 1;
    if (d.generic && !stricmp(d.targetAI,"GeneticMutator"))
        return !stricmp(d.aiHouse,"owner") ? 3 : 2;
    if (d.hunter && !stricmp(d.targetAI,"HunterSeeker")) return 4;
    return 0;
}

'''+marker,'select the requested AI without changing the superweapon type used by the sidebar.')
    marker='if (super != NULL && super->IsReady) {\n\t\t\t\tswitch (super->Class->Type) {'
    patch(marker,'''if (super != NULL && super->IsReady) {
                extern int MO_TargetMode(SuperClass const *);
                int mode=MO_TargetMode(super);
                if (mode) {
                    if (mode==1 || !super->IsPresent || !super->CanFire()) continue;
                    if (mode==4) super->Discharged(false,CELL_NONE);
                    else Fire_GenMutator(super);
                    continue;
                }
                switch (super->Class->Type) {''','route enemy cluster attacks through ordinary launch checks and triggered events.','house')
    marker='void HouseClass::Fire_GenMutator(SuperClass * super)\n{'
    patch(marker,marker+'''
    extern int MO_TargetMode(SuperClass const *);
    bool friendly=MO_TargetMode(super)==3;''',
          'distinguish owner-only support from offensive infantry targeting.','house')
    marker='if (!Is_Ally(object)) {\n\t\t\t\t\t\t\tif (!object->In_Air()) {'
    patch(marker,'''if (friendly ? object->Owner()==HeapID : !Is_Ally(object)) {
                            if (!object->In_Air()) {''','choose an allied concentration for powers that require owner infantry.','house')
