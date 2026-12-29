// SPDX-License-Identifier: GPL-3.0-or-later
// Room admission is available only on an explicit user action for an advertised
// open R8 room. No chat, automatic ready, executable verification or launch.
#import <CommonCrypto/CommonDigest.h>

static BOOL mo_matches(NSString *s, NSString *pattern) {
    return s.length && [s rangeOfString:pattern options:NSRegularExpressionSearch].length==s.length;
}
static NSString *mo_roomID(NSString *channel) {
    // Public non-password game naming convention in CnCNetLobby.JoinGame.
    // Use the original case for the ASCII channel and lowercase hex encoding.
    NSData *data=[channel dataUsingEncoding:NSASCIIStringEncoding];
    if (!data.length) return nil;
    unsigned char digest[CC_SHA1_DIGEST_LENGTH];
    CC_SHA1(data.bytes,(CC_LONG)data.length,digest);
    return [NSString stringWithFormat:@"%02x%02x%02x%02x%02x",digest[0],digest[1],digest[2],digest[3],digest[4]];
}
static NSString *mo_openRoom(NSArray<NSString*> *f,NSString *host) {
    if (f.count!=11 || ![f[0] isEqual:@"R8"] || ![f[1] isEqual:@"3.3.6"] ||
        !mo_matches(f[2],@"[2-8]") || !mo_matches(f[3],@"#cncnet-mo-game[0-9]{7}") ||
        ![f[5] isEqual:@"00000"]) return nil;
    NSArray<NSString*> *names=[f[6] componentsSeparatedByString:@","];
    if (names.count>=f[2].integerValue || ![names.firstObject.lowercaseString isEqual:host]) return nil;
    return f[3];
}

