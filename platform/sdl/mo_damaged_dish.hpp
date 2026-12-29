// SPDX-License-Identifier: GPL-3.0-or-later
// Inside Scene. The damaged air command starts at phase zero on transition
// and then cycles 8..15 on the same sheet. Pairs n and n+8 have identical
// pivot, footprint and moving geometry. The shadow half starts at 16.
bool registerDamagedDish(const char *clip,unsigned frame) {
    if (!clip || frame>=16 || !site || site.cell!=29 || site.flat || site.w!=3 || site.h!=5 ||
        !art.live || cache || material!=Machinery || std::strcmp(clip,"GAAIRF_CD")) return false;
    const unsigned id=art.current>>16;
    if (id<mo_art::Sprites::split || id>=art.nextActor || !owner[id].same(site)) return false;
    const auto &dye=remap(site);
    if (!site.same(dye.site) || !dye.team || dye.team>0xffffffu) return false;
    auto *r=art.record(id,width,height);
    const unsigned pose=frame&7u;
    const auto &d=mo_art::dishPoses[46+pose];
    if (r[2]!=(255u|(144u<<8)|(3u<<17)) || r[1]!=mo_art::Sprites::pair(d.w,d.h) ||
        (r[3]&65535u)+3u*d.w>4096u || (r[3]>>16)+3u*d.h>12288u ||
        !actuatorBase(r,80+d.x,44+d.y,112,115)) return false;
    // 54..61 select the same eight castings with the damaged grille finish.
    // Preserve both the native animation address and the current coverage.
    if (!mo_art::registerAssembly(r,54u+pose,dye.team)) return false;
    fittingCell=-1;
    return true;
}
