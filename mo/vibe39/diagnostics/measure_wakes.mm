// SPDX-License-Identifier: GPL-3.0-or-later
// Compare the one millisecond sleep in the LAN loop with the system timer.
// clang++ -std=c++17 -fobjc-arc -framework Foundation measure_wakes.mm -o measure-wakes
#import <Foundation/Foundation.h>
#include <mach/mach_time.h>
#include <pthread/qos.h>
#include <time.h>
#include <algorithm>
#include <array>
#include <cstdio>

namespace {
struct Sample {
    std::array<double, 48> ms;
    void report(const char *method) {
        std::sort(ms.begin(), ms.end());
        auto n = std::count_if(ms.begin(), ms.end(), [](double t){return t > 5;});
        printf("%s n %zu, over 5ms %td, min %.3f median %.3f max %.3f ms\n", method,
               ms.size(), n, ms.front(), (ms[23] + ms[24]) / 2, ms.back());
    }
};

void compare(const char *label) {
    mach_timebase_info_data_t info{};
    mach_timebase_info(&info);
    const uint64_t period = 1000000ULL * info.denom / info.numer;
    Sample naps{}, waits{};
    printf("%s, QoS %u, 1 ms requested\n", label, unsigned(qos_class_self()));
    for (size_t i = 0; i < naps.ms.size(); ++i) {
        // Alternate order so that neither kind always gets the first sample.
        for (int k = 0; k < 2; ++k) {
            const bool nap = bool((i + k) % 2);
            const timespec duration{0, 1000000};
            const uint64_t begin = mach_absolute_time();
            if (nap) {
                if (nanosleep(&duration, nullptr) != 0) abort();
            } else if (mach_wait_until(begin + period) != KERN_SUCCESS) abort();
            (nap ? naps : waits).ms[i] = double(mach_absolute_time() - begin) / period;
        }
    }
    naps.report("nanosleep");
    waits.report("mach_wait_until");
    fflush(stdout);
}
}

int main() {
    @autoreleasepool {
        NSProcessInfo *proc = NSProcessInfo.processInfo;
        compare("Baseline");
        for (bool latency : {false, true}) {
            NSActivityOptions flags = NSActivityUserInitiatedAllowingIdleSystemSleep;
            if (latency) flags |= NSActivityLatencyCritical;
            id activity = [proc beginActivityWithOptions:flags reason:@"Measure multiplayer timer latency"];
            compare(latency ? "Match activity with latency hint" : "Match activity as shipped");
            [proc endActivity:activity];
        }
        compare("After test");
    }
}
