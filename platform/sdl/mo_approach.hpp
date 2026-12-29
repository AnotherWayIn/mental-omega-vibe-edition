// SPDX-License-Identifier: GPL-3.0-or-later
// Included inside Scene. The strip under a technical airfield and the
// standalone runway share art but not anchors, lamp groups or power rules.
struct SignalClip { int x,y,w,h; };
static SignalClip stripClip(bool technical,unsigned step) {
    static constexpr SignalClip air[]={
        {-16,-45,79,145},{90,82,2,3},{-16,-45,138,115},
        {148,53,3,3},{178,38,3,3},{208,24,2,2}
    };
    if (step>=6) return {};
    return technical ? air[step] : SignalClip{step==5?148:int(30*step)-1,74-int(15*step),60,34};
}
unsigned approach=0;
void driveApproach(const char *name,unsigned frame) {
    unsigned id=art.current>>16;
    if (frame>=6 || id<mo_art::Sprites::split || id>=art.nextActor ||
        !site.same(owner[id]) || !silhouettes.paint(31)) return;
    const bool technical=site.cell==131,hit=!std::strcmp(name,"GAHPAD_AD");
    if (std::strcmp(name,technical?"CAAIRF_A":(hit?"GAHPAD_AD":"GAHPAD_A"))) return;
    auto s=stripClip(technical,frame);
    const auto *record=art.record(id,width,height);
    int scale=(record[2]>>17)&127;
    if (record[1]!=mo_art::Sprites::pair(s.w,s.h) ||
        (record[2]&0xff01ffffu)!=(255u|(Machinery<<8)) || scale<2 || scale>4 ||
        (record[3]&65535u)+s.w*scale>4096u || (record[3]>>16)+s.h*scale>12288u) return;
    approach=(frame+1)|(hit?8u:0u);
}
// Demand an actual illuminated sample belonging to this exact plate,
// at the original stage and position. Never use a neighbouring unit or
// the blue enamel of another runway as evidence. The fitting path checks
// each stamp again on upload, after fog and later blits.
bool stripLight(int left,int top,int w,int h,unsigned id) {
    bool attached=false;
    for (int y=std::max(y0,top);y<std::min(y1,top+h);++y) {
        const auto *before=saved.data()+size_t(y-y0)*(x1-x0);
        const auto *now=line(y);
        for (int x=std::max(x0,left);x<std::min(x1,left+w);++x) {
            size_t i=size_t(y)*width+x;
            if (((art.frame[i]>>16)&4095)!=id || (composite[i]>>16)!=Pavement ||
                !before[x-x0] || uint16_t(composite[i])!=before[x-x0]) continue;
            if (now[x] && now[x]!=before[x-x0]) attached=true;
        }
    }
    if (!attached) return false;
    bool seen=false;
    for (int y=std::max(y0,top);y<std::min(y1,top+h);++y)
        for (int x=std::max(x0,left);x<std::min(x1,left+w);++x) {
            size_t i=size_t(y)*width+x;
            auto tag=composite[i]>>16;
            if (tag!=Pavement && (tag<240 || tag>248)) continue;
            if (tag==Pavement && ((art.frame[i]>>16)&4095)!=id) continue;
            if (moveLampPixel(x,y,id) && tag==Pavement) seen=true;
        }
    return seen;
}
void approachLights() {
    if (!approach || cache || !art.live || material!=Machinery || !site ||
        (site.cell!=31 && site.cell!=131)) return;
    unsigned actor=art.current>>16, stage=approach&7;
    if (!stage || stage>6 || actor<mo_art::Sprites::split || actor>=art.nextActor ||
        !site.same(owner[actor])) return;
    const auto *a=art.record(actor,width,height);
    const bool technical=site.cell==131;
    auto s=stripClip(technical,stage-1);
    int left=int16_t(a[0]),top=int16_t(a[0]>>16);
    const uint32_t size=technical?mo_art::Sprites::pair(210,104):mo_art::Sprites::pair(209,109);
    for (unsigned k=1;k<art.nextBase;++k) {
        if (!site.same(owner[k])) continue;
        auto *deck=art.record(k,width,height);
        if (int16_t(deck[0])+s.x!=left || int16_t(deck[0]>>16)+s.y!=top ||
            deck[1]!=size || (deck[2]&0xffffffu)!=(31u|(Pavement<<8))) continue;
        unsigned damage=deck[2]>>24;
        if (damage>1u || (!technical && damage!=(approach>>3))) continue;
        int x=left-worldX,y=top-worldY;
        unsigned active=0;
        bool tower=technical && (stage==1 || stage==3);
        if (!technical) {
            if (stripLight(x,y,2,5,k)) active|=2;
            if (stripLight(x+58,y+29,2,5,k)) active|=1;
        } else if (tower) {
            int rows=stage==1 ? 3:2;
            if (stripLight(x+s.w-3,y+s.h-rows,3,rows,k)) active|=1;
        } else if (stripLight(x,y,s.w,s.h,k)) active|=1;
        if (active) deck[1]|=(stage<<11)|(active<<27);
        if (!tower) return;

        // Only two phases include the signal lights on the original
        // aerial. Their positions fall on terrain above the new tower.
        // Check both the site's roof and the prior floor independently.
        for (unsigned j=1;j<art.nextBase;++j) {
            if (!site.same(owner[j])) continue;
            auto *body=art.record(j,width,height);
            if ((body[2]&0xff01ffffu)!=((damage<<24)|(Building<<8)|131u) ||
                (body[1]&~(3u<<27))!=mo_art::Sprites::pair(217,97-int(3*damage)) ||
                ((body[1]>>27) && (((body[2]>>17)&127u)-1u>=8u)) ||
                int16_t(body[0])+3!=left || int16_t(body[0]>>16)-21-int(3*damage)!=top ||
                (damage && !silhouettes.hasDamage(131,217,94))) continue;
            unsigned mask=0;
            for (int n=0;n<2;++n) {
                int ax=x+2*n,ay=y+8*n;
                int bx=x+(n?6:1),by=y+23+int(3*damage)+(n?5:0);
                if (ax<x0 || ay<y0 || ax>=x1 || ay>=y1 ||
                    unsigned(bx)>=unsigned(width) || unsigned(by)>=unsigned(height)) continue;
                size_t p=size_t(ay)*width+ax,b=size_t(by)*width+bx;
                unsigned tag=composite[p]>>16,roof=composite[b]>>16;
                if (tag<240 || tag>248 || art.frame[p] ||
                    (roof!=Building && (roof<176 || roof>184)) ||
                    ((art.frame[b]>>16)&4095)!=j || !line(by)[bx] ||
                    uint16_t(composite[b])!=line(by)[bx]) continue;
                if (moveLampPixel(ax,ay,j)) mask|=1u<<n;
            }
            body[1]|=mask<<11;
            break;
        }
        return;
    }
}

