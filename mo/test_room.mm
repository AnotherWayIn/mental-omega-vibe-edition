// SPDX-License-Identifier: GPL-3.0-or-later
#include "../platform/sdl/mo_lobby.inc"
#include <cassert>
static NSString *const channel=@"#cncnet-mo-game1234567";
static NSString *const key=@"host/#cncnet-mo-game1234567";
static void advert(MONativeLobby *l,NSString *flags,NSString *name=channel){
    [l line:[NSString stringWithFormat:@":Host!g@localhost NOTICE #cncnet-mo-games :\001GAME R8;3.3.6;2;%@;Test Game;%@;Host;Action Reaction;Standard;127.0.0.1:50000;0\001",name,flags]];
}
int main(){
    @autoreleasepool {
        MONativeLobby *l=[MONativeLobby new];l.nick=@"Guest";l.joinedGames=YES;
        for(NSString *flags in @[@"01000",@"10000",@"00100",@"00010",@"00001",@"000"]) {
            advert(l,flags);assert(![l joinKey:key]);
        }
        advert(l,@"00000",@"#cncnet-mo-game1234567,#other");
        assert(![l joinKey:[key stringByAppendingString:@",#other"]]);
        advert(l,@"00000");
        assert([l joinKey:key]);assert(![l joinKey:key]);assert(!l.room.confirmed);
        [l line:@":server 475 Guest #cncnet-mo-game1234567 :Cannot join"];
        assert(l.room.ended && !l.finished);[l leave];
        assert([l joinKey:key]);
        [l line:@":Guest!a@b JOIN :#cncnet-mo-game1234567"];
        [l line:@":server 353 Guest = #cncnet-mo-game1234567 :@Host Guest"];
        [l line:@":server 366 Guest #cncnet-mo-game1234567 :end"];
        assert(l.room.confirmed && l.room.members.count==2);
        [l line:@":Other!x@y NOTICE #cncnet-mo-game1234567 :\001PO Other;1;1;\001"];
        [l line:@":Host!g@localhost NOTICE #another :\001PO Other;1;1;\001"];
        assert(!l.room.players.length);
        [l line:@":Host!a@b NOTICE #cncnet-mo-game1234567 :\001PO Host;256;1;Guest;50397696;0;\001"];
        assert([l.room.players containsString:@"Guest"] && [l.room.players containsString:@"side 3"]);
        [l line:@":Host!g@localhost NOTICE #cncnet-mo-game1234567 :\001GO 10;2;1;1234567890123456789012345678901234567890;Standard;4;24;2;908;0;Action Reaction\001"];
        assert([l.room.options containsString:@"protocol 2"]);
        [l line:@":Host!g@localhost NOTICE #cncnet-mo-game1234567 :\001START sample\001"];
        assert([l.room.announcement containsString:@"cannot launch"]);
        [l line:@":Host!g@localhost QUIT :end"];
        assert(l.room.ended && !l.room.confirmed);[l leave];
        assert(!l.room && !l.rooms[key]);
        advert(l,@"00000");assert([l joinKey:key]);
        l.room.started=[NSDate dateWithTimeIntervalSinceNow:-30];[l age];assert(l.room.ended);[l leave];
        assert([l joinKey:key]);
        [l line:@":Guest!a@b JOIN :#cncnet-mo-game1234567"];
        [l line:@":server 353 Guest = #cncnet-mo-game1234567 :@Guest"];
        [l line:@":server 366 Guest #cncnet-mo-game1234567 :end"];
        assert(!l.room.confirmed && l.room.ended);
        puts("PASS R8 room selection, admission, closed and private listings, host settings, departure, timeout, stale listing");
    }
}
