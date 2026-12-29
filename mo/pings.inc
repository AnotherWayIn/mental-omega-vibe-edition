// SPDX-License-Identifier: GPL-3.0-or-later
// Private link signals live in the UI. Never insert them in the game command
// stream or keep a pointer to a saved scenario, its houses or its units.
#include "_rect.h"
#include "_keyboar.h"
#include "voc.h"
#include "cell.h"

extern "C" int mo_ping_send(int x,int y,int kind);
extern "C" int mo_ping_recv(int *x,int *y,int *kind);
extern "C" int mo_ping_available(void);
int Yr_Sidebar_X(int);

namespace MO_Signals {
    enum { Attack=1, Defend=2, Help=3, Duration=7500, Fade=1800, Debounce=380 };
    struct Signal {
        int x,y,kind;
        unsigned start;
        bool received;
    };
    struct State {
        Signal last;
        int frame;
        unsigned intro, sent, heard;
        bool active,hasSent,hasHeard,painted,spaceDown,left,right;
    };
    static State state;

    static bool connected() {
        return (Session.Type==GAME_IPX || Session.Type==GAME_INTERNET) &&
               !Session.Play && TacticalActive && GameActive && ScenarioActive &&
               TacticalMap && PlayerPtr && mo_ping_available();
    }

    static bool valid(int x,int y,int kind) {
        if (kind<Attack || kind>Help || (unsigned)x>511 || (unsigned)y>511) return false;
        Cell cell(x,y);
        return Map.In_Radar(cell) && Map.In_Local_Radar(cell);
    }

    static void trace(const char *event) {
        if (!getenv("RA2_NATIVE_NET_LOG")) return;
        Signal const &s=state.last;
        fprintf(stderr,"mo-ping %s f%d kind %d cell %d,%d\n",event,Frame,s.kind,s.x,s.y);
    }

    static void show(int x,int y,int kind,bool received,unsigned now) {
        state.last={x,y,kind,now,received};
        trace(received?"receive":"send");
        if (Rule && (!state.hasHeard || now-state.heard>=Debounce)) {
            int sound=Rule->PlaceBeaconSound;
            if (sound<0) sound=Rule->IncomingMessage;
            if (sound>=0) VocClass::PlayGlobal(sound,0.82f,0x2000);
            state.hasHeard=true;
            state.heard=now;
        }
    }

    static Coord location() {
        return Map[Cell(state.last.x,state.last.y)].Cell_Coord();
    }

    static unsigned color(int kind) {
        if (kind==Attack) return DSurface::Build_Hicolor_Pixel(255,103,74);
        if (kind==Defend) return DSurface::Build_Hicolor_Pixel(76,232,255);
        return DSurface::Build_Hicolor_Pixel(255,222,80);
    }

