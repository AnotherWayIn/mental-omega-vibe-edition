// SPDX-License-Identifier: GPL-3.0-or-later
// Exercise the native panel in its own process using only its own AppKit controls.
#import <AppKit/AppKit.h>
@interface TestPasteboard: NSObject
+ (NSPasteboard*)generalPasteboard;
@end
@implementation TestPasteboard
+ (NSPasteboard*)generalPasteboard {
    static NSPasteboard *board=[NSPasteboard pasteboardWithUniqueName];
    return board;
}
@end
#define NSPasteboard TestPasteboard
#include "../platform/sdl/mo_session.inc"
#undef NSPasteboard

static NSView *findControl(NSView *view, Class cls, NSString *title) {
    if ([view isKindOfClass:cls] && (title ? [[(NSButton*)view title] isEqualToString:title] : [(NSTextField*)view isEditable])) return view;
    for (NSView *child in view.subviews) {
        NSView *found=findControl(child,cls,title);
        if (found) return found;
    }
    return nil;
}
static NSInteger missionLevel=-1;
static BOOL drive(NSArray *steps) {
    __block NSUInteger pos=0;
    NSDate *deadline=[NSDate dateWithTimeIntervalSinceNow:18];
    NSTimer *timer=[NSTimer timerWithTimeInterval:0.12 repeats:YES block:^(NSTimer *t) {
        if (deadline.timeIntervalSinceNow<0) {
            fprintf(stderr,"Timed out at button %lu\n",(unsigned long)pos);
            exit(9);
        }
        if (pos>=steps.count) return;
        NSView *v=NSApp.modalWindow.contentView;
        NSButton *b=(NSButton*)findControl(v,NSButton.class,steps[pos]);
        if (!b) return;
        if ([b.title isEqualToString:@"Start Mission"] && missionLevel>=0) {
            NSView *region=b.window.contentView;
            NSMutableArray *views=[NSMutableArray arrayWithObject:region];
            while (views.count) {
                NSView *item=views.lastObject;
                [views removeLastObject];
                [views addObjectsFromArray:item.subviews];
                if ([item isKindOfClass:NSPopUpButton.class] && [(NSPopUpButton*)item numberOfItems]==3) {
                    [(NSPopUpButton*)item selectItemAtIndex:missionLevel];
                    break;
                }
            }
        }
        if ([b.title isEqualToString:@"Review Invite"] || [b.title isEqualToString:@"Play"] || ([b.title isEqualToString:@"Start"] && [steps containsObject:@"Enter Invite"])) {
            NSTextField *edit=(NSTextField*)findControl(v,NSTextField.class,nil);
            if (!edit.editable) {fprintf(stderr,"No text input\n");exit(6);}
            edit.stringValue=[TestPasteboard.generalPasteboard stringForType:NSPasteboardTypeString];
        }
        ++pos;
        [b performClick:nil];
    }];
    [[NSRunLoop mainRunLoop] addTimer:timer forMode:NSModalPanelRunLoopMode];
    BOOL ok=mo_native_session();
    [timer invalidate];
    return ok && pos==steps.count;
}
int main(int argc,char **argv){
    @autoreleasepool {
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
        [NSApp finishLaunching];
        for (missionLevel=-1;missionLevel<=2;missionLevel++) {
            const char *expected=missionLevel==0?"0":missionLevel==2?"2":"1";
            if (!drive(@[@"Choose Mission…",@"Start Mission"]) || strcmp(getenv("MO_MISSION_ID"),"all1") || strcmp(getenv("MO_DIFFICULTY"),expected)) return 2;
        }
        puts("PASS mission selection, default Normal and all three difficulty settings"); fflush(stdout);
        if (argc>1 && !strcmp(argv[1],"--missions-only")) return 0;
        unsetenv("MO_MISSION_ID");
        if (!drive(@[@"CnCNet…",@"Host Internet Game",@"Copy Code and Play"])) return 3;
        NSString *host=@(getenv("MO_CNCNET_PAIR"));
        unsetenv("MO_CNCNET_PAIR");
        if (!drive(@[@"CnCNet…",@"Join Internet Game",@"Play"])) return 4;
        NSArray *a=[host componentsSeparatedByString:@":"], *b=[@(getenv("MO_CNCNET_PAIR")) componentsSeparatedByString:@":"];
        if (a.count!=4 || b.count!=4 || ![a[2] isEqualToString:b[3]] || ![a[3] isEqualToString:b[2]]) return 5;
        puts("PASS reserved, copied to isolated clipboard, joined, validated reciprocal relay endpoints");
        fflush(stdout);
        unsetenv("MO_CNCNET_PAIR");
        if (!drive(@[@"CnCNet…",@"Direct Match Test…",@"Create Invite",@"Copy Invite",@"Start"])) return 7;
        NSString *first=@(getenv("MO_SPAWN_DIR"));
        NSArray *route=[@(getenv("MO_CNCNET_PAIR")) componentsSeparatedByString:@":"];
        unsetenv("MO_CNCNET_PAIR");
        unsetenv("MO_SPAWN_DIR");
        if (!drive(@[@"CnCNet…",@"Direct Match Test…",@"Enter Invite",@"Start"])) return 8;
        NSString *second=@(getenv("MO_SPAWN_DIR"));
        NSArray *peer=[@(getenv("MO_CNCNET_PAIR")) componentsSeparatedByString:@":"];
        if ([first isEqual:second] || ![route[2] isEqual:peer[3]] || ![route[3] isEqual:peer[2]]) return 9;
        for(NSString *dir in @[first,second]){
            NSString *ini=[NSString stringWithContentsOfFile:[dir stringByAppendingPathComponent:@"spawn.ini"] encoding:NSASCIIStringEncoding error:nil];
            if (![ini containsString:dir==first?@"Name=One\r\nGameMode":@"Name=Two\r\nGameMode"] || ![ini containsString:@"Seed=908"]) return 10;
        }
        [TestPasteboard.generalPasteboard releaseGlobally];
        puts("PASS direct host and guest panels generated reciprocal game profiles from an MO3 invitation");
        return 0;
    }
}
