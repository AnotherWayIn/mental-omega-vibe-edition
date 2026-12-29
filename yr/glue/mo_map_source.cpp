// SPDX-License-Identifier: GPL-3.0-or-later
// Read the preview before the Windows menu's resample and numbered-button pass.
// This hook runs on the presentation thread, synchronously with the menu.
#include "always.h"
#include "geometry.h"
#include "preview.h"
#include "xsurface.h"
#include "scenario.h"
#include "mapgen.h"
#include <string.h>
extern MapPreviewClass *MultiplayerMapPreview;

extern "C" int mo_preview_snapshot(unsigned short *dst,int capacity,int *geometry,int generated)
{
    auto *preview=generated ? RandomMapGen.MapPreview : MultiplayerMapPreview;
    if (generated) {
        // The generator allocates the surface before rendering and publishes
        // the corresponding settings only after its final Create_Preview().
        // A previous skirmish preview may still be live underneath the dialog.
        const auto *ready=RandomMapGen.MapSeeder;
        const auto &seed=RandomMapGen.SeedData;
        if (RandomMapGen.PreviewStale || !ready || ready->Seed!=seed.Seed ||
            ready->Width!=seed.Width || ready->Height!=seed.Height || ready->NumPlayers!=seed.NumPlayers ||
            ready->MapType!=seed.MapType || ready->Resources!=seed.Resources ||
            ready->Biome!=seed.Biome || ready->Time!=seed.Time) return -1;
    }
    auto *surface=preview ? preview->Get_Preview_Surface() : nullptr;
    if (!surface || !Scen || !dst || !geometry) return -1;
    const int w=surface->Get_Width(), h=surface->Get_Height();
    if (w<2 || h<2 || w>1024 || h>1024 || w*h>capacity) return -1;
    const auto *source=static_cast<const unsigned char *>(surface->Lock());
    if (!source) return -1;
    const int stride=surface->Stride();
    const bool valid=surface->Bytes_Per_Pixel()==2 && stride>=2*w;
    if (valid) for (int y=0;y<h;++y) memcpy(dst+y*w,source+y*stride,2*w);
    surface->Unlock();
    if (!valid) return -1;
    if (generated) {
        int i=0;
        while (i<w*h && !dst[i]) ++i;
        if (i==w*h) return -1;
    }
    geometry[0]=w;
    geometry[1]=h;
    const int n=Scen->NumberStartingPoints;
    if (n<0 || n>8 || (n && (Scen->Width<1 || Scen->Height<1))) return -1;
    // Four bundled [Header] sections repeat a Waypoint key. Their four
    // values are in the same order as [Waypoints], but the INI reader
    // overwrites one and leaves another at (0,0). Restore the labels only
    // for those exact malformed headers. Never change start cells or Scen.
    struct Header {
        int w,h,width,height,x,y,missing,points[4][2];
    };
    static constexpr Header headers[]={
        {144,119,70,120,221,42,2,{{250,53},{249,145},{270,76},{271,124}}}, // Fiordland
        {158,80,75,75,218,45,2,{{227,54},{286,108},{286,54},{226,108}}}, // Fort Kickass
        {199,100,95,95,208,55,1,{{229,76},{280,124},{231,123},{280,77}}}, // Pak Choi
        {235,52,115,49,198,68,3,{{205,94},{308,94},{233,94},{275,94}}} // Turf War Redux
    };
    const Header *repair=nullptr;
    if (n==4 && !generated) {
        for (const auto &p:headers) {
            if (p.w!=w || p.h!=h || p.width!=Scen->Width || p.height!=Scen->Height ||
                p.x!=Scen->StartX || p.y!=Scen->StartY) continue;
            const auto &missing=Scen->StartingPoints[p.missing];
            const int anchor=p.missing==3 ? 0 : 3;
            const auto &point=Scen->StartingPoints[anchor];
            if (!missing.X && !missing.Y && point.X==p.points[anchor][0] && point.Y==p.points[anchor][1])
                repair=&p;
        }
        // Sunstroke declares 75 rows but provides 74. Crop the empty row.
        if (w==140 && h==75 && Scen->Width==65 && Scen->Height==67 && Scen->StartX==223 && Scen->StartY==43) {
            int i=(h-1)*w;
            while (i<w*h && !dst[i]) ++i;
            if (i==w*h) geometry[1]=h-1;
        }
    }
    for (int i=0; i<n; ++i) {
        // Retain the engine's thousandths. Scale to the real drawable
        // only after centering and fitting the full-resolution thumbnail.
        const long long px=repair ? repair->points[i][0] : Scen->StartingPoints[i].X;
        const long long py=repair ? repair->points[i][1] : Scen->StartingPoints[i].Y;
        const long long x=1000LL*(px-Scen->StartX)/Scen->Width;
        const long long y=1000LL*(py-Scen->StartY)/Scen->Height;
        if (x< -100 || x>1100 || y< -100 || y>1100) return -1;
        geometry[2+i*2]=int(x);
        geometry[3+i*2]=int(y);
    }
    return n;
}
