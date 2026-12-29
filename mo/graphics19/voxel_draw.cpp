// SPDX-License-Identifier: GPL-3.0-or-later
// Offline orthographic renderer for the user's local VXL and HVA data.
// Build and invoke through voxel_sources.py. Little-endian Apple Silicon.
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <exception>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
using namespace std;

namespace {
using Bytes = vector<uint8_t>;
constexpr int AA=3, limit=384;
constexpr float density=3.0f, pi=3.14159265359f;
struct Vec {
    float x,y,z;
    Vec operator+(Vec b) const { return {x+b.x,y+b.y,z+b.z}; }
    Vec operator-(Vec b) const { return {x-b.x,y-b.y,z-b.z}; }
    Vec operator*(float s) const { return {x*s,y*s,z*s}; }
    float dot(Vec b) const { return x*b.x+y*b.y+z*b.z; }
    Vec unit() const { return *this*(1.f/sqrtf(max(1e-12f,dot(*this)))); }
};
constexpr Vec axes[]={{1,0,0},{0,1,0},{0,0,1}};
struct Mat {
    Vec a,b,c,t;
    Vec rotate(Vec p) const {return a*p.x+b*p.y+c*p.z;}
    Vec apply(Vec p) const {return rotate(p)+t;}
    Mat operator*(const Mat& m) const {return {rotate(m.a),rotate(m.b),rotate(m.c),apply(m.t)};}
};
float sat(float x){return clamp(x,0.f,1.f);}
struct RGB {uint8_t r,g,b;};
RGB palette[256];
Vec normals[5][256];
static_assert(sizeof(RGB)==3 && sizeof(Vec)==12);

template<class T> T unpack(const Bytes& data,size_t pos) {
    if(pos>data.size() || data.size()-pos<sizeof(T)) throw runtime_error("Truncated model");
    T r; memcpy(&r,data.data()+pos,sizeof r); return r;
}
template<class T> void append(Bytes& out,const T& t) {
    size_t n=out.size(); out.resize(n+sizeof t); memcpy(out.data()+n,&t,sizeof t);
}
struct Named {
    array<char,24> key;
    Bytes v,h;
    string name() const {return string(key.data(),strnlen(key.data(),24));}
};
struct Face {
    Vec center, normal;
    RGB albedo;
    uint8_t trim;
    float occlusion;
    unsigned edges; // Open seams around this element in local u,v.
};
struct Layer {
    Vec steps[3];
    array<vector<Face>,6> faces;
    vector<Mat> poses;
    Vec lo,hi;
    struct Span { uint8_t x,y,z0,z1; };
    vector<Span> columns;
    array<int,3> dims;
};
struct Cell {uint8_t color=0, normal=0;};
struct Decoded {
    vector<Layer> layers;
    int frames;
    size_t spanCount=0;
    explicit Decoded(const Named &src) {
        const auto &v=src.v, &h=src.h;
        auto word=[&](size_t i){return unpack<uint32_t>(v,i);};
        const unsigned n=word(20), infos=word(24), data=word(28);
        const size_t heads=32+770*word(16), body=heads+28*n, tail=body+data;
        frames=unpack<uint32_t>(h,16);
        const int stride=unpack<uint32_t>(h,20);
        if(!n||n>256||!frames||frames>4096||stride<int(n)||tail+92*infos>v.size())
            throw runtime_error("Invalid VXL/HVA header");
        layers.resize(n);
        float translationScale=0.f;
        for(unsigned i=0;i<n;++i) {
            Layer& layer=layers[i];
            const unsigned info=word(heads+i*28+16);
            if(info>=infos) throw runtime_error("Invalid layer index");
            const size_t p=tail+info*92;
            if(!i) translationScale=unpack<float>(v,p+12);
            layer.lo=unpack<Vec>(v,p+64); layer.hi=unpack<Vec>(v,p+76);
            const int nx=v[p+88],ny=v[p+89],nz=v[p+90], table=v[p+91];
            layer.dims={nx,ny,nz};
            if(!nx||!ny||!nz||table>4) throw runtime_error("Invalid layer dimensions");
            const auto size=layer.hi-layer.lo;
            layer.steps[0]={size.x/nx,0,0}; layer.steps[1]={0,size.y/ny,0}; layer.steps[2]={0,0,size.z/nz};
            for(int f=0;f<frames;++f) {
                auto m=unpack<array<float,12>>(h,24+16*stride+48*(size_t(f)*stride+i));
                for(float x:m) if(!isfinite(x)) throw runtime_error("Invalid HVA transform");
                layer.poses.push_back({{m[0],m[4],m[8]},{m[1],m[5],m[9]},{m[2],m[6],m[10]},
                                       Vec{m[3],m[7],m[11]}*translationScale});
            }
            // Pad the grid on all six sides so adjacent, edge and corner
            // occupancy have the same semantics at every layer boundary.
            int sy=nx+2, sz=sy*(ny+2), step[]={1,sy,sz};
            vector<Cell> grid(size_t(sz)*(nz+2));
            const size_t columns=body+word(p), spans=body+word(p+8);
            for(int y=0;y<ny;++y) for(int x=0;x<nx;++x) {
                uint32_t off=word(columns+4*(y*nx+x));
                if(off==UINT32_MAX) continue;
                ++spanCount;
                size_t cursor=spans+off;
                int first=nz,last=-1;
                for(int z=0;z<nz;) {
                    if(cursor+3>tail) throw runtime_error("Bad span header");
                    int skip=v[cursor++], count=v[cursor++]; z+=skip;
                    if(!(skip+count)||count+z>nz||cursor+count*2>=tail) throw runtime_error("Bad span size");
                    for(int j=0;j<count;++j,++z,cursor+=2) {
                        grid[(z+1)*sz+(y+1)*sy+x+1]={v[cursor],v[cursor+1]};
                        if(v[cursor]) {first=min(first,z);last=z;}
                    }
                    ++cursor;
                }
                if(first<=last) layer.columns.push_back({uint8_t(x),uint8_t(y),uint8_t(first),uint8_t(last)});
            }
            // Extract only exterior quads. Combine the artist-authored VXL
            // normals with the local volume gradient to bevel plate edges.
            for(int z=0;z<nz;++z) for(int y=0;y<ny;++y) for(int x=0;x<nx;++x) {
                auto cell=grid.data()+((z+1)*sz+(y+1)*sy+x+1);
                int c=cell->color;
                if(!c) continue;
                if(cell[1].color && cell[-1].color && cell[sy].color && cell[-sy].color &&
                   cell[sz].color && cell[-sz].color) continue;
                Vec authored=normals[table][cell->normal], gradient={};
                for(int k=-1;k<=1;k++) for(int j=-1;j<=1;j++) for(int l=-1;l<=1;l++) {
                    if(cell[k*sz+j*sy+l].color)
                        gradient=gradient-Vec{float(l),float(j),float(k)}*(1.f/(1+l*l+j*j+k*k));
                }
                gradient=gradient.unit();
                Vec center=layer.lo+layer.steps[0]*(x+.5f)+layer.steps[1]*(y+.5f)+layer.steps[2]*(z+.5f);
                bool trim=c>=16&&c<=31;
                RGB paint=palette[c];
                if(trim) {
                    // Preserve the team's shade index but keep bronze,
                    // warning stripes and brass out of the remap band.
                    int r=76+((31-c)*179)/15;
                    paint={uint8_t(r),uint8_t(r*.078f),uint8_t(r*.055f)};
                }
                for(int k=0;k<6;++k) {
                    int axis=k/2,sign=(k&1)?1:-1, out=sign*step[axis];
                    if(cell[out].color) continue;
                    int u=step[(axis+1)%3], v=step[(axis+2)%3];
                    Vec n=axes[axis]*float(sign);
                    float agreement=sat(.6f+.55f*n.dot(authored));
                    Vec normal=(n*.36f+gradient*.26f+authored*(.64f*agreement)).unit();
                    int dirs[]={-u,u,-v,v};
                    float cavities=0;
                    unsigned edges=0;
                    for(int side=0;side<4;++side) {
                        int d=dirs[side];
                        if(!cell[d].color) edges|=1u<<side;
                        if(cell[d+out].color) cavities+=1.f;
                    }
                    for(int du:{-u,u}) for(int dv:{-v,v})
                        if(cell[du+dv+out].color) cavities+=.28f;
                    float ao=1.f-min(.36f,cavities*.077f);
                    layer.faces[k].push_back({center+layer.steps[axis]*(.5f*sign),normal,paint,
                                              uint8_t(trim),ao,edges});
                }
            }
        }
    }
};
struct Pixel {float depth=-1.e20f; uint32_t rgb=0;};
struct Film {
    int w,h;
    float scale,ox,oy;
    vector<Pixel> pixels;
    Film(float left,float top,float right,float bottom) {
        float dx=right-left,dy=bottom-top;
        if(!isfinite(dx+dy)||dx<0||dy<0) throw runtime_error("Invalid projected extent");
        scale=min(density,float(limit)/max(.001f,max(dx,dy)));
        w=min(limit,max(1,int(ceilf(dx*scale))))*AA;
        h=min(limit,max(1,int(ceilf(dy*scale))))*AA;
        scale*=AA;
        ox=.5f*(w-(right+left)*scale)-.5f;
        oy=.5f*(h-(bottom+top)*scale)-.5f;
        pixels.resize(w*h);
    }
    // Analytic affine rasterisation of a complete quad avoids diagonal
    // cracks along split triangles. Use a floating-point z-buffer across
    // all HVA layers, including the rotor above an aircraft's fuselage.
    void plane(const vector<Face>& faces, const Mat& transform,Vec u,Vec v) {
        float det=u.x*v.y-v.x*u.y;
        if(fabsf(det)<1e-7f) return;
        float ux=v.y/(det*scale), uy=-v.x/(det*scale);
        float vx=-u.y/(det*scale), vy=u.x/(det*scale);
        float rx=.5f*(fabsf(u.x)+fabsf(v.x))*scale;
        float ry=.5f*(fabsf(u.y)+fabsf(v.y))*scale;
        float au=(fabsf(ux)+fabsf(uy))*.54f,av=(fabsf(vx)+fabsf(vy))*.54f;
        constexpr Vec key={-.49f,-.81f,.32f}, bounce={.82f,-.35f,.45f};
        const Vec halfVector=(key+axes[2]).unit();
        for(const auto& face:faces) {
            Vec c=transform.apply(face.center);
            float fx=c.x*scale+ox, fy=c.y*scale+oy;
            int x0=max(0,int(ceilf(fx-rx-.0001f))),x1=min(w-1,int(floorf(fx+rx+.0001f)));
            int y0=max(0,int(ceilf(fy-ry-.0001f))),y1=min(h-1,int(floorf(fy+ry+.0001f)));
            if(x1<x0||y1<y0) continue;
            Vec n=transform.rotate(face.normal).unit();
            float keyLight=sat(n.dot(key)), blue=sat(n.dot(bounce));
            float shine=sat(n.dot(halfVector)); shine*=shine; shine*=shine; shine*=shine; shine*=shine;
            float grazing=1.f-sat(n.z); grazing*=grazing;
            float light=(.62f+.65f*keyLight+.23f*blue)*face.occlusion;
            float spec=(shine*29.f+grazing*6.f+blue*3.f)*face.occlusion;
            RGB pigment=face.albedo;
            Vec rgb={pigment.r*light+spec,pigment.g*light+spec*1.04f+2.f*blue,
                     pigment.b*(light+.032f*blue)+spec*1.16f+4.f*blue};
            if(face.trim) rgb={max(58.f,pigment.r*light+spec),pigment.g*light+spec*.40f,pigment.b*light+spec*.36f};
            for(int y=y0;y<=y1;++y) {
                float dy=y-fy;
                Pixel* row=pixels.data()+y*w;
                for(int x=x0;x<=x1;++x) {
                    float dx=x-fx, a=dx*ux+dy*uy,b=dx*vx+dy*vy;
                    if(fabsf(a)>.50003f||fabsf(b)>.50003f) continue;
                    float z=c.z+a*u.z+b*v.z;
                    if(z<=row[x].depth) continue;
                    float edge=0.f;
                    if(face.edges) {
                        bool rimU=face.edges & (a<0?1:2),rimV=face.edges & (b<0?4:8);
                        if((rimU && fabsf(a)>.5f-min(.22f,au)) || (rimV && fabsf(b)>.5f-min(.22f,av)))
                            edge=clamp(-dx*.75f-dy,-1.f,1.f)*(5.5f+.031f*rgb.y);
                    }
                    auto value=[edge](float c){return uint32_t(clamp(c+edge+.5f,0.f,255.f));};
                    row[x]={z,value(rgb.x)|(value(rgb.y)<<8)|(value(rgb.z)<<16)};
                }
            }
        }
    }
    void emit(Bytes& dest,const array<char,24>& name,uint32_t index) const {
        int x0=w,y0=h,x1=-1,y1=-1;
        for(int y=0;y<h;++y) for(int x=0;x<w;++x) if(pixels[y*w+x].depth>-1e19f) {
            x0=min(x0,x/AA); y0=min(y0,y/AA); x1=max(x1,x/AA); y1=max(y1,y/AA);
        }
        if(x1<x0 || y1<y0) throw runtime_error("Empty projected model, frame "+to_string(index));
        uint16_t width=x1-x0+1,height=y1-y0+1;
        append(dest,name); append(dest,index); append(dest,width); append(dest,height);
        size_t start=dest.size(); dest.resize(start+size_t(width)*height*4);
        auto output=dest.data()+start;
        for(int y=y0;y<=y1;++y) for(int x=x0;x<=x1;++x) {
            unsigned r=0,g=0,b=0,coverage=0;
            float depth=-1e20f;
            for(int j=0;j<AA;++j) for(int k=0;k<AA;++k) {
                auto sample=pixels[(y*AA+j)*w+x*AA+k];
                if(sample.depth<-1e19f) continue;
                r+=sample.rgb&255;g+=(sample.rgb>>8)&255;b+=sample.rgb>>16;
                depth=max(depth,sample.depth); ++coverage;
            }
            if(!coverage) {memset(output,0,4); output+=4; continue;}
            // Small-scale contact shading only inside actual rendered
            // geometry, keeping clear edges and rotor tips unpremultiplied.
            int shadow=0;
            for(auto d:array<array<int,2>,4>{{{-1,0},{1,0},{0,-1},{0,1}}}) {
                int sx=x*AA+int(roundf(d[0]*scale)), sy=y*AA+int(roundf(d[1]*scale));
                if(unsigned(sx)>=unsigned(w)||unsigned(sy)>=unsigned(h)) continue;
                float delta=pixels[sy*w+sx].depth-depth;
                if(delta>1.75f && delta<18.f) ++shadow;
            }
            float ao=(1.f-shadow*.055f)/coverage;
            *output++=uint8_t(r*ao+.5f); *output++=uint8_t(g*ao+.5f); *output++=uint8_t(b*ao+.5f);
            *output++=(coverage*255+AA*AA/2)/(AA*AA);
        }
    }
};
// Match the original renderer's 8.8 projection. The box passed to Blit_Block
// and stored in StaticBufferClass includes eight pixels of padding and the
// layer bounds include empty space. A tight HD crop belongs only on the
// projected occupied pixels. Each column's two ends give its affine extrema.
struct Crop {uint16_t boxW,boxH,x,y,w,h;};
static_assert(sizeof(Crop)==12);
Crop footprint(const Decoded& model,const Mat& camera,int stage,float left,float top,float right,float bottom) {
    int w=int(right-left)+8, h=int(bottom-top)+8;
    Vec center={(right+left)*.5f,(top+bottom)*.5f,0};
    int minX=65536,minY=65536,maxX=-65536,maxY=-65536;
    for(auto& layer:model.layers) {
        auto xf=camera*layer.poses[stage];
        auto corner=[&](int bits) {
            return xf.apply({bits&1?layer.hi.x:layer.lo.x,bits&2?layer.hi.y:layer.lo.y,bits&4?layer.hi.z:layer.lo.z});
        };
        // Tie order follows the VXL box corner order, important at cardinals.
        int start=3; float low=1e30f;
        for(int i:{3,1,0,2,7,5,4,6}) {
            float z=corner(i).z;
            if(z<low) {low=z;start=i;}
        }
        Vec origin=corner(start);
        int x0=int((origin.x+128-center.x)*256), y0=int((origin.y+128-center.y)*256);
        int dx[3],dy[3];
        for(int k=0;k<3;++k) {
            Vec delta=corner(start^(1<<k))-origin;
            dx[k]=int((delta.x/layer.dims[k])*256);
            dy[k]=int((delta.y/layer.dims[k])*256);
        }
        for(auto col:layer.columns) {
            int x=(start&1)?layer.dims[0]-1-col.x:col.x;
            int y=(start&2)?layer.dims[1]-1-col.y:col.y;
            for(int row:{int(col.z0),int(col.z1)}) {
                int z=(start&4)?layer.dims[2]-1-row:row;
                int px=((x0+x*dx[0]+y*dx[1]+z*dx[2])>>8)-128+w/2;
                int py=((y0+x*dy[0]+y*dy[1]+z*dy[2])>>8)-128+h/2;
                minX=min(minX,px); maxX=max(maxX,px+2); // lit splat touches x and x+1
                minY=min(minY,py); maxY=max(maxY,py+1);
            }
        }
    }
    minX=max(0,minX); minY=max(0,minY);
    maxX=min(w,maxX); maxY=min(h,maxY);
    if(maxX<=minX||maxY<=minY||w>65535||h>65535) throw runtime_error("Bad footprint");
    return {uint16_t(w),uint16_t(h),uint16_t(minX),uint16_t(minY),uint16_t(maxX-minX),uint16_t(maxY-minY)};
}
Bytes bake(const Named &asset,Bytes& trim) {
    Bytes output;
    Decoded model(asset);
    for(int stage=0;stage<model.frames;++stage) for(int facing=0;facing<32;++facing) {
        const uint32_t index=stage*32+facing;
        if(!model.spanCount) {
            // The source contains invisible decoys and empty barrel
            // attachments. Retain their indices without inventing pixels.
            append(output,asset.key); append(output,index);
            append(output,uint16_t(1)); append(output,uint16_t(1)); append(output,uint32_t(0));
            append(trim,Crop{});
            continue;
        }
        // Get_Isometric_View_Matrix() * Rotate_Z(As_Radian32()) * HVA.
        // Y is down on the screen. The depth basis faces the viewer.
        float angle=(4-facing)*(pi/16);
        float s=sinf(angle),c=cosf(angle);
        if(fabsf(s)<1e-6f) s=0;
        if(fabsf(c)<1e-6f) c=0;
        constexpr float a=.86602540378f;
        const Mat camera={{c,-.5f*s,-a*s},{-s,-.5f*c,-a*c},{0,-a,.5f},{}};
        float left=1e20f,top=left,right=-left,bottom=-left;
        for(auto& l:model.layers) {
            auto xf=camera*l.poses[stage];
            for(int corner=0;corner<8;++corner) {
                Vec p=xf.apply({corner&1?l.hi.x:l.lo.x,corner&2?l.hi.y:l.lo.y,corner&4?l.hi.z:l.lo.z});
                left=min(left,p.x);right=max(right,p.x);top=min(top,p.y);bottom=max(bottom,p.y);
            }
        }
        Film img(left,top,right,bottom);
        append(trim,footprint(model,camera,stage,left,top,right,bottom));
        for(auto& l:model.layers) {
            auto xf=camera*l.poses[stage];
            for(int k=0;k<3;++k) {
                Vec axis=xf.rotate(axes[k]);
                if(fabsf(axis.z)<1.e-6f) continue;
                img.plane(l.faces[2*k+(axis.z>0)],xf,xf.rotate(l.steps[(k+1)%3]),xf.rotate(l.steps[(k+2)%3]));
            }
        }
        img.emit(output,asset.key,index);
    }
    return output;
}

void run(istream &input,ostream& out,ostream& trim,int jobs) {
    uint32_t magic,total;
    input.read(reinterpret_cast<char*>(&magic),4);
    input.read(reinterpret_cast<char*>(&total),4);
    if(magic!=0x39315856 || total>10000 || !total) throw runtime_error("Bad input");
    input.read(reinterpret_cast<char*>(palette),sizeof palette);
    input.read(reinterpret_cast<char*>(normals),sizeof normals);
    vector<Named> models(total);
    for(auto& model:models) {
        input.read(model.key.data(),24);
        uint32_t sizes[2]; input.read(reinterpret_cast<char*>(sizes),8);
        for(int j=0;j<2;j++) {
            auto& data=j?model.h:model.v;
            if(sizes[j]>64*1024*1024) throw runtime_error("Model too large");
            data.resize(sizes[j]); input.read(reinterpret_cast<char*>(data.data()),data.size());
        }
    }
    // Queue one record per worker. The writer always visits VXL names
    // in input order regardless of which complete images finish first.
    vector<thread> workers;
    atomic<unsigned> next{0};
    vector<Bytes> encoded(total);
    vector<Bytes> bounds(total);
    vector<string> failures(total);
    vector<atomic<bool>> done(total);
    for(auto& item:done) item=false;
    atomic<unsigned> written{0};
    for(int i=0;i<jobs;i++) workers.emplace_back([&]{
        for(;;) {
            unsigned j=next++;
            if(j>=total) return;
            while(j>=written+2*jobs) this_thread::sleep_for(chrono::milliseconds(2));
            try {encoded[j]=bake(models[j],bounds[j]);}
            catch(const exception& e) {failures[j]=models[j].name()+": "+e.what();}
            done[j]=true;
        }
    });
    int errors=0;
    for(unsigned j=0;j<total;++j) {
        while(!done[j]) this_thread::sleep_for(chrono::milliseconds(1));
        if(!failures[j].empty()) {cerr<<failures[j]<<'\n';++errors;}
        auto &bytes=encoded[j];
        if(!bytes.empty()) out.write(reinterpret_cast<const char*>(bytes.data()),bytes.size());
        if(!bounds[j].empty()) trim.write(reinterpret_cast<const char*>(bounds[j].data()),bounds[j].size());
        Bytes().swap(bytes);
        written=j+1;
        if((j+1)%40==0 || j+1==total)
            cerr<<j+1<<"/"<<total<<" models, "<<out.tellp()/1000000<<" MB rendered\n";
    }
    for(auto& worker:workers) worker.join();
    if(errors || !out || !trim) throw runtime_error("Could not complete output");
}
} // namespace

int main(int argc,char** argv) {
    try {
        if(argc!=5) throw runtime_error("Use voxel_sources.py to supply the local model stream");
        ifstream input(argv[1],ios::binary); input.exceptions(ios::failbit|ios::badbit);
        ofstream out(argv[2],ios::binary);
        int jobs=stoi(argv[3]);
        ofstream trim(argv[4],ios::binary);
        if(!out || !trim || jobs<1 || jobs>32) throw runtime_error("Bad output path or thread count");
        run(input,out,trim,jobs);
        out.close(); trim.close();
        if(!out || !trim) throw runtime_error("Output did not close cleanly");
    } catch(const exception& e) {cerr<<e.what()<<'\n';return 1;}
    return 0;
}
