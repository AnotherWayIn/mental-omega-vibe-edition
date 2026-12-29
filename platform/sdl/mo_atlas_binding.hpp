// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <SDL3/SDL.h>
#include <cstdio>
#include <cstring>
#include <string>
#include "mo_art_bank.hpp"
#include "mo_animations.hpp"
#include "mo_atmosphere.hpp"

namespace mo_atlas {

// The renderer supplies the ordinary picture in slot 0. Its custom state
// copies the additional bindings, but owns none of their GPU resources.
struct Binding {
    // Each of the optional states references the same textures as the
    // primary state. Pipeline owns both shaders and the primary state.
    SDL_GPUShader *fieldShader = nullptr;
    SDL_GPURenderState *fieldState = nullptr, *roofState = nullptr;
    uint64_t generation = 0;
    bool ready = false;

    SDL_GPURenderState *create(SDL_Renderer *r, SDL_GPUShader *fragment, const char *directory) {
        renderer = r;
        shader = fragment;
        device = SDL_GetGPURendererDevice(r);
        if (!device || !shader) return nullptr;
        linear = sampler(SDL_GPU_FILTER_LINEAR);
        point = sampler(SDL_GPU_FILTER_NEAREST);
        const Uint32 empty = 0;
        map = texture(&empty, 1, 1, sizeof(empty));
        if (!linear || !point || !map) {
            release();
            return nullptr;
        }

        // Also bind valid transparent texels for the non-atlas path. This
        // keeps the Metal argument layout identical for both presets.
        if (directory && *directory) {
            const char *names[] = {"terrain.png", "structures.png", "troops.png", "blasts.png"};
            const std::string root(directory);
            ready = true;
            for (int i=0; i<4; ++i) {
                const std::string path = root + "/" + names[i];
                sheets[i] = load(path.c_str(),i==1);
                if (!sheets[i]) {
                    std::fprintf(stderr, "mo-atlas: %s unavailable (%s), using standard art\n",
                                 names[i], SDL_GetError());
                    clearSheets();
                    break;
                }
            }
            // Only modern sheets carry a damage table. A missing optional
            // sheet must keep the existing art profile usable.
            if (ready && mo_world::scene.silhouettes.paint(17)) {
                const auto path=root+"/structures-damage.png";
                auto *rgba=readArtwork(path.c_str());
                if(rgba) {
                    if(rgba->w==2560 && rgba->h==2048)
                        damage=texture(rgba->pixels,rgba->w,rgba->h,rgba->pitch);
                    if (damage && !mo_world::scene.silhouettes.loadDamage(
                            rgba->pixels,rgba->w,rgba->h,rgba->pitch)) {
                        SDL_DestroyTexture(damage);
                        damage=nullptr;
                    }
                    SDL_DestroySurface(rgba);
                }
                if (!damage) SDL_ClearError();
                else std::fprintf(stderr,"mo-atlas: loaded damage layer 2560x2048\n");
            }
            if (ready && damage) {
                auto *rgba=readArtwork((root+"/fixed-heads.png").c_str());
                if (rgba) {
                    // There are 14 rows of 32 headings. Decline unknown
                    // layouts before uploading any indices to the GPU.
                    constexpr unsigned char key[]={70,72,1,255,192,1,32,255};
                    if(rgba->w==1536 && (rgba->h==1536 || rgba->h==2560) && rgba->pitch>=4*1536 &&
                       !std::memcmp(key,rgba->pixels,sizeof key))
                        heads=texture(rgba->pixels,rgba->w,rgba->h,rgba->pitch);
                    mo_world::scene.equipmentReady=heads && mo_art::equipment::directory(
                        static_cast<const unsigned char*>(rgba->pixels)+1264*rgba->pitch,rgba->pitch);
                    mo_world::scene.turnsReady=heads && rgba->h==2560 && mo_art::turntable::ready(
                        static_cast<const unsigned char*>(rgba->pixels)+1536*rgba->pitch,rgba->pitch);
                    SDL_DestroySurface(rgba);
                }
                if (!heads) SDL_ClearError();
                else {
                    std::fprintf(stderr,"mo-atlas: loaded 448 turret projections %dx%d\n",heads->w,heads->h);
                    if (mo_world::scene.turnsReady)
                        std::fprintf(stderr,"mo-atlas: loaded 192 indexed headings and 30 rotating tower poses\n");
                }
            }
            if (ready && heads) {
                auto *rgba=readArtwork((root+"/spindles.png").c_str());
                if (rgba) {
                    if (rgba->w==2048 && rgba->h==2304)
                        spindles=texture(rgba->pixels,rgba->w,rgba->h,rgba->pitch);
                    if (spindles && !mo_world::scene.silhouettes.loadSpindles(
                            rgba->pixels,rgba->w,rgba->h,rgba->pitch)) {
                        SDL_DestroyTexture(spindles);
                        spindles=nullptr;
                    }
                    SDL_DestroySurface(rgba);
                }
                if (!spindles) SDL_ClearError();
                else std::fprintf(stderr,"mo-atlas: loaded 358 moving assemblies 2048x2304\n");
            }
            if (ready && !(extra = bank::load(renderer, root))) {
                std::fprintf(stderr, "mo-atlas: additional artwork unavailable (%s), using standard art\n",
                             SDL_GetError());
                clearSheets();
            }
        }
        if (ready && !mo_frames::cache.openFile(r,std::string(directory)+MO_FRAMES_FILE)) {
            mo_frames::cache.release();
            fprintf(stderr,"mo-frames: no frame pack, using base artwork\n");
        }
        if (mo_frames::cache.texture) mo_animation::bank.open(directory);
        SDL_GPURenderState *state = bind(map);
        if (!state) release();
        return state;
    }

