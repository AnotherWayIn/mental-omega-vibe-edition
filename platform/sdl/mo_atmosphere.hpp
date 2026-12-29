// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <algorithm>
#include <vector>
#include <cstdint>
#include <cmath>
#include <cstdio>
#include <cstdlib>
namespace mo_world {
// Renderer-only history. Each entry stores map pixels, never a game object
// or a pointer that can be dereferenced. Work is independent of map size.
struct Atmosphere {
    struct Pixel { uint8_t earth,smoke,hot,lamp; };
    static constexpr int factor=3;
    int w=0,h=0,originX=0,originY=0,frame=-1;
    std::vector<Pixel> fog;
    struct Scar { float x,y,r,heat; int birth; };
    struct Trace { float x,y,dx,dy; int birth; };
    struct Vehicle { uintptr_t key; int frame; float x,y,ux,uy; };
    struct Body {uintptr_t key;unsigned sprite;int x,y,w,h,kind;};
    struct Chimneys { float x,y,w,h; bool triple; unsigned cell,stage; bool damaged=false; };
    Scar scars[64]{};
    Trace tracks[768]{};
    Vehicle fleet[1024]{};
    Body bodies[768]{};
    Chimneys plants[128]{};
    int exhaustCount=0;
    int nextScar=0,nextTrack=0,bodyCount=0;
    uintptr_t key=0;
    // Only live, matched idle animations register a source. A replay of
    // the same frame (mouse activity, pause) must reproduce the same smoke.
    void exhaust(float x,float y,float width,float height,bool triple=false,unsigned cell=17,unsigned stage=0,
                 bool damaged=false) {
        if (exhaustCount>=128 || width<8 || height<8) return;
        for (int i=0;i<exhaustCount;i++)
            if (plants[i].x==x && plants[i].y==y) return;
        plants[exhaustCount++]={x,y,width,height,triple,cell,stage,damaged};
    }
    void reset() {
        frame=-1;nextTrack=nextScar=bodyCount=0;
        for(auto &v:fleet) v={};
        for(auto &a:scars) a={};
        for(auto &a:tracks) a={};
    }
    void remember(unsigned sprite,int x,int y,int width,int height,int kind) {
        if (!sprite || bodyCount>=768 || width<4 || height<5 || width>230 || height>200) return;
        bodies[bodyCount++]={key,sprite,x,y,width,height,kind};
    }
    // Falloff is evaluated once on a coarse light grid. The fragment
    // shader handles material response and fine grain at display resolution.
    void spot(float x,float y,float rx,float ry,int channel,float value) {
        x=(x-originX)/factor-.5f;y=(y-originY)/factor-.5f;
        rx=std::max(.85f,rx/factor);ry=std::max(.85f,ry/factor);
        int x0=std::max(0,int(x-rx)),x1=std::min(w-1,int(x+rx));
        int y0=std::max(0,int(y-ry)),y1=std::min(h-1,int(y+ry));
        if (x1<x0 || y1<y0 || value<1) return;
        float sx=1/(rx*rx),sy=1/(ry*ry);
        for(int j=y0;j<=y1;++j) {
            float a=1-(j-y)*(j-y)*sy;
            auto *row=fog.data()+j*w;
            for(int i=x0;i<=x1;++i) {
                float t=a-(i-x)*(i-x)*sx;
                if (t<=0) continue;
                auto &b=reinterpret_cast<uint8_t *>(&row[i])[channel];
                b=std::max<int>(b,std::min(255,int(t*t*value)));
            }
        }
    }
    void blast(float x,float y,float r,float power) {
        if (power<.16f || r<29.f) return;
        // Merge successive frames of a single blast without restarting its lifetime.
        for(auto &s:scars) {
            float dx=x-s.x,dy=y-s.y;
            if (s.r && frame-s.birth<28 && dx*dx+dy*dy<.15f*r*r) {
                s.r=std::max(s.r,r);s.heat=std::max(s.heat,power);return;
            }
        }
        scars[nextScar++%64]={x,y,r,power,frame};
    }
    void plume(float x,float y,float height,float seed) {
        // Overlapping puffs expand as they drift. Derive age from simulation
        // time rather than frame presentation so pausing also stops the wind.
        float cycle=float(frame%880)*.0125f+seed;
        float breeze=seed+float(frame)*.031f;
        for(int i=0;i<11;i++) {
            float t=(cycle+i)/11.f;
            t-=floorf(t);
            float drift=t*(.44f*t+.082f*sinf(breeze+t*7.f));
            float size=height*(.125f+t*.245f);
            float x0=x+height*drift,y0=y-height*t;
            float envelope=1.f-t*t;
            spot(x0,y0,size,size*1.22f,1,190.f*envelope);
            // Cooler light on suspended steam distinguishes it from the
            // dark smoke a blast leaves on the same layer.
            spot(x0,y0,size*.94f,size*1.14f,3,70.f*envelope);
        }
        spot(x,y,height*.104f,height*.11f,1,160.f);
    }
    void trail(uintptr_t id,float x,float y,float width) {
        if (!id) return;
        auto &v=fleet[((id>>4)*2654435761U>>10)&1023];
        int dt=frame-v.frame;
        float dx=x-v.x,dy=y-v.y,sq=dx*dx+dy*dy;
        if (id!=v.key || dt>4 || dt<0 || sq>400) { v={id,frame,x,y,0,0};return; }
        if (dt>0 && sq>=2.25f) {
            float length=sqrtf(sq);
            float mx=dx/length,my=dy/length;
            v.ux=mx;v.uy=my;
            float axle=std::clamp(width*.17f,4.5f,8.f);
            int steps=std::min(5,1+int(length/4));
            for(int i=0;i<steps;i++) {
                float t=float(i)/steps;
                tracks[nextTrack++%768]={v.x+t*dx,v.y+t*dy,-my*axle,mx*axle*.68f,frame};
            }
            v.x=x;v.y=y;v.frame=frame;
        }
        if (dt<=4 && (v.ux || v.uy)) {
            for(int side:{-1,1}) {
                float ox=x+v.ux*width*.35f-side*v.uy*5.f,oy=y+v.uy*width*.27f+side*v.ux*3.f;
                spot(ox+v.ux*10,oy+v.uy*8,20,12,3,95);
                spot(ox,oy,5,4,3,400);
            }
        }
    }
    template<class Scene>
    void update(Scene &scene,int tick,const void *data,int pitch) {
        if (tick<frame) reset();
        frame=tick;originX=scene.worldX;originY=scene.worldY;
        w=(scene.width+factor-1)/factor;h=(scene.height+factor-1)/factor;
        fog.assign(size_t(w)*h,{});
        for(int i=0;i<exhaustCount;++i) {
            auto &p=plants[i];
            // Recheck the final, depth-tested body after shroud, selections
            // and foreground draws. Do not expose a hidden power plant.
            bool visible=false;
            for(int k=3;k>0 && !visible;--k) for(int j=1;j<=5 && !visible;++j) {
                int x=int(p.x+p.w*(j/6.f))-originX;
                int y=int(p.y+p.h*(k/4.f))-originY;
                if(unsigned(x)>=unsigned(scene.width) || unsigned(y)>=unsigned(scene.height)) continue;
                size_t pos=size_t(y)*scene.width+x;
                auto stamp=scene.composite[pos];
                unsigned tag=stamp>>16;
                if (tag!=32 && !(tag>=176 && tag<192)) continue;
                unsigned id=(scene.art.frame[pos]>>16)&4095;
                if (!id || id>=scene.art.nextBase) continue;
                auto *record=scene.art.record(id,scene.width,scene.height);
                if ((record[2]>>24)!=unsigned(p.damaged) || (record[2]&65535u)!=(32u<<8|p.cell) ||
                    int16_t(record[0])!=int(p.x) || int16_t(record[0]>>16)!=int(p.y)) continue;
                auto *row=reinterpret_cast<const uint16_t *>(static_cast<const uint8_t *>(data)+y*pitch);
                visible=row[x]!=0 && row[x]==uint16_t(stamp);
            }
            if (!visible) continue;
            float seed=p.x*.031f+p.y*.073f;
            float rise=std::clamp(.41f*p.h,16.f,35.f);
            if(p.cell==56){
                // Two measured exhausts on the industrial plant. The old
                // emitter is on a fin over forty pixels to their right.
                plume(p.x+.386f*p.w,p.y+.015f*p.h,rise*1.20f,seed);
                plume(p.x+.478f*p.w,p.y+.039f*p.h,rise*1.11f,seed+2.3f);
                continue;
            }
            if(p.cell==133){
                if (p.stage>1) plume(p.x+.501f*p.w,p.y+.035f*p.h,
                    rise*(p.stage==2 ? .43f : 1.16f),seed);
                continue;
            }
            if(p.cell==17 && p.damaged && p.triple){
                // The severed right-hand stack is cold. The shorter left
                // one now vents from the rim of the tilted, broken pipe.
                plume(p.x+.505f*p.w,p.y+.033f*p.h,rise*.89f,seed);
                plume(p.x+.175f*p.w,p.y+.240f*p.h,rise*.59f,seed+2.7f);
                continue;
            }
            if(p.triple){
                // Measured centres of the three metal rims on the new plant.
                // The game still decides when to emit, including idle gaps.
                plume(p.x+.501f*p.w,p.y+.027f*p.h,rise,seed);
                plume(p.x+.253f*p.w,p.y+.222f*p.h,rise*.82f,seed+2.7f);
                plume(p.x+.743f*p.w,p.y+.222f*p.h,rise*.84f,seed+4.6f);
                continue;
            }
            // The two apertures in structure 17 are at (165.5,16.5) and
            // (233.5,50.5) within the 320px cell, excluding the gutters.
            plume(p.x+.51735f*p.w,p.y+.03859f*p.h,rise,seed);
            plume(p.x+.73186f*p.w,p.y+.14791f*p.h,rise*.91f,seed+2.7f);
        }
        int count=0;
        for(int i=0;i<bodyCount;++i) {
            auto &b=bodies[i];
            // Only emit from pixels surviving occlusion, palette effects
            // and the final fog of war pass. Probe a bounded interior grid.
            bool visible=false;
            for(int j=1;j<=4 && !visible;++j) for(int k=1;k<=4;++k) {
                int x=b.x+k*b.w/5,y=b.y+j*b.h/5;
                if (unsigned(x)>=unsigned(scene.width) || unsigned(y)>=unsigned(scene.height)) continue;
                int p=y*scene.width+x;
                if ((scene.art.frame[p] & 0xfff0000u)!=b.sprite) continue;
                auto stamp=scene.composite[p];
                if (int(stamp>>16)!=b.kind) continue;
                auto *src=reinterpret_cast<const uint16_t *>(static_cast<const uint8_t *>(data)+y*pitch);
                if (src[x]==uint16_t(stamp) && src[x]) {visible=true;break;}
            }
            if (!visible) continue;
            ++count;
            float x=b.x+originX+b.w*.5f,y=b.y+originY+b.h*.71f;
            if (b.kind==96) {
                spot(x+2,y+b.h*.13f,6,3,0,126);
            } else if (b.kind==128) {
                spot(x+13,y+18,b.w*.55f,b.h*.3f,0,107);
            } else {
                spot(x+4,y+2,b.w*.68f,b.h*.42f,0,155);
                trail(b.key,x,y,float(b.w));
            }
        }
        for (int j=0;j<int(scene.lights.count);++j) {
            auto &l=scene.lights.lights[j];
            auto &src=scene.lights.sources[j];
            blast(src.x+originX,src.y+originY,l.radius,l.energy);
        }
        for (auto &s:tracks) {
            int age=frame-s.birth;
            if (age>=380 || (!s.dx && !s.dy)) continue;
            float fade=132.f*(1-age/380.f);
            spot(s.x-s.dx,s.y-s.dy,4.2,3.4,0,fade);
            spot(s.x+s.dx,s.y+s.dy,4.2,3.4,0,fade);
        }
        for (auto &s:scars) {
            int age=frame-s.birth;
            if (!s.r || age>840) continue;
            float r=s.r*.53f,f=std::min(1.f,(840-age)/150.f);
            // Broken outer rim, charcoal crater and small cooling pieces.
            spot(s.x,s.y+r*.18f,r,r*.61f,0,245*f);
            for(int j=0;j<7;++j) {
                float a=j*2.4f+s.x*.37f;
                float reach=r*(.46f+.072f*j);
                float x=s.x+cosf(a)*reach,y=s.y+sinf(a)*reach*.58f;
                spot(x,y,4+j%3,3+j%2,0,200*f);
                if (age<60) spot(x,y,4,3,2,(60-age)*3.2f*s.heat);
            }
            if (age>99) continue;
            float t=age*.01f;
            spot(s.x,s.y,r*1.4f,r,2,230*s.heat*(1-t)*(1-t));
            for(int j=0;j<5;++j) {
                float life=t-.067f*j;
                if (life<0 || life>.72f) continue;
                float rise=life*r*2.8f;
                float rad=r*(.27f+.86f*life);
                float x=s.x+rise*.38f+cosf(s.y+j*2.4f+life*4)*rad*.55f;
                float y=s.y-rise+sinf(j*1.84f)*rad*.38f;
                spot(x,y,rad*1.38f,rad,1,260*(1-life*1.38f)*std::min(1.f,s.heat+.35f));
            }
        }
        static const bool stats=getenv("MO_WEATHER_STATS");
        if (stats && (frame%30==0 || scene.lights.count))
            fprintf(stderr,"mo-atmosphere: tick %d visible %d tracks %d impacts %d\n",frame,count,nextTrack,nextScar);
    }
};
}