    // A hot core, a dark outline for snowy maps and an expanding ring.
    // Blend into the native 16-bit surfaces so the marker fades back to the
    // original terrain, including black shroud. Never query hidden objects.
    static void draw(Surface *surface,Rect const &clip,Point2D p,bool mini,unsigned age) {
        if (!surface || age>=Duration || !state.last.kind) return;
        Rect bounds=Intersect(clip,surface->Get_Rect());
        if (!bounds.Is_Valid()) return;
        int kind=state.last.kind;
        int radius=mini?4:9;
        int phase=(age%1100u)*256u/1100u;
        int pulse=radius+2+(mini?6:15)*phase/256;
        int opacity=age>Duration-Fade ? (Duration-age)*256/Fade : 256;
        unsigned tint=color(kind);
        unsigned char *base=(unsigned char *)surface->Lock();
        if (!base) return;
        if (surface->Bytes_Per_Pixel()==2) {
            int stride=surface->Stride();
            for (int y=-pulse-1;y<=pulse+1;++y) {
                if (p.Y+y<bounds.Y || p.Y+y>=bounds.Y+bounds.Height) continue;
                unsigned short *line=(unsigned short *)(base+(p.Y+y)*stride);
                for (int x=-pulse-1;x<=pulse+1;++x) {
                    if (p.X+x<bounds.X || p.X+x>=bounds.X+bounds.Width) continue;
                    int d=x*x+y*y;
                    unsigned ink=tint;
                    int weight=opacity;
                    int u=abs(x),v=abs(y);
                    if (d<=(radius+1)*(radius+1)) {
                        bool symbol=false;
                        if (mini) {
                            symbol=(kind==Attack ? u==v && u<=2 :
                                    kind==Defend ? u+v==2 :
                                    (x==0 && v<=2) || (y==0 && u<=2));
                        } else if (kind==Attack) {
                            symbol=abs(u-v)<=1 && u<=4 && v<=4;
                        } else if (kind==Defend) {
                            symbol=(y>=-4 && y<=0 && (u==4 || u==3 || y==-4)) ||
                                   (y>0 && abs(u+y-5)<=1 && u<=4 && y<=5);
                        } else {
                            symbol=(v<=1 && u<=5) || (u<=1 && v<=5);
                        }
                        if (symbol) ink=DSurface::Build_Hicolor_Pixel(255,255,250);
                        else if (d<(radius-1)*(radius-1) || d>radius*radius) ink=DSurface::Build_Hicolor_Pixel(12,18,27);
                    } else if (d>=(pulse-1)*(pulse-1) && d<=pulse*pulse) {
                        weight=weight*(256-phase)/256;
                    } else continue;
                    unsigned short &dst=line[p.X+x];
                    if (weight>=256) dst=(unsigned short)ink;
                    else if (weight>0) {
                        RGBClass a=DSurface::Deconstruct_Hicolor_Pixel((unsigned short)ink);
                        RGBClass b=DSurface::Deconstruct_Hicolor_Pixel(dst);
                        dst=(unsigned short)DSurface::Build_Hicolor_Pixel(
                            (a.Get_Red()*weight+b.Get_Red()*(256-weight))/256,
                            (a.Get_Green()*weight+b.Get_Green()*(256-weight))/256,
                            (a.Get_Blue()*weight+b.Get_Blue()*(256-weight))/256);
                    }
                }
            }
        }
        surface->Unlock();
    }
}

static void MO_PingUpdate() {
    using namespace MO_Signals;
    if (!connected()) {
        if (state.active) state=State{};
        return;
    }
    unsigned now=GetTickCount();
    if (!state.active || Frame<state.frame) {
        state=State{};
        state.active=true;
        state.intro=now;
    }
    state.frame=Frame;
    if (state.last.kind && now-state.last.start>=Duration) {
        trace("expire");
        state.last.kind=0;
    }
    int x,y,kind;
    for (int n=0;n<8 && mo_ping_recv(&x,&y,&kind);++n) {
        if (valid(x,y,kind)) show(x,y,kind,true,now);
    }
}

bool MO_PingClick(UINT message,LPARAM point) {
    using namespace MO_Signals;
    if (message==WM_LBUTTONUP && state.left) {state.left=false;return true;}
    if (message==WM_RBUTTONUP && state.right) {state.right=false;return true;}
    if (message!=WM_LBUTTONDOWN && message!=WM_RBUTTONDOWN) return false;
    bool right=message==WM_RBUTTONDOWN;
    bool &held=right?state.right:state.left;
    held=false;
    if (!state.active || !connected() || UserInputLocked || SpecialDialog!=0 ||
        Session.Messages.Is_Edit() || !Keyboard || !Keyboard->Down(KN_LALT) ||
        Keyboard->Down(KN_LCTRL)) return false;

    POINTS pts=MAKEPOINTS(point);
    Point2D pixel(pts.x,pts.y);
    Cell cell;
    if (TacticalRect.Is_Point_Within(pixel)) {
        cell=TacticalMap->Pixel_To_Cell(pixel);
    } else {
        if (!Map.IsSidebarActive || !Map.Is_Radar_Tactical()) return false;
        if (Options.IsSidebarOnRight) pixel.X-=Yr_Sidebar_X(TacticalRect.Width);
        if (!Map.RadarRect.Is_Point_Within(pixel)) return false;
        cell=Map.Radar_Pixel_To_Cell(pixel-Map.RadarRect.Top_Left());
    }
    held=true;
    int kind=right?Help:Keyboard->Down(KN_LSHIFT)?Defend:Attack;
    unsigned now=GetTickCount();
    if (!valid(cell.X,cell.Y,kind) || (state.hasSent && now-state.sent<Debounce)) return true;
    if (mo_ping_send(cell.X,cell.Y,kind)) {
        state.hasSent=true;
        state.sent=now;
        show(cell.X,cell.Y,kind,false,now);
    }
    return true;
}

