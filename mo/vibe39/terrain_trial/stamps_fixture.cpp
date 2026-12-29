// SPDX-License-Identifier: GPL-3.0-or-later
// Compiled after the unmodified renderer and trial methods by check_stamps.py.
#include <array>
#include <cassert>
#include <ctime>
#include <memory>
#if !defined(__aarch64__)
#error The stamp trial requires ARM64
#endif

using namespace mo_world;
using Method=void (Scene::*)();
static const Method methods[]={&Scene::after, &Scene::direct, &Scene::special, &Scene::compact};
constexpr int count=sizeof(methods)/sizeof(methods[0]);
static uint32_t seed=98;
static unsigned pick(unsigned bound) {
    seed=seed*1664525u+1013904223u;
    return (seed>>7)%bound;
}
constexpr int width=521,height=34,pitch=529;
static std::vector<uint16_t> pixels(pitch*height);

static void initialize(Scene &s,bool cache,bool art) {
    s.enabled=true;
    s.art.active=art;
    s.begin(&s,pixels.data(),pitch*2,2,width,height,width,height,0,0,cache,true);
    auto fill=[](auto &v){
        for(auto &x:v) x=(pick(256)<<16)|pick(65536);
    };
    fill(s.tiles);fill(s.composite);fill(s.art.frame);fill(s.art.tiles);
}
static void prepare(Scene &s,int w,int h,int x,int y,int material,int cell,bool shadow) {
    s.kind=material;
    s.art.pose={};
    if(cell>=0) {
        s.art.pose.cell=cell;
        s.art.pose.material=material;
    }
    const bool drawn=s.before(&s,0,0,width,height,x,y,w,h,shadow);
    assert(drawn);
}

static void same(const Scene &a,const Scene &b) {
    assert(a.saved==b.saved && a.tiles==b.tiles && a.composite==b.composite);
    assert(a.art.tiles==b.art.tiles && a.art.frame==b.art.frame);
    assert(a.art.current==b.art.current);
    assert(!memcmp(a.art.sample,b.art.sample,sizeof(a.art.sample)));
    assert(a.sparkCount==b.sparkCount);
    assert(!memcmp(a.sparks,b.sparks,a.sparkCount*sizeof(Spark)));
    assert(a.weather.bodyCount==b.weather.bodyCount);
    assert(!memcmp(a.weather.bodies,b.weather.bodies,a.weather.bodyCount*sizeof(Atmosphere::Body)));
    assert(a.weather.exhaustCount==b.weather.exhaustCount && a.fittings.size()==b.fittings.size());
}

static void check() {
    Scene base,reference,trial;
    constexpr int cases=2880;
    int painted=0,plain=0,unpainted=0,blasts=0;
    for(int n=0;n<cases;++n) {
        const bool exhaustive=n<3*256;
        const bool cache=exhaustive ? false : pick(5)==1;
        const bool live=exhaustive ? n<512 : pick(6)!=0;
        if(n%32==0 || base.cache!=cache || base.art.active!=live) {
            base=Scene{};
            initialize(base,cache,live);
        }
        const int materials[]={Vehicle,Infantry,UnitShape,Aircraft,Building,Machinery,Animation,Tree,Blast};
        const int material=exhaustive ? Vehicle : materials[pick(9)];
        const int cell=exhaustive ? (n<256?255:-1) : (n%5==0 ? int(pick(65)) : n%5==1 ? -1:255);
        const int w=exhaustive ? 8 : (n<1280 ? (n%512)+1 : pick(99)+1);
        const int h=exhaustive ? 1 : 1+pick(height);
        const int x=exhaustive ? 17 : n%4==1 ? width-1-int(pick(w)) : n%4==2 ? -int(pick(w)):int(pick(width));
        const int y=exhaustive ? 1 : n%3==1 ? -int(pick(h)):int(pick(height));
        for(auto &p:pixels) p=pick(65536);
        if(base.art.nextActor>=mo_art::Sprites::limit-2) base.art.nextActor=mo_art::Sprites::split;
        if(base.art.nextBase>=mo_art::Sprites::split-2) base.art.nextBase=1;
        prepare(base,w,h,x,y,material,cell,!exhaustive && n%9==0);
        if(base.material==Blast) ++blasts;
        else if(!base.art.current) ++plain;
        else if(cell==255) ++painted;
        else ++unpainted;
        for(int j=base.y0;j<base.y1;++j) for(int i=base.x0;i<base.x1;++i) {
            auto &p=pixels[j*pitch+i];
            const bool write=exhaustive ? (n>>(i-base.x0))&1 :
                n%6==0 ? true : n%6==1 ? false : pick(8)<(n%6);
            if(write) p^=uint16_t(1+pick(65535));
            if(!exhaustive && (i%13==8)) {
                auto &mask=cache?base.tiles:base.composite;
                mask[j*width+i]=(uint32_t(240+pick(9))<<16)|p;
            }
        }
        reference=base;
        reference.after();
        for(int variant=1;variant<count;++variant) {
            trial=base;
            (trial.*methods[variant])();
            same(reference,trial);
        }
    }
    printf("PASS %d cases per trial including all visibility masks with and without art, %d painted, %d plain, %d unpainted, %d blasts\n",cases,painted,plain,unpainted,blasts);
}

static void timing() {
    // Alternate order each round. Use the exact same deterministic masks,
    // clipped spans, source IDs, and RGB565. Skip setup and warmup time.
    Scene s;
    initialize(s,false,true);
    constexpr int runs=7,iterations=400;
    double sum[count]{};
    puts("scenario  ns original   direct  special   compact   relative to original");
    for(const char *pattern:{"full","empty","bodies","mixed","sparse","shadow","narrow"}) {
        std::fill(pixels.begin(),pixels.end(),32767);
        const int w=pattern[0]=='n'?21:67,h=33;
        prepare(s,w,h,8,0,Vehicle,255,!strcmp(pattern,"shadow"));
        for(int y=0;y<h;++y) for(int x=0;x<w;++x) {
            bool changed=!strcmp(pattern,"full") ? true : !strcmp(pattern,"empty") ? false :
                !strcmp(pattern,"mixed") ? pick(2) : !strcmp(pattern,"sparse") ? !pick(16) :
                ((x-w/2)*(x-w/2)*4+(y-h/2)*(y-h/2)*12<w*w*2/3 && pick(20)!=0);
            if(changed) pixels[y*pitch+8+x]^=1+pick(65535);
        }
        std::array<double,runs> ns[count]{};
        for(int round=-1;round<runs;++round) for(int k=0;k<count;++k) {
            const int j=(round+1+k)%count;
            const auto method=methods[j];
            const auto start=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID);
            for(int i=0;i<iterations;++i) {
                s.weather.bodyCount=0;
                (s.*method)();
            }
            const auto elapsed=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID)-start;
            if(round>=0) ns[j][round]=double(elapsed)/iterations;
        }
        printf("%-9s ns",pattern);
        for(int j=0;j<count;++j) {
            std::sort(ns[j].begin(),ns[j].end());
            sum[j]+=ns[j][runs/2];
            printf(" %7.1f",ns[j][runs/2]);
        }
        printf("  relative");
        for(int j=1;j<count;++j) printf(" %.3f",ns[j][runs/2]/ns[0][runs/2]);
        puts("");
    }
    printf("sum of scenario medians relative");
    for(int j=1;j<count;++j) printf(" %.3f",sum[j]/sum[0]);
    puts("");
}
int main(int argc,char **argv) {
    if(argc>1 && !strcmp(argv[1],"time")) timing();
    else check();
}
