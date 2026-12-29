# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-check the production relay against CnCNet's C++ tunnel using loopback UDP.

Only the original Tunnel methods and the native GameRelay are under test.
No game logic, room authentication or Windows executable is involved.
"""
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
import subprocess
here=Path(__file__).resolve().parent
ref=here/'yrpp-spawner-main/src/Spawner'
def source(name, digest):
    b=(ref/name).read_bytes()
    assert sha256(b).hexdigest()==digest
    return b.decode().replace('\r\n','\n')
header=source('NetHack.h','3aa381a55d8391d6c3387b1db22080d93f18452b60597d7310315e11175684f6')
reference=source('NetHack.cpp','01acb2aedc5e2a4fab963768596af2ba46aa66cbe38e0a76239bb8e420086455')
native=(here.parent/'port/src/wsock32.cpp').read_text()
compat=r'''
#include <arpa/inet.h>
#include <sys/socket.h>
#include <unistd.h>
#include <cassert>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#define WINAPI
#define SOCKET_ERROR (-1)
#define WSAEMSGSIZE EMSGSIZE
void WSASetLastError(int e) { errno=e; }
int wsa_error;
int set_error(){ return -1; }
void net_trace(const char*,uint32_t,uint16_t,int,const char*){}
'''
header=header.replace('#include <winsock.h>','').replace('int* addrlen','socklen_t* addrlen')
reference=reference[reference.index('int WINAPI Tunnel::SendTo'):].replace('int* addrlen','socklen_t* addrlen').replace('sin_addr.S_un.S_addr','sin_addr.s_addr')
address=native[native.index('struct sockaddr_in udp_address'):].split('\n}',1)[0]+'\n}\n'
relay=native[native.index('struct GameRelay {'):native.index('const GameRelay &game_relay()')]
main=r'''
u_short Tunnel::Id = htons(41974);
u_long Tunnel::Ip = htonl(INADDR_LOOPBACK);
u_short Tunnel::Port = 0;
int endpoint(sockaddr_in &a) {
    int fd=socket(AF_INET,SOCK_DGRAM,0);
    assert(fd>=0);
    a=udp_address(htonl(INADDR_LOOPBACK),0);
    if(bind(fd,(sockaddr*)&a,sizeof a)) { perror("bind loopback"); exit(2); }
    socklen_t len=sizeof a;
    assert(getsockname(fd,(sockaddr*)&a,&len)==0);
    timeval t={1,0};
    assert(!setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&t,sizeof t));
    return fd;
}
void forward(int fd,const sockaddr_in &to,int n) {
    char wire[1100];
    assert(recv(fd,wire,sizeof wire,0)==n+4);
    assert(sendto(fd,wire,n+4,0,(const sockaddr*)&to,sizeof to)==n+4);
}
int main(){
    sockaddr_in a{},b{},t{},peer{};
    int engine=endpoint(a),spawner=endpoint(b),server=endpoint(t);
    Tunnel::Port=t.sin_port;
    char option[80];
    snprintf(option,sizeof option,"127.0.0.1:%u:317:41974",ntohs(t.sin_port));
    setenv("MO_CNCNET_PAIR",option,1);
    GameRelay relay;
    char payload[1024],out[1024];
    for(int n=1;n<=1024;n++){
        for(int i=0;i<n;++i) payload[i]=(i*59+n*17)&255;
        assert(relay.send_game(engine,payload,n,0)==n);
        forward(server,b,n);
        socklen_t size=sizeof peer;
        assert(Tunnel::RecvFrom(spawner,out,sizeof out,0,&peer,&size)==n);
        assert(peer.sin_port==htons(317) && !memcmp(payload,out,n));
        payload[0]^=127;
        memset(out,0,sizeof out);
        assert(Tunnel::SendTo(spawner,payload,n,0,&peer,sizeof peer)==n+4);
        forward(server,a,n);
        assert(relay.receive(engine,out,sizeof out,0,&peer)==n);
        assert(peer.sin_port==htons(41974) && !memcmp(payload,out,n));
    }
    close(engine); close(spawner); close(server);
    puts("PASS native GameRelay and CnCNet yrpp-spawner Tunnel, 2048 loopback datagrams, 1 to 1024 bytes each way");
}
'''
with TemporaryDirectory(dir=here) as tmp:
    src=Path(tmp)/'tunnel.cpp'
    src.write_text(compat+header+'\n'+reference+'\n'+address+relay+main)
    exe=Path(tmp)/'tunnel'
    subprocess.run(['clang++','-std=c++17','-O2',src,'-o',exe],check=True)
    subprocess.run([exe],timeout=15,check=True)
