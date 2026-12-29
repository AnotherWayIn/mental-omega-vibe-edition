# SPDX-License-Identifier: GPL-3.0-or-later
"""Attach visible map positions and select the gate and Tempest pictures.

The generated engine files stay intact. The ordinary renderer also builds
without these additions. No pointers to houses or game objects leave Draw_It.
"""
from pathlib import Path
import hashlib
import json

UNITS=('building','cell','anim','techno')
BEGIN='\n#if defined(__APPLE__) // BEGIN VIBE VISIBLE SITE\n'
END='\n#endif // END VIBE VISIBLE SITE\n'
DECLARE='extern void MO_VisibleSite(char const *,int,int,int,int,int);'

def add(text,marker,payload):
    if text.count(marker)!=1:raise ValueError(f'Expected one renderer observation at {marker!r}')
    return text.replace(marker,marker+BEGIN+payload.strip('\n')+END)

def strip(text):
    while BEGIN in text:
        before,after=text.split(BEGIN,1)
        body,after=after.split(END,1)
        if BEGIN in body:raise ValueError('Nested observers')
        text=before+after
    return text

def observe(unit,text):
    if BEGIN in text:raise ValueError('Observer already present')
    original=text
    if unit=='building':
        text=add(text,'#include "shapeset.h"','#include "msanim.h"')
        # A gate has two equal banks, then their two shadow banks. The
        # historical +1 still belongs to Shape_Number() outside Draw_It.
        # Limit the conversion to the six measured 4*N assets, after the
        # simulation has already chosen its stage, and use the same local
        # visual index for drawing the body and its shadow.
        for anchor,shape in (
            ('shapenum += (HealthRatio <= Rule->ConditionYellow ? Class->GateStages + 1 : 0);','gate_shape'),
            ('int shapenum = Shape_Number() < shapefile->Get_Count() / 2 ? Shape_Number() : shapefile->Get_Count() / 2;','shapefile')):
            text=add(text,anchor,f'''
        if (Class->IsGate && BState!=BSTATE_CONSTRUCTION &&
            Mission!=MISSION_CONSTRUCTION && Mission!=MISSION_DECONSTRUCTION &&
            Mission!=MISSION_UNLOAD && HealthRatio<=Rule->ConditionYellow &&
            {shape} && {shape}==Class->ImageData &&
            shapenum>Class->GateStages && shapenum<=2*Class->GateStages &&
            {shape}->Get_Count()==4*Class->GateStages) {{
            const char *mo_gate=Class->IniName;
            if ((Class->GateStages==16 &&
                  (!stricmp(mo_gate,"GAGATE_C") || !stricmp(mo_gate,"GAGATE_D") ||
                   !stricmp(mo_gate,"NAGATE_A") || !stricmp(mo_gate,"NAGATE_B"))) ||
                (Class->GateStages==20 &&
                  (!stricmp(mo_gate,"YAGATE_A") || !stricmp(mo_gate,"YAGATE_B"))))
                --shapenum;
        }}''')
        # The Tempest has an empty four-frame static file. Its registered
        # superweapon ID is distinct from its behaviour ID, so the legacy
        # animation selector can leave the entire building invisible. Use
        # the declared housing in Draw_Extras with the same depth and tint.
        # Draw_It is cached and would freeze even the fully charged loop.
        # This does not allocate any simulation animation objects.
        text=add(text,'if (Map[Center_Coord().As_Cell()].Is_Shrouded()) tint = 0;',r'''
            if (House && Class && !Class->IsInvisibleInGame && !stricmp(Class->IniName,"FAELEV") &&
                !IsFogged && !IsInLimbo && !IsDisguised() &&
                BState!=BSTATE_CONSTRUCTION && Mission!=MISSION_CONSTRUCTION &&
                Mission!=MISSION_DECONSTRUCTION && Mission!=MISSION_UNLOAD &&
                !Map[Center_Coord().As_Cell()].Is_Shrouded() &&
                Class->ImageData && Get_Image_Data()==Class->ImageData && !Anims[BANIM_SUPER_ONE] &&
                !Anims[BANIM_SUPER_TWO] && !Anims[BANIM_SUPER_THREE] && !Anims[BANIM_SUPER_FOUR]) {
                auto *empty=((SHPStruct *)Class->ImageData)->GetData();
                if (empty && empty->Get_Count()==4 &&
                    !empty->GetFrameBounds(0).Width && !empty->GetFrameBounds(1).Width) {
                    const int mo_damage=HealthRatio<=Rule->ConditionYellow;
                    const int index=Class->SuperWeapon;
                    const auto *weapon=index>=0 && index<House->SuperWeapon.Count() ?
                        House->SuperWeapon[index] : nullptr;
                    const bool charged=weapon && weapon->Class &&
                        weapon->Class->Fetch_Heap_ID()==index && weapon->Is_Present() &&
                        weapon->Is_Ready() && IsPoweredOn && IsPowerOnline();
                    auto &part=Class->AnimData[charged ? BANIM_SUPER_THREE : BANIM_SUPER_ONE];
                    const char *id=mo_damage ? part.AnimDamaged : part.Anim;
                    const char *want=charged ? (mo_damage?"FAELEV_CD":"FAELEV_C") :
                                                (mo_damage?"FAELEV_AD":"FAELEV_A");
                    if (id && !stricmp(id,want)) {
                        // Cache only a checked numeric lookup. Campaigns
                        // can reload or reorder the animation definitions.
                        static int hints[4]={-1,-1,-1,-1};
                        int &type=hints[2*int(charged)+mo_damage];
                        if (type<0 || type>=AnimTypes.Count() || !AnimTypes[type] ||
                            stricmp(AnimTypes[type]->IniName,id)) type=AnimTypeClass::From_Name(id);
                        auto *pic=type>=0 && type<AnimTypes.Count() && AnimTypes[type] ?
                            (SHPStruct *)AnimTypes[type]->ImageData : nullptr;
                        auto *data=pic ? pic->GetData() : nullptr;
                        int stage=charged ? 4+int(unsigned(Frame)/3%36) : mo_damage;
                        if (data && data->Get_Count()==(charged ? 82 : 4) &&
                            data->GetFrameBounds(stage).Width>0 && data->GetFrameBounds(stage).Height>0) {
                            extern void MO_SpritePose(int,const char *,int,int,int,unsigned);
                            extern int MO_WorldKind(int,char const *,int);
                            extern void MO_VisibleSite(char const *,int,int,int,int,int);
                            const int prior=MO_WorldKind(1,NULL,0);
                            const int w=Class->Width(),h=Class->Height(false);
                            MO_VisibleSite(Class->IniName,PositionCell.X,PositionCell.Y,PositionCoord.Z,w,h);
                            MO_SpritePose(0,NULL,0,0,0,0);
                            if (!charged && !tint && !IsIronCurtained() &&
                                !IsBeingWarpedOut() && !IsWarpingIn() && Visual_Character()==VISUAL_NORMAL) {
                                auto const &rgb=House->RemapColorRGB;
                                unsigned team=(rgb.Get_Red()<<16)|(rgb.Get_Green()<<8)|rgb.Get_Blue();
                                MO_SpritePose(1,Class->IniName,0,mo_damage,stage,team);
                            }
                            // Foreground anims compare depth, with no permanent
                            // building depth write or static building Z shape.
                            Techno_Draw_Object((ShapeSet const *)pic,stage,xy,rect,DIR_N,256,
                                part.ZAdjust-TacticalMap->Z_Lepton_To_Pixel(Height),ZGRAD_90DEG,false,
                                Map[cell].Brightness+Class->ExtraLight,tint);

                            MO_SpritePose(0,NULL,0,0,0,0);
                            MO_WorldKind(prior,NULL,0);
                        }
                    }
                }
            }''')
        text=add(text,'int mo_previous=MO_WorldKind(1,NULL,0);',f'''
                {DECLARE}
                if (Class && !IsFogged)
                    MO_VisibleSite(Class->IniName,PositionCell.X,PositionCell.Y,PositionCoord.Z,Class->Width(),Class->Height(false));''')
        text=add(text,'mo_prior=MO_WorldKind(80,NULL,0);',f'''
                {DECLARE}
                if (!IsFogged) MO_VisibleSite(mo_id,PositionCell.X,PositionCell.Y,PositionCoord.Z,1,1);''')
    elif unit=='techno':
        # Capture the two live axes before either RLE or direct rendering.
        # Use the actual VXL and physical HVA frame, even when the two
        # parts of a Grand Cannon swap draw order. No cache key changes.
        text=add(text,'MO_VXLState(voxeldata.VoxLib,Techno_Type_Class()->Graphic_Name(),frame,\n'
            '            Techno_Type_Class()->Locomotor.Data1==0x4A582746u ? SecondaryFacing.Current().As_Dir32() : PrimaryFacing.Current().As_Dir32(),\n'
            '            Techno_Type_Class()->IsTurretEquipped ? SecondaryFacing.Current().As_Dir32() : PrimaryFacing.Current().As_Dir32(),\n'
            '            (mo_rgb.Get_Red()<<16)|(mo_rgb.Get_Green()<<8)|mo_rgb.Get_Blue());\n    }\n#endif',r'''
    extern void MO_FixedHead(const void *,unsigned,unsigned,unsigned,unsigned,unsigned,unsigned);
    struct MOScopedHead {
        bool armed;
        ~MOScopedHead() {
            if (armed) MO_FixedHead(NULL,0,0,0,0,0,0);
        }
    } mo_head={false};
    if (RTTI==RTTI_BUILDING && House && voxeldata.VoxLib && voxeldata.MotLib && frame>=0) {
        auto *b=(BuildingClass const *)this;
        if (b->Class && b->Class->IsTurretAnimAVoxel && !b->IsInLimbo && !b->IsFogged) {
            char const *id=b->Class->IniName;
            unsigned slot=!stricmp(id,"GTGCAN") ? 39 : !stricmp(id,"NASAM") ? 28 :
                           !stricmp(id,"YAGGUN") ? 91 : 0;
            unsigned layer=&voxeldata==&b->Class->AuxVoxel ? 1 :
                           &voxeldata==&b->Class->AuxVoxel2 ? 2 : 0;
            if (slot && layer) {
                RGBClass const &rgb=House->RemapColorRGB;
                MO_FixedHead(voxeldata.VoxLib,slot,layer,frame,PrimaryFacing.Current().As_Dir32(),
                    BarrelPitch.Current().As_Dir32(),(rgb.Get_Red()<<16)|(rgb.Get_Green()<<8)|rgb.Get_Blue());
                mo_head.armed=true;
            }
        }
    }''')
        # Only the three building mounts use this pass. Their actual voxel
        # raster already has the correct pitch, yaw, recoil and team paint.
        # Keep it, in both the freshly rendered and cached RLE paths.
        for area in ('region.Point.X+point.X,region.Point.Y+point.Y,region.Bounds.Width,region.Bounds.Height',
                     'entry.X+point.X,entry.Y+point.Y,entry.Width,entry.Height'):
            text=add(text,'cliprect.Width,cliprect.Height,'+area+',false);\n        }',f'''
        if (RTTI==RTTI_BUILDING && LogicalSurface!=EightBitSurface &&
            !(flags & (SHAPE_DARKEN|SHAPE_PREDATOR|SHAPE_TRANSLUCENT75|SHAPE_ALPHA_BLEND)) &&
            !tint && !IsDisguised() && !IsIronCurtained() &&
            !IsBeingWarpedOut() && !IsWarpingIn() && Visual_Character()==VISUAL_NORMAL &&
            Mission!=MISSION_CONSTRUCTION && Mission!=MISSION_DECONSTRUCTION) {{
            auto *b=(BuildingClass const *)this;
            if (b->Class && b->Class->IsTurretAnimAVoxel && !b->IsFogged && !b->IsInLimbo &&
                !Map[Center_Coord().As_Cell()].Is_Shrouded()) {{
                const char *id=b->Class->IniName;
                if (!stricmp(id,"GTGCAN") || !stricmp(id,"NASAM") || !stricmp(id,"YAGGUN")) {{
                    {DECLARE}
                    mo_vehicle_prior=MO_WorldKind(144|512,NULL,0);
                    MO_VisibleSite(id,b->PositionCell.X,b->PositionCell.Y,b->PositionCoord.Z,
                        b->Class->Width(),b->Class->Height(false));
                    mo_vehicle_track=MO_WorldBefore(LogicalSurface,cliprect.X,cliprect.Y,
                        cliprect.Width,cliprect.Height,{area},false);
                }}
            }}
        }}''')
    elif unit=='cell':
        text=add(text,'mo_prior=MO_WorldKind(80,NULL,0);',f'''
            {DECLARE}
            MO_VisibleSite(mo_id,CellID.X,CellID.Y,Get_Height(),1,1);''')
    elif unit=='anim':
        # Attach by pointer equality within the engine. Two copies of the same
        # refinery can draw the very same clip in the same screen rectangle.
        text=add(text,'if (IsBuildingAnim) {\n\t\t\t\tBuildingClass * building = Map[Center_Coord()].Cell_Building();',r'''
                BuildingClass const *mo_source = nullptr;
                if (mo_effectVisible) {
                    auto owns = [this](BuildingClass const *b) {
                        if (!b || b->IsInLimbo || b->IsFogged || !b->Class) return false;
                        for (auto *part : b->Anims) if (part==this) return true;
                        return false;
                    };
                    if (owns(building)) mo_source=building;
                    else {
                        // A displaced light or a tower can be over a neighbour.
                        // Only choose an instance that owns this exact animation.
                        for (int k=0;k<Buildings.Count();++k) {
                            if (owns(Buildings[k])) {mo_source=Buildings[k];break;}
                        }
                    }
                    if (mo_source && !mo_source->IsDisguised() &&
                        !Map[Cell(Center_Coord())].Is_Shrouded()) {
                        extern void MO_VisibleSite(char const *,int,int,int,int,int);
                        auto *type=mo_source->Class;
                        MO_VisibleSite(type->IniName,mo_source->PositionCell.X,mo_source->PositionCell.Y,
                            mo_source->PositionCoord.Z,type->Width(),type->Height(false));
                        // The Tech Protector can have an empty base. Its animation
                        // is the only drawing with a known house on this pass.
                        // Read the exact pointer owner, never the nearest structure.
                        if (!stricmp(type->IniName,"CASHLD")) {
                            extern void MO_ProtectorPaint(unsigned);
                            unsigned paint=0;
                            if (mo_source->House && !mo_source->IsIronCurtained() &&
                                !mo_source->IsBeingWarpedOut() && !mo_source->IsWarpingIn() &&
                                mo_source->Visual_Character()==VISUAL_NORMAL) {
                                RGBClass const &rgb=mo_source->House->RemapColorRGB;
                                paint=(rgb.Get_Red()<<16)|(rgb.Get_Green()<<8)|rgb.Get_Blue();
                            }
                            MO_ProtectorPaint(paint);
                        }
                    }
                }''')
    else: raise ValueError(unit)
    assert strip(text)==original
    return text

def prepare(selected,source,objdir):
    folder=objdir/'sites'
    folder.mkdir(exist_ok=True)
    marker={}
    for unit in UNITS:
        key=f'gen-yr/units/{unit}.cpp'
        path=selected.get(key,source/'units'/f'{unit}.cpp')
        original=path.read_text()
        candidate=observe(unit,original)
        target=folder/path.name
        if not target.exists() or target.read_text()!=candidate:target.write_text(candidate)
        selected[key]=target
        marker[unit]=[hashlib.sha256(t.encode()).hexdigest() for t in [original,candidate]]
    (folder/'sites.json').write_text(json.dumps(marker,indent=2)+'\n')
