// SPDX-License-Identifier: GPL-3.0-or-later
// Compare actual native invite serialization to the C used by the Windows guest.
#include "../platform/sdl/mo_session.inc"
#include "windows/profile.h"
#include <cassert>
int main(int argc,char**argv) {
    @autoreleasepool {
        if (argc!=4) return 2;
        unsigned a=0,b=0,g=0;
        if (scanf("%u %u %u",&a,&b,&g)!=3) return 3;
        NSString *code=mo_direct_code(a,b,g);
        assert(code && !mo_direct_code(1,65537,2) && !mo_direct_code(0,1,2) && !mo_direct_code(1,2,0));
        NSString *one=mo_direct_prepare(code,YES,@(argv[1]),@(argv[2]));
        NSString *two=mo_direct_prepare(code,NO,@(argv[1]),@(argv[3]));
        assert(one && two);
        assert(([one isEqual:[NSString stringWithFormat:@"149.28.164.124:50000:%u:%u",a&65535,b&65535]]));
        assert(([two isEqual:[NSString stringWithFormat:@"149.28.164.124:50000:%u:%u",b&65535,a&65535]]));
        Invitation in={}; char output[2048];
        assert(invitation(code.UTF8String,&in));
        int n=make_profile(output,sizeof output,in);assert(n>0);
        NSData *win=[NSData dataWithBytes:output length:n];
        NSData *mac=[NSData dataWithContentsOfFile:[@(argv[3]) stringByAppendingPathComponent:@"spawn.ini"]];
        assert([win isEqual:mac]);
        assert(!mo_direct_prepare(code,NO,@(argv[1]),@(argv[3])));
        puts("PASS production MO3 invitation, reciprocal relay routing and byte-identical guest profile on both serializers");
    }
}
