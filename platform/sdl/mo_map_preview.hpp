// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <SDL3/SDL.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

extern "C" int mo_preview_snapshot(unsigned short *,int,int *,int);

namespace mo_preview {

// Render the actual, full preview cached by the engine. No filename guesses,
// preload of hundreds of maps, window messages, or per-pixel GPU readback.
struct Map {
    SDL_Texture *texture=nullptr;
    std::vector<uint16_t> scratch,last;
    int layout[18]{};
    int tw=0,th=0,starts=-1;
    bool placeholder=false;
    std::vector<uint32_t> canvas;

    void release() {
        if (texture) SDL_DestroyTexture(texture);
        texture=nullptr;
        last.clear();
        placeholder=false;
    }
    struct Color {
        float r,g,b;
        Color mix(Color c,float a) const {
            return {r+(c.r-r)*a,g+(c.g-g)*a,b+(c.b-b)*a};
        }
        uint32_t pixel() const {
            auto sat=[](float k) {return uint32_t(std::clamp(k+.5f,0.f,255.f));};
            return sat(r)|(sat(g)<<8)|(sat(b)<<16)|0xff000000u;
        }
    };
    static Color rgba(uint32_t pixel) {
        return {float(pixel&255),float((pixel>>8)&255),float((pixel>>16)&255)};
    }
    struct Land {
        Color rgb;
        float water,ore,gems,level;
        Land mix(Land c,float t) const {
            return {rgb.mix(c.rgb,t),water+(c.water-water)*t,ore+(c.ore-ore)*t,
                    gems+(c.gems-gems)*t,level+(c.level-level)*t};
        }
    };
    static Land terrain(unsigned pixel) {
        float r=float(pixel>>11)*(255.f/31),g=float((pixel>>5)&63)*(255.f/63),b=float(pixel&31)*(255.f/31);
        float y=(r+2*g+b)*.25f;
        bool water=b>r+13 && b>g+3 && g<116 && r<100;
        bool gold=r>230 && g>230 && b<45, gem=r>70 && b>60 && g<32;
        return {{r*.92f-y*.08f+5,g*1.02f-y*.09f+4,b*.94f+y*.094f+6},
                float(water),float(gold),float(gem),gold||gem ? 150.f : y};
    }
    // Stable, coordinate-derived grain. Never reads the simulation RNG.
    static float noise(int x,int y) {
        unsigned h=unsigned(x)*0x85ebca6bu ^ unsigned(y)*0xc2b2ae35u;
        h=(h^(h>>16))*0x9e3779b1u;
        return float(h>>24)*(1.f/255.f)-.5f;
    }

    // Number outlines in normalized coordinates. Strokes are distance sampled,
    // so the 1..8 marker labels stay legible at arbitrary display densities.
    static float digit(int k,float x,float y) {
        // Each xy pair is a point on a 6 by 9 grid. Spaces separate strokes.
        static constexpr const char *shape[]={
            "023039 0959",                   // 1
            "0211204051626354080969",       // 2
            "011050615334546568591908",     // 3
            "5950 50050666",                // 4
            "600004546568591908",           // 5
            "614020110207182949586665541404",// 6
            "00606129",                     // 7
            "1424345463615020010314 14050718294958676554"
        };
        float closest=100;
        const char *p=shape[k];
        while (*p) {
            float a=*p++-'0', b=*p++-'0';
            while (*p && *p!=' ') {
                float c=*p++-'0', d=*p++-'0', u=c-a, v=d-b;
                float t=std::clamp(((x-a)*u+(y-b)*v)/std::max(.001f,u*u+v*v),0.f,1.f);
                float dx=x-a-t*u, dy=y-b-t*v;
                closest=std::min(closest,dx*dx+dy*dy);
                a=c; b=d;
            }
            if (*p) ++p;
        }
        return std::sqrt(closest);
    }

