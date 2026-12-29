// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
// Use the project's SDL declarations but provide every called function here.
// No dynamic linking to SDL, GPU work, file access or windowing.
#include <SDL3/SDL.h>
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <set>
#include <string>
#include <vector>

struct SDL_Window {} window;
struct SDL_Renderer {} display;
struct SDL_GPUDevice {} device;
struct SDL_GPUShader { bool lower; };
struct SDL_GPUSampler { SDL_GPUFilter filter; };
struct SDL_GPUTexture {
    SDL_Texture surface{};
    int uploads=0;
};
struct SDL_GPURenderState {
    SDL_GPUShader *fragment=nullptr;
    std::array<SDL_GPUTextureSamplerBinding, 11> inputs{};
    std::array<Uint8, 896> bytes{};
    int writes=0;
};
// Deliberately recycle state pointers for ABA. Textures have independent
// lifetimes. A dangling sampler must fail at release, even if never drawn.
static SDL_GPURenderState pool[8], *bound=nullptr;
static SDL_GPUTexture heap[32];
static SDL_Texture *target=nullptr;
static SDL_Rect queuedClip{};
static bool clipped=false,viewport=false;
static Uint64 elapsedNS=0;
static unsigned madeTargets=0,resets=0,unclips=0;
static std::set<SDL_GPUShader *> programs;
static std::set<SDL_GPUSampler *> samplers;
static int uniforms=0, frameUploads=0;
static std::string completeShader;
struct Fault {
    int shader=0, create=0, update=0, state=0, push=0, bind=0;
    int blend=0, scale=0, switchTo=0, clip=0, clearState=0;
    std::string draw;
    bool artwork=false, frames=false;
    static bool now(int &remaining) { return remaining>0 && !--remaining; }
} fail;

