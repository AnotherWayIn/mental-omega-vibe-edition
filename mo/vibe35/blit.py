# SPDX-License-Identifier: GPL-3.0-or-later
"""Insert a contiguous-row path into the Mac voxel depth-tested blitter."""

_CLASS = 'class BlitTransXlatAlphaZRead : public Blitter {'
_MARKER = '// Vibe: contiguous voxel scanline.'
_ANCHOR = 'const unsigned short* aLUT = AlphaLightingRemap->Get_Table(alpha_level);'
_FAST = r'''

#if defined(__APPLE__)
			// Vibe: contiguous voxel scanline.
			// Z and alpha scroll independently. The original wrap loop below
			// handles either seam. A row ending exactly at BufferEnd is safe.
			if (sizeof(T)==2 && length>=8 && DepthBuffer && AlphaBuffer) {
				const uintptr_t z=uintptr_t(zb), a=uintptr_t(ap);
				const uintptr_t zend=DepthBuffer->Get_Buffer_End(), aend=AlphaBuffer->Get_Buffer_End();
				const uintptr_t span=uintptr_t(length)*sizeof(*zb);
				if (z<=zend && span<=zend-z && a<=aend && span<=aend-a) {
					auto *out=static_cast<T *>(dest);
					auto *in=static_cast<unsigned char const *>(source);
					int i=0;
					for (;i<=length-8;i+=8) {
						// Composite rectangles contain long transparent margins.
						// memcpy is safe on a clipped, unaligned source row.
						uint64_t block;
						std::memcpy(&block,in+i,sizeof block);
						if (!block) continue;
						for (int j=i;j<i+8;++j) {
							unsigned color=in[j];
							if (color && z_min<zb[j]) out[j]=TranslateTable[color | aLUT[ap[j]]];
						}
					}
					for (;i<length;++i) {
						unsigned color=in[i];
						if (color && z_min<zb[i]) out[i]=TranslateTable[color | aLUT[ap[i]]];
					}
					return;
				}
			}
#endif'''


def transform(s: str) -> str:
    """Keep the original loop as fallback and reject unexpected header layouts."""
    if s.count(_CLASS) != 1:
        raise ValueError("Expected a single depth-tested translation blitter")
    start = s.index(_CLASS)
    end = s.index('virtual void BlitBackward(', start)
    forward = s[start:end]
    if _MARKER in forward:
        if _FAST not in forward:
            raise ValueError("Stale contiguous-row implementation in blitblit.h")
        return s
    for needle in (_ANCHOR, 'if (z_min < *zb++)', 'TranslateTable[color | aLUT[*ap]]',
                   'zb = Blit_Wrap_Z_Buffer(zb);', 'ap = Blit_Wrap_A_Buffer(ap);'):
        if forward.count(needle) != 1:
            raise ValueError(f"Unexpected BlitTransXlatAlphaZRead body, missing {needle}")
    i = s.index(_ANCHOR, start) + len(_ANCHOR)
    return s[:i] + _FAST + s[i:]

