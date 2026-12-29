// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <SDL3/SDL.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include "mo_raster_clock.hpp"

namespace mo_motion {

// Reserve a little of the Retina oversampling only after a sustained run
// of slow primary swaps. Camera, source pixels, lights, vehicle overlay,
// interface and all window coordinates remain at their original scales.
struct FieldRaster {
    RasterClock clock;
    RasterClock::View view{};
    SDL_Texture *surface=nullptr;
    int frame=0;
    bool active=false, queued=false, failed=false, announced=false;

    void cancel() {
        queued=active=false;
        clock.reset();
    }
    void release() {
        if (surface) SDL_DestroyTexture(surface);
        *this={};
    }
    void begin(int tick,RasterClock::View next) {
        if (failed || !next.eligible()) { cancel(); return; }
        frame=tick;
        view=next;
        queued=true;
        active=clock.reduce(frame,view);
        if (!active && announced) {
            fprintf(stderr,"mo-pace: native battlefield on frame %d\n",frame);
            announced=false;
        }
    }
    void finish(bool ok) {
        if (!queued) return;
        queued=false;
        if (ok) clock.presented(frame,SDL_GetTicksNS(),view);
        else cancel();
    }

    // Intersect one of the existing picture regions with the playfield.
    // The unclipped source and destination are still used for UI strips.
    struct Part {
        SDL_FRect source{},screen{};
        int w=0,h=0;
    };
    static Part part(const SDL_FRect &src,const SDL_FRect &dst,const float edge[4]) {
        const float l=std::max(src.x,edge[0]), t=std::max(src.y,edge[1]);
        const float r=std::min(src.x+src.w,edge[2]), b=std::min(src.y+src.h,edge[3]);
        if (l>=r || t>=b || dst.w<=0 || dst.h<=0) return {};
        const float x=dst.w/src.w,y=dst.h/src.h;
        Part p{{l,t,r-l,b-t},{dst.x+(l-src.x)*x,dst.y+(t-src.y)*y,(r-l)*x,(b-t)*y}};
        // Never go below one output sample per original playfield pixel.
        // Skip small or unscaled views where a second target cannot help.
        if (x<1.12f || y<1.12f || p.screen.w*p.screen.h<1000000.f) return {};
        p.w=std::max(int(std::ceil(p.source.w)),int(std::round(.875f*p.screen.w)));
        p.h=std::max(int(std::ceil(p.source.h)),int(std::round(.875f*p.screen.h)));
        return p;
    }

    template<class Draw>
    bool render(SDL_Renderer *r,SDL_Texture *picture,const SDL_FRect *src,const SDL_FRect *dest,
                const float edge[4],Draw draw) {
        if (!active || !dest || !picture || SDL_GetRenderTarget(r) ||
            SDL_RenderClipEnabled(r) || SDL_RenderViewportSet(r)) return false;
        const SDL_FRect whole=src ? *src : SDL_FRect{0,0,float(picture->w),float(picture->h)};
        const Part p=part(whole,*dest,edge);
        if (!p.w) return false;
        if (!surface || surface->w!=p.w || surface->h!=p.h) {
            if (surface) SDL_DestroyTexture(surface);
            surface=SDL_CreateTexture(r,SDL_PIXELFORMAT_BGRA32,SDL_TEXTUREACCESS_TARGET,p.w,p.h);
            if (!surface || !SDL_SetTextureBlendMode(surface,SDL_BLENDMODE_NONE) ||
                !SDL_SetTextureScaleMode(surface,SDL_SCALEMODE_LINEAR)) return fail();
        }

        // All silhouette decisions happen at the same sample locations.
        // Always restore the original target before falling back or drawing
        // another region, even if SDL failed during a target transition.
        const SDL_FRect local{0,0,float(p.w),float(p.h)};
        bool ok=SDL_SetRenderTarget(r,surface) && draw(&p.source,&local);
        if (!SDL_SetGPURenderState(r,nullptr)) ok=false;
        if (!SDL_SetRenderTarget(r,nullptr)) {
            SDL_SetRenderTarget(r,nullptr);
            ok=false;
        }
        if (!ok || !SDL_RenderTexture(r,surface,nullptr,&p.screen)) return fail();

        // Some layouts include the bottom status line or sidebar in the
        // same source region. Retain its exact vertices and sample positions.
        auto boundary=[](float value) {return int(std::ceil(value-.5f));};
        const int x0=boundary(dest->x),y0=boundary(dest->y);
        const int x1=boundary(dest->x+dest->w),y1=boundary(dest->y+dest->h);
        const int l=boundary(p.screen.x),t=boundary(p.screen.y);
        const int b=boundary(p.screen.y+p.screen.h),right=boundary(p.screen.x+p.screen.w);
        if (l>x0 || t>y0 || b<y1 || right<x1) {
            auto strip=[&](int x,int y,int w,int h) {
                if (w<=0 || h<=0) return true;
                const SDL_Rect box{x,y,w,h};
                return SDL_SetRenderClipRect(r,&box) && draw(src,dest);
            };
            ok=strip(x0,y0,x1-x0,t-y0) && strip(x0,b,x1-x0,y1-b) &&
               strip(x0,t,l-x0,b-t) && strip(right,t,x1-right,b-t);
            if (!SDL_SetRenderClipRect(r,nullptr)) {
                // SDL may have restored the logical clip before it ran out
                // of queue space. Retry the command before the native redraw.
                SDL_SetRenderClipRect(r,nullptr);
                return fail();
            }
            if (!ok) return fail();
        }
        if (!announced)
            fprintf(stderr,"mo-pace: battlefield %dx%d for %.0fx%.0f on frame %d, full shading\n",
                    p.w,p.h,p.screen.w,p.screen.h,frame);
        announced=true;
        return true;
    }

    bool fail() {
        fprintf(stderr,"mo-pace: restoring native battlefield (%s)\n",SDL_GetError());
        cancel();
        failed=true;
        return false;
    }
};
}
