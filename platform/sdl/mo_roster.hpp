// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <algorithm>
#include <iterator>
#include <string_view>

namespace mo_art {

// INI names are case-insensitive. The longest ID below is FENGINEER.
// Reject longer names in full so map-specific variants keep their own art.
inline std::string_view rosterId(const char *id, char (&key)[9]) {
    if (!id) return {};
    std::size_t n = 0;
    while (*id) {
        if (n == sizeof key) return {};
        char c = *id++;
        key[n++] = c >= 'a' && c <= 'z' ? char(c - 'a' + 'A') : c;
    }
    return {key, n};
}

inline int structure(const char *id) {
    char key[9];
    auto s = rosterId(id, key);
    struct Entry { std::string_view id; int cell; };
    static constexpr Entry entries[] = {
#define MO_STRUCTURE(id, cell, side, w, h) {#id,cell},
#include "mo_structure_list.inc"
#undef MO_STRUCTURE
    };
    static constexpr auto byName=[](const auto &a,std::string_view b) {return a.id<b;};
    // Only share the image explicitly selected in rulesmd.ini.
    static constexpr struct Alias {std::string_view id,image;} aliases[]={
        {"FABARRB","FABARR"},
        {"FACOMPAI","FACOMP"},
        {"FAINHIB","FAINHI"},
        {"FAWEAPB","FAWEAP"},
        {"FAYARDAI","FAYARD"},
        {"GAPILEB","GAPILE"},
        {"GAWEAPB","GAWEAP"},
        {"GAYARDAI","GAYARD"},
        {"NABNKRR","NABNKR"},
        {"NAHANDB","NAHAND"},
        {"NATBNKK","NATBNK"},
        {"NAWEAPB","NAWEAP"},
        {"NAYARDAI","NAYARD"},
        {"YABRCKB","YABRCK"},
        {"YAHADEAI","YAHADE"},
        {"YAPOWRB","YAPOWR"},
        {"YAPSYTAI","YAPSYT"},
        {"YARIFTAI","YARIFT"},
        {"YAWEAPB","YAWEAP"},
        {"YAYARDAI","YAYARD"},
    };
    auto a=std::lower_bound(std::begin(aliases),std::end(aliases),s,byName);
    if (a!=std::end(aliases) && a->id==s) s=a->image;
    auto e=std::lower_bound(std::begin(entries),std::end(entries),s,byName);
    if (e!=std::end(entries) && e->id==s) return e->cell;
    // Exact rulesmo.ini IDs, indexed from the top left of structures.png.
    // CABARR01/02 are anti-tank obstacles. CABUNK01..04 are bunkers.
    if (s == "CASTON" ||
        s == "CABUNK01" || s == "CABUNK02" || s == "CABUNK03" || s == "CABUNK04") return 0;
    if (s == "NASPOT" || s == "GASNPR" || s == "YASPOT" || s == "FASPOT" || s == "CAGARD") return 1;
    if (s == "NAHOSP") return 2;
    if (s == "CAARMY01" || s == "CAARMY02" || s == "CAARMY03" || s == "CAARMY04" ||
        s == "CACTNT" || s == "CATENT02" || s == "CATENT03" || s == "CATENT04" ||
        s == "CATENT05" || s == "CATENT06" || s == "CATENT07" || s == "GABARR") return 3;
    if (s == "NAPILE") return 4;
    if (s == "GAFACT" || s == "NAFACT") return 5;
    if (s == "GAPWR" || s == "NAPWR" || s == "GAAPP" || s == "NAAPP") return 6;
    if (s == "GAREF" || s == "NAREF") return 7;
    if (s == "NATCOIL") return 9;
    if (s == "NACONY") return 11;
    if (s == "CAFRMA" || s == "CAHSE01" || s == "CAHSE02" || s == "CAHSE03" ||
        s == "CAHSE04" || s == "CAHSE07" || s == "CALOND01") return 12;
    if (s == "CAWARE" || s == "CAWARE2" || s == "CAWARS" || s == "CAWHSE" ||
        s == "CANEWY20" || s == "CANEWY21" || s == "CANHSE01" || s == "CANHSE02" ||
        s == "CADWAR" || s == "CADWARB" || s == "CASTOR02") return 13;
    if (s == "CACHIG03" || s == "CACITY01F" || s == "CACITY02F" ||
        s == "CANEWY06" || s == "CANEWY07" || s == "CANEWY08" || s == "CATEXS06" ||
        s == "CATEXS07" || s == "CATEXS08" || s == "CATEXS08B" || s == "CATEXS09") return 14;
    return -1;
}

inline int troop(const char *id) {
    char key[9];
    const auto s = rosterId(id, key);
    // Row 1 is the running pose for row 0. Preserve specialists and heroes
    // whose weapons or silhouettes do not match any of the three groups.
    if (s == "E1" || s == "E2" || s == "GHOST" || s == "SNIPE") return 0;
    if (s == "SHK" || s == "SHOCK" || s == "FLAKT" || s == "GGI" || s == "FLAMER" ||
        s == "DESO" || s == "DESOR" || s == "ENFO" || s == "CLEG" ||
        s == "AICLEG" || s == "RAIL") return 2;
    if (s == "ENGINEER" || s == "SENGINEER" || s == "YENGINEER" || s == "FENGINEER") return 3;
    return -1;
}

} // namespace mo_art
