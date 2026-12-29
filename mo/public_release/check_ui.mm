// SPDX-License-Identifier: GPL-3.0-or-later
// Render the actual launcher, compact badge and HUD in an isolated process.
#ifndef MO_TEST_LOCAL_EDITION
#define MO_PUBLIC_BUILD 1
#endif
#import <AppKit/AppKit.h>
#include <cassert>
#include <initializer_list>
#include "../../platform/sdl/mo_identity.inc"
#include "../../platform/sdl/mo_hud.inc"
#include "../../platform/sdl/mo_panel.inc"
int main() {
    @autoreleasepool {
        [NSApplication sharedApplication];
        assert([@MO_EDITION_TITLE isEqualToString:@"Mental Omega — Vibe Edition"]);
        assert([@MO_BADGE_TITLE isEqualToString:@"Mental Omega"]);
        assert([@MO_BADGE_SUBTITLE isEqualToString:@"VIBE EDITION"]);
        assert([@MO_HUD_TITLE isEqualToString:@"        MENTAL OMEGA   /   VIBE EDITION"]);
#ifdef MO_TEST_LOCAL_EDITION
        assert([@MO_BUNDLE_ID isEqualToString:@"local.mo.arm64"]);
        assert([@MO_PROFILE_DIR isEqualToString:@"Mental Omega Native"]);
        assert([@MO_LAUNCH_SCHEME isEqualToString:@"mo-native"]);
#else
        assert([@MO_BUNDLE_ID isEqualToString:@"local.mo.native.public"]);
        assert([@MO_PROFILE_DIR isEqualToString:@"Mental Omega Native Public"]);
        assert([@MO_LAUNCH_SCHEME isEqualToString:@"mo-native-public"]);
#endif
        for (bool compact : {false,true}) {
            auto *badge=mo_edition_mark(compact);
            assert(badge);
            NSData *png=[badge representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
            assert([png writeToFile:compact?@"compact.png":@"wide.png" atomically:YES]);
        }
        uint16_t empty[]={0};
        auto hud=mo_panel_tile(3,164,15,0,empty);
        assert(hud.pixels);
        auto *image=[[NSBitmapImageRep alloc] initWithBitmapDataPlanes:nil pixelsWide:hud.w pixelsHigh:hud.h
            bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace
            bitmapFormat:0 bytesPerRow:hud.w*4 bitsPerPixel:32];
        memcpy(image.bitmapData,hud.pixels,hud.w*hud.h*4);
        free(hud.pixels);
        NSData *png=[image representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
        assert([png writeToFile:@"hud.png" atomically:YES]);
    }
}