    // A third-resolution view of shadows, warm and cool emitters,
    // smoke and lingering ground marks. Resize the two samplers atomically.
    bool uploadWeather(SDL_GPURenderState *&state,const mo_world::Atmosphere &a) {
        if (!ready || !state || a.fog.empty()) return false;
        if (weather && weather->w==a.w && weather->h==a.h)
            return SDL_UpdateTexture(weather,nullptr,a.fog.data(),a.w*4);
        auto *old=weather;
        weather=texture(a.fog.data(),a.w,a.h,a.w*4);
        auto *next=weather ? bind(map) : nullptr;
        if (!next) {
            if (weather) SDL_DestroyTexture(weather);
            weather=old;
            return false;
        }
        SDL_SetGPURenderState(renderer,nullptr);
        SDL_DestroyGPURenderState(state);
        state=next;
        if (old) SDL_DestroyTexture(old);
        return true;
    }

    // Call once before drawing the frame. On a resize, publish a fully
    // uploaded replacement before retiring anything from the old state.
    // The caller must resend its uniforms when the state pointer changes.
    bool upload(SDL_GPURenderState *&state, const void *pixels, int w, int h, int pitch) {
        if (!ready || !state || !pixels || w <= 0 || h <= 0 || pitch/4 < w) return false;
        if (map->w == w && map->h == h)
            return SDL_UpdateTexture(map, nullptr, pixels, pitch);
        SDL_Texture *next = texture(pixels, w, h, pitch);
        if (!next) return false;
        SDL_GPURenderState *replacement = bind(next);
        if (!replacement) {
            SDL_DestroyTexture(next);
            return false;
        }
        SDL_SetGPURenderState(renderer, nullptr);
        SDL_DestroyGPURenderState(state);
        SDL_DestroyTexture(map);
        map = next;
        state = replacement;
        return true;
    }

    // The pipeline destroys its current render state first. The renderer
    // and its device must still exist when these resources are released.
    void release() {
        clearField();
        mo_frames::cache.release();
        mo_animation::bank.release();
        clearSheets();
        if (map) SDL_DestroyTexture(map);
        if (weather) SDL_DestroyTexture(weather);
        if (linear) SDL_ReleaseGPUSampler(device, linear);
        if (point) SDL_ReleaseGPUSampler(device, point);
        *this = Binding{};
    }

private:
    SDL_Renderer *renderer = nullptr;
    SDL_GPUDevice *device = nullptr;
    SDL_GPUShader *shader = nullptr;
    SDL_GPUSampler *linear = nullptr, *point = nullptr;
    SDL_Texture *sheets[4]{}, *map = nullptr, *extra = nullptr, *weather = nullptr, *damage = nullptr, *heads = nullptr, *spindles = nullptr;

