// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <algorithm>
#include <cstdint>
#include <iterator>
#include <string_view>

namespace mo_art {
namespace specialists {

// The 132 remaining rulesmo.ini infantry and 57 mission-specific variants.
// Rows select a silhouette, not a class change. All four facings for a role
// are adjacent within a sheet. Keep decoys visually identical to their targets.
//  0– 7  medic, technician, agent, bomber, brute, initiate, psionic officer, archer
//  8–15  commando, sniper, masked sniper, cyborg, officer, jetpack, astronaut, psionic
// 16–23  riot, missile, lancer, knight, hover scout, infiltrator, melee, winged
// 24–31  general, statesman, worker, civilians, winter civilians, armed civilian
// 32–39  dog, bear, beetle, raven, tiger, pig, cow, quad
// 40–47  deer, monkey, alligator, camel, sheep, seal, elephant, kangaroo
// 48–55  tyrannosaur, brontosaur, tapir, hyena, bison, polar bear, lion, cyberdog
struct Entry {
    std::string_view id;
    int row;
    int originalGroup=-1; // Mission aliases of rifle or heavy troops.
};
inline constexpr Entry roster[]={
    {"ADOG",32},         {"AIMORA",9},        {"ALL",42},          {"AMEDIC",0},
    {"ARMR",13},         {"ARND",31},         {"ARSO",3},          {"ASIEG",12},
    {"ASSN",11},         {"ASSNE",11},        {"ATANY",8},         {"BANE",17},
    {"BANE_N",17},       {"BEETLE",34},       {"BIKE",39},         {"BISON",52},
    {"BLACKGEN",24},     {"BRUTE",4},         {"BRUTM",4},         {"BRUTS",4},
    {"BRUTV",4},         {"CAML",43},         {"CARV",24},         {"CBRIS",14},
    {"CDOG",32},         {"CHITZ",55},        {"CIV1",28},         {"CIV2",27},
    {"CIV3",27},         {"CIV4",31},         {"CIVA",31},         {"CIVB",31},
    {"CIVBBP",27},       {"CIVBBR",27},       {"CIVBF",28},        {"CIVBFM",27},
    {"CIVBTM",27},       {"CIVC",31},         {"CIVSF",30},        {"CIVSFM",29},
    {"CIVSTM",29},       {"CIVX1",28},        {"CIVX2",27},        {"CIVX3",27},
    {"CIVX4",28},        {"CIVX5",30},        {"CIVX6",30},        {"CIVX7",29},
    {"CLAIR",21},        {"CLAIRAI",21},      {"CLNT",31},         {"COVE",18},
    {"COW",38},          {"CSIEG",12},        {"CTECH",1},         {"CTECHM",1},
    {"CYBO",11},         {"CYCOM",11},        {"DEER",40},         {"DEVI",10},
    {"DNOA",48},         {"DNOB",49},         {"DOG",32},          {"DREZNOV",9},
    {"DUNE",20},         {"DUPL",21},         {"D_CLAIR",21},      {"D_COVE",18},
    {"D_KNIGHT",19},     {"EAST1",24},        {"EAST2",24},        {"EASTX1",24},
    {"EASTX2",24},       {"EASTX3",21},       {"EINS",1},          {"ELEPHANT",46},
    {"EUREKA",15},       {"GBEAR",33},        {"GYRO",23},         {"HARP",7},
    {"HIJACKER",2},      {"HUNTR",22},        {"HYENA",51},        {"INIT",5},
    {"INTRUDER",21},     {"INTRUDERX",21},    {"INTRUDERX1",21},   {"INTRUDERX2",21},
    {"INTRUDERX3",21},   {"IVAN",3},          {"JOSH",41},         {"JUMPJET",13},
    {"KANGAROO",47},     {"KAOS",34},         {"KINGS",19},        {"KNIGHT",19},
    {"KRUKOV",12},       {"LIBRA",15},        {"LIBRA1",15},       {"LIBRA2",15},
    {"LIBRA3",15},       {"LIBRA4",15},       {"LIBRA5",15},       {"LIBRA6",15},
    {"LIBRA7",15},       {"LIBRA8",15},       {"LIBRAE",15},       {"LIBRAK",15},
    {"LIBRAS",15},       {"LIBRC",15},        {"LIBRC2",15},       {"LIBRD",15},
    {"LION",54},         {"LUNR",14},         {"MORALES",9},       {"MOTHRA",35},
    {"MOTOR",39},        {"MUMY",4},          {"PENTCLEG",12,2},   {"PENTGENX",24},
    {"PIG",37},          {"POLARB",53},       {"PRES",25},         {"PROS",5},
    {"REPU",21},         {"REZNOV",9},        {"RHAD",31},         {"RIOT",16},
    {"RMNV",25},         {"SAMA",21},         {"SAVG",4},          {"SBTR",21},
    {"SCRG",19},         {"SEL",45},          {"SHEEP",44},        {"SIBFIN",9},
    {"SICALI",8},        {"SIEG",12},         {"SLAV",26},         {"SPY",2},
    {"SP_ADOG",32},      {"SP_BRUTE",4},      {"SP_DESOR",12,2},   {"SP_DUNE",20},
    {"SP_FLAMER",12,2},  {"SP_GGI",17,2},     {"SP_HARP",7},       {"SP_INIT",5},
    {"SP_JUMPJET",13},   {"SP_KAOS",34},      {"SP_SHK",12,2},     {"SP_STALKER",21},
    {"SP_VIRUS",10},     {"SSRV",2},          {"STALKER",21},      {"STLN",31},
    {"SUPR",3},          {"SVOLKOV",11},      {"SYNC",22},         {"SYNC_N",22},
    {"TANY",8},          {"TAPIR",50},        {"TERROR",3},        {"TIGER",36},
    {"UNDER",18},        {"URAGAN",13},       {"VIRUS",10},        {"VIRUSX",10},
    {"VLADIMIRX",24},    {"VOLKOV",11},       {"VOLKOVE",11},      {"WASP",23},
    {"WTIGR",36},        {"XC",4},            {"XE2",21,0},        {"XFLAKT",17,2},
    {"XKRUKOV",12},      {"XREZNOV",9},       {"YCTECH",1},        {"YDOG",55},
    {"YOU",5},           {"YUNRU",15},        {"YUNRU1",15},       {"YURI",6},
    {"YURIPR",6},        {"YURIX",6},         {"YURIX2",6},        {"ZORB",20},
    {"ZORB_N",20},
};

constexpr std::size_t maxLength=10;
constexpr bool valid() {
    std::uint64_t used=0;
    for (std::size_t i=0;i<std::size(roster);++i) {
        const auto &e=roster[i];
        if (e.id.empty() || e.id.size()>maxLength || (i && roster[i-1].id>=e.id)) return false;
        if (e.row<0 || e.row>=56) return false;
        used|=std::uint64_t(1)<<e.row;
    }
    return used==(std::uint64_t(1)<<56)-1;
}
static_assert(valid(), "Keep specialist names unique and sorted and cover every atlas row");

inline const Entry *find(const char *id) {
    if (!id || !*id) return nullptr;
    char key[maxLength];
    std::size_t n=0;
    while (*id) {
        if (n==sizeof key) return nullptr;
        const char c=*id++;
        key[n++]=(c>='a' && c<='z') ? char(c-'a'+'A') : c;
    }
    const std::string_view name(key,n);
    const auto *it=std::lower_bound(std::begin(roster),std::end(roster),name,
        [](const Entry &entry,std::string_view value) { return entry.id<value; });
    return it!=std::end(roster) && it->id==name ? it : nullptr;
}

} // namespace specialists

inline int specialist(const char *id) {
    const auto *entry=specialists::find(id);
    return entry ? entry->row : -1;
}

inline int campaignTroop(const char *id) {
    const auto *entry=specialists::find(id);
    return entry ? entry->originalGroup : -1;
}

} // namespace mo_art
