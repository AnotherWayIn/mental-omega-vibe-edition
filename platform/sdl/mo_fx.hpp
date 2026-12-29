// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <algorithm>
#include <iterator>
#include <string_view>

namespace mo_art {
namespace fx {

// Exact animation type IDs from rulesmd.ini, not fragments of INI names.
// The category follows the weapon, warhead or environment using the effect,
// plus its artmd.ini image, palette and report. Keep unsupported animations
// intact, including death sequences, status icons, projectiles and tiled bolts.
// EXP, EXPLOSION and FIREBALL are stand-alone renderer test IDs.
//
// 0 explosion   1 gunfire    2 fire      3 smoke       4 water
// 5 electrical  6 psionic    7 plasma    8 earth
struct Entry {
    std::string_view name;
    int category;
};
inline constexpr Entry roster[]={
    {"ABRMEXP",0},          {"ANTAEXP",0},          {"ANTAEXP2",0},         {"ANTAEXPB",0},
    {"ANTAEXPB2",0},        {"APGUNFIRE",1},        {"APMUZZLE",1},         {"APMUZZLEE",1},
    {"APOCEXP",0},          {"APOCMUZZLE_E",1},     {"APOCMUZZLE_N",1},     {"APOCMUZZLE_NE",1},
    {"APOCMUZZLE_NW",1},    {"APOCMUZZLE_S",1},     {"APOCMUZZLE_SE",1},    {"APOCMUZZLE_SW",1},
    {"APOCMUZZLE_W",1},     {"ARMOREXP",7},         {"ARMUZZLE",1},         {"ASWEXP",4},
    {"BARREXP",0},          {"BFIRE",7},            {"BFIRE01",2},          {"BFIRE02",2},
    {"BFIRE03",2},          {"BFIRE04",2},          {"BFIRE05",2},          {"BFIRE06",2},
    {"BLIMPEXP",0},         {"BLIMPEXPE",0},        {"BLUEXP",7},           {"BOUTSMOKE",3},
    {"BRRLEXP1",0},         {"BRRLEXP2",0},         {"BSHIPEXP",0},         {"BURNEXP",0},
    {"BURNEXP2",0},         {"BURNEXP2R",0},        {"BURNEXPR",0},         {"CGRNMUZ",1},
    {"CHRONOWAVE",6},       {"CHRONOWAVEE",6},      {"CHRPMUZZ",7},         {"COILMUZZ",5},
    {"COLEXP",0},           {"CRIVEXP",0},          {"CRIVEXP2",0},         {"CRYEXPB",7},
    {"CRYEXPS",7},          {"CRYOMUZZ",7},         {"CRYOMUZZB",7},        {"CSMOKE",3},
    {"CYPLASM",7},          {"DBRIEXP1",0},         {"DBRIEXP1F",0},        {"DBRIEXP2",0},
    {"DBRIEXP2F",0},        {"DEMTEXP",0},          {"DEMTEXPB",0},         {"DEMTEXPC",0},
    {"DESTEXP",0},          {"DESTEXPB",0},         {"DFLYMUZ",5},          {"DIG",8},
    {"DIGLUNR",8},          {"DIGPA",8},            {"DIGPB",8},            {"DIGPLA",8},
    {"DOMRING",6},          {"DRAINEXP",0},         {"DURASMOKE",3},        {"ELITGUN",1},
    {"ENFOMUZ",1},          {"EXP",0},              {"EXP5",0},             {"EXP5E",0},
    {"EXPLOCENT",0},        {"EXPLOGRUM",0},        {"EXPLOLB",5},          {"EXPLOLRG",0},
    {"EXPLOMED",0},         {"EXPLOSION",0},        {"EXPLOSML",0},         {"FGEXP3",0},
    {"FINPIFF",1},          {"FIRE01",2},           {"FIRE01UN",2},         {"FIRE02",2},
    {"FIRE02UN",2},         {"FIRE03",2},           {"FIRE03UN",2},         {"FIRE1",2},
    {"FIRE1S",2},           {"FIRE1SX",2},          {"FIRE2",2},            {"FIRE2S",2},
    {"FIRE3",2},            {"FIRE3S",2},           {"FIREBALL",0},         {"FIREBLST",0},
    {"FIREBLSTS",0},        {"FLAKBIG",0},          {"FLAKMED",0},          {"FLAKMEDB",0},
    {"FLAKMUZ",1},          {"FLAKSML",0},          {"FLASHMUZ",1},         {"FSMOKE",3},
    {"FSTART01",0},         {"FSTART02",0},         {"FSTART03",0},         {"FSTART04",0},
    {"FSTART05",0},         {"FSTART06",0},         {"GBLDEXP1",0},         {"GBLDEXP10",0},
    {"GBLDEXP2",0},         {"GBLDEXP3",0},         {"GBLDEXP4",0},         {"GBLDEXP5",0},
    {"GBLDEXP6",0},         {"GBLDEXP7",0},         {"GBLDEXP8",0},         {"GBLDEXP9",0},
    {"GCMUZZLE",1},         {"GMUZZLEFLASH_E",1},   {"GMUZZLEFLASH_N",1},   {"GMUZZLEFLASH_NE",1},
    {"GMUZZLEFLASH_NW",1},  {"GMUZZLEFLASH_S",1},   {"GMUZZLEFLASH_SE",1},  {"GMUZZLEFLASH_SW",1},
    {"GMUZZLEFLASH_W",1},   {"GOLDMUZ",1},          {"GONFIRE1",0},         {"GONFIRE2",0},
    {"GTMUZZLE",1},         {"GUNFIRE",1},          {"GUNFIRESH",1},        {"GUNMUZ",1},
    {"GVTMUZZLE",1},        {"H2O_EXP1",4},         {"H2O_EXP2",4},         {"H2O_EXP3",4},
    {"HAILMUZ",1},          {"HAMMUZZ",1},          {"HELIMUZ",1},          {"HELIMUZE",1},
    {"HINDRFX",6},          {"HINDWAVE",6},         {"HINDWAVEB",6},        {"HINDWAVEC",6},
    {"HOWIEXPA",0},         {"HOWIEXPB",0},         {"HOWIEXPC",0},         {"HTRKPUFF",3},
    {"ICEFX",7},            {"ICEFX2",7},           {"ICEFX3",7},           {"ICEMUZZ",7},
    {"ICEMUZZSH",7},        {"INITFIRE",6},         {"INITMUZ",6},          {"JAGDFIRE",1},
    {"JMUZZLEFLASH_E",1},   {"JMUZZLEFLASH_N",1},   {"JMUZZLEFLASH_NE",1},  {"JMUZZLEFLASH_NW",1},
    {"JMUZZLEFLASH_S",1},   {"JMUZZLEFLASH_SE",1},  {"JMUZZLEFLASH_SW",1},  {"JMUZZLEFLASH_W",1},
    {"KAOSEXP",0},          {"KELECBOOM",5},        {"KTSTLEXP",5},         {"KTSTLEXP2",5},
    {"KTSTLEXPX",5},        {"LGRYSMK1",3},         {"LIONHEXP",0},         {"LOMUZZLE",1},
    {"LOMUZZLEX",1},        {"LUNAREXP",0},         {"MARAEXP",0},          {"MGMUZZLE",1},
    {"MGUN-E",1},           {"MGUN-N",1},           {"MGUN-NE",1},          {"MGUN-NW",1},
    {"MGUN-S",1},           {"MGUN-SE",1},          {"MGUN-SW",1},          {"MGUN-W",1},
    {"MINDCNTL",6},         {"MINDCNTLE",6},        {"MINFIRE01",2},        {"MINFIRE02",2},
    {"MINIMISS",0},         {"MININUKE",0},         {"MISSANIM",0},         {"MORTEXP",0},
    {"MUZZLEARTY_E",1},     {"MUZZLEARTY_N",1},     {"MUZZLEARTY_NE",1},    {"MUZZLEARTY_NW",1},
    {"MUZZLEARTY_S",1},     {"MUZZLEARTY_SE",1},    {"MUZZLEARTY_SW",1},    {"MUZZLEARTY_W",1},
    {"MUZZLEFLASHB_E",1},   {"MUZZLEFLASHB_N",1},   {"MUZZLEFLASHB_NE",1},  {"MUZZLEFLASHB_NW",1},
    {"MUZZLEFLASHB_S",1},   {"MUZZLEFLASHB_SE",1},  {"MUZZLEFLASHB_SW",1},  {"MUZZLEFLASHB_W",1},
    {"MUZZLEFLASH_E",1},    {"MUZZLEFLASH_N",1},    {"MUZZLEFLASH_NE",1},   {"MUZZLEFLASH_NW",1},
    {"MUZZLEFLASH_S",1},    {"MUZZLEFLASH_SE",1},   {"MUZZLEFLASH_SW",1},   {"MUZZLEFLASH_W",1},
    {"MUZZLESHIN_E",1},     {"MUZZLESHIN_N",1},     {"MUZZLESHIN_NE",1},    {"MUZZLESHIN_NW",1},
    {"MUZZLESHIN_S",1},     {"MUZZLESHIN_SE",1},    {"MUZZLESHIN_SW",1},    {"MUZZLESHIN_W",1},
    {"NAPALM1",2},          {"NAPALM2",2},          {"NAPALMF",2},          {"NAUTEXP",0},
    {"NEUTREXP",7},         {"NPLMEXP",0},          {"NPLMEXPF",0},         {"NUKEPUFF",3},
    {"NUKEPUFFB",3},        {"OILDEXPL",0},         {"ORCAEXP1",0},         {"ORCAEXP2",0},
    {"PBURNEXP",0},         {"PBURNEXP2",0},        {"PDFXLOC",6},          {"PERUNBOLT",5},
    {"PIFF",1},             {"PIFFE",1},            {"PIFFPIFF",1},         {"PIFFPIFFE",1},
    {"PIFFV",1},            {"PIFFX2",1},           {"PIFFX2E",1},          {"PIFPIF",1},
    {"PIFPIFE",1},          {"PLSM",6},             {"PLSMRING1",6},        {"PLSMRING2",6},
    {"PLSMTC",7},           {"PODRING",6},          {"PODRINGE",6},         {"PROFX",7},
    {"PROFXSM",7},          {"PULSEFX1",7},         {"PULSEFX2",7},         {"RAILMUZZ",7},
    {"RAILTMUZ",7},         {"RAZGREN",0},          {"RAZMUZ",1},           {"REAPMUZ",1},
    {"REDFIRE",1},          {"REPUEXPA",6},         {"REPUEXPB",6},         {"REPUWAVE",6},
    {"RESRING",6},          {"RESRING2",6},         {"RFMUZZLE",1},         {"RIFFMUZZ",7},
    {"RIFFMUZZ2",7},        {"RIGDIGA",8},          {"RIGDIGB",8},          {"RING1",6},
    {"RIOTFX",1},           {"RIOTMUZZ",1},         {"RUPTEXP",0},          {"SEEKEXP",0},
    {"SGRYSMK1",3},         {"SMKPUFF",3},          {"SMKPUFFB",3},         {"SMOKE2",3},
    {"SMOKE3",3},           {"SMOKE4",3},           {"SMOKEBOM",3},         {"SMOKESCRN",3},
    {"SMOKESMAL",3},        {"SMOKEY",3},           {"SMOKEY2",3},          {"SMOKEY3",3},
    {"SMOKEY4",3},          {"SMOKEY5",3},          {"SMOKTRL",3},          {"SNIPMUZZ",1},
    {"SQDWAKE",4},          {"SQUIDEXP",4},         {"SSMOKE",3},           {"STAKMUZA",1},
    {"STAKMUZB",1},         {"STDEMPFX",5},         {"STDMUZZ",5},          {"STUNMUZ",5},
    {"STUNPIFF",5},         {"SYNCSPARK",5},        {"S_BANG16",0},         {"S_BANG24",0},
    {"S_BANG34",0},         {"S_BANG48",0},         {"S_BRNL20",0},         {"S_BRNL30",0},
    {"S_BRNL40",0},         {"S_BRNL58",0},         {"S_CLSN16",0},         {"S_CLSN22",0},
    {"S_CLSN30",0},         {"S_CLSN42",0},         {"S_CLSN58",0},         {"S_TUMU22",0},
    {"S_TUMU30",0},         {"S_TUMU42",0},         {"S_TUMU60",0},         {"TANKEXP1",0},
    {"TANKEXP2",0},         {"TANKEXPE",0},         {"TNKIMPCT",5},         {"TORPMUZZ",1},
    {"TSLAEXP",5},          {"TSLAEXPE",5},         {"TSTCHRG",5},          {"TSTIMPCT",5},
    {"TSTLEXP",5},          {"TTNKMUZ",5},          {"TWLT026",0},          {"TWLT036",0},
    {"TWLT050",0},          {"TWLT070",0},          {"TWLT070B",0},         {"TWLT100",0},
    {"TWLT100B",0},         {"TYPHEXP",0},          {"TYRGREN",0},          {"TYRGRENB",0},
    {"UCFLAK",1},           {"UCFLASH",1},          {"UNITEXPL1",0},        {"UNITEXPL1R",0},
    {"UNITEXPL2",0},        {"UNITEXPL2R",0},       {"UNITEXPL3",0},        {"UNITEXPL3R",0},
    {"UNITEXPL4",0},        {"UNITEXPL4R",0},       {"UNITEXPL5",0},        {"UNITEXPL5R",0},
    {"UNITEXPL6",0},        {"UNITEXPL6R",0},       {"URANBOOM",0},         {"VEMUZAPOC",1},
    {"VEMUZZLE",1},         {"VEMUZZLESH",1},       {"VLKIMPCT",5},         {"VLKMUZZLE",1},
    {"VTEXPLOD",0},         {"VTEXPLODE",0},        {"VTMUZZLE",1},         {"WAKE1",4},
    {"WAKE2",4},            {"WCLBOLT1",5},         {"WCLBOLT2",5},         {"WCLBOLT3",5},
    {"WORMQFX",5},          {"XGRYGOLD",0},         {"XGRYMED1",0},         {"XGRYMED2",0},
    {"XGRYMEDR",0},         {"XGRYMEDS",0},         {"XGRYSML1",0},         {"XGRYSML2",0},
    {"XGRYSMLT",0},         {"YURICNTL",6},         {"YURICNTLE",6},
};

constexpr std::size_t maxLength=15;
constexpr bool valid() {
    unsigned used=0;
    for (std::size_t i=0;i<std::size(roster);++i) {
        const auto &e=roster[i];
        if (e.name.empty() || e.name.size()>maxLength || (i && roster[i-1].name>=e.name)) return false;
        if (e.category<0 || e.category>8) return false;
        used|=1u<<e.category;
    }
    return used==0x1ff;
}
static_assert(valid(), "Keep animation IDs sorted, unique and assigned to the correct atlas range");

} // namespace fx

inline int effect(const char *id) {
    if (!id || !*id) return -1;
    char key[fx::maxLength];
    std::size_t n=0;
    while (*id) {
        if (n==sizeof key) return -1;
        const char c=*id++;
        key[n++]=(c>='a' && c<='z') ? char(c-'a'+'A') : c;
    }
    const std::string_view name(key,n);
    const auto *it=std::lower_bound(std::begin(fx::roster),std::end(fx::roster),name,
        [](const fx::Entry &entry,std::string_view value) { return entry.name<value; });
    return it!=std::end(fx::roster) && it->name==name ? it->category : -1;
}

} // namespace mo_art
