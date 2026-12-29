// SPDX-License-Identifier: GPL-3.0-or-later
// Included inside Scene. The active drawing repeats the whole lower head
// and both step lights. Feed the observed phase to the painted sockets.
void driveBarracks(const char *clip,unsigned frame) {
    const unsigned id=art.current>>16;
    if (!site || site.flat || site.cell!=75 || cache || !clip || frame>=16 ||
        material!=Machinery || id<mo_art::Sprites::split || id>=art.nextActor ||
        !site.same(owner[id]) || !site.same(remap(site).site)) return;
    const bool hit=frame>=8;
    if (std::strcmp(clip,hit ? "YABRCK_AD":"YABRCK_A")) return;
    const auto *r=art.record(id,width,height);
    const unsigned zoom=(r[2]>>17)&127u;
    const unsigned h=hit ? 71u : frame ? 72u : 142u;
    if (r[1]!=mo_art::Sprites::pair(105,h) || (r[2]&0xff01ffffu)!=(255u|(Machinery<<8)) ||
        zoom<2 || zoom>4 || (r[3]&65535u)+105u*zoom>4096u ||
        (r[3]>>16)+h*zoom>12288u || (hit && !silhouettes.hasDamage(75,136,133))) return;
    // Native body pivots are (-91,-87) and (-91,-67). The damaged
    // draw ends four rows before the bottom of the 136x137 source.
    // keepPaintedBody proves the same visible owner, pivot, dimensions,
    // condition and saved colour before committing a motion to the base.
    if (hit) damagedPart={136,133,12,50,1};
    else damagedPart={120,147,12,frame ? 70 : 0,0};
    fittingCell=75;
    registeredPart=true;
    driveFrame=1u+(frame&7u);
}
