// SPDX-License-Identifier: GPL-3.0-or-later
struct MOShape {
    const char *name;
    int w,h,n,m;
    signed char occupied[240],outline[100];
};
static MOShape const moShapes[]={
/* MO_TABLE */
};
struct MOShapeLists { Cell occupied[121], outline[51]; };
static MOShapeLists moLists[sizeof(moShapes)/sizeof(moShapes[0])];
static MOShape const *moActiveShapes[4096];
bool MO_LegacyFootprints=false;
static MOShape const *MO_Footprint(BuildingTypeClass const *type) {
    if ((unsigned)type->HeapID>=4096) return NULL;
    auto fp=moActiveShapes[type->HeapID];
    return fp && type->OccupyList==moLists[fp-moShapes].occupied ? fp : NULL;
}
int MO_RadarShape(BuildingTypeClass const *type) {
    auto fp=MO_Footprint(type);
    return fp ? int(fp-moShapes) : -1;
}
static void MO_BindFootprint(BuildingTypeClass *type,bool load) {
    if ((unsigned)type->HeapID>=4096) return;
    moActiveShapes[type->HeapID]=NULL;
    if (load && MO_LegacyFootprints) return;
    if (!load) MO_LegacyFootprints=false;
    for (int phase=0;phase<2;++phase) {
        auto section=phase==0 ? type->Name() : type->Graphic_Name();
        if (!section || !*section) continue;
        for (unsigned k=0;k<sizeof(moShapes)/sizeof(*moShapes);++k) {
            auto const &fp=moShapes[k];
            if (stricmp(fp.name,section)) continue;
            auto &shape=moLists[k];
            for (int i=0;i<fp.n;++i) shape.occupied[i]=Cell(fp.occupied[2*i],fp.occupied[2*i+1]);
            shape.occupied[fp.n]=REFRESH_EOL;
            for (int j=0;j<fp.m;++j) shape.outline[j]=Cell(fp.outline[2*j],fp.outline[2*j+1]);
            shape.outline[fp.m]=REFRESH_EOL;
            moActiveShapes[type->HeapID]=&fp;
            type->OccupyList=shape.occupied;
            type->ExitList=shape.outline;
            if (getenv("MO_FOUNDATION_LOG"))
                fprintf(stderr,"mo-foundation %s %s %dx%d cells%d exits%d\n",load?"load":"art",
                    type->Name(),type->Width(),type->Height(false),fp.n,fp.m);
            return;
        }
    }
}
