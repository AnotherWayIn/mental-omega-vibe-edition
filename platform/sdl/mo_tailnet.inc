// SPDX-License-Identifier: GPL-3.0-or-later
#include "../../port/src/mo_tailnet.hpp"
#include <chrono>

namespace mo_link { constexpr NSUInteger maxURLLength=144; }
#include "mo_invitations.inc"

namespace mo_link {
using namespace mo_tailnet;
static NSString *const prefix=@MO_LAUNCH_SCHEME @"://join/" @MO_EDITION_VERSION @"/";
static NSString *text_ip(in_addr ip) {
    char buf[INET_ADDRSTRLEN];
    return inet_ntop(AF_INET,&ip,buf,sizeof buf) ? @(buf) : nil;
}
// Keep host labels short, printable and canonical. In particular the label
// cannot introduce a path separator, fragment, query, newline or escaped URL.
static bool valid_name(NSString *name) {
    if (!name.length || name.length>20 || [name hasPrefix:@" "] || [name hasSuffix:@" "]) return false;
    static NSCharacterSet *invalid=[[NSCharacterSet characterSetWithCharactersInString:
        @"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 -_"] invertedSet];
    return [name rangeOfCharacterFromSet:invalid].location==NSNotFound;
}
static NSString *make(in_addr ip,NSString *key,NSString *host=nil) {
    NSString *base=[NSString stringWithFormat:@"%@%@/%@",prefix,text_ip(ip),key];
    if (!host) return base;
    if (!valid_name(host)) return nil;
    return [base stringByAppendingFormat:@"/%@",[host stringByReplacingOccurrencesOfString:@" " withString:@"%20"]];
}
static bool parse(NSString *url,in_addr &remote,NSString **secret,NSString **host=nullptr) {
    if (url.length>maxURLLength) return false;
    url=[url stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
    // Both Mac packages use the same game protocol. Only claim our own
    // scheme in Launch Services, but accept a pasted link in either direction.
#ifdef MO_PUBLIC_BUILD
    NSString *other=@"mo-native://join/" @MO_EDITION_VERSION @"/";
#else
    NSString *other=@"mo-native-public://join/" @MO_EDITION_VERSION @"/";
#endif
    if ([url hasPrefix:other])
        url=[prefix stringByAppendingString:[url substringFromIndex:other.length]];
    if (![url hasPrefix:prefix]) return false;
    NSArray *parts=[[url substringFromIndex:prefix.length] componentsSeparatedByString:@"/"];
    if (parts.count!=2 && parts.count!=3) return false;
    NSString *ip=parts[0],*key=parts[1];
    NSString *name=parts.count==3 ? [parts[2] stringByReplacingOccurrencesOfString:@"%20" withString:@" "] : nil;
    if (key.length!=keyLength || !key_valid(key.UTF8String) ||
        inet_pton(AF_INET,ip.UTF8String,&remote)!=1 || !allowed(remote) ||
        ![url isEqualToString:make(remote,key,name)]) return false;
    *secret=key;
    if (host) *host=name ?: @"MacHost";
    return true;
}
static NSString *new_key() {
    return [NSUUID.UUID.UUIDString.lowercaseString stringByReplacingOccurrencesOfString:@"-" withString:@""];
}

// Check the installed version on the wire as well as in the URL. Editing
// the version in the copied link cannot pair two different simulations.
constexpr size_t versionLength=sizeof(MO_EDITION_VERSION)-1;
constexpr size_t messageLength=header+versionLength;
struct Channel {
    int fd=-1;
    sockaddr_in local{},peer{};
    bool test=false;
    ~Channel() { if (fd>=0) close(fd); }
    bool open(in_addr ip,uint16_t localPort,bool loopback) {
        test=loopback;
        local=address(ip,localPort);
        fd=socket(AF_INET,SOCK_DGRAM,0);
        return fd>=0 && !bind_local(fd,local,test) && !fcntl(fd,F_SETFL,O_NONBLOCK);
    }
    bool send(char kind,const char *key) {
        char msg[messageLength]={'M','O','5',kind};
        memcpy(msg+4,key,keyLength);
        memcpy(msg+header,MO_EDITION_VERSION,versionLength);
        return sendto(fd,msg,sizeof msg,0,(sockaddr*)&peer,sizeof peer)==sizeof msg;
    }
    char read(const char *key) {
        char msg[messageLength+1]; sockaddr_in source{};
        socklen_t n=sizeof source;
        if (recvfrom(fd,msg,sizeof msg,0,(sockaddr*)&source,&n)!=messageLength ||
            memcmp(msg+header,MO_EDITION_VERSION,versionLength) ||
            memcmp(msg,"MO5",3) || memcmp(msg+4,key,keyLength)) return 0;
        if (!peer.sin_port) {
            if (msg[3]!='J') return 0;
            if (test) {
                if (source.sin_addr.s_addr!=htonl(INADDR_LOOPBACK) || source.sin_port==local.sin_port) return 0;
            } else if (!allowed(source.sin_addr) || source.sin_addr.s_addr==local.sin_addr.s_addr ||
                       source.sin_port!=htons(port)) return 0;
            peer=source;
        }
        return same(source,peer) ? msg[3] : 0;
    }
};
static NSAlert *connection_timeout(bool host) {
    NSString *next=host ?
        @"The link expired after five minutes. Choose Tailscale → Host Game to send a new private link." :
        @"The host didn’t respond within 30 seconds. If their “Link copied” window is still open, try the same link again. Otherwise, ask them for a new link.";
    return mo_alert(host ? @"Invitation expired" : @"No response from the host",
        [next stringByAppendingString:@"\n\nBoth Macs need Vibe Edition build " @MO_EDITION_BUILD @" and a Tailscale connection to each other on UDP 26308."]);
}
static bool pair(Channel &ch,bool host,NSString *secret) {
    NSAlert *waiting=mo_alert(host ? @"Link copied" : @"Connecting to the host",
        host ? @"Keep this window open. The link expires in five minutes. Send it privately to one player. They can open it on their Mac or paste it unchanged into Tailscale → Join via Link." :
               @"Checking the connection and the host’s game version for up to 30 seconds. The host should keep their “Link copied” window open.");
    [waiting addButtonWithTitle:@"Cancel"];
    NSModalSession session=[NSApp beginModalSessionForWindow:waiting.window];
    using Clock=std::chrono::steady_clock;
    auto end=Clock::now()+std::chrono::seconds(host?300:30),next=Clock::now();
    bool connected=false,timeout=false;
    const char *key=secret.UTF8String;
    while ([NSApp runModalSession:session]==NSModalResponseContinue) {
        auto now=Clock::now();
        if (now>=end) { timeout=true; break; }
        if ((!host || ch.peer.sin_port) && now>=next) {
            ch.send(host?'A':'J',key);
            next=now+std::chrono::milliseconds(240);
        }
        char kind=ch.read(key);
        if (host && kind=='C') { connected=true; break; }
        if (!host && kind=='A') {
            // Repeat confirmation so a single dropped UDP packet cannot strand
            // the host. Late confirmations are discarded by the game receiver.
            for (int i=0;i<8;++i) {
                if (ch.send('C',key)) connected=true;
                [NSRunLoop.currentRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.085]];
            }
            break;
        }
        [NSRunLoop.currentRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.04]];
    }
    [NSApp endModalSession:session]; [waiting.window orderOut:nil];
    if (timeout) [connection_timeout(host) runModal];
    return connected;
}
static NSString *copy_offer(in_addr advertised,NSString *secret) {
    NSAlert *offer=mo_alert(@"Invite another Mac",
        @"Choose the name shown in your invitation. The link includes your Tailscale address. Share it privately with one player.");
    NSTextField *name=[[NSTextField alloc] initWithFrame:NSMakeRect(0,0,320,26)];
    name.placeholderString=@"Host name";
    name.stringValue=@"MacHost";
    name.accessibilityLabel=@"Host name in invitation";
    mo_brand(offer,name);
    offer.window.initialFirstResponder=name;
    [offer addButtonWithTitle:@"Copy Link and Wait"];
    [offer addButtonWithTitle:@"Back"];
    while ([offer runModal]==NSAlertFirstButtonReturn) {
        NSString *host=[name.stringValue stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceCharacterSet];
        NSString *url=make(advertised,secret,host);
        if (!url) {
            offer.informativeText=@"Choose 1–20 English letters, numbers, spaces, hyphens or underscores for your host name.";
            continue;
        }
        auto board=NSPasteboard.generalPasteboard;
        [board clearContents];
        // URL-aware apps can paste a clickable link. Plain text remains
        // available for messengers that don't support custom schemes.
        if ([board setString:url forType:NSPasteboardTypeString]) {
            [board setString:url forType:NSPasteboardTypeURL];
            return host;
        }
        [mo_alert(@"Couldn’t copy the link",@"Try creating a new invitation.") runModal];
        break;
    }
    return nil;
}
// A link from macOS is untrusted. Never put it in an editor or echo it in an
// error. Only text entered directly by the player survives a correction.
template<class Present>
static bool read_invite(NSString *external,in_addr &remote,NSString **secret,NSString **name,Present present) {
    if (external) {
        if (parse(external,remote,secret,name)) return true;
        NSAlert *bad=mo_alert(@"Check the link",
            @"Ask the host for a complete invitation for Vibe Edition " @MO_EDITION_VERSION @" build " @MO_EDITION_BUILD @". You can paste it manually.");
        [bad addButtonWithTitle:@"Back"].keyEquivalent=@"\033";
        [bad addButtonWithTitle:@"Paste a Link…"];
        if (present(bad)!=NSAlertSecondButtonReturn) return false;
    }
    NSAlert *join=mo_alert(@"Join a Tailscale game",
        @"Paste the complete link while the host’s “Link copied” window is open. Leave the prefix unchanged. You’ll review the invitation before connecting.");
    NSTextField *field=[[NSTextField alloc] initWithFrame:NSMakeRect(0,0,370,26)];
    field.placeholderString=@"mo-native://… or mo-native-public://…";
    field.accessibilityLabel=@"Tailscale invitation link";
    mo_brand(join,field);
    join.window.initialFirstResponder=field;
    [join addButtonWithTitle:@"Review Invite"];
    [join addButtonWithTitle:@"Back"].keyEquivalent=@"\033";
    while (present(join)==NSAlertFirstButtonReturn) {
        if (parse(field.stringValue,remote,secret,name)) return true;
        join.informativeText=@"Check the complete link, including its prefix. Both Macs need Vibe Edition " @MO_EDITION_VERSION @" build " @MO_EDITION_BUILD @". Edit the link or paste a new one.";
        [join layout];
    }
    return false;
}
static bool start(NSString *invitation=nil) {
    in_addr self{},remote{};
    bool test=false;
    uint16_t localPort=port,remotePort=port;
    bool host=false;
    if (!invitation) {
        NSAlert *a=mo_alert(@"Play over Tailscale",
            @"Both Macs need Vibe Edition build " @MO_EDITION_BUILD @" and a Tailscale connection to each other.");
        mo_brand(a);
        [a addButtonWithTitle:@"Host Game"]; [a addButtonWithTitle:@"Join via Link"]; [a addButtonWithTitle:@"Back"];
        NSInteger choice=choose(a)-NSAlertFirstButtonReturn;
        if (choice!=0 && choice!=1) return false;
        host=choice==0;
    }
    NSString *secret=nil,*name=nil;
    if (!host && !read_invite(invitation,remote,&secret,&name,choose)) return false;
#ifdef MO_LOCAL_PANEL_TEST
    test=true;
    self.s_addr=htonl(INADDR_LOOPBACK);
    localPort=host ? 8054 : 8055;
    remotePort=8054;
#else
    if (!interface_index(self)) {
        [mo_alert(@"Connect Tailscale first",
            @"No unique Tailscale IPv4 tunnel is active. Sign in to Tailscale on both Macs and connect them to the same network. Then open the invitation again or choose Tailscale.") runModal];
        return false;
    }
#endif
    if (!host) {
        if (remote.s_addr==self.s_addr) {
            [mo_alert(@"This is your own invitation", @"Open this link on the other Mac.") runModal];
            return false;
        }
        NSAlert *join=mo_alert([NSString stringWithFormat:@"Join %@’s game?",name],
            [NSString stringWithFormat:@"Tailscale address  %@\nRequired version  " @MO_EDITION_VERSION @" build " @MO_EDITION_BUILD @"\n\nOnly connect if you recognize the sender. The host chooses the name shown here.",text_ip(remote)]);
        mo_brand(join);
        [join addButtonWithTitle:@"Join Game"];
        [join addButtonWithTitle:@"Cancel"];
        if ([join runModal]!=NSAlertFirstButtonReturn) return false;
    }
    Channel ch;
    if (!ch.open(self,localPort,test)) {
        [mo_alert(@"Couldn’t open the Tailscale connection",
            errno==EADDRINUSE ? @"Another game is using UDP 26308. Close that game and retry." :
            @"Check that Tailscale is connected and the tunnel is available.") runModal];
        return false;
    }
    if (host) {
        secret=new_key();
        in_addr advertised=self;
#ifdef MO_LOCAL_PANEL_TEST
        inet_pton(AF_INET,"100.64.0.25",&advertised);
#endif
        if (!copy_offer(advertised,secret)) return false;
    } else {
#ifdef MO_LOCAL_PANEL_TEST
        remote=self;
#endif
        ch.peer=address(remote,remotePort);
    }
    if (!pair(ch,host,secret)) return false;
    NSString *spec=[NSString stringWithFormat:@"%@:%@:%u:%u",text_ip(self),text_ip(ch.peer.sin_addr),
                     ntohs(ch.local.sin_port),ntohs(ch.peer.sin_port)];
    NSAlert *ready=mo_alert(@"Macs connected",host ?
        @"Choose Network → New. Pick your map and settings. When the guest accepts, choose Start Game." :
        @"Choose Network. Wait for the host’s game, select it, then choose Join and Accept. The host starts the game.");
    mo_brand(ready);
    [ready addButtonWithTitle:@"Open Game"];
    if ([ready runModal]!=NSAlertFirstButtonReturn) return false;
    setenv("MO_TAILSCALE_PAIR",spec.UTF8String,1);
    setenv("MO_TAILSCALE_KEY",secret.UTF8String,1);
    setenv("MO_NATIVE_ROLE",host?"host":"guest",1);
    return true;
}
}