    void marker(int id,float x,float y,float r) {
        const float unit=r*.116f;
        int x0=std::max(0,int(x-r*1.35f)), x1=std::min(tw,int(x+r*1.35f+1));
        int y0=std::max(0,int(y-r*1.35f)), y1=std::min(th,int(y+r*1.45f+1));
        for (int j=y0;j<y1;++j) for (int i=x0;i<x1;++i) {
            float dx=i+.5f-x, dy=j+.5f-y, d=std::sqrt(dx*dx+dy*dy);
            auto &pixel=canvas[j*tw+i];
            Color c=rgba(pixel);
            auto fill=[&](Color rgb,float alpha) {
                c=c.mix(rgb,std::clamp(alpha,0.f,1.f));
            };
            float shadow=std::sqrt(dx*dx+(dy-r*.10f)*(dy-r*.10f));
            fill({5,5,13},.65f*std::clamp((1.32f*r-shadow)/(.4f*r),0.f,1.f));
            fill({9,9,22},r*1.06f-d+.5f);
            fill({255,206,104},r*.94f-d+.5f);
            fill(Color{93,62,137}.mix({37,21,66},(dy/r+1.f)*.5f),r*.855f-d+.5f);
            if (d<.82f*r) {
                float dist=digit(id,dx/unit+3,dy/unit+4.5f);
                fill({255,235,169},(1.04f-dist)*unit+.5f);
            }
            pixel=c.pixel();
        }
    }

    void starts_overlay(const int *geo,int n,int ox,int oy,int mw,int mh,float unit) {
        // The eight starts on some small co-op maps round to as few as
        // seven distinct preview pixels. Separate labels, keeping a leader
        // anchored to the real location whenever a badge moves off it.
        struct Point { float x,y; };
        Point start[8],label[8];
        float radius=7.85f*unit;
        for (int i=0;i<n;++i) {
            start[i]={ox+mw*geo[2+2*i]*.001f,oy+mh*geo[3+2*i]*.001f};
            for (int j=0;j<i;++j) {
                float distance=std::hypot(start[i].x-start[j].x,start[i].y-start[j].y);
                radius=std::max(5.3f*unit,std::min(radius,.46f*distance));
            }
        }
        const float margin=radius+unit,spacing=2.24f*radius;
        auto fit=[&](Point p) -> Point {
            return {std::clamp(p.x,margin,tw-margin),std::clamp(p.y,margin,th-margin)};
        };
        for (int i=0;i<n;++i) label[i]=fit(start[i]);
        for (int pass=0;pass<32;++pass) {
            bool moved=false;
            for (int i=0;i<n;++i) for (int j=0;j<i;++j) {
                Point &a=label[i],&b=label[j];
                float dx=a.x-b.x,dy=a.y-b.y,d=std::hypot(dx,dy);
                if (d>=spacing-.01f) continue;
                float shift=(spacing-d)*.5f;
                if (d<.001f) {dx=1;dy=0;}
                else {dx/=d;dy/=d;}
                a=fit({a.x+shift*dx,a.y+shift*dy});
                b=fit({b.x-shift*dx,b.y-shift*dy});
                moved=true;
            }
            if (!moved) break;
        }
        // Relaxation may push close labels past each other. Shorten pairs
        // of leaders by exchanging destinations to avoid crossing lines.
        auto cost=[&](int i,int j) {
            return std::hypot(start[i].x-label[j].x,start[i].y-label[j].y);
        };
        for (int pass=0;pass<n;++pass) {
            bool changed=false;
            for (int i=0;i<n;++i) for (int j=0;j<i;++j) {
                if (cost(i,j)+cost(j,i)+.01f>=cost(i,i)+cost(j,j)) continue;
                std::swap(label[i],label[j]);
                changed=true;
            }
            if (!changed) break;
        }
        for (int i=0;i<n;++i) {
            const auto a=start[i],b=label[i];
            float dx=b.x-a.x,dy=b.y-a.y,d2=dx*dx+dy*dy;
            if (d2<=radius*radius) continue;
            int x0=std::max(0,int(std::min(a.x,b.x)-unit)),x1=std::min(tw,int(std::max(a.x,b.x)+unit+1));
            int y0=std::max(0,int(std::min(a.y,b.y)-unit)),y1=std::min(th,int(std::max(a.y,b.y)+unit+1));
            for (int y=y0;y<y1;++y) for (int x=x0;x<x1;++x) {
                float px=x+.5f-a.x,py=y+.5f-a.y;
                float t=std::clamp((px*dx+py*dy)/d2,0.f,1.f);
                float d=std::hypot(px-t*dx,py-t*dy);
                auto &pixel=canvas[y*tw+x];
                Color c=rgba(pixel).mix({9,9,22},std::clamp(unit*.72f+.5f-d,0.f,1.f));
                pixel=c.mix({255,206,104},std::clamp(unit*.32f+.5f-d,0.f,1.f)).pixel();
            }
        }
        for (int i=0;i<n;++i) marker(i,label[i].x,label[i].y,radius);
    }

