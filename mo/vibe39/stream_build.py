# SPDX-License-Identifier: GPL-3.0-or-later
"""Build an isolated Metal texture upload variant using the existing SDL objects.

    python -B mo/vibe39/stream_build.py --trial

SDL source and the cmake build tree stay untouched.
"""
from hashlib import sha256
from pathlib import Path
import argparse
import os
import shlex
import shutil
import subprocess
import tempfile


here = Path(__file__).resolve().parent
project = here.parents[1]
build = project/'build/mac'
framework = 'libSDL3.0.dylib'
variant = here/'stream'
name = 'Mental Omega Vibe Edition.app'


def edit(source):
    if sha256(source.read_bytes()).hexdigest() != '657c91943086c7bd4b98cc7d12d44c891ea120fadcae106f3b7da3d971ff4155':
        raise ValueError('Unexpected SDL GPU renderer revision')
    text = source.read_text()

    def change(old, new):
        nonlocal text
        if text.count(old)!=1:
            raise ValueError(old)
        text = text.replace(old,new)

    change('} GPU_TextureData;', '''    SDL_GPUTransferBuffer *vibe_transfer;
    bool vibe_mapped;
    Uint8 vibe_writes;
} GPU_TextureData;''')
    signature = 'static bool GPU_UpdateTexture(SDL_Renderer *renderer, SDL_Texture *texture, const SDL_Rect *rect, const void *pixels, int pitch)\n{'
    change(signature, (here/'stream_upload.inc').read_text()+'\n'+signature+'''
    if (rect->w <= 4096 && pitch == rect->w * 4) {
        GPU_RenderData *rd = (GPU_RenderData *)renderer->internal;
        void *mapped = VibeMapFrame(rd, texture, rect);
        if (mapped) {
            SDL_memcpy(mapped, pixels, (size_t)pitch * rect->h);
            VibeSubmitFrame(rd, texture);
            return true;
        }
    }''')
    change('    data->locked_rect = *rect;', '''    data->locked_rect = *rect;
    void *mapped = VibeMapFrame((GPU_RenderData *)renderer->internal, texture, rect);
    if (mapped) {
        *pixels = mapped;
        *pitch = rect->w * 4;
        return true;
    }''')
    change('    rect = &data->locked_rect;', '''    if (data->vibe_mapped) {
        VibeSubmitFrame((GPU_RenderData *)renderer->internal, texture);
        return;
    }
    rect = &data->locked_rect;''')
    change('    SDL_free(data->pixels);','''    if (data->vibe_transfer) {
        if (data->vibe_mapped) {
            SDL_UnmapGPUTransferBuffer(renderdata->device, data->vibe_transfer);
        }
        SDL_ReleaseGPUTransferBuffer(renderdata->device, data->vibe_transfer);
    }
    SDL_free(data->pixels);''')
    return text


def run(*command):
    subprocess.run(command,check=True,cwd=build)


def profile_metal(commands, link, work):
    [command]=[shlex.split(s) for s in commands if ' -c ' in s and s.endswith('/SDL_gpu_metal.m')]
    original=Path(command[-1])
    src=original.read_text()
    anchor='[windowData->drawable addPresentedHandler:'
    if src.count(anchor)!=1: raise ValueError('Unexpected Metal swap implementation')
    inject=r'''[metalCommandBuffer->handle addCompletedHandler:^(id<MTLCommandBuffer> cmd) {
                        fprintf(stderr, "mo-gpu %u %llu %llu\n", (unsigned)submission,
                            (unsigned long long)(cmd.GPUStartTime * 1e9 + 0.5),
                            (unsigned long long)(cmd.GPUEndTime * 1e9 + 0.5));
                    }];
                    '''
    output=work/original.name
    output.write_text(src.replace(anchor,inject+anchor))
    command[-1]=str(output)
    command.insert(1,'-I'+str(original.parent))
    obj=command[command.index('-o')+1]
    for arg in ('-MT','-MF','-o'):
        command[command.index(arg)+1]=str(work/('gpu.d' if arg=='-MF' else 'gpu.o'))
    link[link.index(obj)]=str(work/'gpu.o')
    run(*command)


def make(profile=False):
    variant.mkdir(exist_ok=True)
    commands=subprocess.check_output(['ninja','-t','commands','sdl3/'+framework],cwd=build,text=True).splitlines()
    [compile]=[shlex.split(s) for s in commands if ' -c ' in s and s.endswith('/SDL_render_gpu.c')]
    [link]=[shlex.split(s.split(' && ')[1]) for s in commands if ' -dynamiclib ' in s]
    source=Path(compile[-1])
    result=variant/('timed-'+framework if profile else framework)
    with tempfile.TemporaryDirectory(dir=variant) as tmp:
        work=Path(tmp)
        updated=work/source.name
        updated.write_text(edit(source))
        compile[-1]=str(updated)
        compile[1:1]=['-I'+str(source.parent),'-ffile-prefix-map='+str(work)+'=src/render/gpu']
        obj=compile[compile.index('-o')+1]
        for arg in ('-MT','-MF','-o'):
            compile[compile.index(arg)+1]=str(work/('vibe.d' if arg=='-MF' else 'vibe.o'))
        link[link.index(obj)]=str(work/'vibe.o')
        if profile:
            profile_metal(commands,link,work)
        dylib=work/framework
        link[link.index('-o')+1]=str(dylib)
        for command in (compile,link,['strip','-S','-x',dylib],['codesign','--force','--sign','-','--timestamp=none',dylib]):
            run(*command)
        dylib.replace(result)
    print('Framework',sha256(result.read_bytes()).hexdigest())
    return result


def trial(source):
    target = variant/name
    if not target.exists():
        run('cp','-cR',here/'private'/name, target)
    if target.is_symlink() or not target.is_dir():
        raise RuntimeError('Expected local trial bundle')
    dst = target/'Contents/Frameworks'/framework
    shutil.copy2(source, dst.with_suffix('.candidate'))
    os.replace(dst.with_suffix('.candidate'),dst)
    run('codesign','--force','--sign','-','--timestamp=none',target)
    run('codesign','--verify','--strict','--deep',target)
    print('Trial ready',target)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    options=parser.add_mutually_exclusive_group()
    options.add_argument('--trial',action='store_true')
    options.add_argument('--gpu-timing',action='store_true',help='Test framework only. Does not replace release code.')
    args=parser.parse_args()
    lib=make(args.gpu_timing)
    if args.trial:
        trial(lib)
