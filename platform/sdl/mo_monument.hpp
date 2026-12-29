// SPDX-License-Identifier: GPL-3.0-or-later
// Included in Scene. A damage puff over the projected lip of the torn
// coat intercepts the normal Metal seam test. Only the CPU has BOTH the
// initial projection stamp and the final foreground for this one frame.
// Reclassify a bounded, palette-black strip for the normal HD body pass
// over its own saved floor. Never change the game pixels, depth or actor.
void projectMonument(void *buffer,int bytes,const unsigned char *data,int pitch) {
    constexpr unsigned split=mo_art::Sprites::split;
    if (cache || !art.live || art.nextActor<=split || art.nextBase<=1 ||
        initialPixels.size()!=size_t(width)*height ||
        !silhouettes.hasDamage(46,90,148)) return;
    auto out=[&](int x,int y)->uint32_t& {
        return reinterpret_cast<uint32_t *>(static_cast<unsigned char *>(buffer)+size_t(y)*bytes)[x];
    };
    // Never let a repair become evidence for a second one.
    std::vector<size_t> proved;
    for (unsigned id=1;id<art.nextBase;++id) {
        const auto *body=art.record(id,width,height);
        if (body[2]!=(46u|(Building<<8)|(1u<<24)) || body[1]!=(90u|(148u<<16)) ||
            !owner[id] || owner[id].cell!=46 || owner[id].flat) continue;
        int l=int16_t(body[0])-worldX,t=int16_t(body[0]>>16)-worldY;
        int x0=std::max(0,l),y0=std::max(0,t);
        int x1=std::min(width,l+90),y1=std::min(height,t+148);
        // A projection covered by smoke and a projection still in direct
        // view must each match the same initial ground value for this ID.
        enum Edge { Block, Black, Lit, Smoke, Lip };
        auto kind=[&](int x,int y)->Edge {
            size_t i=size_t(y)*width+x;
            unsigned base=tiles[i], ref=art.tiles[i], live=composite[i];
            unsigned sample=reinterpret_cast<const uint16_t *>(data+size_t(y)*pitch)[x];
            if (((ref>>16)&4095u)!=id || initialPixels[i]!=uint16_t(base) ||
                uint16_t(live)!=sample || out(x,y)!=rgba(sample,live>>16)) return Block;
            if ((base>>16)==Building) {
                if (live!=base || art.frame[i]!=ref) return Block;
                if (sample) return Lit;
                return uint16_t(ref) && (ref>>28) && (ref>>28)<=9u ? Black : Block;
            }
            if ((base>>16)<176u || (base>>16)>184u || !uint16_t(ref) ||
                uint16_t(ref)!=uint16_t(base) || !sample) return Block;
            if (base==live && art.frame[i]==ref) return Lip;
            if ((live>>16)!=Animation) return Block;
            unsigned actor=(art.frame[i]>>16)&4095u;
            if (actor<split || actor>=art.nextActor ||
                (owner[actor] && !owner[actor].same(owner[id]))) return Block;
            const auto *fx=art.record(actor,width,height);
            return (fx[2]&0xff00ffffu)==(255u|(Animation<<8)|(2u<<24)) &&
                contains(fx,x+worldX,y+worldY) ? Smoke : Block;
        };
        struct End { Edge what; int steps; };
        auto end=[&](int x,int y,int dx,int dy)->End {
            for (int j=1;j<=8;++j) {
                x+=dx; y+=dy;
                if (x<x0 || y<y0 || x>=x1 || y>=y1) break;
                auto k=kind(x,y);
                if (k!=Black) return {k,j};
            }
            return {Block,9};
        };
        constexpr int axes[][2]={{1,0},{0,1},{1,1},{1,-1}};
        for (int y=y0;y<y1;++y) for (int x=x0;x<x1;++x) {
            size_t i=size_t(y)*width+x;
            if (tiles[i]!=(Building<<16) || kind(x,y)!=Black) continue;
            int clouds=0, clear=0, lights=0;
            bool under=false, rim=false, wide=false, enclosed=false;
            for (auto &d:axes) {
                End a=end(x,y,d[0],d[1]),b=end(x,y,-d[0],-d[1]);
                for (auto q:{a,b}) {
                    if (q.what==Lit) ++lights;
                    if (q.steps>4) continue;
                    if (q.what==Smoke) ++clouds;
                    if (q.what==Lip || q.what==Lit) ++clear;
                }
                if (a.what>b.what) std::swap(a,b);
                int span=std::max(a.steps,b.steps);
                if (a.what==Lit && b.what==Smoke && span<=7) { under=true; break; }
                if (a.what==Smoke && span<=4) rim=true;
                if (a.what==Lit && b.what==Lip && a.steps==8 && b.steps<=4) wide=true;
                if (a.what==Lit && (b.what==Lit || b.what==Lip) && span<=7) enclosed=true;
            }
            // The end of a fold can sit between two close projections.
            // Demand three independent short rays to lit, overdrawn
            // ground and at least one uncovered witness. At the broad
            // fold require three lit directions and the near clear lip.
            if (under || (rim && clouds>=3 && clear) || (wide && lights>=3 && !enclosed))
                proved.push_back(i);
        }
    }

    // A zero-colour material flag keeps all RGB taps, including those
    // filtered across a translucent smoke edge, exactly as drawn.
    for (auto i:proved)
        out(int(i%width),int(i/width))=rgba(0,MonumentSeam);
}
