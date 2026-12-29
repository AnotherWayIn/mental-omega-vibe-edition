// SPDX-License-Identifier: GPL-3.0-or-later
// Menu graphics, rasterised on demand by AppKit. They never enter a saved game.
#include "mo_interface.hpp"
MOBitmap mo_interface_art(const uint16_t *caption, int style, int size, int width, int lines) {
    @autoreleasepool {
        NSString *text=mo_text(caption);
        if (!text.length) return {};
        const CGFloat factor=4;
        NSImage *image=nil;
        NSSize dim{};
        NSRect bounds{};
        NSMutableDictionary *attrs=nil;
        bool symbol=style==MO_SYMBOL;
        if (style==MO_ART) {
            NSString *path=[NSBundle.mainBundle pathForResource:text ofType:@"png" inDirectory:@"Interface"];
            if (path) image=[[NSImage alloc] initWithContentsOfFile:path];
            if (!image) return {};
            dim=image.size;
        } else if (symbol) {
            image=[NSImage imageWithSystemSymbolName:text accessibilityDescription:nil];
            if (!image) return {};
            auto *cfg=[NSImageSymbolConfiguration configurationWithPointSize:48 weight:NSFontWeightSemibold];
            image=[image imageWithSymbolConfiguration:[cfg configurationByApplyingConfiguration:
                   [NSImageSymbolConfiguration configurationWithPaletteColors:@[NSColor.whiteColor]]]];
            dim=image.size;
        } else {
            CGFloat sz=size/10.;
            NSFont *font=nil;
            if (style==MO_WORD) font=[NSFont fontWithName:@"AvenirNext-Heavy" size:sz];
            if (style==MO_CODE) font=[NSFont monospacedSystemFontOfSize:sz weight:NSFontWeightMedium];
            if (!font) font=[NSFont systemFontOfSize:sz weight:style==MO_HEADING?NSFontWeightBold:
                                  (style==MO_BODY || style==MO_HELP)?NSFontWeightMedium:NSFontWeightSemibold];
            CGFloat tracking=style==MO_TRACK?sz*.155:style==MO_WORD?-sz*.043:style==MO_HEADING?-sz*.018:0;
            attrs=[@{NSFontAttributeName:font,NSKernAttributeName:@(tracking),NSForegroundColorAttributeName:NSColor.whiteColor} mutableCopy];
            if (lines>1) {
                NSMutableParagraphStyle *p=[[NSMutableParagraphStyle alloc] init];
                p.alignment=style==MO_HELP?NSTextAlignmentLeft:NSTextAlignmentCenter;
                p.lineBreakMode=NSLineBreakByWordWrapping;
                attrs[NSParagraphStyleAttributeName]=p;
                bounds=[text boundingRectWithSize:NSMakeSize(width,sz*lines*1.4) options:NSStringDrawingUsesLineFragmentOrigin
                    attributes:attrs];
                dim=NSMakeSize(width,ceil(bounds.size.height)+2);
            } else {
                text=[[text componentsSeparatedByCharactersInSet:NSCharacterSet.newlineCharacterSet] componentsJoinedByString:@" "];
                dim=[text sizeWithAttributes:attrs];
                dim.width=ceil(dim.width)+2; dim.height=ceil(dim.height)+2;
            }
        }
        CGFloat n=image?1:factor;
        int w=ceil(dim.width*n),h=ceil(dim.height*n);
        if (w<=0 || h<=0 || w>8192 || h>4096) return {};
        NSBitmapImageRep *rep=[[NSBitmapImageRep alloc] initWithBitmapDataPlanes:nil pixelsWide:w pixelsHigh:h
            bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace
            bitmapFormat:0 bytesPerRow:w*4 bitsPerPixel:32];
        NSGraphicsContext *ctx=rep?[NSGraphicsContext graphicsContextWithBitmapImageRep:rep]:nil;
        if (!ctx || !rep.bitmapData) return {};
        memset(rep.bitmapData,0,w*h*4);
        [NSGraphicsContext saveGraphicsState];
        NSGraphicsContext.currentContext=ctx;
        NSAffineTransform *scale=[NSAffineTransform transform];[scale scaleBy:n];[scale concat];
        if (image) [image drawInRect:NSMakeRect(0,0,dim.width,dim.height) fromRect:NSZeroRect operation:NSCompositingOperationCopy fraction:1.];
        else if (lines>1) [text drawWithRect:NSMakeRect(0,1,dim.width,dim.height-1)
                options:NSStringDrawingUsesLineFragmentOrigin|NSStringDrawingTruncatesLastVisibleLine attributes:attrs];
        else [text drawAtPoint:NSMakePoint(1,1) withAttributes:attrs];
        [NSGraphicsContext restoreGraphicsState];
        auto *b=(uint8_t *)malloc(size_t(w)*h*4);
        if (b) memcpy(b,rep.bitmapData,size_t(w)*h*4);
        return {b,w,h};
    }
}
