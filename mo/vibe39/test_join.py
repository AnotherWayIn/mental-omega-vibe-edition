# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the actual LAN browser patches with synthetic advertisements and no sockets.

Run from NativeRetail with python -B mo/vibe39/test_join.py.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
import lan_join
import lan_sync


def fragments():
    src = Path('vendor/ra2-decomp/src/netdlg2.cpp').read_text(encoding='latin1')

    def apply(file, old, new, why):
        nonlocal src
        if file != 'src/netdlg2.cpp' or src.count(old) != 1:
            raise ValueError(why)
        src = src.replace(old, new)

    # Match extend.py order, including the outgoing and incoming build number.
    lan_sync.integrate(lambda file, *change: apply(file, *change) if file == 'src/netdlg2.cpp' else None)
    lan_join.integrate(apply)

    def between(a, b, start=0):
        i = src.index(a, start)
        return src[i:src.index(b, i)]

    # Run the same row management and network guards as in the generated
    # game, stubbing Win32 display calls and the IPX transport.
    return {
        'ALIAS': between('if (!getenv("MO_NATIVE_ROLE") &&', '#endif'),
        'ADVERTISE': between('if (Session.NetOpen && (JoinState != JOIN_CONFIRMED', 'if (wcslen(Session.GameName)'),
        'ROOMS': between('static bool MO_LiveRoomIndex(', 'for (i = 1; i < Session.Chat.Count();') + '}',
        'ANSWER': between('if (Session.GPacket.Command == NET_ANSWER_GAME)', 'if (Session.GPacket.Command == NET_ANSWER_PLAYER)'),
        'REQUEST': between('if (!MO_LiveRoomIndex(index) ||', 'if (strlen(Session.Handle)'),
        'SEND': between('if (!Ipx.Send_Global_Message(&packet, sizeof(GlobalPacketType), 1, &(Session.Games[index]->Address))', 'DAT_00AC0230 = 600;'),
        'CONFIRM': between('if (MO_PendingHost() &&', 'wcscpy(Session.GameName'),
        'REJECT': between('if (!MO_PendingHost() &&', 'why = 0;'),
        'START': between('if (JoinState == JOIN_CONFIRMED && !Is_Host()', 'Session.MaxAhead = Session.GPacket.ResponseTime.OneWay;'),
        'CLICK': between('if (sel < 0 || sel >= Session.Games.Count()', 'return 0;'),
        'QUERY': between('if (MO_LiveRoomIndex(CurGame) &&', 'player_timer = PLAYER_QUERY_TIME;'),
        'COMPAT_FIELDS': between('packet.PlayerInfo.CheatCheck = RulesID;', 'packet.PlayerInfo.Flag ='),
        'RETRY': between('found = 0;', 'version = VerNum.Clip_Version(',
                         src.index('if (Session.GPacket.Command == NET_QUERY_JOIN)')),
    }


def main():
    test = (here/'test_join.cpp').read_text()
    for k, v in fragments().items():
        if test.count('/*' + k + '*/') != 1:
            raise ValueError(k)
        test = test.replace('/*' + k + '*/', v)
    with TemporaryDirectory() as d:
        exe = Path(d) / 'join'
        subprocess.run(['clang++', '-x', 'c++', '-std=c++17', '-O1', '-fsanitize=address,undefined',
                        '-fno-sanitize-recover=all', '-', '-o', exe], check=True, text=True, input=test)
        subprocess.run([exe], check=True)


if __name__ == '__main__':
    main()
