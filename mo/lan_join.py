# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep the native LAN browser selection attached to the advertised endpoint."""
from pathlib import Path


def integrate(change):
    src = 'src/netdlg2.cpp'
    original = Path('vendor/ra2-decomp', src).read_text(encoding='latin1')

    def patch(old, new, why):
        if original.count(old) != 1:
            raise ValueError(f'Expected one LAN browser anchor for {why}')
        change(src, old, new, why)

    def span(begin, end):
        i = original.index(begin)
        return original[i:original.index(end, i)]

    # Do this on entry to Network, before either the name control or the
    # first advertisement sees the shared placeholder. The ordinary editor
    # and its save path still own subsequent changes. Use no machine data,
    # account name, installation identifiers or simulation random numbers.
    marker = 'UI::RegisterComboDropAndNewEditClasses();'
    patch(marker, '''#if defined(__APPLE__)
    if (!getenv("MO_NATIVE_ROLE") && !getenv("MO_CNCNET_PAIR") && !getenv("MO_TAILSCALE_PAIR") &&
        (!Session.Handle[0] || !strcmp(Session.Handle, "[New Player]"))) {
        static_assert(sizeof Session.Handle >= sizeof "Player000000", "LAN display name");
        snprintf(Session.Handle, sizeof Session.Handle, "Player%06u", arc4random_uniform(1000000u));
        extern CCINIClass INI_RA2MD;
        RawFileClass profile("RA2MD.INI");
        INI_RA2MD.Put_UnicodeString("MultiPlayer", "Handle", Narrow_To_Wide(Session.Handle));
        INI_RA2MD.Save(profile, false);
    }
#endif
    ''' + marker, 'give clean local LAN profiles neutral editable names independent of the computer and user.')
    marker = 'if (packet->Command == NET_QUERY_GAME && Session.NetStealth == 0) {'
    patch(marker, marker + '''
        // Selecting a room copies its title into GameName. A browser with
        // a matching handle must not start advertising a second open room.
        if (Session.NetOpen && (JoinState != JOIN_CONFIRMED || !Is_Host())) return true;''',
          'only a confirmed host may announce an open room in response to discovery.')

    # The lobby is index zero. Only an actual pending or joined room
    # survives missing advertisements. Merely highlighting one must not
    # keep it alive after its host has gone away.
    before = span('void Net2ServiceGameList(void)\n{', 'for (i = 1; i < Session.Chat.Count();')
    patch(before, r'''static bool MO_LiveRoomIndex(int index)
{
    return index > 0 && index < Session.Games.Count();
}

static bool MO_RoomExpired(int index)
{
    if (index == CurGame && JoinState >= JOIN_WAIT_CONFIRM) return false;
    return TickCount - Session.Games[index]->Game.LastTime > 5 * TIMER_SECOND;
}

static bool MO_PendingHost()
{
    return JoinState == JOIN_WAIT_CONFIRM && MO_LiveRoomIndex(CurGame) &&
           Session.Games[CurGame]->Address == Session.GAddress;
}

// Remove exactly this row. Do not select the next unrelated host if
// another room vanished while the player was reading or joining the list.
static void MO_RemoveRoom(int index)
{
    if (!MO_LiveRoomIndex(index)) return;
    NodeNameType *room = Session.Games[index];
    Session.Games.Delete_Index(index);
    delete room;
    if (index < CurGame) {
        --CurGame;
    } else if (index == CurGame) {
        CurGame = 0;
        Session.GameName[0] = 0;
        if (JoinState == JOIN_WAIT_CONFIRM) {
            JoinState = JOIN_NOTHING;
            HWND list = WS_Find_Dialog(IDD_MPLAYER_GAME_LIST);
            if (list) {
                EnableWindow(list, TRUE);
                HWND edit = GetDlgItem(list, 0x541);
                if (edit) EnableWindow(edit, TRUE);
            }
        }
        if (JoinState <= JOIN_NOTHING) {
            // The room preview stores pointers into Players in Slots.
            // Detach those before a delayed sign-off can inspect them.
            Clear_Slot_Lists();
            Fill_Slots();
            Clear_Vector(&Session.Players);
            PMessagePrintf(ColorSystem, L"Room closed. Select an open game to join.");
        }
    }
}

void Net2ServiceGameList(void)
{
    int i;
    bool refresh = false;
    for (i = Session.Games.Count() - 1; i > 0; --i) {
        if (!MO_RoomExpired(i)) continue;
        MO_RemoveRoom(i);
        refresh = true;
    }
    if (refresh) {
        Net2DisplayGameList();
        Net2DisplayUsers();
    }

    ''', 'expire selected advertisements and preserve the intended host across concurrent list changes.')

    # Players see one entry per lobby name. A new port must not silently
    # redirect a join or refresh the old entry forever. A delayed reply
    # from the previous host likewise cannot overwrite the fresh listing.
    anchor = 'Session.Games[i]->Game.LastTime = TickCount;'
    patch(anchor, '''if (Session.Games[i]->Address != Session.GAddress) {
                        if (MO_RoomExpired(i)) {
                            MO_RemoveRoom(i);
                            found = 0;
                            display_games = display_users = true;
                        }
                        break;
                    }
                    ''' + anchor, 'accept a fresh endpoint for an expired lobby without redirecting an outstanding join.')
    patch('if (sel >= 0 && Net2IsGameListActive) {',
          'if (sel < 0 || sel >= Session.Games.Count() || !Net2IsGameListActive) return 0;\n\t\t\t{',
          'ignore empty or stale room clicks, including double clicks during a list update.')
    marker = 'if (HIWORD(wparam) == LBN_SELCHANGE) {\n\t\t\t\tFUN_005C6120(&Session.Players);'
    patch(marker, marker.replace('FUN_005C6120', 'Clear_Slot_Lists();\n\t\t\t\tFill_Slots();\n\t\t\t\tFUN_005C6120'),
          'detach room preview slots before replacing the selected player list.')
    patch('if (Session.Games.Count() <= 1 || index > Session.Games.Count()) {',
          'if (!MO_LiveRoomIndex(index) || MO_RoomExpired(index)) {',
          'reject an out-of-range or stale host row before dereferencing it.')
    patch('if (!Session.Games[game_index]->Address.Is_Broadcast()) {',
          'if (MO_LiveRoomIndex(game_index) && !Session.Games[game_index]->Address.Is_Broadcast()) {',
          'do not unjoin a row that has already left the lobby.')
    condition = span('if ( ((CurGame > 0)', 'player_timer = PLAYER_QUERY_TIME;')
    patch(condition, 'if (MO_LiveRoomIndex(CurGame) && (!player_timer || playernow)) {\n\t\t',
          'validate queued player requests even during a forced list refresh.')
    send = 'Ipx.Send_Global_Message(&packet, sizeof(GlobalPacketType), 1, &(Session.Games[index]->Address));'
    patch(send, '''if (!''' + send[:-1] + ''') {
        PMessagePrintf(ColorSystem, L"Could not send the request. Click Join to try again.");
        return false;
    }''', 'keep the lobby interactive if the reliable send queue cannot accept a join.')
    patch('if (JoinState != JOIN_CONFIRMED) {',
          '''if (MO_PendingHost() && !stricmp(FUN_007350C0(Session.Games[CurGame]->Name), Session.GPacket.Name)) {''',
          'ignore confirmations after cancellation, timeout or a switch to a different host.')
    # A restarted guest can have the same handle and address as a stale
    # seat. Keep seat allocation idempotent but always check compatibility.
    # lan_sync patches the version literal inside this block separately.
    patch('bool match = true;\n\t\t\t\tif (!resend) {',
          'bool match = true;\n\t\t\t\t{',
          'return the version or content mismatch warning even on a matching-seat retry.')
    marker = 'if (Session.GPacket.Command == NET_REJECT_JOIN) {'
    patch(marker, marker + '''
            // An earlier failed attempt can also have the same endpoint.
            // Only an explicit host kick applies after the seat was accepted.
            if (!MO_PendingHost() &&
                !(JoinState == JOIN_CONFIRMED && !Is_Host() && Session.HostAddress == Session.GAddress &&
                  Session.GPacket.Reject.Why == REJECT_BY_OWNER)) continue;''',
          'accept a rejection or a kick only from the requested or joined host.')
    marker = 'else if (Session.GPacket.Command == NET_GO || Session.GPacket.Command == NET_LOADGAME) {\n\t\t\tif (JoinState == JOIN_CONFIRMED) {'
    patch(marker, marker.replace('== JOIN_CONFIRMED)', '== JOIN_CONFIRMED && !Is_Host() && Session.HostAddress == Session.GAddress)'),
          'start a network game only on the joined host’s instruction.')
    old = span('if (JoinState > JOIN_NOTHING && i == CurGame)', '\n\t\t\t\t}\n\t\t\t}')
    patch(old, '''if (JoinState == JOIN_CONFIRMED && i == CurGame) JoinState = JOIN_REJECTED;
                    MO_RemoveRoom(i);
                    display_games = display_users = true;
                    Send_Join_Queries(0, 1, 1, 0);
                    break;''', 'release a cancelled join and preserve other room selections on sign-off.')
