// SPDX-License-Identifier: GPL-3.0-or-later
// Offline painter for the supplied SHP poses. Each pose has a separate
// silhouette, palette-region boundaries, height field and RGBA drawing.
// No dependencies on an adjacent animation frame, a pose bank or a GPU.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <vector>
#include <string>
#include <thread>
#include <atomic>
#include <stdexcept>
using namespace std;
using byte_t=uint8_t;
struct Header {char name[24]; uint32_t stage; uint16_t w,h;};
static_assert(sizeof(Header)==32);
struct Frame { Header hdr; vector<byte_t> shape,rgba; };
struct Ink {
    float r,g,b;
    Ink operator+(Ink p) const { return {r+p.r,g+p.g,b+p.b}; }
    Ink operator-(Ink p) const { return {r-p.r,g-p.g,b-p.b}; }
    Ink operator*(float x) const {return {r*x,g*x,b*x};}
    float luma() const {return .25f*r+.65f*g+.1f*b;}
};
float smooth(float lo,float hi,float x) {
    float t=clamp((x-lo)/(hi-lo),0.f,1.f);
    return t*t*(3-2*t);
}
struct Well { Ink pigment; float value,mask,team; };
using Palette=array<Well,256>;
Palette load(const char *name) {
    ifstream file(name,ios::binary);
    Palette p{};
    for(int i=0;i<256;i++){
        byte_t b[3]; if(!file.read((char*)b,3)) throw runtime_error(name);
        Ink color=Ink{float(b[0]),float(b[1]),float(b[2])}*(1.f/255);
        const bool team=i>=16 && i<32;
        if(team) color={color.r,color.r*.065f,color.r*.028f};
        if(!i)color={};
        p[i]={color,team?color.r*.56f:color.luma(),float(i>0),float(team)};
    }
    return p;
}
struct Weight { float w,dx,dy; };
constexpr int S=4;
Weight weights[S][S][9];
void brush() {
    // Tensor product quadratic splines. Keep the analytic derivatives for
    // tangent, surface-normal and bevel strokes, even along a one-pixel gun.
    for(int y=0;y<S;y++)for(int x=0;x<S;x++) {
        float u=(x+.5f)/S,v=(y+.5f)/S;
        float wx[3]={.5f*(1-u)*(1-u),.5f+u-u*u,.5f*u*u};
        float wy[3]={.5f*(1-v)*(1-v),.5f+v-v*v,.5f*v*v};
        float dx[3]={u-1,1-2*u,u},dy[3]={v-1,1-2*v,v};
        for(int j=0;j<3;j++)for(int i=0;i<3;i++)
            weights[y][x][j*3+i]={wx[i]*wy[j],dx[i]*wy[j],wx[i]*dy[j]};
    }
}
void paint(Frame &f,const Palette &palette) {
    int w=f.hdr.w,h=f.hdr.h;
    f.hdr.w*=S; f.hdr.h*=S;
    f.rgba.resize(size_t(w)*h*S*S*4);
    // Supply a separate material treatment for machinery and exposed
    // armour. Living sea creatures retain the broader organic highlights.
    string id=f.hdr.name;
    bool machine=id=="MEGA"||id=="DRON"||id=="FDRON"||id=="ROADR"||id=="MAGNET"||
        id=="CYCL"||id=="CHITZ"||id=="CYBO"||id=="RAHN"||id=="GGI2"||id=="RIOT";
    const float shine=machine?.29f:.146f;
    const Ink rim={.71f,.88f,1.0f}, sun={1.f,.86f,.68f};
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        Well n[9]; unsigned occupancy=0;
        for(int j=-1;j<=1;j++)for(int i=-1;i<=1;i++){
            unsigned idx=(x+i>=0 && x+i<w && y+j>=0 && y+j<h)?f.shape[(y+j)*w+x+i]:0;
            n[4+j*3+i]=palette[idx];occupancy+=idx!=0;
        }
        if(!occupancy)continue;
        for(int j=0;j<S;j++)for(int i=0;i<S;i++) {
            float a=0,dx=0,dy=0,hx=0,hy=0,height=0,team=0;
            Ink color{};
            for(int k=0;k<9;k++){
                auto sample=n[k]; auto b=weights[j][i][k];
                a+=sample.mask*b.w; dx+=sample.mask*b.dx; dy+=sample.mask*b.dy;
                hx+=sample.value*b.dx; hy+=sample.value*b.dy;
                height+=sample.value*b.w;
                team+=sample.team*b.w; color=color+sample.pigment*b.w;
            }
            if(a<.185f)continue;
            // Blend neighbouring pigments along a contour, stopping short
            // of a contrasting badge, gun, visor or remap stripe.
            float inv=1/a;
            color=color*inv; team*=inv; height*=inv;
            hx=(hx-height*dx)*inv; hy=(hy-height*dy)*inv;
            float edge=sqrtf(dx*dx+dy*dy+.00001f);
            float dist=(a-.394f)/max(.26f,edge);
            float alpha=smooth(-.147f,.147f,dist);
            if(alpha<.002f)continue;
            float gradient=sqrtf(hx*hx+hy*hy+.0001f);
            float u=(i+.5f)/S-.5f,v=(j+.5f)/S-.5f;
            float shift=(u*hx+v*hy)/gradient;
            float contrast=n[4].mask*smooth(.022f,.16f,abs(n[4].value-height));
            float crease=1-smooth(.035f,.18f,abs(shift-.26f));
            float lip=1-smooth(.02f,.20f,abs(shift+.23f));
            float depth=clamp(n[4].value-height,-.15f,.15f)*n[4].mask;
            color=color+(n[4].pigment-color)*(.32f*contrast);
            float nx=-1.7f*hx-1.25f*dx,ny=-1.7f*hy-1.25f*dy;
            float nz=1.f/sqrtf(1+nx*nx+ny*ny);
            float diffuse=(-.48f*nx-.72f*ny+.51f)*nz;
            float spec=max(0.f,(-.28f*nx-.42f*ny+.86f)*nz);
            spec*=spec;spec*=spec;spec*=spec;spec*=spec;
            float back=smooth(.18f,.99f,(.37f*nx-.93f*ny)*nz);
            float metal=smooth(.045f,.32f,gradient);
            float inlay=smooth(.095f,.32f,dist);
            float border=1-smooth(.0f,.18f,abs(dist-.205f));
            float raised=max(0.f,depth*5.7f);
            float pin=raised*(1-smooth(.055f,.205f,sqrtf((u+.08f)*(u+.08f)+(v+.12f)*(v+.12f))));
            float lit=.88f+.36f*diffuse+.19f*inlay+.14f*depth;
            color=color*(lit*(.5f+.5f*inlay)-crease*metal*.126f);
            color=color+sun*(shine*spec+.105f*lip*metal+pin*.29f)
                       +rim*(.25f*back+.115f*border*max(0.f,diffuse)+.033f*inlay);
            // Reserve saturated red for runtime house colour. Reflected
            // light remains in green and blue for chrome speculars.
            if(team>.36f) {
                float intensity=max(.09f,color.r);
                float t=smooth(.36f,.68f,team);
                color=color*(1-t)+Ink{intensity,.044f*intensity+.1f*spec,.016f*intensity+.095f*spec}*t;
            }
            auto out=f.rgba.data()+4*((y*S+j)*w*S+x*S+i);
            out[0]=byte_t(255*clamp(color.r,0.f,1.f)+.5f);
            out[1]=byte_t(255*clamp(color.g,0.f,1.f)+.5f);
            out[2]=byte_t(255*clamp(color.b,0.f,1.f)+.5f);
            out[3]=byte_t(255*alpha+.5f);
        }
    }
}
int main(){
    ifstream input("sprites.src",ios::binary); ofstream output("painted.src",ios::binary);
    auto pal=load("unit.pal"), yunru=load("yunru.pal");
    brush(); size_t count=0, pixels=0;
    while(input.peek()!=EOF) {
        vector<Frame> batch;
        for(int n=0;n<1024 && input.peek()!=EOF;n++){
            Frame f;
            if(!input.read((char*)&f.hdr,32)||!f.hdr.w || !f.hdr.h || f.hdr.w>512 || f.hdr.h>512 || f.hdr.name[23])return 2;
            f.shape.resize(f.hdr.w*f.hdr.h);
            if(!input.read((char*)f.shape.data(),f.shape.size()))return 3;
            batch.push_back(std::move(f));
        }
        atomic<size_t> next{0};vector<thread> jobs;
        for(int n=0;n<5;n++)jobs.emplace_back([&]{
            for(;;){size_t k=next++;if(k>=batch.size())break;
                auto &f=batch[k];paint(f,!strncmp(f.hdr.name,"YUNRU",5)?yunru:pal);}
        });
        for(auto &t:jobs)t.join();
        for(auto &f:batch){
            if(!output.write((char*)&f.hdr,32).write((char*)f.rgba.data(),f.rgba.size()))return 4;
            count++;pixels+=f.rgba.size()/4;
        }
        printf("%zu separately drawn frames, %zu RGBA pixels\n",count,pixels);fflush(stdout);
    }
    return count?0:5;
}
