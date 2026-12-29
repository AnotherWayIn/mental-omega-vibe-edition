// SPDX-License-Identifier: GPL-3.0-or-later
// Diagnostic only. Query the same entries that a player sees after the
// queues have settled. Do not change the cap, the country or the sidebar.
static int RosterCheck(int frame) {
    auto *h=PlayerPtr;
    if (!h || !h->Class) return -1;
    int count=0;
    for (int tab=0;tab<4;tab++) {
        auto &strip=Map.Column[tab];
        for(int i=0;i<strip.BuildableCount;i++) {
            auto &entry=strip.Buildables[i];
            if(entry.BuildableType==RTTI_SPECIAL) continue;
            auto *t=Fetch_Techno_Type(entry.BuildableType,entry.BuildableID);
            if(!t) return -2;
            auto *factory=t->Who_Can_Build_Me(true,true,true,h);
            fprintf(stderr,"ROSTER %d %s tab=%d level=%d can=%d factory=%s limited=%d\n",
                frame,t->Name(),tab,t->Level,h->Can_Build(t,false,false),
                factory?factory->Class->Name():"-",int(h->FUN_0050B370(t)));
            ++count;
        }
    }
    fprintf(stderr,"ROSTER_END %d country=%s cap=%d entries=%d power=%d drain=%d\n",
            frame,h->Class->Name(),h->Control.TechLevel,count,h->Power,h->Power_Drain());
    return count;
}
