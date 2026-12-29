// SPDX-License-Identifier: GPL-3.0-or-later
#include "mo_lobby.inc"
// Included by host_apple.mm on macOS. Online sessions are private to two native copies.
// The relay provides peer IDs via the CnCNet v2 /request endpoint.
static NSString *const moRelay = @"149.28.164.124:50000";
static NSAlert *mo_alert(NSString *title, NSString *body) {
    NSAlert *a=[NSAlert new];
    a.messageText=title;
    a.informativeText=body;
    return a;
}
static NSArray *mo_reserve() {
    NSURL *url=[NSURL URLWithString:[NSString stringWithFormat:@"http://%@/request?clients=2",moRelay]];
    NSURLRequest *r=[NSURLRequest requestWithURL:url cachePolicy:NSURLRequestReloadIgnoringLocalCacheData timeoutInterval:8];
    __block NSData *result=nil;
    __block BOOL done=NO;
    NSAlert *progress=mo_alert(@"Connecting to CnCNet Australia", @"Reserving two slots for your private match…");
    [progress addButtonWithTitle:@"Cancel"];
    NSModalSession session=[NSApp beginModalSessionForWindow:progress.window];
    NSURLSessionDataTask *task=[[NSURLSession sharedSession] dataTaskWithRequest:r completionHandler:^(NSData *data, NSURLResponse *response, NSError *err){
        dispatch_async(dispatch_get_main_queue(), ^{
            if (!err && [(NSHTTPURLResponse *)response statusCode]==200 && data.length<128)
                result=data;
            done=YES;
        });
    }];
    [task resume];
    while (!done && [NSApp runModalSession:session]==NSModalResponseContinue)
        [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.04]];
    [NSApp endModalSession:session];
    [progress.window orderOut:nil];
    if (!done) [task cancel];
    if (!result) return nil;
    id pair=[NSJSONSerialization JSONObjectWithData:result options:0 error:nil];
    if (![pair isKindOfClass:[NSArray class]] || [pair count]!=2) return nil;
    for (id n in pair) if (![n isKindOfClass:[NSNumber class]] || [n integerValue]==0) return nil;
    return pair;
}
#include "mo_direct.inc"
#include "mo_identity.inc"
#include "mo_tailnet.inc"
#include "mo_graphics.inc"
static bool mo_mission() {
    NSString *path=[NSBundle.mainBundle pathForResource:@"Missions" ofType:@"tsv" inDirectory:@"Game"];
    NSString *lines=path ? [NSString stringWithContentsOfFile:path encoding:NSUTF8StringEncoding error:nil] : nil;
    NSPopUpButton *missions=[[NSPopUpButton alloc] initWithFrame:NSMakeRect(0,40,405,28) pullsDown:NO];
    for (NSString *line in [lines componentsSeparatedByString:@"\n"]) {
        NSArray *parts=[line componentsSeparatedByString:@"\t"];
        if (parts.count!=2) continue;
        [missions addItemWithTitle:parts.lastObject];
        missions.lastItem.representedObject=parts.firstObject;
    }
    if (missions.numberOfItems==0) {
        [mo_alert(@"Mission list unavailable", @"The Game folder is missing its mission index.") runModal];
        return false;
    }
    NSPopUpButton *level=[[NSPopUpButton alloc] initWithFrame:NSMakeRect(0,0,405,28) pullsDown:NO];
    [level addItemsWithTitles:@[@"Easy",@"Normal",@"Hard"]];
    [level selectItemAtIndex:1];
    NSAlert *choose=mo_alert(@"Choose a mission", @"Choose a mission and difficulty. Campaigns are experimental. Objectives, triggers and saves can still fail.");
    NSView *panel=[[NSView alloc] initWithFrame:NSMakeRect(0,0,405,70)];
    [panel addSubview:missions];
    [panel addSubview:level];
    mo_brand(choose,panel);
    [choose addButtonWithTitle:@"Start Mission"];
    [choose addButtonWithTitle:@"Back"];
    if ([choose runModal]!=NSAlertFirstButtonReturn) return false;
    NSString *entry=missions.selectedItem.representedObject;
    if (!entry.length) return false;
    setenv("MO_MISSION_ID",entry.UTF8String,1);
    setenv("MO_DIFFICULTY",level.indexOfSelectedItem==0 ? "0" : level.indexOfSelectedItem==2 ? "2" : "1",1);
    return true;
}
extern "C" bool mo_native_session() {
    @autoreleasepool {
        if (getenv("MO_CNCNET_PAIR") || getenv("RA2_NATIVE_INPUT_SCRIPT")) return true;
        mo_video::load();
        mo_link::LauncherScope invitations;
        [NSApp activateIgnoringOtherApps:YES];
        for (;;) {
            if (NSString *link=mo_link::take_invitation()) {
                if (mo_link::start(link)) return true;
                continue;
            }
            NSAlert *choice=mo_alert(@MO_EDITION_TITLE, @"3.3.6   ·   Apple Silicon");
            mo_brand(choice);
            for (NSString *s in @[@"Play Offline or LAN",@"Choose Mission…",@"Tailscale…",@"CnCNet…",@"Graphics & Display…",@"Quit"])
                [choice addButtonWithTitle:s];
            NSInteger mode=mo_link::choose(choice)-NSAlertFirstButtonReturn;
            if (mo_link::pending) continue;
            if (mode==0) return true;
            if (mode==1) { if (mo_mission()) return true; continue; }
            if (mode==2) { if (mo_link::start()) return true; continue; }
            if (mode==4) { mo_video::edit(); continue; }
            if (mode!=3) return false;
            NSAlert *online=mo_alert(@"CnCNet", @"Host or join a private Mac game through CnCNet Australia. Public rooms do not support starting a match yet. Direct Match Test uses a separate invite.");
            mo_brand(online);
            for (NSString *s in @[@"Host Internet Game",@"Join Internet Game",@"Browse CnCNet Games",@"Direct Match Test…",@"Back"])
                [online addButtonWithTitle:s];
            mode=[online runModal]-NSAlertFirstButtonReturn+1;
            if (mode==3) { mo_browse_rooms(); continue; }
            if (mode==4) { if (mo_direct_start()) return true; continue; }
            if (mode!=1 && mode!=2) continue;
            unsigned local=0,other=0;
            if (mode==1) {
                NSArray *ids=mo_reserve();
                local=[ids.firstObject unsignedShortValue];
                other=[ids.lastObject unsignedShortValue];
                if (local && other && local!=other) {
                    NSString *code=[NSString stringWithFormat:@"MO-%04X-%04X",local,other];
                    NSAlert *host=mo_alert(code,@"Give this code to your opponent now. In the game choose Network, then New. Start when your opponent accepts.");
                    [host addButtonWithTitle:@"Copy Code and Play"];
                    [host addButtonWithTitle:@"Back"];
                    if ([host runModal]!=NSAlertFirstButtonReturn) continue;
                    [NSPasteboard.generalPasteboard clearContents];
                    [NSPasteboard.generalPasteboard setString:code forType:NSPasteboardTypeString];
                }
            } else {
                NSAlert *join=mo_alert(@"Join a native match", @"Enter the host’s code. In the game choose Network, select the host’s game, click Join and then Accept.");
                NSTextField *field=[[NSTextField alloc] initWithFrame:NSMakeRect(0,0,280,26)];
                field.placeholderString=@"MO-0000-0000";
                join.accessoryView=field;
                join.window.initialFirstResponder=field;
                [join addButtonWithTitle:@"Play"];
                [join addButtonWithTitle:@"Back"];
                if ([join runModal]!=NSAlertFirstButtonReturn) continue;
                NSString *code=[field.stringValue.uppercaseString stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
                if (code.length!=12 || sscanf(code.UTF8String,"MO-%4X-%4X",&other,&local)!=2 ||
                    ![code isEqualToString:[NSString stringWithFormat:@"MO-%04X-%04X",other,local]]) local=0;
            }
            if (local && other && local!=other) {
                NSString *spec=[NSString stringWithFormat:@"%@:%u:%u",moRelay,local,other];
                setenv("MO_CNCNET_PAIR",spec.UTF8String,1);
                setenv("MO_NATIVE_ROLE",mode==1 ? "host" : "guest",1);
                return true;
            }
            [mo_alert(@"Couldn’t start the match",mode==1 ? @"The relay did not return two available slots. Check the connection or try again later." : @"Check the invite code with your host.") runModal];
        }
    }
}
