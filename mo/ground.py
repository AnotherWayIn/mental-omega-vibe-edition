# SPDX-License-Identifier: GPL-3.0-or-later
"""Tag only terrain pixels written by the Mac isometric tile renderer."""


def integrate(change):
    def after(anchor, code, reason):
        change('src/isotype.cpp', anchor, anchor + '\n#if defined(__APPLE__)\n' +
               code.strip('\n') + '\n#endif\n', reason)

    # Set names describe the art. The same INI key can select different
    # materials in each theater (GreenTile is sand, urban grass or ice).
    # Cache only these hints, outside the game's objects and save stream.
    after('int TileSetIDLookup[255];', '''
enum {
    MO_Snow=240, MO_Grass, MO_Sand, MO_Water, MO_Asphalt, MO_Pavement,
    MO_Soil, MO_Rock, MO_Moss, MO_Ground=255
};
static unsigned char mo_ground_sets[4096];
static bool mo_snow_cover;
static unsigned char MO_SetMaterial(char const *name)
{
    if (strstr(name,"Dirt Road")) return MO_Soil;
    if (strstr(name,"Sand Road")) return MO_Sand;
    if (strstr(name,"Road") || strstr(name,"Highway") || strstr(name,"Asphalt")) return MO_Asphalt;
    if (strstr(name,"Pavement") || strstr(name,"Concrete") || strstr(name,"Helipad")) return MO_Pavement;
    if (strstr(name,"Snow") || strstr(name,"Ice")) return MO_Snow;
    if (strstr(name,"Dark Grass") || strstr(name,"Tall Grass") || strstr(name,"Rough Grass") ||
        strstr(name,"Overgrowth") || strstr(name,"Shrubbery")) return MO_Moss;
    if (strstr(name,"Grass") || strstr(name,"Farm Crops")) return MO_Grass;
    if (strstr(name,"Sand") || strstr(name,"Beach")) return MO_Sand;
    if (strstr(name,"Rock") || strstr(name,"Rubble") || strstr(name,"Stone")) return MO_Rock;
    if (strstr(name,"Dirt") || strstr(name,"Ground") || strstr(name,"Soil") ||
        strstr(name,"Clay") || strstr(name,"Crater") || strstr(name,"Trenches")) return MO_Soil;
    if (strstr(name,"Water")) return MO_Water;
    return MO_Ground;
}

static unsigned int MO_SubtileMaterial(int type, int base, char const *name)
{
    // These are the raw TMP record codes used in Land_Type. A single
    // shoreline set may have both land and submerged subtiles.
    if (type==9) return MO_Water;
    if (type>=1 && type<=4) return MO_Snow;

    // The unnamed ramp edges belong to the theater's base ground. Their
    // set ID differs between snow and the other five theaters.
    if (base==IsometricTileTypeClass::RampSmooth) base=IsometricTileTypeClass::ClearTile;
    unsigned int kind=(unsigned)base<sizeof(mo_ground_sets) ? mo_ground_sets[base] : 0;
    if (!kind) kind=MO_SetMaterial(name);
    if (type==11 || type==12)
        return kind==MO_Soil || kind==MO_Sand || kind==MO_Pavement ? kind : MO_Asphalt;
    // Winter art shares subtiles (including grass/soil/rock transitions)
    // with the other theaters. Keep one continuous layer of snow over it.
    if (mo_snow_cover && kind!=MO_Asphalt && kind!=MO_Pavement && kind!=MO_Water)
        return MO_Snow;
    if (type==10) return MO_Sand;
    if (type==7 || type==8 || type==15) return MO_Rock;
    if (type==14 && kind==MO_Ground) return MO_Soil;
    return kind;
}
''', 'resolve the material of a subtile from its own land code and the current theater art.')

    after('ini.Get_String(section, "SetName", "No Name", set_name, sizeof(set_name));', '''
    mo_snow_cover=(theater==THEATER_SNOW);
    if (tiles_in_set>0 && (unsigned)heapid<sizeof(mo_ground_sets))
        mo_ground_sets[heapid]=MO_SetMaterial(set_name);
''', 'classify each named tile set once at theater load using its base tile ID.')

    after('bool skip_extra = false;', '''
    extern unsigned int *MO_TileKind(void *,int &,int &);
    int mo_w=0, mo_h=0;
    unsigned int *mo_marks=(!fill && !depth_only && !fog && (!clipped_out || record->IsHasExtraData))
        ? MO_TileKind(&surface,mo_w,mo_h) : NULL;
    unsigned int mo_tag=mo_marks ? MO_SubtileMaterial(record->TileType,TileSetBaseID,GivenName)<<16 : 0;
    int mo_pitch=mo_marks ? surface.Stride()/2 : 0;
''', 'borrow the active terrain cache once per visible color tile, excluding fog and depth draws.')

    # The diamond and overhang each lock a separate clipped origin. Their
    # row steps differ, but the full surface pitch is invariant.
    after('IsoDrawData.DestPtr = (unsigned short *)surface.Lock(Point2D(lock_x, lock_y));', '''
    unsigned short const *mo_origin=IsoDrawData.DestPtr;
''', 'remember each clipped tile and overhang origin for exact pixel coordinates.')

    # All eight color paths (depth, wrap, plain and overhang) reach this
    # same store *after* span, transparency and depth tests. No second blit.
    after('*IsoDrawData.DestPtr = IsoDrawData.PixelTranslate[*IsoDrawData.SrcPixel | IsoDrawData.LightRemap[*IsoDrawData.AlphaPtr]];', '''
    if (mo_marks) {
        int mo_x=lock_x+int(IsoDrawData.DestPtr-mo_origin)-row*mo_pitch;
        int mo_y=lock_y+row;
        if ((unsigned)mo_x<(unsigned)mo_w && (unsigned)mo_y<(unsigned)mo_h)
            mo_marks[mo_y*mo_w+mo_x]=mo_tag|*IsoDrawData.DestPtr;
    }
''', 'stamp only the lit RGB565 pixels actually painted, including slopes and cliff overhangs.')
