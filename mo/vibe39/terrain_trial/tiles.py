# SPDX-License-Identifier: GPL-3.0-or-later
"""Private trial for ordinary, non-wrapped RGB565 diamond spans only.

Check a whole row of material tags once and index the existing buffers locally.
Cliffs, fog, depth-only passes, wrapped rows and out-of-range marks stay on
the renderer's exact existing paths. Every pixel keeps its depth predicate.
"""
from hashlib import sha256


SPANS = {
    'start': '9b456d926a2704f7f055e9f5b8fd9d592f8f580e1b755bc8ac1633135cdceb97',
    'startcol': '613ad7c59d1fbd593fb2fad9a0a3b70239c38e99dbfbc4a6b6a313771c8acb6e',
}


def span(text, which):
    anchor='IsoDrawData.AlphaPtr = IsoDrawData.AlphaPtr + '+which+';'
    candidates=[]
    cursor=0
    while (k:=text.find(anchor, cursor))>=0:
        cursor=k+len(anchor)
        end=text.index('IsoDrawData.DestPtr = (unsigned short *)((char *)IsoDrawData.RowDest',cursor)
        source=text[cursor:end].strip()
        if sha256(' '.join(source.split()).encode()).hexdigest()==SPANS[which]:
            candidates.append(source)
    if len(candidates)!=1 or text.count(candidates[0])!=1:
        raise ValueError('expected one audited non-wrapped diamond span for '+which)
    return candidates[0]


def replace_span(source, depth):
    loop=source.split(';',1)[1].strip()
    return '''int run = *IsoDrawData.RowRunLength;
#if defined(__APPLE__)
    const int markX = mo_marks ? lock_x + int(IsoDrawData.DestPtr-mo_origin) - row*mo_pitch : 0;
    const int markY = lock_y + row;
    if (mo_marks && run > 0 && markX >= 0 && markX <= mo_w-run && (unsigned)markY < (unsigned)mo_h) {
        auto *marks = mo_marks + markY*mo_w + markX;
        auto *out = IsoDrawData.DestPtr;
        const auto *source = IsoDrawData.SrcPixel;
        const auto *alpha = IsoDrawData.AlphaPtr;
        const auto *light = IsoDrawData.LightRemap;
        const auto *colors = IsoDrawData.PixelTranslate;''' + ('''
        const auto *zsource = IsoDrawData.SrcDepth;
        auto *z = IsoDrawData.DepthPtr;
        const unsigned base = IsoDrawData.BaseDepth;''' if depth else '') + '''
        #pragma clang loop unroll_count(4)
        for (int i = 0; i < run; ++i) {''' + ('''
            const unsigned short depth = (unsigned short)(base + zsource[i]);
            if (z[i] < depth) continue;
            z[i] = depth;''' if depth else '') + '''
            const unsigned short rgb = colors[source[i] | light[alpha[i]]];
            out[i] = rgb;
            marks[i] = mo_tag | rgb;
        }
        IsoDrawData.DestPtr += run;
        IsoDrawData.SrcPixel += run;
        IsoDrawData.AlphaPtr += run;''' + ('''
        IsoDrawData.SrcDepth += run;
        IsoDrawData.DepthPtr += run;''' if depth else '') + '''
        run = 0;
    } else
#endif
    {''' + loop + '''
    }'''


def transform(text):
    for which in SPANS:
        block=span(text,which)
        text=text.replace(block,replace_span(block,which=='start'))
    return text


def instrument(generated, commands, project, obj):
    key='gen-yr/units/isotype.cpp'
    source=generated.get(key,project/'build/mac'/key)
    target=obj/'terrain_trial/isotype.cpp'
    text=transform(source.read_text())
    target.parent.mkdir(exist_ok=True,parents=True)
    if not target.is_file() or target.read_text()!=text:
        target.write_text(text)
    generated[key]=target
