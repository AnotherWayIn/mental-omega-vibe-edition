// SPDX-License-Identifier: GPL-3.0-or-later
// Built in a private temporary directory by window_helper.py. Only a sibling
// launched by this test can be shown. Hide and Unhide require a new session.
#import <AppKit/AppKit.h>
#include <libproc.h>
#include <unistd.h>
#include <climits>
#include <cstdio>
#include <cstdlib>
#include <cstring>

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc != 4) return 2;
        const bool show = !strcmp(argv[1],"show");
        if (!show && strcmp(argv[1],"hide") && strcmp(argv[1],"unhide")) return 2;
        char *end = nullptr;
        const long requested = strtol(argv[2], &end, 10);
        if (*end || requested <= 1 || requested > INT_MAX || getppid() <= 1) return 2;
        const pid_t pid = static_cast<pid_t>(requested);
        proc_bsdinfo info{};
        char path[PROC_PIDPATHINFO_MAXSIZE]{};
        NSString *target = [NSString stringWithUTF8String:argv[3]];
        if (!target.isAbsolutePath || ![target.lastPathComponent isEqualToString:@"MentalOmega"] ||
            proc_pidinfo(pid, PROC_PIDTBSDINFO, 0, &info, sizeof(info)) != sizeof(info) ||
            info.pbi_uid != geteuid() || info.pbi_ppid != unsigned(getppid()) ||
            (info.pbi_pgid != unsigned(pid) && (!show || info.pbi_pgid != unsigned(getpgrp()))) ||
            proc_pidpath(pid, path, sizeof(path)) <= 0 ||
            strcmp(path,argv[3])) {
            fprintf(stderr,"Refusing visibility change outside the paired test process\n");
            return 3;
        }
        // Let the helper receive AppKit workspace notifications without
        // becoming a foreground app or taking focus from either player.
        const auto launch = NSProcessInfo.processInfo.systemUptime;
        if (!show) {
            [NSApplication sharedApplication];
            [NSApp setActivationPolicy:NSApplicationActivationPolicyProhibited];
            [NSApp finishLaunching];
        }
        NSRunningApplication *game = [NSRunningApplication runningApplicationWithProcessIdentifier:pid];
        if (!game || game.terminated || game.processIdentifier != pid ||
            ![game.executableURL.URLByResolvingSymlinksInPath.path isEqualToString:target]) {
            fprintf(stderr,"AppKit did not identify the requested test executable\n");
            return 4;
        }
        if (show) {
            // The windowed benchmarks request activation once at the menu.
            const bool accepted = game.active || [game activateWithOptions:0];
            printf("Test application activation %s\n",accepted ? "accepted" : "unavailable");
            // A declined request still counts as the single activation attempt.
            return 0;
        }
        const bool hide = !strcmp(argv[1],"hide");
        fprintf(stderr,"Visibility preflight %s active %d hidden %d activation policy %ld\n",
                argv[1],game.active,game.hidden,(long)game.activationPolicy);
        if (game.hidden == hide) {
            fprintf(stderr,"Test app was already in the requested state\n");
            return 5;
        }
        // Activating the hidden app, as when returning via the Dock, also
        // brings the window forward. Unhide alone can leave it occluded.
        const auto start = NSProcessInfo.processInfo.systemUptime;
        BOOL sent = hide ? [game hide] : [game activateWithOptions:0];
        if (!sent) fprintf(stderr,"Checking AppKit state after asynchronous %s request\n",argv[1]);
        // AppKit refreshes the running application's cached state on a run loop turn.
        NSDate *until = [NSDate dateWithTimeIntervalSinceNow:2.0];
        do {
            [NSRunLoop.currentRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:.01]];
            if (game.terminated) return 6;
            if (game.hidden == hide && (hide || game.active)) {
                fprintf(stderr,"Helper setup %.3f s, AppKit transition %.3f s\n",
                        start-launch,NSProcessInfo.processInfo.systemUptime-start);
                printf("Confirmed %s for Alpha PID %d\n",argv[1],pid);
                return 0;
            }
        } while (until.timeIntervalSinceNow > 0);
        fprintf(stderr,"Test visibility change did not complete\n");
        return 7;
    }
}
