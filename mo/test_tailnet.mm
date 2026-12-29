// SPDX-License-Identifier: GPL-3.0-or-later
// Combined tests for link handling, native dialogs and the production socket.
// A dedicated pasteboard is used so this never changes the user's clipboard.
#define main legacy_panel_main
#include "test_dialog.mm"
#undef main
#include <cassert>
#include <thread>
#include <chrono>
#include <atomic>
using namespace mo_tailnet;
static in_addr ip(const char *s){ in_addr a{};assert(inet_pton(AF_INET,s,&a)==1);return a; }
int main(int argc,char **argv) {
    @autoreleasepool {
        using namespace mo_link;
        if (argc==2 && !strcmp(argv[1],"live")) {
            in_addr a{};
            assert(interface_index(a) && allowed(a));
            Channel active;
            assert(active.open(a,port,false));
            sockaddr_in local{};socklen_t len=sizeof local;
            assert(!getsockname(active.fd,(sockaddr*)&local,&len) && same(local,active.local));
            puts("PASS active tunnel IPv4 detected, UDP 26308 bound on this Mac only, no peer contacted");
            return 0;
        }
        auto key=new_key(); NSString *got=nil; in_addr other{};
        NSString *url=make(ip("100.64.0.26"),key);
        assert(parse(url,other,&got) && [got isEqual:key]);
        NSString *name=nil;
        assert(parse(url,other,&got,&name) && [name isEqual:@"MacHost"]);
        NSString *otherScheme=[url hasPrefix:@"mo-native-public:"] ? @"mo-native:" : @"mo-native-public:";
        NSString *peerURL=[url stringByReplacingOccurrencesOfString:@MO_LAUNCH_SCHEME @":" withString:otherScheme];
        assert(![peerURL isEqual:url] && parse(peerURL,other,&got,&name) && [got isEqual:key]);
        assert(!parse([peerURL stringByAppendingString:@"?extra"],other,&got));
        assert(!parse([peerURL stringByReplacingOccurrencesOfString:otherScheme withString:@"unknown:"],other,&got));
        puts("PASS both Vibe packages accept each other's pasted link and reject unknown schemes");
        NSString *named=make(ip("100.64.0.26"),key,@"Guest C");
        assert([named hasSuffix:@"/Guest%20C"] && parse(named,other,&got,&name) && [name isEqual:@"Guest C"]);
        for (NSString *bad in @[@"/",@"/bad%20",@"/%20bad",@"/hi%2Fhey",@"/X%00",@"/Guest?x",@"/A%0dB",@"/A/B",@"/012345678901234567890"])
            assert(!parse([url stringByAppendingString:bad],other,&got));
        assert(!parse([url stringByAppendingString:@"?extra"],other,&got));
        assert(!parse([url stringByReplacingOccurrencesOfString:@MO_EDITION_VERSION withString:@"0.4.0"],other,&got));
        assert(!parse([url stringByReplacingOccurrencesOfString:@MO_EDITION_VERSION withString:@"0.5.0"],other,&got));
        assert(!parse(make(ip("192.168.0.1"),key),other,&got));
        assert(!parse(make(ip("100.100.100.100"),key),other,&got));
        assert(!parse(make(ip("100.64.0.27"),@"tiny"),other,&got));
        assert(!parse(make(ip("100.64.0.27"),[key stringByReplacingCharactersInRange:NSMakeRange(3,1) withString:@"$"]),other,&got));
        assert(!Pair("127.0.0.1:127.0.0.1:8054:8055",key.UTF8String,false).valid);
        assert(!Pair("100.64.0.28:100.64.0.28:26308:26308",key.UTF8String,false).valid);
        assert(!Pair("100.64.0.28:100.64.0.29:26308:26308",nullptr,false).valid);
        assert(Pair("100.64.0.28:100.64.0.29:26308:26308",key.UTF8String,false).valid);
        puts("PASS link round trip, version, address, port and nonce validation");
        if (argc==2 && !strcmp(argv[1],"udp")) {
            Channel h,j;
            auto loop=ip("127.0.0.1");
            assert(h.open(loop,8054,true) && j.open(loop,8055,true));
            auto receive=[&](Channel &channel) {
                fd_set signals;
                FD_ZERO(&signals);
                FD_SET(channel.fd,&signals);
                timeval wait{2,0};
                assert(select(channel.fd+1,&signals,nullptr,nullptr,&wait)==1);
                return channel.read(key.UTF8String);
            };
            j.peer=h.local;
            char packet[messageLength]={'M','O','5','J'};
            memcpy(packet+4,key.UTF8String,keyLength);
            memset(packet+header,'0',versionLength);
            assert(sendto(j.fd,packet,messageLength,0,(sockaddr*)&h.local,sizeof h.local)==messageLength);
            assert(!receive(h) && !h.peer.sin_port);
            assert(j.send('J',key.UTF8String) && receive(h)=='J');
            assert(h.send('A',key.UTF8String) && receive(j)=='A');
            puts("PASS mismatched on-wire version rejected before binding a peer");
            Pair a("127.0.0.1:127.0.0.1:8056:8057",key.UTF8String,true),
                 b("127.0.0.1:127.0.0.1:8057:8056",key.UTF8String,true),
                 bad("127.0.0.1:127.0.0.1:8057:8056",new_key().UTF8String,true);
            int s=socket(AF_INET,SOCK_DGRAM,0),t=socket(AF_INET,SOCK_DGRAM,0),x=socket(AF_INET,SOCK_DGRAM,0);
            assert(!a.bind_game(s,true) && !b.bind_game(t,true) && !b.bind_game(x,false));
            char data[1401]{},out[1401]{}; sockaddr_in from{};
            timeval timeout{1,0};setsockopt(s,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof timeout);
            assert(bad.send_game(t,data,80,0)==80 && a.receive(s,out,1400,0,&from)<0);
            assert(b.send_game(x,data,80,0)==80 && a.receive(s,out,1400,0,&from)<0);
            assert(b.send_game(t,data,1401,0)<0);
            for(int i=1;i<=1400;i++) {
                data[i-1]=i%251;
                assert(b.send_game(t,data,i,0)==i && a.receive(s,out,1400,0,&from)==i);
                assert(!memcmp(data,out,i) && same(from,b.local));
            }
            close(s);close(t);close(x);
            puts("PASS loopback payloads 1–1400, wrong session, wrong source and oversized packet rejected");
            return 0;
        }
#ifdef MO_LOCAL_PANEL_TEST
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
        [NSApp finishLaunching];
        auto loop=ip("127.0.0.1");
        __block Channel guest;
        assert(guest.open(loop,8055,true));guest.peer=address(loop,8054);
        __block bool joined=false;
        NSTimer *timer=[NSTimer timerWithTimeInterval:0.07 repeats:YES block:^(NSTimer *t) {
            if (joined) return;
            NSString *invite=[TestPasteboard.generalPasteboard stringForType:NSPasteboardTypeString];
            in_addr a{}; NSString *secret=nil;
            if (parse(invite,a,&secret)) {
                guest.send('J',secret.UTF8String);
                if (guest.read(secret.UTF8String)=='A') {
                    guest.send('C',secret.UTF8String);
                    joined=true;
                }
            }
        }];
        [[NSRunLoop mainRunLoop] addTimer:timer forMode:NSModalPanelRunLoopMode];
        assert(drive(@[@"Tailscale…",@"Host Game",@"Copy Link and Wait",@"Open Game"]));
        [timer invalidate];
        assert(joined && !strcmp(getenv("MO_TAILSCALE_PAIR"),"127.0.0.1:127.0.0.1:8054:8055"));
        assert(!getenv("MO_CNCNET_PAIR") && !strcmp(getenv("MO_NATIVE_ROLE"),"host"));
        NSString *original=@(getenv("MO_TAILSCALE_KEY"));
        unsetenv("MO_TAILSCALE_PAIR"); unsetenv("MO_TAILSCALE_KEY");
        close(guest.fd);guest.fd=-1;
        __block Channel host;
        assert(host.open(loop,8054,true));
        NSTimer *accept=[NSTimer timerWithTimeInterval:0.055 repeats:YES block:^(NSTimer *t) {
            if (host.read(original.UTF8String)=='J') host.send('A',original.UTF8String);
        }];
        [[NSRunLoop mainRunLoop] addTimer:accept forMode:NSModalPanelRunLoopMode];
        assert([[TestPasteboard.generalPasteboard stringForType:NSPasteboardTypeURL] isEqual:[TestPasteboard.generalPasteboard stringForType:NSPasteboardTypeString]]);
        // A Mac with only the public copy cannot open the personal URL
        // scheme directly. Exercise the guest's paste field in both builds.
        if (argc==2 && !strcmp(argv[1],"peer-link")) {
            NSPasteboard *board=TestPasteboard.generalPasteboard;
            NSString *mine=[board stringForType:NSPasteboardTypeString];
            assert([mine hasPrefix:prefix]);
            NSString *fromPeer=[otherScheme stringByAppendingString:
                [mine substringFromIndex:[@MO_LAUNCH_SCHEME @":" length]]];
            assert(![mine isEqual:fromPeer] && [fromPeer hasPrefix:otherScheme]);
            [board clearContents];
            assert([board setString:fromPeer forType:NSPasteboardTypeString]);
            assert(![board stringForType:NSPasteboardTypeURL]);
        }
        assert(drive(@[@"Tailscale…",@"Join via Link",@"Review Invite",@"Join Game",@"Open Game"]));
        [accept invalidate];
        assert(host.read(original.UTF8String)=='C');
        assert(!strcmp(getenv("MO_TAILSCALE_PAIR"),"127.0.0.1:127.0.0.1:8055:8054"));
        assert(!strcmp(getenv("MO_NATIVE_ROLE"),"guest") && [original isEqual:@(getenv("MO_TAILSCALE_KEY"))]);
        [TestPasteboard.generalPasteboard releaseGlobally];
        puts("PASS native host and guest dialogs, isolated clipboard link, UDP handshake and reciprocal launch environments");
        if (argc==2 && !strcmp(argv[1],"peer-link"))
            puts("PASS other edition's plain text invitation through Join via Link and Review Invite");
#endif
        return 0;
    }
}
