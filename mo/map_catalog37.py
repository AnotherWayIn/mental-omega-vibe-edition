# SPDX-License-Identifier: GPL-3.0-or-later
"""Import the user's 3.3.6 map catalog while preserving the original map bytes."""
from pathlib import Path, PureWindowsPath
import configparser
import re, shutil

here=Path(__file__).resolve().parent
source=here.parents[1]/'Mental Omega/Game'
folder=here/'lan37/mapdata'
ids={'Standard':1,'Free for All':2,'Co-Op Easy':3,'Unholy Alliance':4,
     'No Bases':5,'Tech Share':6,'Infantry Only':7,'Ultimate Alliance':8,'No Defenses':9,
     'Assault':10,'Capture':11,'Islands':12,'Fortress':13,'Land Grab':14,'Oil Control':15,
     'Bounty Hunt':16,'King of the Hill':17,'Tournament 1v1':18,'Tournament 2v2':19,
     'No Rush':20,'Challenge Easy':21,'Challenge Medium':22,'Challenge Hard':23,
     'Co-Op Medium':24,'Co-Op Hard':25}

def prepare():
    config=configparser.ConfigParser(strict=False,interpolation=None,inline_comment_prefixes=(';',))
    config.read(source/'INI/MentalOmegaMaps.ini',encoding='utf-8-sig')
    assert set(config['GameModes'].values())==set(ids)
    folder.mkdir(exist_ok=True)
    sections={'Battle':[], 'FreeForAll':[], 'Unholy':[]}
    for name,num in ids.items():
        label=config[name].get('UIName',name)
        kind={2:'FreeForAll',4:'Unholy',8:'Unholy'}.get(num,'Battle')
        assert not set(label)&set(',;:\n')
        # Only generic battle maps can use a randomly generated battlefield.
        random='true' if num in (1,2,4,5,6,7,8,9) else 'false'
        ini='momode%02d.ini'%num
        sections[kind].append(f'{num}=MO:{label},MO:{label}, {ini}, m{num}, {random}')
        shutil.copyfile(source/'INI/Map Code'/(name+'.ini'),folder/ini)
    lines=[]
    for kind,entries in sections.items():
        lines.extend(['['+kind+']',*entries,''])
    (folder/'mpmodesmd.ini').write_bytes(('\r\n'.join(lines)+'\r\n').encode('ascii'))
    index=[]
    maps={}
    for key in config['MultiMaps'].values():
        row=config[key]
        path=PureWindowsPath(key)
        stem=path.name.lower()
        assert re.fullmatch('[a-z0-9_-]{1,28}',stem) and stem not in maps,stem
        original=source.joinpath(*path.parts).with_suffix('.map')
        assert original.is_file(),original
        maps[stem]=original
        tokens=[ids[mode.strip()] for mode in row['GameModes'].split(',') if mode.strip()]
        # Avoid the LAN game-option packet's field and record delimiters.
        title=row['Description'].replace(': ',' - ').replace(':','-').replace(',',' ')
        assert len(title)<43 and title.isascii() and ';' not in title
        lo,hi=int(row['MinPlayers']),int(row['MaxPlayers'])
        assert 1<=lo<=hi<=8 and tokens
        index.extend([f'[{stem}.yrm]',f'Order={len(maps)-1}','Modes='+','.join(f'm{x}' for x in sorted(set(tokens))),
                      'Name='+title,f'Min={lo}',f'Max={hi}','Special='+str(int(path.parts[1]!='Standard')),''])
    assert len(maps)==766
    # Preserve the twelve additional original maps from the local release.
    for file in sorted((source/'MapsMO/Standard').glob('*.map')):
        stem=file.stem.lower()
        if stem in maps: continue
        maps[stem]=file
        basic=re.search(rb'(?im)^GameMode=(.*)',file.read_bytes())[1].decode('latin1')
        tags={v.strip().casefold() for v in basic.split(',')}
        supported=[i for name,i in ids.items() if name.casefold() in tags]
        assert supported,stem
        index.extend([f'[{stem}.yrm]',f'Order={len(maps)-1}','Modes='+','.join('m'+str(i) for i in supported),''])
    assert len(maps)==778
    (folder/'moindex.ini').write_bytes(('\r\n'.join(index)+'\r\n').encode('ascii'))
    return maps

def stage(game):
    maps=prepare()
    for stem,original in maps.items():
        target=game/(stem+'.yrm')
        if not target.exists(): shutil.copyfile(original,target)
        assert target.read_bytes()==original.read_bytes(),stem
    for entry in sorted(folder.glob('*.ini')):
        target=game/entry.name
        if target.exists() and target.read_bytes()==entry.read_bytes(): continue
        # Replace via rename so even a hardlinked donor can never change.
        scratch=game/(entry.name+'.new')
        shutil.copyfile(entry,scratch)
        scratch.replace(target)
    print('Catalog: 766 release maps, 12 local extras, 25 mode definitions',flush=True)

