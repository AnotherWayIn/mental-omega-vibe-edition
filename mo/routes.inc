// SPDX-License-Identifier: GPL-3.0-or-later
// Hierarchical pathfinding reuses the ordered edges left by wall and
// building changes. Rebuilding from the terrain alone loses that order.
// Keep only integer references. This independent stream is optional on
// older saves and does not change the layout of any game object.
#include "astar.h"
#include "_astar.h"
static bool MO_RouteState(IStorage *storage, bool writing) {
    IStreamPtr io;
    if (writing) {
        if (FAILED(storage->CreateStream(L"MO Routes", STGM_CREATE|STGM_READWRITE|STGM_SHARE_EXCLUSIVE,0,0,&io))) return false;
    } else {
        HRESULT result=storage->OpenStream(L"MO Routes",0,STGM_SHARE_EXCLUSIVE,0,&io);
        if (result==STG_E_FILENOTFOUND) return true;
        if (FAILED(result)) return false;
    }
    auto transfer=[&](void *buf,unsigned bytes)->bool {
        return (writing ? io->Write(buf,bytes,NULL) : io->Read(buf,bytes,NULL))==S_OK;
    };
    int const cells=Map.CellZoneCount;
    int header[3+SUBZONE_COUNT]={0x4d4f5201,cells,SUBZONE_COUNT};
    int *counts=header+3;
    for (int l=0;l<SUBZONE_COUNT;++l) counts[l]=Map.SubzoneTrackingEntryCount[l];
    if (!transfer(header,sizeof(header)) || header[0]!=0x4d4f5201 || header[1]!=cells ||
        header[2]!=SUBZONE_COUNT || cells<1 || !Map.CellSubzones) return false;
    for (int k=0;k<SUBZONE_COUNT;++k)
        if (counts[k]<1 || counts[k]>32768) return false;
    // IDs are small. Omit padding and the height/zone fields, which
    // Reset_All_Subzones already rebuilt from the serialized cell zones.
    for (int i=0;i<cells;++i) {
        auto &cell=Map.CellSubzones[i];
        if (!transfer(cell.SubzoneID,sizeof(cell.SubzoneID))) return false;
        for (int tier=0;tier<SUBZONE_COUNT;++tier)
            if ((unsigned)cell.SubzoneID[tier]>=(unsigned)counts[tier]) return false;
    }
    int edgesLeft=cells*32;
    for (int depth=SUBZONE_COUNT-1;depth>=0;--depth) {
        auto &rows=Map.SubzoneTracking[depth];
        if (writing && rows.Count()!=counts[depth]) return false;
        if (!writing) {
            rows.Clear();
            rows.Set_Growth_Step(256);
        }
        for (int z=0;z<counts[depth];++z) {
            if (!writing && !rows.Add(SubzoneTrackingStruct())) return false;
            auto &row=rows[z];
            int fields[4]={row.ParentSubzoneID,(int)row.Passability,row.ThreatRegion,row.Connections.Count()};
            if (!transfer(fields,sizeof(fields))) return false;
            int limit=(depth+1<SUBZONE_COUNT ? counts[depth+1] : 1);
            if ((unsigned)fields[0]>=(unsigned)limit || (unsigned)fields[1]>=PASSABLE_COUNT ||
                (unsigned)fields[2]>=MAP_TOTAL_REGIONS || fields[3]<0 ||
                fields[3]>edgesLeft || fields[3]>32768) return false;
            edgesLeft-=fields[3];
            if (!writing) {
                row.ParentSubzoneID=fields[0];
                row.Passability=PassabilityType(fields[1]);
                row.ThreatRegion=fields[2];
                row.Connections.Set_Growth_Step(16);
            }
            for (int j=0;j<fields[3];++j) {
                unsigned code=0;
                if (writing) {
                    auto const &edge=row.Connections[j];
                    code=(unsigned)edge.SubzoneID*2+(edge.IsCrossBlock?1:0);
                }
                if (!transfer(&code,sizeof(code)) || (code>>1)>=(unsigned)counts[depth]) return false;
                if (!writing) {
                    SubzoneConnectionStruct e(code>>1);
                    e.IsCrossBlock=(code&1)!=0;
                    if (!row.Connections.Add(e)) return false;
                }
            }
        }
        if (!writing) Map.SubzoneTrackingEntryCount[depth]=counts[depth];
    }
    if (!writing) Search.Reset();
    if (getenv("MO_SAVE_LOG")) fprintf(stderr,"mo-save routes %s %d cells %d edges\n",
        writing?"saved":"loaded",cells,cells*32-edgesLeft);
    return true;
}
