# SPDX-License-Identifier: GPL-3.0-or-later
def integrate(change):
    change('src/sidebar.cpp','#include "sidebar.h"','#include "sidebar.h"\n#include "srfcache.h"\n#include "ccini.h"','access the native PCX image cache in the sidebar.')
    old='if (shapefile != NULL) {\n\t\t\t\t\t\tDraw_Shape(*SidebarSurface, *CameoDrawer, shapefile, 0, Point2D(x, y), rect, SHAPE_WIN_REL);'
    change('src/sidebar.cpp',old,'''Surface *moIcon = NULL;
                    if (obj) {
                        bool alt = PlayerPtr && obj->IsTrainable &&
                            ((PlayerPtr->BarracksInfiltrated && obj->Fetch_RTTI()==RTTI_INFANTRYTYPE) ||
                             (PlayerPtr->WarFactoryInfiltrated && (obj->Fetch_RTTI()==RTTI_UNITTYPE ||
                               (obj->Fetch_RTTI()==RTTI_BUILDINGTYPE && obj->UndeploysInto))));
                        char pcx[64] = {};
                        char const *section = obj->Graphic_Name();
                        if (alt) ArtINI.Get_String(section,"AltCameoPCX","",pcx,sizeof(pcx));
                        if (!*pcx) ArtINI.Get_String(section,"CameoPCX","",pcx,sizeof(pcx));
                        if (!*pcx) ArtINI.Get_String(obj->Name(),"CameoPCX","",pcx,sizeof(pcx));
                        if (*pcx) {
                            for (char *p=pcx; *p; ++p) if (*p>='A' && *p<='Z') *p+='a'-'A';
                            moIcon=SurfaceCache.GetSurface(pcx);
                            if (!moIcon && SurfaceCache.CachePCX(pcx)) moIcon=SurfaceCache.GetSurface(pcx);
                        }
                    } else if (index>=0 && index<BuildableCount && Buildables[index].BuildableType==RTTI_SPECIAL) {
                        extern char const *MO_SidebarPCX(int);
                        int slot=Buildables[index].BuildableID;
                        char const *pcx=MO_SidebarPCX(slot);
                        if (*pcx) {
                            moIcon=SurfaceCache.GetSurface(pcx);
                            if (!moIcon && SurfaceCache.CachePCX(pcx)) {
                                moIcon=SurfaceCache.GetSurface(pcx);
                                if (moIcon && getenv("MO_ICON_LOG"))
                                    fprintf(stderr,"mo-icon %s %s %d x %d\\n",SuperWeaponTypes[slot]->Name(),pcx,
                                        moIcon->Get_Rect().Width,moIcon->Get_Rect().Height);
                            }
                        }
                    }
                    if (moIcon) {
                        SidebarSurface->Blit_From(Rect(x,y,60,48),*moIcon,moIcon->Get_Rect(),false,true);
                    } else '''+old,'render the supplied full-color PCX icons under the standard queue and progress overlays.')
