// SPDX-License-Identifier: GPL-3.0-or-later
// Included in Scene. These original actors carry both a roof and a moving
// mechanism. Hand their measured clock to the damaged roof only. Keep the
// powered lights, upgrades and the furnace's other operating layers separate.
bool registerDamagedFurnace(const char *clip,unsigned frame) {
    if (!clip || frame>=32 || !art.live || cache || !site || site.flat ||
        material!=Machinery || site.w!=3 || (site.cell!=109 && site.cell!=112)) return false;
    const bool cyber=site.cell==109;
    if (site.h!=(cyber?4:3) || std::strcmp(clip,cyber?"FACYBR_C":"FABLST_AD")) return false;
    const unsigned id=art.current>>16;
    if (id<mo_art::Sprites::split || id>=art.nextActor || !site.same(owner[id])) return false;
    const auto &dye=remap(site);
    if (!site.same(dye.site) || !dye.team || dye.team>0xffffffu) return false;
    // The scanner rises by three rows twice during its 32-stage loop.
    // Both islands keep the same bottom anchor, including the motor.
    static constexpr int heights[]={81,81,81,81,80,80,79,79,78,79,79,80,80,81,81,81};
    const int w=cyber?107:49,h=cyber?heights[frame&15u]:42;
    const unsigned zoom=cyber?2u:3u;
    const auto *r=art.record(id,width,height);
    if (r[1]!=mo_art::Sprites::pair(w,h) || r[2]!=(0x90ffu|(zoom<<17)) ||
        (r[3]&65535u)+zoom*w>4096u || (r[3]>>16)+zoom*h>12288u) return false;
    const DamageFit fit=cyber ? DamageFit{181,114,66,52-h}:DamageFit{135,85,22,-21};
    if (!actuatorBase(r,fit.x,fit.y,fit.w,fit.h)) return false;
    damagedPart=fit;
    fittingCell=site.cell;
    registeredPart=true;
    driveFrame=frame+1;
    return true;
}

// Some lit tiles at the far edge still carry the former wall's spare key.
// This is a ground colour, never a request to redraw the earlier wall.
// Accept only a cached tile that still has the same owner, RGB and pivot.
// The active roof, its clip and its damage state have already matched.
bool furnaceFloor(size_t p,unsigned matched,unsigned tag) {
    if ((fittingCell!=109 && fittingCell!=112) || !damagedPart || !registeredPart ||
        !driveFrame || driveFrame>32 || !matched || matched>=art.nextBase ||
        tag<240 || tag>248 || !site.same(owner[matched]) || site.cell!=fittingCell ||
        p>=initialPixels.size() || !initialPixels[p] || tiles[p]!=composite[p] ||
        (tiles[p]>>16)!=tag || uint16_t(tiles[p])!=initialPixels[p] ||
        art.frame[p]!=art.tiles[p] || uint16_t(art.frame[p])!=initialPixels[p]) return false;
    const unsigned prior=(art.frame[p]>>16)&4095u;
    if (!prior || prior>=art.nextBase || !site.same(owner[prior])) return false;
    auto *body=art.record(matched,width,height);
    auto *old=art.record(prior,width,height);
    if ((body[2]&0xff00ffffu)!=(0x01002000u|site.cell) ||
        body[1]!=mo_art::Sprites::pair(damagedPart.w,damagedPart.h) ||
        (prior!=matched && (fittingCell!=109 || old[2]!=(0x2000u|site.cell)))) return false;
    // The former Cyberkernel was three pixels wider to the west.
    int extra=fittingCell==109 && prior!=matched ? 3 : 0;
    return old[1]==mo_art::Sprites::pair(damagedPart.w+extra,damagedPart.h) &&
        int16_t(old[0])+extra==int16_t(body[0]) && int16_t(old[0]>>16)==int16_t(body[0]>>16) &&
        contains(old,int(p%width)+worldX,int(p/width)+worldY);
}
