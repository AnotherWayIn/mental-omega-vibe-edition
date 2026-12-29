// SPDX-License-Identifier: GPL-3.0-or-later
// Presentation only. The running dialog remains responsible for hit testing,
// keyboard focus, timers, selection, edit contents and all game settings.
#include "mo_interface.hpp"
#include "mo_controls.h"
#include "mo_map_preview.hpp"
#include "mo_era.hpp"
#include "mo_lobby.hpp"
#include <array>
#include <string>
extern "C" int mo_mission_info(int *v);
extern "C" int mo_tech_era();
extern "C" const char *ra2_enh_help(int);
extern "C" int mo_era_minimum();
extern "C" int mo_era_mode();
extern "C" int mo_map_query(uint16_t *text,int limit,int row,int *count);
namespace {
struct MOMenu {
    using Text=std::u16string;
    using C=MOControl;
    static constexpr int white=0xf6f5ff,muted=0xb9b9d3,dim=0x898ba6,
        violet=0xc6acff,amber=0xffae72,ink=0x0c0e1d,edge=0x606382;
    struct Glyph {Text name;int style,size,width,lines; SDL_Texture *tex; unsigned frame;};
    std::array<Glyph,384> cache{};
    mo_preview::Map map;
    C fields[192]{};
    int count=0;
    unsigned tick=0;
    float scale=1,left=0,top=0,sw=0,sh=0;
    bool hero=false,setup=false;
    MOLobby lobby{};
    bool acceptedOnce=false;
    int missionMode=0;
    int mission[10]{};
    const C *find(int id) const {
        for (int i=0;i<count;i++) if (fields[i].id==id) return &fields[i];
        return nullptr;
    }
    static Text str(const uint16_t *s) {
        Text t; while (*s) t.push_back(*s++);
        return t;
    }
    static Text numeral(int n) {
        auto v=std::to_string(n);return Text(v.begin(),v.end());
    }
    bool hit(float x,float y,float w,float h) {
        return (pointer_x-originX)>=x && (pointer_x-originX)<x+w && (pointer_y-originY)>=y && (pointer_y-originY)<y+h;
    }
    bool hot(const C &c) { return c.enabled && hit(c.x,c.y,c.w,c.h); }
    void release() {
        map.release();
        for (auto &e:cache) { if (e.tex) SDL_DestroyTexture(e.tex);e={}; }
    }
    SDL_Texture *fetch(const Text &s,int style,int size=0,int w=0,int lines=1) {
        auto *slot=&cache.front();
        for (auto &e:cache) {
            if (!e.frame) {slot=&e;break;}
            if (style==e.style && size==e.size && w==e.width && lines==e.lines && e.name==s) {
                e.frame=tick; return e.tex;
            }
            if (e.frame<slot->frame) slot=&e;
        }
        auto b=mo_interface_art(reinterpret_cast<const uint16_t *>(s.c_str()),style,size,w,lines);
        SDL_Texture *tex=nullptr;
        if (b.pixels) {
            tex=SDL_CreateTexture(renderer,SDL_PIXELFORMAT_RGBA32,SDL_TEXTUREACCESS_STATIC,b.w,b.h);
            if (tex) {
                SDL_UpdateTexture(tex,nullptr,b.pixels,b.w*4);
                SDL_SetTextureBlendMode(tex,SDL_BLENDMODE_BLEND_PREMULTIPLIED);
                SDL_SetTextureScaleMode(tex,SDL_SCALEMODE_LINEAR);
            }
            free(b.pixels);
        }
        if (slot->tex) SDL_DestroyTexture(slot->tex);
        *slot={s,style,size,w,lines,tex,tick};return tex;
    }
    SDL_FRect box(float x,float y,float w,float h) const {
        float a=roundf(left+scale*x),b=roundf(top+scale*y);
        return {a,b,roundf(left+scale*(x+w))-a,roundf(top+scale*(y+h))-b};
    }
    void fill(float x,float y,float w,float h,int col,int a=255) {
        if (w<=0 || h<=0) return;
        auto r=box(x,y,w,h);r.w=std::max(1.f,r.w);r.h=std::max(1.f,r.h);
        SDL_SetRenderDrawColor(renderer,col>>16,col>>8,col,a);
        SDL_RenderFillRect(renderer,&r);
    }
    void border(float x,float y,float w,float h,int col,int a=255) {
        auto r=box(x,y,w,h);
        SDL_SetRenderDrawColor(renderer,col>>16,col>>8,col,a);
        SDL_RenderRect(renderer,&r);
    }
    void shade(float x,float y,float w,float h,int col,int a,int b,bool across=false,int bottomLeft=-1) {
        auto r=box(x,y,w,h);
        SDL_Vertex verts[4]{};
        for (int i=0;i<4;i++) {
            verts[i].position={r.x+(i&1)*r.w,r.y+(i>>1)*r.h};
            verts[i].color={float(col>>16)/255,float((col>>8)&255)/255,float(col&255)/255,
                           float((i&(across?1:2))?b:a)/255};
        }
        if (bottomLeft>=0) verts[2].color.a=float(bottomLeft)/255;
        int tris[]={0,1,2,1,3,2}; SDL_RenderGeometry(renderer,nullptr,verts,4,tris,6);
    }
    void label(const Text &s,float x,float y,float w,float h,float size,int col=white,int style=MO_MEDIUM,int align=0,int lines=1) {
        if (s.empty() || w<=0 || h<=0) return;
        auto *t=fetch(s,style,roundf(size*10),lines>1?int(w):0,lines);
        if (!t) return;
        float k=std::min(w/t->w,h/t->h);
        if (style!=MO_SYMBOL) k=std::min(k,.25f);
        float tw=k*t->w,th=k*t->h;
        SDL_FRect r=box(x+(align==1?.5f:align==2?1.f:0.f)*(w-tw),y+(h-th)*.5f,tw,th);
        SDL_SetTextureColorMod(t,col>>16,col>>8,col);
        SDL_RenderTexture(renderer,t,nullptr,&r);
    }
    void icon(const Text &s,float x,float y,float w,float h,int col) { label(s,x,y,w,h,0,col,MO_SYMBOL,1); }
    void original(const C &c) {
        if (!texture) return;
        SDL_FRect src={float(c.x),float(c.y),float(c.w),float(c.h)},dst=box(c.x,c.y,c.w,c.h);
        SDL_RenderTexture(renderer,texture,&src,&dst);
    }
    void panel(float x,float y,float w,float h) {
        fill(x,y,w,h,ink,218);shade(x,y,w,h,0x393452,67,0);
        border(x,y,w,h,0xaaa0ce,96);
        fill(x,y,19,1.2,violet);
    }
    void background(SDL_Texture *t,float x,float y,float w,float h) {
        float s=std::max(w/t->w,h/t->h);
        SDL_FRect src={(t->w-w/s)*.5f,(t->h-h/s)*.36f,w/s,h/s};
        SDL_FRect dst=box(x,y,w,h);SDL_RenderTexture(renderer,t,&src,&dst);
        shade(x,y,w,h*.36,0x090819,110,0);
        shade(x,y+h*.65,w,h*.35,0x050613,0,230);
        if (!hero) fill(x,y,w,h,0x080b19,134);
    }
    void branding() {
        float x=27-std::min(160.f,left*.65f/scale);
        // Keep the wordmark legible, then fade into the scene below the title.
        float start=-left/scale;
        shade(start,-top/scale,455-start,230+top/scale,0x080817,130,0,true);
        for (int i=0;i<10;i++)
            shade(start,230+8.5f*i,455-start,8.5f,0x080817,130-13*i,0,true,117-13*i);
        fill(x,55,22,2,amber);
        label(u"COMMAND & CONQUER",x+29,47,260,18,10.5,white,MO_TRACK);
        label(u"MENTAL",x-6,62,350,91,72,white,MO_WORD);
        label(u"OMEGA",x-6,126,350,91,72,violet,MO_WORD);
        fill(x,216,42,1,amber);
        label(u"VIBE EDITION",x+51,205,241,22,10.8,white,MO_TRACK);
    }
    void chrome(const Text &title) {
        const float x=-left/scale,y=-top/scale,w=sw/scale,h=sh/scale;
        float rail=628;
        shade(rail-61,y,61,h,0x090716,0,154,true);
        fill(rail,y,w+x-rail,h,0x0b0b19,224);
        shade(rail,y,w+x-rail,h*.57,0x51406e,87,0);
        fill(rail,y,.8,h,0xc7b0ff,115);
        if (hero) branding();
        if (!find(1128)) {
            label(u"Ω",648,30,145,87,72,violet,MO_WORD,1);
            label(title,638,123,156,26,17,white,MO_HEADING,1);
            fill(690,157,52,.85,0xb79ade,155);
            fill(710,156,12,2,amber);
        } else {
            label(title,635,0,163,33,14,white,MO_HEADING,1);
        }
        if (auto *help=find(1685)) {
            const auto hint=setupHelp(*help);
            if (!hint.empty()) {
                shade(x,564,rail-x,36,ink,188,40,true);
                icon(u"info.circle",16,581,12,12,violet);
                label(hint,35,574,575,25,11,white,MO_BODY);
            }
        }
        if (find(1821)) label(u"VIBE EDITION",637,579,158,18,8.6,dim,MO_TRACK,1);
    }
    static const char16_t *symbol(const Text &t) {
        struct Mark {const char16_t *word,*icon;};
        static const Mark icons[]={
          {u"Single",u"person.fill"},{u"Internet",u"globe"},{u"Network",u"network"},
          {u"Options",u"slider.horizontal.3"},{u"Movie",u"film"},{u"Exit",u"power"},
          {u"Campaign",u"flag.fill"},{u"Load",u"folder.fill"},{u"Save",u"square.and.arrow.down"},
          {u"Skirmish",u"scope"},{u"Back",u"arrow.left"},{u"Main Menu",u"arrow.left"},
          {u"Start",u"play.fill"},{u"Resume",u"play.fill"},{u"Customize",u"map.fill"},
          {u"Keyboard",u"keyboard"},{u"Enhancement",u"sparkles"},{u"Delete",u"trash"},
          {u"Cancel",u"xmark"},{u"Join",u"arrow.right.circle"},{u"Create",u"plus"},
          {u"Sound",u"speaker.wave.2.fill"},{u"Random",u"shuffle"},{u"Accept",u"checkmark"}};
        for (auto &m:icons) if (t.find(m.word)!=Text::npos) return m.icon;
        return u"chevron.right";
    }
    void button(const C &c,const Text &t) {
        bool hover=hot(c),primary=c.enabled && (c.id==1559 || c.id==1733 || c.id==1667 ||
                   (c.id==1416 && lobby.players>1 && lobby.ready==lobby.players));
        bool nav=c.x>=635 && c.w>95;
        float pad=c.h>=35?3:1,x=c.x+1,y=c.y+pad,w=c.w-2,h=c.h-2*pad;
        if (nav && c.w>145) w-=std::max(0.f,8.f-(sw-left)/scale+800);
        if (setup && c.id==1439 && lobby.accepted && !c.enabled) {
            fill(x,y,w,h,0x162d30,246);
            border(x,y,w,h,0x86ebc2,148);
            icon(u"checkmark.circle",x+10,y,15,h,0x86ebc2);
            label(u"Ready",x+32,y,w-38,h,13,0xb6ffdc,MO_HEADING);
            label(u"Waiting for host",x,y+h+3,w,21,11,muted,MO_MEDIUM,1);
            return;
        }
        int tint=primary?amber:violet;
        fill(x,y,w,h,hover?0x574183:primary?0x492b31:0x212338,c.enabled?241:112);
        if (c.enabled) shade(x,y,w,h,tint,c.pressed?160:hover?97:primary?57:23,0,true);
        border(x,y,w,h,hover?white:tint,hover?240:primary?180:c.enabled?86:37);
        if (nav && c.enabled) fill(x,y+5,1.5,h-10,tint,hover||primary?255:140);
        if (nav) icon(symbol(t),x+8,y,13,h,hover?white:c.enabled?tint:dim);
        label(t,x+(nav?26:3),y,w-(nav?31:6),h,nav&&c.h>=35?12.6:11.4,
            c.enabled?white:dim,MO_HEADING,nav?0:1);
        if (setup && c.id==1439 && c.enabled && acceptedOnce && !lobby.accepted)
            label(u"Settings changed",x,y+h+3,w,21,11,amber,MO_MEDIUM,1);
    }

