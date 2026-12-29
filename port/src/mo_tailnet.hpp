// SPDX-License-Identifier: GPL-3.0-or-later
// A single, explicitly paired native peer. Never send game discovery to the LAN.
#pragma once
#include <arpa/inet.h>
#include <sys/socket.h>
#include <net/if.h>
#include <ifaddrs.h>
#include <cstdlib>
#include <cstring>
#include <cstdio>
#include <cerrno>
#include <cstdint>
#include <unistd.h>
#include <fcntl.h>

namespace mo_tailnet {
constexpr uint16_t port = 26308;
constexpr size_t keyLength = 32;
constexpr size_t header = 4 + keyLength;
inline bool allowed(in_addr ip) {
    uint32_t n=ntohl(ip.s_addr);
    return (n & 0xffc00000u)==0x64400000u && n!=0x64646464u;
}
inline bool key_valid(const char *s) {
    return s && strlen(s)==keyLength && strspn(s,"0123456789abcdef")==keyLength;
}
inline sockaddr_in address(in_addr ip,uint16_t p) {
    sockaddr_in a{};
#if defined(__APPLE__) || defined(__FreeBSD__)
    a.sin_len=sizeof a;
#endif
    a.sin_family=AF_INET; a.sin_addr=ip; a.sin_port=htons(p);
    return a;
}
inline bool same(const sockaddr_in &a,const sockaddr_in &b) {
    return a.sin_family==AF_INET && b.sin_family==AF_INET &&
           a.sin_addr.s_addr==b.sin_addr.s_addr && a.sin_port==b.sin_port;
}
// Recheck the tunnel immediately before binding. A 100.x carrier address
// alone is not evidence of a VPN. Never bind to INADDR_ANY or fall back to Wi-Fi.
inline unsigned interface_index(in_addr &ip) {
    ifaddrs *list=nullptr;
    if (getifaddrs(&list)) return 0;
    unsigned found=0;
    const auto requested=ip.s_addr;
    for (auto i=list;i;i=i->ifa_next) {
        if (!i->ifa_addr || i->ifa_addr->sa_family!=AF_INET || !(i->ifa_flags&IFF_UP)
            || !(i->ifa_flags&IFF_POINTOPOINT) || strncmp(i->ifa_name,"utun",4)) continue;
        auto candidate=((sockaddr_in*)i->ifa_addr)->sin_addr;
        if (!allowed(candidate) || (requested && requested!=candidate.s_addr)) continue;
        // Ambiguous tunnels must be resolved by the user.
        if (found) { found=0; break; }
        found=if_nametoindex(i->ifa_name);
        if (found) ip=candidate;
    }
    freeifaddrs(list);
    return found;
}
inline int bind_local(int fd,sockaddr_in local,bool test) {
    if (test) {
        if (local.sin_addr.s_addr!=htonl(INADDR_LOOPBACK)) { errno=EINVAL; return -1; }
    } else {
        if (!allowed(local.sin_addr)) { errno=EADDRNOTAVAIL; return -1; }
        unsigned index=interface_index(local.sin_addr);
        if (!index) { errno=EADDRNOTAVAIL; return -1; }
#ifdef IP_BOUND_IF
        if (setsockopt(fd,IPPROTO_IP,IP_BOUND_IF,&index,sizeof index)) return -1;
#endif
    }
    return ::bind(fd,(const sockaddr*)&local,sizeof local);
}
struct Pair {
    sockaddr_in local{},peer{};
    char key[keyLength+1]{};
    bool requested=false,valid=false,test=false;
    Pair(const char *spec,const char *secret,bool harness) {
        if (!spec) return;
        requested=true;
        char a[16],b[16],extra;
        unsigned p,q;
        if (sscanf(spec,"%15[0-9.]:%15[0-9.]:%5u:%5u%c",a,b,&p,&q,&extra)!=4 ||
            p<1024 || p>65535 || q<1024 || q>65535) return;
        in_addr self{},other{};
        if (inet_pton(AF_INET,a,&self)!=1 || inet_pton(AF_INET,b,&other)!=1) return;
        test=harness && self.s_addr==htonl(INADDR_LOOPBACK) && self.s_addr==other.s_addr && p!=q;
        if (!test && (!allowed(self) || !allowed(other) || self.s_addr==other.s_addr || p!=port || q!=port)) return;
        if (test && !secret) secret="00000000000000000000000000000000";
        if (!key_valid(secret)) return;
        memcpy(key,secret,keyLength);
        local=address(self,p); peer=address(other,q); valid=true;
    }
    int bind_game(int fd,bool game) const {
        if (!valid) { errno=EINVAL; return -1; }
        auto addr=local;
        if (!game) addr.sin_port=0;
        return bind_local(fd,addr,test);
    }
    // Keep the native IPX stream separate from peer-only notifications.
    ssize_t send_game(int fd,const char *data,int len,int flags,bool control=false) const {
        if (!valid || len<1 || len>1400) { errno=EMSGSIZE; return -1; }
        char bytes[header+1400];
        memcpy(bytes,control?"MO5C":"MO5D",4); memcpy(bytes+4,key,keyLength); memcpy(bytes+header,data,len);
        ssize_t n=::sendto(fd,bytes,header+len,flags,(const sockaddr*)&peer,sizeof peer);
        return n<0 ? -1 : n-(ssize_t)header;
    }
    ssize_t receive(int fd,char *data,int len,int flags,sockaddr_in *from,bool *control=nullptr) const {
        char bytes[header+1401];
        socklen_t size=sizeof *from;
        ssize_t n=::recvfrom(fd,bytes,sizeof bytes,flags,(sockaddr*)from,&size);
        if (n<0) return -1;
        if (!valid || !same(*from,peer) || n<=(ssize_t)header || n>(ssize_t)header+1400 ||
            n-(ssize_t)header>len || memcmp(bytes+4,key,keyLength)) {
            errno=EWOULDBLOCK; return -1;
        }
        bool notice=memcmp(bytes,"MO5C",4)==0;
        if (notice ? !control : memcmp(bytes,"MO5D",4)!=0) { errno=EWOULDBLOCK; return -1; }
        if (control) *control=notice;
        memcpy(data,bytes+header,n-header);
        return n-header;
    }
};
}
