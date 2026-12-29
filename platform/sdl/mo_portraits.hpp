// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <SDL3/SDL.h>
#include <algorithm>
#include <array>
#include <string>
#include <strings.h>

namespace mo_portrait {
struct Sheet { const char *file; int width,height; };
struct Cell { const char *name; int sheet,x,y,w,h; };
#include "mo_portrait_list.inc"

inline const Cell *find(const char *name) {
    if (!name || !*name) return nullptr;
    auto p=std::lower_bound(std::begin(portraits),std::end(portraits),name,
        [](const Cell &c,const char *k){return strcasecmp(c.name,k)<0;});
    return p!=std::end(portraits) && !strcasecmp(p->name,name) ? p : nullptr;
}

// Keep full-resolution portraits and their unavailable variants together.
// The first sidebar update can page in a few groups of cards instead of a
// single 144 MiB texture. Build one group at a time during menu loading.
struct Bank {
    static constexpr int w=240,h=144,cols=4,rows=4,capacity=cols*rows;
    static constexpr int count=int(std::size(portraits));
    struct Address { int page=0, slot=0; };
    std::array<Address,count> address{};
    // Each source may end with one partly filled group.
    std::array<SDL_Texture*,count/capacity+std::size(sheets)> pages{};
    std::array<bool,count> valid{};
    bool attempted=false;
    void release() {
        for (auto &p:pages) {
            if (p) SDL_DestroyTexture(p);
            p=nullptr;
        }
        attempted=false;
        valid.fill(false);
    }
    void load(SDL_Renderer *renderer) {
        if (attempted || !renderer) return;
        attempted=true;
        auto base=SDL_GetBasePath();
        if (!base) return;
        int page=0;
        for (int s=0;s<int(std::size(sheets));++s) {
            auto &spec=sheets[s];
            auto img=SDL_LoadPNG((std::string(base)+"Interface/"+spec.file).c_str());
            if (!img || img->w!=spec.width || img->h!=spec.height) {
                fprintf(stderr,"mo-art: missing or incompatible %s\n",spec.file);
                if (img) SDL_DestroySurface(img);
                continue;
            }
            if (img->format!=SDL_PIXELFORMAT_RGBA32) {
                auto raw=img;
                img=SDL_ConvertSurface(raw,SDL_PIXELFORMAT_RGBA32);
                SDL_DestroySurface(raw);
                if (!img) continue;
            }
            std::array<int,count> picks;
            int n=0;
            for (int i=0;i<count;++i) if (portraits[i].sheet==s) picks[n++]=i;
            for (int j=0;j<n;j+=capacity,++page) {
                const int size=std::min(capacity,n-j);
                const int lines=(size+cols-1)/cols;
                auto atlas=SDL_CreateSurface(w*cols,h*lines*2,SDL_PIXELFORMAT_RGBA32);
                if (!atlas) continue;
                for (int k=0;k<size;++k) {
                    int i=picks[j+k];
                    const auto &c=portraits[i];
                    SDL_Rect src{c.x,c.y,c.w,c.h},dst{k%cols*w,k/cols*h,w,h};
                    if (!SDL_StretchSurface(img,&src,atlas,&dst,SDL_SCALEMODE_LINEAR)) continue;
                    for (int y=0;y<h;y++) {
                        auto p=static_cast<Uint8*>(atlas->pixels)+(dst.y+y)*atlas->pitch+4*dst.x;
                        auto q=p+h*lines*atlas->pitch;
                        for (int x=0;x<w;x++,p+=4,q+=4) {
                            int l=(54*p[0]+183*p[1]+19*p[2])>>9;
                            q[0]=l+4;q[1]=l+9;q[2]=l+19;q[3]=255;
                        }
                    }
                    address[i]={page,k};
                    valid[i]=true;
                }
                // CreateTextureFromSurface can hide a failed GPU transfer.
                // Publish only complete pages. Other pages remain usable.
                auto tex=SDL_CreateTexture(renderer,SDL_PIXELFORMAT_RGBA32,SDL_TEXTUREACCESS_STATIC,
                                           atlas->w,atlas->h);
                bool ok=tex && SDL_UpdateTexture(tex,nullptr,atlas->pixels,atlas->pitch) &&
                        SDL_SetTextureBlendMode(tex,SDL_BLENDMODE_NONE) &&
                        SDL_SetTextureScaleMode(tex,SDL_SCALEMODE_LINEAR);
                SDL_DestroySurface(atlas);
                if (!ok) {
                    if (tex) SDL_DestroyTexture(tex);
                    for (int k=0;k<size;++k) valid[picks[j+k]]=false;
                    continue;
                }
                pages[page]=tex;
            }
            SDL_DestroySurface(img);
        }
        const auto loaded=std::count(valid.begin(),valid.end(),true);
        if (getenv("MO_CONSOLE_LOG") || loaded!=count)
            fprintf(stderr,"mo-portraits loaded %zd of %zu%s\n",loaded,valid.size(),loaded==count?"":SDL_GetError());
    }
    bool paint(SDL_Renderer *renderer,const Cell *c,SDL_FRect dst,bool locked) const {
        if (!c) return false;
        int i=int(c-portraits);
        if (!valid[i]) return false;
        auto a=address[i];
        auto tex=pages[a.page];
        SDL_FRect src{float((a.slot%cols)*w)+.5f,float((a.slot/cols)*h+(locked ? tex->h/2 : 0))+.5f,w-1.f,h-1.f};
        return SDL_RenderTexture(renderer,tex,&src,&dst);
    }
};
}
