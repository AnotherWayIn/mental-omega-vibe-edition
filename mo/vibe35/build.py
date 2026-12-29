# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the two Vibe Edition apps using the existing Mac build tree."""
from pathlib import Path
import subprocess
from importlib.util import spec_from_file_location, module_from_spec
here=Path(__file__).resolve().parent
spec=spec_from_file_location('stage',here.parent/'retina32/build.py')
stage=module_from_spec(spec)
spec.loader.exec_module(stage)
stage.HERE=here
stage.VERSION='35'
stage.NAME='Mental Omega Vibe Edition.app'
def emit(path, text):
    if not path.exists() or path.read_text()!=text:
        path.write_text(text)


def units(custom, objdir, base=stage.units, scanline=None):
    import blit
    changed=base(custom, objdir)
    # The palette factory is the sole instantiation of this template. Supply
    # its header locally without modifying the verified build 31 include tree.
    source=custom or here/'generated'
    name='gen-yr/units/convert.cpp'
    factory=(source/'units/convert.cpp').read_text()
    needle='#include "blitblit.h"'
    if factory.count(needle)!=1 or 'BlitTransXlatAlphaZRead<' not in factory:
        raise ValueError('Unexpected palette factory')
    emit(objdir/'blitblit.h',(scanline or blit.transform)((source/'hdr/blitblit.h').read_text()))
    emit(objdir/'convert.cpp',factory.replace(needle, '#include <cstring>\n'+needle))
    changed[name]=objdir/'convert.cpp'
    import relight
    for unit in ('light.cpp','ramfile.cpp'):
        dest=objdir/unit
        emit(dest,relight.transform(unit,(source/'units'/unit).read_text()))
        changed['gen-yr/units/'+unit]=dest
    return changed


stage.units=units
if __name__=='__main__':
    # Reuse build 34's unchanged UI assets. Keep the old build untouched.
    for filename in ('structures.png','Interface','reference.log','animations.mof'):
        dest=here/filename
        source=here.parent/'vibe34'/filename
        if not dest.exists() and source.exists():
            subprocess.run(['cp','-cR',source,dest],check=True)
    stage.main()
