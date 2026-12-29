# SPDX-License-Identifier: GPL-3.0-or-later
"""Presentation data only. Feed the native renderer from the engine's final layout."""
def integrate(change):
    def hook(file,needle,new):
        change('src/'+file+'.cpp',needle,new,'pass visible '+file+' geometry to the Retina renderer.')
    key='if (data->image == NULL && data->text) {'
    hook('ownrdraw',key,'''#if defined(__APPLE__)
        extern void MO_ButtonFace(void *,const void *,int);
        MO_ButtonFace((void*)window,data->image ? NULL : data->text,state & 1);
#endif
        '''+key)
    key='DrawWideText(AlternateSurface, data->text, (LTRBStruct *)&text_rect, data->Font, color, draw_flags, data->StaticTextFlags, 0, data->StaticTextRevealCount, data->StaticColorAdjust);'
    hook('ownrdraw',key,'''#if defined(__APPLE__)
                extern void MO_ButtonFace(void *,const void *,int);
                if (GetWindowLongA(window,GWL_ID)==1684) MO_ButtonFace((void*)window,data->text,2);
#endif
                '''+key)
    key='int rows = Map.Max_Visible() + (IsScrolling ? 1 : 0);'
    hook('sidebar',key,key+'''
#if defined(__APPLE__)
            extern void MO_Cards(int,int,int);
            MO_Cards(ID,rows,IsScrolling || PlayerPtr==DAT_00AC1198);
#endif''')
    key='Rect rect(0, 0, x + 60, y + 48);'
    hook('sidebar',key,'''#if defined(__APPLE__)
                    extern void MO_Card(int,int,int,const void *,int);
                    bool moHeld = production && !completed &&
                        ((factory && !factory->Is_Building()) || (obj && Buildables[index].unknown_10==2));
                    MO_Card(row*2+col,x,y,name,(darken?1:0)|(hover?2:0)|(production?4:0)|(completed?8:0)|(moHeld?16:0));
#endif
                    '''+key)
    key='int slot = 0; for(; slot < 25; slot++) {'
    key2='int tile = 0; for(; tile < DAT_00B0F9E4; tile++) {'
    hook('tab',key2,'''#if defined(__APPLE__)
                extern void MO_Command(int,int,int,int,int);
                int moCommands[]={DAT_00B0CD24,DAT_00B0CB3C,DAT_00B0C1B8,DAT_00B0CB20,DAT_00B0CB68,
                    DAT_00B0CC1C,DAT_00B0CB6C,DAT_00B0CC20,DAT_00B0CC28,DAT_00B0CD28,DAT_00B0CB38};
                for (int mi=0;mi<11;++mi) {
                    ShapeButtonClass *b=Get_Button(moCommands[mi]);
                    if (b && b->Get_Shape_Data()) MO_Command(mi,b->X,b->Y,b->Width,b->Height);
                }
#endif
                '''+key2)
    key='Draw_Credits_Tab();\n\t\tCredits.Graphic_Logic(true);'
    hook('tab',key,key+'''
#if defined(__APPLE__)
        extern void MO_Thumb(bool,int);
        MO_Thumb(ThumbActive,Credits.Current);
#endif''')
    for file,needle in [('unit','mo_vehicle_prior=MO_WorldKind(Class->IsVoxel ? 112 : 120,(char const *)Class->IniName,0);'),
                        ('techno','mo_vehicle_prior=MO_WorldKind(RTTI==RTTI_AIRCRAFT ? 128 : 112,(char const *)Techno_Type_Class()->IniName,0);')]:
        hook(file,needle,needle+'''
            extern void MO_Tread(const void *);
            MO_Tread(this);''')
    # Changes to another category need not redraw the active production strip.
    key='Column[ActiveTabIndex].Draw_It(IsForceCompleteRedraw);'
    hook('sidebar',key,'''#if defined(__APPLE__)
        extern void MO_Tabs(int,int,int);
        int available=0, flash=0;
        for (int i=0;i<STRIPS;i++) {
            if (TabButtons[i].Is_Enabled() && Column[i].BuildableCount>0) {
                available|=1<<i;
                if (TabButtons[i].IsFlashOn()) flash|=1<<i;
            }
        }
        MO_Tabs(ActiveTabIndex,available,flash);
#endif
        '''+key)
    # Idle icons can change eligibility during a partial repaint. Publish
    # their state before the existing !redraw guard skips the pixel work.
    key='if (!complete) {\n'+'\t'*12+'continue;\n'+'\t'*11+'}'
    hook('sidebar',key,'#if !defined(__APPLE__)\n'+key+'\n#endif')
    # A scripted reinforcement, capture or power change can affect a visible
    # item without changing the list or its queue. Repaint only on a change.
    key='if (AllowedToDraw && PlayerPtr == DAT_00AC1198) {'
    hook('sidebar',key,'''#if defined(__APPLE__)
    if (!redraw && AllowedToDraw && !IsScrolling && ID==Map.ActiveTabIndex &&
        PlayerPtr && PlayerPtr!=DAT_00AC1198 && (Frame&3)==0) {
        extern int MO_LockedCards(int,int);
        int visible=Map.Max_Visible()*2;
        bool busy=false;
        for (int k=0;k<BuildableCount && building_tab;++k)
            if (Buildables[k].unknown_10==1 || Buildables[k].unknown_10==2) {busy=true;break;}
        for (int slot=0;slot<visible && slot+2*TopIndex<BuildableCount;++slot) {
            int previous=MO_LockedCards(ID,slot);
            if (previous<0) continue;
            auto const &item=Buildables[slot+2*TopIndex];
            if (item.Factory || item.unknown_10 || item.BuildableType==RTTI_SPECIAL) continue;
            auto const *tech=Fetch_Techno_Type(item.BuildableType,item.BuildableID);
            if (!tech) continue;
            bool locked=(busy && tech->Fetch_RTTI()==RTTI_BUILDINGTYPE) ||
                !tech->Who_Can_Build_Me(true,true,true,PlayerPtr) ||
                PlayerPtr->Can_Build(tech,false,false)==-1 || PlayerPtr->FUN_0050B370(tech);
            if (locked!=previous) {redraw=true;break;}
        }
    }
#endif
    '''+key)
