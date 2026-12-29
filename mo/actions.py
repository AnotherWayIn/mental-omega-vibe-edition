# SPDX-License-Identifier: GPL-3.0-or-later
"""Native mission actions from the supplied maps and Ares trigger action formats.

Reference: https://ares-developers.github.io/Ares-docs/new/triggeractions.html
"""
def integrate(change):
    change('hdr/taction.hh','TACTION_FIRST=0','TACTION_FIRST=0,\n    MO_TACTION_LAST=148',
           'keep mission action identifiers in range while retaining the original table length.')
    old='case 144: success = TAction_SET_TINT_BLUE(house, object, trig, cell); break;'
    change('src/taction.cpp',old,r'''case 146: {
            // Parameter format 11 already loads the signed last field into Value2.
            if (Data.Value<0 || Data.Value>=Houses.Count()) return false;
            HouseClass *h=Houses[Data.Value];
            if (!h) return false;
            extern bool MO_AddPower(HouseClass *,int);
            return MO_AddPower(h,Value2);
        }
        case 148: {
            extern bool MO_SetVoice(int);
            return MO_SetVoice(Data.Value);
        }
        '''+old,'apply signed auxiliary power and change or mute EVA from a mission trigger.')
    # Keep this state outside the original fixed object. The engine assigns
    # one stable HeapID per house. Reset a slot on construction and restore
    # its value explicitly on a save load.
    old='HouseClass::HouseClass(HouseTypeClass const * type) :'
    change('src/house.cpp',old,r'''static int moAuxPower[256]={};
static int MO_PowerOf(HouseClass const *h) {
    return (unsigned)h->HeapID<256 ? moAuxPower[(int)h->HeapID] : 0;
}
bool MO_AddPower(HouseClass *h,int delta) {
    if ((unsigned)h->HeapID>=256) return false;
    long long sum=(long long)MO_PowerOf(h)+delta;
    if (sum>100000000 || sum< -100000000) return false;
    moAuxPower[(int)h->HeapID]=(int)sum;
    h->RecalcPower=true;
    if (getenv("MO_ACTION_LOG")) fprintf(stderr,"mo-action 146 h%d add %d total %d\n",(int)h->HeapID,delta,(int)sum);
    return true;
}

'''+old,'track additional power per campaign house independently of its buildings.')
    old='HeapID = (HousesType)Houses.Count();'
    change('src/house.cpp',old,old+'\n    if ((unsigned)HeapID<256) moAuxPower[(int)HeapID]=0;',
           'reset auxiliary power on starting a fresh scenario.')
    old='RecalcPower = false;\n\tPower = 0;\n\tDrain = 0;'
    change('src/house.cpp',old,'''RecalcPower = false;
    int aux=MO_PowerOf(this);
    Power=aux>0 ? aux : 0;
    Drain=aux<0 ? -aux : 0;''','retain mission power and drain on each power recalculation.')
    old='crc(Drain);'
    change('src/house.cpp',old,old+'\n    if (MO_PowerOf(this)) crc(MO_PowerOf(this));',
           'include campaign power modifiers in native checksums.')
    old='int hasaigen = false;'
    change('src/house.cpp',old,'''int aux=0;
        if ((unsigned)HeapID>=256 || stream->Read(&aux,sizeof aux,NULL)!=S_OK ||
            aux>100000000 || aux< -100000000) return E_FAIL;
        moAuxPower[(int)HeapID]=aux;
        if (aux && getenv("MO_ACTION_LOG")) fprintf(stderr,"mo-load auxiliary h%d total %d\\n",(int)HeapID,aux);
        '''+old,'restore signed campaign power from the versioned save.')
    old='int hasaigen = AIGeneral != NULL;'
    change('src/house.cpp',old,'''int aux=MO_PowerOf(this);
        if (stream->Write(&aux,sizeof aux,NULL)!=S_OK) return E_FAIL;
        '''+old,'record signed auxiliary power before the AI stream.')

    # Only the local EVA filename table grows. It is rebuilt from the INI.
    change('hdr/vox.h','char Files[3][9];','char Files[4][9];','reserve a fourth EVA filename for Foehn.')
    old="Files[2][0] = '\\0';"
    change('src/vox.cpp',old,old+"\n    Files[3][0] = '\\0';",'initialize the Foehn voice slot.')
    old="Files[2][8] = '\\0';"
    change('src/vox.cpp',old,old+'''
        ini.Get_String(Name, "Foehn", "", Files[3], sizeof Files[3]);
        Files[3][8] = 0;''','load Foehn voice entries from the supplied EVA table.')
    old='char const * VoxClass::GetFilename(void) const\n{'
    change('src/vox.cpp',old,old+'''
    if (DAT_00B1D4C8<0) return "";
    if (DAT_00B1D4C8==3) return Files[3];''','resolve Foehn EVA and silent entries explicitly.')
    old='void VoxClass::PlayIndex(int index, int a, int b)\n{'
    change('src/vox.cpp',old,r'''bool MO_SetVoice(int index) {
    if (index< -1 || index>3) return false;
    if (index<0) Flush_Speech();
    DAT_00B1D4C8=index;
    if (getenv("MO_ACTION_LOG")) fprintf(stderr,"mo-action 148 voice %d\n",index);
    return true;
}
'''+old+'\n    if (DAT_00B1D4C8<0) return;','mute EVA until another script action or a new mission selects a voice.')
    old='HRESULT __fastcall Speech_Save(IStream * stream)\n{'
    change('src/vox.cpp',old,old+'\n    if (stream->Write(&DAT_00B1D4C8,sizeof(int),NULL)!=S_OK) return E_FAIL;',
           'keep the current EVA selection in a native save.')
    old='HRESULT __fastcall Speech_Load(IStream * stream)\n{'
    change('src/vox.cpp',old,old+'''
    int voice=0;
    if (stream->Read(&voice,sizeof voice,NULL)!=S_OK || !MO_SetVoice(voice)) return E_FAIL;''',
           'restore the active EVA voice or silence.')

    change('hdr/tmission.hh','TMISSION_FIRST=0','TMISSION_FIRST=0,\n    MO_TMISSION_LAST=68',
           'represent the Convert Type team order in the mission enum.')
    change('src/team.cpp','#include "teamtype.h"','#include "teamtype.h"\n#include "ccfile.h"\n#include "ccini.h"',
           'read the active map conversion rules.')
    old='INVOKE_YR(0x40, GARRISON_STRUCTURE);'
    change('src/team.cpp',old,r'''INVOKE_YR(0x40, GARRISON_STRUCTURE);
            case (TeamMissionType)68: {
                // All supplied Convert.Script transitions stay within either
                // infantry or vehicle types. Retain team, tag, identity and HP ratio.
                CCINIClass rules;
                CCFileClass file(Scen->ScenarioName);
                if (rules.Load(file,true,false)) {
                    for (FootClass *u=Member;u;u=u->Member) {
                        if (!u->IsActive || u->Strength<1 || !u->House || u->IsInLimbo ||
                            (u->RTTI!=RTTI_INFANTRY && u->RTTI!=RTTI_UNIT)) continue;
                        auto src=u->Techno_Type_Class();
                        char dest[64]={};
                        rules.Get_String(src->Name(),"Convert.Script","",dest,sizeof dest);
                        if (!*dest) continue;
                        bool inf=u->RTTI==RTTI_INFANTRY;
                        int id=inf ? (int)InfantryTypeClass::From_Name(dest) : (int)UnitTypeClass::From_Name(dest);
                        if (id<0 || id>=(inf?InfantryTypes.Count():UnitTypes.Count())) continue;
                        TechnoTypeClass *dst=inf ? static_cast<TechnoTypeClass *>(InfantryTypes[id]) :
                                                    static_cast<TechnoTypeClass *>(UnitTypes[id]);
                        if (!dst || dst==src || dst->MaxStrength<=0 || stricmp(dst->Name(),dest)) continue;
                        auto h=u->House;
                        bool owned=u->CountedAsOwned;
                        bool counted=!inf || !((InfantryClass*)u)->IsTechnician;
                        double hp=u->Get_Health_Ratio();
                        if (owned) h->Tracking_Remove(u);
                        if (inf) {
                            if (counted && !src->DontScore) h->AIQuantity.Decrement(src->Fetch_Heap_ID());
                            ((InfantryClass*)u)->Class=InfantryTypes[id];
                            if (counted && !dst->DontScore) h->AIQuantity.Increment(id);
                        } else {
                            h->AUQuantity.Decrement(src->Fetch_Heap_ID());
                            ((UnitClass*)u)->Class=UnitTypes[id];
                            h->AUQuantity.Increment(id);
                        }
                        if (owned) h->Tracking_Add(u);
                        u->Set_Health_Ratio(hp);
                        if (u->Strength<1) u->Strength=1;
                        u->IsCloakable=dst->IsCloakable;
                        if (getenv("MO_ACTION_LOG"))
                            fprintf(stderr,"mo-team 68 %s -> %s\n",src->Name(),dst->Name());
                    }
                }
                IsNextMission=true;
                break;
            }''','honor the map-provided team conversions in Hamartia, Reality Check and Babel.')
