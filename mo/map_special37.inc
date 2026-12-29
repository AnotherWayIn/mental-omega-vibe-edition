// SPDX-License-Identifier: GPL-3.0-or-later
namespace {
struct MOSpecialMissionData {
    const char *file;
    bool coop;
    unsigned sides, colors;
    int credits, superweapons;
    bool noNaval;
    int count;
    struct Enemy { int country, color, start; } enemy[3];
};

static const MOSpecialMissionData *MOFindMission(const char *filename)
{
    if (!filename) return NULL;
    static constexpr MOSpecialMissionData missions[] = {
// MISSION_TABLE
    };
    for (const auto &m : missions)
        if (!stricmp(filename, m.file)) return &m;
    return NULL;
}

static const MOSpecialMissionData *MOSpecialMission()
{
    if (!Session.MPGameMode || Session.Type == GAME_NORMAL || Scen->IsRandom) return NULL;
    const int mode = Session.MPGameMode->MPModeIndex;
    const bool coop = mode == 3 || mode == 24 || mode == 25;
    if (!coop && (mode < 21 || mode > 23)) return NULL;
    const auto *m = MOFindMission(Scen->ScenarioName);
    return m && m->coop == coop ? m : NULL;
}

static int MOAllowedMissionChoice(unsigned mask, int preference)
{
    if ((unsigned)preference < 13 && (mask & (1u << preference))) return preference;
    for (int i = 0; i < 13; ++i) if (mask & (1u << i)) return i;
    return 0;
}

static bool MOSetupMission(const MOSpecialMissionData &m, int *playerColors, CCINIClass &ini)
{
    const int n = Session.Players.Count();
    if (n < 1 || n > 2 || (m.coop && n != 2) || HouseTypes.Count() < 12) return false;
    for (int point = 0; point < m.count + 2; ++point)
        if (!Scen->Is_Valid_Waypoint(point)) return false;

    // Each peer owns local slot zero. Match Assign_Houses' global color order
    // without reordering Session.Players or changing the network color IDs.
    NodeNameType *humans[2] = {Session.Players[0], n == 2 ? Session.Players[1] : NULL};
    for (int slot = 0; slot < n; ++slot)
        if (!humans[slot] || humans[slot]->Slot.SpectatorFlag == -1) return false;
    if (n == 2) {
        if (humans[1]->Player.Color == humans[0]->Player.Color) return false;
        if (humans[1]->Player.Color < humans[0]->Player.Color) {
            NodeNameType *tmp = humans[0]; humans[0] = humans[1]; humans[1] = tmp;
        }
    }
    int start = humans[0]->Get_Start();
    if (start != 0 && start != 1) start = n == 2 && humans[1]->Get_Start() == 0 ? 1 : 0;
    unsigned available = m.colors;
    for (int h = 0; h < n; ++h) {
        NodeNameType *p = humans[h];
        p->Set_Country(MOAllowedMissionChoice(m.sides, p->Player.House));
        p->Set_Start(h ? 1 - start : start);
        p->Set_Team(0);
        playerColors[h] = MOAllowedMissionChoice(available, p->Player.Color);
        available &= ~(1u << playerColors[h]);
    }

    const int mode = Session.MPGameMode->MPModeIndex;
    const int difficulty = (mode == 3 || mode == 21) ? 2 : (mode == 22 || mode == 24) ? 1 : 0;
    auto &opt = Session.Options;
    memset(&opt.AISlots, 0xff, sizeof opt.AISlots);
    opt.AIPlayers = m.count;
    for (int e = 0; e < m.count; ++e) {
        const int ai = n + e;
        const auto &enemy = m.enemy[e];
        opt.AISlots.Countries[ai] = enemy.country;
        opt.AISlots.Colors[ai] = enemy.color < 8 ? enemy.color : 0;
        opt.AISlots.Starts[ai] = enemy.start;
        opt.AISlots.Difficulties[ai] = difficulty;
        opt.AISlots.Allies[ai] = 1;
    }
    opt.AIDifficulty = (DiffType)difficulty;
    Scen->Difficulty = (DiffType)(2 - difficulty);
    Scen->CDifficulty = (DiffType)difficulty;
    opt.UnitCount = 0;
    opt.ShortGame = !m.coop;
    opt.BuildOffAlly = true;
    opt.AlliesAllowed = false;
    ini.Put_Bool("MultiplayerDialogSettings", "AllyChangeAllowed", false);
    opt.MCVRedeploy = !m.coop;
    if (m.credits >= 0) opt.Credits = m.credits;
    else if (m.coop) opt.Credits = mode == 3 ? 20000 : mode == 24 ? 10000 : 5000;
    if (m.superweapons >= 0) opt.SWAllowed = m.superweapons != 2;
    if (m.superweapons == 1) {
// MINOR_SW
    } else if (m.superweapons == 2) {
// NO_SW
    }
    if (m.noNaval) {
// NO_NAVAL
    }
    if (m.coop || mode == 23) opt.Goodies = false;
    if (m.coop) Options.GameSpeed = opt.GameSpeed = 2;
    opt.FogOfWar = false;
    Scen->Special.IsFogOfWar = Special.IsFogOfWar = false;
    BuildLevel = 10;
    if (getenv("MO_ACTION_LOG"))
        fprintf(stderr, "mo-mission: %s mode=%d humans=%d enemies=%d difficulty=%d credits=%d\n",
                m.file, mode, n, m.count, difficulty, opt.Credits);
    return true;
}

static void MOApplyMissionColors(const MOSpecialMissionData &m, const int *playerColors)
{
    // The client exposes 13 colors. The network's lobby tables only hold 8.
    static const char *const names[] = {
        "Teal", "Red", "LightBlue", "Green", "Purple", "Gold", "NeonBlue",
        "Orange", "Magenta", "Russet", "DarkGreen", "Crimson", "Sky"
    };
    const int n = Session.Players.Count();
    for (int i = 0; i < n + m.count && i < Houses.Count(); ++i) {
        const int color = i < n ? playerColors[i] : m.enemy[i - n].color;
        int scheme = Fetch_Scheme_Index_By_Name(names[color], 53);
        if (scheme < 0 || scheme >= ColorSchemes.Count() || !ColorSchemes[scheme]) continue;
        HouseClass *house = Houses[i];
        house->Scheme = scheme;
        house->FUN_0050B840();
        house->Update_Laser_Color();
    }
}
}

