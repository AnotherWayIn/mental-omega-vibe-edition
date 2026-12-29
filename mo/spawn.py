# SPDX-License-Identifier: GPL-3.0-or-later
"""Direct handoff of a private, already negotiated two-player Standard session."""
def integrate(change):
    # This branch preserves the normal Network transport, cheat settings, scenario
    # loading and connection checks. Never join a second time using expired slots.
    change('src/init.cpp','bool Select_Game(bool )\n{','''bool Select_Game(bool )
{
    static bool moSpawnConsumed=false;
    if (getenv("MO_SPAWN_DIR") && moSpawnConsumed) return false;''','end a one-shot external match when the session closes.')
    change('src/init.cpp','selection = Main_Menu(3600);','''if (getenv("MO_SPAWN_DIR")) {
                    if (moSpawnConsumed || !getenv("MO_CNCNET_PAIR")) return false;
                    moSpawnConsumed=true;
                    selection=3;
                } else selection = Main_Menu(3600);''','enter normal multiplayer network initialization for an explicit spawn handoff.')
    change('src/init.cpp','Session.Create_Connections();','''if (!Session.Create_Connections() && getenv("MO_SPAWN_DIR")) {
            fprintf(stderr,"mo-spawn: cannot establish player connections\\n");
            return false;
        }''','stop direct play on a failed connection setup.')
    key='bool Net2Remote_Connect(void)\n{'
    change('src/netdlg2.cpp',key,r'''namespace ra2port {
    const char *write_dir();
    char *host_path(char const *,char *,size_t);
}
static bool MO_ReadSpawn() {
    const char *profile=getenv("MO_SPAWN_DIR");
    const char *route=getenv("MO_CNCNET_PAIR");
    if (!profile || !*profile || !route || !ra2port::write_dir() || strcmp(profile,ra2port::write_dir())) return false;
    char path[2048],expected[2048];
    if (strlen(profile)>1900) return false;
    const char *files[]={"spawn.ini","spawnmap.ini"};
    for (auto fileName:files) {
        sprintf(expected,"%s/%s",profile,fileName);
        if (stricmp(ra2port::host_path(fileName,path,sizeof(path)),expected)) return false;
    }
    CCFileClass file("spawn.ini"),map("spawnmap.ini");
    CCINIClass ini;
    if (file.Size()<=0 || file.Size()>65536 || map.Size()<=0 || map.Size()>16777216 || !ini.Load(file,false,false)) return false;
    const char *s="Settings";
    char scenario[80],hostIP[40],names[2][64];
    ini.Get_String(s,"Scenario","",scenario,sizeof scenario);
    ini.Get_String("Tunnel","Ip","",hostIP,sizeof hostIP);
    if (stricmp(scenario,"spawnmap.ini") || ini.Get_Int(s,"PlayerCount",2)!=2 ||
        ini.Get_Int(s,"AIPlayers",0) || ini.Entry_Count("Other2") || ini.Get_Bool(s,"IsSinglePlayer",false) ||
        ini.Get_Bool(s,"IsCampaign",false) || ini.Get_Bool(s,"LoadSaveGame",false) ||
        ini.Get_Int(s,"GameMode",1)!=1 || ini.Get_Int(s,"Protocol",2)!=2) return false;
    int relay=ini.Get_Int("Tunnel","Port",0);
    int ids[2]={ini.Get_Int(s,"Port",0),ini.Get_Int("Other1","Port",0)};
    unsigned oct[4]; char extra;
    if (relay<1024 || relay>65535 || sscanf(hostIP,"%3u.%3u.%3u.%3u%c",oct,oct+1,oct+2,oct+3,&extra)!=4) return false;
    for (auto byte:oct) if (byte>255) return false;
    for (int &id:ids) { id=(unsigned short)id; if (!id) return false; }
    if (ids[0]==ids[1]) return false;
    sprintf(expected,"%u.%u.%u.%u:%d:%d:%d",oct[0],oct[1],oct[2],oct[3],relay,ids[0],ids[1]);
    if (strcmp(expected,route)) return false;
    int side[2],color[2],start[2];
    for (int k=0;k<2;++k) {
        const char *section=k ? "Other1":s;
        ini.Get_String(section,"Name","",names[k],sizeof names[k]);
        if (!names[k][0] || strlen(names[k])>=sizeof Session.Handle || strlen(names[k])>=20) return false;
        for (char *c=names[k]; *c; ++c) if (*c<33 || *c>126) return false;
        side[k]=ini.Get_Int(section,"Side",-1);
        color[k]=ini.Get_Int(section,"Color",-1);
        start[k]=ini.Get_Int("SpawnLocations",k ? "Multi2":"Multi1",-1);
        if (ini.Get_Bool(section,"IsSpectator",false) || side[k]<0 || side[k]>=12 || side[k]>=HouseTypes.Count()
            || color[k]<0 || color[k]>=8 || start[k]<-1 || start[k]>7) return false;
    }
    if (!stricmp(names[0],names[1]) || color[0]==color[1] || (start[0]>=0 && start[0]==start[1])) return false;
    if (start[0]>=0 || start[1]>=0) {
        CCINIClass level;
        if (!level.Load(map,true,false)) return false;
        for (int point:start) {
            if (point<0) continue;
            char number[4]; sprintf(number,"%d",point);
            if (level.Get_Int("Waypoints",number,0)<=0) return false;
        }
    }
    int rate=ini.Get_Int(s,"FrameSendRate",4),ahead=ini.Get_Int(s,"MaxAhead",24);
    int tech=ini.Get_Int(s,"TechLevel",10);
    if (rate<=0 || rate>10 || ahead<rate || ahead>120 || tech<1 || tech>10 || !ini.Is_Present(s,"Seed")) return false;
    auto &opts=Session.Options;
    opts.GameSpeed=ini.Get_Int(s,"GameSpeed",3);
    opts.Credits=ini.Get_Int(s,"Credits",10000);
    opts.UnitCount=ini.Get_Int(s,"UnitCount",0);
    if (opts.GameSpeed<0 || opts.GameSpeed>6 || opts.Credits<0 || opts.Credits>1000000 || opts.UnitCount<0 || opts.UnitCount>100) return false;
    Session.MPGameMode=MultiplayerGameMode::Get(1);
    if (!Session.MPGameMode) return false;
    opts.MPModeIndex=1;
    opts.ScenarioIndex=-1;
    opts.Bases=ini.Get_Bool(s,"Bases",true);
    opts.BridgeDestruction=ini.Get_Bool(s,"BridgeDestroy",true);
    opts.Goodies=ini.Get_Bool(s,"Crates",false);
    opts.ShortGame=ini.Get_Bool(s,"ShortGame",true);
    opts.SWAllowed=ini.Get_Bool(s,"Superweapons",true);
    opts.BuildOffAlly=ini.Get_Bool(s,"BuildOffAlly",true);
    opts.CrapEngineers=ini.Get_Bool(s,"MultiEngineer",false);
    opts.AIPlayers=0;
    opts.AlliesAllowed=ini.Get_Bool(s,"AlliesAllowed",true);
    opts.HarvTruce=ini.Get_Bool(s,"HarvesterTruce",false);
    opts.CTF=false;
    opts.FogOfWar=ini.Get_Bool(s,"FogOfWar",false);
    opts.MCVRedeploy=ini.Get_Bool(s,"MCVRedeploy",true);
    memset(&opts.AISlots,0xff,sizeof opts.AISlots);
    char label[45];
    ini.Get_String(s,"UIMapName","Spawn",label,sizeof label);
    wcscpy(opts.ScenarioDescription,Narrow_To_Wide(label));
    Seed=ini.Get_Int(s,"Seed",0);
    BuildLevel=tech;
    strcpy(Scen->ScenarioName,"spawnmap.ini");
    strcpy(Session.ScenarioFileName,Scen->ScenarioName);
    Session.ScenarioIsOfficial=false;
    Session.LoadGame=0;
    Session.NetOpen=false;
    Session.MaxPlayers=2;
    Session.PlayingAgainstVersion=VerNum.Version_Number();
    strcpy(Session.Handle,names[0]);
    Clear_Vector(&Session.Players);
    for (int player=0;player<2;++player) {
        NodeNameType *who=new NodeNameType;
        memset(who,0,sizeof *who);
        wcscpy(who->Name,Narrow_To_Wide(names[player]));
        who->Set_Country(side[player]);
        who->Set_Color(color[player]);
        // House indices are assigned in ascending color order, independent of locality.
        int location=start[color[player]<color[1-player]?0:1];
        who->Set_Start(location<0 ? -2 : location);
        who->Set_Team(-2);
        who->Slot.Time=-1;
        who->Slot.Unknown77=1;
        NetNumType net={};
        NetNodeType node={};
        for(int j=0;j<4;++j) node[j]=(unsigned char)oct[j];
        node[4]=(unsigned char)(ids[player]>>8);
        node[5]=(unsigned char)ids[player];
        who->Address.Set_Address(net,node,0);
        Session.Players.Add(who);
    }
    int host=ini.Get_Bool(s,"Host",false)?0:1;
    Session.HostAddress=Session.Players[host]->Address;
    wcscpy(Session.MasterPlayerName,Session.Players[host]->Name);
    wcscpy(Session.GameName,Session.MasterPlayerName);
    PregameSetup();
    Session.FrameSendRate=rate;
    Session.MaxAhead=ahead;
    Session.LatencyFudge=0;
    Session.PrecalcMaxAhead=0;
    Session.PrecalcDesiredFrameRate=0;
    Ipx.Set_Timing(TIMER_SECOND/2,(unsigned int)-1,10*TIMER_SECOND);
    fprintf(stderr,"mo-spawn: local side %d color %d, opponent side %d color %d, starts %d/%d, seed %d, rate %d ahead %d\n",
            side[0],color[0],side[1],color[1],start[0],start[1],Seed,rate,ahead);
    return true;
}
bool Net2Remote_Connect(void)
{
    if (getenv("MO_SPAWN_DIR")) {
        bool ready=MO_ReadSpawn();
        if (!ready) fprintf(stderr,"mo-spawn: unsupported or invalid two-player handoff\n");
        return ready;
    }''','read negotiated private two-player CnCNet settings, sides, spawn positions, map, seed and relay routing.')
    marker=r'FUN_004068E0("Finished unit generation. Random number is %d\n", Scen->RandomNumber(0, 0xFFFF));'
    change('src/multiplayer.cpp',marker,r'''int generatedRoll=Scen->RandomNumber(0,0xFFFF);
    FUN_004068E0("Finished unit generation. Random number is %d\n",generatedRoll);
    if (getenv("MO_SPAWN_DIR")) fprintf(stderr,"mo-spawn: post-generation roll %d\n",generatedRoll);''','report the existing generation roll for comparison with Windows logs, without drawing another random value.')
