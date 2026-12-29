// SPDX-License-Identifier: GPL-3.0-or-later
// Read-only inspection of packed frames. Writes an RGB contact sheet for
// the requested frame indices, preserving the native size of every sprite.
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <algorithm>
#include <array>
#include <stdexcept>
#include <set>
#include <string>
#include <vector>
using namespace std;
struct Header {char name[24]; uint32_t index; uint16_t w,h;};
static_assert(sizeof(Header)==32);
struct Pixel {uint8_t r,g,b,a;};
int main(int argc,char **argv) {
    if(argc<2) return 2;
    FILE* f=fopen(argv[1],"rb"); if(!f) return 2;
    struct Frame {Header header; vector<Pixel> pix;};
    vector<Frame> selected;
    int checked=0, red=0, empty=0,wmax=0,hmax=0;
    const set<string> placeholders={"FAKEP","FAKER","SEEKERD","GTNKBARL","HTNKBARL","WORMQBARL"};
    Header entry;
    vector<Pixel> data;
    while(fread(&entry,1,32,f)==32) {
        int w=entry.w,h=entry.h;
        if(w<1||h<1||w>384||h>384) return 3;
        data.resize(w*h);
        if(fread(data.data(),4,data.size(),f)!=data.size()) return 4;
        unsigned edges=0,coverage=0;
        for(int i=0;i<w*h;++i) {
            auto p=data[i];
            if(!p.a) {
                if(p.r||p.g||p.b) return 5;
                continue;
            }
            ++coverage; red+=p.r>p.g+32 && p.r>p.b+32;
            if(i%w==0) edges|=1;
            if(i%w==w-1) edges|=2;
            if(i<w) edges|=4;
            if(i>=w*(h-1)) edges|=8;
        }
        if(placeholders.count(entry.name)) {
            if(coverage || w!=1 || h!=1) return 6;
            ++empty;
        } else if(edges!=15) return 6;
        ++checked;
        for(int j=3;j<argc;++j) if(string(entry.name)+":"+to_string(entry.index)==argv[j]) {
            selected.push_back({entry,data});
            wmax=max(wmax,w);hmax=max(hmax,h);
            printf("%s:%u  %d x %d\n",entry.name,entry.index,w,h);
        }
    }
    fclose(f);
    printf("%d records, %d tightly cropped sprites, %d red-dominant pixels, %d transparent placeholders\n",checked,checked-empty,red,empty);
    if(!selected.size()) return argc<=3?0:7;
    int columns=min(4,int(selected.size())),W=columns*(wmax+8),H=((int(selected.size())+columns-1)/columns)*(hmax+8);
    vector<array<uint8_t,4>> sheet(W*H,{55,47,42,255});
    for(int i=0;i<int(selected.size());++i) {
        auto &img=selected[i];int w=img.header.w,h=img.header.h;
        int ox=i%columns*(wmax+8)+(wmax-w)/2+4,oy=i/columns*(hmax+8)+(hmax-h)/2+4;
        for(int y=0;y<h;++y) for(int x=0;x<w;++x) {
            auto p=img.pix[y*w+x];auto &d=sheet[(H-1-y-oy)*W+x+ox];
            auto mix=[p](int c,int b){return static_cast<uint8_t>((c*p.a+b*(255-p.a)+127)/255);};
            d={mix(p.b,d[0]),mix(p.g,d[1]),mix(p.r,d[2]),255};
        }
    }
    FILE* file=fopen(argv[2],"wb");if(!file)return 8;
    const int head[]={54+4*W*H,0,54,40,W,H,1|(32<<16),0,4*W*H,0,0,0,0};
    fwrite("BM",1,2,file);fwrite(head,4,13,file);fwrite(sheet.data(),4,sheet.size(),file);fclose(file);
}
