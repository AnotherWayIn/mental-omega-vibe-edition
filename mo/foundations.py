# SPDX-License-Identifier: GPL-3.0-or-later
"""Build native occupancy and exit lists from the private edition's art registry."""
from pathlib import Path
import re
here=Path(__file__).resolve().parent

def definitions():
    data=(here/'Game/artmd.ini').read_text('latin1')
    for key,body in re.findall(r'^\[([\w.]+)\][ \t]*\n(.*?)(?=^\[|\Z)',data,re.S|re.M):
        if not re.search(r'^Foundation\s*=\s*Custom\b',body,re.M|re.I):continue
        values={k.lower():v.split(';')[0].strip() for k,v in re.findall(r'^([\w.]+)[ \t]*=[ \t]*(.*)$',body,re.M)}
        w,h=[int(values['foundation.'+d]) for d in 'xy']
        def coords(prefix):
            count=sum(bool(re.fullmatch(prefix+r'\.\d+',k)) for k in values)
            return [tuple(map(int,values[prefix+'.'+str(i)].split(','))) for i in range(count)]
        occ=coords('foundation')
        edge=coords('foundationoutline')
        if not (len(set(occ))==len(occ) and 0<len(occ)<=120 and
                len(edge)==int(values['foundationoutline.length']) and 0<len(edge)<=50 and
                0<w<=16 and 0<h<=16 and all(0<=x<w and 0<=y<h for x,y in occ) and
                all(-1<=x<=w and -1<=y<=h for x,y in edge)):
            raise ValueError('Unsupported custom foundation '+key)
        yield key,w,h,occ,edge

def integrate(change):
    defs=list(definitions())
    if len(defs)!=79:raise ValueError('Incomplete custom foundation registry')
    def enc(points):
        return '{'+','.join(str(i) for pt in points for i in pt)+'}'
    rows=['{"%s",%d,%d,%d,%d,%s,%s}'%(k,w,h,len(occ),len(edge),enc(occ),enc(edge)) for k,w,h,occ,edge in defs]
    code=(here/'foundations.inc').read_text().replace('/* MO_TABLE */',',\n'.join(rows))
    def patch(old,new,why):
        change('src/builtype.cpp',old,new,why)
    marker='Cell const * BuildingTypeClass::Occupy_List(bool placement) const'
    patch(marker,code+'\n'+marker,'bind the supplied custom building foundations without changing serialized object sizes.')
    for gap,load in [('\t\t','false'),('\t','true')]:
        marker='OccupyList = OccupyLists[Size];\n'+gap+'ExitList = ExitLists[Size];'
        patch(marker,marker+'\n'+gap+'MO_BindFootprint(this,'+load+');','recover the occupancy and outline after loading art or restoring a building type.')
    patch('return(SizeWidth[Size]);','auto fp=MO_Footprint(this); return fp ? fp->w : SizeWidth[Size];','use the custom footprint width.')
    patch('return(SizeHeight[Size] +','auto fp=MO_Footprint(this); return((fp ? fp->h : SizeHeight[Size]) +','use the custom height including the optional bib.')
    patch('SizeWidth[Size] << 8, SizeHeight[Size] << 8','Width() << 8, Height(false) << 8','use true footprint dimensions in geometry.')
    patch('SizeWidth[Size] == 1 && SizeHeight[Size] == 1','Width() == 1 && Height(false) == 1','check the actual undeployment footprint.')
    patch('BSizeType size = Size;','if (MO_Footprint(this)) return ExitList;\n    BSizeType size = Size;','let workers and passengers use custom building exits.')
    for n in (50,120):
        change('src/display.cpp','static Cell _list[%d];'%n,'static Cell _list[121];',
               'reserve a terminator after the largest custom placement foundation.')
    change('src/radar.cpp','return(Foundation[btype->Size]);',(here/'radar_footprint.inc').read_text(),'draw custom structures at the correct scale on the radar.')
    marker='bool moLoaded = Get_All(stream, false);'
    change('src/saveload.cpp',marker,'''extern bool MO_LegacyFootprints;
    IStreamPtr moSavedShapes;
    HRESULT moFound=storage->OpenStream(L"MO Foundations",0,STGM_SHARE_EXCLUSIVE,0,&moSavedShapes);
    MO_LegacyFootprints=(moFound==STG_E_FILENOTFOUND);
    if (!MO_LegacyFootprints) {
        unsigned version=0;
        if (FAILED(moFound) || moSavedShapes->Read(&version,4,NULL)!=S_OK || version!=1) return false;
    }
    '''+marker,'preserve occupied cells in saves made before custom foundations.')
    marker='if (!result || !MO_RouteState(storage,true)) return false;'
    change('src/saveload.cpp',marker,marker+'''
    extern bool MO_LegacyFootprints;
    if (!MO_LegacyFootprints) {
        IStreamPtr shapes;
        unsigned version=1;
        if (FAILED(storage->CreateStream(L"MO Foundations",STGM_CREATE|STGM_READWRITE|STGM_SHARE_EXCLUSIVE,0,0,&shapes)) ||
            shapes->Write(&version,4,NULL)!=S_OK) return false;
    }''','record the custom foundation revision for subsequent restores.')
