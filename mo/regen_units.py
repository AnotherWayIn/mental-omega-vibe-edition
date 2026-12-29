# SPDX-License-Identifier: GPL-3.0-or-later
"""Recreate individual generated C++ units for local incremental tests. Run from NativeRetail."""
from pathlib import Path
import sys
sys.path.insert(0, 'yr/tools')
import yr_units as yr
fixes = yr.load_fixups()
members = yr.member_aliases()
for stem in sys.argv[1:]:
    name=stem+'.cpp'
    base=yr.TREE/'src'/name
    target=Path('build/mac/gen-yr/units')/name
    assert base.is_file() and target.is_file()
    src=yr.apply_fixups('src/'+name,yr.read(base),fixes)
    for row in fixes:
        if row['file'].lower()=='src/'+name and row['rx'] is not None and not row['hits']:
            raise ValueError(row.get('old',row['file']))
    yr.emit(target,'#line 1 "vendor/ra2-decomp/src/%s"\n'%name+yr.native_units.port(src)+yr.member_alias_text(members.get(name,[])))
