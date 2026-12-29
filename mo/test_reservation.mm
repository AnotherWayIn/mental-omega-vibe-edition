// SPDX-License-Identifier: GPL-3.0-or-later
#import <AppKit/AppKit.h>
#include "../platform/sdl/mo_session.inc"
int main() {
    @autoreleasepool {
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
        [NSApp finishLaunching];
        NSArray *ids=mo_reserve();
        unsigned a=[ids.firstObject unsignedShortValue], b=[ids.lastObject unsignedShortValue];
        if ([ids count]!=2 || !a || !b || a==b) return 1;
        puts("PASS: AppKit reserved two distinct relay IDs.");
        return 0;
    }
}
