# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate the multiplayer mission setup directly from the local 3.3.6 client data."""
from pathlib import Path, PureWindowsPath
from configparser import ConfigParser
import re


SOURCE = Path(__file__).resolve().parents[2] / 'Mental Omega/Game'


def _allowed(section, field, limit):
    mask = (1 << limit) - 1
    if section.get(field):
        for index in map(int, section[field].split(',')):
            if not 0 <= index < limit:
                raise ValueError((section.name, field, index))
            mask &= ~(1 << index)
    if not mask:
        raise ValueError((section.name, field))
    return mask


def _forced_code(filename):
    # Apply supplied option overlays to this match's in-memory INI only.
    config = ConfigParser(interpolation=None)
    config.optionxform = str
    config.read_string((SOURCE / 'INI/Game Options' / filename).read_text(encoding='utf-8-sig'))
    lines = []
    for section in config.sections():
        for key, value in config[section].items():
            if not all(re.fullmatch('[A-Za-z0-9_]+', token) for token in (section, key, value)):
                raise ValueError((filename, section, key, value))
            lines.append(f'        ini.Put_String("{section}", "{key}", "{value}");')
    return '\n'.join(lines)


def _missions():
    config = ConfigParser(strict=False, interpolation=None, inline_comment_prefixes=(';',))
    config.read_string((SOURCE / 'INI/MentalOmegaMaps.ini').read_text(encoding='utf-8-sig'))
    rows = []
    for section in config['MultiMaps'].values():
        key = PureWindowsPath(section)
        if key.parent.name not in ('Challenge', 'Cooperative'):
            continue
        item = config[section]
        coop = key.parent.name == 'Cooperative'
        name = key.name.lower()
        ai = []
        for n in range(8):
            if f'EnemyHouse{n}' not in item:
                continue
            country, color, start = map(int, item[f'EnemyHouse{n}'].split(','))
            if not (0 <= country < 12 and 0 <= color < 13):
                raise ValueError((name, country, color))
            ai.append((country, color, start))
        if (not re.fullmatch('[a-z0-9_]+', name) or not 2 <= len(ai) <= 3 or
                sorted(t[2] for t in ai) != list(range(2, 2 + len(ai))) or
                item.getint('UnitCount') != 0 or not item.getboolean('IsCoopMission') or
                item.getint('MaxPlayers') != 2 or item.getint('MinPlayers') != 1 + coop):
            raise ValueError(f'Unexpected special map layout in {section}')
        allowed = _allowed(item, 'DisallowedPlayerSides', 12)
        colors = _allowed(item, 'DisallowedPlayerColors', 13)
        if bin(colors).count('1') < 2:
            raise ValueError(f'Two human colors required for {section}')
        forced = item.get('ForcedOptions')
        superweapons = config[forced].getint('cmbSuperweapons', -1) if forced else -1
        naval = config[forced].getboolean('chkNavalCombat', False) if forced else False
        credits = item.getint('Credits', -1)
        enemies = ','.join('{%d,%d,%d}' % data for data in ai)
        rows.append('    {"%s.yrm",%s,0x%x,0x%x,%d,%d,%s,%d,{%s}},' %
                    (name, str(coop).lower(), allowed, colors, credits, superweapons,
                     str(naval).lower(), len(ai), enemies))
    if len(rows) != 58:
        raise ValueError(f'Expected 58 special maps, found {len(rows)}')
    return '\n'.join(rows)


