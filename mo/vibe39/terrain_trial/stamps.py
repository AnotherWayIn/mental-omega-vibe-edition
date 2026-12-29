# SPDX-License-Identifier: GPL-3.0-or-later
"""Private ARM64 trial. Material and sprite stamps with uniform visibility."""

ANCHOR='''                    if (!vmaxvq_u16(changed)) continue;
                    auto stamp=[&](int i,uint16x4_t colors'''
ROW='''                const int stop=(span>=8 && (!sprite || painted)) ? span : (span&~7);'''
DIRECT='''                    // A painted frame or absent sprite needs only the new
                    // color and constant tags. No brightness sample, underlay
                    // or destination reads on a fully overwritten packet.
                    const uint64_t lanes=vget_lane_u64(vreinterpret_u64_u8(vshrn_n_u16(changed,8)),0);
                    if (!lanes) continue;
                    if ((!sprite || painted) && lanes==~uint64_t(0)) {
                        auto stampTag=vdupq_n_u32(tag);
                        vst1q_u32(out+x,vorrq_u32(vmovl_u16(vget_low_u16(after)),stampTag));
                        vst1q_u32(out+x+4,vorrq_u32(vmovl_high_u16(after),stampTag));
                        if (refs) {
                            auto entry=vdupq_n_u32(sprite);
                            vst1q_u32(refs+x,entry);
                            vst1q_u32(refs+x+4,entry);
                        }
                        continue;
                    }
                    auto stamp=[&](int i,uint16x4_t colors'''

SPECIAL='''                if (span>=8 && (!sprite || painted)) {
                    // Painted frames and shadows do not sample underlying
                    // terrain or brightness. The last packet can overlap its
                    // predecessor as identical material/actor writes commute.
                    const auto stampTag=vdupq_n_u32(tag);
                    const auto entry=vdupq_n_u32(sprite);
                    int i=0;
                    for (;;) {
                        uint16x8_t c=vld1q_u16(now+i);
                        uint16x8_t active=vmvnq_u16(vceqq_u16(c,vld1q_u16(old+i)));
                        const uint64_t lanes=vget_lane_u64(vreinterpret_u64_u8(vshrn_n_u16(active,8)),0);
                        if (lanes) {
                            auto lo=vorrq_u32(vmovl_u16(vget_low_u16(c)),stampTag);
                            auto hi=vorrq_u32(vmovl_high_u16(c),stampTag);
                            if (lanes==~uint64_t(0)) {
                                vst1q_u32(out+i,lo);
                                vst1q_u32(out+i+4,hi);
                                if (refs) {
                                    vst1q_u32(refs+i,entry);
                                    vst1q_u32(refs+i+4,entry);
                                }
                            } else {
                                auto maskLo=vreinterpretq_u32_s32(vmovl_s16(vreinterpret_s16_u16(vget_low_u16(active))));
                                auto maskHi=vreinterpretq_u32_s32(vmovl_high_s16(vreinterpretq_s16_u16(active)));
                                vst1q_u32(out+i,vbslq_u32(maskLo,lo,vld1q_u32(out+i)));
                                vst1q_u32(out+i+4,vbslq_u32(maskHi,hi,vld1q_u32(out+i+4)));
                                if (refs) {
                                    vst1q_u32(refs+i,vbslq_u32(maskLo,entry,vld1q_u32(refs+i)));
                                    vst1q_u32(refs+i+4,vbslq_u32(maskHi,entry,vld1q_u32(refs+i+4)));
                                }
                            }
                        }
                        if (i==span-8) break;
                        i=std::min(i+8,span-8);
                    }
                    continue;
                }
                const int stop=span&~7;'''

COMPACT='''                if (span>=8 && (!sprite || painted)) {
                    // Already painted sprites and unstamped effects need no
                    // underlay or brightness sum. An overlapping last packet
                    // repeats the same writes, so no clipped tail is needed.
                    const auto kind16=vdupq_n_u16(uint16_t(tag>>16));
                    const auto entry=vdupq_n_u32(sprite);
                    for (int i=0;i<span;i+=8) {
                        i=std::min(i,span-8);
                        const auto c=vld1q_u16(now+i);
                        const auto same=vceqq_u16(c,vld1q_u16(old+i));
                        const auto lanes=vget_lane_u64(vreinterpret_u64_u8(vshrn_n_u16(same,8)),0);
                        if (lanes==~uint64_t(0)) continue;
                        // Little-endian 32-bit stamps have RGB565 in the low
                        // half and the material number in the upper half.
                        const auto lo=vreinterpretq_u32_u16(vzip1q_u16(c,kind16));
                        const auto hi=vreinterpretq_u32_u16(vzip2q_u16(c,kind16));
                        if (!lanes) {
                            vst1q_u32(out+i,lo);
                            vst1q_u32(out+i+4,hi);
                            if (refs) {
                                vst1q_u32(refs+i,entry);
                                vst1q_u32(refs+i+4,entry);
                            }
                        } else {
                            const auto a=vreinterpretq_u32_s32(vmovl_s16(vreinterpret_s16_u16(vget_low_u16(same))));
                            const auto b=vreinterpretq_u32_s32(vmovl_high_s16(vreinterpretq_s16_u16(same)));
                            vst1q_u32(out+i,vbslq_u32(a,vld1q_u32(out+i),lo));
                            vst1q_u32(out+i+4,vbslq_u32(b,vld1q_u32(out+i+4),hi));
                            if (refs) {
                                vst1q_u32(refs+i,vbslq_u32(a,vld1q_u32(refs+i),entry));
                                vst1q_u32(refs+i+4,vbslq_u32(b,vld1q_u32(refs+i+4),entry));
                            }
                        }
                    }
                    continue;
                }
                const int stop=span&~7;'''


def transform(text, variant='compact'):
    anchor='                    uint16x8_t changed=vmvnq_u16(vceqq_u16(before,after));\n'
    assert text.count(anchor+ANCHOR)==1 and text.count(ROW)==1
    if variant=='direct':
        return text.replace(anchor+ANCHOR,anchor+DIRECT)
    if variant=='special':
        return text.replace(ROW,SPECIAL)
    if variant=='compact':
        return text.replace(ROW,COMPACT)
    raise ValueError(variant)
