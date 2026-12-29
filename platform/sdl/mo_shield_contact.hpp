// SPDX-License-Identifier: GPL-3.0-or-later
// Include inside mo_world::Scene. The translucent ground ring is drawn
// before the Tech Protector. Its rear arcs can still own the empty texels
// between the legacy off-centre posts and their replacement silhouettes.
struct ShieldArc {
    // All 50 x 16 source pairs meet the upright posts only between
    // (-29,-57) and (+29,-13), relative to the original map pivot.
    static constexpr int left=-32,top=-58,rows=47;
    unsigned token;
    int x,y;
    std::array<uint64_t,rows> clear{};
};
uint64_t shieldPass=0;
std::vector<ShieldArc> shieldArcs;

// Called from driveWorkshop for the actual PROTEFX, after before() and
// BEFORE the engine writes its ring. Let the effect keep every sample
// over a previous actor, structure, shadow, unknown pixel or shroud.
void rememberShield(unsigned frame) {
    static constexpr int16_t bounds[50][4]={
        {-166,-57,331,167},{-165,-56,330,167},{-165,-56,329,168},{-164,-56,328,169},{-164,-56,327,169},
        {-164,-56,327,170},{-164,-56,327,170},{-164,-56,327,169},{-164,-57,327,170},{-163,-58,327,172},
        {-163,-55,328,167},{-163,-56,328,168},{-163,-56,329,168},{-163,-56,329,168},{-162,-56,329,168},
        {-162,-56,329,168},{-162,-56,329,168},{-162,-56,329,168},{-161,-56,328,168},{-160,-56,327,168},
        {-162,-56,329,168},{-163,-56,330,168},{-164,-56,331,168},{-165,-56,332,168},{-166,-56,333,168},
        {-166,-56,333,168},{-167,-55,334,167},{-167,-55,334,167},{-168,-56,335,168},{-168,-56,335,168},
        {-168,-56,335,168},{-168,-56,335,168},{-168,-56,335,168},{-168,-56,335,168},{-169,-56,336,168},
        {-169,-56,336,168},{-169,-56,336,168},{-168,-56,335,168},{-168,-56,335,168},{-168,-55,336,166},
        {-169,-54,337,164},{-169,-53,338,163},{-169,-54,338,163},{-169,-55,337,164},{-169,-56,337,165},
        {-169,-56,338,165},{-169,-57,339,166},{-169,-57,337,166},{-168,-57,336,167},{-168,-57,335,167},
    };
    if (frame>=50 || site.w!=2 || site.h!=2 || site.flat) return;
    const unsigned id=art.current>>16;
    if (id<mo_art::Sprites::split || id>=art.nextActor || !site.same(owner[id])) return;
    const auto *r=art.record(id,width,height);
    const auto &b=bounds[frame];
    if (r[1]!=mo_art::Sprites::pair(b[2],b[3]) ||
        r[2]!=(255u|(Machinery<<8)|(2u<<17)|(4u<<24))) return;
    const int cx=int16_t(r[0])-worldX-b[0],cy=int16_t(r[0]>>16)-worldY-b[1];
    const int left=cx+ShieldArc::left,top=cy+ShieldArc::top;
    const int xa=std::max(x0,left),xb=std::min(x1,left+64);
    const int ya=std::max(y0,top),yb=std::min(y1,top+ShieldArc::rows);
    if (xa>=xb || ya>=yb) return;
    if (shieldPass!=artRevision) {
        shieldArcs.clear();
        shieldPass=artRevision;
    }
    shieldArcs.push_back({id,cx,cy,{}});
    auto &arc=shieldArcs.back();
    for (int y=ya;y<yb;++y) {
        const auto *under=saved.data()+size_t(y-y0)*(x1-x0);
        uint64_t clear=0;
        for (int x=xa;x<xb;++x) {
            const size_t i=size_t(y)*width+x;
            const uint32_t mark=composite[i];
            if ((mark>>16)-240u>8u || !uint16_t(mark) || uint16_t(mark)!=under[x-x0] ||
                tiles[i]!=mark || art.frame[i] || art.tiles[i] ||
                (!initialPixels.empty() && initialPixels[i]!=uint16_t(mark))) continue;
            clear|=uint64_t(1)<<(x-left);
        }
        arc.clear[y-top]=clear;
    }
}

// Called inside after()'s actual coverage gate, after changed pixels
// received their normal owner. Do not change a single RGB565 pixel.
// Store the native translucent ring as the anti-aliased edge underlay.
void shieldContact(const uint16_t *shape,int step,uint32_t sprite) {
    if (shieldPass!=artRevision || step!=90 || cache || !shape || site.flat) return;
    const unsigned id=sprite>>16;
    if (id<mo_art::Sprites::split || id>=art.nextActor || !site.same(owner[id])) return;
    const auto *body=art.record(id,width,height);
    const unsigned phase=(body[2]>>17)&127;
    static constexpr int heights[]={110,111,112,112,112,113,113,113,113,113,112,112,112,111,110,109};
    if (!phase || phase>16) return;
    const int h=heights[phase-1];
    const unsigned flags=0x80u+2u*(h-109);
    if (body[1]!=mo_art::Sprites::pair(90,h) ||
        body[2]!=(138u|(Machinery<<8)|(phase<<17)|(flags<<24))) return;
    const int cx=int16_t(body[0])-worldX+45,cy=int16_t(body[0]>>16)-worldY+h-51;
    const int left=cx+ShieldArc::left,top=cy+ShieldArc::top;
    for (auto &arc:shieldArcs) {
        if (arc.x!=cx || arc.y!=cy || arc.token>=id || !site.same(owner[arc.token])) continue;
        for (int y=std::max(y0,top);y<std::min(y1,top+ShieldArc::rows);++y) {
            const uint64_t clear=arc.clear[y-top];
            if (!clear) continue;
            auto *ink=shape+size_t(y-y0)*step;
            const auto *under=saved.data()+size_t(y-y0)*(x1-x0);
            auto *now=line(y);
            for (int x=std::max(x0,left);x<std::min(x1,left+64);++x) {
                if (!ink[x-x0] || !(clear&(uint64_t(1)<<(x-left)))) continue;
                const size_t i=size_t(y)*width+x;
                const uint32_t color=now[x];
                if (!color || color!=under[x-x0] || art.frame[i]!=(arc.token<<16) ||
                    composite[i]!=((Machinery<<16)|color) ||
                    (!fittings.empty() && pendingFitting(x,y,composite[i],art.frame[i]))) continue;
                art.frame[i]=sprite|color;
            }
        }
    }
}
