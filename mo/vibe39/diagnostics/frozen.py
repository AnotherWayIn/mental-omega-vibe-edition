# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare two shaders using one set of live textures, camera and lights.

This is injected into disposable --trace-cost builds only. Set
MO_FROZEN_DRAW=1 with extended.py --capture to exercise the comparison.
"""
from hashlib import sha256
from .inject_cost import put, replace_once


def reference(project):
    # Reverse only the optimized paths. Pin the source so the control
    # never silently changes together with the candidate.
    path=project/'platform/sdl'
    s=(path/'mo_metal.hpp').read_text()
    a=s.index('// Outlines and lit sprites')
    b=s.index(' float3 spriteColor(',a)
    s=s[:a]+'inline'+s[b:]
    a=s.index('    // No emitters means')
    b=s.index('    uint2 tile=min(uint2(pix',a)
    s=s[:a]+s[b:]
    s=replace_once(s,'    if (bits==0u) return saturate(color);\n','')
    s=replace_once(s,'} else if (air.r>0.) {','} else {')
    assert sha256(s.encode()).hexdigest()=='42e8e46e365bb5e634f82dc3294af37983796798a2ba27d68bbf3d12974703d0'
    redraw=replace_once((path/'mo_redraw.hpp').read_text(),
                        '__attribute__((noinline)) float3 specialistFrame(', 'inline float3 specialistFrame(')
    return s.replace('#include "mo_redraw.hpp"',redraw)


def instrument(host,project,target):
    metal=(project/'platform/sdl/mo_metal.hpp').read_text()
    if 'info.num_samplers = 9;' not in metal:
        return modern(host,project,target,metal)
    return legacy(host,project,target)


def modern(host,project,target,metal):
    from .freeze167.pin import HERE, MSL_SHA, reference
    atlas=(project/'platform/sdl/mo_atlas_binding.hpp').read_text()
    source=reference(metal,atlas)
    # Bind all eleven supplemental textures through the real method. The
    # comparison state borrows them without modifying any live shader/state.
    atlas=replace_once(atlas,'private:', '''    SDL_GPURenderState *comparison(SDL_GPUShader *ref) const {
        if (!ref || !ready || !map || !weather || !extra || !damage || !heads ||
            !spindles || !mo_frames::cache.texture) return nullptr;
        return pairState(map,ref);
    }
private:''')
    # Witness actual successful SDL submissions inside the copied C++ only.
    # The Metal strings and dispatch decisions stay byte-for-byte intact.
    for state in ('state','atlas.fieldState','atlas.roofState'):
        metal=replace_once(metal,'SDL_SetGPURenderStateFragmentUniforms('+state+',',
                           'vibeUpload('+state+',')
    key='    Params last{};'
    metal=replace_once(metal,key,key+'\n'+(HERE/'observer.inc').read_text())
    key='SDL_SetGPURenderState(r,pass) && SDL_RenderTexture(r,picture,src,dest);'
    metal=replace_once(metal,'return '+key,'const bool ok='+key+'''
            vibeWatch.note(pass,ok);
            return ok;''')
    put(target/'mo_atlas_binding.hpp',atlas)
    put(target/'mo_metal.hpp',metal)

    key='    auto draw_picture = [&](bool with_hd) {'
    host=replace_once(host,key,'''    SDL_GPURenderState *vibeReplay=nullptr;
    int vibeBlits=0,vibeRoofs=0;
    bool vibeEnhanced=false;
    auto vibeCheck=[](bool ok,const char *where) {
        if (!ok) {fprintf(stderr,"mo-frozen-error %s (%s)\\n",where,SDL_GetError());abort();}
    };
'''+key)
    host=replace_once(host,'!ra2port::movie_playing() && metal.update(field);',
                      '''!ra2port::movie_playing() && (vibeReplay || metal.update(field));
        if (!vibeReplay) vibeEnhanced=enhance;''')
    key='''            if (enhance) {
                const bool drawn=metal.render(renderer,texture,src,dest);'''
    host=replace_once(host,key,'''            if (vibeReplay) {
                vibeCheck(enhance && metal.split,"split state unavailable");
                const bool pair=vibeReplay==metal.atlas.fieldState;
                if (pair || vibeReplay==metal.state) {
                    auto *roof=pair && (!src || src->x<metal.last.rect[2]) ? metal.atlas.roofState : nullptr;
                    metal.vibeWatch={vibeReplay,roof};
                    // Toggle only the dispatch flag to exercise the ordinary
                    // single-pass fallback with the same live primary state.
                    if (!pair) metal.split=false;
                    const bool drawn=metal.render(renderer,texture,src,dest);
                    vibeCheck(drawn && metal.split==pair && metal.vibeWatch.done(),"wrong draw sequence");
                    metal.vibeWatch={};
                    if (!pair) metal.split=true;
                    if (roof) ++vibeRoofs;
                } else {
                    vibeCheck(SDL_SetGPURenderState(renderer,vibeReplay),"reference bind");
                    vibeCheck(SDL_RenderTexture(renderer,texture,src,dest),"reference draw");
                }
                vibeCheck(SDL_SetGPURenderState(renderer,nullptr),"unbind");
                ++vibeBlits;
                return;
            }
'''+key)
    # Compare the complete fragment output before voxels, HUD and labels
    # cover any candidate errors. Keep the real host zoom/split transforms.
    host=replace_once(host,'''        if (!with_hd) hd_shown = false;
        SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255);
        SDL_RenderClear(renderer);''',
                       '''        if (!with_hd || vibeReplay) hd_shown = false;
        const bool vibeColor=SDL_SetRenderDrawColor(renderer, 0, 0, 0, 255);
        const bool vibeClear=SDL_RenderClear(renderer);
        if (vibeReplay) vibeCheck(vibeColor && vibeClear,"clear");''')
    key='        if (with_hd) draw_console('
    host=replace_once(host,key,'        if (vibeReplay) {hd_shown=hd_was;return;}\n'+key)
    key='            // RA2_NATIVE_HD_COMPARE=1 (HD vehicles, lane C16):'
    replay=(HERE/'replay.inc').read_text().replace('@SHA@',MSL_SHA)
    replay=replace_once(replay,'@MSL@',source)
    return replace_once(host,key,replay+key)


def legacy(host,project,target):
    ref=reference(project)
    ref=ref[ref.index('static const char source[]'):ref.index('struct Pipeline {')]
    ref=ref.replace('static const char source[]','static const char Vibe_Original[]')
    # Keep private access local to the copied host translation unit.
    atlas=project/'platform/sdl/mo_atlas_binding.hpp'
    put(target/atlas.name,replace_once(atlas.read_text(),'private:', 'public:'))
    metal=project/'platform/sdl/mo_metal.hpp'
    put(target/metal.name,metal.read_text())
    host=replace_once(host,'    auto draw_picture = [&](bool with_hd) {',
                      '''    bool frozen=false;
    auto draw_picture = [&](bool with_hd) {''')
    host=replace_once(host,'        if (with_hd) draw_console(',
                     '        if (frozen) {hd_shown=hd_was;return;}\n        if (with_hd) draw_console(')
    key='            // RA2_NATIVE_HD_COMPARE=1 (HD vehicles, lane C16):'
    code=r'''
            if (getenv("MO_FROZEN_DRAW") && window_dump_count>1 && metal.state) {
                @SOURCE@
                SDL_GPUShaderCreateInfo params{};
                params.stage=SDL_GPU_SHADERSTAGE_FRAGMENT;
                params.format=SDL_GPU_SHADERFORMAT_MSL;
                params.code=reinterpret_cast<const Uint8 *>(Vibe_Original);
                params.code_size=sizeof(Vibe_Original)-1;
                params.entrypoint="main0";
                params.num_samplers=9;
                params.num_uniform_buffers=1;
                auto *stock=SDL_CreateGPUShader(metal.device,&params);
                if (!stock) {fprintf(stderr,"mo-frozen failed shader %s\n", SDL_GetError());abort();}
                auto *live=metal.state;
                auto *saved=metal.atlas.shader;
                metal.atlas.shader=stock;
                auto *control=metal.atlas.bind(metal.atlas.map);
                metal.atlas.shader=saved;
                if (!control || !SDL_SetGPURenderStateFragmentUniforms(control,0,&metal.last,sizeof(metal.last))) abort();
                frozen=true;
                draw_picture(true);
                auto *before=SDL_RenderReadPixels(renderer,nullptr);
                metal.state=control;
                draw_picture(true);
                auto *after=SDL_RenderReadPixels(renderer,nullptr);
                if (!before || !after || before->w!=after->w || before->h!=after->h ||
                    before->format!=after->format || SDL_BYTESPERPIXEL(before->format)!=4) abort();
                int changed=0,big=0,peak=0;
                for (int y=0;y<before->h;++y) {
                    auto *a=static_cast<const Uint8*>(before->pixels)+y*before->pitch;
                    auto *b=static_cast<const Uint8*>(after->pixels)+y*after->pitch;
                    for (int x=0;x<4*before->w;x+=4) {
                        int d=0;
                        for (int c=x;c<x+4;++c) d=std::max(d,std::abs(int(a[c])-b[c]));
                        peak=std::max(d,peak); changed+=d!=0;big+=d>1;
                    }
                }
                fprintf(stderr,"mo-frozen %d %d %d lights %d pixels %d changed %d peak %d beyond_one %d\n",
                        window_dump_count-1,ra2port_last_frame(),int(metal.last.lighting.enabled),
                        int(metal.last.lighting.count),before->w*before->h,changed,peak,big);
                SDL_DestroySurface(before);
                SDL_DestroySurface(after);
                metal.state=live;
                SDL_DestroyGPURenderState(control);
                SDL_ReleaseGPUShader(metal.device,stock);
                frozen=false;
                draw_picture(true);
            }
'''
    return replace_once(host,key,code.replace('@SOURCE@',ref)+key)
