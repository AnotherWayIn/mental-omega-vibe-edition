# SPDX-License-Identifier: GPL-3.0-or-later
"""Differential checks for both optional trials, without launching the game.

Each check compiles the exact before/after loops from the local generated
translation units against small in-memory fixtures. The region observer
records every draw, including repeated draws and flag transitions. The row
observer compares all pixels, tags, depths, cursors and surrounding guards.
"""
from pathlib import Path
import subprocess
import tempfile

import candidate
import tiles

HERE=Path(__file__).resolve().parent
SRC=HERE.parents[2]/'build/mac/gen-yr'


def region_fixture():
    rect=(SRC/'hdr/rect.h').read_text()
    rect=rect[rect.index('template<class T>'):]
    source=(SRC/'units/tactical.cpp').read_text()
    header=r'''
template<class T> struct TPoint2D {
    T X=0,Y=0;
    TPoint2D()=default;
    TPoint2D(T x,T y):X(x),Y(y) {}
    TPoint2D operator+(TPoint2D p) const {return {X+p.X,Y+p.Y};}
};
using Point2D=TPoint2D<int>;
''' + rect + r'''
using Coord=Point2D;
Coord Coord_Whole(Coord p) {return p;}
enum {RTTI_TERRAIN=1,RTTI_BUILDING=2,LAYER_GROUND=0, ISO_TILE_PIXEL_W=60,ISO_TILE_PIXEL_H=30};
namespace Unsorted {bool ArmageddonMode;}
template<class T> struct List : std::vector<T> {int Count() const {return this->size();}};
struct AreaState {Rect Area;};
struct Cell {Coord p; Coord Fetch_CellID() const {return p;}};
using Record=std::array<int,8>;
std::vector<Record> logbook;
int lookups;
struct ObjectClass {
    int id,RTTI;
    bool inactive,animated,IsFogged,IsToDisplay;
    Rect bounds;
    Rect Get_Render_Rect() {++lookups;return bounds;}
    bool Is_Animating() const {return animated;}
    bool Is_Inactive() const {return inactive;}
    void Render(Rect &clip,bool force,bool other) {
        logbook.push_back({id,clip.X,clip.Y,clip.Width,clip.Height,force,other,IsToDisplay});
        clip.Width=0;
    }
};
using TerrainClass=ObjectClass;
using BuildingClass=ObjectClass;
struct DisplayClass {static inline List<ObjectClass*> Layer[1];};
struct Tactical {
    Rect TacticalRect;
    List<AreaState> DirtyAreas;
    List<Cell*> CellRedraw;
    int CellRedrawCount;
    void Coord_To_Pixel(Coord p,Point2D &out) {out=p;}
    void Draw_Terrain(bool,Rect const&,Rect const&);
    void Draw_Buildings(bool,Rect const&,Rect const&);
    void Render_Terrain(Rect const&,Rect const&,bool);
    void Render_Buildings(Rect const&,Rect const&,bool);
    void trial_Terrain(Rect const&,Rect const&,bool);
    void trial_Buildings(Rect const&,Rect const&,bool);
};
'''
    def method(src,name):
        start=src.index('void Tactical::'+name+'(')
        return src[start:src.index('\n}',start)+2]+'\n'
    trial=candidate.transform(source)
    for kind in ('Terrain','Buildings'):
        header+=method(source,'Draw_'+kind)
        header+=method(source,'Render_'+kind)
        header+=method(trial,'Render_'+kind).replace('Tactical::Render_', 'Tactical::trial_')
    return header+r'''
void check_regions() {
    int totalDraws=0,orig=0,now=0;
    for (int r=0;r<128;++r) {
        const bool crowded=r%19==0;
        const bool spawn=r%19==1;
        const int width=1280, height=720;
        const auto point=[](){return Point2D(pick(1900)-200,pick(1200)-200);};
        const auto bounds=[&](){return Rect(point(),pick(240),pick(120));};
        Tactical t;
        t.TacticalRect=Rect(pick(32),pick(56),width,height);
        t.CellRedrawCount=spawn ? 158 : crowded ? 12 : pick(20);
        Cell cells[158];
        for(int c=0;c<t.CellRedrawCount;++c) {
            cells[c].p=spawn ? Point2D(pick(width-32)+32,pick(height)) : point();
            t.CellRedraw.push_back(cells+c);
        }
        for(int d=spawn ? 0 : pick(14);d>0;--d) t.DirtyAreas.push_back({bounds()});
        auto &layer=DisplayClass::Layer[0];
        layer.clear();
        Unsorted::ArmageddonMode=r%7==2;
        std::vector<ObjectClass> objects(spawn ? 2127 : crowded ? 1270 : pick(1400));
        int id=0;
        for(auto &o:objects) {
            o.id=id++;
            o.RTTI=crowded ? 1+id%2 : pick(4);
            o.animated=!crowded && pick(8)==1;
            o.inactive=!crowded && pick(5)==1;
            o.IsFogged=!crowded && pick(7)==1;
            o.bounds=crowded ? Rect(248,316,120,94) : bounds();
            layer.push_back(&o);
        }
        const Rect x=bounds(),y=bounds();
        auto play=[&](bool use) {
            for(auto &o:objects) o.IsToDisplay=o.id%3;
            logbook.clear();lookups=0;
            if(use) {
                t.trial_Terrain(x,y,r%2);
                t.trial_Buildings(x,y,r%2);
            } else {
                t.Render_Terrain(x,y,r%2);
                t.Render_Buildings(x,y,r%2);
            }
            std::vector<bool> flags;
            for (auto &o:objects) flags.push_back(o.IsToDisplay);
            return std::make_pair(logbook,flags);
        };
        auto before=play(false);
        totalDraws+=logbook.size();
        if (spawn) orig+=lookups;
        auto after=play(true);
        if (spawn) now+=lookups;
        assert(before==after);
    }
    assert(now<orig/20);
    printf("PASS 128 region sequences, %d exact draws and final display flags, 158-cell bound queries %d to %d\n",totalDraws,orig,now);
}
'''


