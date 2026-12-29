# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the unmodified Digital Demon via native player move and click inputs.

The default run requires an actual victory. Use --checkpoint A,
--checkpoint B or --checkpoint C to require the corresponding story objectives and stop
before the next assault. These runs start from the opening on Easy.
The separate --evacuation-save test loads a native checkpoint and plays
only the final encounter through the victory scene.
"""
from pathlib import Path
import argparse
import hashlib
import json
import re
import subprocess
import tempfile

here = Path(__file__).resolve().parent
app = here.parents[1] / 'Mental Omega Native.app' / 'Contents'


def check_assets(game):
    """Check that the copy being exercised matches the local mission and rules."""
    from content import Mix, data

    if any(p.name.lower() == 'ademon.map' for p in game.iterdir()):
        raise ValueError('Loose override of Digital Demon')
    archive_paths = sorted(game.glob('expandmd*.mix'), reverse=True)
    for path in archive_paths:
        scenario = Mix(path).get('ADEMON.MAP')
        if scenario is None:
            continue
        if scenario != data('ADEMON.MAP'):
            raise ValueError('Digital Demon differs from local original in ' + path.name)
        print(path.name, 'ADEMON.MAP SHA-256', hashlib.sha256(scenario).hexdigest())
        break
    else:
        raise ValueError('ADEMON.MAP missing from expansion archives')
    for name in ('rules', 'art', 'ai'):
        if (game / (name+'md.ini')).read_bytes() != data(name+'mo.ini'):
            raise ValueError('Original data check failed for ' + name)


def player_orders():
    orders = []

    def move(frame, ids, x, y):
        for offset, unit in enumerate(ids.split()):
            orders.append((frame+2*offset, f'moveplayer {unit} all {x} {y}'))

    def click(frame, ids, target, x=None, y=None, radius=None):
        point = '' if x is None else f' {x} {y}'
        if radius is not None:
            point += f' {radius}'
        for offset, unit in enumerate(ids.split()):
            orders.append((frame+2*offset, f'clickplayer {unit} all {target}{point}'))

    # Use Norio and the Rocketeers to cover the ground escort. Move the
    # scientist only after receiving control and clearing the initial roads.
    air = 'ARMR JUMPJET'
    escort = 'KTNK HOWI TENGU AHMV GHOST ENFO GGI AMEDIC'
    move(1100, air, 43, 95)
    move(1130, escort, 42, 97)
    move(1640, air, 54, 89)
    move(1760, escort, 54, 92)
    move(2320, air, 67, 80)
    move(2460, escort, 67, 82)
    move(2750, 'SSRV', 45, 95)
    move(2920, air, 80, 60)
    move(3100, escort, 79, 60)
    move(3570, 'SSRV', 58, 89)
    move(3600, air, 95, 41)
    move(3800, escort, 95, 41)
    move(4450, 'SSRV', 77, 67)
    # Keep the scientist west of the Chinese bunker while the escort
    # covers the bend. Rejoin the column at the base entrance.
    move(4630, air, 87, 58)
    move(4910, 'SSRV', 80, 60)
    move(5260, 'SSRV', 94, 43)
    move(5470, air, 95, 42)
    click(5850, 'SSRV', 'CAKANE05')
    # Consolidate the defenders along the southern base entrance.
    move(6950, 'KTNK BLZZ GHOST JUMPJET HOWI', 104, 41)
    move(7200, 'ARMR', 106, 46)
    # Withdraw the truck out of range of the incoming raiders. Send the
    # scientist and the ground assault team to the western approach to B.
    # Retain a garrison at the barracks while the Rocketeers train.
    move(9360, 'JUMPJET GGI ENFO E1 TENGU', 111, 39)
    ground = 'KTNK GHOST BLZZ HOWI'
    move(9430, ground, 95, 57)
    move(9432, 'ARMR', 90, 62)
    move(10110, 'AMWB', 103, 19)
    move(10150, ground + ' ARMR', 78, 77)
    move(10400, 'SSRV', 95, 57)
    move(11000, ground + ' ARMR', 60, 90)
    move(11200, 'SSRV', 79, 67)
    move(11500, 'ARMR KTNK GHOST', 60, 111)
    move(12100, 'SSRV', 60, 87)
    move(12200, 'KTNK GHOST', 67, 131)
    move(12400, 'HOWI BLZZ', 65, 134)
    move(12950, 'TENGU', 104, 29)
    # Destroy both anti-air missile batteries before committing the pilots.
    click(12980, 'KTNK BEAG', 'NASAM', 66, 134)
    click(13000, 'HOWI BLZZ', 'ATESLA', 71, 135)
    move(13010, 'SHAD', 60, 87)
    click(13100, 'GHOST', 'NASAM', 66, 142)
    click(13400, 'KTNK', 'NASAM', 66, 142)
    move(13600, 'JUMPJET', 60, 91)
    click(14500, 'SSRV', 'SHAD', 60, 87)
    move(15000, 'JUMPJET', 63, 130)
    click(15300, 'JUMPJET', 'TENGU', 67, 144)
    move(15500, 'ARMR', 62, 129)
    click(15570, 'JUMPJET', 'TENGU', 67, 144)
    click(15700, 'ARMR', 'GASNPR', 67, 129)
    click(15700, 'JUMPJET', 'ATESLA', 71, 135)
    click(15850, 'JUMPJET', 'ATESLA', 71, 142)
    click(16000, 'JUMPJET', 'GGI', 77, 135)
    # The northern garrison now faces another raid. Retreat the tech truck
    # along the cleared road while the air wing secures a landing zone.
    move(16110, 'AMWB', 95, 37)
    click(16130, 'JUMPJET', 'TENGU', 76, 137)
    click(16350, 'JUMPJET', 'TENGU', 76, 144)
    click(16550, 'JUMPJET', 'GGI', 77, 147)
    move(16550, 'AMWB', 80, 61)
    click(16720, 'JUMPJET', 'HOWI', 77, 135)
    click(16900, 'JUMPJET', 'GASNPR', 76, 148)
    move(17100, 'AMWB', 59, 86)
    click(17150, 'JUMPJET', 'HOWI', 62, 148)
    move(17300, 'SHAD', 63, 130)
    click(17400, 'JUMPJET', 'GASNPR', 62, 151)
    move(17600, 'JUMPJET', 68, 138)
    move(17900, 'AMWB', 35, 95)
    orders.append((17950, 'deploy SHAD'))
    click(18150, 'SSRV', 'CAKANE05B', 69, 139)
    move(19200, 'JUMPJET', 70, 145)
    # The first landing pad sits on the cliff. Relocate to the assembly floor
    # now that the transport and the road are clear of enemy ground fire.
    move(19750, 'AMWB', 60, 111)
    click(19900, 'SSRV', 'SHAD', 63, 130)
    move(19900, 'JUMPJET', 54, 102)
    move(20400, 'ARMR', 54, 106)
    move(20500, 'SHAD', 66, 136)
    move(20600, 'AMWB', 55, 109)
    orders.append((20900, 'deploy SHAD'))
    move(20900, 'JUMPJET', 53, 96)
    click(21150, 'SSRV', 'CAKANE05B', 69, 139)
    click(21500, 'SSRV', 'CAKANE05B', 69, 139)
    move(21600, 'JUMPJET', 54, 101)
    # Have Norio guard the truck on the western approach. The Kappa tanks
    # can cross open water elsewhere, but the truck cannot.
    click(22650, 'SSRV', 'SHAD', 66, 136)
    move(22820, 'JUMPJET', 59, 94)
    move(23400, 'JUMPJET', 53, 103)
    move(23700, 'AMWB', 23, 103)
    move(23705, 'ARMR', 26, 100)
    # Cover the transport's flight to C from the western flank.
    move(24200, 'JUMPJET', 61, 111)
    move(24610, 'JUMPJET', 67, 127)
    move(25100, 'JUMPJET', 72, 145)
    move(25200, 'SHAD', 70, 143)
    move(25500, 'JUMPJET', 82, 162)
    move(25600, 'SHAD', 81, 159)
    move(26000, 'JUMPJET', 85, 167)
    move(26200, 'SHAD', 104, 181)
    move(26600, 'JUMPJET', 103, 181)
    orders.append((27000, 'deploy SHAD'))
    click(27300, 'SSRV', 'CAKANE05C', 110, 181)
    move(27800, 'JUMPJET', 121, 181)
    # Engage the Shinbot here if it took the southern route. Otherwise
    # keep the defenders close to C and engage it on the way north.
    click(27850, 'KTNK BLZZ HOWI BFRT TENGU GHOST AHMV JUMPJET', 'SHINBOT', 139, 184, 28)
    move(28800, 'JUMPJET', 126, 184)
    move(29300, 'JUMPJET', 124, 173)
    move(29800, 'JUMPJET', 123, 189)
    move(30400, 'JUMPJET', 120, 181)
    # Board the scientist while the defenders protect the landing pad.
    click(30550, 'JUMPJET', 'EMPR', 130, 185)
    move(30700, 'VCARR', 103, 182)
    click(30800, 'SSRV', 'SHAD', 104, 181)
    move(30950, 'JUMPJET', 130, 185)
    move(31500, 'JUMPJET', 124, 194)
    south = 'KTNK BLZZ TENGU HOWI AHMV GHOST'
    # Leave the ground force on the southern road. Reinforce the air wing
    # from A and regroup in the west while the scientist flies to safety.
    move(32600, 'JUMPJET', 108, 183)
    move(32700, south, 140, 182)
    move(33200, 'JUMPJET', 74, 167)
    move(33800, 'JUMPJET', 60, 145)
    move(34400, 'JUMPJET', 56, 105)
    move(34900, 'JUMPJET', 57, 104)
    move(35000, south, 155, 168)
    move(35600, 'JUMPJET', 58, 104)
    move(36400, 'SHAD', 150, 187)
    move(36700, 'JUMPJET', 58, 104)
    move(36950, 'SHAD', 172, 160)
    move(37260, 'SHAD', 190, 148)
    move(37500, 'JUMPJET', 58, 106)
    move(37530, 'SHAD', 210, 130)
    orders.append((37940, 'deploy SHAD'))
    move(38000, 'JUMPJET', 59, 122)
    move(38110, 'SSRV', 211, 130)
    move(38450, 'JUMPJET', 63, 133)
    move(38500, 'ARMR', 61, 127)
    move(38610, 'VCARR', 145, 175)
    # Hold the western air wing on the Shinbot while Norio escorts the truck.
    move(38710, 'ARMR', 55, 103)
    move(38740, 'AMWB', 47, 95)
    move(38900, 'JUMPJET', 68, 131)
    click(39000, 'JUMPJET', 'SHINBOT', 74, 129, 23)
    click(39200, 'JUMPJET', 'SHINBOT', 74, 129, 16)
    move(39350, 'AMWB', 69, 81)
    move(39400, 'ARMR', 70, 80)
    click(39560, 'JUMPJET', 'SHINBOT', 74, 129, 23)
    move(40000, 'AMWB', 81, 63)
    move(40300, 'ARMR', 80, 63)
    move(40600, 'AMWB', 94, 41)
    move(40600, 'JUMPJET', 58, 93)
    move(40900, 'ARMR', 99, 37)
    move(41000, 'JUMPJET', 109, 31)
    move(41300, 'AMWB', 106, 30)
    move(41800, 'AMWB', 118, 39)
    move(41900, 'ARMR', 115, 38)
    move(42000, 'JUMPJET', 121, 46)
    move(42500, 'ARMR', 126, 56)
    move(42700, 'JUMPJET', 134, 54)
    move(42900, 'AMWB', 128, 56)
    move(43700, 'ARMR', 135, 56)
    move(44000, 'JUMPJET', 139, 59)
    move(45000, 'JUMPJET', 139, 59)
    move(45200, 'ARMR', 126, 56)
    move(45600, 'JUMPJET', 144, 64)
    move(46000, 'ARMR', 135, 56)
    move(46600, 'JUMPJET', 151, 68)
    move(46900, 'ARMR', 143, 62)
    move(47200, 'AMWB', 138, 60)
    move(47600, 'JUMPJET', 155, 73)
    click(47700, 'ARMR', 'FLAKT', 147, 81, 3)
    click(48050, 'JUMPJET', 'HTK', 156, 75, 4)
    move(48280, 'ARMR', 145, 65)
    move(48400, 'JUMPJET', 146, 65)
    move(49500, 'ARMR JUMPJET', 154, 72)
    click(49900, 'ARMR', 'FLAKT', 163, 84, 3)
    click(49900, 'JUMPJET', 'FLAKT', 156, 86, 3)
    move(50300, 'ARMR', 160, 77)
    # Eliminate the tanks and artillery defending the approach to the upper
    # city.
    click(50500, 'ARMR', 'DRON', 145, 81, 5)
    move(50600, 'AMWB', 151, 65)
    click(50950, 'ARMR', 'BFRT', 151, 85, 6)
    move(51300, 'ARMR', 154, 79)
    click(51700, 'ARMR', 'HOWI', 173, 88, 3)
    move(51750, 'AMWB', 159, 76)
    move(52100, 'ARMR', 168, 82)
    move(52400, 'AMWB', 166, 84)
    click(52600, 'ARMR', 'HOWI', 166, 99, 3)
    click(52700, 'JUMPJET', 'GTGCAN', 184, 100, 3)
    click(52900, 'ARMR', 'GTGCAN', 184, 100, 3)
    click(53650, 'ARMR', 'HOWI', 183, 102, 3)
    move(53900, 'ARMR JUMPJET', 182, 98)
    # Split the escort. Cover the tech truck from the northern pass and send the
    # Kappa tanks and Siege Cadres to clear a path for the Hailstorm in the
    # south.
    move(54100, 'KTNK', 152, 170)
    move(54100, 'ARMR JUMPJET', 175, 91)
    move(54110, 'ENFO E1 GGI', 150, 172)
    move(54120, 'AMWB', 172, 88)
    click(54200, 'ARMR', 'KTNK', 177, 98, 8)
    move(54500, 'ARMR', 175, 92)
    click(54825, 'ARMR', 'NAFLAK', 161, 109, 3)
    click(54990, 'JUMPJET', 'BLZZ', 159, 110, 4)
    move(55350, 'ARMR', 163, 99)
    click(55450, 'ARMR', 'BLZZ', 158, 107, 12)
    move(55600, 'KTNK', 155, 164)
    move(55610, 'ENFO E1 GGI', 154, 164)
    move(55685, 'ARMR', 166, 88)
    move(55900, 'AMWB', 160, 86)
    click(56030, 'ENFO', 'NALASR', 158, 152, 3)
    move(56200, 'KTNK', 157, 158)
    move(56300, 'E1 GGI', 157, 157)
    click(56450, 'ENFO', 'TESLA', 157, 151, 3)
    move(56500, 'ARMR', 160, 89)
    click(56740, 'ENFO', 'HOWI', 156, 146, 3)
    move(56900, 'KTNK', 160, 153)
    move(57080, 'ENFO E1 GGI', 159, 154)
    click(57350, 'ENFO', 'NAAIR', 159, 148, 3)
    click(57670, 'ENFO', 'NAWEAP', 152, 147, 3)
    click(57800, 'ENFO', 'NAPOWR', 160, 143, 3)
    move(57850, 'AMWB', 149, 69)
    click(58150, 'ENFO', 'BFRT', 156, 141, 7)
    move(58300, 'KTNK E1 GGI', 162, 147)
    move(58400, 'ARMR', 176, 95)
    move(58500, 'AMWB', 150, 70)
    move(58500, 'VCARR', 154, 167)
    move(58580, 'KTNK ENFO E1 GGI', 162, 149)
    click(58900, 'ENFO', 'NABNKR', 169, 136, 3)
    click(59030, 'ARMR', 'KTNK', 179, 98, 8)
    move(59170, 'AMWB', 145, 65)
    move(59175, 'BFRT', 154, 166)
    move(59190, 'KTNK ENFO E1 GGI', 159, 153)
    click(59220, 'ARMR', 'KTNK', 170, 94, 10)
    click(59390, 'ARMR', 'AHMV', 152, 79, 16)
    click(59400, 'ENFO', 'GYRO', 163, 144, 12)
    click(59475, 'ARMR', 'IVAN', 148, 72, 9)
    move(59525, 'AMWB', 155, 69)
    click(59690, 'ARMR', 'AHMV', 151, 68, 11)
    move(59800, 'KTNK ENFO E1 GGI', 156, 159)
    move(59800, 'AMWB', 164, 78)
    click(59850, 'ARMR', 'ENFO', 155, 76, 12)
    move(60000, 'ARMR', 163, 79)
    click(60200, 'ARMR', 'KTNK', 164, 81, 12)
    move(60300, 'ARMR', 161, 82)
    move(60600, 'BFRT', 159, 158)
    click(61200, 'ARMR', 'NAFLAK', 156, 115, 3)
    move(61220, 'BFRT KTNK E1', 161, 149)
    click(61230, 'ENFO', 'NAWEAP', 152, 147, 3)
    click(61600, 'ENFO', 'NAPOWR', 160, 143, 3)
    move(61700, 'ARMR', 161, 98)
    move(61980, 'BFRT KTNK E1', 165, 144)
    click(62000, 'ENFO', 'GYRO', 164, 141, 9)
    move(62100, 'ENFO', 164, 146)
    click(62200, 'ARMR', 'NALASR', 155, 111, 3)
    click(62350, 'ENFO', 'SENT', 168, 134, 6)
    click(62480, 'ARMR', 'TESLA', 152, 113, 3)
    click(62640, 'ENFO', 'BLZZ', 173, 132, 8)
    move(62700, 'BFRT KTNK E1', 169, 139)
    move(62750, 'ARMR', 163, 98)
    move(62800, 'VCARR', 159, 157)
    move(62950, 'ENFO', 167, 142)
    click(63120, 'ENFO', 'GYRO', 167, 139, 10)
    move(63300, 'VCARR', 164, 151)
    move(63350, 'ARMR', 174, 95)
    move(63350, 'BFRT KTNK ENFO E1', 173, 137)
    move(63750, 'VCARR', 165, 143)
    move(63800, 'BFRT KTNK ENFO E1', 181, 137)
    move(63870, 'AMWB', 146, 65)
    click(64210, 'ARMR', 'KTNK', 181, 98, 10)
    move(64250, 'VCARR', 170, 137)
    move(64320, 'ARMR', 191, 136)
    move(64530, 'VCARR', 184, 137)
    click(64650, 'ARMR', 'ENFO', 204, 134, 8)
    move(64870, 'ARMR', 203, 135)
    move(64880, 'VCARR', 195, 136)
    move(64990, 'AMWB', 162, 74)
    click(65050, 'ARMR', 'ENFO', 204, 134, 8)
    move(65200, 'VCARR', 209, 131)
    click(65250, 'ARMR', 'KTNK', 184, 135, 11)
    click(65420, 'ARMR', 'AHMV', 194, 135, 9)
    move(65600, 'VCARR', 209, 131)
    move(65680, 'ARMR', 179, 130)
    move(65850, 'ARMR', 165, 115)
    move(66070, 'AMWB', 154, 92)
    move(66080, 'ARMR', 146, 96)
    click(66240, 'ARMR', 'JUMPJET', 143, 97, 8)
    move(66380, 'ARMR', 152, 103)
    click(66560, 'ARMR', 'NALASR', 148, 111, 4)
    move(66580, 'AMWB', 154, 98)
    click(66780, 'ARMR', 'SHK', 151, 114, 5)
    click(66900, 'ARMR', 'SHK', 153, 114, 5)
    click(67020, 'ARMR', 'DESOR', 155, 114, 5)
    click(67120, 'ARMR', 'EMPR', 156, 113, 4)
    move(67310, 'ARMR', 163, 103)
    move(67420, 'AMWB', 155, 103)
    click(67420, 'ARMR', 'NAPRIS', 160, 107, 3)
    move(67650, 'ARMR', 166, 110)
    click(67830, 'ARMR', 'NALASR', 165, 118, 3)
    move(68060, 'ARMR', 163, 111)
    click(68120, 'ARMR', 'EMPR', 155, 117, 4)
    move(68270, 'ARMR', 168, 116)
    move(68290, 'AMWB', 159, 108)
    click(68500, 'ARMR', 'CTNK', 162, 122, 5)
    move(68570, 'AMWB', 164, 112)
    click(68720, 'ARMR', 'CTNK', 167, 127, 5)
    move(68790, 'AMWB', 165, 115)
    click(68950, 'ARMR', 'NABNKR', 174, 127, 3)
    move(69050, 'AMWB', 165, 117)
    move(69100, 'AMWB', 166, 119)
    click(69250, 'ARMR', 'FLAKT', 175, 127, 4)
    move(69320, 'AMWB', 172, 123)
    click(69350, 'ARMR', 'FLAKT', 175, 127, 5)
    click(69450, 'ARMR', 'DESOR', 174, 124, 4)
    click(69550, 'ARMR', 'DESOR', 171, 129, 4)
    move(69560, 'AMWB', 176, 137)
    click(69640, 'ARMR', 'E2', 175, 129, 6)
    move(69830, 'AMWB', 186, 139)
    move(69840, 'ARMR', 165, 117)
    click(69980, 'ARMR', 'AHMV', 159, 118, 9)
    move(70120, 'AMWB', 197, 137)
    click(70225, 'ARMR', 'KTNK', 160, 119, 12)
    click(70375, 'ARMR', 'KTNK', 171, 128, 10)
    move(70400, 'AMWB', 209, 131)
    move(70560, 'ARMR', 189, 139)
    move(70800, 'AMWB', 209, 131)
    return sorted(orders, key=lambda entry: entry[0])


# This standard native save was made during gameplay at frame 70130. It has
# four of the five final objectives. The truck still has to evade the tanks.
EVACUATION_SHA = '94b0673d2f9970b45c9491ca70ee19f6c2325d9346a666d1cd6b1ea21c83f56b'


def evacuation_orders():
    return [
        '+1/300 players',
        '+1/300 locals 0 1 2 3 4 5',
        '+1/300 locals 15 18 19 20 21',
        '95 clickplayer ARMR all KTNK 160 119 12',
        '245 clickplayer ARMR all KTNK 171 128 10',
        '270 moveplayer AMWB all 209 131',
        '430 moveplayer ARMR all 189 139',
        '670 moveplayer AMWB all 209 131',
    ]


def verify_finish(trace):
    results = re.findall(r'^soak-end ADEMON\.MAP (\w+) at frame (\d+)$', trace, re.M)
    if len(results) != 1 or results[0][0] != 'won':
        raise ValueError(f'No unique Digital Demon victory, got {results}')
    end = int(results[0][1])
    for flags in ('0:1 1:1 2:1 3:1 4:1 5:1', '15:1 18:1 19:1 20:1 21:1'):
        if 'harness-locals ' + flags not in trace:
            raise ValueError('Missing objective flags ' + flags)
    events = {k: int(f) for f, k in re.findall(r'^soak-trigger (\d+) gone (\d+) ', trace, re.M)}
    stages = ['01000610', '01000612', '01000504', '01000614', '01000616', '01000618', '01000622']
    frames = [events.get(tag, -1) for tag in stages] + [end]
    if frames[0] < 0 or any(a >= b for a, b in zip(frames, frames[1:])):
        raise ValueError('Missing or out-of-order Digital Demon victory scene')
    return end


def verify_evacuation(trace):
    if trace.count('resume: loaded RD.SAV') != 1 or re.search(r'force-end:|unrecovered|signal \d|crash:', trace, re.I):
        raise ValueError('Invalid checkpoint replay')
    for text in ('harness-order +70131 players:', 'harness-player 1 h20 AMWB @184,138 s78 ',
                 'harness-locals 15:1 18:1 19:1 20:0 21:1',
                 'harness-order 95 clickplayer ARMR all KTNK 160 119 12: 1',
                 'harness-order 270 moveplayer AMWB all 209 131: 1'):
        if text not in trace:
            raise ValueError('Missing checkpoint evidence ' + text)
    print('PASS Digital Demon final evacuation from native save, won at frame', verify_finish(trace))


def verify(trace, checkpoint, limit):
    if not __debug__:
        raise RuntimeError('Use Python without -O to run the mission assertions')
    if trace.count('scenario: starting ADEMON.MAP') != 1:
        raise ValueError('Expected one fresh Digital Demon campaign start')
    if re.search(r'force-end:|unrecovered|signal \d|crash:|resume: loaded', trace, re.I):
        raise ValueError('Invalid run')
    assert 'scenario: starting ADEMON.MAP' in trace and 'mo-level player 0 cpu 2' in trace
    assert re.search(r'^harness-view .* locked 0 .* frame 1090$', trace, re.M)
    required = ('1100 moveplayer ARMR all 43 95', '1130 moveplayer KTNK all 42 97',
                '2750 moveplayer SSRV all 45 95', '5850 clickplayer SSRV all CAKANE05',
                '6950 moveplayer KTNK all 104 41')
    for command in required:
        assert re.search(r'^harness-order '+re.escape(command)+r': [1-9]\d*$',trace,re.M), command
    events = {key:int(frame) for frame,key in re.findall(r'^soak-trigger (\d+) gone (\d+) ',trace,re.M)}
    assert events['01000062'] < events['01000084'] < events['01000800'] < events['01000140']
    assert events['01000140'] < events['01000172'] < events['01000174'] < events['01000208'] < events['01000082']
    assert events['01000082']-events['01000140'] >= 2700
    assert 'harness-locals 0:1 1:1 ' in trace
    assert re.search(r'^harness-player 9300 h20 AMWB @\d+,\d+ s[1-9]',trace,re.M)
    assert re.search(r'^harness-player 9300 h1 SSRV @\d+,\d+ s[1-9]',trace,re.M)
    assert re.search(r'^harness-player 9300 h10 ARMR @\d+,\d+ s[1-9]',trace,re.M)
    print('PASS Digital Demon checkpoint A, scientist entered Assembly, completed extraction, truck and Norio safe')
    end = re.search(r'^soak-end ADEMON\.MAP (\w+) at frame (\d+)$',trace,re.M)
    assert end, 'Missing end result'
    if checkpoint != 'A':
        # The narrative at B reports that the traitors erased the data.
        # Check the reply, script resolution and return of the scientist.
        assert events['01000082'] < events['01000476'] < events['01000066']
        assert events['01000066'] < events['01000302'] < events['01000304'] < events['01000310']
        assert 'harness-locals 0:1 1:1 2:1 3:1 ' in trace
        assert re.search(r'^harness-player-click SSRV -> CAKANE05B @\d+,\d+ action 9$', trace, re.M)
        for tag in ('h20 AMWB', 'h1 SSRV', 'h10 ARMR'):
            assert re.search(r'^harness-player 22500 ' + tag + r' @\d+,\d+ s[1-9]', trace, re.M), tag
        print('PASS Digital Demon checkpoint B, assembly resolved and scientist returned')
    if checkpoint not in ('A', 'B'):
        assert events['01000310'] < events['01000334'] < events['01000342']
        assert events['01000342'] < events['01000404'] < events['01000416'] < events['01000426']
        assert events['01000426'] < events['01000450'] < events['01000442']
        assert events['01000450'] - events['01000342'] >= 2700
        assert 'harness-locals 0:1 1:1 2:1 3:1 4:1 5:1' in trace
        assert re.search(r'^harness-player-click SSRV -> CAKANE05C @\d+,\d+ action 9$', trace, re.M)
        for tag in ('h20 AMWB', 'h1 SSRV', 'h10 ARMR', 'h19 VCARR'):
            assert re.search(r'^harness-player 30[34]00 ' + tag + r' @\d+,\d+ s[1-9]', trace, re.M), tag
        print('PASS Digital Demon checkpoint C, all assemblies resolved and both vehicles active')
    if checkpoint:
        assert end[1] == 'played' and int(end[2]) == limit
        return
    if end[1] != 'won':
        raise ValueError(f'Digital Demon ended {end[1]} at frame {end[2]}')
    victory = verify_finish(trace)
    assert events['01000450'] < events['01000561'] < events['01000610']
    print('PASS Digital Demon won on Easy at frame', victory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--binary', type=Path, default=app/'MacOS/MentalOmega')
    parser.add_argument('--data-dir', type=Path, default=app/'Resources/Game')
    parser.add_argument('--checkpoint', choices=['A','B','C'])
    parser.add_argument('--save-at', type=int, help='Also make a native RD.SAV checkpoint at this frame')
    parser.add_argument('--evacuation-save', type=Path, metavar='PATH',
                        help='Replay only the final encounter from the recorded frame 70130 save')
    args = parser.parse_args()
    if args.evacuation_save and (args.checkpoint or args.save_at is not None):
        parser.error('The evacuation replay uses its own checkpoint')
    check_assets(args.data_dir)
    directory = Path(tempfile.mkdtemp(dir=here,prefix='demon-play-'))
    print(directory, flush=True)
    print('Executable SHA-256', hashlib.sha256(args.binary.read_bytes()).hexdigest(), flush=True)
    limit = {'A':9350, 'B':22550, 'C':30550}.get(args.checkpoint, 86500)
    script = directory/'play.script'
    if args.evacuation_save:
        data = args.evacuation_save.read_bytes()
        if hashlib.sha256(data).hexdigest() != EVACUATION_SHA:
            parser.error('Expected the recorded Digital Demon save from frame 70130')
        print('Final encounter only, native save SHA-256', EVACUATION_SHA, flush=True)
        (directory/'w').mkdir()
        (directory/'w'/'RD.SAV').write_bytes(data)
        limit = 74000
        actions = [f'{limit+10} quit']
        commands = evacuation_orders()
    else:
        actions = []
        # Recruit the air wing through the infantry tab once the base is ours.
        if limit > 9480:
            actions.append('9480 click @tab=2')
            actions.extend(f'{f} click @cameo=JUMPJET' for f in range(9510, 13510, 50))
        if limit > 27800:
            actions.append('27800 click @tab=2')
            actions.extend(f'{f} click @cameo=JUMPJET' for f in range(27830, min(limit, 29330), 50))
        if limit > 32125:
            actions += ['32110 move @tab=2', '32125 click @tab=2']
            actions.extend(f'{f} click @cameo=JUMPJET' for f in range(32155, 33820, 50))
        if limit > 39290:
            actions += ['39290 move @tab=3', '39300 click @tab=3']
            actions.extend(f'{f} click @cameo=KTNK' for f in range(39385, 40435, 50))
            actions += ['41640 move @tab=2', '41655 click @tab=2']
            actions.extend(f'{f} click @cameo=ENFO' for f in range(41705, 42375, 45))
            actions.extend(f'{f} click @cameo=E1' for f in range(42400, 43300, 45))
        if limit > 61250:
            actions += ['61240 move @tab=2', '61250 click @tab=2']
            actions.extend(f'{f} click @cameo=ENFO' for f in range(61275, 61875, 40))
        actions.append(f'{limit+10} quit')
        commands = ['+1090 view','+9000/1000 list','+9300 players','+1200/300 locals 0 1 2 3 4 5',
                    '+1200/100 locals 15 18 19 20 21','+1200/300 players']
        commands.extend(f'{t} {cmd}' for t,cmd in player_orders() if t < limit)
    script.write_text('\n'.join(actions) + '\n')
    (directory / 'orders.txt').write_text('\n'.join(commands) + '\n')
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=str(directory), TMPDIR=str(directory),
               RA2_NATIVE_SOAK_SPEED='0', RA2_NATIVE_SOAK='250', RA2_NATIVE_MOVIE_SKIP='1',
               RA2_NATIVE_SOAK_END=str(limit), RA2_NATIVE_UNCAPPED='1', MO_MISSION_ID='ADEMON',
               RA2_NATIVE_SOAK_SEED='1', MO_DIFFICULTY='0', MO_ACTION_LOG='1', MO_TEST_RENDER_BATCH='1', RA2_NATIVE_IGNORE_FOCUS='1',
               RA2_NATIVE_ORDERS='; '.join(commands), RA2_NATIVE_CRASH_TRACE='1',
               SDL_VIDEO_DRIVER='dummy', SDL_AUDIO_DRIVER='dummy')
    if args.save_at is not None:
        if not (1 <= args.save_at < limit):
            parser.error('Save frame outside test range')
        env['RA2_NATIVE_SAVE_AT'] = f'{args.save_at},RD.SAV'
    cmd = [args.binary.resolve(), '--data-dir', args.data_dir.resolve(), '--write-dir='+str(directory/'w'),
           '--input-script='+str(script),'--run-to=soak-end','--run-seconds=3000','--game-args=-noaudio -CD.']
    if args.evacuation_save:
        env.pop('MO_MISSION_ID')
        env.pop('RA2_NATIVE_SOAK_SEED')
        cmd.append('--load-save=RD.SAV')
    path = directory/'run.log'
    def record(phase):
        files = [args.binary, script, directory/'orders.txt', directory/'w'/'RD.SAV', path]
        hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files if p.exists()}
        with (directory/'evidence.jsonl').open('a') as report:
            report.write(json.dumps(dict(phase=phase, sha256=hashes)) + '\n')

    record('before')
    with path.open('w') as log:
        subprocess.run(cmd, env=env, cwd='/', stdout=log, stderr=subprocess.STDOUT,
                       timeout=3100, check=True)
    record('after')
    trace = path.read_text(errors='replace')
    if args.evacuation_save:
        verify_evacuation(trace)
    else:
        verify(trace, args.checkpoint, limit)


if __name__ == '__main__':
    main()
