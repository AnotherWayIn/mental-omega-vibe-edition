// SPDX-License-Identifier: GPL-3.0-or-later
// Run with -Iplatform/sdl -std=c++17 containing mo_world.hpp.
#include <array>
#include <cassert>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <vector>
struct SDL_Texture {};
static bool SDL_LockTexture(SDL_Texture*,void*,void**,int*) {std::abort();}
static void SDL_UnlockTexture(SDL_Texture*) {std::abort();}
#include "mo_world.hpp"

using namespace mo_world;
static size_t total=0;
static void check(int w,int h,int mapW,int mapH,int pad,bool timing) {
    int stride=w+pad,out=w+pad*3;
    std::vector<uint16_t> colors(1+size_t(stride)*h);
    std::vector<uint32_t> marks(size_t(mapW)*mapH);
    std::vector<uint32_t> dest(2+size_t(out)*h,0xabcdef12u), expected=dest;
    uint32_t seed=91;
    for(int y=0;y<h;++y) for(int x=0;x<w;++x) {
        seed=seed*1664525u+1013904223u;
        uint16_t pixel=uint16_t(seed>>11);
        colors[1+y*stride+x]=pixel;
        unsigned tag=255;
        if (x<mapW && y<mapH) {
            unsigned material=(seed>>22)&255u;
            uint16_t stamp=uint16_t(pixel^((seed>>1)&1));
            if (stamp==pixel && material) tag=material;
            marks[y*mapW+x]=material*65536u+stamp;
        }
        uint32_t red=pixel>>11,green=(pixel>>5)&63u,blue=pixel&31u;
        expected[1+y*out+x]=(red*8+red/4)+((green*4+green/16)<<8)+
                             ((blue*8+blue/4)<<16)+(tag<<24);
    }
    Scene::Conversion job{reinterpret_cast<unsigned char*>(dest.data()+1),
                         reinterpret_cast<const unsigned char*>(colors.data()+1),
                         marks.data(),out*4,stride*2,w,h,mapW,mapH};
    for (bool parallel:{false,true}) {
        std::fill(dest.begin(),dest.end(),0xabcdef12u);
        job.run(parallel);
        assert(dest==expected);
        total+=size_t(w)*h;
    }
    if (!timing || w!=1398) return;
    for (int loop=0;loop<2;++loop) {
        for(int index=0;index<2;++index) {
            bool threaded=bool(index^loop);
            std::vector<double> samples;
            for (int rep=0;rep<51;++rep) {
                auto start=std::chrono::steady_clock::now();
                job.run(threaded);
                auto end=std::chrono::steady_clock::now();
                samples.push_back(std::chrono::duration<double,std::milli>(end-start).count());
                assert(dest[1+rep*13]==expected[1+rep*13]);
            }
            std::sort(samples.begin(),samples.end());
            printf("%s median %.3f p95 %.3f ms\n",threaded?"parallel":"serial",samples[25],samples[48]);
            assert(dest==expected);
        }
    }
}
int main(int argc,char**) {
    for (auto [w,h,x,y,p]:std::array<std::array<int,5>,10>{{
        {1,1,1,1,0},{1023,639,0,0,3},{800,600,632,510,0},{640,480,639,479,1},
        {641,481,641,481,7},{1398,900,1230,870,0},{1399,897,1229,863,3},
        {1920,1080,1919,256,4},{2049,703,1023,255,6},{997,767,16,762,5}
    }}) check(w,h,x,y,p,argc>1);
    printf("PASS %zu pixels in both paths including padded, clipped and odd sizes\n",total);
}
