// SPDX-License-Identifier: GPL-3.0-or-later
// Compare possible one-millisecond waits for the Mac LAN clock.
// clang++ -std=c++17 -O2 -fobjc-arc -framework Foundation timer_probe.mm -o timer-probe
// Run with an optional number of blocks (default 2). Reads no game or user data.
#import <Foundation/Foundation.h>
#include <sys/event.h>
#include <sys/time.h>
#include <mach/mach_time.h>
#include <dispatch/dispatch.h>
#include <unistd.h>
#include <time.h>
#include <algorithm>
#include <array>
#include <cstdio>
#include <cstdlib>
#include <cerrno>

namespace {
constexpr int samples = 72, choices = 4;
constexpr uint64_t ns = 1000000;
const char *names[] = {"nanosleep", "mach_wait_until", "dispatch", "kevent"};
struct Batch {
    std::array<double, samples> ms{};
    void write(int block, int index, double start, double end) {
        std::sort(ms.begin(), ms.end());
        const auto misses=std::count_if(ms.begin(),ms.end(),[](double x){ return x>5.; });
        printf("%d\t%.3f\t%.3f\t%s\t%.3f\t%.3f\t%.3f\t%.3f\t%td\n",block,start,end,
               names[index],ms.front(),(ms[samples/2-1]+ms[samples/2])*.5,
               ms[(samples*95+99)/100-1],ms.back(),misses);
    }
};

void run(int count) {
    const int fd=kqueue();
    if (fd<0) { perror("kqueue"); exit(1); }
    const auto semaphore=dispatch_semaphore_create(0);
    mach_timebase_info_data_t scale{};
    if (mach_timebase_info(&scale)!=KERN_SUCCESS || !scale.numer || !scale.denom) abort();
    const auto interval=(ns*scale.denom+scale.numer-1)/scale.numer;
    const auto origin=mach_absolute_time();
    const auto elapsed=[&](){return double(mach_absolute_time()-origin)*scale.numer/scale.denom/1e9;};
    printf("Block\tStart_s\tEnd_s\tWait\tMin_ms\tMedian_ms\tP95_ms\tMax_ms\tOver_5ms_of_72\n");
    for (int block=0;block<count;++block) {
        Batch batch[choices]{};
        const double start=elapsed();
        // Rotate the order to avoid always giving the same method the
        // beginning of each group of system wake-ups.
        for (int i=0;i<samples;++i) for (int j=0;j<choices;++j) {
            const int method=(i+j+block)%choices;
            const auto before=mach_absolute_time();
            const auto until=before+interval;
            if (method==0) {
                timespec delay{0,long(ns)};
                while (nanosleep(&delay,&delay)<0) if (errno!=EINTR) abort();
            } else if (method==1) {
                if (mach_wait_until(until)!=KERN_SUCCESS) abort();
            } else if (method==2) {
                if (!dispatch_semaphore_wait(semaphore,dispatch_time(DISPATCH_TIME_NOW,ns))) abort();
            } else {
                struct kevent request{}, result{};
                EV_SET(&request,1,EVFILT_TIMER,EV_ADD|EV_ONESHOT,
                       NOTE_MACHTIME|NOTE_ABSOLUTE|NOTE_CRITICAL,until,nullptr);
                int ret;
                do { ret=kevent(fd,&request,1,&result,1,nullptr); } while (ret<0 && errno==EINTR);
                if (ret!=1 || result.filter!=EVFILT_TIMER || (result.flags & EV_ERROR)) {
                    fprintf(stderr,"timer error %d, data %lld\n",errno,(long long)result.data);
                    exit(2);
                }
            }
            batch[method].ms[i]=double(mach_absolute_time()-before)*scale.numer/scale.denom/1e6;
        }
        const double end=elapsed();
        for (int method=0;method<choices;++method) batch[method].write(block,method,start,end);
        fflush(stdout);
    }
    close(fd);
}
}

int main(int argc, char **argv) {
    const int blocks=argc==1 ? 2 : atoi(argv[1]);
    if (argc>2 || blocks<1 || blocks>200) return 2;
    @autoreleasepool {
        auto info=NSProcessInfo.processInfo;
        id activity=[info beginActivityWithOptions:NSActivityUserInitiatedAllowingIdleSystemSleep
                               reason:@"Check multiplayer timer delays"];
        run(blocks);
        [info endActivity:activity];
    }
    return 0;
}