// The standalone strip's upper bevel is displaced from the bitmapped
// ground plane by up to 11 pixels. Follow each painted column up from
// an actual, changed, depth-tested sample of this strip. Never seed a
// later column from a restored one or cross a stale stamp or foreground.
void stripBevel() {
    unsigned id=art.current>>16;
    if (!cache || !site || site.cell!=31 || !id || id>=art.nextBase ||
        !site.same(owner[id]) || !silhouettes.paint(31)) return;
    const auto *r=art.record(id,width,height);
    if (r[1]!=mo_art::Sprites::pair(209,109) || (r[2]&0xffffffu)!=(31u|(Pavement<<8)) ||
        (r[2]>>24)>1) return;
    int left=int16_t(r[0])-worldX,top=int16_t(r[0]>>16)-worldY;
    const auto *shape=silhouettes.mask(31,209,109);
    if (!shape) return;
    for (int x=std::max(x0,left);x<std::min(x1,left+209);++x) {
        int u=x-left;
        // Only the upper edge and its short right return can need this
        // treatment. Keep the original lower edge, shadows and cut-outs.
        int edge=std::max(78-u/2,3+(u-150)/2);
        int bottom=std::min(y1-1,top+edge+4);
        int first=std::max({y0,top,top+edge-13});
        int reach=0;
        for (int y=bottom;y>=first;--y) {
            size_t i=size_t(y)*width+x;
            uint16_t prior=saved[size_t(y-y0)*(x1-x0)+x-x0],now=line(y)[x];
            auto tag=tiles[i]>>16;
            if (tag==Pavement && ((art.tiles[i]>>16)&4095)==id &&
                uint16_t(tiles[i])==now && prior && now && now!=prior) {
                reach=12;
                continue;
            }
            if (!reach) continue;
            // A health change can repaint the floor and retain the map
            // record of this same lip. Accept an exact replay only. The
            // supporting pavement is still required from this new draw.
            if (tag<240 || tag>248 || prior!=now || !prior || uint16_t(tiles[i])!=prior ||
                (art.tiles[i] && art.tiles[i]!=(((tag-239u)<<28)|art.current|prior)) ||
                !shape[(y-top)*209+u]) {
                reach=0;
                continue;
            }
            tiles[i]=(Pavement<<16)|now;
            art.tiles[i]=((tag-239u)<<28)|art.current|prior;
            --reach;
        }
    }
}
// The satellite dish also carries two rectangular glints around the
// near door. Their offsets are separate from the real six runway pulses.
unsigned approachApron(unsigned matched) {
    if (!registeredPart || fittingCell!=131 || !matched || !driveFrame || driveFrame>8 ||
        !site.same(owner[matched]) || !damagedPart || site.cell!=131) return 0;
    const auto *r=art.record(matched,width,height);
    const auto *a=art.record(art.current>>16,width,height);
    unsigned hit=r[2]>>24;
    if (hit>1 || (r[1]&0x07ff07ffu)!=mo_art::Sprites::pair(217,97-int(3*hit)) ||
        !site.same(owner[art.current>>16]) || a[1]!=mo_art::Sprites::pair(79,98) ||
        int16_t(a[0])!=int16_t(r[0])+2 ||
        int16_t(a[0]>>16)!=int16_t(r[0]>>16)-20-int(3*hit)) return 0;
    for (unsigned id=1;id<art.nextBase;++id) {
        if (!site.same(owner[id])) continue;
        const auto *d=art.record(id,width,height);
        if (int16_t(d[0])==int16_t(a[0])+17 && int16_t(d[0]>>16)==int16_t(a[0]>>16)+44 &&
            (d[1]&0x07ff07ffu)==mo_art::Sprites::pair(210,104) &&
            d[2]==(31u|(Pavement<<8)|(hit<<24))) return id;
    }
    return 0;
}
void keepDoorGlint(int x,int y,unsigned matched,unsigned apron,uint16_t &prior,uint16_t now) {
    if (!apron || !prior || !now) return;
    const auto *a=art.record(art.current>>16,width,height);
    int u=x+worldX-int16_t(a[0]),v=y+worldY-int16_t(a[0]>>16);
    bool upper=u>=57 && u<=68 && v>=79 && v<=86;
    bool lower=u>=68 && u<=78 && v>=90 && v<=97;
    if (!upper && !lower) return;
    size_t p=size_t(y)*width+x;
    unsigned tag=composite[p]>>16,token=(art.frame[p]>>16)&4095u;
    if (uint16_t(composite[p])!=prior || tiles[p]!=composite[p] || art.frame[p]!=art.tiles[p]) return;
    if (token==matched && (tag==Building || (tag>=176 && tag<=184))) {
        // Commit the glint only on the original moving drawing and only
        // to this building. Preserve the apron fragment independently.
        art.record(matched,width,height)[1]|=(upper?1u:2u)<<27;
    } else if (token!=apron || tag!=Pavement) return;
    preserve(x,y,prior,now,tag);
    composite[p]=(tag<<16)|now;
    prior=now;
}
