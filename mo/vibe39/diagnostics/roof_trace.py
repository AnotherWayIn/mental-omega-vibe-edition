# SPDX-License-Identifier: GPL-3.0-or-later
"""Collect CPU renderer layers at the roof_case test ticks, private probe only.

Copy the two affected headers and host to a build directory. No trace code,
data files, or switches are present in either regular app.
"""
import shlex
from .inject_cost import put, replace_once


def instrument(commands, project, obj):
    name = 'platform/sdl/host.cpp'
    source = project / name
    path = obj / 'roof' / name
    marker = '                if (fx.current.clip->building) s.fitting(fx.current.clip->id);'
    put(path, replace_once(source.read_text(), marker, marker + r'''
                if (fx.current.clip->building && getenv("MO_ROOF_TRACE") &&
                    ((s.tick>=99 && s.tick<=108) || (s.tick>=179 && s.tick<=188) ||
                     (s.tick>=249 && s.tick<=258) || (s.tick>=329 && s.tick<=338)))
                    fprintf(stderr,"roof-clip %d %u %s %d %d %d %d\n",s.tick,
                            s.art.current>>16,fx.current.clip->id,s.x0,s.y0,s.x1,s.y1);'''))
    put(path.with_name('mo_metal.hpp'),source.with_name('mo_metal.hpp').read_text())
    key='        SDL_UnlockTexture(texture);'
    world=source.with_name('mo_world.hpp').read_text()
    marker='    void after() {'
    world=replace_once(world,marker,marker+r'''
        if (art.live && cache && (material==Building || material==Shadow) && getenv("MO_ROOF_TRACE") &&
            ((tick>=270 && tick<340 && x0<780 && x1>=620 && y0<550 && y1>=460) ||
             (tick>=114 && tick<190 && x0<=687 && x1>687 && y0<=418 && y1>418))) {
            unsigned counts[6]{},touched=0;
            for (int y=y0;y<y1;++y) for (int x=x0;x<x1;++x) {
                auto i=size_t(y)*width+x;
                auto prior=saved[size_t(y-y0)*(x1-x0)+x-x0];
                auto now=line(y)[x];
                if (prior==now) continue;
                auto id=(art.tiles[i]>>16)&4095;
                auto old=id && id<art.nextBase ? art.record(id,width,height)[2]&255 : 0;
                if (y==418 && x>=686 && x<=688)
                    fprintf(stderr,"roof-shadow %d kind %d mat %d pose %d/%d old %u tag %u rect %d %d %d %d x%d rgb %04x -> %04x\n",
                        tick,kind,material,art.pose.material,art.pose.cell,old,tiles[i]>>16,x0,y0,x1,y1,x,prior,now);
                counts[old==16?0:old==18?1:old==126?2:(tiles[i]>>16)>=240?3:!id?4:5]++;
                if ((x==655 && y==511) || (x==710 && y==505) || (x==715 && y==493)) ++touched;
            }
            fprintf(stderr,"roof-order %d kind %d mat %d pose %d id %u rect %d %d %d %d replaced %u %u %u %u %u %u hits %u\n",
                tick,kind,material,art.pose.cell,art.current>>16,x0,y0,x1,y1,
                counts[0],counts[1],counts[2],counts[3],counts[4],counts[5],touched);
        }
''')
    put(path.with_name('mo_world.hpp'),replace_once(world,key,r'''
        if (live && art.live && getenv("MO_ROOF_TRACE")) {
            static int next=0;
            constexpr int at[]={105,185,255,335};
            if (next<4 && tick>=at[next]) {
                char name[64];
                snprintf(name,sizeof(name),"roof-%d.bin",at[next++]);
                if (FILE *fp=fopen(name,"wb")) {
                    int info[]={tick,width,height,worldX,worldY,int(art.nextBase),int(art.nextActor)};
                    fwrite(info,sizeof(info),1,fp);
                    for (unsigned k=0;k<art.nextActor;++k)
                        fwrite(art.record(k,width,height),sizeof(uint32_t),4,fp);
                    size_t n=size_t(width)*height;
                    for (auto a:{tiles.data(),art.tiles.data(),composite.data(),art.frame.data()})
                        fwrite(a,sizeof(uint32_t),n,fp);
                    for (int y=0;y<height;++y)
                        fwrite(static_cast<unsigned char *>(buffer)+size_t(y)*bytes,sizeof(uint32_t),width,fp);
                    fclose(fp);
                }
            }
        }
''' +key))
    [i]=[i for i,command in enumerate(commands) if command.endswith('/'+name) and ' -c ' in command]
    words=shlex.split(commands[i])
    words.insert(1,'-I'+str(source.parent))
    commands[i]=shlex.join(words[:-1])+' '+shlex.quote(str(path.parents[2]))+'/'+name