    void paint(const int *geo,int n) {
        const int w=geo[0], h=geo[1];
        const float u=float(std::min(tw,th))/114.f;
        float scale=std::min((tw-2*u)/w,(th-2*u)/h);
        const int mw=int(w*scale+.5f),mh=int(h*scale+.5f),ox=(tw-mw)/2,oy=(th-mh)/2;
        canvas.resize(tw*th);
        std::vector<Land> original(w*h);
        for (int i=0;i<w*h;++i) original[i]=terrain(scratch[i]);
        // A separable surveying pass traces the shore and edges of resource
        // deposits before interpolation. The source image can be just 125 x 117.
        auto soft=original;
        for (int j=1;j<h-1;++j) for (int i=1;i<w-1;++i) {
            int k=j*w+i;
            const auto &a=original[k];
            Land sides=original[k-1].mix(original[k+1],.5f).mix(original[k-w].mix(original[k+w],.5f),.5f);
            Land p=a.mix(sides,.46f);
            p.rgb=a.rgb;
            p.level=(original[k-1].level+original[k-w].level-original[k+1].level-original[k+w].level)*.096f;
            soft[k]=p;
        }
        for (int j=0;j<th;++j) for (int i=0;i<tw;++i) {
            int grid=int(18*u);
            const bool crossX=(i+grid-tw/2%grid)%grid==0, crossY=(j+grid-th/2%grid)%grid==0;
            Color c{12,19,32};
            if (i>=ox && i<ox+mw && j>=oy && j<oy+mh) {
                float px=std::clamp((i-ox+.5f)*w/mw-.5f,0.f,float(w-1));
                float py=std::clamp((j-oy+.5f)*h/mh-.5f,0.f,float(h-1));
                int x0=int(px),y0=int(py),x1=std::min(x0+1,w-1),y1=std::min(y0+1,h-1);
                float a=px-x0,b=py-y0;
                Land land=soft[y0*w+x0].mix(soft[y0*w+x1],a).mix(soft[y1*w+x0].mix(soft[y1*w+x1],a),b);
                float grain=6*noise(i,j)+9*noise(i/2,j/2);
                float shade=(px>=1 && py>=1 && px<w-2 && py<h-2 ? land.level : 0)+grain;
                c={land.rgb.r+shade,land.rgb.g+shade,land.rgb.b+shade};
                if (land.water>.1f) {
                    // A depth gradient and thin foam delineate the shoreline.
                    float coast=std::max(0.f,1.f-std::abs(land.water-.5f)*2);
                    float ripple=grain*.37f+2*noise(i/7,j/2);
                    Color deep{12+ripple,47+land.rgb.g*.2f+ripple,75+land.rgb.b*.23f+ripple};
                    Color ocean=deep.mix({72,167,188},coast*coast);
                    c=c.mix(ocean,std::clamp((land.water-.33f)*6.f,0.f,1.f));
                    c=c.mix({182,222,208},std::max(0.f,.8f-std::abs(.46f-land.water)*5));
                }
                if (land.ore>.12f || land.gems>.12f) {
                    bool yellow=land.ore>land.gems;
                    float f=std::max(land.ore,land.gems);
                    Color base=yellow?Color{227,150,40}:Color{127,42,158};
                    Color fleck=yellow?Color{255,237,125}:Color{241,148,255};
                    float n=noise(i/3,(j+(i/3)%2)/3);
                    Color ore=base.mix(fleck,std::clamp(.46f+n+grain*.028f,0.f,1.f));
                    ore=ore.mix(fleck,std::max(0.f,1.f-std::abs(f-.53f)*6));
                    c=c.mix(ore,std::clamp((f-.17f)*3.f,0.f,1.f));
                }
                float d=std::min(std::min(i-ox,ox+mw-1-i),std::min(j-oy,oy+mh-1-j))/u;
                c=c.mix({6,12,22},.29f*std::max(0.f,1-d/6.f));
            }
            if (crossX || crossY) c=c.mix({191,231,255},.105f);
            bool tick=(crossX && (j<2*u || j>=th-2*u))||(crossY && (i<2*u || i>=tw-2*u));
            if (tick) c={107,142,164};
            if (!i || !j || i==tw-1 || j==th-1) c={71,88,110};
            canvas[j*tw+i]=c.pixel();
        }
        starts_overlay(geo,n,ox,oy,mw,mh,u);
    }

