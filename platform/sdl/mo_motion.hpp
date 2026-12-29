// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#ifdef MO_MAC_METAL
extern "C" int mo_local_game_speed();
namespace mo_motion {
// The only inputs are the two finished, visibility-tested Mac pictures.
// Never access live game objects, spawn a second game tick or warp the HUD.
static const char source[]=R"metal(
#include <metal_stdlib>
using namespace metal;
struct Input { float4 color [[user(locn0)]]; float2 uv [[user(locn1)]]; };
struct Params { float4 field; float4 shift; };
inline float diff(float3 a,float3 b) {return dot(abs(a-b),float3(.26,.61,.13));}
fragment float4 main0(Input i [[stage_in]],texture2d<float> current [[texture(0)]],
                      texture2d<float> previous [[texture(1)]],sampler linearFilter [[sampler(1)]],
                      constant Params &p [[buffer(0)]]) {
    float2 size=float2(current.get_width(),current.get_height()), loc=i.uv*size;
    float2 lo=p.field.xy+.5,hi=p.field.zw-.5;
    float3 fixed=current.read(uint2(loc)).rgb;
    if (any(loc<lo) || any(loc>hi)) return float4(fixed,1.);
    float f=p.shift.z;
    float2 a=loc+p.shift.xy*f,b=loc-p.shift.xy*(1.-f);
    bool validA=all(a>=lo) && all(a<=hi), validB=all(b>=lo) && all(b<=hi);
    if (!validA && !validB) return float4(fixed,1.);
    float3 old=previous.sample(linearFilter,a/size,level(0)).rgb;
    float3 now=current.sample(linearFilter,b/size,level(0)).rgb;
    if (!validA) return float4(now,1.);
    if (!validB) return float4(old,1.);
    // Exact camera reprojection handles most of the battlefield. Keep the
    // new fog mask and stationary overlays (e.g. mission messages) sharp.
    if (all(now<.005)) return float4(now,1.);
    if (any(abs(p.shift.xy)>.1) && diff(fixed,previous.read(uint2(loc)).rgb)<.006 &&
        diff(old,now)>.08) return float4(fixed,1.);
    float error=diff(old,now);
    if (error>.06 && all(min(a,b)>lo+10.) && all(max(a,b)<hi-10.)) {
        // Symmetric two-sided matches on small moving edges. Prefer a
        // zero vector unless a pair of neighbouring samples also agrees.
        constexpr float2 dirs[]={float2(1,0),float2(-1,0),float2(0,1),float2(0,-1),
            float2(1,.5),float2(1,-.5),float2(-1,.5),float2(-1,-.5)};
        float best=error*.65;
        float2 axis=float2(0);
        // Refine the best axis at half stride for narrow silhouettes and
        // rotating guns, then test a longer stride for fast flyovers.
        for (int k=0;k<10;++k) {
            if (k==8 && all(axis==0.)) break;
            float2 d=k<8 ? dirs[k]*p.shift.w : axis*(k==8?.5:2.);
            float2 x=(a-d*f)/size, y=(b+d*(1.-f))/size;
            float3 A=previous.sample(linearFilter,x,level(0)).rgb;
            float3 B=current.sample(linearFilter,y,level(0)).rgb;
            float cost=diff(A,B);
            if (cost>=best || all(B<.005)) continue;
            float2 v=float2(-d.y,d.x)*(k==9?.225:.45)/size;
            cost+=.5*diff(previous.sample(linearFilter,x+v,level(0)).rgb,current.sample(linearFilter,y+v,level(0)).rgb);
            cost+=.5*diff(previous.sample(linearFilter,x-v,level(0)).rgb,current.sample(linearFilter,y-v,level(0)).rgb);
            if (cost<best) { if (k<8) axis=d; best=cost; old=A; now=B; }
        }
    }
    return float4(mix(old,now,f),1.);
}
)metal";

