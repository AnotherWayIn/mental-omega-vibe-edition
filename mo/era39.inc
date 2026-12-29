// SPDX-License-Identifier: GPL-3.0-or-later
// Native match setup. Store the local Skirmish and Host preferences separately.
// Receiving a remote host's choice must never rewrite either preference.
namespace {
enum { MO_SOLO=1, MO_HOST=2, MO_GUEST=3 };
int moSetup=0, moSoloLevel=10, moHostedLevel=10, moRemoteLevel=10;
unsigned moStartRate=0, moStartLead=0;
unsigned moEraRevision=0;
unsigned moAdvertisedLevel=0;
bool moHaveHostUpdate=false;
int MO_ValidLevel(int level) { return level>=2 && level<=10 ? level : 10; }
}
extern "C" int mo_mission_info(int *);
void PumpGameopts(bool, bool);
void FUN_005E9850(void);
void MO_OpenSetup(int setup)
{
    moSetup=setup;
    moStartRate=moStartLead=0;
    moEraRevision=0;
    moAdvertisedLevel=0;
    moHaveHostUpdate=false;
    if (setup==MO_GUEST) moRemoteLevel=10;
    if (getenv("MO_ERA_LOG"))
        fprintf(stderr, "mo-era: setup %d single %d host %d\n",setup,moSoloLevel,moHostedLevel);
}

extern "C" int mo_era_mode()
{
    return Session.MPGameMode && (Session.Type==GAME_SKIRMISH || Session.Type==GAME_IPX)
        ? int(Session.MPGameMode->MPModeIndex) : 0;
}
extern "C" int mo_era_minimum()
{
    // The Islands maps need a way off the starting island. All four naval
    // yards unlock at four. Leave the player's usual choice untouched.
    return mo_era_mode()==12 ? 4 : 2;
}
// Zero outside setup. Negative values show a guest the host's choice.
extern "C" int mo_tech_era()
{
    const int floor=mo_era_minimum();
    if (Session.Type==GAME_SKIRMISH && moSetup==MO_SOLO) return moSoloLevel<floor ? floor : moSoloLevel;
    if (Session.Type==GAME_IPX && !getenv("MO_CNCNET_PAIR")) {
        if (moSetup==MO_HOST) return moHostedLevel<floor ? floor : moHostedLevel;
        if (moSetup==MO_GUEST) return -(moRemoteLevel<floor ? floor : moRemoteLevel);
    }
    return 0;
}
extern "C" void mo_choose_era(int requested)
{
    int mission[10]={};
    const int current=mo_tech_era();
    if (current<=0 || requested==current || requested<mo_era_minimum() || requested>10 || mo_mission_info(mission)) return;
    (moSetup==MO_HOST ? moHostedLevel : moSoloLevel)=requested;
    if (getenv("MO_ERA_LOG")) fprintf(stderr, "mo-era: choose %d role %d\n",requested,moSetup);
    if (moSetup==MO_HOST) {
        // Clear the engine's start gate before any network pump. A slow
        // guest might not see the new setting for several input frames.
        moEraRevision=(moEraRevision+1u)&255u;
        moAdvertisedLevel=0;
        FUN_005E9850();
        PumpGameopts(true,true);
    }
}

