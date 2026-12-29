// SPDX-License-Identifier: GPL-3.0-or-later
// clang++ -std=c++17 -fobjc-arc -framework AppKit -framework CoreGraphics display_status.mm -o display-status
// Read display and test-app state only. Never request screen recording or change focus.
#import <AppKit/AppKit.h>
#import <CoreGraphics/CoreGraphics.h>
#include <cstdio>
#include <sys/sysctl.h>

int main(int argc, char **argv) {
    @autoreleasepool {
        CGDirectDisplayID d = CGMainDisplayID();
        NSDictionary *session = CFBridgingRelease(CGSessionCopyCurrentDictionary());
        int pressure = 0;
        size_t length = sizeof(pressure);
        sysctlbyname("kern.memorystatus_vm_pressure_level", &pressure, &length, nullptr, 0);
        NSString *front = NSWorkspace.sharedWorkspace.frontmostApplication.bundleIdentifier;
        bool system = [front isEqualToString:@"com.apple.loginwindow"] ||
                      [front isEqualToString:@"com.apple.ScreenSaver.Engine"] ||
                      [front isEqualToString:@"com.apple.ScreenSaver.Engine.legacyScreenSaver"];
        printf("main active %d asleep %d console %d locked %d login/saver %d memory pressure %d",
               int(CGDisplayIsActive(d)), int(CGDisplayIsAsleep(d)),
               int([session[@"kCGSSessionOnConsoleKey"] boolValue]),
               int([session[@"CGSSessionScreenIsLocked"] boolValue]), int(system), pressure);
        for (int i = 1; i < argc; ++i) {
            NSString *target = [NSString stringWithUTF8String:argv[i]];
            if (![target.lastPathComponent isEqualToString:@"MentalOmega"]) return 2;
            for (NSRunningApplication *app in NSWorkspace.sharedWorkspace.runningApplications) {
                if ([app.executableURL.path isEqualToString:target])
                    printf(" game%d active %d hidden %d", i, int(app.active), int(app.hidden));
            }
        }
        puts("");
    }
}
