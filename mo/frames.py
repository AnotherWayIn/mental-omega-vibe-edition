# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind exact per-stage SHPs and VXL/HVA parts to the visible draw, on macOS only."""

def integrate(change):
    def add(file, anchor, body, reason, after=False):
        snippet='\n#if defined(__APPLE__)\n'+body+'\n#endif\n'
        change('src/'+file+'.cpp',anchor,anchor+snippet if after else snippet+anchor, reason)
    add('voxlib','int VoxelLibrary::Read_File(FileClass & file, int load_file_palette)\n{',
        '''    extern void MO_RegisterVXL(void const *,char const *);
    MO_RegisterVXL(this,file.File_Name());''',
        'record exact filenames even for numbered charger turrets, barrels, alternative and deployed hulls.',True)
    add('techno','\tif (key != -1) {\n\t\tif (cache != NULL && !Techno_Type_Class()->DisableVoxelCache && !Yr_Hd_Vehicles_Active()) {',
        '''    if (House && (RTTI==RTTI_UNIT || RTTI==RTTI_AIRCRAFT)) {
        extern void MO_VXLState(void const *,char const *,int,int,int,unsigned);
        RGBClass const &mo_rgb=House->RemapColorRGB;
        MO_VXLState(voxeldata.VoxLib,Techno_Type_Class()->Graphic_Name(),frame,
            Techno_Type_Class()->Locomotor.Data1==0x4A582746u ? SecondaryFacing.Current().As_Dir32() : PrimaryFacing.Current().As_Dir32(),
            Techno_Type_Class()->IsTurretEquipped ? SecondaryFacing.Current().As_Dir32() : PrimaryFacing.Current().As_Dir32(),
            (mo_rgb.Get_Red()<<16)|(mo_rgb.Get_Green()<<8)|mo_rgb.Get_Blue());
    }''','track the current HVA stage and both facings before deciding on a voxel cache hit.')
    add('unit','\tif (Class->IsTurretEquipped) {\n\n\t\tPoint2D drawpoint = xdrawpoint;',
        '''    if (House && !tint && !IsDisguised() && !IsIronCurtained() &&
        !IsBeingWarpedOut() && !IsWarpingIn() && Visual_Character()==VISUAL_NORMAL) {
        extern void MO_ShapeState(void const *,char const *,unsigned);
        RGBClass const &mo_rgb=House->RemapColorRGB;
        MO_ShapeState(shapefile,Class->Graphic_Name(),
            (mo_rgb.Get_Red()<<16)|(mo_rgb.Get_Green()<<8)|mo_rgb.Get_Blue());
    }''','associate SHP vehicle bodies and rotating sprite turrets with their on-screen frame numbers.')