    static Text concise(const Text &t) {
        if (t==u"Random (??" u"?)") return u"Random";
        if (t==u"???") return u"?";
        if (t==u"---") return u"—";
        return t;
    }
    void value(const Text &s,int rgb,float x,float y,float w,float h,int color) {
        if (rgb>=0) {
            fill(x+3,y+3,w-6,h-6,rgb);
            border(x+3,y+3,w-6,h-6,white,102);
        } else {
            int pad=w<40?1:6;
            label(concise(s),x+pad,y,w-2*pad,h,11.4,color,MO_MEDIUM,w<40);
        }
    }
    void input(const C &c,const Text &text) {
        float x=c.x,y=c.y+1,w=c.w,h=c.h-2;
        bool combo=c.kind==MO_COMBO, active=c.dropped || (combo?c.enabled && hit(c.x+c.w-20,c.y,20,c.h):hot(c) || c.focus);
        fill(x,y,w,h,active?0x38304f:c.enabled?0x212437:0x161826,242);
        border(x,y,w,h,active?violet:edge,active?241:c.enabled?188:94);
        if (combo) {
            float arrow=std::min(19.f,w*.44f);
            value(text,c.color,x,y,w-arrow,h,c.enabled?white:dim);
            fill(x+w-arrow,y,arrow,h,0xb997ff,c.enabled?36:9);
            icon(c.dropped?u"chevron.up":u"chevron.down",x+w-arrow+4,y+3,arrow-8,h-6,c.enabled?violet:dim);
        } else {
            auto start=std::min(text.size(),size_t(std::max(0,c.scrollStart)));
            auto visible=text.substr(start);
            if (c.id==1344 && visible.empty() && !c.caretVisible)
                label(u"Type a message",x+6,y,w-12,h,10.5,dim,MO_BODY);
            label(visible,x+6,y,w-12,h,11.4,c.enabled?white:dim);
            if (c.caretVisible) {
                auto prefix=visible.substr(0,std::max(0,c.caret-int(start)));
                auto *t=prefix.empty()?nullptr:fetch(prefix,MO_MEDIUM,114);
                auto *full=visible.empty()?nullptr:fetch(visible,MO_MEDIUM,114);
                float k=full?std::min({.25f,(w-12)/full->w,h/full->h}):0;
                fill(x+6+(t?t->w*k:0),y+3,.9,h-6,amber);
            }
        }
    }
    void scroll(float x,float y,float w,float h,int total,int start,int rows) {
        if (w<5 || h<25) return;
        fill(x,y,w,h,0x191b2e);
        icon(u"chevron.up",x+4,y+3,w-8,10,violet);
        icon(u"chevron.down",x+4,y+h-13,w-8,10,violet);
        float bar=h-34,len=std::min(bar,std::max(9.f,bar*rows/std::max(1,total)));
        float py=y+17+(bar-len)*start/std::max(1,total-rows);
        fill(x+w*.43f,y+17,w*.14f,bar,edge);
        fill(x+w*.35f,py,w*.30f,len,violet);
    }
    void list(const C &c,bool drop) {
        int x=drop?c.dropX:c.x, y=drop?c.dropY:c.y;
        int w=drop?c.dropWidth:c.w,h=drop?c.dropHeight:c.h;
        int rh=std::max(1,c.itemHeight),sel=drop?c.dropSelected:c.selected;
        int rows=h/rh,first=std::max(0,c.top),end=std::min(c.count,first+rows);
        if (drop) fill(x-3,y-2,w+c.scrollWidth+8,h+6,0x030310,190);
        fill(x,y,w,h,drop?0x17182b:0x101322,drop?255:242);
        for (int i=first;i<end;i++) {
            uint16_t caption[512]{};int rgb=-1;
            if (!mo_control_item(c.id,i,caption,512,&rgb)) continue;
            int ry=y+(i-first)*rh;
            bool hover=hit(x,ry,w,rh);
            if (sel==i || hover) {
                fill(x,ry,w,rh,sel==i?0x4a3669:0x302d49);
                fill(x,ry,2,rh,sel==i?amber:violet);
            } else if (i%2) fill(x,ry,w,rh,0x6c6f99,18);
            auto name=str(caption);
            if (drop || rgb>=0) value(name,rgb,x+1,ry,w-2,rh,white);
            else label(name,x+6,ry,w-11,rh,10.8,sel==i?white:0xd9d9ea,MO_BODY);
        }
        int width=c.scrollWidth;
        if (!drop) for(int j=0;j<count;j++) {
            auto &adj=fields[j];
            if (!adj.id && abs(adj.x-x-w)<=3 && abs(adj.y-y)<=2) width=adj.w;
        }
        if (width) scroll(x+w,y,width,h,c.count,first,rows);
        bool focused=!drop && c.focus && (c.id==1771 || c.id==1363) && find(1771) && find(1363);
        border(x,y,w+width,h,(drop||focused)?violet:edge,(drop||focused)?255:184);
    }
    void check(const C &c,const Text &t) {
        float x=c.x+1,y=c.y+(c.h-14)*.5;
        if (c.id==1690 && setup && !missionMode) {
            const int level=std::abs(mo_tech_era());
            if (level && level<9) {
                icon(u"lock.fill",x+1,y,12,14,muted);
                label(u"Superweapons · Off",x+22,c.y,c.w-22,c.h,11.6,muted,MO_MEDIUM);
                return;
            }
        }
        bool on=c.checked>0;
        if(c.id==1888) label(u"Observe",x-74,c.y,68,c.h,11.4,on?violet:muted,MO_MEDIUM,2);
        int col=c.enabled?on?violet:edge:dim;
        fill(x,y,14,14,on?col:ink);border(x,y,14,14,hot(c)?white:col);
        if (on) icon(c.kind==MO_RADIO?u"circle.fill":u"checkmark",x+2,y+2,10,10,ink);
        label(t,c.x+23,c.y,c.w-23,c.h,11.6,c.enabled?hot(c)?violet:white:dim);
    }
    void slider(const C &c) {
        float center=c.y+c.h*.5f;
        float w=c.w-c.numberWidth-12;
        float ratio=std::clamp(float(c.pos-c.minimum)/std::max(1,c.maximum-c.minimum),0.f,1.f);
        float x=c.x+6,at=x+w*ratio;
        fill(x,center-1.5,w,3,edge);
        fill(x,center-1.5,w*ratio,3,c.enabled?violet:dim);
        fill(at-4,center-7,8,14,hot(c)?amber:white);
        fill(at-1,center-3,2,6,edge);
        if (c.numberWidth>0) {
            fill(c.x+c.w-c.numberWidth+2,c.y+1,c.numberWidth-2,c.h-2,0x29243e);
            label(numeral(c.pos),c.x+c.w-c.numberWidth+3,c.y,c.numberWidth-4,c.h,11.2,violet,MO_CODE,1);
        }
    }
    void faction(const C &c) {
        for (int j=0;j<count;j++) {
            auto &b=fields[j];
            if (b.kind!=MO_COMBO || b.x<c.x+c.w || b.x>c.x+c.w+21 || abs(b.y-c.y)>3) continue;
            // Mission lists omit disallowed factions. Resolve the displayed
            // row back to its original side before choosing the emblem.
            int side=b.selected;
            if (missionMode && side>0) {
                int row=0;
                for (int i=0;i<12;++i)
                    if ((mission[4] & (1<<i)) && ++row==side) {side=i+1;break;}
            }
            bool random=side<=0;
            int col=!b.enabled?0x696c84:random?muted:side<=3?0x80caff:side<=6?0xff8c84:
                            side<=9?0xd3a1ff:0x7be5ce;
            static const char16_t *marks[]={u"shuffle",u"star.fill",u"shield.fill",u"bolt.fill",u"flame.fill"};
            icon(marks[random?0:std::min(4,1+(side-1)/3)],c.x+14,c.y+4,c.w-28,c.h-5,col);
            return;
        }
    }
    void mapSelection(const C &modes,const C &maps) {
        // Read the selection directly, even if scrolling has moved it out of view.
        auto selection=[&](const C &list) {
            uint16_t text[256]{};
            bool valid=list.selected>=0 && list.selected<list.count &&
                       mo_control_item(list.id,list.selected,text,256,nullptr);
            Text position=valid?numeral(list.selected+1):u"–";
            label(position+u" / "+numeral(list.count),list.x+98,list.y-30,98,19,
                  10.6,list.focus?amber:violet,MO_CODE,2);
            return valid?str(text):Text{};
        };
        Text mode=selection(modes),name=selection(maps);
        shade(115,59,419,27,0x59427e,102,28,true);
        fill(115,59,2,27,amber);
        label(mode,126,59,127,27,12,violet,MO_MEDIUM);
        fill(261,65,.7,15,edge);
        label(name.empty()?(maps.count?u"Choose a map":u"No maps available"):name,
              271,59,257,27,13.5,white,MO_HEADING);
        uint16_t query[65]{};
        int matches=0;
        int rank=mo_map_query(query,65,maps.selected,&matches);
        if (rank<0) {
            icon(u"magnifyingglass",116,487,12,12,violet);
            label(u"Type to find a map",135,482,177,22,11.5,white);
            label(u"Scroll to browse  ·  Arrow keys to select",312,482,221,22,11,muted,MO_BODY,2);
        } else {
            int accent=matches?violet:amber;
            shade(115,481,246,24,0x59427e,118,34,true);
            fill(115,481,2,24,accent);
            icon(u"magnifyingglass",123,487,12,12,accent);
            Text search=str(query);
            if (search.size()>21) search=u"…"+search.substr(search.size()-20);
            label(search,142,482,137,22,11.5,white);
            label(matches?numeral(rank)+u" / "+numeral(matches):u"No matches",
                  280,482,78,22,10.7,accent,MO_MEDIUM,2);
            label(matches>1?u"↑ ↓  Cycle  ·  Esc  Clear":u"Esc  Clear",365,482,168,22,11,muted,MO_BODY,2);
        }
    }
    void missionSetup() {
        const bool solo=mission[7];
        const int low=solo?287:253, y=low-150;
        const int sides=__builtin_popcount(unsigned(mission[4])&0xfff);
        const int topY=find(1942)->y-8;
        panel(33,topY,580,find(1697)->y+(solo?35:61)-topY);
        panel(33,y,580,100);
        shade(33,y,580,100,0x523b77,78,0,true);
        icon(u"scope",54,y+14,14,14,amber);
        label(u"MISSION RULES",77,y+10,210,22,10,violet,MO_TRACK);
        Text players=solo?u"Single player":numeral(mission[3])+u" of 2 players joined";
        label(players,360,y+10,230,22,11,solo||mission[3]==2?muted:amber,MO_MEDIUM,2);
        Text teams=solo?u"You face ":u"You and your ally face ";
        label(teams+numeral(mission[0])+u" AI opponents",54,y+33,537,26,17,white,MO_HEADING);
        Text rules=u"The map sets teams and starting forces.  ";
        rules+=numeral(sides)+(sides==1?u" faction available":u" factions available");
        if (mission[8]) rules+=u"  ·  Naval combat off";
        label(rules,54,y+62,537,23,11.7,muted,MO_BODY);
        icon(u"lock.fill",36,low-35,10,13,violet);
        label(u"Locked settings use mission values.",54,low-40,505,23,11.2,white,MO_MEDIUM);
        panel(33,low-9,580,122);
        fill(274,low+2,.65,99,edge,125);
    }
    // The simulation enforces these rules. Keep adjustable settings in the
    // original controls and replace fixed ones with read-only values.
    bool missionField(const C &c) {
        const bool solo=mission[7], coop=mission[6];
        int first=find(1697)->y;
        if (c.y>=first+(solo?25:51) && c.y<(solo?278:244) &&
                (c.kind==MO_COMBO || (c.id>=1746 && c.id<=1761))) return true;
        auto locked=[&](const Text &key,const Text &value,bool right=false) {
            float x=right?301:71, w=right?232:183;
            icon(u"lock.fill",x+2,c.y+(c.h-11)*.5f,10,11,dim);
            label(key,x+22,c.y,w-83,c.h,11.4,muted,MO_BODY);
            label(value,x+w-60,c.y,60,c.h,11.4,white,MO_MEDIUM,2);
            return true;
        };
        switch(c.id) {
        case 1940: return solo;
        case 1901: case 1902:
            if (!solo) label(u"Allies",c.x,c.y,c.w,c.h,11.3,violet,MO_MEDIUM,1);
            return true;
        case 1698: case 1314:
            if (c.enabled || (mission[5]&0x1fff)==0x1fff) return false;
            label(u"Auto",c.x,c.y,c.w,c.h,11.3,muted,MO_MEDIUM,1);
            return true;
        case 1697: case 1296:
            if (c.enabled || __builtin_popcount(unsigned(mission[4])&0xfff)!=1) return false;
            label(str(c.text),c.x+5,c.y,c.w-10,c.h,11.4,white,MO_MEDIUM);
            return true;
        case 1358: return locked(u"Short game",coop?u"Off":u"On");
        case 1000: case 1683: return locked(u"MCV repacks",coop?u"Off":u"On");
        case 1357: case 1686: return (coop || missionMode==23) && locked(u"Crates",u"Off");
        case 1690:
            return mission[2]>=0 && locked(u"Superweapons",
                mission[2]==1?u"Minor only":mission[2]==2?u"Off":u"On");
        case 1828: case 1689: return coop;
        case 1321: return coop && locked(u"Game speed",u"4",true);
        case 1829: case 1691: return mission[1]>=0;
        case 1026: case 1297: return mission[1]>=0 && locked(u"Credits",numeral(mission[1]),true);
        case 1830: case 1692: return true;
        case 1359: case 1292: return locked(u"Starting forces",u"Mission",true);
        case 1693: return locked(u"Build by ally bases",u"On",true);
        default: return false;
        }
    }
    // Some maps have an extra watch-only seat at the bottom of the host
    // list. Check the choices too. A normal eighth seat can also be closed.
    const C *observerSlot() const {
        if (!setup || missionMode || !find(1416)) return nullptr;
        auto *slot=find(1048);
        if (!slot || slot->kind!=MO_COMBO || slot->count!=2) return nullptr;
        if (lobby.seats[7]!=MOLobby::Closed && lobby.seats[7]!=MOLobby::Observer) return nullptr;
        uint16_t entry[48]={};
        return mo_control_item(slot->id,0,entry,48,nullptr) && str(entry)==u"Open Observer" ? slot : nullptr;
    }
    Text observerHint() const {
        for (auto state:lobby.seats)
            if (state==MOLobby::Computer) return u"Opening this slot removes all computer opponents.";
        return u"An observer can watch the battle without playing.";
    }
    #include "mo_era.inc"
    void body(const C &header) {
        if (hero) return;
        if (missionMode) {missionSetup();return;}
        if (setup) {
            auto &head=*find(1942);
            auto *start=find(1358);
            int y=head.y-8,low=start?start->y:287;
            int bottom=head.y+22;
            for (int j=0;j<count;j++) if (fields[j].kind==MO_COMBO && fields[j].y<low)
                bottom=std::max(bottom,fields[j].y+fields[j].h);
            panel(33,y,580,bottom-y+std::clamp(low-bottom-10,1,10));
            if (auto *slot=observerSlot()) {
                int prior=head.y+22;
                for (int j=0;j<count;j++) if (fields[j].kind==MO_COMBO && fields[j].y<slot->y)
                    prior=std::max(prior,fields[j].y+fields[j].h);
                if (slot->y-prior>=29) {
                    label(u"OBSERVER SLOT",slot->x,slot->y-25,144,20,9.6,violet,MO_TRACK);
                    label(observerHint(),slot->x+153,slot->y-25,370,20,10.6,muted,MO_MEDIUM);
                }
            }
            if (start) {
                int last=low+20;
                for (int j=0;j<count;j++) if (fields[j].kind==MO_CHECK && fields[j].y<low+134)
                    last=std::max(last,fields[j].y+fields[j].h);
                panel(33,low-9,580,last-low+18);
                fill(274,low+2,.65,last-low-4,edge,125);
            }
            if (head.y>25 && bottom<low-50) {
                label(u"MATCH SETTINGS",34,low-37,260,21,9.7,violet,MO_TRACK);
            }
        } else if (find(1774) && find(1775)) {
            for (int id=1774;id<=1777;id++) if(auto *p=find(id))
                panel(16,p->y-12,590,id==1776?126:110);
        } else if (find(1770)) {
            panel(114,245,401,84);
        } else if (find(1363) || find(1029) || find(1224)) {
            panel(61,18,526,495);
            auto *modes=find(1771), *maps=find(1363);
            if (modes && maps && modes->kind==MO_LIST && maps->kind==MO_LIST)
                mapSelection(*modes,*maps);
        } else if (find(32638)) {
            panel(6,5,610,552);
            settingsGuide();
        } else if (find(1342)) {
            fill(0,0,628,565,ink,130);
        } else if (count>9) {
            panel(8,14,607,540);
        }
    }


