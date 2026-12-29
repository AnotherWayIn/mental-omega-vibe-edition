# SPDX-License-Identifier: GPL-3.0-or-later
"""Read a valid neighborhood once for both visibility masks during reveals."""
from pathlib import Path
import re


def integrate(change):
    src = Path("vendor/ra2-decomp/src")
    tactical = (src / "tactical.cpp").read_text(encoding="latin1")
    start = tactical.index("int Tactical::Cell_Shadow(")
    shadow = tactical[start:tactical.index("return(value);", start)]
    # Take the table and bit assignments from the same code as the fallback.
    table = shadow[shadow.index("static char const _shadow"):shadow.index("};") + 2]
    directions = re.findall(
        r"c = cell \+ Cell\(([+-]?\d+), ([+-]?\d+)\);\s*"
        r"if \(!Map\[c\]\.(IsFogMapped|IsMapped)\) index \|= (0x[\da-fA-F]+);",
        shadow,
    )
    fog, shroud = [
        [(int(x), int(y), int(bit, 16)) for x, y, field, bit in directions if field == flag]
        for flag in ("IsFogMapped", "IsMapped")
    ]
    ring = {(x, y) for x in (-1, 0, 1) for y in (-1, 0, 1) if x or y}
    if (fog != shroud or {(x, y) for x, y, _ in fog} != ring
            or sorted(bit for _, _, bit in fog) != [1 << i for i in range(8)]
            or shadow.count("value = _shadow[index];") != 2):
        raise ValueError("Review Cell_Shadow before pairing fog and shroud lookups")
    checks = " ||\n\t\t    ".join(
        f"!include_cell({x} + ({y}) * MAP_CELL_H, 0x{bit:02x}u)" for x, y, bit in fog
    )
    # Leave the two original calls in their original order on fallback.
    # In particular, looking up a hole through Map[at] sets InvalidCell.CellID.
    paired = """signed char shadow_pair = 0, fog_pair = 0;
    const bool paired = [&]() -> bool {
        if (!cellptr->IsMapped || !cellptr->IsFogMapped ||
            (unsigned)(cell.X - 1) >= MAP_CELL_W - 2 ||
            (unsigned)(cell.Y - 1) >= MAP_CELL_H - 2) return false;
        const int slot = cell.X + cell.Y * MAP_CELL_H;
        if (Map.Array[slot] != cellptr) return false;
        unsigned shroud = 0, fog = 0;
        auto include_cell = [&](int offset, unsigned bit) -> bool {
            CellClass const *nearby = Map.Array[slot + offset];
            if (!nearby) return false;
            shroud |= !nearby->IsMapped ? bit : 0u;
            fog |= !nearby->IsFogMapped ? bit : 0u;
            return true;
        };
        if (""" + checks + """) return false;
        """ + table + """
        shadow_pair = _shadow[shroud];
        fog_pair = _shadow[fog];
        return true;
    }();
    """
    display = (src / "display.cpp").read_text(encoding="latin1")
    start = display.index("bool DisplayClass::RevealFogShroud(")
    original = display[start:display.index("if (fframe != cellptr->FogFrame)", start)]
    first = "signed char sframe = TacticalMap->Cell_Shadow(cell, false);"
    second = "signed char fframe = TacticalMap->Cell_Shadow(cell, true);"
    if original.count(first) != 1 or original.count(second) != 1:
        raise ValueError("Review RevealFogShroud before pairing visibility masks")
    updated = original.replace(first, paired + first.replace("= ", "= paired ? shadow_pair : "))
    updated = updated.replace(second, second.replace("= ", "= paired ? fog_pair : "))
    change("src/display.cpp", original, updated,
           "read both visibility masks in one pass on mapped cells with eight valid neighbors.")
