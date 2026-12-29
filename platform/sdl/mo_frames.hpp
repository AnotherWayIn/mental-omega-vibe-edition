// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <compression.h>
#include "mo_edition.hpp"
#include "mo_trim.hpp"
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <string>
#include <unordered_map>
#include <vector>

namespace mo_frames {
constexpr unsigned voxel=0x80000000u;
struct Entry {
    char name[24];
    uint32_t stage;
    uint16_t w,h;
    uint32_t offset,bytes;
};
static_assert(sizeof(Entry)==40);
struct Slot {const Entry *file=nullptr; int x=0,row=-1; const uint8_t *bank=nullptr;};
struct Shelf {
    int y,h,x=0;
    uint64_t last=0;
    std::vector<Slot*> entries;
};
struct Part {
    Slot *slot=nullptr;
    int x=0,y=0,w=0,h=0;
};
struct Capture {
    const void *shape=nullptr;
    std::string name;
    unsigned team=0,stage=0;
    int count=0;
    bool assembled=false;
    int x=0,y=0;
    Part parts[4]{};
};
inline Capture draw;
inline std::unordered_map<const void*,std::string> models;
inline std::string key(const char *name) {
    if (!name) return {};
    const char *start=name;
    for (auto p=name;*p;++p) if (*p=='/' || *p=='\\') start=p+1;
    std::string id;
    for (;*start && *start!='.' && id.size()<24;++start)
        id+=char(*start>='a' && *start<='z' ? *start-'a'+'A' : *start);
    return id;
}

// One 192 MiB Metal texture. The top eight scanlines describe up to four
// painted parts per actor. No cache entry used by this picture can be evicted.
struct Cache {
    using Frames=std::vector<Slot>;
    std::unordered_map<std::string,Frames> images[2];
    SDL_Texture *texture=nullptr;
    const uint8_t *file=nullptr;
    size_t bytes=0;
    static constexpr int width=4096, height=12288, reserve=2048;
    std::vector<uint8_t> scratch;
    std::vector<Shelf> shelves;
    uint32_t descriptors[2048][4][4]{};
    int bottom=8,rows=0;
    uint64_t clock=1;
    unsigned hits=0,miss=0,loaded=0,evictions=0,shapes=0,vehicles=0;
    bool debug=false;
    void release() {
        if (texture) SDL_DestroyTexture(texture);
        if (file) munmap((void*)file,bytes);
        draw={};
        *this=Cache{};
    }
    bool openFile(SDL_Renderer *r,const std::string &path) {
        int fd=open(path.c_str(),O_RDONLY);
        if (fd<0) return false;
        struct stat st{};
        if (!fstat(fd,&st) && st.st_size>=16 && st.st_size<=UINT32_MAX) bytes=st.st_size;
        void *base=bytes ? mmap(nullptr,bytes,PROT_READ,MAP_PRIVATE,fd,0) : MAP_FAILED;
        close(fd);
        if (base==MAP_FAILED) return false;
        file=(const uint8_t*)base;
        unsigned count=0;
        memcpy(&count,file+8,4);
        const auto length=16+size_t(count)*sizeof(Entry);
        if (memcmp(file,MO_FRAMES_MAGIC,8) || !count || count>500000 || length>bytes) return false;
        auto *entries=(const Entry*)(file+16);
        size_t total=0;
        for (unsigned i=0;i<count;++i) {
            auto &e=entries[i];
            unsigned index=e.stage&~voxel;
            if (!*e.name || e.name[23] || !e.w || !e.h || e.w>2048 || e.h>2048 ||
                index>=65536 || !e.bytes || e.offset<length || size_t(e.offset)+e.bytes>bytes) return false;
            auto &v=images[e.stage>>31][e.name];
            if (index>=v.size()) {
                total+=index+1-v.size();
                if (total>2000000) return false;
                v.resize(index+1);
            }
            if (v[index].file) return false;
            v[index].file=&e;
        }
        debug=getenv("MO_FRAME_STATS")!=nullptr;
        texture=SDL_CreateTexture(r,SDL_PIXELFORMAT_RGBA32,SDL_TEXTUREACCESS_STATIC,width,height);
        if (!texture) return false;
        fprintf(stderr,"mo-frames: loaded %u frames, %zu sprite sheets, %zu models\n",count,images[0].size(),images[1].size());
        return true;
    }
    void begin() {
        draw={};
        rows=0;
        if (texture && debug && clock%60==0)
            fprintf(stderr,"mo-frames: pass %llu shp %u vxl %u hits %u loads %u misses %u evicted %u\n",
                (unsigned long long)clock,shapes,vehicles,hits,loaded,miss,evictions);
        ++clock;
    }
    void add(unsigned stage,int x,int y,int w,int h) {
        if (!texture || draw.count>=4 || w<=0 || h<=0 || draw.name.empty()) return;
        auto &table=images[stage>>31];
        auto it=table.find(draw.name);
        unsigned n=stage&~voxel;
        if (it!=table.end()) {
            auto &v=it->second;
            if (stage&voxel) n%=v.size();
            if (n<v.size() && v[n].file) {
                draw.parts[draw.count++]={&v[n],x,y,w,h};
                return;
            }
        }
        if (++miss<=20 && debug) fprintf(stderr,"mo-frames: missing %s %u\n",draw.name.c_str(),stage);
    }
    bool fetch(Slot &s) {
        if (s.row>=0) {shelves[s.row].last=clock; ++hits; return true;}
        const auto &e=*s.file;
        int unit=e.h>=192 ? 64 : 16;
        int h=(int(e.h)+unit-1)&~(unit-1);
        int row=-1,oldest=-1;
        for (int i=0;i<int(shelves.size());++i) {
            auto &b=shelves[i];
            // Keep tall rows free of small sprites. A single infantry
            // pose would otherwise pin a whole sky-high effects strip.
            if (b.h<h || (h<192 && b.h>=256) || (h<384 && b.h>=640)) continue;
            if (b.x+e.w<=width && (row<0 || (b.last==clock && shelves[row].last!=clock) ||
                ((b.last==clock)==(shelves[row].last==clock) && b.h<shelves[row].h))) row=i;
            if (b.last!=clock && (oldest<0 || b.last<shelves[oldest].last)) oldest=i;
        }
        if ((row<0 || shelves[row].h>h+16) && bottom+h<=height-reserve) {
            row=int(shelves.size());
            shelves.push_back(Shelf{bottom,h,0,0,{}});
            bottom+=h;
        }
        // Use the remainder before recycling a row. Hold back space for
        // sizes absent from the active shelves (e.g. a full-screen flash).
        if (row<0 && oldest<0 && bottom+h<=height) {
            row=int(shelves.size());
            shelves.push_back(Shelf{bottom,h,0,0,{}});
            bottom+=h;
        }
        if (row<0) {
            // A long infantry-only scene can fill the entire cache with
            // short rows. Make room for a larger ship without evicting live rows.
            if (oldest<0) {
                int span=0;
                for (int end=0;end<int(shelves.size());++end) {
                    auto &part=shelves[end];
                    span=part.last==clock ? 0 : span+part.h;
                    if (span<h) continue;
                    int start=end,room=part.h;
                    while (room<h) room+=shelves[--start].h;
                    for (int j=start+1;j<=end;++j)
                        for (auto *entry:shelves[j].entries) entry->row=-1;
                    shelves.erase(shelves.begin()+start+1,shelves.begin()+end+1);
                    for (int j=start+1;j<int(shelves.size());++j)
                        for (auto *entry:shelves[j].entries) entry->row=j;
                    oldest=start;
                    shelves[start].h=room;
                    break;
                }
            }
            if (oldest<0) {
                if(debug)fprintf(stderr,"mo-frames: pressure %u x %u (%zu rows)\n",e.w,e.h,shelves.size());
                return false;
            }
            row=oldest;
            auto &b=shelves[row];
            for (auto *slot:b.entries) slot->row=-1;
            b.entries.clear();
            b.x=0;
            if (b.h>h+32) {
                Shelf spare{b.y+h,b.h-h,0,0,{}};
                b.h=h;
                shelves.insert(shelves.begin()+row+1,spare);
                for (int j=row+2;j<int(shelves.size());++j)
                    for (auto *entry:shelves[j].entries) entry->row=j;
            }
            ++evictions;
        }
        auto &b=shelves[row];
        SDL_Rect rect={b.x,b.y,e.w,e.h};
        size_t n=4u*e.w*e.h;
        if (scratch.size()<n) scratch.resize(n);
        if (compression_decode_buffer(scratch.data(),n,(s.bank ? s.bank : file)+e.offset,e.bytes,nullptr,COMPRESSION_LZ4)!=n ||
            !SDL_UpdateTexture(texture,&rect,scratch.data(),4*e.w)) return false;
        s.row=row;
        s.x=b.x;
        b.x+=e.w;
        b.last=clock;
        b.entries.push_back(&s);
        ++loaded;
        return true;
    }
    static uint32_t pair(int a,int b) {return uint16_t(a)|(uint32_t(uint16_t(b))<<16);}
    unsigned prepare(unsigned actor) {
        if (actor>=2048) return 0;
        int count=0;
        for (int i=0;i<draw.count;++i) {
            auto &p=draw.parts[i];
            auto &s=*p.slot;
            const auto &e=*s.file;
            if (!fetch(s)) {++miss;return 0;}
            auto *d=descriptors[actor][count++];
            d[0]=pair(s.x,shelves[s.row].y);
            d[1]=pair(e.w,e.h);
            int x=draw.assembled ? p.x-draw.x : 0, y=draw.assembled ? p.y-draw.y : 0;
            int w=p.w,h=p.h;
            if (e.stage&voxel) mo_trim::fit(e.name,e.stage,x,y,w,h);
            d[2]=pair(x,y);
            d[3]=pair(w,h);
            if (e.stage&voxel) ++vehicles; else ++shapes;
        }
        rows=std::max(rows,int(actor/256)+1);
        return count;
    }
    bool upload() {
        SDL_Rect r{0,0,width,rows};
        return !rows || SDL_UpdateTexture(texture,&r,descriptors,width*4);
    }
};
inline Cache cache;
}

