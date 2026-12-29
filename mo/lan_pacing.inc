// SPDX-License-Identifier: GPL-3.0-or-later
#if defined(__APPLE__)
// LAN runs one shared simulation. Only the local wall clock and optional
// repaints are scheduled here. Never advance an order, skip a CRC, or
// change the network's DesiredFrameRate, MaxAhead or FrameSendRate.
extern "C" uint64_t ra2port_monotonic_ns(void);
extern "C" void ra2port_sleep_until_ns(uint64_t);
namespace {
struct MOLanClock {
    static constexpr uint64_t second = 1000000000ULL;
    static constexpr uint64_t refresh = (second+30)/60;
    bool active = false, negotiated = false;
    int last = -1, hz = 0;
    uint64_t started = 0, deadline = 0, repaint = 0, report = 0, queueStart = 0;
    uint64_t queueMax = 0, workMax = 0;
    unsigned ticks = 0, extra = 0, missed = 0;

    void begin() {
        static const bool relay = getenv("MO_CNCNET_PAIR") != NULL;
        if (Session.Type != GAME_IPX || Session.Play || relay ||
            Session.CommProtocol != COMM_PROTOCOL_MULTI_E_COMP) {
            if (active) *this = {};
            return;
        }
        if (!active || !Frame || Frame < last) *this = {};
        if (Frame == last || Frame > last+1) deadline = 0;
        active = true;
        last = Frame;
        // The lobby option is already common to all Macs. The legacy
        // initial rate of 30 is a placeholder until the first TIMING event.
        // Use the same mapping as Generate_Real_Timing_Event, then follow
        // the master's measured rate (including a slow peer) exactly.
        const int speed = Options.GameSpeed;
        const int requested = speed == 0 ? 60 : speed == 1 ? 45 :
                              speed >= 2 && speed <= 6 ? 60 / speed : 30;
        const int agreed = (int)Session.DesiredFrameRate;
        const int rate = negotiated && agreed >= 1 && agreed <= 60 ? agreed : requested;
        const uint64_t now = started = ra2port_monotonic_ns();
        const uint64_t period = (second + rate/2)/rate;
        // Account for time between Main_Loop calls. Keep small scheduling
        // errors from accumulating, but never replay a backlog after a stall.
        if (hz != rate || now > deadline + period/4 || now + period < deadline) {
            deadline = now;
        }
        if (hz != rate) {
            fprintf(stderr,"mo-lan: frame %d speed %d target %d ticks/s\n",Frame,speed,rate);
            hz = rate;
        }
        repaint = deadline + refresh;
        deadline += period;
        if (!report) report = now;
        if (now >= report + 10*second) {
            fprintf(stderr,"mo-lan: frame %d target %d actual %.2f ticks/s, max work %.2f ms, max queue %.2f ms, late %u, extra draws %u\n",
                Frame,hz,double(ticks)*second/(now-report),workMax/1e6,queueMax/1e6,missed,extra);
            ticks = extra = missed = 0;
            workMax = queueMax = 0;
            report = now;
        }
        ++ticks;
    }
    void beforeQueue() {
        if (!active) return;
        queueStart = ra2port_monotonic_ns();
        const uint64_t work = queueStart - started;
        if (work > workMax) workMax = work;
    }
    void afterQueue() {
        if (!active) return;
        const uint64_t now = ra2port_monotonic_ns();
        const uint64_t elapsed = now - queueStart;
        if (elapsed > queueMax) queueMax = elapsed;
        if (now > deadline) ++missed;
    }
    // Keep servicing packets between repaints. An optional repaint must
    // leave enough time to finish before the next regular simulation tick.
    bool drawDue(bool waitingForPeer) {
        const uint64_t now = ra2port_monotonic_ns();
        if (now < repaint || (!waitingForPeer && now + 10000000ULL >= deadline)) return false;
        repaint += (1 + (now-repaint)/refresh) * refresh;
        ++extra;
        return true;
    }
    void rest(bool waitingForPeer) {
        const uint64_t now = ra2port_monotonic_ns();
        uint64_t until = now + 1000000ULL;
        if (repaint > now && repaint < until) until = repaint;
        if (!waitingForPeer && deadline < until) until = deadline;
        // Flush the just-finished primary and let the OS sleep for at most
        // 1 ms. SDL's presentation cost is included in the absolute wait.
        ra2port_sleep_until_ns(until);
    }
};
MOLanClock moLanClock;
}

void MO_LanTimingReceived() { moLanClock.negotiated = true; }

bool MO_LanPeerRepaint() {
    if (!moLanClock.active) return true;
    if (GameInFocus && moLanClock.drawDue(true)) return true;
    moLanClock.rest(true);
    return false;
}
#endif
