// SPDX-License-Identifier: GPL-3.0-or-later
#include <unistd.h>
// Isolated two-player handoff for comparing the native engine with an
// independently installed 3.3.6 client. No remote paths or launch arguments.
static NSString *mo_direct_code(uint32_t host, uint32_t guest, uint32_t game) {
    if (!(host&65535) || !(guest&65535) || (host&65535)==(guest&65535) || !game || game>INT32_MAX) return nil;
    return [NSString stringWithFormat:@"MO3-%08X-%08X-%08X",host,guest,game];
}
static NSString *mo_direct_prepare(NSString *code, BOOL hosting, NSString *mapPath, NSString *dir) {
    uint32_t host=0,guest=0,game=0;
    if (code.length!=30 || sscanf(code.UTF8String,"MO3-%8X-%8X-%8X",&host,&guest,&game)!=3 ||
        ![code isEqual:mo_direct_code(host,guest,game)]) return nil;
    NSData *map=[NSData dataWithContentsOfFile:mapPath];
    if (map.length!=133557) return nil;
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(map.bytes,(CC_LONG)map.length,digest);
    NSMutableString *identifier=[NSMutableString string];
    for (unsigned char b:digest) [identifier appendFormat:@"%02x",b];
    if (![identifier isEqual:@"2f3b229d24ce7d113f7dda1d0a331359e6ec7e5f98aed8fcdfedfcd33c5e4d44"]) return nil;
    uint32_t mine=hosting?host:guest, other=hosting?guest:host;
    NSString *text=[NSString stringWithFormat:
        @"[Settings]\nName=%@\nGameMode=1\nGameModeName=Standard\nMapName=Action Reaction\n"
        @"Scenario=spawnmap.ini\nUIMapName=Action Reaction\nLocalGameID=1701\nGameSpeed=3\nSide=%d\nColor=%d\n"
        @"Bases=Yes\nShortGame=Yes\nMCVRedeploy=Yes\nMultiEngineer=No\nCrates=No\nSuperweapons=Yes\n"
        @"FogOfWar=No\nBuildOffAlly=Yes\nCredits=10000\nUnitCount=3\nTechLevel=10\nPlayerCount=2\nAIPlayers=0\n"
        @"Seed=908\nIsSinglePlayer=No\nUIGameMode=Standard\nHost=%@\nGameID=%u\nPort=%d\n"
        @"FrameSendRate=4\nMaxAhead=24\nProtocol=2\n[Other1]\nName=%@\nSide=%d\nColor=%d\nIsSpectator=No\n"
        @"Ip=0.0.0.0\nPort=%d\n[Tunnel]\nIp=149.28.164.124\nPort=50000\n[SpawnLocations]\nMulti1=0\nMulti2=1\n",
        hosting?@"One":@"Two",hosting?0:3,hosting?0:1,hosting?@"Yes":@"No",game,(int32_t)mine,
        hosting?@"Two":@"One",hosting?3:0,hosting?1:0,(int32_t)other];
    NSData *ini=[[text stringByReplacingOccurrencesOfString:@"\n" withString:@"\r\n"] dataUsingEncoding:NSASCIIStringEncoding];
    if (![map writeToFile:[dir stringByAppendingPathComponent:@"spawnmap.ini"] options:NSDataWritingWithoutOverwriting error:nil] ||
        ![ini writeToFile:[dir stringByAppendingPathComponent:@"spawn.ini"] options:NSDataWritingWithoutOverwriting error:nil]) return nil;
    return [NSString stringWithFormat:@"%@:%u:%u",moRelay,mine&65535,other&65535];
}
static bool mo_direct_start() {
    NSAlert *intro=mo_alert(@"Direct match test", @"Action Reaction  ·  Standard  ·  Two players\n\nTest a private game through CnCNet Australia using the same starting setup on each computer. The host uses this Mac app. The guest needs this build or the Windows test launcher with Mental Omega 3.3.6. Windows sync is unverified. This does not join a public lobby.");
    [intro addButtonWithTitle:@"Create Invite"];[intro addButtonWithTitle:@"Enter Invite"];[intro addButtonWithTitle:@"Back"];
    NSInteger action=[intro runModal]-NSAlertFirstButtonReturn;
    if (action!=0 && action!=1) return false;
    BOOL hosting=action==0;
    NSString *code=nil;
    if (hosting) {
        NSArray *slots=mo_reserve();
        if (slots.count==2) code=mo_direct_code([slots[0] unsignedIntValue],[slots[1] unsignedIntValue],1+arc4random_uniform(INT32_MAX-1));
        if (!code) { [mo_alert(@"Couldn’t reserve a match",@"Check your connection to CnCNet Australia and try again.") runModal];return false; }
        NSAlert *invite=mo_alert(@"Private test invitation",@"Copy this temporary code and share it privately with your opponent. Both players should press Start at the same time.");
        NSTextField *field=[NSTextField textFieldWithString:code];
        field.frame=NSMakeRect(0,0,320,26);field.editable=NO;field.selectable=YES;
        field.font=[NSFont monospacedSystemFontOfSize:14 weight:NSFontWeightMedium];
        invite.accessoryView=field;
        [invite addButtonWithTitle:@"Copy Invite"];[invite addButtonWithTitle:@"Start"];[invite addButtonWithTitle:@"Back"];
        for (;;) {
            NSInteger choice=[invite runModal]-NSAlertFirstButtonReturn;
            if (choice==1) break;
            if (choice!=0) return false;
            [NSPasteboard.generalPasteboard clearContents];
            [NSPasteboard.generalPasteboard setString:code forType:NSPasteboardTypeString];
            invite.messageText=@"Invite copied";
        }
    } else {
        NSAlert *input=mo_alert(@"Join a direct test",@"Paste the MO3 invitation from your host. Start when the host is ready.");
        NSTextField *field=[[NSTextField alloc] initWithFrame:NSMakeRect(0,0,334,25)];
        input.accessoryView=field;input.window.initialFirstResponder=field;
        [input addButtonWithTitle:@"Start"];[input addButtonWithTitle:@"Back"];
        if ([input runModal]!=NSAlertFirstButtonReturn) return false;
        code=[field.stringValue.uppercaseString stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
    }
    NSString *map=[NSBundle.mainBundle pathForResource:@"actionreaction" ofType:@"yrm" inDirectory:@"Game"];
    NSString *dir=[NSTemporaryDirectory() stringByAppendingPathComponent:[@"mo-match-" stringByAppendingString:NSUUID.UUID.UUIDString]];
    NSFileManager *files=NSFileManager.defaultManager;
    if (!map || ![files createDirectoryAtPath:dir withIntermediateDirectories:NO attributes:@{NSFilePosixPermissions:@0700} error:nil]) {
        [mo_alert(@"Game setup failed",@"The packaged map or temporary match folder is unavailable.") runModal];return false;
    }
    NSString *route=mo_direct_prepare(code,hosting,map,dir);
    if (!route) {
        [files removeItemAtPath:dir error:nil];
        [mo_alert(@"Cannot prepare the match",@"Check the MO3 code and the version of Action Reaction bundled with this app.") runModal];return false;
    }
    // Remove only the invitation files we created on normal exit. Preserve saves.
    atexit_b(^{
        @autoreleasepool {
            NSFileManager *fm=NSFileManager.defaultManager;
            [fm removeItemAtPath:[dir stringByAppendingPathComponent:@"spawn.ini"] error:nil];
            [fm removeItemAtPath:[dir stringByAppendingPathComponent:@"spawnmap.ini"] error:nil];
            rmdir(dir.fileSystemRepresentation);
        }
    });
    setenv("MO_SPAWN_DIR",dir.fileSystemRepresentation,1);
    setenv("MO_CNCNET_PAIR",route.UTF8String,1);
    return true;
}
