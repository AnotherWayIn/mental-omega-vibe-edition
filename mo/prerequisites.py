# SPDX-License-Identifier: GPL-3.0-or-later
"""Layer the campaign's additional and redefined building groups over groups.py.

The base roster's 22 IDs are stable. The extra conditions are rebuilt from
the same INIs on load, so earlier saves where new tokens were skipped still
respect the mission's rules. No object or save layouts are extended.
"""
from groups import groups


CODE = r'''
struct MOCampaignGroup {
    char name[32];
    int stock, count, members[32];
};
struct MORequirement {
    char type[32];
    int positive[16], need, negative[16], deny;
};
static MOCampaignGroup moCampaignGroups[64];
static MORequirement moRequirements[256];
static int moGroupCount, moRuleCount;

static int MO_FindGroup(char const *name) {
    for (int i=0;i<moGroupCount;++i)
        if (!stricmp(moCampaignGroups[i].name,name)) return i;
    return -1;
}
static void MO_ReadPrerequisites(CCINIClass &ini) {
    ini.Reset();
    // The base groups are already compiled into both player and AI checks.
    static struct { char const *name,*list; } const base[]={@BASE@};
    auto *section=ini.Find_Section("GenericPrerequisites");
    if (section) {
        for (auto *e=section->EntryList.First();e && e->Is_Valid();e=e->Next()) {
            if (!e->Entry || !e->Value || strlen(e->Entry)>=sizeof moCampaignGroups[0].name) continue;
            int stock=0;
            for (int b=0;b<int(sizeof base/sizeof *base);++b) {
                if (stricmp(e->Entry,base[b].name)) continue;
                stock=-100-b;
                if (!stricmp(e->Value,base[b].list)) stock=1;
                break;
            }
            if (stock==1) continue;
            int index=MO_FindGroup(e->Entry);
            if (index<0) {
                if (moGroupCount>=int(sizeof moCampaignGroups/sizeof *moCampaignGroups)) continue;
                index=moGroupCount++;
            }
            MOCampaignGroup &g=moCampaignGroups[index];
            strcpy(g.name,e->Entry);
            g.stock=stock; g.count=0;
            char members[512]={};
            ini.Get_String(section->Section,e->Entry,"",members,sizeof members);
            char *cursor=members;
            while (char *member=MO_Token(cursor)) {
                int id=BuildingTypeClass::From_Name(member);
                if (id>=0 && g.count<int(sizeof g.members/sizeof *g.members)) g.members[g.count++]=id;
            }
            if (getenv("MO_PREREQUISITE_LOG"))
                fprintf(stderr,"mo-prerequisite group %s stock %d alternatives %d\n",g.name,g.stock,g.count);
        }
    }
    // Keep map-only positive requirements separate from the built-in list.
    // A negative list applies even if the player owns a prerequisite override.
    for (auto *s=ini.SectionList.First();s && s->Is_Valid();s=s->Next()) {
        if (!s->Section || strlen(s->Section)>=sizeof moRequirements[0].type) continue;
        bool positive=moGroupCount && ini.Is_Present(s->Section,"Prerequisite");
        bool negative=ini.Is_Present(s->Section,"Prerequisite.Negative");
        if (!positive && !negative) continue;
        int j=0;
        while (j<moRuleCount && stricmp(moRequirements[j].type,s->Section)) ++j;
        if (j>=int(sizeof moRequirements/sizeof *moRequirements)) continue;
        MORequirement &rule=moRequirements[j];
        if (j==moRuleCount) rule={};
        char list[512]={};
        if (positive) {
            ini.Get_String(s->Section,"Prerequisite","",list,sizeof list);
            char *items=list;
            rule.need=0;
            while (char *item=MO_Token(items)) {
                int group=MO_FindGroup(item);
                if (group>=0 && !moCampaignGroups[group].stock && rule.need<16) rule.positive[rule.need++]=group;
            }
        }
        if (negative) {
            ini.Get_String(s->Section,"Prerequisite.Negative","",list,sizeof list);
            char *denied=list;
            rule.deny=0;
            while (char *token=MO_Token(denied)) {
                int id=BuildingTypeClass::From_Name(token);
                if (id>=0 && rule.deny<16) rule.negative[rule.deny++]=id;
            }
        }
        if (j==moRuleCount && (rule.need || rule.deny)) {
            strcpy(rule.type,s->Section);
            ++moRuleCount;
            if (getenv("MO_PREREQUISITE_LOG"))
                fprintf(stderr,"mo-prerequisite %s groups %d negative %d\n",rule.type,rule.need,rule.deny);
        }
    }
    ini.Reset();
}

using MOPreList=DynamicVectorClass<BuildingTypeClass const *>;
static bool MO_GroupMember(HouseClass const *house,int index,MOPreList *owned,int count) {
    MOCampaignGroup const &g=moCampaignGroups[index];
    for (int i=0;i<g.count;++i) {
        int id=g.members[i];
        if (!owned) {
            if (house->ABQuantity.Value(id)>0) return true;
        } else {
            for (int k=0;k<count;++k) if ((*owned)[k]==BuildingTypes[id]) return true;
        }
    }
    return false;
}

// Return -1 for a stock group with no map override.
int MO_ReplacedGroup(HouseClass const *house,int id,MOPreList *owned,int count) {
    for (int i=0;i<moGroupCount;++i)
        if (moCampaignGroups[i].stock==id) return MO_GroupMember(house,i,owned,count)?1:0;
    return -1;
}
bool MO_AdditionalPrerequisites(HouseClass const *house,TechnoTypeClass const *type,
                                bool checkGroups,MOPreList *owned,int count) {
    for (int i=0;i<moRuleCount;++i) {
        MORequirement const &r=moRequirements[i];
        if (stricmp(r.type,type->Name())) continue;
        if (checkGroups) {
            for (int j=0;j<r.need;++j)
                if (!MO_GroupMember(house,r.positive[j],owned,count)) return false;
        } else {
            for (int k=0;k<r.deny;++k) if (house->ABQuantity.Value(r.negative[k])>0) return false;
        }
        break;
    }
    return true;
}
'''


