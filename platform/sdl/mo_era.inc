// SPDX-License-Identifier: GPL-3.0-or-later
// A year is a visual shorthand for a level in the loaded rule set.
// Never tie unit availability to the rendered label.
struct Era { const char16_t *name,*note; };
static Era eraInfo(int level,int mode) {
    static constexpr Era choices[]={
        {u"Infantry",u"Infantry, refineries and basic defences"},
        {u"Armour",u"War factories and ground vehicles"},
        {u"Naval warfare",u"Shipyards and basic warships on water maps"},
        {u"Air power",u"Radar, airfields and early aircraft"},
        {u"Specialists",u"Elite infantry and advanced defences"},
        {u"Expansion",u"Mobile construction and power upgrades"},
        {u"Research",u"Technology centres and advanced units"},
        {u"Prototypes",u"Heavy vehicles and experimental units"},
        {u"Full tech tree",u"No tech limit. Other match rules apply."},
    };
    Era era=choices[level-2];
    if (mode==12 && level==4) era.note=u"Shipyards and amphibious landings.";
    if (mode==5) era={u"Starting army",level==10?u"All starting units. Centurion included.":u"Caps starting units. Centurion included."};
    if (mode==7) era={u"Infantry only",level==10?u"All infantry and base upgrades.":u"Caps infantry and base upgrades."};
    if (mode==9 && (level==2 || level==6)) era.note=level==2?u"Infantry and refineries. No defences.":u"Elite infantry. No defences.";
    if ((mode==15 || mode==16) && level==2) era.note=u"Basic infantry and defences. No refineries.";
    return era;
}
static Text eraYear(int level) {
    return mo_era::year(level)?numeral(mo_era::year(level)):Text(u"All");
}
Text setupHelp(const C &help) {
    if (!setup) return str(help.text);
    if (auto *s=observerSlot(); s && hit(s->x,s->y,s->w,s->h)) return observerHint();
    if (const auto *accept=find(1439); accept && hit(accept->x,accept->y,accept->w,accept->h)) {
        if (lobby.accepted && !accept->enabled) return u"You’re ready. The host starts the match.";
        if (acceptedOnce && !lobby.accepted) return u"Review the updated match settings, then accept again.";
    }
    const int local=mo_tech_era();
    if (!local || missionMode) return str(help.text);
    const int level=std::abs(local);
    if (auto *s=find(1690); s && level<10 && hit(s->x,s->y,s->w,s->h))
        return u"Superweapons need full tech. At L9 this option allows Foehn Blast Trenches.";
    if (!hit(mo_era::x,mo_era::y,mo_era::w,mo_era::h)) return str(help.text);
    if (local<0) return u"The host sets the tech limit for every player, including the AI.";
    const int point=mo_era::target(pointer_x-originX,pointer_y-originY);
    const int preview=mo_era::change(level,point);
    if (preview<mo_era_minimum()) return u"Islands requires L4 or higher so every faction can build a shipyard.";
    if (preview==level) return u"Use the arrows or select a mark to set the tech limit for all players.";
    const Era destination=eraInfo(preview,mo_era_mode());
    return u"Click to set "+eraYear(preview)+u"  ·  L"+numeral(preview)+u"  ·  "+destination.name+
           u"     "+(find(1416) ? u"Guests must accept again." : destination.note);
}
void eraControl() {
    if (!setup) return;
    int local=mo_tech_era();
    if (!local && !missionMode) return;
    constexpr int x=mo_era::x,y=mo_era::y,w=mo_era::w;
    bool locked=missionMode || local<0;
    int level=missionMode?10:std::clamp(std::abs(local),2,10);
    const int minimum=mo_era_minimum();
    int point=locked ? 0 : mo_era::target(pointer_x-originX,pointer_y-originY);
    panel(x,y,w,mo_era::h);
    label(u"TECH ERA",x+10,y+6,100,17,9.7,violet,MO_TRACK);
    if (locked) icon(u"lock.fill",x+w-24,y+9,12,12,muted);
    else label(u"L"+numeral(level),x+w-47,y+6,36,17,10.5,muted,MO_CODE,2);
    if (missionMode) {
        icon(u"scope",x+59,y+39,36,36,violet);
        label(u"Mission tech",x+7,y+88,w-14,24,14,white,MO_HEADING,1);
        label(u"The mission sets the tech tree.",x+12,y+116,w-24,38,11,muted,MO_MEDIUM,1,2);
        return;
    }
    for(int i=0;i<2 && !locked;i++) {
        int action=i?mo_era::next:mo_era::previous;
        int destination=mo_era::change(level,action);
        bool disabled=destination==level || destination<minimum, focus=!disabled && point==action;
        int bx=i?x+w-35:x+7;
        fill(bx,y+30,28,36,focus?0x493449:0x26263c,disabled?95:238);
        border(bx,y+30,28,36,focus?amber:edge,disabled?75:200);
        icon(i?u"chevron.right":u"chevron.left",bx+9,y+41,10,14,disabled?0x67677d:focus?amber:white);
    }
    label(eraYear(level),x+38,y+25,w-76,45,24,white,MO_HEADING,1);
    // The card always describes the applied limit, including immediately
    // after an arrow click. Only direct mark hovers light another mark.
    // setupHelp describes what clicking the hovered control would change.
    const int target=point>=minimum?point:level;
    const Era era=eraInfo(level,mo_era_mode());
    for(int j=2;j<=10;++j) {
        int left=mo_era::track+mo_era::step*(j-2);
        int col=j<minimum?0x3c384f:j==level?amber:target==j?white:j<level?violet:0x504d6a;
        int ht=j<minimum?2:j==level?12:target==j?9:5;
        fill(left,y+84-ht*.5f,12,ht,col);
    }
    label(era.name,x+7,y+98,w-14,21,13,white,MO_HEADING,1);
    label(era.note,x+9,y+120,w-18,43,10.8,muted,MO_MEDIUM,1,3);
    if(locked) label(u"Host L"+numeral(level),x+w-81,y+6,48,17,10.4,muted,MO_MEDIUM,2);
}
