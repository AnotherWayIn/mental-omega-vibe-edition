// SPDX-License-Identifier: GPL-3.0-or-later
// CnCNet lobby. Only explicit, user-selected presence in open R8 rooms.
// Transport and protocol based on CnCNet/xna-cncnet-client, GameCollection and CnCNetLobby.
#import <AppKit/AppKit.h>
#include "mo_room.inc"

@interface MONativeLobby : NSObject<NSStreamDelegate>
@property(nonatomic,strong) NSInputStream *input;
@property(nonatomic,strong) NSOutputStream *output;
@property(nonatomic,strong) NSMutableData *pending;
@property(nonatomic,strong) NSMutableData *wire;
@property(nonatomic,strong) NSMutableDictionary<NSString *,NSDictionary *> *rooms;
@property(nonatomic,strong) MORoom *room;
@property(nonatomic,strong) NSString *notice;
@property(nonatomic,strong) NSPopUpButton *picker;
@property(nonatomic,strong) NSButton *joinButton;
-(BOOL)joinKey:(NSString*)key;
-(void)leave;
-(void)choose:(id)sender;
@property(nonatomic,strong) NSString *nick;
@property(nonatomic,strong) NSString *status;
@property(nonatomic) BOOL connected;
@property(nonatomic) BOOL joinedGames;
@property(nonatomic) BOOL finished;
@property(nonatomic) NSUInteger announcements;
@property(nonatomic,strong) NSDate *started;
-(void)send:(NSString *)s;
-(void)connect;
-(void)close;
-(void)line:(NSString *)line;
-(void)age;
@end

