// SPDX-License-Identifier: GPL-3.0-or-later
// Ore spread and growth draw from the scenario RNG. Restoring timers alone
// loses the eligibility flags and the order of equal-priority cells. Each
// queue is stored in heap order so inserting parents before children rebuilds
// the same ties, without storing a single address or changing object layouts.
static bool MO_OreState(IStorage *storage, bool writing) {
    int const cells=Map_Cell_Count();
    int const kinds=Tiberiums.Count();
    if (cells<=0 || cells>1024*1024 || kinds<0 || kinds>1024) return false;
    IStreamPtr io;
    if (writing) {
        for (int scan=0;scan<kinds;++scan) {
            auto *t=Tiberiums[scan];
            if (!t || !t->SpreadQueue || !t->GrowthQueue) return false;
        }
        if (FAILED(storage->CreateStream(L"MO Ore",STGM_CREATE|STGM_READWRITE|STGM_SHARE_EXCLUSIVE,0,0,&io))) return false;
    } else {
        HRESULT result=storage->OpenStream(L"MO Ore",0,STGM_SHARE_EXCLUSIVE,0,&io);
        if (result==STG_E_FILENOTFOUND) return true;
        if (FAILED(result)) return false;
    }
    auto transfer=[&](void *buf,unsigned bytes)->bool {
        return (writing ? io->Write(buf,bytes,NULL) : io->Read(buf,bytes,NULL))==S_OK;
    };
    int header[3]={0x4d4f4f01,cells,kinds};
    if (!transfer(header,sizeof(header)) || header[0]!=0x4d4f4f01 || header[1]!=cells || header[2]!=kinds) return false;
    int total=0;
    for (int r=0;r<kinds;++r) {
        TiberiumClass *t=Tiberiums[r];
        if (!t) return false;
        for (int op=0;op<2;++op) {
            auto *queue=op?t->GrowthQueue:t->SpreadQueue;
            auto *nodes=op?t->GrowthNodes:t->SpreadNodes;
            bool *active=op?t->GrowthState:t->SpreadState;
            int &used=op?t->GrowthCount:t->SpreadCount;
            if (!queue || !nodes || !active) return false;
            int meta[3]={(int)t->HeapID,used,queue->Count()};
            if (!transfer(meta,sizeof(meta)) || meta[0]!=(int)t->HeapID ||
                meta[1]<0 || meta[1]>cells || meta[2]<0 || meta[2]>=cells || meta[2]>meta[1]) return false;
            if (!writing) {
                used=meta[1];
                queue->Clear();
            }
            total+=meta[2];
            // Eligibility flags can be cleared while the queue still holds
            // an older entry for the same map cell.
            unsigned char flags[4096];
            for (int start=0;start<cells;start+=4096) {
                int length=MIN(cells-start,4096);
                if (writing) {
                    for (int src=0;src<length;++src) flags[src]=active[start+src]?1:0;
                }
                if (!transfer(flags,length)) return false;
                if (!writing) {
                    for (int dst=0;dst<length;++dst) {
                        if (flags[dst]>1) return false;
                        active[start+dst]=flags[dst]!=0;
                    }
                }
            }
            for (int slot=0;slot<meta[2];++slot) {
                CellNode item;
                if (writing) {
                    auto *value=queue->MO_HeapNode(slot+1);
                    if (!value) return false;
                    item=*value;
                }
                if (!transfer(&item.Element.X,sizeof(item.Element.X)) ||
                    !transfer(&item.Element.Y,sizeof(item.Element.Y)) ||
                    !transfer(&item.Score,sizeof(item.Score))) return false;
                if ((unsigned)item.Element.X>=512 || (unsigned)item.Element.Y>=512 ||
                    (unsigned)Map_Cell_Index(item.Element)>=(unsigned)cells ||
                    !(item.Score>=0 && item.Score<=2147483648.0f)) return false;
                if (!writing) {
                    nodes[slot]=item;
                    if (!queue->Insert(nodes[slot])) return false;
                }
            }
        }
    }
    if (getenv("MO_SAVE_LOG")) fprintf(stderr,"mo-save ore %s %d cells %d entries\n",
        writing?"saved":"loaded",cells,total);
    return true;
}
