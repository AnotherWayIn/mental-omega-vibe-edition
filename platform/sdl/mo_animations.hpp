// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "mo_frames.hpp"
#include "mo_animation_format.hpp"
namespace mo_animation {
struct Selection {
    const Clip *clip=nullptr;
    unsigned frame=0,flags=0;
};
struct Bank {
    const uint8_t *file=nullptr;
    size_t bytes=0;
    const Stage *stages=nullptr;
    const Clip *clips=nullptr;
    std::unordered_map<std::string,std::vector<const Clip*>> byID;
    std::unordered_map<std::string,const Clip*> byFile;
    std::unordered_map<unsigned,mo_frames::Slot*> snapshots;
    std::vector<mo_frames::Entry> image;
    std::vector<mo_frames::Slot> slot;
    std::vector<uint8_t> seen;
    Selection current;
    unsigned drawn=0, buildings=0, distinct=0, failures=0, absent=0;
    bool trace=false;
    void release() {
        if (file) munmap((void*)file,bytes);
        *this=Bank{};
    }
    bool readFile(const std::string &path) {
        int fd=::open(path.c_str(),O_RDONLY);
        if (fd<0) return false;
        struct stat st{};
        if (!fstat(fd,&st) && st.st_size>=int64_t(sizeof(Header))) bytes=st.st_size;
        auto ptr=bytes ? mmap(nullptr,bytes,PROT_READ,MAP_PRIVATE,fd,0) : MAP_FAILED;
        close(fd);
        if (ptr==MAP_FAILED) return false;
        file=(const uint8_t*)ptr;
        const auto &h=*reinterpret_cast<const Header*>(file);
        if (memcmp(h.signature,magic,8) || !h.clips || h.clips>65536 || !h.stages || h.stages>500000) return false;
        size_t offset=directory(h.clips)+sizeof(Stage)*h.stages;
        if (offset>bytes) return false;
        clips=reinterpret_cast<const Clip*>(file+sizeof(Header));
        stages=reinterpret_cast<const Stage*>(file+directory(h.clips));
        image.resize(h.stages);
        slot.resize(h.stages);
        seen.resize(h.clips);
        uint32_t index=0;
        for(unsigned i=0;i<h.clips;++i) {
            const auto &c=clips[i];
            if (!*c.id || !*c.file || c.id[31] || c.file[31] || !(c.maps&63) ||
                !c.count || c.first!=index || c.count>h.stages-index) return false;
            byID[c.id].push_back(&c);
            auto &preferred=byFile[c.file];
            if(!preferred || !strcmp(c.id,c.file))preferred=&c;
            for(unsigned j=0;j<c.count;++j,++index) {
                auto &s=stages[index];
                if(!s.w || !s.h || s.w>4096 || s.h>2048 || s.scale<2 || s.scale>4 ||
                   s.w%s.scale || s.h%s.scale || (j && s.frame<=stages[index-1].frame) ||
                   s.offset!=offset || !s.bytes || s.bytes>bytes-offset) return false;
                offset+=s.bytes;
                auto &e=image[index];
                e.w=s.w;e.h=s.h;e.bytes=s.bytes;e.stage=s.frame;
                slot[index].file=&e;
                slot[index].bank=file+s.offset;
            }
        }
        trace=getenv("MO_ANIMATION_TRACE")!=nullptr;
        return index==h.stages && offset==bytes;
    }
    void open(const std::string &root) {
        if(!readFile(root+"/animations.mof")) {
            release();
            fprintf(stderr,"mo-animation: no animation pack, retaining base artwork\n");
            return;
        }
        fprintf(stderr,"mo-animation: %zu IDs, %zu clips, %zu stages\n",byID.size(),seen.size(),slot.size());
    }
    void begin() {
        current={};
        if(file && mo_frames::cache.debug && mo_frames::cache.clock%60==0)
            fprintf(stderr,"mo-animation: draws %u building %u variants %u absent %u failures %u\n",
                    drawn,buildings,distinct,absent,failures);
    }
    void select(const char *id,const char *name,int frame,unsigned flags,unsigned theater) {
        current={};
        if (!file || frame<0) return;
        const Clip *chosen=nullptr;
        if (!id) {
            // Projectiles, particles and notifications can draw directly by
            // image without a logical AnimType. Prefer its own material.
            auto it=byFile.find(mo_frames::key(name));
            if (it!=byFile.end()) chosen=it->second;
        } else {
            auto it=byID.find(mo_frames::key(id));
            if(it==byID.end()) return; // keep existing effect atlas intact
            if (it->second.size()==1) chosen=it->second.front();
            else {
                auto key=mo_frames::key(name);
                for(auto c:it->second) {
                    if(key==c->file){chosen=c;break;}
                    if(theater<6 && (c->maps&(1<<theater))) chosen=c;
                }
            }
        }
        current={chosen,unsigned(frame),flags};
    }
    template<class Scene> void refresh(Scene &s) {
        // A fog snapshot may outlive the atlas row used to paint it. Keep
        // the recorded frame, rebind its current row and never query live
        // units behind the fog. Drop reused or offscreen records on a pan.
        if(!s.art.live) {snapshots.clear();return;}
        for(auto it=snapshots.begin();it!=snapshots.end();) {
            auto i=it->first;
            auto *rec=s.art.record(i,s.width,s.height);
            int x=int16_t(rec[0])-s.worldX, y=int16_t(rec[0]>>16)-s.worldY;
            auto tag=(rec[2]>>8)&255u;
            if(i>=s.art.nextBase || (rec[2]&255u)!=255u || (tag!=144 && tag!=160) ||
                x>=s.width || y>=s.height || x+int(rec[1]&2047)<=0 || y+int((rec[1]>>16)&2047)<=0) {
                it=snapshots.erase(it);continue;
            }
            auto &part=*it->second;
            if(mo_frames::cache.fetch(part))
                rec[3]=mo_frames::Cache::pair(part.x,mo_frames::cache.shelves[part.row].y);
            else {rec[2]=0; ++failures;}
            ++it;
        }
    }
    mo_frames::Slot *resolve(int w,int h) {
        auto c=current.clip;
        auto a=stages+c->first, end=a+c->count;
        // Common contiguous sequences use direct indexing. Blank stages are
        // holes, never a request to hold or loop the previous visible frame.
        auto s=current.frame<c->count && a[current.frame].frame==current.frame ?
            a+current.frame : std::lower_bound(a,end,current.frame,[](const Stage &x,unsigned f){return x.frame<f;});
        if (s==end || s->frame!=current.frame || w*s->scale!=s->w || h*s->scale!=s->h) {
            if (++absent<=20 && trace)
                fprintf(stderr,"mo-animation: unmatched %s/%s frame %u rect %dx%d\n",c->id,c->file,current.frame,w,h);
            return nullptr;
        }
        auto &part=slot[s-stages];
        if(!mo_frames::cache.fetch(part)){++failures;return nullptr;}
        return &part;
    }
    void applied() {
        auto c=current.clip;
        ++drawn; buildings+=c->building;
        if (!seen[c-clips]) {
            seen[c-clips]=1; ++distinct;
            if(trace)fprintf(stderr,"mo-animation: painted %s/%s stage %u building %u\n",c->id,c->file,current.frame,c->building);
        }
    }
};
inline Bank bank;
}
