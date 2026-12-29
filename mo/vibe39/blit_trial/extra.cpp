// SPDX-License-Identifier: GPL-3.0-or-later
// Added to the existing vibe35/blittest.cpp differential harness by run.py.

static U16 unaligned16(const U8 *p) {
    U16 value;
    std::memcpy(&value,p,2);
    return value;
}

static void clipped(Harness<U16>& h) {
    // Odd-byte inputs and outputs require memcpy. The original uses typed
    // dereferences, so compare these cases to a byte-wise scalar oracle.
    constexpr int cases=14000;
    for(int t=0;t<cases;++t) {
        int len=1+randomizer()%128;
        int zd=(t>>1)&1, ad=(t>>2)&1, dd=t&1, sd=(t>>3)&7;
        int zlen=(t%3)?len:1+randomizer()%len;
        int alen=(t%5)?len:1+randomizer()%len;
        int zo=zlen<len ? randomizer()%zlen : 0;
        int ao=alen<len ? randomizer()%alen : 0;
        int zs[]={INT32_MIN,-1,0,30000,65534,65535,INT32_MAX};
        int zmin=zs[(t/13)%std::size(zs)];
        bool overlap=(t%4)==1;
        std::vector<U8> depth(zd+2*zlen),alpha(ad+2*alen),source(sd+len);
        std::vector<U8> out(dd+2*len+(overlap?16:0));
        for(auto& b:out) b=U8(randomizer());
        for(auto& b:source)b=U8(randomizer()%3?randomizer():0);
        for(auto& b:depth)b=U8(randomizer());
        for(int i=0;i<alen;++i)alpha[ad+2*i]=U8(randomizer());
        std::vector<U8> expected=out;
        int start=overlap?(t/17)%15:sd;
        int dest=dd+(overlap?8:0);
        auto *src=overlap ? out.data()+start : source.data()+start;
        auto *ref=overlap ? expected.data()+start : source.data()+start;
        auto *a=alpha.data()+ad,*z=depth.data()+zd;
        zRing={uintptr_t(z+2*zlen),uintptr_t(2*zlen)};
        aRing={uintptr_t(a+2*alen),uintptr_t(2*alen)};
        const auto *lut=table.Get_Table(1000);
        for(int i=0;i<len;++i) {
            auto dep=unaligned16(z+2*((zo+i)%zlen));
            if(zmin<dep && ref[i]) {
                auto pixel=h.TranslateTable[ref[i]|lut[unaligned16(a+2*((ao+i)%alen))]];
                std::memcpy(expected.data()+dest+2*i,&pixel,2);
            }
        }
        h.after(out.data()+dest,src,len,zmin,z+2*zo,a+2*ao,1000);
        assert(out==expected);
    }
    printf("PASS %d clipped rows including odd byte offsets, overlapping source, independent Z/alpha rings and exact ends\n",cases);
}

static void hazard(Harness<U16> &h) {
    int total=0;
    // For skipped pixels alpha is intentionally outside the 256-entry LUT.
    // Sanitizers must catch any speculative use of this value as a lookup.
    for(int n=1;n<=144;++n)for(int bit=0;bit<8;++bit) {
        std::vector<U16> z(n),a(n),out(n,87),expected=out;
        std::vector<U8> src(n);
        for(int i=0;i<n;++i) {
            z[i]=(i%8==bit || i%2==0) ? 16:15;
            src[i]=i%8==bit || i%2==1 ? 123:0;
            a[i]=i%8==bit ? 255 : 65535;
        }
        aRing.set(a.data(),n); zRing.set(z.data(),n);
        h.before(expected.data(),src.data(),n,15,z.data(),a.data(),1000);
        h.after(out.data(),src.data(),n,15,z.data(),a.data(),1000);
        assert(out==expected);
        ++total;
    }
    // Earlier writes change depth or alpha data for a later pixel.
    // Restrict palette values to valid alpha indices for the latter case.
    for(int alias=0;alias<2;++alias) {
        Harness<U16> small=h;
        if(alias)for(auto& c:small.TranslateTable)c&=255;
        for(int off=1;off<=11;++off)for(int n=8;n<=90;++n) {
            std::vector<U16> z(n+off,65535),a(n+off,1),zz=z,aa=a;
            std::vector<U8> src(n,192);
            zRing.set(z.data(),n+off);aRing.set(a.data(),n+off);
            small.before((alias?a:z).data()+off,src.data(),n,32000,z.data(),a.data(),1000);
            zRing.set(zz.data(),n+off);aRing.set(aa.data(),n+off);
            small.after((alias?aa:zz).data()+off,src.data(),n,32000,zz.data(),aa.data(),1000);
            assert(z==zz && a==aa);
            ++total;
        }
    }
    printf("PASS %d masked-index and overlapping destination/depth or alpha cases\n",total);
}

static void bench(Harness<U16>& h,int fill) {
    constexpr int rows=384,w=144,reps=20;
    std::array<int,rows> lengths{};
    std::vector<U8> src(w*rows);
    std::vector<U16> target(w*rows,77),zs(w*rows),as(w*rows);
    unsigned pixels=0;
    for(int r=0;r<rows;r++) {
        int n=lengths[r]=20+randomizer()%118;
        pixels+=n;
        for(int i=0;i<n;i++) {
            int k=r*w+i;
            bool live=(fill==-1 || fill==-2)?randomizer()%2:(std::abs(i*2-n)*100 < n*std::abs(fill));
            src[k]=live?1+randomizer()%255:0;
            zs[k]=fill==-100?1:fill==-101?10000:(fill==-2 ? randomizer()%2 : randomizer()%50)?10000:1;
            as[k]=randomizer()%256;
        }
    }
    aRing.set(as.data(),as.size()); zRing.set(zs.data(),zs.size());
    auto measure=[&](auto call) {
        auto t=std::chrono::steady_clock::now();
        for(int j=0;j<reps;j++)for(int r=0;r<rows;r++) {
            int k=r*w;
            (h.*call)(target.data()+k,src.data()+k,lengths[r],100,zs.data()+k,as.data()+k,1000);
        }
        return std::chrono::duration<double,std::nano>(std::chrono::steady_clock::now()-t).count()/(pixels*reps);
    };
    using H=Harness<U16>;
    auto calls=std::array{&H::before,&H::current,&H::after};
    std::array<std::array<double,7>,3> t;
    for(int j=0;j<7;++j)for(int k=0;k<3;++k) {
        int which=(k+j)%3;
        t[which][j]=measure(calls[which]);
    }
    for(auto &row:t) std::sort(row.begin(),row.end());
    printf("fill %4d original %5.3f shipping %5.3f trial %5.3f ns/px, %5.2fx vs shipping\n",
           fill,t[0][3],t[1][3],t[2][3],t[1][3]/t[2][3]);
}
int main(int argc,char **argv) {
    for(auto& row:table.values)for(auto& a:row)a=(randomizer()%256)<<8;
    Harness<U16> pixels;
    Harness<U8> indexed;
    differential(pixels);
    differential(indexed);
    clipped(pixels);
    hazard(pixels);
    if(argc>1 && !strcmp(argv[1],"bench"))
        for(int fill:{0,25,60,101,-1,-2,-100,-101})bench(pixels,fill);
}