    void clearSheets() {
        mo_world::scene.silhouettes.clear();
        if (spindles) SDL_DestroyTexture(spindles);
        spindles=nullptr;
        if (heads) SDL_DestroyTexture(heads);
        heads = nullptr;
        mo_world::scene.equipmentReady=mo_world::scene.turnsReady=false;
        if (damage) SDL_DestroyTexture(damage);
        damage = nullptr;
        if (extra) SDL_DestroyTexture(extra);
        extra = nullptr;
        for (auto &sheet : sheets) {
            if (sheet) SDL_DestroyTexture(sheet);
            sheet = nullptr;
        }
        ready = false;
    }

    void clearField() {
        if (fieldState) SDL_DestroyGPURenderState(fieldState);
        if (roofState) SDL_DestroyGPURenderState(roofState);
        fieldState=roofState=nullptr;
    }

    SDL_GPUSampler *sampler(SDL_GPUFilter filter) const {
        SDL_GPUSamplerCreateInfo info{};
        info.min_filter = info.mag_filter = filter;
        info.mipmap_mode = SDL_GPU_SAMPLERMIPMAPMODE_NEAREST;
        info.address_mode_u = info.address_mode_v = info.address_mode_w = SDL_GPU_SAMPLERADDRESSMODE_CLAMP_TO_EDGE;
        return SDL_CreateGPUSampler(device, &info);
    }

    // On SDL 3.4's GPU backend, UpdateTexture copies straight into the
    // current command buffer's transfer. STREAMING would add a redundant
    // full-size CPU allocation for LockTexture, which this path never uses.
    SDL_Texture *texture(const void *pixels, int w, int h, int pitch) const {
        SDL_Texture *t = SDL_CreateTexture(renderer, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STATIC, w, h);
        if (t && !SDL_UpdateTexture(t, nullptr, pixels, pitch)) {
            SDL_DestroyTexture(t);
            return nullptr;
        }
        return t;
    }

    SDL_Texture *load(const char *path,bool structures) const {
        SDL_Surface *rgba = readArtwork(path);
        if (!rgba) return nullptr;
        SDL_Texture *t = texture(rgba->pixels, rgba->w, rgba->h, rgba->pitch);
        if (t && structures)
            mo_world::scene.silhouettes.load(rgba->pixels,rgba->w,rgba->h,rgba->pitch);
        SDL_DestroySurface(rgba);
        return t;
    }

    SDL_GPURenderState *bind(SDL_Texture *uv) {
        // Keep the previous combination usable if the primary bind fails.
        // An incomplete optional pair must never outlive an old texture.
        auto *base=pairState(uv,shader);
        if (!base) return nullptr;
        auto *lower=ready && fieldShader ? pairState(uv,fieldShader) : nullptr;
        auto *upper=lower ? pairState(uv,shader) : nullptr;
        if (lower && !upper) {
            SDL_DestroyGPURenderState(lower);
            lower=nullptr;
        }
        clearField();
        fieldState=lower;
        roofState=upper;
        ++generation;
        return base;
    }
    SDL_GPURenderState *pairState(SDL_Texture *uv, SDL_GPUShader *fragment) const {
        SDL_GPUTextureSamplerBinding slots[11]{};
        for (int i=0; i<11; ++i) {
            SDL_Texture *t = uv;
            if (ready && i<4) t = sheets[i];
            if (ready && i==5) t = extra;
            if (i==7 && weather) t=weather;
            if (ready && i==8) t=damage ? damage : sheets[1];
            if (ready && i==9) t=heads ? heads : sheets[1];
            if (ready && i==10) t=spindles ? spindles : sheets[1];
            if (i==6 && mo_frames::cache.texture) t=mo_frames::cache.texture;
            const SDL_PropertiesID props = SDL_GetTextureProperties(t);
            slots[i].texture = static_cast<SDL_GPUTexture *>(
                SDL_GetPointerProperty(props, SDL_PROP_TEXTURE_GPU_TEXTURE_POINTER, nullptr));
            if (!slots[i].texture) {
                SDL_SetError("No native GPU texture for atlas slot %d", i + 1);
                return nullptr;
            }
            slots[i].sampler = i==4 ? point : linear;
        }
        SDL_GPURenderStateCreateInfo desc{};
        desc.fragment_shader = fragment;
        desc.num_sampler_bindings = 11;
        desc.sampler_bindings = slots;
        return SDL_CreateGPURenderState(renderer, &desc);
    }
};

} // namespace mo_atlas
