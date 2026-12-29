// SPDX-License-Identifier: GPL-3.0-or-later
#include "../platform/sdl/mo_lobby.inc"
@interface MOCensus : MONativeLobby
@end
@implementation MOCensus
-(void)line:(NSString*)line {
    NSUInteger before=self.announcements;
    [super line:line];
    if(self.announcements==before)return;
    NSRange r=[line rangeOfString:@"\001GAME "];
    if (r.location==NSNotFound) return;
    NSArray<NSString*> *f=[[line substringFromIndex:NSMaxRange(r)] componentsSeparatedByString:@";"];
    NSString *shape=[f[3] stringByReplacingOccurrencesOfString:@"[0-9]" withString:@"#" options:NSRegularExpressionSearch range:NSMakeRange(0,f[3].length)];
    if (![shape hasPrefix:@"#cncnet-mo-game"] || [shape rangeOfString:@"[^#]" options:NSRegularExpressionSearch range:NSMakeRange(15,shape.length-15)].location!=NSNotFound) shape=@"other";
    if ([f[0] rangeOfString:@"[^a-zA-Z0-9.]" options:NSRegularExpressionSearch].location!=NSNotFound) return;
    printf("revision %.9s, client 3.3.6 %d, channel %s, fields %lu, flags %lu, map id %lu, standard %d, v2 %d\n",f[0].UTF8String,[f[1] isEqual:@"3.3.6"], shape.UTF8String,(unsigned long)f.count,(unsigned long)f[5].length,(unsigned long)(f.count>12?f[12].length:0),[f[8].lowercaseString isEqual:@"standard"],![f[9] isEqual:@"[DYN]"]);
    fflush(stdout);
}
@end
int main(){
    @autoreleasepool {
        MOCensus *session=[MOCensus new];[session connect];
        NSDate *stop=[NSDate dateWithTimeIntervalSinceNow:46];
        while(!session.finished && stop.timeIntervalSinceNow>0) {
            @autoreleasepool {[NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.2]];[session age];}
        }
        [session close]; return session.announcements?0:1;
    }
}