@interface MORoom : NSObject
@property(nonatomic,copy) NSString *channel,*host,*title,*nickname,*status,*options,*players,*announcement;
@property(nonatomic,strong) NSMutableSet<NSString*> *members;
@property(nonatomic,strong) NSDate *started;
@property(nonatomic) BOOL joined,confirmed,ended;
-(BOOL)consume:(NSString *)cmd fields:(NSArray<NSString*>*)f sender:(NSString*)sender text:(NSString *)args;
@end
@implementation MORoom
-(instancetype)init {
    if ((self=[super init])) {
        _started=[NSDate date];_members=[NSMutableSet set];
        _status=@"Waiting for GameSurge…";_options=@"";_players=@"";_announcement=@"";
    }
    return self;
}
-(void)end:(NSString*)reason {
    _status=reason; _ended=YES; _confirmed=NO;
}
-(void)settings:(NSString*)payload {
    if ([payload hasPrefix:@"PO "]) {
        NSArray<NSString*> *fields=[[payload substringFromIndex:3] componentsSeparatedByString:@";"];
        NSMutableArray *lines=[NSMutableArray array];
        BOOL present=NO;
        for (NSUInteger i=0;i<fields.count && fields[i].length;) {
            NSString *name=fields[i++];
            BOOL ai=mo_matches(name,@"[0-2]");
            if (i>=fields.count || lines.count>=8 || !mo_matches(fields[i],@"[0-9]{1,10}") || fields[i].longLongValue>INT32_MAX) return;
            uint32_t v=(uint32_t)fields[i++].longLongValue;
            if (!ai && (i>=fields.count || !mo_matches(fields[i],@"[012]"))) return;
            NSString *state=ai ? @"Computer" : (@[@"Waiting",@"Ready",@"Auto ready"][fields[i++].integerValue]);
            if (!ai && [name.lowercaseString isEqual:_nickname.lowercaseString]) present=YES;
            [lines addObject:[NSString stringWithFormat:@"%@   ·   %@   ·   side %u   ·   color %u   ·   start %u   ·   team %u",
                name,state,v>>24,(v>>16)&255,(v>>8)&255,v&255]];
        }
        if (lines.count) {
            _players=[lines componentsJoinedByString:@"\n"];
            _status=present ? @"Listed by host  ·  Windows gameplay unavailable" : @"Waiting for the host to assign a slot…";
        }
    } else if ([payload hasPrefix:@"GO "]) {
        NSArray<NSString*> *fields=[[payload substringFromIndex:3] componentsSeparatedByString:@";"];
        for (NSUInteger i=1;i+5<fields.count;++i) {
            if (!mo_matches(fields[i],@"[0-9a-fA-F]{40}")) continue;
            if (!mo_matches(fields[i+2],@"[0-9]{1,3}") || !mo_matches(fields[i+3],@"-?[0-9]{1,4}") ||
                !mo_matches(fields[i+4],@"[0-9]{1,3}") || !mo_matches(fields[i+5],@"-?[0-9]{1,10}")) return;
            _options=[NSString stringWithFormat:@"%@   ·   protocol %@   ·   send rate %@   ·   ahead %@\nMap ID   %@",
                      fields[i+1],fields[i+4],fields[i+2],fields[i+3],fields[i].lowercaseString];
            return;
        }
    } else if ([payload hasPrefix:@"START "] || [payload hasPrefix:@"STARTV2 "] || [payload hasPrefix:@"STARTV3 "]) {
        _announcement=@"The host started the game. This preview cannot launch a verified Windows match.";
    } else if ([payload hasPrefix:@"NVRFY "] || [payload hasPrefix:@"MM "]) {
        _announcement=@"The host reported a file verification or compatibility problem.";
    } else if ([payload isEqual:@"GETREADY"]) {
        _announcement=@"The host requested Ready. This native preview cannot confirm compatibility.";
    }
}
-(BOOL)consume:(NSString *)cmd fields:(NSArray<NSString*>*)f sender:(NSString*)sender text:(NSString *)args {
    if (_ended) return NO;
    NSString *user=sender.lowercaseString;
    BOOL me=[user isEqual:_nickname.lowercaseString];
    NSString *ch=f.count>1 ? f[1].lowercaseString : args.lowercaseString;
    if (f.count>2 && [f[2].lowercaseString isEqual:_channel] &&
        [@[@"403",@"405",@"407",@"437",@"439",@"471",@"473",@"474",@"475",@"476",@"477",@"489"] containsObject:cmd]) {
        [self end:[NSString stringWithFormat:@"GameSurge declined the join (%@). Refresh the directory or choose another room.",cmd]];
        return YES;
    }
    if ([cmd isEqual:@"353"] && f.count>=4 && [f.lastObject.lowercaseString isEqual:_channel]) {
        for (NSString *name in [args componentsSeparatedByString:@" "]) {
            NSString *n=[name.lowercaseString stringByTrimmingCharactersInSet:[NSCharacterSet characterSetWithCharactersInString:@"@+%~&"]];
            if (n.length && _members.count<64) [_members addObject:n];
        }
        return YES;
    }
    if ([cmd isEqual:@"366"] && f.count>2 && [f[2].lowercaseString isEqual:_channel]) {
        if (!_joined || ![_members containsObject:_host] || ![_members containsObject:_nickname.lowercaseString]) {
            [self end:@"The advertised host is no longer in this room."];return YES;
        }
        _confirmed=YES;
        if (!_players.length) _status=@"Joined  ·  Waiting for host settings…";
        return YES;
    }
    BOOL quits=[cmd isEqual:@"QUIT"] || [cmd isEqual:@"NICK"];
    if (![ch isEqual:_channel] && !quits) return NO;
    if ([cmd isEqual:@"JOIN"]) {
        if (me) _joined=YES;
        if (_members.count<64) [_members addObject:user];
    } else if ([cmd isEqual:@"PART"] || [cmd isEqual:@"KICK"] || quits) {
        NSString *departing=[cmd isEqual:@"KICK"] && f.count>2 ? f[2].lowercaseString : user;
        [_members removeObject:departing];
        if ([departing isEqual:_host]) [self end:@"The host left this room."];
        if ([departing isEqual:_nickname.lowercaseString]) { _joined=NO;[self end:@"You left the room or were removed by the host."]; }
    } else if (_joined && [user isEqual:_host] && ([cmd isEqual:@"NOTICE"] || [cmd isEqual:@"PRIVMSG"]) &&
               args.length>=3 && [args hasPrefix:@"\001"] && [args hasSuffix:@"\001"]) {
        NSString *content=[args substringWithRange:NSMakeRange(1,args.length-2)];
        if ([content rangeOfCharacterFromSet:NSCharacterSet.controlCharacterSet].location==NSNotFound)
            [self settings:content];
    }
    return !quits;
}
@end
