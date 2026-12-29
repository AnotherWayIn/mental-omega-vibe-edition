// SPDX-License-Identifier: GPL-3.0-or-later
// Local-only status for comparing windowed battle tests.
// clang++ -fobjc-arc -framework Foundation thermal.mm -o thermal
#import <Foundation/Foundation.h>
#include <stdio.h>
int main() {
    @autoreleasepool {
        NSProcessInfo *device = [NSProcessInfo processInfo];
        const char *names[] = {"nominal", "fair", "serious", "critical"};
        NSInteger state = device.thermalState;
        printf("thermal %s, active CPUs %lu, low power %d\n",
            state >= 0 && state <= 3 ? names[state] : "unknown",
            (unsigned long)device.activeProcessorCount, (int)device.lowPowerModeEnabled);
    }
}
