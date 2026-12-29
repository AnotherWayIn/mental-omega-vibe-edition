// SPDX-License-Identifier: GPL-3.0-or-later
            if (window_dump_count>1 && getenv("MO_FROZEN_DRAW") && !strcmp(getenv("MO_FROZEN_DRAW"),"1")) {
                static constexpr char reference[] = R"msl167(@MSL@)msl167";
                static_assert(sizeof(reference)-1 == 426340, "dev167 MSL bytes");
                static_assert(sizeof(metal.last)==896, "dev167 fragment uniform layout");
                int rw=0,rh=0;
                vibeCheck(vibeEnhanced && texture && metal.device && metal.state && metal.initialized &&
                          !metal.failed && metal.last.lighting.enabled==3.f && !SDL_GetRenderTarget(renderer) &&
                          SDL_GetCurrentRenderOutputSize(renderer,&rw,&rh) && rw>0 && rh>0,
                          "expected a fully shaded battle frame");
                const auto snapshot=metal.last;
                const auto epoch=metal.atlas.generation;
                auto *base=metal.state,*lower=metal.atlas.fieldState,*upper=metal.atlas.roofState;
                auto top=snapshot;
                top.pressure[0]=-1.f;
                auto sameInputs=[&]() {
                    return metal.split && epoch && metal.boundGeneration==epoch && metal.atlas.generation==epoch &&
                           metal.fieldShader && metal.atlas.fieldShader==metal.fieldShader && metal.shader!=metal.fieldShader &&
                           base==metal.state && lower==metal.atlas.fieldState && upper==metal.atlas.roofState &&
                           base!=lower && base!=upper && lower!=upper && snapshot.pressure[0]==0.f &&
                           !memcmp(&snapshot,&metal.last,sizeof(snapshot)) &&
                           metal.vibeBase.matches(base,epoch,snapshot) &&
                           metal.vibeField.matches(lower,epoch,snapshot) &&
                           metal.vibeRoof.matches(upper,epoch,top);
                };
                vibeCheck(sameInputs(),"split states or fragment uniforms");
                const int frame=ra2port_last_frame();
                SDL_GPUShaderCreateInfo params{};
                params.stage=SDL_GPU_SHADERSTAGE_FRAGMENT;
                params.format=SDL_GPU_SHADERFORMAT_MSL;
                params.code=reinterpret_cast<const Uint8 *>(reference);
                params.code_size=sizeof(reference)-1;
                params.entrypoint="main0";
                params.num_samplers=12;
                params.num_uniform_buffers=1;
                auto *stock=SDL_CreateGPUShader(metal.device,&params);
                vibeCheck(stock!=nullptr,"dev167 shader");
                auto *control=metal.atlas.comparison(stock);
                vibeCheck(control && control!=base && control!=lower && control!=upper &&
                          SDL_SetGPURenderStateFragmentUniforms(control,0,&snapshot,sizeof(snapshot)),
                          "reference textures and uniforms");
                auto capture=[&](SDL_GPURenderState *pass) {
                    vibeBlits=vibeRoofs=0;
                    vibeReplay=pass;
                    draw_picture(true);
                    vibeReplay=nullptr;
                    auto *s=SDL_RenderReadPixels(renderer,nullptr);
                    vibeCheck(vibeBlits>0 && s && s->pixels && s->w==rw && s->h==rh &&
                              SDL_BYTESPERPIXEL(s->format)==4 && s->pitch>=4*rw &&
                              frame==ra2port_last_frame() && sameInputs(),
                              "incomplete readback or changed frame");
                    bool varied=false;
                    for (int y=0;y<rh && !varied;++y) {
                        auto *row=static_cast<const Uint8*>(s->pixels)+y*s->pitch;
                        varied=memcmp(row,s->pixels,4) || memcmp(row,row+4,4*(rw-1));
                    }
                    vibeCheck(varied,"empty battle image");
                    return s;
                };
                auto *dualPixels=capture(lower);
                const int layout=vibeBlits,roofs=vibeRoofs;
                vibeCheck(roofs>0 && roofs<=layout,"no building pass");
                auto *singlePixels=capture(base);
                vibeCheck(vibeBlits==layout && !vibeRoofs && dualPixels->format==singlePixels->format,
                          "single layout or format");
                auto *refPixels=capture(control);
                vibeCheck(vibeBlits==layout && !vibeRoofs && singlePixels->format==refPixels->format,
                          "dev167 layout or format");
                fprintf(stderr,"mo-trial %d %d generation %llu fields %d roofs %d primary %d dev167 %d uniforms %zu selector -1\n",
                        window_dump_count-1,frame,(unsigned long long)epoch,layout,roofs,layout,vibeBlits,sizeof(snapshot));
                auto differences=[&](const char *label,SDL_Surface *livePixels,SDL_Surface *against) {
                int changed=0,big=0,peak=0,px=-1,py=-1;
                int x0=rw,y0=rh,x1=-1,y1=-1;
                unsigned long long absolute=0;
                for (int y=0;y<rh;++y) {
                    auto *a=static_cast<const Uint8*>(livePixels->pixels)+y*livePixels->pitch;
                    auto *b=static_cast<const Uint8*>(against->pixels)+y*against->pitch;
                    if (!memcmp(a,b,4*rw)) continue;
                    for (int x=0;x<rw;++x) {
                        int d=0;
                        for (int k=4*x;k<4*x+4;++k) {
                            const int diff=std::abs(int(a[k])-int(b[k]));
                            absolute+=diff;
                            d=std::max(d,diff);
                        }
                        if (!d) continue;
                        ++changed;
                        big+=d>1;
                        if (d>peak) {peak=d;px=x;py=y;}
                        x0=std::min(x,x0); x1=std::max(x,x1);
                        y0=std::min(y,y0); y1=std::max(y,y1);
                    }
                }
                if (!changed) x0=y0=-1;
                fprintf(stderr,"%s-detail %d %d dev167 @SHA@ slots 12 layout %d output %dx%d camera %.0f %.0f field %.0f %.0f %.0f %.0f absolute %llu peak_at %d %d bounds %d %d %d %d\n",
                        label,window_dump_count-1,frame,layout,rw,rh,snapshot.lighting.worldX,snapshot.lighting.worldY,
                        snapshot.rect[0],snapshot.rect[1],snapshot.rect[2],snapshot.rect[3],
                        absolute,px,py,x0,y0,x1,y1);
                fprintf(stderr,"%s %d %d %d lights %d pixels %d changed %d peak %d beyond_one %d\n",
                        label,window_dump_count-1,frame,int(snapshot.lighting.enabled),int(snapshot.lighting.count),
                        rw*rh,changed,peak,big);
                };
                differences("mo-frozen",dualPixels,refPixels);
                differences("mo-primary",singlePixels,refPixels);
                differences("mo-split",dualPixels,singlePixels);
                SDL_DestroySurface(dualPixels);
                SDL_DestroySurface(singlePixels);
                SDL_DestroySurface(refPixels);
                SDL_DestroyGPURenderState(control);
                SDL_ReleaseGPUShader(metal.device,stock);
                draw_picture(true);
            }
