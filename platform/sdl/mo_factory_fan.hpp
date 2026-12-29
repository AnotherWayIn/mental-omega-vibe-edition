// SPDX-License-Identifier: GPL-3.0-or-later
// Included inside Scene. Only the powered fan shares the same six
// stages between both bodies. The flag, loading door and lamps do not.
void driveFactoryFan(const char *clip,unsigned frame) {
    const unsigned id=art.current>>16;
    if (!art.live || cache || material!=Machinery || !site || site.cell!=20 ||
        !clip || std::strcmp(clip,"GAWEAP_B") || frame>=6 || !silhouettes.paint(20) ||
        id<mo_art::Sprites::split || id>=art.nextActor || !site.same(owner[id])) return;
    const auto *a=art.record(id,width,height);
    const unsigned scale=(a[2]>>17)&127;
    if (a[1]!=mo_art::Sprites::pair(18,9) || (a[2]&0xff01ffffu)!=(255u|(Machinery<<8)) ||
        scale<2 || scale>4 || (a[3]&65535u)+18*scale>4096 || (a[3]>>16)+9*scale>12288) return;
    fittingCell=20;
    registeredPart=true;
    driveFrame=frame+1;
}
void keepFactoryFan() {
    const unsigned id=art.current>>16;
    if (!driveFrame || driveFrame>6 || id<mo_art::Sprites::split || id>=art.nextActor ||
        !site.same(owner[id])) return;
    const auto *a=art.record(id,width,height);
    const int left=int16_t(a[0])-worldX,top=int16_t(a[0]>>16)-worldY;
    if (x0<left || y0<top || x1>left+18 || y1>top+9) return;
    // Measured opaque intervals [first,last) are common to all six
    // poses. Require matching live AND cached coverage at each pixel.
    static constexpr int first[]={6,3,1,0,0,0,0,1,4},last[]={12,15,16,17,18,18,18,17,16};
    unsigned body=0;
    for(int pass=0;pass<2;++pass) {
        for(int y=y0;y<y1;++y) {
            const int v=y-top;
            const auto *now=line(y);
            auto *old=saved.data()+size_t(y-y0)*(x1-x0);
            for(int x=std::max(x0,left+first[v]);x<std::min(x1,left+last[v]);++x) {
                auto &prior=old[x-x0];
                if (prior==now[x]) continue;
                const size_t p=size_t(y)*width+x;
                const unsigned tag=composite[p]>>16,t=(art.frame[p]>>16)&4095;
                if (!t || t>=art.nextBase || (tag!=Building && (tag<176 || tag>184)) ||
                    uint16_t(composite[p])!=prior || tiles[p]!=composite[p] ||
                    art.frame[p]!=art.tiles[p] || (body && t!=body)) continue;
                if (!body) {
                    if (!prior || !now[x] || !site.same(owner[t])) continue;
                    const auto *r=art.record(t,width,height);
                    const unsigned hit=r[2]>>24;
                    if (hit>1 || (r[2]&0xffffffu)!=((Building<<8)|20u) ||
                        r[1]!=mo_art::Sprites::pair(199,hit?133:128) ||
                        int16_t(a[0])!=int16_t(r[0])+30 ||
                        int16_t(a[0]>>16)!=int16_t(r[0]>>16)+(hit?58:53) ||
                        (hit && !silhouettes.hasDamage(20,199,133))) continue;
                    body=t;
                    break;
                }
                // The intact stand has one black recess underneath the
                // blade at (2,3). Keep it only with independently lit
                // stamped roof above and below and a saved terrain colour.
                if (!prior) {
                    if (v!=3 || x!=left+2 || tag!=Building || !uint16_t(art.frame[p]) ||
                        (art.record(body,width,height)[2]>>24) || y<=y0 || y+1>=y1) continue;
                    auto litRoof=[&](int row) {
                        const auto q=size_t(row)*width+x;
                        return (tiles[q]>>16)==Building && uint16_t(tiles[q]) && line(row)[x] &&
                               ((art.tiles[q]>>16)&4095)==body && art.frame[q]==art.tiles[q] &&
                               (tiles[q]==composite[q] || pendingFitting(x,row,composite[q],art.frame[q]));
                    };
                    if (!litRoof(y-1) || !litRoof(y+1)) continue;
                }
                // The near-black index 62 can round to zero in RGB565.
                // It cannot start the registration, and the normal upload
                // still rechecks both sides of a zero for intervening fog.
                if (!now[x]) {
                    static constexpr unsigned black[]={0x800,0x400,0x100,0x804,0x400,0x300};
                    const int u=x-left;
                    if (v!=(driveFrame%3==1?3:6) || !(black[driveFrame-1]&(1u<<u))) continue;
                }
                preserve(x,y,prior,now[x],tag);
                composite[p]=(tag<<16)|now[x];
                prior=now[x];
            }
            if (!pass && body) break;
        }
        if (!body) return;
    }
    art.record(body,width,height)[2]|=driveFrame<<17;
}
// A black blade can remain zero while the rest of its host goes dark.
// Require a surviving pair of the same moving contacts at upload time.
bool factoryFanBlack(const Fitting &f,const void *pixels,int pitch) {
    if (!f.token || f.token>=art.nextBase || (f.tag!=Building && (f.tag<176 || f.tag>184))) return true;
    const auto *r=art.record(f.token,width,height);
    if ((r[2]&65535)!=(20u|(Building<<8))) return true;
    const unsigned phase=(r[2]>>17)&127u;
    const int u=f.x+worldX-int16_t(r[0])-30;
    const int v=f.y+worldY-int16_t(r[0]>>16)-((r[2]>>24)?58:53);
    if (!phase || phase>6 || unsigned(u)>=18 || unsigned(v)>=9) return true;
    auto lit=[&](int x,int y) {
        if (unsigned(x)>=unsigned(width) || unsigned(y)>=unsigned(height)) return false;
        const uint32_t mark=composite[size_t(y)*width+x],ref=art.frame[size_t(y)*width+x];
        const auto *row=static_cast<const uint8_t *>(pixels)+size_t(y)*pitch;
        return uint16_t(mark) && uint16_t(mark)==reinterpret_cast<const uint16_t *>(row)[x] &&
               ((ref>>16)&4095u)==f.token && pendingFitting(x,y,mark,ref);
    };
    return (lit(f.x-1,f.y) && lit(f.x+1,f.y)) || (lit(f.x,f.y-1) && lit(f.x,f.y+1));
}
