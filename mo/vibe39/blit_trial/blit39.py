# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional Apple Silicon specialization for the generated Vibe 35 scanline path."""

_MARK = '// Vibe: arm64 visibility packets.'
_CODE = r"""
#if defined(__APPLE__) && defined(__aarch64__)
            // Vibe: arm64 visibility packets.
            if (sizeof(T)==2 && length>0 && DepthBuffer && AlphaBuffer) {
                if (z_min>=65535) return;
                using Byte=unsigned char;
                using Word=unsigned short;
                const auto *in=static_cast<const Byte*>(source);
                auto *out=static_cast<Byte*>(dest);
                const uintptr_t z=uintptr_t(zb), a=uintptr_t(ap), d=uintptr_t(out);
                const uintptr_t ze=DepthBuffer->Get_Buffer_End(), ae=AlphaBuffer->Get_Buffer_End();
                const uintptr_t n=uintptr_t(length)*2;
                if ((z|a|d)&1) {
                    // The fallback uses typed dereferences. Clipped odd-byte rows need
                    // unaligned-safe scalar loads, including across independent seams.
                    uintptr_t zp=z, aptr=a;
                    for (int i=0;i<length;++i) {
                        Word depth,alpha;
                        std::memcpy(&depth,reinterpret_cast<const Byte*>(zp),2);
                        if (depth>z_min && in[i]) {
                            std::memcpy(&alpha,reinterpret_cast<const Byte*>(aptr),2);
                            Word pixel=TranslateTable[in[i]|aLUT[alpha]];
                            std::memcpy(out+2ull*i,&pixel,2);
                        }
                        zp=DepthBuffer->Wrap_Overflow(zp+2);
                        aptr=AlphaBuffer->Wrap_Overflow(aptr+2);
                    }
                    return;
                }
                auto disjoint=[&](uintptr_t p,uintptr_t size) {
                    // A write at d spans n bytes. Overlap needs p-n < d < p+size.
                    // Translate this open interval to one unsigned comparison.
                    return d-p+(n-1) >= size+(n-1);
                };
                if (length>=8 && z<=ze && n<=ze-z && a<=ae && n<=ae-a &&
                    disjoint(uintptr_t(in),uintptr_t(length)) && disjoint(z,n) && disjoint(a,n)) {
                    auto *dst=static_cast<T*>(dest);
                    const T *palette=TranslateTable;
                    uint64_t tail;
                    // A clear tail lets us avoid up to seven scalar tests.
                    std::memcpy(&tail,in+length-8,8);
                    if (!tail) length=(length-1)&~7;
                    int i=0;
                    for (;i<=length-8;i+=8) {
                        uint64_t block;
                        std::memcpy(&block,in+i,8);
                        if (!block) continue;
                        using Colors=Byte __attribute__((ext_vector_type(8)));
                        using Depths=Word __attribute__((ext_vector_type(8)));
                        Colors c;
                        Depths dz;
                        std::memcpy(&c,&block,8);
                        std::memcpy(&dz,zb+i,16);
                        const Colors live=__builtin_convertvector(c!=0,Colors)&
                            (z_min<0 ? Colors(255) : __builtin_convertvector(dz>Word(z_min),Colors));
                        uint64_t packed;
                        std::memcpy(&packed,&live,8);

                        // Each selected byte is 0xff. For a partial packet, keep
                        // its low bit and visit just the active lanes in forward order.
                        const uint64_t bits=packed&0x0101010101010101ULL;
                        if (packed==~0ull) {
                            for (int j=0;j<8;++j)
                                dst[i+j]=palette[Byte(block>>(8*j))|aLUT[ap[i+j]]];
                        } else {
                            for (auto m=bits;m;m&=m-1) {
                                const int shift=__builtin_ctzll(m);
                                const int j=i+(shift>>3);
                                dst[j]=palette[Byte(block>>shift)|aLUT[ap[j]]];
                            }
                        }
                    }
                    for (;i<length;++i)
                        if (in[i] && z_min<zb[i]) dst[i]=palette[in[i]|aLUT[ap[i]]];
                    return;
                }
            }
#endif"""


def transform(s: str) -> str:
    """Run after vibe35/blit.transform. Preserve its fallback on all other targets."""
    import blit
    if _MARK in s:
        if s.count(_CODE)!=1:
            raise ValueError('Stale Apple Silicon scanline specialization')
        return s
    s=blit.transform(s)
    if s.count(blit._FAST)!=1:
        raise ValueError('Expected exactly one Vibe 35 row path')
    return s.replace(blit._FAST,_CODE+'\n#if !defined(__aarch64__)'+blit._FAST+'\n#endif')