SDL_Renderer *SDL_CreateRenderer(SDL_Window *w, const char *driver) {
    assert(w==&window && !strcmp(driver,SDL_GPU_RENDERER)); return &display;
}
void SDL_DestroyRenderer(SDL_Renderer *r) { assert(r==&display && !bound); }
const char *SDL_GetCurrentVideoDriver() { return "cocoa"; }
const char *SDL_GetBasePath() { return "fixture/"; }
const char *SDL_GetError() { return "injected"; }
bool SDL_SetError(const char *,...) { return false; }
bool SDL_ClearError() { return true; }
SDL_GPUDevice *SDL_GetGPURendererDevice(SDL_Renderer *r) { assert(r==&display); return &device; }
const char *SDL_GetGPUDeviceDriver(SDL_GPUDevice *) { return "mock"; }
SDL_GPUShaderFormat SDL_GetGPUShaderFormats(SDL_GPUDevice *) { return SDL_GPU_SHADERFORMAT_MSL; }
SDL_GPUShader *SDL_CreateGPUShader(SDL_GPUDevice *,const SDL_GPUShaderCreateInfo *desc) {
    assert(desc->num_samplers==12 && desc->num_uniform_buffers==1 &&
           desc->format==SDL_GPU_SHADERFORMAT_MSL && desc->stage==SDL_GPU_SHADERSTAGE_FRAGMENT &&
           !strcmp(desc->entrypoint,"main0"));
    const std::string src((const char *)desc->code,desc->code_size);
    const bool field=!programs.empty();
    if (field) assert(src=="#define VIBE_FIELD 1\n"+completeShader);
    else {
        assert(src.find("fragment float4 main0(")!=std::string::npos);
        assert(src.find("params.pressure.x<0.")!=std::string::npos);
        assert(src.find("#define VIBE_FIELD")==std::string::npos);
        completeShader=src;
    }
    if (Fault::now(fail.shader)) return nullptr;
    auto *s=new SDL_GPUShader{field}; programs.insert(s); return s;
}
void SDL_ReleaseGPUShader(SDL_GPUDevice *,SDL_GPUShader *s) {
    for (const auto &p:pool) assert(p.fragment!=s);
    assert(programs.erase(s)); delete s;
}
SDL_GPUSampler *SDL_CreateGPUSampler(SDL_GPUDevice *,const SDL_GPUSamplerCreateInfo *desc) {
    assert(desc->min_filter==desc->mag_filter);
    auto *s=new SDL_GPUSampler{desc->min_filter}; samplers.insert(s); return s;
}
void SDL_ReleaseGPUSampler(SDL_GPUDevice *,SDL_GPUSampler *s) {
    for (const auto &p:pool) if (p.fragment)
        for (auto slot:p.inputs) assert(slot.sampler!=s);
    assert(samplers.erase(s)); delete s;
}
SDL_Texture *SDL_CreateTexture(SDL_Renderer *r,SDL_PixelFormat fmt,SDL_TextureAccess access,int w,int h) {
    assert(r==&display && w>0 && h>0);
    if (access==SDL_TEXTUREACCESS_TARGET) {
        assert(fmt==SDL_PIXELFORMAT_BGRA32); ++madeTargets;
    } else assert(fmt==SDL_PIXELFORMAT_RGBA32);
    if (Fault::now(fail.create)) return nullptr;
    for (auto &t:heap) if (!t.surface.refcount) {
        t={{fmt,w,h,1},0}; return &t.surface;
    }
    abort();
}
SDL_PropertiesID SDL_GetTextureProperties(SDL_Texture *t) {
    for (unsigned i=0;i<std::size(heap);++i) if (&heap[i].surface==t && t->refcount) return i+1;
    abort();
}
void *SDL_GetPointerProperty(SDL_PropertiesID id,const char *name,void *) {
    assert(!strcmp(name,SDL_PROP_TEXTURE_GPU_TEXTURE_POINTER) && id && id<=std::size(heap));
    return &heap[id-1];
}
bool SDL_UpdateTexture(SDL_Texture *t,const SDL_Rect *,const void *data,int pitch) {
    assert(data && pitch==t->w*4);
    if (Fault::now(fail.update)) return false;
    ++heap[SDL_GetTextureProperties(t)-1].uploads;
    return true;
}
void SDL_DestroyTexture(SDL_Texture *t) {
    assert(t!=target);
    auto &gpu=heap[SDL_GetTextureProperties(t)-1];
    for (const auto &p:pool) if (p.fragment)
        for (auto slot:p.inputs) assert(slot.texture!=&gpu);
    gpu={};
}
void SDL_DestroySurface(SDL_Surface *s) { delete s; }
SDL_GPURenderState *SDL_CreateGPURenderState(SDL_Renderer *,const SDL_GPURenderStateCreateInfo *desc) {
    assert(desc->num_sampler_bindings==11 && programs.count(desc->fragment_shader));
    if (Fault::now(fail.state)) return nullptr;
    for (auto &p:pool) if (!p.fragment) {
        p.fragment=desc->fragment_shader;
        for (int i=0;i<11;++i) {
            auto slot=p.inputs[i]=desc->sampler_bindings[i];
            assert(slot.texture && slot.texture->surface.refcount && samplers.count(slot.sampler));
            assert(slot.sampler->filter==(i==4?SDL_GPU_FILTER_NEAREST:SDL_GPU_FILTER_LINEAR));
        }
        return &p;
    }
    abort();
}
void SDL_DestroyGPURenderState(SDL_GPURenderState *p) {
    assert(p && p->fragment && p!=bound); *p={};
}
bool SDL_SetGPURenderState(SDL_Renderer *,SDL_GPURenderState *p) {
    if (p) {
        assert(p->fragment && p->writes);
        if (Fault::now(fail.bind)) return false;
    }
    if (!p && Fault::now(fail.clearState)) return false;
    bound=p; return true;
}
Uint64 SDL_GetTicksNS() { return elapsedNS; }
SDL_Texture *SDL_GetRenderTarget(SDL_Renderer *) { return target; }
bool SDL_RenderClipEnabled(SDL_Renderer *) { return clipped; }
bool SDL_RenderViewportSet(SDL_Renderer *) { return viewport; }
bool SDL_SetRenderTarget(SDL_Renderer *r,SDL_Texture *to) {
    assert(r==&display && !clipped);
    if (to) assert(to->format==SDL_PIXELFORMAT_BGRA32 && to->refcount);
    else ++resets;
    // SDL_render.c updates target before enqueueing viewport and scissor.
    target=to;
    return !Fault::now(fail.switchTo);
}
bool SDL_SetTextureBlendMode(SDL_Texture *t,SDL_BlendMode mode) {
    assert(t && mode==SDL_BLENDMODE_NONE); return !Fault::now(fail.blend);
}
bool SDL_SetTextureScaleMode(SDL_Texture *t,SDL_ScaleMode mode) {
    assert(t && mode==SDL_SCALEMODE_LINEAR); return !Fault::now(fail.scale);
}
bool SDL_SetRenderClipRect(SDL_Renderer *r,const SDL_Rect *box) {
    assert(r==&display && !target);
    clipped=box!=nullptr;
    if (!box) ++unclips;
    if (Fault::now(fail.clip)) return false;
    queuedClip=box ? *box : SDL_Rect{};
    return true;
}
bool SDL_SetGPURenderStateFragmentUniforms(SDL_GPURenderState *p,Uint32 slot,const void *bytes,Uint32 n) {
    assert(p && p->fragment && slot==0 && n==p->bytes.size());
    if (Fault::now(fail.push)) return false;
    memcpy(p->bytes.data(),bytes,n); ++p->writes; ++uniforms;
    return true;
}