def integrate(change):
    # The 3.3.6 Sunstroke payload ends one row early. Chocolate Disco puts
    # its dimensions after [Map] in a misspelled [[Preview] section. Limit
    # the exceptions to these shipped files and the temporary preview INI.
    change('src/preview.cpp', 'bool result = Read_INI(ini);', '''
                if (file.Size() == 144806 && !stricmp(filename, "sunstroke.yrm"))
                    ini.Put_Rect("Preview", "Size", Rect(0,0,140,74));
                if (file.Size() == 143186 && !stricmp(filename, "l_chocolatedisco.yrm"))
                    ini.Put_Rect("Preview", "Size", Rect(0,0,195,97));
                bool result = Read_INI(ini);
                if (getenv("MO_DUMP_MAPS") && SurfacePtr)
                    fprintf(stderr, "mo-preview-image %s %dx%d loaded %d\\n", filename,
                        SurfacePtr->Get_Width(), SurfacePtr->Get_Height(), int(result));'''.lstrip(),
           'read complete Sunstroke and Chocolate Disco previews without modifying scenario files.')
    anchor = 'Scen->ReadStartPoints(fullini);'
    change('src/preview.cpp', anchor, anchor + '''
        extern bool MO_HasMissionOpponents(const char *);
        if (Scen->NumberStartingPoints > 2 && MO_HasMissionOpponents(filename))
            Scen->NumberStartingPoints = 2;
        if (getenv("MO_DUMP_MAPS"))
            fprintf(stderr, "mo-preview %s starts %d\\n", filename, Scen->NumberStartingPoints);''',
           'show only selectable human positions in mission previews.')
    anchor = 'strcpy(buf, Session.Scenarios[index]->Get_Filename());'
    change('src/netshare.cpp', anchor, anchor + '''
        extern bool MO_HasMissionOpponents(const char *);
        if (MO_HasMissionOpponents(buf)) return 2;''',
           'reserve the enemy positions when selecting human starts in the lobby.')
    # The mission owns the AI slots. A cooperative lobby often puts both
    # players on the same team, which normal battles reject.
    anchor = 'MultiplayerGameMode * mode = Session.MPGameMode;\n\t\tif (_netresponse == 0x588) {\n\t\t\tint waypoints = RandomMapWaypointCount(Session.Options.ScenarioIndex);'
    change('src/netdlg2.cpp', anchor, '''MultiplayerGameMode * mode = Session.MPGameMode;
        const int missionID = mode ? mode->MPModeIndex : 0;
        const bool mission = missionID == 3 || (missionID >= 21 && missionID <= 25);
        if (_netresponse == 0x588 && mission && (count != 2 || observers)) {
            PMessagePrintf(-1, L"This mission needs two players and no observers.");
            EnableWindow(GetDlgItem(WS_Top_Window(), 0x588), TRUE);
            _netresponse = 0;
        }
        if (_netresponse == 0x588) {
            int waypoints = RandomMapWaypointCount(Session.Options.ScenarioIndex);''',
           'validate cooperative and challenge lobbies before starting a shared mission.')
    change('src/netdlg2.cpp','if (!Net2_Teams_Allowed(mode)) {',
           'if (!mission && !Net2_Teams_Allowed(mode)) {',
           'allow two human allies to face the mission opponents.')
    change('src/netdlg2.cpp','if (waypoints < Session.Options.AIPlayers - observers + count) {',
           'if (!mission && waypoints < Session.Options.AIPlayers - observers + count) {',
           'ignore previous AI selections for maps whose opponents come from the mission.')
    unit = 'src/scenario.cpp'
    anchor = 'void Create_Units(bool official);'
    code = Path(__file__).with_suffix('.inc').read_text().replace('// MISSION_TABLE', _missions())
    code = code.replace('// MINOR_SW', _forced_code('SWMinor.ini'))
    code = code.replace('// NO_SW', _forced_code('SWNone.ini'))
    code = code.replace('// NO_NAVAL', _forced_code('Naval Combat.ini'))
    change(unit, anchor, code + '\n' + anchor,
           'keep the supplied Challenge and Co-Op mission setups in the native build.')
    anchor = 'Assign_Houses();\n\n\t\tRect size = ini.Get_Rect("Map", "Size", Rect(1, 1, 50, 50));'
    change(unit, anchor, '''const auto *mission = MOSpecialMission();
        int playerColors[2] = {};
        if (mission && !MOSetupMission(*mission, playerColors, ini)) {
            fprintf(stderr, "mo-mission: invalid players or starts in %s\\n", mission->file);
            --ScenarioInit;
            return false;
        }
        Assign_Houses();
        if (mission) MOApplyMissionColors(*mission, playerColors);

        Rect size = ini.Get_Rect("Map", "Size", Rect(1, 1, 50, 50));''',
           'set up mission-specific opponents in player-start order before reading tagged units.')
    anchor = 'Session.MPGameMode->Create_Starting_Objects();'
    change(unit, anchor, '''const auto *mission = MOSpecialMission();
            const bool userBases = Session.Options.Bases;
            // Co-op uses map-specific BaseUnit entries (including DMCV)
            // and opening team scripts to deploy or remove those vehicles.
            if (mission) Session.Options.Bases = true;
            Session.MPGameMode->Create_Starting_Objects();
            if (mission) Session.Options.Bases = userBases;''',
           'spawn the vehicles expected by the opening scripts in challenges and co-op.')
