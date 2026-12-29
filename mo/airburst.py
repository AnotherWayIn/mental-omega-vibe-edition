# SPDX-License-Identifier: GPL-3.0-or-later
"""Ares AirburstSpread and Splits from the campaign INI stack."""
from pathlib import Path

from content import fragment

def integrate(change):
    for marker,fn in [('void MO_ResetSupers() {','MO_ResetBursts(); MO_ResetBursts();'),
                      ('void MO_ReadSupers(CCINIClass &ini) {','MO_ReadBursts(CCINIClass &); MO_ReadBursts(ini);')]:
        change('src/super.cpp',marker,marker+'\n    extern void '+fn,
               'rebuild projectile parameters on both fresh launches and save loads.')
    marker='void BulletClass::Detonate(Coord const & coord)'
    change('src/bullet.cpp',marker,fragment('airburst.inc')+marker,
           'read blast radii, splitting and retargeting from standard and mission projectiles.')
    src=Path('vendor/ra2-decomp/src/bullet.cpp').read_text('latin1')
    start=src.index('BulletTypeClass const * btype = weapon->Bullet;',src.index(marker))
    end=src.index('\n\t}\n}',start)
    change('src/bullet.cpp',src[start:end].replace('for (int i = 0;', 'int i = 0; for(;'),r'''MOBurst const *spec=MO_Burst(Class->Name());
        bool split=spec && spec->split;
        double spread=spec?spec->radius:1.5;
        Cell center=(spec && spec->around && TarCom?TarCom->Center_Coord():coord).As_Cell();
        if (!Map.In_Radar(center)) return;
        int emitted=0;
        if (split) {
            for (int burst=0;burst<Class->Cluster;++burst) {
                AbstractClass *dest=MO_SplitTarget(*spec,center,weapon,TarCom,Payback);
                if (dest && MO_Submunition(weapon,dest,Payback,PositionCoord)) ++emitted;
            }
        } else {
            int extent=(int)spread;
            for (int y=-extent;y<=extent;++y) {
                for (int x=-extent;x<=extent;++x) {
                    if (x*x+y*y>spread*spread) continue;
                    Cell tile(center.X+x,center.Y+y);
                    if (!Map.In_Radar(tile)) continue;
                    if (MO_Submunition(weapon,&Map[tile],Payback,PositionCoord)) ++emitted;
                }
            }
        }
        if (getenv("MO_SPREAD_LOG")) fprintf(stderr,"mo-burst f%d %s %s %s %.3g count %d at %d,%d\n",
            Frame,Class->Name(),weapon->Name(),split?"split":"spread",spread,emitted,center.X,center.Y);''',
           'fire one child per covered cell or the configured split count at eligible targets.')
