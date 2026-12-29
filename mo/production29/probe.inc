// SPDX-License-Identifier: GPL-3.0-or-later
#include "factory.h"
#include "mouse.h"
#include "sidebar.h"
#include "conquer.h"
#include "globals.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
struct ProductionClick: SidebarClass::StripClass::SelectClass {
    void click(SidebarClass::StripClass &strip,int index) {
        Set_Owner(strip,index-strip.TopIndex*2);
        KeyNumType key=(KeyNumType)0;
        Action(LEFTPRESS,key,0);
    }
};

static bool site(BuildingTypeClass const *b, Cell &pos) {
    if (b->PowersUpBuilding[0]) {
        for(int i=0;i<PlayerPtr->Buildings.Count();i++) {
            auto *host=PlayerPtr->Buildings[i];
            if(!host->IsInLimbo && host->Can_Upgrade(b,PlayerPtr)) {
                pos=host->PositionCoord.As_Cell();return true;
            }
        }
        return false;
    }
    Cell home=PlayerPtr->Buildings[0]->Center_Coord().As_Cell();
    for(int d=0;d<=42;d++) for(int y=-d;y<=d;y++) for(int x=-d;x<=d;x++) {
        if(abs(x)!=d && abs(y)!=d) continue;
        Cell p(home.X+x,home.Y+y);
        if(!Map.In_Radar(p)) continue;
        bool block=false;
        for(int i=0;i<PlayerPtr->Buildings.Count();i++) {
            auto *host=PlayerPtr->Buildings[i];
            if(host->Class->ToBuild!=RTTI_INFANTRYTYPE && host->Class->ToBuild!=RTTI_UNITTYPE) continue;
            auto a=host->PositionCoord.As_Cell();
            if(x+home.X+b->Width()>=a.X-1 && x+home.X<=a.X+host->Class->Width()+1 &&
                y+home.Y+b->Height()>=a.Y-1 && y+home.Y<=a.Y+host->Class->Height()+1) {block=true;break;}
        }
        if(block) continue;
        if(!b->Legal_Placement(p,PlayerPtr)) continue;
        if(!Map.Passes_Proximity_Check(b,(HousesType)PlayerPtr->HeapID,b->Occupy_List(true),p)) continue;
        if(!Map.Passes_Shroud_Check(b,(HousesType)PlayerPtr->HeapID,b->Occupy_List(true),p)) continue;
        pos=p; return true;
    }
    return false;
}
static int Audit(int frame) {
    static TechnoTypeClass const *tested[1024], *pending;
    static int total, since, pause, price, cost;
    auto *h=PlayerPtr;
    if (!h || !h->Buildings.Count()) return -1;
    if(frame==120) Map.Reveal_The_Map(h);
    static bool secondBarracks=false,blocked=false;
    if (frame==2300) {
        for(int i=0;i<::Buildings.Count();++i) {
            auto *lab=::Buildings[i];
            if(lab && lab->Class->SecretLab && lab->House!=h && !lab->IsInLimbo) {
                bool acquired=lab->Captured(h,false);
                auto *reward=lab->FUN_00459840();
                fprintf(stderr,"LAB captured=%d reward=%s\n",acquired,reward?reward->Name():"none");
                break;
            }
        }
    }
    if (frame<pause) return 0;
    static int waiting=-1,finished,elapsed,charged;
    if(waiting!=-1) {
        // Let the actual sidebar emit PLACE and the normal game event loop deliver it.
        TechnoClass *arrived=nullptr;
        for(int i=0;i<Technos.Count();++i)
            if(Technos[i] && Technos[i]->ID==waiting) {arrived=Technos[i];break;}
        if(arrived && arrived->IsInLimbo && frame-finished<80) return 0;
        bool ok=arrived && !arrived->IsInLimbo && arrived->House==h && arrived->Techno_Type_Class()==pending;
        fprintf(stderr,"RESULT %s %s tick=%d time=%d price=%d paid=%d cashdiff=%d pos=%d,%d\n",
            pending->Name(),ok?"ok":"exit",frame,elapsed,cost,charged,price-h->Available_Money(),
            ok?arrived->Get_Cell().X:0,ok?arrived->Get_Cell().Y:0);
        if(ok) {
            arrived->Transmit_Message(RADIO_OVER_OUT);
            arrived->Delete_Me();
        }
        waiting=-1;pending=nullptr;pause=frame+12;
        return ok?1:-3;
    }
    if (pending) {
        auto *t=pending;
        auto kind=t->Fetch_RTTI();
        int id=t->Fetch_Heap_ID();
        auto *b=kind==RTTI_BUILDINGTYPE?(BuildingTypeClass const *)t:nullptr;
        auto *f=h->Fetch_Factory(kind,t->Naval,b?b->BuildCat:0);
        if (!f && frame-since<24) return 0;
        if(!f || !f->Get_Object() || f->Get_Object()->Techno_Type_Class()!=t) {
            fprintf(stderr,"FAIL %s queue tick=%d\n",t->Name(),frame);
            pending=nullptr; return -2;
        }
        auto *unit=f->Get_Object();
        const int saved=Frame, before=h->Available_Money();
        while(!f->Has_Completed() && Frame-saved<50000) { ++Frame; f->AI(); }
        int duration=Frame-saved;
        Frame=saved;
        Cell pos=CELL_NONE;
        bool ready=f->Has_Completed();
        bool legal=!b || site(b,pos);
        int paid=before-h->Available_Money();
        if (ready && !b) {
            waiting=unit->ID;finished=frame;elapsed=duration;charged=paid;
            return 0;
        }
        bool activated=!b;
        if(ready && b && legal) {
            auto &strip=Map.Column[SidebarClass::GetObjectTabIdx(kind,id,false)];
            for(int i=0;i<strip.BuildableCount;i++) if(strip.Buildables[i].Factory==f) {
                strip.TopIndex=i/2;
                ProductionClick button;
                button.click(strip,i);
                strip.TopIndex=0;
                activated=Map.PendingObjectPtr==unit;
                break;
            }
        }
        if(!activated) fprintf(stderr,"INACTIVE %s tick=%d\n",t->Name(),frame);
        bool placed=ready && legal && h->Place_Object(unit->Fetch_RTTI(),id,t->Naval,pos);
        const char *status=!ready?"stalled":!legal?"site":!placed?"exit":"ok";
        if (placed && b && b->PowersUpBuilding[0]) {
            auto *host=Map[pos].Cell_Building(); bool exists=false;
            if(host) for(int k=0;k<3;k++) if(host->Upgrades[k]==b) exists=true;
            if(!exists) status="not_installed";
        }
        if(!placed && h->Fetch_Factory(kind,t->Naval,b?b->BuildCat:0))
            h->Abandon_Production(kind,id,t->Naval,true);
        fprintf(stderr,"RESULT %s %s tick=%d time=%d price=%d paid=%d cashdiff=%d pos=%d,%d\n",
            t->Name(),status,frame,duration,cost,paid,price-h->Available_Money(),pos.X,pos.Y);
        pending=nullptr;
        pause=frame+(b?14:12);
        return 1;
    }
    if(h->Available_Money()<50000) h->Refund_Money(100000);
    for(int tab=0;tab<4;tab++) {
        auto &strip=Map.Column[tab];
        for(int i=0;i<strip.BuildableCount;i++) {
            auto &entry=strip.Buildables[i];
            if(entry.BuildableType==RTTI_SPECIAL) continue;
            auto *t=Fetch_Techno_Type(entry.BuildableType,entry.BuildableID);
            if(t && !stricmp(t->Name(),"FABARR_B") && !secondBarracks && h->FUN_0050B370(t) && !blocked) {
                blocked=true;
                fprintf(stderr,"BLOCKED %s tick=%d\n",t->Name(),frame);
            }
            if(!t || !t->Who_Can_Build_Me(true,true,true,h) || h->Can_Build(t,false,false)==-1 || h->FUN_0050B370(t)) continue;
            int n=0; while(n<total && tested[n]!=t) ++n;
            if(n<total) {
                if(blocked && !secondBarracks && !stricmp(t->Name(),"FABARR")) secondBarracks=true;
                else continue;
            }
            // Exercise the turbine using only the depot route in the US test.
            if(!stricmp(h->Class->Name(),"UnitedStates") && !stricmp(t->Name(),"GAAIRC") && frame<550) {
                bool turbine=false;
                for(int j=0;j<total;j++) if(!stricmp(tested[j]->Name(),"GAPOWRUP")) turbine=true;
                if(!turbine) continue;
            }
            auto *producer=t->Who_Can_Build_Me(false,true,true,h);
            if(producer && t->Fetch_RTTI()==RTTI_UNITTYPE && !t->Naval && (producer->Get_Mission()==MISSION_UNLOAD || producer->MissionQueue==MISSION_UNLOAD)) continue;
            tested[total++]=pending=t;
            price=h->Available_Money(); cost=t->Cost_Of(h); since=frame;
            fprintf(stderr,"CLICK %s tab=%d tick=%d factory=%s country=%s can=%d\n",t->Name(),tab,frame,
                t->Who_Can_Build_Me(true,true,true,h)->Class->Name(),h->Class->Name(),h->Can_Build(t,false,false));
            Map.SetTab(tab);
            strip.TopIndex=i/2;
            ProductionClick button;
            button.click(strip,i);
            strip.TopIndex=0;
            return 1;
        }
    }
    if(frame==3500) {
        fprintf(stderr,"INVENTORY country=%s tested=%d\n",h->Class->Name(),total);
        for(int n=0;n<ObjectTypeClass::ObjectTypes.Count();n++) {
            auto *object=ObjectTypeClass::ObjectTypes[n]; if(!object) continue;
            auto kind=object->Fetch_RTTI();
            if(kind!=RTTI_BUILDINGTYPE && kind!=RTTI_UNITTYPE && kind!=RTTI_AIRCRAFTTYPE && kind!=RTTI_INFANTRYTYPE) continue;
            auto *t=(TechnoTypeClass *)object;
            if(t->Level<0 || t->Level>10) continue;
            bool seen=false;
            for(int i=0;i<total;i++) if(tested[i]==t) seen=true;
            if(!seen && h->Can_Build(t,false,false)>0 && t->Who_Can_Build_Me(true,true,true,h) && !h->FUN_0050B370(t))
                fprintf(stderr,"MISSED %s\n",t->Name());
        }
    }
    if(frame%60==0) fprintf(stderr,"idle %d total=%d power=%d drain=%d\n",frame,total,h->Power,h->Power_Drain());
    return 0;
}
