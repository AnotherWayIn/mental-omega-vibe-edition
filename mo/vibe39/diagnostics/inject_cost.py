# SPDX-License-Identifier: GPL-3.0-or-later
"""Enable local CPU profiling in the generated private development build only."""
import shlex


def replace_once(text, key, new):
    if text.count(key)!=1:
        raise ValueError((key,text.count(key)))
    return text.replace(key,new)


def put(path, text):
    path.parent.mkdir(exist_ok=True,parents=True)
    if not path.exists() or path.read_text()!=text:
        path.write_text(text)


def instrument(generated, commands, project, obj):
    code = r'''
#include <time.h>
#include <pthread/qos.h>
void Vibe_TraceThread(const char *event) {
    static bool enabled=getenv("MO_THREAD_COST")!=nullptr;
    if (!enabled) return;
    const auto cpu=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID);
    fprintf(stderr,"mo-thread %d %s %llu %llu %u\n",ra2port_last_frame(),event,
        (unsigned long long)SDL_GetTicksNS(),(unsigned long long)cpu,(unsigned)qos_class_self());
}
'''
    game='gen-yr/units/mainloop.cpp'
    text=generated[game].read_text()
    text=replace_once(text,'MO_PingUpdate();','''extern void Vibe_TraceThread(const char *);
    Vibe_TraceThread("inputBegin");
    MO_PingUpdate();''')
    text=replace_once(text,'if (!batch || Frame%12==0 || Frame<12) Map.Render();',
                      '''Vibe_TraceThread("renderBegin");
            if (!batch || Frame%12==0 || Frame<12) Map.Render();''')
    text=replace_once(text,'moLanClock.beforeQueue();','Vibe_TraceThread("netQueue"); moLanClock.beforeQueue();')
    key='Logic.AI();'
    text=replace_once(text,key,'''{
        extern void Vibe_TraceThread(const char *);
        Vibe_TraceThread("logicBegin");
        Logic.AI();
        Vibe_TraceThread("logicEnd");
    }''')
    generated[game]=obj/'timing/mainloop.cpp'
    put(generated[game],text)
    scene='gen-yr/units/gscreen.cpp'
    text=generated.get(scene,project/'mo/vibe39/generated/units/gscreen.cpp').read_text()
    for key,label in [('TacticalMap->Render(CompositeSurface, redraw, DRAW_PASS_PAN);','pan'),
                      ('TacticalMap->Render(CompositeSurface, redraw, DRAW_PASS_BACKGROUND);','bg'),
                      ('Draw_It(complete);','gadgets'),
                      ('TacticalMap->Render(CompositeSurface, redraw, DRAW_PASS_FOREGROUND);','fg')]:
        text=replace_once(text,key,'{extern void Vibe_TraceThread(const char *); Vibe_TraceThread("'+label+'"); '+key+'}')
    generated[scene]=obj/'timing/gscreen.cpp'
    put(generated[scene],text)
    name='platform/sdl/host.cpp'
    text=(project/name).read_text()
    # The timing version keeps its own copy so the main source and an
    # already running signed app stay untouched.
    anchor='void mo_network_activity(bool playing);'
    text=replace_once(text,anchor,'extern "C" int ra2port_last_frame();\n'+code+anchor)
    markers=[
        ('    if (on) fprintf(stderr,"mo-step ', '    Vibe_TraceThread(event);\n'),
        ('    const Uint64 t0=measure ? SDL_GetTicksNS():0;', '    Vibe_TraceThread("uploadBegin");\n'),
        ('            metal.uploadArt();','            Vibe_TraceThread("atlasBegin");\n'),
        ('    hd_update(pixels, width, height, pitch);','    Vibe_TraceThread("uploadEnd");\n'),
        ('        if (with_hd) draw_console(density,field[2],field[3]);','        Vibe_TraceThread("console");\n'),
        ('        draw_labels(density);','        Vibe_TraceThread("labels");\n'),
        ('        draw_overlay(density);','        Vibe_TraceThread("overlay");\n'),
        ('            pendingView={true,false,measure,currentFrame,-1,t0,t1,t2,{},false,w,h};',
         '            Vibe_TraceThread("encoded");\n'),
        ('        if (!pacedWindowPresent(true)) fprintf(stderr,"mo-motion: primary',
         '        Vibe_TraceThread("swapBegin");\n'),
    ]
    for key,before in markers:
        text=replace_once(text,key,before+key)
    key='} pendingView;'
    text=replace_once(text,'    }\n'+key,'        Vibe_TraceThread("swapEnd");\n    }\n'+key)
    path=obj/'timing'/name
    from .frozen import instrument as frozen
    text=frozen(text,project,path.parent)
    put(path,text)
    [i]=[i for i,command in enumerate(commands) if command.endswith('/'+name) and ' -c ' in command]
    words=shlex.split(commands[i])
    words[-1]=str(path)
    words.insert(1,'-I'+str((project/name).parent))
    # The inherited compiler identifies this job by its unquoted suffix.
    commands[i]=shlex.join(words[:-1])+' '+shlex.quote(str(path.parents[2]))+'/'+name
