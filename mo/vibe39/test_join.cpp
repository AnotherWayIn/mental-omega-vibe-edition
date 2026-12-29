// SPDX-License-Identifier: GPL-3.0-or-later
// test_join.py inserts the generated production fragments before compiling.
#include <cassert>
#include <cstdlib>
#include <cstdio>
#include <cstring>
#include <cwchar>
#include <vector>

enum { JOIN_REJECTED=-1, JOIN_NOTHING, JOIN_WAIT_CONFIRM, JOIN_CONFIRMED };
enum { IDD_MPLAYER_GAME_LIST=1, TRUE=1, TIMER_SECOND=60, ColorSystem=1, NET_ANSWER_GAME=2, REJECT_BY_OWNER=4 };
struct NodeNameType {
    wchar_t Name[20]{};
    int Address=0;
    struct { unsigned LastTime=0; int IsOpen=1; } Game;
};
struct GlobalPacketType {
    const char *Name;
    int Command=NET_ANSWER_GAME;
    struct { int IsOpen=1; } GameInfo;
    struct { int Why=0; } Reject;
};
struct Rooms {
    std::vector<NodeNameType *> rows;
    int Count() const {return int(rows.size());}
    NodeNameType *operator[](int i) {return rows.at(i);}
    void Add(NodeNameType *r) {rows.push_back(r);}
    void Delete_Index(int i) {rows.erase(rows.begin()+i);}
    void Delete(NodeNameType *) {assert(false);}
    ~Rooms(){for(auto p:rows) delete p;}
};
struct {
    Rooms Games,Chat;
    int GAddress=0,HostAddress=0,Players=0;
    bool NetOpen=true;
    char Handle[20]{};
    wchar_t GameName[20]{};
    GlobalPacketType GPacket{};
} Session;
struct {
    bool ok=true;
    int dest=0;
    bool Send_Global_Message(void*,int,int,int *addr){dest=*addr;return ok;}
} Ipx;
unsigned TickCount=0;
int CurGame=0,JoinState=JOIN_NOTHING,controls=0,notices=0;
bool Net2IsGameListActive=true,hosting=false;
bool Is_Host(){return hosting;}
bool preview=false;
void Clear_Slot_Lists(){}
void Fill_Slots(){preview=false;}
void Clear_Vector(int *p){assert(!preview);*p=0;}
using HWND=int;
int WS_Find_Dialog(int id){return id;}
int GetDlgItem(int,int id){return id;}
void EnableWindow(int,int){controls++;}
void PMessagePrintf(int,const wchar_t*){notices++;}
void Net2DisplayUsers(){}
void Net2DisplayGameList(){}
namespace VocClass {void PlayGlobal(int,double,int){}}
struct Rules {int SystemError=0,GameClosed=0,GameForming=0;} rules,*Rule=&rules;
namespace StringTable {const wchar_t *LoadString(const char*,void*,const char*,int){return L"";}}
#define swprintf(...) ((void)0)
#define stricmp strcasecmp
const wchar_t *Narrow_To_Wide(const char *s){
    static wchar_t a[20];
    size_t i=0;
    do {a[i]=s[i];} while(s[i++]);
    return a;
}
const char *FUN_007350C0(const wchar_t *s){
    static char a[20];
    size_t i=0;
    do {a[i]=char(s[i]);} while(s[i++]);
    return a;
}
struct RawFileClass {
    explicit RawFileClass(const char *name) {assert(!strcmp(name,"RA2MD.INI"));}
};
struct CCINIClass {
    int saves=0;
    wchar_t saved[20]{};
    void Put_UnicodeString(const char *section,const char *field,const wchar_t *value) {
        assert(!strcmp(section,"MultiPlayer") && !strcmp(field,"Handle"));
        wcscpy(saved,value);
    }
    void Save(RawFileClass &,bool flag){assert(!flag);++saves;}
} INI_RA2MD;
unsigned sample=0;
#define arc4random_uniform(n) (assert(sample < (n)),sample)
void enterBrowser() {
    /*ALIAS*/
}
#undef arc4random_uniform
bool skipAdvertisement(){
    /*ADVERTISE*/
    return false;
}
void profileTests(){
    for(const char *key:{"MO_NATIVE_ROLE","MO_CNCNET_PAIR","MO_TAILSCALE_PAIR"}) unsetenv(key);
    // Deterministic extreme values exercise zero padding and full length.
    enterBrowser();
    assert(!strcmp(Session.Handle,"Player000000") && !wcscmp(INI_RA2MD.saved,L"Player000000"));
    sample=999999;
    enterBrowser();
    assert(INI_RA2MD.saves==1 && !strcmp(Session.Handle,"Player000000"));
    strcpy(Session.Handle,"[New Player]");
    enterBrowser();
    assert(!strcmp(Session.Handle,"Player999999") && !wcscmp(INI_RA2MD.saved,L"Player999999"));
    for(const char *name:{"Alpha","MacGuest","MacHost","Player012345","Nina The Second"}) {
        strcpy(Session.Handle,name);
        enterBrowser();
        assert(!strcmp(name,Session.Handle));
    }
    for(const char *key:{"MO_NATIVE_ROLE","MO_CNCNET_PAIR","MO_TAILSCALE_PAIR"}) {
        setenv(key,"test",1);
        strcpy(Session.Handle,"[New Player]");
        enterBrowser();
        assert(!strcmp(Session.Handle,"[New Player]"));
        unsetenv(key);
    }
    assert(INI_RA2MD.saves==2);
    hosting=true; // A browsing guest with the same display name as the host.
    assert(skipAdvertisement());
    JoinState=JOIN_WAIT_CONFIRM;
    assert(skipAdvertisement());
    JoinState=JOIN_CONFIRMED;
    assert(!skipAdvertisement());
    hosting=false;
    assert(skipAdvertisement());
    Session.NetOpen=false;
    assert(!skipAdvertisement());
    Session.NetOpen=true;
    JoinState=JOIN_NOTHING;
    puts("PASS first-run aliases, profile persistence, custom names, private roles and host-only discovery");
}
/*ROOMS*/
void advertise(const char *name,int addr,int open=1) {
    Session.GAddress=addr;
    Session.GPacket.Name=name;
    Session.GPacket.GameInfo.IsOpen=open;
    int found=0,i=0;
    bool display_games=false, display_users=false;
    NodeNameType *who;
    wchar_t txt[80]{};
    do { /*ANSWER*/ } while (false);
}
bool request(int index) {
    GlobalPacketType packet{};
    /*REQUEST*/
    /*SEND*/
    return true;
}
bool confirmation(const char *sender,int address) {
    Session.GPacket.Name=sender;
    Session.GAddress=address;
    /*CONFIRM*/ return true; }
    return false;
}
bool rejection(int address){
    Session.GAddress=address;
    do { /*REJECT*/ return true; } while (false);
    return false;
}
bool start(int address){
    Session.GAddress=address;
    /*START*/ return true; }
    return false;
}
bool click(int sel) { /*CLICK*/ return 0; return true; }
bool query(int playernow,int player_timer) { /*QUERY*/ return true; } return false; }
void select(int i){
    assert(click(i));
    CurGame=i;
    wcscpy(Session.GameName,Session.Games[i]->Name);
    Session.Players=1;
    preview=true;
}