@implementation MONativeLobby
-(instancetype)init {
    if ((self=[super init])) {
        _pending=[NSMutableData data]; _wire=[NSMutableData data];
        _rooms=[NSMutableDictionary dictionary];
        _nick=[NSString stringWithFormat:@"MOVibe%05u",arc4random_uniform(100000)];
        _status=@"Connecting to GameSurge…";
    }
    return self;
}
-(void)connect {
    _started=NSDate.date;
    NSInputStream *i; NSOutputStream *o;
    [NSStream getStreamsToHostWithName:@"irc.gamesurge.net" port:6667 inputStream:&i outputStream:&o];
    _input=i; _output=o;
    for (NSStream *s in @[i,o]) {
        s.delegate=self;
        [s scheduleInRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
        [s open];
    }
}
-(void)close {
    _finished=YES;
    for (NSStream *s in @[_input ?: NSNull.null,_output ?: NSNull.null]) {
        if (![s isKindOfClass:NSStream.class]) continue;
        s.delegate=nil;
        [s removeFromRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
        [s close];
    }
    [_rooms removeAllObjects]; _room=nil;
    _input=nil; _output=nil;
}
-(void)fail:(NSString *)reason {
    _status=reason;
    [self close];
}
-(void)flush {
    while (_wire.length && _output.hasSpaceAvailable) {
        NSInteger n=[_output write:(const uint8_t *)_wire.bytes maxLength:_wire.length];
        if (n<0) { [self fail:@"Connection closed while sending."]; return; }
        if (!n) return;
        [_wire replaceBytesInRange:NSMakeRange(0,n) withBytes:NULL length:0];
    }
}
-(void)send:(NSString *)s {
    if (_finished || [s rangeOfCharacterFromSet:NSCharacterSet.newlineCharacterSet].location!=NSNotFound) return;
    NSData *b=[[s stringByAppendingString:@"\r\n"] dataUsingEncoding:NSUTF8StringEncoding];
    if (b.length>512 || _wire.length>8192) return;
    [_wire appendData:b]; [self flush];
}
-(void)stream:(NSStream *)s handleEvent:(NSStreamEvent)e {
    if (_finished) return;
    if (e==NSStreamEventErrorOccurred || e==NSStreamEventEndEncountered) {
        [self fail:s.streamError.localizedDescription ?: @"GameSurge closed the connection."]; return;
    }
    if (s==_output && e==NSStreamEventOpenCompleted) {
        [self send:[@"NICK " stringByAppendingString:_nick]];
        [self send:@"USER mo.native 0 * :Mental Omega Vibe Edition for macOS"];
        _status=@"Waiting for GameSurge registration…";
    }
    if (e==NSStreamEventHasSpaceAvailable) [self flush];
    if (e!=NSStreamEventHasBytesAvailable) return;
    uint8_t b[4096];
    NSInteger n=[_input read:b maxLength:sizeof(b)];
    if (n<=0) return;
    for (NSInteger j=0; j<n && !_finished; ++j) {
        if (b[j]=='\n') {
            NSString *str=[[NSString alloc] initWithData:_pending encoding:NSUTF8StringEncoding];
            if (!str) str=[[NSString alloc] initWithData:_pending encoding:NSISOLatin1StringEncoding];
            [_pending setLength:0];
            if (str.length) [self line:str];
        } else if (b[j]!='\r') [_pending appendBytes:b+j length:1];
        if (_pending.length>4096) [self fail:@"Unexpected response from GameSurge."];
    }
}
-(BOOL)joinKey:(NSString*)key {
    if (!key || _finished || !_joinedGames || _room) return NO;
    NSDictionary *item=_rooms[key];
    NSString *channel=item[@"channel"];
    if (!channel || -[(NSDate*)item[@"time"] timeIntervalSinceNow]>55) return NO;
    _room=[MORoom new]; _room.channel=channel; _room.host=item[@"host"];
    _room.title=item[@"row"]; _room.nickname=_nick; _notice=nil;
    [self send:[NSString stringWithFormat:@"JOIN %@ %@",channel,mo_roomID(channel)]];
    return YES;
}
-(void)leave {
    if (!_room) return;
    if (_room.joined || !_room.ended) [self send:[@"PART " stringByAppendingString:_room.channel]];
    _room=nil;
}
-(void)choose:(id)sender {
    if (_room) [self leave];
    else if (![self joinKey:_picker.selectedItem.representedObject])
        _notice=@"That listing expired or changed. Select another open room.";
}
-(void)age {
    if (_room && !_room.ended && !_room.confirmed && -_room.started.timeIntervalSinceNow>20) {
        [self send:[@"PART " stringByAppendingString:_room.channel]];
        [_room end:@"The host did not confirm the room in time."];
        _room.joined=NO;
    }
    if (_finished) return;
    if (!_joinedGames && _started && -_started.timeIntervalSinceNow>45) {
        [self fail:@"The room directory did not respond. Check access to GameSurge on TCP port 6667."]; return;
    }
    for (NSString *key in _rooms.allKeys)
        if (-1.0 * [(NSDate *)_rooms[key][@"time"] timeIntervalSinceNow] > 55) [_rooms removeObjectForKey:key];
}
-(void)line:(NSString *)line {
    NSRange trail=[line rangeOfString:@" :"];
    NSString *args=trail.location==NSNotFound ? @"" : [line substringFromIndex:NSMaxRange(trail)];
    NSString *head=trail.location==NSNotFound ? line : [line substringToIndex:trail.location];
    NSMutableArray *fields=[NSMutableArray array];
    for(NSString *p in [head componentsSeparatedByString:@" "]) if (p.length) [fields addObject:p];
    NSString *sender=@"";
    if ([fields.firstObject hasPrefix:@":"]) {
        sender=[[[fields.firstObject substringFromIndex:1] componentsSeparatedByString:@"!"] firstObject];
        [fields removeObjectAtIndex:0];
    }
    if (!fields.count) return;
    NSString *cmd=[fields.firstObject uppercaseString];
    NSString *channel=fields.count>1 ? [fields[1] lowercaseString] : args.lowercaseString;
    NSString *user=sender.lowercaseString;
    if ([cmd isEqual:@"PING"]) {
        [self send:[@"PONG :" stringByAppendingString:args.length ? args : channel]]; return;
    }
    if ([cmd isEqual:@"001"] && !_connected) {
        _connected=YES; _status=@"Joining Mental Omega…";
        [self send:@"JOIN #cncnet-mo-games"]; return;
    }
    if ([_room consume:cmd fields:fields sender:sender text:args]) return;
    if ([@[@"432",@"433",@"451",@"465",@"471",@"473",@"474",@"475",@"477",@"489",@"ERROR"] containsObject:cmd]) {
        [self fail:[NSString stringWithFormat:@"GameSurge declined the connection or channel request (%@).",cmd]];return;
    }
    BOOL joined=[cmd isEqual:@"JOIN"] && [user isEqual:_nick.lowercaseString];
    if ([cmd isEqual:@"366"] && fields.count>2) {channel=[fields[2] lowercaseString];joined=YES;}
    if (joined && [channel isEqual:@"#cncnet-mo-games"]) {
        _joinedGames=YES;_status=@"Connected to the game directory";
    }
    if ([cmd isEqual:@"KICK"] && fields.count>2 && [channel isEqual:@"#cncnet-mo-games"]) {
        user=[fields[2] lowercaseString];
        if ([user isEqual:_nick.lowercaseString]) { [self fail:@"The channel ended this session."];return; }
    }
    if ([cmd isEqual:@"PART"] || [cmd isEqual:@"QUIT"] || [cmd isEqual:@"KICK"] || [cmd isEqual:@"NICK"]) {
        if ([channel isEqual:@"#cncnet-mo-games"] || [cmd isEqual:@"QUIT"] || [cmd isEqual:@"NICK"])
            for(NSString *k in _rooms.allKeys) if ([_rooms[k][@"host"] isEqual:user]) [_rooms removeObjectForKey:k];
        return;
    }
    if (![channel isEqual:@"#cncnet-mo-games"] || !user.length ||
        !([cmd isEqual:@"NOTICE"] || [cmd isEqual:@"PRIVMSG"]) ||
        ![args hasPrefix:@"\001GAME "] || ![args hasSuffix:@"\001"] || args.length<8) return;
    NSArray<NSString *> *f=[[args substringWithRange:NSMakeRange(6,args.length-7)] componentsSeparatedByString:@";"];
    if (f.count<10 || f.count>20 || f[5].length<3 || ![f[3] hasPrefix:@"#"] ||
        f[2].integerValue<1 || f[2].integerValue>8 || !f[4].length || !f[1].length) return;
    NSString *key=[NSString stringWithFormat:@"%@/%@",user,f[3].lowercaseString];
    ++_announcements;
    if ([f[5] characterAtIndex:2]=='1') {[_rooms removeObjectForKey:key];return;}
    if (_rooms.count>=256 && !_rooms[key]) return;
    NSString *state=[f[5] characterAtIndex:0]=='1' ? @"Locked" : [f[5] characterAtIndex:1]=='1' ? @"Password" : @"Open";
    NSUInteger seats=0;
    for (NSString *player in [f[6] componentsSeparatedByString:@","]) if (player.length) ++seats;
    if (seats>8) return;
    NSString *row=[NSString stringWithFormat:@"%@   ·   %@   ·   %lu/%ld   ·   %@\n%@   /   %@   ·   %@",
                   f[4],sender,(unsigned long)seats,(long)f[2].integerValue,state,f[7],f[8],f[1]];
    NSString *open=mo_openRoom(f,user);
    if (seats>=f[2].integerValue && [state isEqual:@"Open"]) row=[row stringByReplacingOccurrencesOfString:@"   ·   Open\n" withString:@"   ·   Full\n"];
    NSMutableDictionary *item=[@{@"time":NSDate.date,@"host":user,@"row":[[row componentsSeparatedByCharactersInSet:[NSCharacterSet characterSetWithRange:NSMakeRange(0,10)]] componentsJoinedByString:@""],@"label":[NSString stringWithFormat:@"%@  ·  %@  ·  %@",sender,f[7],f[8]]} mutableCopy];
    if (open) item[@"channel"]=open;
    _rooms[key]=item;
}
@end

static void mo_browse_rooms() {
    MONativeLobby *lobby=[MONativeLobby new];
    NSAlert *a=[NSAlert new];
    a.messageText=@"Mental Omega  ·  Public games";
    a.informativeText=[NSString stringWithFormat:@"Live CnCNet listings via GameSurge. Your temporary nickname is %@. Join an open 3.3.6 room to view its players and settings. Your name will be visible to them. This preview cannot ready up or play a Windows match.",lobby.nick];
    NSView *panel=[[NSView alloc] initWithFrame:NSMakeRect(0,0,550,371)];
    NSTextField *status=[NSTextField labelWithString:lobby.status];
    status.frame=NSMakeRect(0,345,550,24);
    status.font=[NSFont boldSystemFontOfSize:13];
    [panel addSubview:status];
    NSScrollView *scroll=[NSTextView scrollableTextView];
    scroll.frame=NSMakeRect(0,50,550,286);
    scroll.borderType=NSBezelBorder;
    NSTextView *list=(NSTextView *)scroll.documentView;
    list.editable=NO;
    list.richText=NO;
    list.font=[NSFont systemFontOfSize:13];
    list.textContainerInset=NSMakeSize(10,10);
    list.string=@"Waiting for the game directory…";
    [panel addSubview:scroll];
    lobby.picker=[[NSPopUpButton alloc] initWithFrame:NSMakeRect(0,7,404,30) pullsDown:NO];
    lobby.joinButton=[NSButton buttonWithTitle:@"Join Room" target:lobby action:@selector(choose:)];
    lobby.joinButton.frame=NSMakeRect(410,7,140,30);
    lobby.joinButton.enabled=NO;
    [panel addSubview:lobby.picker];
    [panel addSubview:lobby.joinButton];
    a.accessoryView=panel;
    [a addButtonWithTitle:@"Back"];
    __block NSArray *choices=nil;
    [lobby connect];
    NSTimer *refresh=[NSTimer timerWithTimeInterval:0.5 repeats:YES block:^(NSTimer *t){
        [lobby age];
        MORoom *room=lobby.room;
        lobby.joinButton.title=room ? @"Leave Room" : @"Join Room";
        lobby.picker.hidden=room!=nil;
        if (room) {
            lobby.joinButton.enabled=YES;
            status.stringValue=room.status;
            NSString *roster=room.players.length ? room.players :
                [[room.members.allObjects sortedArrayUsingSelector:@selector(compare:)] componentsJoinedByString:@"   ·   "];
            NSString *body=[NSString stringWithFormat:@"%@\n\n%@\n\n%@\n\n%@",room.title,roster,room.options,room.announcement];
            if (![list.string isEqual:body]) list.string=body;
            return;
        }
        status.stringValue=lobby.notice ?: (lobby.joinedGames && !lobby.finished ?
            [NSString stringWithFormat:@"CnCNet  ·  %lu active games  ·  Live",(unsigned long)lobby.rooms.count] : lobby.status);
        NSMutableArray *rows=[NSMutableArray array],*available=[NSMutableArray array];
        for(NSString *key in [lobby.rooms.allKeys sortedArrayUsingSelector:@selector(compare:)]) {
            NSDictionary *item=lobby.rooms[key];
            [rows addObject:item[@"row"]];
            if(item[@"channel"]) [available addObject:@[key,item[@"label"]]];
        }
        if (![choices isEqual:available]) {
            id selected=lobby.picker.selectedItem.representedObject;
            [lobby.picker removeAllItems];
            [lobby.picker addItemWithTitle:available.count ? @"Choose an open room…" : @"No open 3.3.6 rooms yet"];
            for (NSArray *option in available) {
                NSMenuItem *entry=[[NSMenuItem alloc] initWithTitle:option[1] action:nil keyEquivalent:@""];
                entry.representedObject=option[0];
                [lobby.picker.menu addItem:entry];
                if ([selected isEqual:option[0]]) [lobby.picker selectItem:entry];
            }
            choices=[available copy];
        }
        lobby.picker.enabled=available.count>0;
        lobby.joinButton.enabled=lobby.picker.selectedItem.representedObject!=nil;
        NSString *next=rows.count ? [rows componentsJoinedByString:@"\n\n"] :
            lobby.finished ? @"Disconnected. Return to the main menu to try again." :
            lobby.joinedGames ? @"Listening for game announcements…\nRooms appear when hosts broadcast them." : @"Waiting for the game directory…";
        if (![next isEqual:list.string]) list.string=next;
    }];
    [NSRunLoop.mainRunLoop addTimer:refresh forMode:NSModalPanelRunLoopMode];
    [a runModal];
    [refresh invalidate];
    [lobby close];
}
