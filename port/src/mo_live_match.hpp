// SPDX-License-Identifier: GPL-3.0-or-later
// Side channel for one private Tailscale match. All calls run on the game
// thread. The async socket worker only posts events to that thread.
#pragma once
#include "mo_tailnet.hpp"
#include <array>
#include <chrono>

namespace mo_tailnet {
class LiveMatch {
    using Clock=std::chrono::steady_clock;
    using Wire=std::array<uint32_t,4>;
    enum : uint32_t { Attack=1, Defend=2, Help=3, Probe=4, Reply=5 };
    struct Sample { int frame=-1; uint32_t crc=0; };
    struct Marker { int x=0,y=0,kind=0; };
    std::array<Sample,256> history{};
    int fd=-1, frame=-1, verified=-1;
    uint32_t serial=0, challenge=0, lastMarker=0;
    bool mismatch=false;
    Marker pending{};
    Wire copies{};
    int repeats=0;
    Clock::time_point nextCopy{}, nextProbe{}, nextBind{}, validUntil{};
    const Pair &pair;
    bool log() const { return getenv("RA2_NATIVE_NET_LOG")!=nullptr; }
    uint32_t sequence() {
        if (++serial==0) ++serial;
        return serial;
    }
    bool send(const Wire &msg) const {
        Wire bytes;
        for (size_t i=0;i<bytes.size();++i) bytes[i]=htonl(msg[i]);
        return pair.send_game(fd,(const char*)bytes.data(),sizeof bytes,0,true)==sizeof bytes;
    }
    void notice(const char *data,size_t len) {
        if (frame<0 || len!=sizeof(Wire)) return;
        Wire fields;
        memcpy(fields.data(),data,sizeof fields);
        for (auto &v:fields) v=ntohl(v);
        const auto kind=fields[0],id=fields[1],a=fields[2],b=fields[3];
        if (!id) return;
        if (kind>=Attack && kind<=Help) {
            if (a>511 || b>511 || (lastMarker && (int32_t)(id-lastMarker)<=0)) return;
            lastMarker=id;
            pending={(int)a,(int)b,(int)kind};
        } else if (kind==Probe && a<=INT32_MAX && !b) {
            // One client may be several ticks ahead when the path disappears.
            // Answer from the newest tick that both clients have reached.
            int common=a<(uint32_t)frame ? (int)a : frame;
            auto sample=history[common%history.size()];
            if (sample.frame==common) send({Reply,id,(uint32_t)common,sample.crc});
        } else if (kind==Reply && challenge==id && a<=(uint32_t)frame) {
            const auto sample=history[a%history.size()];
            if (sample.frame!=(int)a) return;
            if (sample.crc!=b) {
                mismatch=true;
                if (log()) fprintf(stderr,"mo-recovery mismatch at frame %u\n",a);
                return;
            }
            if (verified<0 && log()) fprintf(stderr,"mo-recovery verified frame %u crc %08x\n",a,b);
            verified=sample.frame;
            validUntil=Clock::now()+std::chrono::seconds(2);
        }
    }
public:
    explicit LiveMatch(const Pair &p):pair(p) {}
    void attach(int socket) {
        fd=socket;
        frame=-1;
        repeats=0;
        pending={};
        finish();
    }
    void detach(int socket) { if (socket==fd) attach(-1); }
    bool available() const { return pair.valid && fd>=0; }
    void remember(int tick,uint32_t crc) {
        if (!available() || tick<0) return;
        if (tick==0 || tick<frame) {
            history.fill(Sample{});
            pending={};
            repeats=0;
            finish();
        }
        frame=tick;
        history[tick%history.size()]={tick,crc};
        if (repeats && Clock::now()>=nextCopy) {
            send(copies);
            --repeats;
            nextCopy=Clock::now()+std::chrono::milliseconds(100);
        }
    }
    bool mark(int x,int y,int kind) {
        if (!available() || frame<0 || x<0 || x>511 || y<0 || y>511 || kind<1 || kind>3) return false;
        Wire message={(uint32_t)kind,sequence(),(uint32_t)x,(uint32_t)y};
        if (!send(message)) return false;
        // A blip of packet loss should not swallow a ping. Newer marks supersede it.
        copies=message;
        repeats=2;
        nextCopy=Clock::now()+std::chrono::milliseconds(100);
        return true;
    }
    bool pop(int *x,int *y,int *kind) {
        if (!pending.kind || !x || !y || !kind) return false;
        *x=pending.x; *y=pending.y; *kind=pending.kind;
        pending={};
        return true;
    }
    ssize_t receive(int socket,char *data,int len,int flags,sockaddr_in *from) {
        bool control=false;
        ssize_t size=pair.receive(socket,data,len,flags,from,&control);
        if (size<0 || !control) return size;
        if (fd==socket && !(flags&MSG_PEEK)) notice(data,(size_t)size);
        // The WSA event pump will continue draining the UDP socket. Neither
        // a marker nor a reconnect probe is ever placed on the game queue.
        errno=EWOULDBLOCK;
        return -1;
    }
    // Only called while the native lockstep queue is blocked. Keep its live
    // command journal and its duplicate filter intact throughout recovery.
    int poll() {
        if (!available() || frame<0 || mismatch) return -1;
        auto now=Clock::now();
        if (verified>=0 && now<validUntil) return 1;
        if (!challenge || verified>=0) {
            challenge=sequence();
            verified=-1;
            nextProbe=nextBind=now;
        }
        if (now>=nextProbe) {
#ifdef IP_BOUND_IF
            // A recreated utun can have a new index. Keep the same local
            // address, peer, descriptor and session. Never switch to the LAN.
            if (!pair.test && now>=nextBind) {
                in_addr local=pair.local.sin_addr;
                unsigned index=interface_index(local);
                if (index) setsockopt(fd,IPPROTO_IP,IP_BOUND_IF,&index,sizeof index);
                nextBind=now+std::chrono::seconds(1);
            }
#endif
            send({Probe,challenge,(uint32_t)frame,0});
            nextProbe=now+std::chrono::milliseconds(350);
        }
        return 0;
    }
    void finish() {
        verified=-1;
        mismatch=false;
        challenge=0;
    }
};
}
