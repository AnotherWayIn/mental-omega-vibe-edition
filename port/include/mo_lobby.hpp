// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
// Read-only, frame-local information for the lobby. Names, handles and
// network addresses never need to cross this boundary.
struct MOLobby {
    enum State { Empty, Open, Closed, Observer, Computer, Host, Waiting, Ready };
    State seats[8]{};
    int ready=0, players=0;
    bool accepted=false;
};
extern "C" void mo_lobby_status(MOLobby *view);