def integrate(change):
    anchor='void MO_ResetSupers() {'
    change('src/super.cpp',anchor,anchor+'''
    extern void MO_ResetPrerequisites(); MO_ResetPrerequisites();''',
           'forget the campaign building overrides when changing scenarios.')
    anchor='void MO_ReadSupers(CCINIClass &ini) {'
    base=',\n'.join('{"'+name+'","'+','.join(items)+'"}' for name,items in groups.items())
    change('src/super.cpp',anchor,CODE.replace('@BASE@',base)+'''
void MO_ResetPrerequisites() { moGroupCount=moRuleCount=0; }
'''+anchor+'''
    MO_ReadPrerequisites(ini);''','read campaign group definitions on both normal load and save restore.')
    signature='int HouseClass::Can_Build(ObjectTypeClass const * type, bool forced, bool include_in_progress) const'
    change('src/house.cpp',signature,'''using MOPreList=DynamicVectorClass<BuildingTypeClass const *>;
extern int MO_ReplacedGroup(HouseClass const *,int,MOPreList *,int);
extern bool MO_AdditionalPrerequisites(HouseClass const *,TechnoTypeClass const *,bool,MOPreList *,int);
'''+signature,'share campaign prerequisite checks with AI base planning.')
    old='if (ttype->IsUnbuildable) return(0);'
    change('src/house.cpp',old,old+'''
        if (!MO_AdditionalPrerequisites(this,ttype,false,NULL,0)) return 0;''',
           'a forbidden building precludes production even with a positive override.')
    old='if (!Is_Human_Player()) return(1);'
    change('src/house.cpp',old,old+'''
        if (!MO_AdditionalPrerequisites(this,ttype,true,NULL,0)) return 0;''',
           'require each additional map-defined group on the human production sidebar.')
    ai='bool HouseClass::AI_Has_Prerequisites(TechnoTypeClass const * type, DynamicVectorClass<BuildingTypeClass const *> & owned, int ownedcount) const\n{'
    change('src/house.cpp',ai,ai+'''
    if (!MO_AdditionalPrerequisites(this,type,false,NULL,0) ||
        !MO_AdditionalPrerequisites(this,type,true,&owned,ownedcount)) return false;''',
           'check the same campaign groups against the AI planned construction list.')
    for first, args in [('int preMO = pre[i];','NULL,0'),('int preMO = pre;','&owned,ownedcount')]:
        old=first+'\n        if (preMO <= -100) {'
        change('src/house.cpp',old,old+'''
            int alternative=MO_ReplacedGroup(this,preMO,'''+args+''');
            if (alternative==0) return 0;
            if (alternative>0) continue;''','use the map replacement ahead of the default group.')