    // Keep the game's dialog and all its hit targets intact. Preview
    // the effect of a row before the player commits to a new setting.
    std::string lastHelp;
    Text detailText;
    void settingsGuide() {
        const C *preset=find(32576);
        const C *hint=find(32624);
        if (!preset || !hint) return;
        Text name=str(preset->text);
        if (name.find(u"Preset: ")==0) name.erase(0,8);
        label(u"PRESET",431,14,72,21,9.1,muted,MO_TRACK,2);
        label(name,515,13,83,22,12.5,violet,MO_HEADING);
        fill(25,39,566,.7,edge,128);
        fill(425,52,.75,342,edge,155);
        const auto section=[&](int id,float y,const Text &symbol,const Text &title,const Text &body) {
            const auto *b=find(id);
            const int tint=b && hot(*b)?amber:name==title?violet:muted;
            icon(symbol,444,y,17,17,tint);
            label(title,468,y-2,126,21,12.1,tint,MO_HEADING);
            label(body,444,y+23,147,82,11.8,muted,MO_HELP,0,6);
        };
        section(32512,66,u"arrow.counterclockwise",u"Original",
                u"Resets zoom and interface size to 1×. Restores classic controls and sharp scaling.");
        fill(444,202,147,.7,edge,125);
        section(32513,227,u"sparkles",u"Enhanced",
                u"Enables vertical sync, smooth scaling, blurred menu backgrounds, Shift queues and 2× vehicles.");

        // An open list takes precedence over any controls behind it.
        int row=-1;
        for(int i=0;i<16;++i) {
            const auto *box=find(32528+i), *text=find(32544+i);
            if (!box || !text) continue;
            if (box->dropped) {row=i;break;}
            if (hit(text->x,box->y,box->x+box->w-text->x,box->h)) row=i;
        }
        Text title=u"Setting details", detail=str(hint->text);
        if (row>=0) {
            const C &box=*find(32528+row);
            fill(24,box.y,2,box.h,violet);
            title=str(find(32544+row)->text);
            const char *help=ra2_enh_help(row);
            if (help && *help) {
                if (lastHelp!=help) {
                    lastHelp=help;
                    char *utf16=SDL_iconv_string("UTF-16LE","UTF-8",help,lastHelp.size()+1);
                    detailText.clear();
                    if (utf16) {
                        detailText=str(reinterpret_cast<const uint16_t *>(utf16));
                        SDL_free(utf16);
                    }
                }
                if (!detailText.empty()) detail=detailText;
                if (title==u"Queue five with Shift") {
                    detail=box.selected==1 ? u"Shift-click a unit to queue five." :
                                             u"Turn this on to queue five units with Shift-click.";
                    detail+=u" Right-click to pause, then Shift-right-click to cancel all orders of that type.";
                }
            }
        }
        if (detail.empty()) detail=u"Move over a setting to see what it changes. Select OK to apply your choices.";
        fill(25,419,566,.8,edge,155);
        icon(u"info.circle",37,442,15,15,violet);
        label(title,60,438,516,24,12.5,white,MO_HEADING);
        label(detail,60,462,514,43,12,muted,MO_HELP,0,3);
    }

