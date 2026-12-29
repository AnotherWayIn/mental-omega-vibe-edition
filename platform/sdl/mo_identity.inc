// SPDX-License-Identifier: GPL-3.0-or-later
// Draw the same edition mark for AppKit and SDL. The engine never sees these pixels.
#include "mo_edition.hpp"
#include "mo_hud.hpp"
static NSBitmapImageRep *mo_edition_mark(bool compact=false) {
    static NSBitmapImageRep *marks[2]={nil,nil};
    if (marks[compact]) return marks[compact];
    const int w=compact?122:252,h=compact?102:58;
    NSBitmapImageRep *rep=[[NSBitmapImageRep alloc] initWithBitmapDataPlanes:nil pixelsWide:w*2 pixelsHigh:h*2
        bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace
        bitmapFormat:0 bytesPerRow:w*8 bitsPerPixel:32];
    NSGraphicsContext *context=rep ? [NSGraphicsContext graphicsContextWithBitmapImageRep:rep] : nil;
    if (!context || !rep.bitmapData) return nil;
    memset(rep.bitmapData,0,w*h*16);
    [NSGraphicsContext saveGraphicsState];
    NSGraphicsContext.currentContext=context;
    NSAffineTransform *scale=[NSAffineTransform transform];
    [scale scaleBy:2];
    [scale concat];
    auto rgb=[](float r,float g,float b) {return [NSColor colorWithSRGBRed:r green:g blue:b alpha:1];};
    NSBezierPath *back=[NSBezierPath bezierPathWithRoundedRect:NSMakeRect(.5,.5,w-1,h-1) xRadius:10 yRadius:10];
    NSGradient *paint=[[NSGradient alloc] initWithColors:@[rgb(.26,.06,.105),rgb(.085,.067,.135),rgb(.048,.061,.102)]];
    [paint drawInBezierPath:back angle:10];
    [[NSColor colorWithWhite:1 alpha:.22] setStroke];
    back.lineWidth=.5;
    [back stroke];
    [NSGraphicsContext saveGraphicsState];
    if (compact) {
        NSAffineTransform *offset=[NSAffineTransform transform];
        [offset translateXBy:24 yBy:42];
        [offset concat];
    }
    // Match the omega and reactor on the application icon.
    NSBezierPath *omega=[NSBezierPath bezierPath];
    [omega moveToPoint:NSMakePoint(13,16)];
    [omega lineToPoint:NSMakePoint(25,16)];
    [omega curveToPoint:NSMakePoint(16,31) controlPoint1:NSMakePoint(25,20) controlPoint2:NSMakePoint(16,21)];
    [omega curveToPoint:NSMakePoint(32,46) controlPoint1:NSMakePoint(16,40) controlPoint2:NSMakePoint(23,46)];
    [omega curveToPoint:NSMakePoint(48,31) controlPoint1:NSMakePoint(41,46) controlPoint2:NSMakePoint(48,40)];
    [omega curveToPoint:NSMakePoint(39,16) controlPoint1:NSMakePoint(48,21) controlPoint2:NSMakePoint(39,20)];
    [omega lineToPoint:NSMakePoint(51,16)];
    omega.lineWidth=4;
    [rgb(.94,.91,1) setStroke];
    [omega stroke];
    NSGradient *core=[[NSGradient alloc] initWithColors:@[rgb(1,.92,1),rgb(.77,.4,1),rgb(.40,.1,.78)]];
    [core drawInBezierPath:[NSBezierPath bezierPathWithOvalInRect:NSMakeRect(27,25,10,10)]
          relativeCenterPosition:NSMakePoint(0,.12)];
    [NSGraphicsContext restoreGraphicsState];
    if (compact) {
        NSDictionary *name=@{NSFontAttributeName:[NSFont systemFontOfSize:14 weight:NSFontWeightBold],
                             NSForegroundColorAttributeName:rgb(.97,.97,1)};
        NSDictionary *caption=@{NSFontAttributeName:[NSFont systemFontOfSize:9 weight:NSFontWeightBold],
                                NSKernAttributeName:@2.4,NSForegroundColorAttributeName:rgb(.82,.76,1)};
        [@MO_BADGE_TITLE drawAtPoint:NSMakePoint((w-[@MO_BADGE_TITLE sizeWithAttributes:name].width)/2,28)
                       withAttributes:name];
        [@MO_BADGE_SUBTITLE drawAtPoint:NSMakePoint((w-[@MO_BADGE_SUBTITLE sizeWithAttributes:caption].width)/2+1,13)
                 withAttributes:caption];
    } else {
    [[NSColor colorWithWhite:1 alpha:.26] setFill];
    NSRectFill(NSMakeRect(66,12,.5,34));
    [@MO_BADGE_TITLE drawAtPoint:NSMakePoint(80,24) withAttributes:@{
        NSFontAttributeName:[NSFont systemFontOfSize:19 weight:NSFontWeightBold],
        NSForegroundColorAttributeName:rgb(.97,.97,1)}];
    [@MO_BADGE_SUBTITLE drawAtPoint:NSMakePoint(81,11) withAttributes:@{
        NSFontAttributeName:[NSFont systemFontOfSize:9.25 weight:NSFontWeightBold],
        NSKernAttributeName:@2.85,NSForegroundColorAttributeName:rgb(.82,.76,1)}];
    [@MO_EDITION_VERSION drawAtPoint:NSMakePoint(193,10) withAttributes:@{
        NSFontAttributeName:[NSFont monospacedSystemFontOfSize:10.5 weight:NSFontWeightMedium],
        NSForegroundColorAttributeName:rgb(.79,.82,.91)}];
    }
    [NSGraphicsContext restoreGraphicsState];
    rep.size=NSMakeSize(w,h);
    marks[compact]=rep;
    return rep;
}
static void mo_brand(NSAlert *panel, NSView *controls=nil) {
    NSBitmapImageRep *bitmap=mo_edition_mark();
    if (!bitmap) {panel.accessoryView=controls;return;}
    NSImage *image=[[NSImage alloc] initWithSize:bitmap.size];
    [image addRepresentation:bitmap];
    CGFloat w=MAX(264,controls.frame.size.width),y=controls ? controls.frame.size.height+12 : 0;
    NSView *holder=[[NSView alloc] initWithFrame:NSMakeRect(0,0,w,y+bitmap.size.height)];
    NSImageView *badge=[[NSImageView alloc] initWithFrame:NSMakeRect(floor((w-bitmap.size.width)/2),y,
        bitmap.size.width,bitmap.size.height)];
    badge.image=image;
    badge.accessibilityLabel=[NSString stringWithFormat:@"%@ %@ %@",@MO_BADGE_TITLE,
        [@MO_BADGE_SUBTITLE capitalizedString],@MO_EDITION_VERSION];
    [holder addSubview:badge];
    if (controls) [holder addSubview:controls];
    panel.accessoryView=holder;
}
MOBitmap mo_badge_pixels() {
    @autoreleasepool {
        NSBitmapImageRep *bitmap=mo_edition_mark(true);
        if (!bitmap) return {};
        size_t n=bitmap.bytesPerRow*bitmap.pixelsHigh;
        auto *pixels=static_cast<unsigned char *>(malloc(n));
        if (pixels) memcpy(pixels,bitmap.bitmapData,n);
        return {pixels,(int)bitmap.pixelsWide,(int)bitmap.pixelsHigh};
    }
}

