// SPDX-License-Identifier: GPL-3.0-or-later
// Verify uploads and locks on Metal without using game data or opening a visible window.
#include <SDL3/SDL.h>
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

static void require(bool ok, const char *what) {
    if (!ok) {
        fprintf(stderr,"FAIL %s: %s\n",what,SDL_GetError());
        exit(1);
    }
}

static uint32_t value(int frame,int x,int y) {
    return uint32_t((frame*13+x+y*4)&255) | unsigned((frame*29+x*7+y)&255)<<8 |
        unsigned((x+y*31+frame*3)&255)<<16 | unsigned((frame*3+x*11+y*9)&255)<<24;
}

static uint64_t test(SDL_Renderer *r,int w,int h,SDL_TextureAccess access) {
    auto *src = SDL_CreateTexture(r,SDL_PIXELFORMAT_RGBA32,access,w,h);
    auto *target = SDL_CreateTexture(r,SDL_PIXELFORMAT_RGBA32,SDL_TEXTUREACCESS_TARGET,w*2,h);
    require(src && target,"texture creation");
    require(SDL_SetTextureBlendMode(src,SDL_BLENDMODE_NONE),"unmodulated texture");
    require(SDL_SetTextureScaleMode(src,SDL_SCALEMODE_NEAREST),"nearest");
    require(SDL_SetRenderTarget(r,target),"offscreen target");
    std::vector<uint32_t> frame(size_t(w)*h), pair(size_t(w)*h*2);
    SDL_Rect center = {17,9,w-24,h-28};
    uint64_t compared = 0;
    for (int f=1; f<=40; ++f) {
        bool partial = f%5==0;
        SDL_Rect area = partial ? center : SDL_Rect{0,0,w,h};
        for (int y=area.y; y<area.y+area.h; ++y)
            for (int x=area.x; x<area.x+area.w; ++x) frame[y*w+x] = value(f,x,y);
        auto *pixels=frame.data()+area.y*w+area.x;
        if (access==SDL_TEXTUREACCESS_STREAMING && f%3) {
            void *buffer=nullptr;
            int pitch=0;
            require(SDL_LockTexture(src,partial?&area:nullptr,&buffer,&pitch),"lock");
            require(buffer && pitch>=area.w*4,"lock shape");
            for (int y=0;y<area.h;++y)
                memcpy(static_cast<uint8_t*>(buffer)+y*pitch,pixels+y*w,area.w*4);
            SDL_UnlockTexture(src);
        } else if (f%7==0) {
            std::vector<uint32_t> padded(size_t(w+11)*h);
            for(int y=0;y<h;++y) memcpy(padded.data()+y*(w+11),frame.data()+y*w,w*4);
            require(SDL_UpdateTexture(src,nullptr,padded.data(),(w+11)*4),"padded update");
            partial=false;
        } else {
            require(SDL_UpdateTexture(src,partial?&area:nullptr,pixels,w*4),"update");
        }
        // The left draw must survive a new write before the first readback.
        int col=(f-1)%2;
        SDL_FRect dst = {float(col*w),0,float(w),float(h)};
        require(SDL_RenderTexture(r,src,nullptr,&dst),"texture draw");
        for (int y=0;y<h;++y) memcpy(pair.data()+(y*2+col)*w,frame.data()+y*w,w*4);
        if (!col) continue;
        auto *capture=SDL_RenderReadPixels(r,nullptr);
        require(capture && capture->w==w*2 && capture->h==h,"readback");
        SDL_Surface *raw=SDL_ConvertSurface(capture,SDL_PIXELFORMAT_RGBA32);
        require(raw,"format");
        for (int y=0;y<h;++y) {
            auto *row=reinterpret_cast<uint32_t*>(static_cast<uint8_t*>(raw->pixels)+y*raw->pitch);
            for (int x=0;x<2*w;++x) {
                auto expected=pair[y*2*w+x];
                if (row[x]!=expected) {
                    fprintf(stderr,"FAIL %d x %d, %d access %d at %d,%d saw %08x expected %08x\n",
                            w,h,f,int(access),x,y,row[x],expected);
                    exit(2);
                }
            }
        }
        compared += uint64_t(w)*2*h;
        SDL_DestroySurface(raw);
        SDL_DestroySurface(capture);
    }
    require(SDL_SetRenderTarget(r,nullptr),"restore");
    SDL_DestroyTexture(target);
    SDL_DestroyTexture(src);
    return compared;
}

int main() {
    require(SDL_Init(SDL_INIT_VIDEO),"video");
    auto *w=SDL_CreateWindow("Offscreen texture checks",72,60,SDL_WINDOW_HIDDEN);
    auto *r=w?SDL_CreateRenderer(w,SDL_GPU_RENDERER):nullptr;
    require(r && SDL_GetGPURendererDevice(r),"GPU renderer");
    require(!strcmp(SDL_GetGPUDeviceDriver(SDL_GetGPURendererDevice(r)),"metal"),"Metal backend");
    uint64_t n=0;
    for(auto a : {SDL_TEXTUREACCESS_STATIC,SDL_TEXTUREACCESS_STREAMING}) {
        n += test(r,95,63,a);
        n += test(r,240,128,a);
        n += test(r,641,283,a);
        n += test(r,1024,720,a);
    }
    SDL_DestroyRenderer(r);
    SDL_DestroyWindow(w);
    SDL_Quit();
    printf("PASS %llu RGBA pixels, 8 textures, direct and padded rows, repeated draws, partial updates and lock cycles\n",
           (unsigned long long)n);
}