namespace mo_world {
#include "lighting.inc"
struct Atmosphere { int w=0,h=0; std::vector<uint32_t> fog; };
struct {
    struct { bool active=false,live=false; std::vector<uint32_t> frame; } art;
    struct {
        bool paint(int) const { return true; }
        void clear() {}
        void load(const void *,int,int,int) {}
        bool loadDamage(const void *,int,int,int) { return true; }
        bool loadSpindles(const void *,int,int,int) { return true; }
    } silhouettes;
    bool equipmentReady=false,turnsReady=false,enabled=false;
    Lighting lights{};
    Atmosphere weather;
    int tick=0,width=0,height=0;
    uint64_t artRevision=0;
    void *surface=nullptr;
} scene;
}
namespace mo_art {
namespace equipment { bool directory(const Uint8 *,int) { return true; } }
namespace turntable { bool ready(const Uint8 *,int) { return true; } }
struct Sprites { static constexpr int rows=32; };
}
namespace mo_atlas {
SDL_Surface *readArtwork(const char *path) {
    if (fail.artwork && strstr(path,"structures.png")) return nullptr;
    // No bitmap decoding here. Only directory offsets are touched.
    static Uint8 pixels[1536*4*1537]={70,72,1,255,192,1,32,255};
    auto *s=new SDL_Surface{};
    s->w=s->h=2; s->pixels=pixels;
    if (strstr(path,"structures-damage")) { s->w=2560; s->h=2048; }
    else if (strstr(path,"fixed-heads")) { s->w=1536; s->h=2560; }
    else if (strstr(path,"spindles")) { s->w=2048; s->h=2304; }
    s->pitch=s->w*4; return s;
}
namespace bank {
SDL_Texture *load(SDL_Renderer *r,const std::string &) {
    return SDL_CreateTexture(r,SDL_PIXELFORMAT_RGBA32,SDL_TEXTUREACCESS_STATIC,4,4);
}
}
}
#define MO_FRAMES_FILE "/empty"
namespace mo_frames {
struct {
    SDL_Texture *texture=nullptr;
    bool openFile(SDL_Renderer *r,const std::string &) {
        texture=SDL_CreateTexture(r,SDL_PIXELFORMAT_RGBA32,SDL_TEXTUREACCESS_STATIC,8,8);
        return texture!=nullptr;
    }
    bool upload() { ++frameUploads; return !fail.frames; }
    void release() { if (texture) SDL_DestroyTexture(texture); texture=nullptr; }
} cache;
}
namespace mo_animation {
struct { void open(const char *) {} void release() {} } bank;
}