    void campaign(const C &c,bool blue) {
        int tint=blue?0x9fd8ff:0xffaf8e;
        float x=c.x,y=c.y,w=c.w,h=c.h;
        auto *t=fetch(u"Stormfront",MO_ART);
        SDL_FRect src=blue?SDL_FRect{t->w*.34f,0,t->w*.60f,t->h*.422f}:
                           SDL_FRect{0,t->h*.42f,t->w*.71f,t->h*.497f};
        auto dst=box(x,y,w,h);
        SDL_RenderTexture(renderer,t,&src,&dst);
        shade(x,y,w,h,blue?0x101f43:0x44191b,255,hot(c)?35:127,true);
        border(x,y,w,h,hot(c)?white:tint);
        fill(x,y+18,2,h-36,tint);
        icon(blue?u"shield.lefthalf.filled":u"star.fill",x+19,y+18,27,29,tint);
        label(blue?u"ALLIED":u"SOVIET",x+17,y+46,w-60,50,36,white,MO_WORD);
        label(u"CAMPAIGN",x+20,y+91,200,20,11,tint,MO_TRACK);
        icon(u"arrow.right",x+w-36,y+50,20,36,white);
    }
    void caption(const C &c,const Text &t) {
        int id=c.id,x=c.x,y=c.y,w=c.w,h=c.h;
        if (id==1684 || id==1685 || id==1818 || id==1820 || id==1821) return;
        if (id==1128) {
            panel(x-3,y-3,w+6,h+6);
            if (!map.draw(renderer,box(x,y,w,h),find(1568)!=nullptr)) original(c);
            else if (map.placeholder) icon(u"map",x+w*.5-12,y+h*.5-12,24,24,muted);
            border(x,y,w,h,edge);
        } else if (id==1887 && find(1888)) {
            icon(find(1888)->checked?u"eye.fill":u"eye.slash",x,y,w,h,violet);
        } else if (setup && id>=1754 && id<=1761) {
            faction(c);
        } else if (find(1770) && (id==1770 || id==1772)) {
            campaign(c,id==1770);
        } else if (id==1772 || id==1448) {
            label(t,x-6,y,w+12,h,id==1772?10.5:12.3,id==1772?violet:white,
                      id==1772?MO_TRACK:MO_HEADING,1,id==1772?1:2);
        } else if (setup && id>=1937 && id<=1942) {
            label(t,x,y,w,h,10.7,violet,MO_HEADING);
            if (id==1942 && lobby.players>1) {
                label(numeral(lobby.ready)+u" of "+numeral(lobby.players)+u" ready",
                      x+49,y,w-49,h,10.6,lobby.ready==lobby.players?0x86ebc2:amber,MO_MEDIUM,2);
            }
        } else if ((id>=1774 && id<=1777) || id==32638) {
            icon(id==1774?u"display":id==1775?u"gamecontroller":id==1777?u"speaker.wave.2":u"slider.horizontal.3",x,y,15,h,violet);
            label(t,x+23,y-2,w-23,h+4,14,white,MO_HEADING);
        } else if (id==1036 || (id==-1 && w>=380 && y<100)) {
            label(t,x,y-3,w,h+6,18,white,MO_HEADING,1);
        } else if (t.empty()) {
            if (setup && id>=1746 && id<=1753) {
                const auto seat=lobby.seats[id-1746];
                const char16_t *mark=u"person.crop.circle";
                int tint=dim;
                switch (seat) {
                case MOLobby::Closed: mark=u"lock.fill"; break;
                case MOLobby::Observer: mark=u"eye"; break;
                case MOLobby::Computer: mark=u"cpu";tint=muted;break;
                case MOLobby::Host: mark=u"crown.fill";tint=violet;break;
                case MOLobby::Waiting: mark=u"clock";tint=amber;break;
                case MOLobby::Ready: mark=u"checkmark.circle";tint=0x86ebc2;break;
                case MOLobby::Empty: original(c);return;
                case MOLobby::Open: break;
                }
                icon(mark,x+6,y+4,w-12,h-8,tint);
            }
        } else if (id==1456 || (id==65535 && !find(1684))) {
            label(t,x-5,y-7,w+10,h+14,15,white,MO_HEADING,1,4);
        } else {
            bool right=id==1648 || id==1650 || id==1651;
            bool title=id==1959 || id==1960;
            label(t,x,y,w,h,setup?11.5:11.3,right?violet:title?white:muted,MO_MEDIUM,
                  right?2:(title||h>39)?1:0,h>40?std::max(2,h/12):1);
        }
    }
    // Only before the first dialog. Never hide a briefing, score, loading
    // progress, movie, or an unrecognised prompt behind this splash.
    bool entered=false;
    void splash() {
        if (entered || ra2_enh_game_in_play() || ra2_enh_loading_shown()) return;
        int ww=0,hh=0;
        if (!SDL_GetCurrentRenderOutputSize(renderer,&ww,&hh) || ww<1 || hh<1) return;
        ++tick;
        if (auto *t=fetch(u"Stormfront",MO_ART)) {
            sw=ww;sh=hh;scale=std::min(sw/800,sh/600);
            left=(sw-scale*800)*.5f;top=(sh-scale*600)*.5f;
            hero=true;
            background(t,-left/scale,-top/scale,sw/scale,sh/scale);
            branding();
        }
    }
    bool present(float d,bool eraOnly=false) {
        entered=true;
        count=mo_controls(fields,int(std::size(fields)));
        if (!count) return false;
        auto *header=find(1684);
        auto *prompt=find(1456);
        bool ask=prompt && prompt->text[0] && count<=7;
        bool abort=find(65535) && find(1670);
        if (!header && !ask && !abort) return false;
        int r[4]{};
        if (!ra2port_top_dialog_rect(r)) return false;
        // The menu is laid out at the engine's logical size and can be centred
        // inside a larger surface. Project from two points inside that surface.
        int ox=(header || abort)?r[0]:0,oy=(header || abort)?r[1]:0;
        if (ask) {ox=prompt->x-235;oy=prompt->y-201;}
        float a,b,u,v;
        game_to_window(ox,oy,&a,&b);game_to_window(ox+100,oy+100,&u,&v);
        left=a*d;top=b*d;scale=(v-b)*d/100;
        if (scale<=0 || fabsf(u-a-v+b)>.8f) return false;
        int ww,hh; SDL_GetCurrentRenderOutputSize(renderer,&ww,&hh);sw=ww;sh=hh;
        for (int i=0;i<count;i++) {
            auto &c=fields[i];
            c.x-=ox;c.y-=oy;c.dropX-=ox;c.dropY-=oy;
        }
        originX=ox;originY=oy;
        ++tick;
        hero=find(1818); setup=find(1942) && find(1697);
        missionMode=setup?mo_mission_info(mission):0;
        lobby={};
        if (!eraOnly && setup && (find(1416) || find(1439))) mo_lobby_status(&lobby);
        if (!setup || !find(1439) || lobby.players<2) acceptedOnce=false;
        else if (lobby.accepted) acceptedOnce=true;
        // Even with classic graphics, a saved limit must stay visible and
        // editable. Keep the rest of that dialog in the original renderer.
        auto *t=eraOnly ? nullptr : fetch(u"Stormfront",MO_ART);
        if (!t) {
            if (!setup || !mo_tech_era()) return false;
            eraControl();
            if (auto *s=find(1690); s && !missionMode && std::abs(mo_tech_era())<9) {
                // Cover the entire classic checkbox (including its saved
                // check mark) until the match allows superweapons again.
                fill(s->x-1,s->y-1,s->w+2,s->h+2,ink);
                check(*s,u"Superweapons");
                if (hit(s->x-1,s->y-1,s->w+2,s->h+2)) return true;
            }
            return hit(mo_era::x,mo_era::y,mo_era::w,mo_era::h);
        }
        background(t,-left/scale,-top/scale,sw/scale,sh/scale);
        if (header) {
            auto title=str(header->text);
            if (title.empty() && find(1860)) title=u"Movies";
            chrome(title);body(*header);
        } else if (ask) panel(170,161,460,305);
        else {chrome(u"Abort Mission");panel(87,217,465,140);}
        for (int i=0;i<count;i++) {
            auto &c=fields[i];
            if (c.w<=0 || c.h<=0) continue;
            if (missionMode && missionField(c)) continue;
            auto s=str(c.text);
            if (c.id==32638) s=u"Vibe Edition settings";
            if ((c.id==32576 || c.id==32624) && find(32638) && find(32576) && find(32624)) continue;
            if (c.id==1456 && s.find(u"exit Yuri")!=Text::npos) s=u"Exit Mental Omega — Vibe Edition?";
            if (c.id==1769 || (c.id==-1 && c.h>140)) {
                border(c.x,c.y+7,c.w,c.h-7,edge,140);
                if (s.empty()) s=c.id==1769?u"Description":c.y<200?u"LAN Settings":u"Firewall Settings";
                label(s,c.x+8,c.y+(c.id==1769?8:-10),c.w-16,17,10.5,violet);
                continue;
            }
            switch(c.kind) {
            case MO_BUTTON:
                if (s.empty()) original(c); else button(c,s);
                break;
            case MO_CHECK:case MO_RADIO:check(c,s);break;
            case MO_COMBO:case MO_EDIT:input(c,s);break;
            case MO_LIST:list(c,false);break;
            case MO_SLIDER:slider(c);break;
            case MO_STATIC:caption(c,s);break;
            default:if (c.id) original(c);break;
            }
        }
        eraControl();
        for(int i=0;i<count;i++) if(fields[i].dropped) list(fields[i],true);
        return true;
    }
    int originX=0,originY=0;
};
MOMenu hdMenu;
}
