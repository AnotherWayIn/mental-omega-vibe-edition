// SPDX-License-Identifier: GPL-3.0-or-later
// App-independent Metal comparison. Use the existing synthetic art and
// include a second scene with a full-size field, sidebar and empty air.
// clang++ -std=c++17 -O2 -fobjc-arc -framework Metal -framework Foundation
//   mo/vibe39/diagnostics/shader_cost.mm -o mo/vibe39/diagnostics/shader-cost
// Run from NativeRetail with the reference followed by candidate headers.
#define main parity36_main
#include "../../vibe36/parity.mm"
#undef main

static constexpr int width=2304, height=1440;
struct Trial {
    Pipeline pipeline;
    std::vector<double> times;
    int changed=0, maxDiff=0, big=0;
    long long total=0;
};
static double run(id<MTLCommandQueue> q, const Scene &scene, const Uniform &u,
                  Pipeline pipeline, Texture dst) {
    @autoreleasepool {
        auto pass=[MTLRenderPassDescriptor renderPassDescriptor];
        pass.colorAttachments[0].texture=dst;
        pass.colorAttachments[0].loadAction=MTLLoadActionDontCare;
        pass.colorAttachments[0].storeAction=MTLStoreActionStore;
        auto cmd=[q commandBuffer];
        auto enc=[cmd renderCommandEncoderWithDescriptor:pass];
        [enc setRenderPipelineState:pipeline];
        [enc setFragmentBytes:&u length:sizeof u atIndex:0];
        for (int i=0;i<9;i++) [enc setFragmentTexture:scene.slots[i] atIndex:i];
        for (int i=0;i<2;i++) [enc setFragmentSamplerState:scene.linear atIndex:i];
        [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
        [enc endEncoding];
        [cmd commit];
        [cmd waitUntilCompleted];
        if (cmd.status!=MTLCommandBufferStatusCompleted) throw std::runtime_error("GPU draw failed");
        return (cmd.GPUEndTime-cmd.GPUStartTime)*1.e3;
    }
}
static Image read(Texture t) {
    Image image(width*height);
    [t getBytes:image.data() bytesPerRow:width*4 fromRegion:MTLRegionMake2D(0,0,width,height) mipmapLevel:0];
    return image;
}
static void compare(const Image &a,const Image &b,Trial &t) {
    for (size_t p=0;p<a.size();++p) if (a[p]!=b[p]) {
        int peak=0;
        for (int c=0;c<4;++c) {
            int d=std::abs(int(a[p][c])-b[p][c]);
            peak=std::max(peak,d);
            t.total+=d;
        }
        t.changed++;t.maxDiff=std::max(t.maxDiff,peak);t.big+=peak>1;
    }
}
static void fill(Scene &scene,id<MTLDevice> device, Uniform &u,bool busy) {
    constexpr int w=1440,h=900,bw=1230,bh=868;
    u.field={0,0,bw,bh};
    Image pixels=pattern(w,h),map(bw*(bh+32)),fog((bw/3)*((bh+2)/3));
    // Leave part of the ground unexplored. Scatter irregular moving
    // silhouettes in the centre and cast light through the adjoining tiles.
    for (int y=0;y<h;y++) for (int x=0;x<w;x++) {
        auto &c=pixels[y*w+x];
        uint8_t tag=x+y<300 ? 0 : (y>639 && x>505 ? 243 : 240+(x/90+y/64)%3);
        if (busy && tag && x<bw && y<bh) {
            int xx=(x+27*(y/49))%53-27,yy=y%49-24;
            bool near=x>220 && x<1045 && y>=174 && y<785;
            if (near && xx*xx+2*yy*yy < 183+((x^y)&127)) {
                const int tags[]={112,112,96,120,32,144,96,80,128,224,64,160};
                tag=tags[(x/66+7*(y/49))%12];
                if (!(x%9) && (y%5)<2) c={0,0,0,0};
            }
        }
        if (!tag) c={0,0,0,0};
        c[3]=tag;
    }
    if (busy) {
        for(int i=0;i<8;++i) {
            Four lamp={391.f+67*i,316.f+(i*81)%259,90.f,.76f};
            u.lights[i]=lamp;
            u.sources[i]={lamp.x,lamp.y,float(i+1),lamp.z};
            for(int y=0;y<16;y++) for(int x=0;x<32;x++)
                if (x*64<=lamp.x+lamp.z && (x+1)*64>lamp.x-lamp.z &&
                    y*64<=lamp.y+lamp.z && (y+1)*64>lamp.y-lamp.z)
                    u.tiles[y*32+x]|=1u<<i;
        }
        for(int y=85;y<151;++y) for(int x=128;x<245;++x)
            fog[y*(bw/3)+x]={uint8_t(x+y),uint8_t(x*7),uint8_t(y*7),uint8_t(x^y)};
    }
    u.world.z=busy?8:0;
    u.pressure={0,423,1,busy?1.f/64:0.f};
    scene.slots[0]=texture(device,w,h,&pixels);
    scene.slots[5]=texture(device,bw,bh+32,&map);
    scene.slots[8]=texture(device,bw/3,(bh+2)/3,&fog);
}
int main(int argc,const char **argv) {
    @autoreleasepool {
        try {
            int n=argc-1;
            if (n<2) throw std::runtime_error("Specify a reference and at least one candidate");
            auto device=MTLCreateSystemDefaultDevice();
            if (!device) throw std::runtime_error("No Metal device");
            auto q=[device newCommandQueue];
            auto dst=texture(device,width,height);
            std::vector<Trial> cases(n);
            for (int a=0;a<n;++a) cases[a].pipeline=compileShader(device,argv[a+1]);
            bool same=true;
            int repeats=getenv("VIBE_SAMPLES") ? std::max(3,atoi(getenv("VIBE_SAMPLES"))) : 15;
            for (int type : {0,1,2}) {
                Scene scene(device);
                Uniform u{};
                if (type==2) {u=lighting(8);u.pressure.w=1.f/64;}
                else fill(scene,device,u,type==1);
                Image ref;
                for (int r=-2;r<repeats;++r) for (int j=0;j<n;j++) {
                    const int k=(r%2==0)?j:n-1-j;
                    auto &a=cases[k];
                    double cost=run(q,scene,u,a.pipeline,dst);
                    if (r>=0) a.times.push_back(cost);
                    if (r==-2) {
                        a.changed=a.maxDiff=a.big=0;a.total=0;
                        if (k==0) ref=read(dst);
                        else compare(ref,read(dst),a);
                    }
                }
                double base=0;
                for(int k=0;k<n;k++) {
                    auto &a=cases[k];
                    std::sort(a.times.begin(),a.times.end());
                    double mid=a.times[a.times.size()/2];
                    if (!k) base=mid;
                    printf("scene %d  %6.3f ms median  %6.3f–%6.3f ms  %4.2fx  %d changed  max %d  >1 %d  sum %lld  %s\n",
                        type,mid,a.times.front(),a.times.back(),base/mid,a.changed,a.maxDiff,a.big,a.total,argv[k+1]);
                    same&=a.changed==0;
                    a.times.clear();
                }
                fflush(stdout);
            }
            return !same;
        } catch (std::exception &e) { fprintf(stderr,"%s\n",e.what());return 2; }
    }
}
