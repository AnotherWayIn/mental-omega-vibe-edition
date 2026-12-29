// SPDX-License-Identifier: GPL-3.0-or-later
// Exercise the same setup state and wire fields compiled into session.cpp.
// No sockets or real player profiles. Each phase runs as one part of a match.
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include "../../port/include/mo_era.hpp"

enum { GAME_IPX=1, GAME_SKIRMISH, GAME_NORMAL, COMM_PROTOCOL_MULTI_E_COMP };
struct GameMode { int MPModeIndex=1; } mode;
struct TestSession {
    GameMode *MPGameMode=&mode;
    int Type=GAME_IPX, CommProtocol=COMM_PROTOCOL_MULTI_E_COMP;
    unsigned FrameSendRate=3,MaxAhead=6;
} Session;
bool mission=false,ready=true;
unsigned pumps=0;
extern "C" int mo_mission_info(int *) { return mission; }
void FUN_005E9850() { ready=false; }
void PumpGameopts(bool force,bool now) {
    assert(force && now && !ready);
    ++pumps;
}
#include "../era39.inc"

int main() {
    unsetenv("MO_CNCNET_PAIR");
    unsetenv("MO_ERA_LOG");
    for (int level=-9; level<34; ++level)
        assert(MO_ValidLevel(level)==(level>=2 && level<=10?level:10));
    Session.Type=GAME_SKIRMISH;
    MO_OpenSetup(MO_SOLO);
    assert(mo_tech_era()==10 && !mo_era::year(10));
    for (int level=10; level>=2; --level) {
        int x=mo_era::track+(level-2)*mo_era::step;
        assert(mo_era::target(x,mo_era::y+73)==level);
        assert(mo_era::target(x+mo_era::step-1,mo_era::y+98)==level);
        mo_choose_era(level);
        assert(level==MO_MatchLevel());
    }
    assert(moSoloLevel==2 && moHostedLevel==10 && !pumps);
    mode.MPModeIndex=12;
    mo_choose_era(3);
    assert(mo_tech_era()==4 && moSoloLevel==2);
    mode.MPModeIndex=1;
    assert(mo_tech_era()==2);
    puts("PASS all mark boundaries, invalid preferences and Islands restoration");

    Session.Type=GAME_IPX;
    MO_OpenSetup(MO_HOST);
    assert(mo_tech_era()==10);
    const int old=MO_LobbyField(123);
    assert(MO_CurrentAcceptance(old));
    assert(ready && !pumps);
    mo_choose_era(10);
    assert(ready && !pumps);
    mo_choose_era(3);
    assert(!ready && pumps==1 && !MO_CurrentAcceptance(old));
    const int first=MO_LobbyField(456);
    assert(MO_CurrentAcceptance(first));
    ready=true;
    mo_choose_era(7);
    mo_choose_era(3);
    assert(!ready && pumps==3 && !MO_CurrentAcceptance(first));
    const int updated=MO_LobbyField(-1);
    assert((updated&0xffff)==0xffff && MO_CurrentAcceptance(updated));
    const int start=MO_StartField();
    assert(start==(3<<24 | 3<<16 | 6));
    puts("PASS immediate host gate, stale confirmations and rapid change back");

    MO_OpenSetup(MO_GUEST);
    mo_choose_era(5);
    assert(mo_tech_era()==-10 && MO_HostField(first)==1);
    assert(MO_HostField(first)==0 && MO_HostField(updated)==1);
    assert(MO_HostField(first)==-1);
    assert(mo_tech_era()==-3 && MO_MatchLevel()==3);
    assert((MO_LobbyField(87)&~0xffff)==(updated&~0xffff));
    mo_choose_era(10);
    assert(mo_tech_era()==-3 && moSoloLevel==2 && moHostedLevel==3);
    Session.FrameSendRate=2;
    MO_AcceptStart(start);
    Session.MaxAhead=18;
    MO_ApplyStartTiming();
    assert(Session.MaxAhead==6 && Session.FrameSendRate==3 && MO_MatchLevel()==3);
    puts("PASS read-only guest, duplicate lobby options and authoritative timing");

    auto host=[](unsigned revision,unsigned level) {return int((revision<<24)|(level<<16));};
    MO_OpenSetup(MO_GUEST);
    assert(MO_HostField(host(2,3))==1 && MO_HostField(host(1,7))==-1);
    assert(MO_HostField(host(2,3)|7)==0 && MO_MatchLevel()==3);
    MO_OpenSetup(MO_GUEST);
    assert(MO_HostField(host(200,2))==1 && MO_MatchLevel()==2);
    assert(MO_HostField(host(255,6))==1 && MO_HostField(host(0,9))==1);
    assert(MO_HostField(host(255,6))==-1 && MO_MatchLevel()==9);
    assert(MO_HostField(host(0,2))==-1 && MO_MatchLevel()==9);
    assert(MO_HostField(host(0,9)|11)==0);
    MO_AcceptStart(unsigned(start));
    assert(MO_MatchLevel()==3);
    MO_OpenSetup(MO_HOST);
    const int land=MO_LobbyField(0);
    ready=true;
    mode.MPModeIndex=12;
    assert(MO_RefreshHostLevel()==4 && !ready);
    const int sea=MO_LobbyField(0);
    assert(sea==host(1,4) && !MO_CurrentAcceptance(land));
    ready=true;
    assert(MO_RefreshHostLevel()==4 && ready);
    mode.MPModeIndex=1;
    assert(MO_LobbyField(0)==host(2,3) && !ready && !MO_CurrentAcceptance(land));
    ready=true;
    mission=true;
    assert(MO_LobbyField(0)==host(3,10) && !ready);
    ready=true;
    mission=false;
    assert(MO_LobbyField(0)==host(4,3) && !ready);
    puts("PASS delayed packets, new lobby, host wrap, same-era updates and mode changes");

    MO_OpenSetup(MO_HOST);
    for (unsigned i=1;i<=514;i++) {
        const int prior=MO_LobbyField(0);
        mo_choose_era(i%2?8:3);
        assert(!MO_CurrentAcceptance(prior));
        assert((unsigned(MO_LobbyField(9))>>24)==(i&255));
        assert((unsigned(MO_StartField())>>24)==3);
    }
    mission=true;
    mo_choose_era(2);
    assert(moHostedLevel==3 && ((MO_StartField()>>16)&255)==10);
    mission=false;
    setenv("MO_CNCNET_PAIR","1",1);
    assert(!mo_tech_era() && MO_LobbyField(-1)==-1 && MO_StartField()==6);
    unsetenv("MO_CNCNET_PAIR");
    Session.Type=GAME_NORMAL;
    assert(!MO_MatchLevel());
    puts("PASS revision wrap, mission rules and unaffected relay and campaign");
}
