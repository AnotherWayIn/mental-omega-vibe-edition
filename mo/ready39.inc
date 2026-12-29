// SPDX-License-Identifier: GPL-3.0-or-later
#include "mo_lobby.hpp"
extern "C" void mo_lobby_status(MOLobby *view)
{
    *view=MOLobby{};
    if (Session.Type!=GAME_IPX || Session.Players.Count()==0) return;
    for (int i=0;i<8;++i) {
        auto *node=Session.Slots[i];
        if (!node) continue;
        if (Is_AI_Entry(node)) view->seats[i]=MOLobby::Computer;
        else if (node==LobbyClosedEntry) view->seats[i]=MOLobby::Closed;
        else if (node==LobbyOpenEntry || node==LobbyWaitingEntry) view->seats[i]=MOLobby::Open;
        else if (node==LobbyObserverEntry) view->seats[i]=MOLobby::Observer;
        else {
            // A kick or a departure can retire a player before the screen
            // has repainted. Only read records still in the player list.
            for (int j=0;j<Session.Players.Count();++j) if (node==Session.Players[j]) {
                bool host=wcscmp(node->Name,Session.GameName)==0;
                bool ok=host || FUN_005EA8E0(i)==1;
                view->seats[i]=host?MOLobby::Host:ok?MOLobby::Ready:MOLobby::Waiting;
                ++view->players;
                if (ok) ++view->ready;
                if (!j) view->accepted=ok;
                break;
            }
        }
    }
    if (getenv("MO_ERA_LOG")) {
        static int last=-1;
        int code=view->players*100+view->ready*10+int(view->accepted);
        if (last!=code) fprintf(stderr,"mo-ready: %d of %d local %d\n",view->ready,view->players,int(view->accepted));
        last=code;
    }
}