// Only the first two starts belong to players. Enemy waypoints are still
// read from the unmodified scenario when the match actually starts.
bool MO_HasMissionOpponents(const char *filename)
{
    return MOFindMission(filename) != NULL;
}

// Snapshot used by the lobby only. Do not change the saved skirmish or
// network defaults when displaying the mission's fixed rules.
extern "C" int mo_mission_info(int *v)
{
    if (!v || !Session.MPGameMode || (Session.Type != GAME_SKIRMISH && Session.Type != GAME_IPX))
        return 0;
    const int mode = Session.MPGameMode->MPModeIndex;
    const bool coop = mode == 3 || mode == 24 || mode == 25;
    if (!coop && (mode < 21 || mode > 23)) return 0;
    const int index = Session.Options.ScenarioIndex;
    const auto *m = MOFindMission(Session.ScenarioFileName);
    if (!m && index >= 0 && index < Session.Scenarios.Count())
        m = MOFindMission(Session.Scenarios[index]->Get_Filename());
    if (!m || m->coop != coop) return 0;
    v[0]=m->count;
    v[1]=m->credits>=0 || !coop ? m->credits : (mode==3 ? 20000 : mode==24 ? 10000 : 5000);
    v[2]=m->superweapons;
    v[3]=Session.Type==GAME_SKIRMISH ? 1 : Session.Players.Count();
    v[4]=m->sides;
    v[5]=m->colors;
    v[6]=coop;
    v[7]=Session.Type==GAME_SKIRMISH;
    v[8]=m->noNaval;
    return mode;
}