struct Motion {
    struct View { float x,y,right,bottom; };
    struct Params { View field; float dx,dy,phase,stride; };
    SDL_GPUDevice *device=nullptr;
    SDL_GPUShader *shader=nullptr;
    SDL_GPUSampler *filter=nullptr;
    SDL_Texture *picture[2]{};
    SDL_GPURenderState *state[2]{};
    int slot=0;
    bool live=false,failed=false;
    View view{};
    int previousX=0,previousY=0;
    void release() {
        for(auto &s:state) if(s) SDL_DestroyGPURenderState(s);
        for(auto *t:picture) if(t) SDL_DestroyTexture(t);
        if(filter) SDL_ReleaseGPUSampler(device,filter);
        if(shader) SDL_ReleaseGPUShader(device,shader);
        *this={};
    }
    bool init(SDL_Renderer *r,int w,int h) {
        device=SDL_GetGPURendererDevice(r);
        if (!device) return false;
        SDL_GPUShaderCreateInfo spec{};
        spec.stage=SDL_GPU_SHADERSTAGE_FRAGMENT;
        spec.format=SDL_GPU_SHADERFORMAT_MSL;
        spec.entrypoint="main0";
        spec.code=(const Uint8 *)source;
        spec.code_size=sizeof(source)-1;
        spec.num_samplers=2;
        spec.num_uniform_buffers=1;
        shader=SDL_CreateGPUShader(device,&spec);
        SDL_GPUSamplerCreateInfo options{};
        options.min_filter=options.mag_filter=SDL_GPU_FILTER_LINEAR;
        options.address_mode_u=options.address_mode_v=options.address_mode_w=SDL_GPU_SAMPLERADDRESSMODE_CLAMP_TO_EDGE;
        filter=SDL_CreateGPUSampler(device,&options);
        if (!shader || !filter) return false;
        for (int i=0;i<2;++i) {
            auto *t=picture[i]=SDL_CreateTexture(r,SDL_PIXELFORMAT_BGRA32,SDL_TEXTUREACCESS_TARGET,w,h);
            if (!t || !SDL_SetTextureBlendMode(t,SDL_BLENDMODE_NONE)) return false;
            SDL_GPUTextureSamplerBinding binding{};
            binding.texture=static_cast<SDL_GPUTexture *>(SDL_GetPointerProperty(SDL_GetTextureProperties(t),
                                      SDL_PROP_TEXTURE_GPU_TEXTURE_POINTER,nullptr));
            binding.sampler=filter;
            SDL_GPURenderStateCreateInfo desc{};
            desc.fragment_shader=shader;
            desc.num_sampler_bindings=1;
            desc.sampler_bindings=&binding;
            if (!binding.texture || !(state[i]=SDL_CreateGPURenderState(r,&desc))) return false;
        }
        fprintf(stderr,"mo-motion: Metal interpolation %dx%d\n",w,h);
        return true;
    }
    bool begin(SDL_Renderer *r) {
        int w,h;
        if (failed || SDL_GetRenderTarget(r) || !SDL_GetCurrentRenderOutputSize(r,&w,&h) || w<=0 || h<=0) return false;
        if (picture[0] && (w!=picture[0]->w || h!=picture[0]->h)) release();
        if ((!shader && !init(r,w,h)) || !SDL_SetRenderTarget(r,picture[slot])) {
            fprintf(stderr,"mo-motion: direct display (%s)\n",SDL_GetError());
            release(); failed=true;
            return false;
        }
        return true;
    }
    bool between(SDL_Renderer *r,const Params &p) {
        auto *pass=state[1-slot];
        if (!SDL_SetGPURenderStateFragmentUniforms(pass,0,&p,sizeof(p)) || !SDL_SetGPURenderState(r,pass))
            return false;
        bool ok=SDL_RenderTexture(r,picture[slot],nullptr,nullptr);
        SDL_SetGPURenderState(r,nullptr);
        return ok;
    }
};
struct Clock {
    static constexpr Uint64 step=16666667;
    static constexpr Uint64 displayLead=28750000;
    static constexpr Uint64 acquireBudget=4000000;
    Uint64 due=0;
    int last=-1, speed=-1;
    bool start(bool active,int frame) {
        int rate=active ? mo_local_game_speed() : -1;
        if (rate<0 || rate>6) {due=0;last=-1;speed=-1;return false;}
        if (speed!=rate) {
            speed=rate;due=0;last=-1;
            fprintf(stderr,"mo-pace: 60 Hz windowed gameplay speed %d\n",rate);
        }
        if (frame==last) return false;
        last=frame;
        return true;
    }
    bool midpoint(Uint64 now) {
        if (now<=due+step/2) return true;
        // After a busy tick the old 3/4 deadline could drop a whole
        // succession of midpoints. Rephase once at normal speed so the
        // primary picture is scheduled 12.5 ms after the midpoint. Drop
        // stale work after a long stall or at higher interpolation ratios.
        if (speed==2 && now<=due+step*5/4) {
            due=now-step/4;
            return true;
        }
        if (now<=due+step*3/4) return true;
        due+=step;
        return false;
    }
    // The local Metal queue has display lead time. Preserve the display
    // phase across a short CPU stall and discard deadlines after longer
    // interruptions such as switching Spaces or resuming a minimized game.
    bool queuedMidpoint(Uint64 now) {
        if (speed==2 && now<=due+step*3/2) return true;
        return midpoint(now);
    }
    // Fast local games have one completed picture per tick. Let Metal use
    // the end of an otherwise idle interval for drawable acquisition. The
    // CPU still observes the same tick boundary after SDL returns.
    Uint64 reservePrimary(Uint64 now) {
        if (!due || now>due+6*step) {
            due=now;
        } else if (now>due+2*step) {
            // A fresh displayLead on top of a short overrun can stall the
            // display again. Roll forward by whole expired slots, retaining
            // the phase and enough lead for the GPU. Present every picture.
            constexpr Uint64 usable=displayLead-acquireBudget;
            due+=((now-due-usable+step-1)/step)*step;
        }
        const Uint64 boundary=due;
        due+=step;
        return boundary;
    }
    static void waitUntil(Uint64 deadline) {
        const Uint64 now=SDL_GetTicksNS();
        if (now<deadline) SDL_DelayPrecise(deadline-now);
    }
    void wait(bool scheduled=false) {
        Uint64 now=SDL_GetTicksNS();
        Uint64 tolerance=scheduled ? 2*step : step*3/4;
        if (!due || now>due+tolerance) due=now;
        if (now<due) SDL_DelayPrecise(due-now);
        due+=step;
    }
};
}
#endif
