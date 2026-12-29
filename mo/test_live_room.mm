// SPDX-License-Identifier: GPL-3.0-or-later
// A private protocol-only smoke test. No public game announcements, no chat.
// Both native clients are ours. Test only on a fresh, unlisted channel.
#include "../platform/sdl/mo_lobby.inc"
@interface TestOwner : MONativeLobby
@property(nonatomic,copy) NSString *testName;
@property(nonatomic) BOOL op, setup, guestHere, left;
@end
@implementation TestOwner
-(void)line:(NSString*)s {
    [super line:s];
    if (![s containsString:_testName]) return;
    if ([s containsString:@" 353 "] && [s containsString:[@"@" stringByAppendingString:self.nick]]) _op=YES;
    if ([s containsString:@" MODE "] && [s.lowercaseString hasPrefix:[@":" stringByAppendingString:self.nick.lowercaseString]]) _setup=YES;
    if ([s containsString:@" JOIN "] && ![s.lowercaseString hasPrefix:[@":" stringByAppendingString:self.nick.lowercaseString]]) _guestHere=YES;
    if ([s containsString:@" PART "]) _left=YES;
}
@end
static bool until(BOOL (^test)(),double seconds){
    NSDate *end=[NSDate dateWithTimeIntervalSinceNow:seconds];
    while (!test() && end.timeIntervalSinceNow>0) {
        @autoreleasepool {[NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.1]];}
    }
    return test();
}
int main(){
    @autoreleasepool {
        TestOwner *owner=[TestOwner new];MONativeLobby *guest=[MONativeLobby new];
        NSString *room=[@"#monativetest-" stringByAppendingString:NSUUID.UUID.UUIDString.lowercaseString];
        owner.testName=room;
        [owner connect];
        if (!until(^BOOL{return owner.joinedGames;},42)) {puts(owner.status.UTF8String);return 1;}
        [owner send:[@"JOIN " stringByAppendingString:room]];
        if (!until(^BOOL{return owner.op;},10)) {puts("No owner confirmation");return 2;}
        [owner send:[NSString stringWithFormat:@"MODE %@ +sk %@",room,mo_roomID(room)]];
        if (!until(^BOOL{return owner.setup;},10)) {puts("No mode confirmation");return 3;}
        [guest connect];
        if (!until(^BOOL{return guest.joinedGames;},42)) {puts(guest.status.UTF8String);return 4;}
        // Test-only listing. Real UI populates this from eligible R8 announcements.
        guest.rooms[@"test"]=@{@"host":owner.nick.lowercaseString,@"time":NSDate.date,@"row":@"Self-test",@"channel":room};
        if (![guest joinKey:@"test"]) return 5;
        if (!until(^BOOL{return guest.room.confirmed && owner.guestHere;},12)) {puts(guest.room.status.UTF8String);return 6;}
        if (guest.room.members.count!=2) return 7;
        puts("PASS unlisted GameSurge room, both test clients saw membership");
        [guest leave];
        if (!until(^BOOL{return owner.left;},10)) return 8;
        puts("PASS room departure seen by host");
        [owner close]; [guest close];return 0;
    }
}
