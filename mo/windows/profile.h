// SPDX-License-Identifier: GPL-3.0-or-later
// Pure C profile serializer shared by the Windows UI and native fixture tests.
#pragma once
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <inttypes.h>

typedef struct { uint32_t host, guest, game; } Invitation;

static int hex8(const char *s, uint32_t *out) {
    uint32_t n = 0;
    for (int i = 0; i != 8; ++i) {
        unsigned char c = s[i];
        if (c >= '0' && c <= '9') n = n*16 + (c-'0');
        else if (c >= 'A' && c <= 'F') n = n*16 + (c-'A'+10);
        else if (c >= 'a' && c <= 'f') n = n*16 + (c-'a'+10);
        else return 0;
    }
    *out = n;
    return 1;
}

static int invitation(const char *s, Invitation *out) {
    Invitation v;
    if (strlen(s) != 30 || memcmp(s,"MO3-",4) || s[12]!='-' || s[21]!='-') return 0;
    if (!hex8(s+4,&v.host) || !hex8(s+13,&v.guest) || !hex8(s+22,&v.game)) return 0;
    if (!v.game || v.game>INT32_MAX || !(uint16_t)v.host || !(uint16_t)v.guest ||
        (uint16_t)v.host==(uint16_t)v.guest) return 0;
    *out=v;
    return 1;
}

static int make_profile(char *dst, size_t cap, Invitation v) {
    int len=snprintf(dst,cap,
        "[Settings]\r\n"
        "Name=Two\r\nGameMode=1\r\nGameModeName=Standard\r\n"
        "MapName=Action Reaction\r\nScenario=spawnmap.ini\r\n"
        "UIMapName=Action Reaction\r\nLocalGameID=1701\r\n"
        "GameSpeed=3\r\nSide=3\r\nColor=1\r\nBases=Yes\r\nShortGame=Yes\r\n"
        "MCVRedeploy=Yes\r\nMultiEngineer=No\r\nCrates=No\r\n"
        "Superweapons=Yes\r\nFogOfWar=No\r\nBuildOffAlly=Yes\r\n"
        "Credits=10000\r\nUnitCount=3\r\nTechLevel=10\r\nPlayerCount=2\r\n"
        "AIPlayers=0\r\nSeed=908\r\nIsSinglePlayer=No\r\nUIGameMode=Standard\r\n"
        "Host=No\r\nGameID=%" PRIu32 "\r\nPort=%" PRId32 "\r\n"
        "FrameSendRate=4\r\nMaxAhead=24\r\nProtocol=2\r\n"
        "[Other1]\r\nName=One\r\nSide=0\r\nColor=0\r\n"
        "IsSpectator=No\r\nIp=0.0.0.0\r\nPort=%" PRId32 "\r\n"
        "[Tunnel]\r\nIp=149.28.164.124\r\nPort=50000\r\n"
        "[SpawnLocations]\r\nMulti1=0\r\nMulti2=1\r\n",
        v.game,(int32_t)v.guest,(int32_t)v.host);
    return len>0 && (size_t)len<cap ? len : 0;
}