// The local mod supplies its own 632 × 570 title artwork inside the original
// 1280 × 768 launcher layout. Draw it once at the engine's menu resolution,
// beneath the cursor and the game's own right-hand controls.
extern "C" const uint16_t *mo_title_frame() {
    static uint16_t title[570][632];
    static bool ready=false;
    static dispatch_once_t once;
    dispatch_once(&once,^{
        @autoreleasepool {
            const char *mode=getenv("MO_GRAPHICS");
            if (!mode || (!strcmp(mode,"classic"))) return;
            NSString *path=[NSBundle.mainBundle pathForResource:@"EditionMenu" ofType:@"png"];
            NSImage *image=path ? [[NSImage alloc] initWithContentsOfFile:path] : nil;
            NSBitmapImageRep *mark=mo_edition_mark();
            if (!image || !mark) return;
            image.size=NSMakeSize(1280,768);
            NSBitmapImageRep *out=[[NSBitmapImageRep alloc] initWithBitmapDataPlanes:nil pixelsWide:632 pixelsHigh:570
                bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace
                bitmapFormat:0 bytesPerRow:632*4 bitsPerPixel:32];
            NSGraphicsContext *context=out ? [NSGraphicsContext graphicsContextWithBitmapImageRep:out] : nil;
            if (!context || !out.bitmapData) return;
            [NSGraphicsContext saveGraphicsState];
            NSGraphicsContext.currentContext=context;
            [image drawInRect:NSMakeRect(0,0,632,570) fromRect:NSMakeRect(240,114,632,570)
                    operation:NSCompositingOperationCopy fraction:1];
            [mark drawInRect:NSMakeRect(202,131,228,58)];
            [NSGraphicsContext restoreGraphicsState];
            for (int row=0;row<570;row++) {
                auto *p=out.bitmapData+row*out.bytesPerRow;
                for (int col=0;col<632;col++,p+=4)
                    title[row][col]=((p[0]&248)<<8)|((p[1]&252)<<3)|(p[2]>>3);
            }
            ready=true;
            if (getenv("MO_HUD_STATS")) fprintf(stderr,"mo-menu: Mental Omega edition title ready\n");
        }
    });
    return ready ? &title[0][0] : nullptr;
}
