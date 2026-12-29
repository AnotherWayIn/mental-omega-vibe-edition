// SPDX-License-Identifier: GPL-3.0-or-later
// AppKit draws at the drawable's scale. One bitmap per message block, updated
// only when the text, countdown, player color or available space changes.
#include "mo_hud.hpp"

static NSString *mo_text(const uint16_t *p) {
    NSUInteger n=0;
    while (p[n]) ++n;
    NSString *s=[[NSString alloc] initWithCharacters:p length:n];
    return [s stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet] ?: @"";
}

MOBitmap mo_typeset(const MOText *rows,int count,bool clocks,int width,int height,float density) {
    @autoreleasepool {
        if (!rows || count<=0 || count>32 || width<100 || height<32 || density<=0) return {};
        // Use a stable line height as the engine types a message. Fit long
        // lines by wrapping, shrinking only if the whole stack would overflow.
        NSMutableArray<NSString *> *lines=[NSMutableArray array];
        NSMutableArray<NSString *> *times=[NSMutableArray array];
        for (int i=0;i<count;i++) {
            [lines addObject:mo_text(rows[i].label)];
            [times addObject:mo_text(rows[i].timer)];
        }
        CGFloat size=width<430?12.0:13.5;
        CGFloat w=0,h=0,timeWidth=0;
        CGFloat heights[32]={};
        NSDictionary *body=nil,*digits=nil;
        const NSStringDrawingOptions flags=NSStringDrawingUsesLineFragmentOrigin|NSStringDrawingUsesFontLeading;
        while (true) {
            NSFont *font=[NSFont systemFontOfSize:size weight:clocks?NSFontWeightSemibold:NSFontWeightMedium];
            NSFont *mono=[NSFont monospacedDigitSystemFontOfSize:size+1.5 weight:NSFontWeightBold];
            body=@{NSFontAttributeName:font,NSForegroundColorAttributeName:[NSColor colorWithSRGBRed:.94 green:.97 blue:1 alpha:1]};
            digits=@{NSFontAttributeName:mono};
            w=0;h=12;timeWidth=0;
            if (clocks) for (NSString *t in times)
                timeWidth=MAX(timeWidth,ceil([t sizeWithAttributes:digits].width)+15);
            CGFloat limit=MAX(48.0,width-32-timeWidth);
            for (int i=0;i<count;i++) {
                NSRect r=[lines[i] boundingRectWithSize:NSMakeSize(limit,4096) options:flags attributes:body];
                w=MAX(w,MIN(limit,ceil(r.size.width)+1));
                heights[i]=MAX(ceil(r.size.height),ceil(size+2))+(clocks?8:4);
                h+=heights[i];
            }
            if (h<=height || size<=10) break;
            size-=1;
        }
        w+=32+timeWidth;
        // Extremely small windows can still show the entire list at reduced scale.
        CGFloat fit=MIN(1.0,MIN((CGFloat)height/h,(CGFloat)width/w));
        NSInteger pw=ceil(w*density*fit),ph=ceil(h*density*fit);
        if (pw<=0 || ph<=0 || pw>8192 || ph>8192) return {};
        NSBitmapImageRep *rep=[[NSBitmapImageRep alloc] initWithBitmapDataPlanes:nil pixelsWide:pw pixelsHigh:ph
            bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace
            bitmapFormat:0 bytesPerRow:pw*4 bitsPerPixel:32];
        if (!rep || !rep.bitmapData) return {};
        memset(rep.bitmapData,0,pw*ph*4);
        rep.size=NSMakeSize(w,h);
        NSGraphicsContext *ctx=[NSGraphicsContext graphicsContextWithBitmapImageRep:rep];
        if (!ctx) return {};
        [NSGraphicsContext saveGraphicsState];
        NSGraphicsContext.currentContext=ctx;
        // Remember the image immediately before the most recent message.
        // Reuse it while that message types out. Clocks have their own plate
        // with no cached rows so the countdown and flash can change freely.
        struct Backing {
            NSData *pixels=nil;
            NSInteger pw=0,ph=0;
            CGFloat w=0,h=0,pointSize=0;
            float scale=0;
            int count=0;
            MOText rows[31]{};
            CGFloat heights[31]{};
        };
        static Backing backing[2];
        Backing &last=backing[clocks ? 1:0];
        int prefix=clocks ? 0 : count-1;
        const size_t pixelBytes=size_t(pw)*size_t(ph)*4;
        const bool keep=pixelBytes<=4u*1024*1024 && NSThread.isMainThread;
        bool hit=false;
        if (keep && last.pixels && last.pw==pw && last.ph==ph && last.w==w &&
            last.h==h && last.pointSize==size && last.scale==density && last.count<=prefix) {
            // A wrapped message can add a static line after the typing one.
            // If an earlier row changed, cache only the stable rows above it.
            prefix=0;
            while (prefix<last.count && last.heights[prefix]==heights[prefix] &&
                   !memcmp(&last.rows[prefix],&rows[prefix],sizeof(MOText))) ++prefix;
            hit=prefix==last.count;
        }
        if (hit) {
            memcpy(rep.bitmapData,last.pixels.bytes,pixelBytes);
        } else {
            NSBezierPath *box=[NSBezierPath bezierPath];
            [box moveToPoint:NSMakePoint(.5,.5)];
            [box lineToPoint:NSMakePoint(w-7,.5)];
            [box lineToPoint:NSMakePoint(w-.5,7)];
            [box lineToPoint:NSMakePoint(w-.5,h-.5)];
            [box lineToPoint:NSMakePoint(7,h-.5)];
            [box lineToPoint:NSMakePoint(.5,h-7)];
            [box closePath];
            NSColor *left=[NSColor colorWithSRGBRed:.069 green:.073 blue:.128 alpha:.96];
            NSColor *right=[NSColor colorWithSRGBRed:.024 green:.038 blue:.073 alpha:.79];
            [[[NSGradient alloc] initWithStartingColor:left endingColor:right] drawInBezierPath:box angle:0];
            [[NSColor colorWithSRGBRed:.74 green:.76 blue:.94 alpha:.42] setStroke];
            box.lineWidth=1.0/density;
            [box stroke];
        }
        CGFloat top=h-6;
        for (int n=0;n<count;n++) {
            int i=clocks ? count-n-1 : n;
            CGFloat row=heights[i];
            if (hit && n<prefix) {top-=row; continue;}
            if (keep && !hit && n==prefix) {
                last.pixels=[NSData dataWithBytes:rep.bitmapData length:pixelBytes];
                last.pw=pw; last.ph=ph; last.w=w; last.h=h;
                last.pointSize=size; last.scale=density; last.count=prefix;
                memset(last.rows,0,sizeof last.rows);
                memcpy(last.rows,rows,sizeof(MOText)*prefix);
                memcpy(last.heights,heights,sizeof(CGFloat)*prefix);
            }
            unsigned rgb=rows[i].color;
            NSColor *accent=[NSColor colorWithSRGBRed:(rgb&255)/255.0 green:((rgb>>8)&255)/255.0 blue:((rgb>>16)&255)/255.0 alpha:1];
            BOOL highlighted=!clocks && [lines[i] hasPrefix:@"Objective "];
            if (highlighted) accent=[NSColor colorWithSRGBRed:1 green:.76 blue:.32 alpha:1];
            if (highlighted || clocks) {
                [[accent colorWithAlphaComponent:highlighted?.105:.14] setFill];
                CGFloat start=clocks?w-5-timeWidth:5;
                NSRectFillUsingOperation(NSMakeRect(start,top-row+1,w-start-5,row-2),NSCompositingOperationSourceOver);
            }
            [[accent blendedColorWithFraction:.28 ofColor:NSColor.whiteColor] setFill];
            CGFloat inset=clocks?3:1;
            NSRectFill(NSMakeRect(7,top-row+inset,highlighted?4:2,row-2*inset));
            NSRect area=NSMakeRect(18,top-row+(clocks?4:2),w-30-timeWidth,row-(clocks?8:4));
            NSDictionary *style=highlighted ? @{NSFontAttributeName:body[NSFontAttributeName],
                NSForegroundColorAttributeName:[accent blendedColorWithFraction:.24 ofColor:NSColor.whiteColor]} : body;
            [lines[i] drawWithRect:area options:flags attributes:style];
            if (clocks) {
                NSColor *ink=rows[i].flash ? NSColor.whiteColor : [accent blendedColorWithFraction:.56 ofColor:NSColor.whiteColor];
                NSSize span=[times[i] sizeWithAttributes:digits];
                [times[i] drawAtPoint:NSMakePoint(w-12-span.width,top-(row+span.height)*.5)
                       withAttributes:@{NSFontAttributeName:digits[NSFontAttributeName],NSForegroundColorAttributeName:ink}];
            }
            top-=row;
        }
        [NSGraphicsContext restoreGraphicsState];
        size_t bytes=pw*ph*4;
        auto *copy=static_cast<unsigned char *>(malloc(bytes));
        if (copy) memcpy(copy,rep.bitmapData,bytes);
        return {copy,(int)pw,(int)ph};
    }
}