namespace Retry {
constexpr int RulesID=11, ArtID=12, AIID=13, NET_REJECT_JOIN=6;
constexpr int allocate=-1, existing=-2;
namespace RulesClass { int Get_AI_Unique_ID(){return AIID;} }
struct GlobalPacketType {
    struct { int CheatCheck, ArtCheatCheck, AICheatCheck, BuildNumber, Flag; } PlayerInfo;
    int Command;
    struct { int Why; } Reject;
    const char *Name, *Serial;
};
struct Roster {
    struct Seat { const wchar_t *Name; int Address; struct { const char *Serial; } Player; };
    Seat seats[2]={{L"Alpha",41,{"one"}}, {L"Bravo",42,{"two"}}};
    int Count() const {return 2;}
    Seat *operator[](int i){assert(i>=0 && i<Count());return &seats[i];}
};
struct Transport {
    int rejection=-1;
    void Send_Global_Message(GlobalPacketType *p,int,int,int *) {
        assert(p->Command==NET_REJECT_JOIN && rejection==-1);
        rejection=p->Reject.Why;
    }
};
int outcome(GlobalPacketType incoming,int address=42,bool full=false){
    struct { GlobalPacketType GPacket; int GAddress; Roster Players; } Session{incoming,address,{}};
    Transport Ipx;
    auto Slots_Filled=[=]{return full;};
    auto No_Observer_Slot=Slots_Filled;
    int i, found, resend;
    GlobalPacketType packet{};
    do {
        /*RETRY*/
            return allocate;
        }
        return existing;
    } while(false);
    assert(Ipx.rejection>=0);
    return Ipx.rejection;
}
void test(){
    GlobalPacketType packet{};
    packet.Name="Bravo";
    packet.Serial="two";
    /*COMPAT_FIELDS*/
    assert(packet.PlayerInfo.BuildNumber==39);
    assert(outcome(packet)==existing && outcome(packet,42,true)==existing);
    assert(outcome(packet,43)==0); // same name on another endpoint
    for (int field=0;field<4;++field) {
        auto stale=packet;
        auto &info=stale.PlayerInfo;
        int *values[]={&info.BuildNumber,&info.CheatCheck,&info.AICheatCheck,&info.ArtCheatCheck};
        --*values[field];
        assert(outcome(stale,42,true)==6); // stale seat must still report a mismatch
        stale.Name="Charlie";
        stale.Serial="three";
        assert(outcome(stale,43)==6); // same rejection on a first join
    }
    packet.Name="Charlie";
    packet.Serial="three";
    assert(outcome(packet,43)==allocate && outcome(packet,43,true)==1);
    puts("PASS first join and resend compatibility, full rooms, same-name stale seats and all four mismatches");
}
}

