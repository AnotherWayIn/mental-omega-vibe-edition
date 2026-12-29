// SPDX-License-Identifier: GPL-3.0-or-later
// Verify the CPU coverage cache against the packaged, premultiplied sheet.
// Pure data test using SDL_LoadPNG. No window, GPU device or game profile.
#include "mo_art_bank.hpp"
#include "mo_silhouettes.hpp"
#include <array>
#include <cassert>
#include <cstdio>
#include <vector>

struct Entry { const char *name; int cell; };
constexpr Entry list[]={
#define MO_STRUCTURE(name,cell,side,w,h) {#name,cell},
#include "mo_structure_list.inc"
#undef MO_STRUCTURE
};

int main(int argc,char **argv) {
    assert(argc==2);
    auto *image=mo_atlas::readArtwork(argv[1]);
    assert(image && image->w==3840 && image->h==3840);
    auto get=[&](int x,int y) {
        assert(x>=0 && x<image->w && y>=0 && y<image->h);
        return static_cast<const Uint8 *>(image->pixels)+size_t(y)*image->pitch+4*x;
    };
    mo_art::Silhouettes cache;
    cache.load(image->pixels,image->w,image->h,image->pitch);
    assert(!cache.mask(15,12,12) && !cache.mask(144,12,12));
    assert(!cache.mask(16,0,1) && !cache.mask(16,1,1025));
    std::array<bool,128> seen{};
    size_t pixels=0,hits=0,misses=0,runs=0;
    for (const auto &entry:list) {
        int id=entry.cell, index=id-16;
        assert(index>=0 && index<int(seen.size()) && !seen[index]);
        seen[index]=true;
        int col=index<32?4+(index%8):(index-32)%12;
        int row=index<32?index/8:4+(index-32)/12;
        const auto *meta=get(id,1279);
        const int rx=meta[0],ry=meta[1],x0=320*col+160-rx,y0=320*row+160-ry;
        assert(rx>0 && rx<=160 && ry>0 && ry<=160);
        // Forward-map the alpha support, independently of the cache's
        // inverse mapping. Include nonintegral scale ratios and odd tails.
        for (auto [w,h]:{std::pair{rx,ry},std::pair{73,89},std::pair{212,148},std::pair{130,125}}) {
            std::vector<unsigned char> expected(w*h);
            for (int j=0;j<ry*2;++j) for (int i=0;i<rx*2;++i) {
                if (get(x0+i,y0+j)[3]<2) continue;
                for (int y=(j/2)*h/ry;y*ry<(j/2+1)*h;++y)
                    for (int x=(i/2)*w/rx;x*rx<(i/2+1)*w;++x)
                        expected[y*w+x]=1;
            }
            auto *mask=cache.mask(id,w,h);
            assert(mask && cache.mask(id,w,h)==mask);
            int count=0;
            for (int y=0;y<h;++y) for (int x=0;x<w;++x) {
                int i=w*y+x;
                assert(mask[i]==(expected[i]?0xffff:0));
                assert(cache.clearAt(id,w,h,x,y)==!expected[i]);
                count+=expected[i];
            }
            assert(count>0);
            assert(!cache.clearAt(id,w,h,w,0) && !cache.clearAt(id,w,h,-1,0));
            // A lookup on a differently clipped neighbour must not
            // invalidate the active row pointer.
            (void)cache.clearAt(id,w+1,h+1,w/2,h/2);
            assert(mask==cache.mask(id,w,h));
            pixels+=w*h;
            hits+=count;
            misses+=w*h-count;
            ++runs;
        }
    }
    assert(std::all_of(seen.begin(),seen.end(),[](bool f){return f;}));
    SDL_DestroySurface(image);
    cache.clear();
    assert(!cache.mask(16,130,125) && !cache.clearAt(16,130,125,1,1));
    std::printf("PASS %zu structures, %zu masks, %zu pixels (%zu painted, %zu clear), bounds, alternate sizes and reset\n",
                seen.size(),runs,pixels,hits,misses);
}