// Native protocol 39. Public options carry the cap while players decide,
// and the reliable start message repeats it so a late packet cannot cause
// two different tech trees. Bits 16 through 23 store the level, the high byte
// tracks lobby revisions until start, then stores the send interval.
// Low 16 bits keep color or frame delay.
// Neither field is used for authentication. Relay packets stay unchanged.
unsigned MO_RefreshHostLevel()
{
    if (moSetup!=MO_HOST) return 0;
    const int level=mo_tech_era();
    if (level<=0) return 0;
    int mission[10]={};
    const unsigned cap=mo_mission_info(mission) ? 10 : level;
    // Changing to Islands or a mission can change the effective level
    // without the host touching the era control.
    const bool changed=moAdvertisedLevel && moAdvertisedLevel!=cap;
    moAdvertisedLevel=cap;
    if (changed) {
        moEraRevision=(moEraRevision+1u)&255u;
        FUN_005E9850();
    }
    return cap;
}
int MO_LobbyField(int payload)
{
    if (moSetup==MO_GUEST && mo_tech_era()<0)
        return int((payload & 0xffffu) | (unsigned(moRemoteLevel)<<16) | (moEraRevision<<24));
    const unsigned cap=MO_RefreshHostLevel();
    if (!cap) return payload;
    return int((payload & 0xffffu) | (cap<<16) | (moEraRevision<<24));
}
bool MO_CurrentAcceptance(int field)
{
    // A delayed A1 from the previous setup cannot re-enable Start. This
    // also covers a rapid change away from and back to the same level.
    if (moSetup!=MO_HOST || mo_tech_era()<=0) return true;
    bool current=(unsigned(field)>>16)==(unsigned(MO_LobbyField(0))>>16);
    if (getenv("MO_ERA_LOG")) fprintf(stderr,"mo-era: confirmation %s\n",current?"current":"stale");
    return current;
}
// -1 discards the entire stale options packet. 0 still decodes the
// other settings. 1 also clears readiness for a newly selected era.
int MO_HostField(int field)
{
    if (moSetup!=MO_GUEST || mo_tech_era()>=0) return 0;
    const int next=MO_ValidLevel((unsigned(field)>>16)&255);
    unsigned revision=unsigned(field)>>24;
    // Global packets can arrive out of order. A joining guest can start
    // at any revision, then follow the eight-bit counter through wrap.
    const unsigned distance=(revision-moEraRevision)&255u;
    if (moHaveHostUpdate && (distance>=128u || (!distance && next!=moRemoteLevel))) {
        if (getenv("MO_ERA_LOG")) fprintf(stderr,"mo-era: dropped old host settings\n");
        return -1;
    }
    moHaveHostUpdate=true;
    if (moRemoteLevel==next && moEraRevision==revision) return 0;
    moEraRevision=revision;
    moRemoteLevel=next;
    if (getenv("MO_ERA_LOG")) fprintf(stderr,"mo-era: received %d\n",next);
    return 1;
}

int MO_StartField()
{
    if (moSetup!=MO_HOST || mo_tech_era()<=0) return Session.MaxAhead;
    int value=MO_LobbyField(Session.MaxAhead)&0x00ffffff;
    if (Session.CommProtocol==COMM_PROTOCOL_MULTI_E_COMP) {
        value|=int((Session.FrameSendRate & 15u)<<24);
        if (getenv("MO_LAN_TIMING"))
            fprintf(stderr,"mo-network: host start send %u ahead %u\n",Session.FrameSendRate,Session.MaxAhead);
    }
    return value;
}
void MO_AcceptStart(unsigned field)
{
    if (moSetup!=MO_GUEST || mo_tech_era()>=0) return;
    moRemoteLevel=MO_ValidLevel((field>>16)&255);
    moStartRate=field>>24;
    moStartLead=field&0xffffu;
    Session.MaxAhead=moStartLead;
}
void MO_ApplyStartTiming()
{
    // PregameSetup estimates a local delay on both peers. Use the host's
    // agreed values for the first orders, then the normal timing events.
    if (moSetup==MO_GUEST && mo_tech_era()<0 && Session.CommProtocol==COMM_PROTOCOL_MULTI_E_COMP &&
        (moStartRate==2 || moStartRate==3) && moStartLead>=2*moStartRate &&
        moStartLead<=252 && moStartLead%moStartRate==0) {
        Session.FrameSendRate=moStartRate;
        Session.MaxAhead=moStartLead;
        if (getenv("MO_LAN_TIMING"))
            fprintf(stderr,"mo-network: guest start send %u ahead %u\n",Session.FrameSendRate,Session.MaxAhead);
    }
    moStartRate=moStartLead=0;
}

int MO_MatchLevel()
{
    const int choice=mo_tech_era();
    return choice<0 ? -choice : choice;
}