int main(){
    Retry::test();
    profileTests();
    Session.Games.Add(new NodeNameType);
    assert(!click(-1) && !click(1) && !request(1) && !query(1,0));
    advertise("Alpha",41);
    select(1);
    assert(!click(2) && !request(2) && request(1) && Ipx.dest==41);
    assert(query(1,1) && !query(0,1) && query(0,0));
    Ipx.ok=false;
    assert(!request(1));
    Ipx.ok=true;
    // A queued update from a different endpoint cannot reset Alpha's age.
    TickCount=300;
    advertise("Alpha",43);
    assert(Session.Games[1]->Game.LastTime==0 && Ipx.dest==41);
    TickCount=301;
    assert(!request(1));
    advertise("Alpha",43);
    assert(Session.Games.Count()==2 && CurGame==0 && !*Session.GameName && !Session.Players);
    select(1);
    advertise("Alpha",41,0);
    assert(Session.Games[1]->Game.IsOpen && request(1) && Ipx.dest==43);
    advertise("Alpha",43,0);
    assert(!Session.Games[1]->Game.IsOpen);
    advertise("Alpha",43);
    assert(Session.Games[1]->Game.IsOpen);
    puts("PASS restarted room, old and queued answers, room closure, row bounds and full send queue");

    advertise("Bravo",44);
    advertise("Charlie",45);
    advertise("Delta",46);
    select(3);
    JoinState=JOIN_WAIT_CONFIRM;
    TickCount+=400;
    advertise("Charlie",47);
    Net2ServiceGameList();
    assert(CurGame==1 && Session.Games.Count()==2 && Session.Games[1]->Address==45);
    assert(confirmation("Charlie",45) && !confirmation("Charlie",47) && !confirmation("Alpha",45));
    assert(!rejection(47) && rejection(45));
    JoinState=JOIN_CONFIRMED;
    Session.HostAddress=45;
    Net2ServiceGameList();
    assert(CurGame==1 && !confirmation("Charlie",45));
    assert(!rejection(45));
    Session.GPacket.Reject.Why=REJECT_BY_OWNER;
    assert(!rejection(47) && rejection(45) && start(45) && !start(47));
    hosting=true;
    assert(!rejection(45) && !start(45));
    hosting=false;
    JoinState=JOIN_NOTHING;
    assert(!confirmation("Charlie",45) && !rejection(45) && !start(45));
    Net2ServiceGameList();
    assert(CurGame==0 && Session.Games.Count()==1);
    puts("PASS multiple expirations, pinned host, late confirmations, kick and start validation");

    advertise("Alpha",50);
    advertise("Bravo",51);
    select(2);
    JoinState=JOIN_WAIT_CONFIRM;
    MO_RemoveRoom(1);
    assert(CurGame==1 && confirmation("Bravo",51) && controls==0);
    MO_RemoveRoom(1);
    assert(!CurGame && controls==2 && JoinState==JOIN_NOTHING && !confirmation("Bravo",51));
    assert(!query(1,0) && !Session.Players);
    puts("PASS selected and unrelated sign-off, restored lobby and name field");
}
