// SPDX-License-Identifier: GPL-3.0-or-later
// Measure only this process's own window. No game state or preferences.
#import <AppKit/AppKit.h>
#include <algorithm>
#include <chrono>
#include <cstdio>
using Clock=std::chrono::steady_clock;
static double elapsed(Clock::time_point begin) {
    return std::chrono::duration<double>(Clock::now()-begin).count();
}
static double poll_window() {
    auto start=Clock::now();
    double maximum=0;
    do @autoreleasepool {
        auto enter=Clock::now();
        NSEvent *event=[NSApp nextEventMatchingMask:NSEventMaskAny
                    untilDate:[NSDate dateWithTimeIntervalSinceNow:.002]
                    inMode:NSDefaultRunLoopMode dequeue:YES];
        if (event) [NSApp sendEvent:event];
        [NSApp updateWindows];
        maximum=std::max(maximum,elapsed(enter));
    } while (elapsed(start)<1.25);
    return maximum*1000;
}
int main() {
    @autoreleasepool {
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
        [NSApp finishLaunching];
        auto style=NSWindowStyleMaskTitled|NSWindowStyleMaskClosable|NSWindowStyleMaskMiniaturizable;
        NSWindow *w=[[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,510,112)
                 styleMask:style backing:NSBackingStoreBuffered defer:NO];
        w.title=@"Vibe Edition  ·  Window timing check";
        w.releasedWhenClosed=NO;
        w.restorable=NO;
        NSTextField *label=[NSTextField labelWithString:@"Checking minimize and restore…"];
        label.font=[NSFont systemFontOfSize:19 weight:NSFontWeightSemibold];
        [label sizeToFit];
        [label setFrameOrigin:NSMakePoint(40,44)];
        [w.contentView addSubview:label];
        [w center];
        [w makeKeyAndOrderFront:nil];
        poll_window();
        const auto original=w.animationBehavior;
        for (int test=0;test<3;test++) {
            w.animationBehavior=test==1?NSWindowAnimationBehaviorNone:original;
            for (int hide=1;hide>=0;--hide) {
                auto start=Clock::now();
                if (test==2) {
                    if (hide) [NSApp hide:nil]; else [NSApp unhide:nil];
                } else if (hide) [w miniaturize:nil]; else [w deminiaturize:nil];
                double request=1000*elapsed(start);
                double worst=poll_window();
                printf("%s %s call %.2f ms, peak event delay %.2f ms, minimized %d hidden %d visible %d\n",
                    test==2?"app":test?"none":"normal",hide?(test==2?"hide":"minimize"):"restore",
                    request,worst,int(w.miniaturized),int(NSApp.hidden),
                    int((w.occlusionState&NSWindowOcclusionStateVisible)!=0));
                if (int(test==2?NSApp.hidden:w.miniaturized)!=hide) return 2;
            }
        }
        [w close];
    }
}
