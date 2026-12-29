// SPDX-License-Identifier: GPL-3.0-or-later
// Exercise the native socket and control protocol without a Tailscale peer.
#include "../port/src/mo_live_match.hpp"
#include <cassert>
#include <thread>
using namespace mo_tailnet;
int main(){
    int a=socket(AF_INET,SOCK_DGRAM,0),b=socket(AF_INET,SOCK_DGRAM,0);
    assert(a>=0 && b>=0);
    uint16_t ports[2]{};
    int i=0;
    for(int fd:{a,b}){
        auto ip=address({htonl(INADDR_LOOPBACK)},0);
        assert(bind_local(fd,ip,true)==0);
        socklen_t size=sizeof ip;
        assert(!getsockname(fd,(sockaddr*)&ip,&size));
        ports[i++]=ntohs(ip.sin_port);
        timeval wait{1,0};
        assert(!setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&wait,sizeof wait));
    }
    char left[96],right[96];
    snprintf(left,sizeof left,"127.0.0.1:127.0.0.1:%d:%d",ports[0],ports[1]);
    snprintf(right,sizeof right,"127.0.0.1:127.0.0.1:%d:%d",ports[1],ports[0]);
    Pair alpha(left,nullptr,true),bravo(right,nullptr,true);
    LiveMatch local(alpha),remote(bravo);
    local.attach(a); remote.attach(b);
    assert(!local.mark(0,0,1));
    for(int f=0;f<520;++f) {
        local.remember(f,7*f);
        if(f<512) remote.remember(f,7*f);
    }
    char body[1400]; sockaddr_in source{};
    auto consume=[&](LiveMatch &m,int fd){
        assert(m.receive(fd,body,sizeof body,0,&source)<0 && errno==EWOULDBLOCK);
    };
    int x,y,k;
    assert(!local.mark(-1,20,1) && !local.mark(512,20,2) && !local.mark(20,20,4));
    for(int kind=1;kind<=3;++kind) {
        assert(local.mark(300,137,kind));
        consume(remote,b);
        assert(remote.pop(&x,&y,&k) && x==300 && y==137 && k==kind);
    }
    std::this_thread::sleep_for(std::chrono::milliseconds(115));
    local.remember(520,3640);
    consume(remote,b);
    assert(!remote.pop(&x,&y,&k));
    Pair wrong(left,"1234567890abcdef1234567890abcdef",true);
    LiveMatch stale(wrong);
    stale.attach(a);stale.remember(0,0);assert(stale.mark(4,7,1));
    consume(remote,b);
    assert(!remote.pop(&x,&y,&k));
    assert(alpha.send_game(a,"DATA",4,0)==4);
    assert(remote.receive(b,body,sizeof body,0,&source)==4 && !memcmp(body,"DATA",4));
    puts("PASS three marker types, invalid inputs, duplicate suppression, wrong invitation rejected, ordinary traffic unchanged");
    assert(!local.poll() && !remote.poll());
    consume(remote,b);consume(local,a);consume(local,a);consume(remote,b);
    assert(local.poll()==1 && remote.poll()==1);
    local.finish();remote.finish();
    puts("PASS unequal live frames matched at frame 511 after rolling over the checksum window twice");
    assert(!local.poll());
    consume(remote,b);
    local.finish();
    assert(!local.poll());
    consume(local,a);
    assert(!local.poll());
    consume(remote,b);consume(local,a);
    assert(local.poll()==1);
    local.finish();
    remote.remember(512,1);
    assert(!local.poll());
    consume(remote,b);consume(local,a);
    assert(local.poll()==-1);
    local.detach(a);remote.detach(b);close(a);close(b);
    assert(!local.available() && !remote.available() && !local.mark(2,2,1));
    puts("PASS stale challenge ignored, matching second response accepted, conflicting checksum blocks resume, closed sockets inactive");
}
