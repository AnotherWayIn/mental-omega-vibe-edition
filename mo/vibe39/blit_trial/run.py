# SPDX-License-Identifier: GPL-3.0-or-later
"""Differential test the candidate against both in-tree implementations. No game process."""
import sys, subprocess, tempfile
from pathlib import Path
sys.dont_write_bytecode = True
here=Path(__file__).resolve().parent
vibe35=here.parents[1]/'vibe35'
sys.path.insert(0,str(vibe35))
import blit,blit39
def body(text):
    start=text.index('{',text.index('virtual void BlitForward(',text.index(blit._CLASS)))
    return text[start:text.index('virtual void BlitBackward(',start)]
original=(here.parent/'generated/hdr/blitblit.h').read_text()
shipping=blit.transform(original)
candidate=blit39.transform(shipping)
assert blit39.transform(original)==blit39.transform(candidate)==candidate
assert body((here.parent/'objects/blitblit.h').read_text()) in (body(shipping),body(candidate))
assert original.replace(body(original),body(candidate),1)==candidate
src=(vibe35/'blittest.cpp').read_text()
src=src[:src.index('static void timing(')]
sig=next(line for line in src.splitlines() if 'void before(' in line)
src=src.replace(sig,sig+'\n'+sig.replace('before(','current(').replace('/* BEFORE */','/* SHIPPING */'))
for tok,head in [('BEFORE',original),('AFTER',candidate),('SHIPPING',shipping)]:
    src=src.replace('/* '+tok+' */',body(head))
src+=(here/'extra.cpp').read_text()
# The real palette is a pointer. A built-in array would hide costs of
# potential pointer aliasing under the app's -fno-strict-aliasing flag.
src=src.replace('T TranslateTable[65536];',
                'T storage[65536]; const T *TranslateTable=storage;')
src=src.replace('auto &v:h.TranslateTable','auto &v:h.storage')
src=src.replace('Harness<U16> small=h;','Harness<U16> small=h; small.TranslateTable=small.storage;')
src=src.replace('auto& c:small.TranslateTable','auto& c:small.storage')
for mode in sys.argv[1:] or ['sanitize','bench']:
    assert mode in ['sanitize','bench']
    with tempfile.TemporaryDirectory(dir=here,prefix='bench.') as tmp:
        exe=Path(tmp)/'rows'
        flags=['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all'] if mode=='sanitize' else ['-O3']
        subprocess.run(['clang++','-std=c++17','-Wall','-Wextra','-Werror','-fno-strict-aliasing','-fwrapv',*flags,'-x','c++','-','-o',exe],input=src,text=True,check=True)
        subprocess.run([exe,mode],check=True)