def integrate(change):
    f='src/session.cpp'
    anchor='char game_modes[256] = {};'
    change(f,anchor,anchor+'''
    INIClass moIndex;
    CCFileClass moIndexFile("moindex.ini");
    if (moIndexFile.Is_Available(false)) moIndex.Load(moIndexFile,false);
    DynamicVectorClass<MultiMission *> moSpecial;
    const bool moDump = getenv("MO_DUMP_MAPS") != NULL;''',
           'open the supplied client catalog once for native multiplayer map discovery.')
    # MO_DUMP_MAPS should report the exact mode memberships the list will use.
    change(f,'if (getenv("MO_DUMP_MAPS")) fprintf(stderr,"mo-map %s %d %d %s\\n",filename,*min_players,*max_players,modes);',
           '', 'report normalized multiplayer map tags only after applying the release catalog.')
    marker='Read_Map_Header(file_name, description, digest_buffer, game_modes, &official, &min_players, &max_players);'
    change(f,marker,'''game_modes[0] = 0;
            '''+marker+'''
            bool separate = false;
            // The INI reader caches section pointers. FindNextFile reuses file_name.
            moIndex.Reset();
            if (moIndex.Is_Present(file_name,"Modes")) {
                moIndex.Get_String(file_name,"Modes","",game_modes,sizeof(game_modes));
                min_players = moIndex.Get_Int(file_name,"Min",min_players);
                max_players = moIndex.Get_Int(file_name,"Max",max_players);
                separate = moIndex.Get_Int(file_name,"Special",0) != 0;
                char title[44];
                if (moIndex.Get_String(file_name,"Name","",title,sizeof(title)))
                    FUN_00735060(description,title,-1);
            } else if (moIndex.Is_Loaded() && (!*game_modes || strstr(game_modes,"standard"))) {
                // Custom Standard maps retain their compatibility.
                strcpy(game_modes,"m1,m2,m4");
            }
            if (moDump) fprintf(stderr,"mo-map %s %d %d %s\\n",file_name,min_players,max_players,game_modes);''',
           'use the client names, slot counts and per-mode tags without changing the signed map digests.')
    anchor='Scenarios.Add(mission);\n\t\t}\n\n\t\tif (FindNextFile(handle, &block) == 0)'
    change(f,anchor,'''if (separate) moSpecial.Add(mission);
            else Scenarios.Add(mission);
        }

        if (FindNextFile(handle, &block) == 0)''','preserve saved ordinary scenario indices when adding mission maps.')
    anchor='if (handle != INVALID_HANDLE_VALUE) {\n\t\tFindClose(handle);\n\t}\n}'
    change(f,anchor,'''if (handle != INVALID_HANDLE_VALUE) {
        FindClose(handle);
    }
    for (int s=0; s<moSpecial.Count(); ++s) Scenarios.Add(moSpecial[s]);
    if (moDump) {
        for (int k=0; k<Scenarios.Count(); ++k)
            fprintf(stderr,"mo-index %d %s\\n",k,Scenarios[k]->Get_Filename());
    }
}''','append the local cooperative and challenge maps once after the ordinary maps.')
    # The rules engine already loads the mode INI. Merge its scenario keys
    # as well so mode-specific tags, events, actions and triggers take effect.
    anchor='bool preview = (Session.Type == GAME_NORMAL);'
    change('src/scenario.cpp',anchor,anchor+'''
    if (!preview && !is_mapgen && Session.MPGameMode != NULL) {
        const char *path=Session.MPGameMode->INIFilename.get();
        if (path && !strncmp(path,"momode",6)) {
            CCFileClass code(path);
            if (code.Is_Available(false)) {
                ini.INIClass::Load(code,false);
                fprintf(stderr,"mo-mode: loaded %s\\n",path);
            }
        }
    }''','load the corresponding local game mode script with the selected map.')
    anchor='int players = computers + 1;'
    change('src/skirmish.cpp',anchor,anchor+'''
            const bool challenge = Session.MPGameMode && Session.MPGameMode->MPModeIndex>=21 &&
                                   Session.MPGameMode->MPModeIndex<=23;''',
           'identify challenges before validating the number of ordinary AI slots.')
    change('src/skirmish.cpp','if (waypoints < players) {','if (!challenge && waypoints < players) {','challenge opponents use the map-specific enemy slots.')
    change('src/skirmish.cpp','if (players <= 1) {','if (!challenge && players <= 1) {','allow the single-human challenge start.')
    change('src/skirmish.cpp','if (FUN_004E6030(window, 0x76d, -1) >= 0) {',
           'if (!challenge && FUN_004E6030(window, 0x76d, -1) >= 0) {','map-defined opponents set the challenge teams.')

if __name__=='__main__':
    prepare()