    void empty_grid() {
        // Leave the center clear for the dialog's symbol and keep the same
        // grid spacing and tick marks as a populated preview.
        canvas.resize(tw*th);
        const float u=float(std::min(tw,th))/114.f;
        const int step=int(18*u);
        for (int y=0;y<th;++y) for (int x=0;x<tw;++x) {
            const int dx=std::abs(x-tw/2),dy=std::abs(y-th/2);
            float r=std::sqrt(float(dx*dx+dy*dy))/u;
            Color c=Color{11,16,30}.mix({42,38,72},std::max(0.f,1.f-r/72));
            if (!(dx%step) || !(dy%step)) {
                bool tick=(!(dx%step) && (y<2*u || y>=th-2*u)) ||
                          (!(dy%step) && (x<2*u || x>=tw-2*u));
                c=c.mix({162,190,230},tick?.65f:.17f*std::clamp((r-18)/9.f,0.f,1.f));
            }
            auto ring=[&](float radius,float alpha) {
                float a=std::clamp(.35f*u+.5f-std::abs(r-radius)*u,0.f,1.f);
                c=c.mix({173,159,233},a*alpha);
            };
            ring(21,.48f);
            ring(40,.17f);
            if (std::abs(r-40)<2 && std::min(dx,dy)<.52f*u) c={162,158,213};
            canvas[y*tw+x]=c.pixel();
        }
    }

    bool draw(SDL_Renderer *renderer,SDL_FRect dst,bool generated=false) {
        placeholder=false;
        if (!renderer || dst.w<8 || dst.h<8) return false;
        if (scratch.empty()) scratch.resize(512*512);
        int geo[18]{};
        int n=mo_preview_snapshot(scratch.data(),int(scratch.size()),geo,generated);
        if (n<0 || n>8) {
            if (!generated) return false;
            n=-1;
            std::memset(geo,0,sizeof geo);
        }
        // Keep a high-resolution master even in smaller windows. Repaint on
        // a map/slot change, never once per frame for an idle lobby.
        int w=std::clamp(int(dst.w+.5f),438,1280),h=std::clamp(int(w*dst.h/dst.w+.5f),96,960);
        if (tw!=w || th!=h) {release(); tw=w; th=h;}
        size_t count=size_t(geo[0])*geo[1];
        if (!texture || starts!=n || last.size()!=count || std::memcmp(geo,layout,sizeof geo) ||
            (count && std::memcmp(scratch.data(),last.data(),count*sizeof(uint16_t)))) {
            if (n<0) empty_grid();
            else paint(geo,n);
            if (!texture) {
                texture=SDL_CreateTexture(renderer,SDL_PIXELFORMAT_RGBA32,SDL_TEXTUREACCESS_STATIC,tw,th);
                if (!texture) return false;
                SDL_SetTextureScaleMode(texture,SDL_SCALEMODE_LINEAR);
            }
            if (!SDL_UpdateTexture(texture,nullptr,canvas.data(),tw*4)) {release();return false;}
            starts=n;
            last.assign(scratch.begin(),scratch.begin()+count);
            std::memcpy(layout,geo,sizeof geo);
            if (std::getenv("MO_CONTROL_LOG"))
                std::fprintf(stderr,"mo-map: %dx%d source, %d starts, %dx%d output\n",geo[0],geo[1],n,tw,th);
        }
        placeholder=n<0;
        return SDL_RenderTexture(renderer,texture,nullptr,&dst);
    }
};
}