static bool MO_PingSpace(KeyNumType key) {
    using namespace MO_Signals;
    if ((key&255)!=KN_SPACE || !state.active) return false;
    if (key&KN_RLSE_BIT) {
        bool handled=state.spaceDown;
        state.spaceDown=false;
        return handled;
    }
    if (!state.last.kind || UserInputLocked || !connected() || Session.Messages.Is_Edit() ||
        (key&(KN_ALT_BIT|KN_CTRL_BIT|KN_SHIFT_BIT)) || GetTickCount()-state.last.start>=Duration) return false;
    state.spaceDown=true;
    TacticalMap->Set_Tactical_Position(location());
    Map.Flag_To_Redraw(GS_REDRAW_TACTICAL);
    trace("center");
    return true;
}

bool MO_PingRadarRefresh(bool tactical) {
    using namespace MO_Signals;
    bool visible=tactical && state.active && state.last.kind;
    bool changed=visible || (tactical && state.painted);
    state.painted=visible;
    return changed;
}

void MO_PingRadar(Surface *surface) {
    using namespace MO_Signals;
    if (!state.painted) return;
    Point2D p=Map.Coord_To_Radar_Pixel(location(),true)+Map.RadarRect.Top_Left();
    draw(surface,Map.RadarRect,p,true,GetTickCount()-state.last.start);
}

void MO_PingOverlay(Surface *surface) {
    using namespace MO_Signals;
    if (!state.active || !surface || !TacticalMap || !GameActive) return;
    unsigned now=GetTickCount();
    Signal const &s=state.last;
    wchar_t const *label=NULL;
    unsigned ink=DSurface::Build_Hicolor_Pixel(240,246,255);
    if (s.kind && now-s.start<Duration) {
        Point2D p;
        if (TacticalMap->Coord_To_Pixel(location(),p))
            draw(surface,TacticalRect,p+TacticalRect.Top_Left(),false,now-s.start);
        if (s.kind==Attack) label=s.received?L"Partner   /   ATTACK     [Space]  Jump":L"You   /   ATTACK     [Space]  Jump";
        if (s.kind==Defend) label=s.received?L"Partner   /   DEFEND     [Space]  Jump":L"You   /   DEFEND     [Space]  Jump";
        if (s.kind==Help) label=s.received?L"Partner   /   HELP     [Space]  Jump":L"You   /   HELP     [Space]  Jump";
        ink=color(s.kind);
    } else if (Keyboard && Keyboard->Down(KN_LALT) && !Keyboard->Down(KN_LCTRL)) {
        label=L"Click  Attack    Shift + click  Defend    Right-click  Help";
    } else if (now-state.intro<6500u) {
        label=L"Hold Option to ping both players";
    }
    if (label && !Session.Messages.Is_Edit() && TacticalRect.Height>=100) {
        Point2D pt(TacticalRect.Width/2,TacticalRect.Height-48);
        Simple_Text_Print_Wide(label,surface,&TacticalRect,&pt,ink,0,TextPrintType(TPF_CENTER|0x8000),1);
    }
}
