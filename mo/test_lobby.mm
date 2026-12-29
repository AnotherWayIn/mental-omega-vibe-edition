// SPDX-License-Identifier: GPL-3.0-or-later
#include "../platform/sdl/mo_lobby.inc"
#include <cassert>
int main(int argc,char **argv) {
    @autoreleasepool {
        MONativeLobby *l=[MONativeLobby new];
        [l line:@":host!test@local NOTICE #cncnet-mo-games :\001GAME B;3.3.6;4;#mo-room;Private test;00000;Host,Guest;Blood Feud;Standard;[DYN];0;0;map;;0\001"];
        assert(l.rooms.count==1);
        [l line:@":host!test@local PRIVMSG #cncnet-mo-games :\001GAME B;3.3.6;4;#mo-room;Private test;00100;Host,Guest;Blood Feud;Standard;[DYN];0;0;map;;0\001"];
        assert(l.rooms.count==0);
        [l line:@":host!a@b NOTICE #cncnet-mo-games :\001GAME B;test;2\001"];
        assert(l.rooms.count==0 && l.announcements==2);
        puts("PASS room, close and malformed message tests");
        if (argc==1) return 0;
        l=[MONativeLobby new];
        [l connect];
        NSDate *end=[NSDate dateWithTimeIntervalSinceNow:65];
        NSString *prev=@"";
        while(!l.finished && end.timeIntervalSinceNow>0) {
            @autoreleasepool {
                [NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.2]];
                [l age];
                if (![prev isEqual:l.status]) { prev=l.status; puts(prev.UTF8String); fflush(stdout); }
            }
        }
        printf("registered %d, directory %d, lobby %d, online %lu, ads %lu, active %lu\n",l.connected,l.joinedGames,l.room.confirmed,(unsigned long)l.room.members.count,(unsigned long)l.announcements,(unsigned long)l.rooms.count);
        BOOL ok=l.joinedGames && !l.finished;
        [l close]; return ok ? 0 : 1;
    }
}
