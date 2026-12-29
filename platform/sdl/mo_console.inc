// SPDX-License-Identifier: GPL-3.0-or-later
// Retina overlay. All rectangles come from the engine; this layer never
// implements input, changes production, or paints over the tactical map.
#include "mo_faces.h"
#include "mo_portraits.hpp"
#include "mo_interface.inc"
#include <array>

// Engine-owned close/open thumb rectangles, recalculated for each display
// layout. Keep the game headers (and their Win32 types) out of the host.
template<class T> class TRect;
extern TRect<int> *DAT_00B0FC60, *DAT_00B0FC64;
namespace {
struct MOConsole {
    struct Card {int x,y,state; uint16_t name[96];};
    Card cards[60]{};
    struct Portrait {const mo_portrait::Cell *art;bool veteran;} portraits[60]{};
    mo_portrait::Bank bank;
    struct Order {int percent=-1,queue=0;uint16_t caption[96]{};} orders[60]{};
    struct Tool {int x,y,w,h;bool active,enabled;} tools[10]{}; // six tools, then four production tabs
    int count=0,tab=0,credits=-1,available=0,flash=0;
    int output=-1,demand=-1,level=10;
    uint16_t balance[96]{},total[96]{},era[96]{};
    bool thumb=false;
    struct Key { int x,y,w,h; } keys[11]{};
    struct Entry {
        uint16_t name[96];
        int w,h,kind,state;
        unsigned used;
        SDL_Texture *texture;
    };
    std::array<Entry,192> tiles{};
    unsigned serial=0;
    static void copy(uint16_t *out,const void *ptr) {
        auto *s=static_cast<const uint16_t *>(ptr);
        int i=0;
        if (s) for (;i<95 && s[i];++i) out[i]=s[i];
        out[i]=0;
    }
    void release() {
        hdMenu.release();
        bank.release();
        if(seal) SDL_DestroyTexture(seal);
        seal=nullptr; checkedSeal=false;
        for (auto &e:tiles) { if (e.texture) SDL_DestroyTexture(e.texture); e={}; }
    }
    SDL_Texture *tile(int kind,int w,int h,int state,const uint16_t *text) {
        auto *old=&tiles[0];
        for (auto &e:tiles) {
            if (!e.used) {old=&e;break;}
            if (e.w==w && e.h==h && e.kind==kind && e.state==state) {
                int i=0;
                while (text[i] && text[i]==e.name[i]) ++i;
                if (text[i]==e.name[i]) {
                    if (mo_overlay::reuse(e.texture,e.used,serial)) return e.texture;
                    old=&e;
                    break;
                }
            }
            if (e.used<old->used) old=&e;
        }
        auto b=mo_panel_tile(kind,w,h,state,text);
        if (old->texture) SDL_DestroyTexture(old->texture);
        auto *t=mo_overlay::upload(renderer,b,false);
        *old={{},w,h,kind,state,serial,t};
        copy(old->name,text);
        return t;
    }
    bool cursor=false;
    float density=1;
    static bool hit(int x,int y,int w,int h) {
        return pointer_x>=x && pointer_x<x+w && pointer_y>=y && pointer_y<y+h;
    }
    SDL_FRect rect(float x,float y,float w,float h) const {
        float x0,y0,x1,y1;
        game_to_window(x,y,&x0,&y0);
        game_to_window(x+w-.01f,y+h-.01f,&x1,&y1);
        return {roundf(x0*density),roundf(y0*density),roundf((x1-x0)*density),roundf((y1-y0)*density)};
    }
    void draw(int kind,int x,int y,int w,int h,int state,const uint16_t *name) {
        if (w<1 || h<1) return;
        auto r=rect(x,y,w,h);
        if (r.w<=1 || r.h<=1) return;
        if (auto *t=tile(kind,w,h,state,name)) {
            if (SDL_RenderTexture(renderer,t,nullptr,&r)) cursor|=hit(x,y,w,h);
        }
    }
    void rules(int x,int y,int w,int h,Uint8 r,Uint8 g,Uint8 b,Uint8 a) {
        auto dst=rect(x,y,w,h);
        SDL_SetRenderDrawColor(renderer,r,g,b,a);
        SDL_RenderRect(renderer,&dst);
    }
    void icon(int x,int y,int w,int h,const char *key,int category=-1) {
        uint16_t name[96]{};
        for (int k=0;key[k] && k<95;++k) name[k]=uint8_t(key[k]);
        bool hover=hit(x,y,w,h);
        if (category<0) {
            draw(2,x,y,w,h,hover?2:0,name);
            return;
        }
        // Disabled wins over the remembered selection and over pointer hover.
        int mask=1<<category;
        int state=(available&mask) ?
            ((tab==category?2:0)|(hover?4:0)|(flash&mask?8:0)) : 1;
        draw(6,x,y,w,h,state,name);
    }
    // Sample layout only from the running sidebar. In split mode it has a
    // different scale and height from the view of the battlefield.
    void solid(int x,int y,int w,int h,int color,int alpha=255) {
        if (w<=0 || h<=0) return;
        auto dst=rect(x,y,w,h);
        SDL_SetRenderDrawColor(renderer,color>>16,color>>8,color,alpha);
        // The game cursor is already on the base picture. Opaque trim can
        // cover its tip between controls, even when there is no button there.
        if (SDL_RenderFillRect(renderer,&dst) && alpha==255)
            cursor|=hit(x,y,w,h);
    }
    // The live radar, movies and score overlays must always take priority.
    int standby=-1;
    SDL_Texture *seal=nullptr;
    bool checkedSeal=false;
    struct Gauge {int y,max,green,yellow,red,flash;} gauge{};
    void instruments(int side,int height,int top) {
        if (!checkedSeal) {
            checkedSeal=true;
            auto base=SDL_GetBasePath();
            auto img=base?SDL_LoadPNG((std::string(base)+"Interface/Insignia.png").c_str()):nullptr;
            if(img && img->w==2400 && img->h==440) {
                seal=SDL_CreateTextureFromSurface(renderer,img);
                if(seal) SDL_SetTextureScaleMode(seal,SDL_SCALEMODE_LINEAR);
            }
            if(img) SDL_DestroySurface(img);
        }
        if(seal && unsigned(standby)<4) {
            auto dst=rect(side+9,46,150,112);
            SDL_FRect src{600.f*standby+.5f,.5f,599,439};
            if (SDL_RenderTexture(renderer,seal,&src,&dst))
                cursor|=hit(side+9,46,150,112);
        }
        auto g=gauge;
        int count=g.red+g.yellow+g.green;
        if (g.max<=0 || g.max>height/3 || g.y<top-12 || g.y+3*g.max>height+4 ||
            g.red<0 || g.yellow<0 || g.green<0 || count>g.max) return;
        solid(side,top,17,height-top,0x10121f);
        solid(side+4,g.y,9,g.max*3,0x262a3c);
        int pos=g.y+3*(g.max-count);
        auto strip=[&](int size,int color,int edge) {
            if (!size) return;
            solid(side+4,pos,9,size*3,color);
            solid(side+5,pos,1,size*3,edge,168);
            solid(side+11,pos,2,size*3,0x101220,73);
            pos+=size*3;
        };
        strip(g.green,0x35c39a,0xbaffe8);
        strip(g.yellow,0xefb358,0xffef9b);
        strip(g.red,0xe95648,0xffb493);
        for(int i=1;i<g.max;i+=5) solid(side+4,g.y+i*3,9,1,0x10121f,182);
        if (count) {
            int level=g.y+3*(g.max-count);
            solid(side+3,level,11,g.flash?3:1,0xf1f7ff,g.flash?255:170);
        }
        cursor|=hit(side,top,17,height-top);
    }
    // Draw the bezel outside the live surface. The previous fixed rectangle
    // sat across the map itself, independent of where the camera had moved.
    void radarBezel(int side) {
        const bool emblem=seal && unsigned(standby)<4;
        const int trim=emblem?0xc0a7ff:0x86d5e7;
        // Insignia artwork begins at row 46. The tactical feed begins at
        // row 48 and the first radar click row is 49.
        solid(side,40,168,emblem?6:8,0x10121f);
        solid(side,46,9,115,0x10121f);
        solid(side+159,46,9,115,0x10121f);
        solid(side,158,168,6,0x10121f);
        rules(side+8,45,152,114,97,109,136,188);
        for(int right=0;right<=1;right++) {
            int x=side+(right?159:8);
            for (int low=0;low<=1;low++) {
                int y=low?158:45;
                solid(x-(right?9:0),y,10,1,trim);
                solid(x,y-(low?6:0),1,7,trim);
            }
            for(int y=78;y<=126;y+=12)
                solid(x+(right?3:-5),y,3,1,0x555771);
        }
    }
    void commands(int side,int bottom) {
        int limit=side,height=pic_h-bottom;
        for (const auto &r:regions)
            if (r.sy==bottom && r.sx==0) {limit=int(r.sw);height=int(r.sh);}
        if (limit<100 || height<16 || height>40) return;
        auto *button=thumb ? DAT_00B0FC60 : DAT_00B0FC64;
        if (!button) return;
        // TRect<int> is X, Y, Width, Height. Copy only the coordinates and
        // validate before drawing, including during a display-mode change.
        int b[4]{};
        memcpy(b,button,sizeof b);
        if (b[0]<0 || b[1]<bottom || b[2]<10 || b[2]>80 || b[3]<10 || b[3]>40 ||
            b[0]>limit-b[2] || b[1]>=bottom+height) return;
        static const char *const names[]={"scope","flag.fill","hands.clap.fill","arrow.down.to.line","shield.fill",
             "point.topleft.down.to.point.bottomright.curvepath","stop.fill","1.circle","2.circle","3.circle","square.on.square"};
        auto valid=[&](Key k) {
            return k.w>12 && k.w<=65 && k.h>10 && k.h<=32 && k.y>=bottom &&
                   k.y+k.h<=bottom+height && k.x>=0 && k.x+k.w<=limit;
        };
        int edge=0;
        if(thumb) for(auto k:keys) if (valid(k)) edge=std::max(edge,k.x+k.w);
        if (thumb && !edge) return;
        solid(0,bottom,limit,height,0x10121f);
        solid(0,bottom,limit,1,0x52486b);
        cursor|=hit(0,bottom,limit,height);
        icon(b[0],b[1],b[2],std::min(b[3],bottom+height-b[1]),thumb?"chevron.right.2":"chevron.left.2");
        if(thumb) for (int j=0;j<11;++j) {
            auto k=keys[j];
            if (valid(k)) icon(k.x,k.y,k.w,k.h,names[j]);
        }
        int end=thumb?limit:b[0];
        if (thumb) edge=std::max(edge,b[0]+b[2]);
        // Use only the empty stretch after the last actual command. Keep
        // the shortfall visible on small windows, even without the totals.
        if (height>=18) {
            auto metric=[&](int width,int tint,const uint16_t *label) {
                if (!*label || end-edge<width+15) return;
                solid(edge+6,bottom+(height-12)/2,1,12,0x494461);
                draw(11,edge+10,bottom+(height-18)/2,width,18,tint,label);
                edge+=width+10;
            };
            metric(78,0,era);
            if (*balance) {
                if (end-edge>=242) metric(125,1,total);
                metric(92,demand>output ? 2 : output==demand ? 3 : 4,balance);
            }
        }
        if(end-edge>235 && height>=20) {
            uint16_t empty[]={0};
            int y=bottom+(height-18)/2;
            solid(edge+11,bottom+height/2,end-edge-214,1,0x3a354e);
            draw(3,end-192,y,181,18,0,empty);
        }
    }
    void consoleFrame(int side,int top) {
        // Preserve the live map, faction insignia and power gauge.
        // Command icons follow the hit boxes reported by the engine.
        if (credits>=0) {
            uint16_t blank[]={0};
            draw(8,side,0,168,19,0,blank);
        }
        solid(side,top-32,168,32,0x10121f);
        int height=pic_h;
        for (const auto &r:regions) if (r.sx==side && r.sy==0) height=int(r.sh);
        instruments(side,height,top);
        int end=std::min(height,top+(count/2)*50);
        radarBezel(side);
        // Each faction can position the production columns differently.
        // Batch the rail and inter-row gaps, leaving all 60 x 48 portrait
        // interiors untouched for a native cameo without a replacement.
        int left=cards[0].x,right=count>=2?cards[1].x:0;
        if (left>=17 && right>=left+60 && right<=107 && end>top) {
            std::array<SDL_FRect,33> gaps{};
            int n=0;
            bool overGap=false;
            auto gap=[&](int x,int y,int w,int h) {
                if (w<=0 || h<=0) return;
                gaps[n++]=rect(side+x,y,w,h);
                overGap|=hit(side+x,y,w,h);
            };
            gap(17,top-1,left-17,end-top+1);
            gap(left+60,top-1,right-left-60,end-top+1);
            gap(right+60,top-1,168-right-60,end-top+1);
            int last=top-1;
            for(int j=0;j+1<count;j+=2) {
                int y=cards[j].y;
                if (y!=cards[j+1].y || y<last || y>=end) break;
                gap(left,last,right+60-left,y-last);
                last=y+48;
            }
            SDL_SetRenderDrawColor(renderer,16,18,31,255);
            if (SDL_RenderFillRects(renderer,gaps.data(),n)) cursor|=overGap;
        } else solid(side+148,top,20,end-top,0x10121f);
        solid(side+156,top+3,1,end-top-8,0x37374f);
        if (tools[2].w && tools[3].w && tools[2].y>=end-1 && tools[2].y<height) {
            solid(side+17,end-1,151,height-end+1,0x10121f);
            solid(side+17,end,151,1,0x474360);
        }
        if (tools[0].w && tools[1].w) solid(side,164,168,top-196,0x10121f);
        if (tools[4].w && tools[5].w) solid(side,19,168,21,0x10121f);
        for(int i=0;i<6;i++) {
            auto &b=tools[i];
            int x=b.x<168?side+b.x:b.x;
            if(x<side || x+b.w>side+168 || b.y<15 || b.y+b.h>height ||
               b.w<14 || b.h<10 || b.h>40) continue;
            uint16_t name[96]{};
            const char *keys[]={"wrench.fill","dollarsign.circle","chevron.up","chevron.down",
                                b.active?"doc.text.fill":"person.2.fill","gearshape.fill"};
            const char *key=keys[i];
            for(int j=0;key[j];j++) name[j]=key[j];
            int state=!b.enabled?1:(i<2 && b.active)?2:hit(x,b.y,b.w,b.h)?4:0;
            draw(10,x,b.y,b.w,b.h,state,name);
        }
    }
    void status(int x,int y,int index,int rgb) {
        auto &o=orders[index];
        if (o.percent<0 && !o.queue && !o.caption[0]) return;
        uint16_t value[96]{};
        if(o.caption[0]) copy(value,o.caption);
        else if(o.percent>=0) {
            char number[16];
            snprintf(number,sizeof number,"%d%%",o.percent);
            for(int k=0;number[k];k++) value[k]=number[k];
        }
        if (value[0]) draw(7,x,y,o.queue?39:60,14,0,value);
        if (o.queue) {
            char number[16];snprintf(number,sizeof number,"%d",o.queue);
            int k=0;for(;number[k];k++) value[k]=number[k];
            value[k]=0;
            draw(7,x+39,y,21,14,2,value);
        }
        if (o.percent>=0) {
            solid(x,y+34,60,2,0x0c0e20);
            solid(x,y+34,(60*std::min(o.percent,100)+50)/100,2,rgb);
        }
    }
    void present(float d,int side,int bottom) {
        bool menu=ra2port_menu_shown();
        const char *preset=getenv("MO_GRAPHICS");
        bool modernMenu=preset && (!strcmp(preset,"modern") || !strcmp(preset,"performance"));
        bool eraOnly=menu && !modernMenu && mo_tech_era();
        if ((!mo_world::scene.enabled && !eraOnly && !(modernMenu && (menu || !hdMenu.entered))) || ra2port::movie_playing()) return;
        if(modernMenu || mo_world::scene.enabled) bank.load(renderer);
        ++serial;density=d;cursor=false;
        SDL_SetRenderDrawBlendMode(renderer,SDL_BLENDMODE_BLEND);
        if (eraOnly) {
            cursor=hdMenu.present(d,true);
        } else if (!menu && modernMenu && !hdMenu.entered && !ra2_enh_game_in_play()) {
            hdMenu.splash();
        } else if (menu && modernMenu && hdMenu.present(d)) {
            cursor=true;
        } else if (menu) {
            MOFace faces[48];
            int n=mo_faces(faces,48);
            for (int j=0;j<n;j++) {
                auto &b=faces[j];
                if (b.pressed==2) {
                    draw(5,b.x,b.y,b.w,b.h,0,b.text);
                    continue;
                }
                int f=b.disabled?1:b.pressed?6:hit(b.x,b.y,b.w,b.h)?2:0;
                int pad=b.h>=35?4:0;
                draw(0,b.x+1,b.y+pad,b.w-2,b.h-2*pad,f,b.text);
            }
        } else if (side>0 && bottom>0 && pic_w-side==168 && count>0) {
            auto &first=cards[0];
            if (first.x>0 && first.x<49 && first.y>175 && first.y<300) {
                int top=first.y;
                consoleFrame(side,top);
                if (credits>=0) {
                    // Keep a fixed cache of ten glyphs as the counter rolls.
                    char number[16];
                    int len=snprintf(number,sizeof number,"%d",credits);
                    uint16_t digit[2]={};
                    for (int i=0;i<len;++i) {
                        digit[0]=number[i];
                        draw(4,side+84-9*len/2+9*i,2,9,15,0,digit);
                    }
                }
                for (int j=0;j<count;++j) {
                    const Card &c=cards[j];
                    if (c.x<1 || c.x>107 || c.y<top || c.y+48>pic_h) continue;
                    int x=side+c.x;
                    if (c.name[0]) {
                        bool focus=!(c.state&mo_card::locked) && hit(x,c.y,60,48);
                        int state=(c.state&~mo_card::hover)|(focus?mo_card::hover:0);
                        int rgb=mo_card::accent(state);
                        auto &p=portraits[j];
                        if(bank.paint(renderer,p.art,rect(x,c.y,60,36),state&mo_card::locked)) {
                            cursor|=hit(x,c.y,60,36);
                            if(p.veteran) {
                                solid(x+1,c.y+23,13,10,0x121828,218);
                                for(int k=0;k<5;k++) solid(x+3+k,c.y+25+k,9-2*k,2,
                                    (state&mo_card::locked)?0x9397a6:0xffdf7c);
                            }
                        }
                        status(x,c.y,j,rgb);
                        draw(1,x,c.y+36,60,12,state,c.name);
                        bool ordered=state&(mo_card::producing|mo_card::held|mo_card::ready);
                        rules(x-1,c.y-1,62,50,rgb>>16,(rgb>>8)&255,rgb&255,focus||ordered?255:114);
                        if (focus || (state&mo_card::producing))
                            rules(x,c.y,60,48,rgb>>16,(rgb>>8)&255,rgb&255,235);
                    } else {
                        draw(9,x-1,c.y-1,62,50,0,c.name);
                    }
                }
                static const char *const tabs[]={"building.2.fill","shield.lefthalf.filled","person.fill","car.fill"};
                for (int j=0;j<4;++j) {
                    const auto &b=tools[6+j];
                    if (b.x>=side && b.x+b.w<=side+168 && b.y>0 && b.y+b.h<=pic_h && b.w>0 && b.h>0)
                        icon(b.x,b.y,b.w,b.h,tabs[j],j);
                }
            }
            commands(side,bottom);
        }
        // Original cursor is part of the base surface. Restore a sharp
        // pointer only where it was covered by a newly rendered control.
        if (cursor) {
            float x,y;game_to_window(pointer_x,pointer_y,&x,&y);
            float u=density;
            auto arrow=[&](float offset,float scale,SDL_FColor color) {
                SDL_Vertex v[7]{};
                const SDL_FPoint pt[]={{0,0},{0,15},{3.5,11.5},{6,17},{8.5,16},{6,10.5},{11,10.5}};
                for (int j=0;j<7;j++) {
                    v[j].position={(x+offset+pt[j].x*scale)*u,(y+offset+pt[j].y*scale)*u};
                    v[j].color=color;
                }
                static const int ix[]={0,1,2,0,2,5,0,5,6,2,3,4,2,4,5};
                SDL_RenderGeometry(renderer,nullptr,v,7,ix,15);
            };
            arrow(-.85f,1.15f,{.03f,.03f,.06f,1});
            arrow(0,1,{.96f,.98f,1,1});
        }
        SDL_SetRenderDrawBlendMode(renderer,SDL_BLENDMODE_NONE);
    }
};
MOConsole console;
void draw_console(float d,int x,int y) {console.present(d,x,y);}
}
namespace OwnerDraw { void MO_ButtonFace(void *w,const void *name,int down) {mo_set_face(w,name,down);} }
void MO_Tabs(int id,int available,int flash) {
    static const bool log=getenv("MO_CONSOLE_LOG");
    if (log && (console.available!=available || console.flash!=flash || console.tab!=id))
        fprintf(stderr,"mo-tabs tick %d selected %d available %d flash %d\n",ra2port_last_frame(),id,available,flash);
    console.tab=id;
    console.available=available;
    console.flash=flash;
}
int MO_LockedCards(int id,int slot) {
    if (!mo_world::scene.enabled || console.tab!=id || unsigned(slot)>=unsigned(console.count))
        return -1;
    auto &c=console.cards[slot];
    if (!c.name[0]) return -1;
    // A completed or held order may just have left this slot.
    if (c.state&mo_card::producing) return 2;
    return c.state&mo_card::locked;
}
void MO_Cards(int id,int rows,int skip) {
    console.count=skip ? 0 : std::clamp(rows*2,0,60);
    console.tab=id;
    metal.deck={};
}
void MO_Card(int i,int x,int y,const void *name,int state) {
    if (i<0 || i>=console.count) return;
    auto &c=console.cards[i];
    if (state&mo_card::held) state&=~mo_card::locked;
    c.x=x;c.y=y;c.state=state;
    MOConsole::copy(c.name,name);
    auto &deck=metal.deck;
    if (i==0) { deck.x=x;deck.y=y;deck.dy=50; }
    if (i==1) deck.dx=x-deck.x;
    if (i==2) deck.dy=y-deck.y;
    if (c.name[0]) deck.flags[i]=mo_card::occupied|(state&~mo_card::hover);
    static const bool debug=getenv("MO_CONSOLE_LOG");
    if (debug && c.name[0]) {
        char name8[96]{};
        for (int n=0;n<95 && c.name[n];++n) name8[n]=c.name[n]<128?char(c.name[n]):'?';
        fprintf(stderr,"mo-card %d %d %d tab %d state %d tick %d %s\n",i,x,y,console.tab,state,ra2port_last_frame(),name8);
    }
}
bool MO_HDCounter(int i) {
    if (!mo_world::scene.enabled || unsigned(i)>=unsigned(console.count)) return false;
    const auto &c=console.cards[i];
    return c.name[0] && console.orders[i].percent>=0 && c.x>=1 && c.x<=107 && c.y>=175 &&
           c.y+48<=pic_h && console.cards[0].y<300;
}
void MO_Gauge(int y,int max,int green,int yellow,int red,int flash) {
    console.gauge={y,max,green,yellow,red,flash};
    static const bool debug=getenv("MO_CONSOLE_LOG");
    if(debug) fprintf(stderr,"mo-gauge %d %d %d %d %d\n",y,max,green,yellow,red);
}
void MO_RadarStandby(int side) {
    static const bool debug=getenv("MO_CONSOLE_LOG");
    if(debug && side!=console.standby) fprintf(stderr,"mo-standby %d\n",side);
    console.standby=side;
}
void MO_Portrait(int i,const char *name,int veteran) {
    if (i<0 || i>=console.count) return;
    auto &p=console.portraits[i];
    if (p.art && name && !strcasecmp(name,p.art->name) && p.veteran==bool(veteran)) return;
    p={mo_portrait::find(name),bool(veteran)};
    static const bool debug=getenv("MO_CONSOLE_LOG");
    if (debug && name && *name) fprintf(stderr,"mo-portrait %d %s %s\n",i,name,p.art?"hd":"fallback");
}
void MO_Production(int i,int percent,int queue,const void *caption) {
    if (i<0 || i>=console.count) return;
    auto &o=console.orders[i];o.percent=percent;o.queue=queue;
    MOConsole::copy(o.caption,caption);
}
void MO_SideButton(int id,int x,int y,int w,int h,int active,int enabled) {
    if (unsigned(id)>=10) return;
    console.tools[id]={x,y,w,h,bool(active),bool(enabled)};
    static const bool log=getenv("MO_CONSOLE_LOG");
    static int seen=0;
    if(log && (!(seen&(1<<id)) || console.serial%120==0))
        fprintf(stderr,"mo-tool %d %d %d %d %d active%d enabled%d\n",id,x,y,w,h,active,enabled);
    seen|=1<<id;
}
void MO_Thumb(bool open,int value) { console.thumb=open;console.credits=value; }
void MO_Economy(int output,int demand,int level) {
    if (output==console.output && demand==console.demand && level==console.level) return;
    console.output=output;console.demand=demand;console.level=level;
    auto set=[](uint16_t *dst,const char *s) {
        int n=0;
        for (;n<95 && s[n];++n) dst[n]=uint8_t(s[n]);
        dst[n]=0;
    };
    char text[96];
    console.era[0]=console.total[0]=console.balance[0]=0;
    if (int year=mo_era::year(level)) {
        snprintf(text,sizeof text,"%d    L%d",year,level);
        set(console.era,text);
    }
    if (output>=0 && demand>=0 && (output || demand)) {
        snprintf(text,sizeof text,"Power   %d / %d",demand,output);
        set(console.total,text);
        snprintf(text,sizeof text,"%d %s",std::abs(output-demand),demand>output?"needed":"spare");
        set(console.balance,text);
    }
    static const bool log=getenv("MO_CONSOLE_LOG");
    if (log) fprintf(stderr,"mo-economy tick %d use %d output %d level %d\n",
                     ra2port_last_frame(),demand,output,level);
}
void MO_Command(int i,int x,int y,int w,int h) {
    if (unsigned(i)>=11) return;
    console.keys[i]={x,y,w,h};
    static const bool log=getenv("MO_CONSOLE_LOG");
    if (log && console.serial<600) fprintf(stderr,"mo-key %d %d %d %d %d\n",i,x,y,w,h);
}
