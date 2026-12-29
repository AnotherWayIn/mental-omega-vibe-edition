# SPDX-License-Identifier: GPL-3.0-or-later
"""Respect the fourth faction's base planning and attack team rules."""


def integrate(change):
    house='src/house.cpp'
    # MultiSide is one-based, while the country side is zero-based. A
    # fourth-side team must never fall through as a universal team. Filter
    # at the trigger, leaving captures, tech sharing and neutral grants alone.
    marker='if (TechLevelNeeded > house->Control.TechLevel) {'
    change('src/aitrig.cpp',marker,'''if (MultiSide==4 && (Session.Type==GAME_SKIRMISH || Session.Type==GAME_IPX) &&
        house->Class->Side!=3) return false;

    '''+marker,
           'reserve fourth-side AI teams for Foehn in native multiplayer and skirmishes.')
    marker='BuildingTypeClass const * choice;\n\t\t\tif (ActLike == 0) {\n\t\t\t\tchoice = Rule->GDIPowerPlant;'
    change(house,marker,'''BuildingTypeClass const * choice;
            if (Class->Side==3 && (Session.Type==GAME_SKIRMISH || Session.Type==GAME_IPX)) {
                // Apply the same ownership and side filters as the first plant.
                choice=static_cast<BuildingTypeClass const *>(FirstBuildableFromArray(Rule->BuildPower));
                if (!choice || choice->Level>Control.TechLevel) return(TICKS_PER_SECOND);
            } else if (ActLike == 0) {
                choice = Rule->GDIPowerPlant;''',
           'expand a Foehn base with its own power plant instead of requesting Soviet power.')
    # Keep the engine's serialized rules layout intact. General runs for
    # the base rules and then the overlays for the selected multiplayer mode.
    marker='bool RulesClass::General(CCINIClass const & ini)\n{'
    change('src/rules.cpp',marker,'''static int moFourthDefences[3]={-1,-1,-1};
static char moFourthTypes[256]={};
void MO_FourthDefenceOptions(TypeList<BuildingTypeClass const *> &types)
{
    // Resolve against the live registry; do not retain pointers across a
    // new scenario or a save restore, and never create missing unit types.
    char names[sizeof moFourthTypes];
    if (!moFourthTypes[0] && RuleINI)
        RuleINI->Get_String("FourthSide","AI.BaseDefenses","",moFourthTypes,sizeof moFourthTypes);
    memcpy(names,moFourthTypes,sizeof names);
    char *next=names;
    while (next && *next) {
        char *name=next;
        next=strchr(next,',');
        if (next) *next++=0;
        int id=BuildingTypeClass::From_Name(name);
        if (id>=0 && id<BuildingTypes.Count()) types.Add(BuildingTypes[id]);
    }
}
int MO_FourthDefences(int difficulty,int fallback)
{
    if (unsigned(difficulty)>=3) return 0;
    int value=moFourthDefences[difficulty];
    return value<0 ? fallback : value;
}
'''+marker+'''
    if (&ini==RuleINI) {
        for (int &v:moFourthDefences) v=-1;
        moFourthTypes[0]=0;
    }
    if (ini.Is_Present("FourthSide","AI.BaseDefenses"))
        ini.Get_String("FourthSide","AI.BaseDefenses","",moFourthTypes,sizeof moFourthTypes);
    if (ini.Is_Present("FourthSide","AI.BaseDefenseCounts")) {
        TypeList<int> values=ini.Get_IntList("FourthSide","AI.BaseDefenseCounts",TypeList<int>());
        if (values.Count()==3) for (int i=0;i<3;i++)
            if (values[i]>=0 && values[i]<=256) moFourthDefences[i]=values[i];
    }''','load the fourth side defence counts, including the No Defenses mode override.')
    marker='ThirdBaseDefenseCounts.Load(stream);'
    change('src/rules.cpp',marker,marker+'''
    // A match played since the save may have different Foehn limits.
    // Every shipped mode and map uses the same counts as the serialized
    // third side. Use those saved values for plans still to be created.
    for (int &value : moFourthDefences) value = -1;''',
           'restore Foehn defence slots after loading an early save across game modes.')
    marker='defenses = Rule->ThirdBaseDefenseCounts[Difficulty];'
    change(house,marker,marker+'''
    } else if (side==3 && (Session.Type==GAME_SKIRMISH || Session.Type==GAME_IPX)) {
        extern int MO_FourthDefences(int,int);
        defenses=MO_FourthDefences(Difficulty,Rule->ThirdBaseDefenseCounts[Difficulty]);''',
           'give Foehn the defence slots defined by its own multiplayer rules and difficulty.')
    marker='TypeList<BuildingTypeClass const *> * list;\n\tif (Class->Side == 0) {\n\t\tlist = &Rule->AlliedBaseDefenses;'
    change(house,marker,'''TypeList<BuildingTypeClass const *> * list;
    TypeList<BuildingTypeClass const *> fourth;
    if (Class->Side==3 && (Session.Type==GAME_SKIRMISH || Session.Type==GAME_IPX)) {
        extern void MO_FourthDefenceOptions(TypeList<BuildingTypeClass const *> &);
        MO_FourthDefenceOptions(fourth);
        list=&fourth;
    } else if (Class->Side == 0) {
        list = &Rule->AlliedBaseDefenses;''',
           'use fourth-side defences for air, armour and infantry threats.')