def tile_fixture():
    source=(SRC/'units/isotype.cpp').read_text()
    code=source[source.index('struct IsoBlitState {'):source.index('enum { ISO_DRAW_WIDTH')]
    code+=r'''
static IsoBlitState IsoDrawData;
void check_tiles() {
    unsigned short colors[65536],remap[65536];
    for(int i=0;i<65536;++i){colors[i]=pick(65536); remap[i]=pick(256)<<8;}
    unsigned char src[64],dz[64];
    unsigned short alpha[64];
    struct Result {
        std::array<unsigned short,512> rgb;
        std::array<unsigned short,64> z;
        std::array<unsigned,1024> marks;
    } input;
    for(int r=0;r<24000;++r){
        const bool depth=r%2;
        unsigned char len=pick(61);
        const int mo_w=128,mo_h=8,mo_pitch=144;
        const int row=pick(3), start=pick(61-len),lock_x=pick(144)-13,lock_y=pick(10)-2;
        const bool tagged=r%11!=0;
        const unsigned mo_tag=(240+pick(16))<<16;
        const unsigned base=pick(2) ? 65530 : pick(40000);
        for (int i=0;i<64;++i) {
            src[i]=pick(256);dz[i]=pick(256);alpha[i]=pick(65536);
            input.z[i]=r%7==1 ? (unsigned short)(base+dz[i]) : pick(65536);
        }
        input.rgb.fill(0xcdef);input.marks.fill(0x12345678);
        auto play=[&](bool use) {
            Result o=input;
            unsigned *mo_marks=tagged ? o.marks.data() : nullptr;
            const auto *mo_origin=o.rgb.data();
            auto &d=IsoDrawData;
            d.SrcPixel=src;d.SrcDepth=dz;d.RowRunLength=&len;
            d.PixelTranslate=colors;d.LightRemap=remap;d.AlphaPtr=alpha;
            d.DepthPtr=o.z.data();d.BaseDepth=base;
            d.DestPtr=o.rgb.data()+row*mo_pitch+start;
            auto *out=d.DestPtr;
            if (depth) {
                if (use) { @DEPTH@ } else { @ORIGDEPTH@ }
            } else {
                if (use) { @PLAIN@ } else { @ORIGPLAIN@ }
            }
            assert(d.SrcPixel==src+len && d.AlphaPtr==alpha+len && d.DestPtr==out+len);
            assert(d.SrcDepth==dz+(depth ? len : 0) && d.DepthPtr==o.z.data()+(depth ? len : 0));
            return o;
        };
        auto before=play(false), after=play(true);
        assert(before.rgb==after.rgb && before.z==after.z && before.marks==after.marks);
    }
    puts("PASS 24000 exact tile rows, depth, material, color, cursors and guard regions");
}
'''
    for which,key in [('start','DEPTH'),('startcol','PLAIN')]:
        block=tiles.span(source,which)
        code=code.replace('@ORIG'+key+'@',block)
        code=code.replace('@'+key+'@',tiles.replace_span(block,key=='DEPTH'))
    return code


if __name__=='__main__':
    code=r'''
#include <array>
#include <vector>
#include <utility>
#include <cassert>
#include <cstdint>
#include <cstdio>
#ifndef __APPLE__
#define __APPLE__ 1
#endif
static uint32_t seed=0x39832;
int pick(unsigned bound) {seed=seed*1664525u+1013904223u;return (seed>>5)%bound;}
''' + region_fixture()+tile_fixture()+'int main(){check_regions();check_tiles();}'
    with tempfile.TemporaryDirectory(dir=HERE) as d:
        out=Path(d)/'check'
        subprocess.run(['c++','-std=c++17','-fms-extensions','-fno-strict-aliasing','-O3',
                        '-x','c++','-','-o',out],input=code,text=True,check=True)
        subprocess.run([out],check=True)
