// SPDX-License-Identifier: GPL-3.0-or-later
// Register before Cocoa finishes launching and again after SDL has installed its
// own drop handler. Leave SDL's delegate and normal file events alone. All state
// lives on AppKit's main thread. Never put the invitation on a command line.
namespace mo_link {
static bool launching=false;
static NSString *pending=nil;
static __weak NSWindow *accepting=nil;

static NSString *take_invitation() {
    NSString *url=pending;
    pending=nil;
    return url;
}
static NSInteger choose(NSAlert *panel) {
    accepting=panel.window;
    NSInteger status=[panel runModal];
    accepting=nil;
    return status;
}

static void busy() {
    // A URL opened during a match must never switch peers, pause the simulation
    // or steal keyboard input. Show one brief advisory outside the game surface.
    static NSPanel *notice=nil;
    if (notice || !NSApp.mainWindow) return;
    NSRect frame=NSApp.mainWindow.frame;
    NSRect rect=NSMakeRect(NSMidX(frame)-204,NSMaxY(frame)-116,408,68);
    notice=[[NSPanel alloc] initWithContentRect:rect
        styleMask:NSWindowStyleMaskNonactivatingPanel|NSWindowStyleMaskBorderless
        backing:NSBackingStoreBuffered defer:NO];
    notice.level=NSFloatingWindowLevel;
    notice.collectionBehavior=NSWindowCollectionBehaviorCanJoinAllSpaces|NSWindowCollectionBehaviorFullScreenAuxiliary;
    notice.ignoresMouseEvents=YES;
    notice.releasedWhenClosed=NO;
    NSTextField *label=[NSTextField wrappingLabelWithString:
        @"Tailscale invite received. Return to the launcher and open the link again to join."];
    label.frame=NSMakeRect(18,8,372,46);
    [notice.contentView addSubview:label];
    [notice orderFront:nil];
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW,5*NSEC_PER_SEC),dispatch_get_main_queue(),^{
        [notice orderOut:nil];
        notice=nil;
    });
}
}

@interface MOInvitationHandler : NSObject
+(void)install;
@end
@implementation MOInvitationHandler
+(void)install {
    [NSAppleEventManager.sharedAppleEventManager setEventHandler:self
        andSelector:@selector(openInvite:reply:) forEventClass:kInternetEventClass andEventID:kAEGetURL];
}
+(void)willLaunch:(NSNotification *)note {
    [self install];
}
+(void)openInvite:(NSAppleEventDescriptor *)event reply:(NSAppleEventDescriptor *)reply {
    using namespace mo_link;
    NSString *url=[[event paramDescriptorForKeyword:keyDirectObject] stringValue];
    BOOL interruptible=accepting && NSApp.modalWindow==accepting;
    if (!launching && !interruptible) {
        busy();
        return;
    }
    if (pending) return;
    pending=(url.length && url.length<=maxURLLength) ? [url copy] : @"";
    if (interruptible) [NSApp stopModalWithCode:NSModalResponseAbort];
}
@end

extern "C" void mo_prepare_invitations() {
    @autoreleasepool {
        mo_link::launching=true;
        // Do not create NSApp here. SDL needs to create its subclass itself.
        [NSNotificationCenter.defaultCenter addObserver:MOInvitationHandler.class
            selector:@selector(willLaunch:) name:NSApplicationWillFinishLaunchingNotification object:nil];
    }
}
namespace mo_link {
struct LauncherScope {
    LauncherScope() {
        [NSNotificationCenter.defaultCenter removeObserver:MOInvitationHandler.class
            name:NSApplicationWillFinishLaunchingNotification object:nil];
        [MOInvitationHandler install];
        launching=false;
    }
    ~LauncherScope() { pending=nil; accepting=nil; }
};
}
