// SPDX-License-Identifier: GPL-3.0-or-later
// Rasterise each face once, at three samples per logical pixel. All
// alignment is in native game coordinates, independent of the display scale.
#include "mo_edition.hpp"
MOBitmap mo_panel_tile(int kind,int w,int h,int state,const uint16_t *caption) {
    @autoreleasepool {
        if (w<1 || h<1 || w>512 || h>128) return {};
        int pw=w*3,ph=h*3;
        NSBitmapImageRep *rep=[[NSBitmapImageRep alloc] initWithBitmapDataPlanes:nil pixelsWide:pw pixelsHigh:ph
            bitsPerSample:8 samplesPerPixel:4 hasAlpha:YES isPlanar:NO colorSpaceName:NSDeviceRGBColorSpace
            bitmapFormat:0 bytesPerRow:pw*4 bitsPerPixel:32];
        if (!rep.bitmapData) return {};
        rep.size=NSMakeSize(w,h);
        memset(rep.bitmapData,0,pw*ph*4);
        NSGraphicsContext *ctx=[NSGraphicsContext graphicsContextWithBitmapImageRep:rep];
        if (!ctx) return {};
        [NSGraphicsContext saveGraphicsState];
        NSGraphicsContext.currentContext=ctx;
        auto ink=[](int hex,CGFloat alpha=1.) {
            return [NSColor colorWithSRGBRed:(hex>>16)/255. green:((hex>>8)&255)/255. blue:(hex&255)/255. alpha:alpha];
        };
        bool disabled=state&1, active=state&2, down=state&4;
        int accent=disabled?0x798297:active?0xff977d:kind==0?0xc4aaff:0x9bdcff;
        auto fill=[&](CGFloat x,CGFloat y,CGFloat ww,CGFloat hh,int c) {
            [ink(c) setFill]; NSRectFill(NSMakeRect(x,y,ww,hh));
        };
        // All bevels, lighting and marks are baked once into the cached tile.
        auto brushed=[&](int base,int top,NSBezierPath *shape) {
            NSGradient *metal=[[NSGradient alloc] initWithStartingColor:ink(base) endingColor:ink(top)];
            [metal drawInBezierPath:shape angle:90];
        };
        auto slat=[&](CGFloat x,CGFloat y,CGFloat width,CGFloat height,CGFloat angle,int c) {
            NSBezierPath *p=[NSBezierPath bezierPath];
            [p moveToPoint:NSMakePoint(x,y)];
            [p lineToPoint:NSMakePoint(x+width,y)];
            [p lineToPoint:NSMakePoint(x+width+angle,y+height)];
            [p lineToPoint:NSMakePoint(x+angle,y+height)];
            [p closePath]; [ink(c) setFill]; [p fill];
        };
        NSString *text=mo_text(caption);
        CGFloat size=kind==0 ? (h>31?13.5:12.) : 8.8;
        if (kind==0) {
            // Chamfered gunmetal housing, inset keyline and lit status strip.
            fill(0,0,w,h,0x10111b);
            auto cut=[&](CGFloat edge) {
                NSBezierPath *p=[NSBezierPath bezierPath];
                [p moveToPoint:NSMakePoint(edge,edge)];
                [p lineToPoint:NSMakePoint(w-edge-5,edge)];
                [p lineToPoint:NSMakePoint(w-edge,edge+5)];
                [p lineToPoint:NSMakePoint(w-edge,h-edge)];
                [p lineToPoint:NSMakePoint(edge+5,h-edge)];
                [p lineToPoint:NSMakePoint(edge,h-edge-5)];
                [p closePath];return p;
            };
            NSBezierPath *face=cut(1);
            int top=disabled?0x262631:down?0x422338:active?0x643957:0x39304f;
            int base=disabled?0x14151b:down?0x27192f:active?0x311e37:0x19182a;
            [[[NSGradient alloc] initWithStartingColor:ink(base) endingColor:ink(top)] drawInBezierPath:face angle:90];
            [ink(accent,active?.9:.42) setStroke]; face.lineWidth=.8;[face stroke];
            fill(4,h*.26,2,h*.48,accent);
            if (active) fill(w-7,h*.36,1.5,h*.28,accent);
        } else if (kind==1) {
            down=false; // bit 4 means production here, not a pressed button
            int base=(state&mo_card::held)?0x3a281b:disabled?0x151922:
                (state&mo_card::ready)?0x392d17:(state&mo_card::producing)?0x482b3b:
                active?0x214a61:0x192238;
            brushed(0x0e101d,base,[NSBezierPath bezierPathWithRect:NSMakeRect(0,0,w,h)]);
            bool lit=active || (state&(mo_card::ready|mo_card::held|mo_card::producing));
            [ink(mo_card::accent(state),lit?.94:.43) setFill];
            NSRectFill(NSMakeRect(0,h-.8,w,.8));
            text=[text stringByReplacingOccurrencesOfString:@"\n" withString:@" "];
            // Keep the full unit name in the live tooltip. The 60-pixel
            // production tile uses the familiar abbreviation.
            if ([text hasSuffix:@" Mobile Construction Vehicle"])
                text=[text stringByReplacingOccurrencesOfString:@" Mobile Construction Vehicle" withString:@" MCV"];
            // Name the upgrade itself on the card. Including its host
            // building here squeezes both names into a single 60 px line.
            NSRange upgrade=[text rangeOfString:@" Upgrade: "];
            if (upgrade.location!=NSNotFound && NSMaxRange(upgrade)<text.length)
                text=[text substringFromIndex:NSMaxRange(upgrade)];
        } else if (kind==8) {
            // Credit display with a dark central well for the ten cached digits.
            brushed(0x131524,0x292b42,[NSBezierPath bezierPathWithRect:NSMakeRect(0,0,w,h)]);
            fill(0,0,w,1,0x4a445f);
            slat(17,1,14,h-1,8,0x0b0f19);
            slat(w-31,1,14,h-1,-8,0x0b0f19);
            fill(30,1,w-60,h-1,0x0b0f19);
            for(int i=0;i<3;i++){
                int hue=i==0?0xffc477:i==1?0xc0a4ff:0x75629a;
                slat(13-i*4,5,2,h-10,4,hue);
                slat(w-15+i*4,5,2,h-10,-4,hue);
            }
        } else if (kind==9) {
            // Recesses for unoccupied production slots. No outlined button
            // or bright status lamp until an actual order is available.
            fill(0,0,w,h,0x10121f);
            brushed(0x141725,0x0e101c,[NSBezierPath bezierPathWithRect:NSMakeRect(1,1,w-2,h-2)]);
            fill(2,1,w-4,.5,0x26293c);
        } else if (kind==11) {
            // Frame-independent power and era readouts. They are informational,
            // so they have none of the button lighting or pointer effects.
            fill(0,0,w,h,0x10121f);
            size=11.;
            down=false;
        } else if (kind==3) {
            fill(0,0,w,h,0x10121f);
            slat(2,4,4,h-8,6,0xff956f);
            slat(8,4,4,h-8,6,0xbca4ff);
            size=9.5;
            text=@MO_HUD_TITLE;
        } else if (kind==7) {
            brushed(active?0x413454:0x121422,active?0x5e457e:0x252939,
                    [NSBezierPath bezierPathWithRect:NSMakeRect(0,0,w,h)]);
            fill(0,h-1,w,1,active?0xc2a4ff:0x5c576f);
            size=10;
        } else if (kind==4 || kind==5) {
            fill(0,0,w,h,kind==4?0x0b0f19:0x080d18);
            if (kind==5) fill(0,0,w,1,0xbba2ed);
            size=kind==4?12:MIN(14,h*.56);
        } else {
            fill(0,0,w,h,0x10121f);
            // Match the clipped corners of the menu controls. Category tabs
            // signal availability. Neutral controls have quieter chrome.
            bool category=kind==6;
            bool hover=state&4,flash=state&8;
            int top=disabled?0x1d202e:active?0x69404c:hover?0x394261:0x313449;
            int base=disabled?0x121622:active?0x331f31:hover?0x20263c:0x181c2d;
            int symbol=disabled?0x677388:active?0xffc19c:hover?0xf8f5ff:category?0x89e3ff:0xd3d9ee;
            accent=disabled?0x34394c:flash?0xffd05c:active?0xff946c:hover?0xc4aaff:category?0x78cee5:0x8589aa;
            CGFloat stroke=disabled?.68:active||hover||flash?1.:category?.60:.38;
            NSBezierPath *path=[NSBezierPath bezierPath];
            CGFloat cut=MIN(4.,MIN(w,h)*.17);
            [path moveToPoint:NSMakePoint(1,1)];
            [path lineToPoint:NSMakePoint(w-1-cut,1)];
            [path lineToPoint:NSMakePoint(w-1,1+cut)];
            [path lineToPoint:NSMakePoint(w-1,h-1)];
            [path lineToPoint:NSMakePoint(1+cut,h-1)];
            [path lineToPoint:NSMakePoint(1,h-1-cut)];
            [path closePath];
            brushed(base,top,path);
            [ink(accent,stroke) setStroke];path.lineWidth=.7;[path stroke];
            if (!disabled && (category || hover || active)) {
                CGFloat len=w*(active || flash?.65:.36);
                fill((w-len)/2,1,len,flash?2.2:active?1.8:1,accent);
            }
            // Template symbols track the actual commands assigned to each slot.
            NSImage *glyph=[NSImage imageWithSystemSymbolName:text accessibilityDescription:nil];
            if (glyph) {
                NSImageSymbolConfiguration *weight=[NSImageSymbolConfiguration configurationWithPointSize:17 weight:NSFontWeightSemibold];
                glyph=[glyph imageWithSymbolConfiguration:[weight configurationByApplyingConfiguration:
                    [NSImageSymbolConfiguration configurationWithPaletteColors:@[ink(symbol)]]]];
                CGFloat sizeLimit=category?18.:kind==2?16.:19.;
                CGFloat scale=MIN(MIN(w-8,sizeLimit*1.35)/glyph.size.width,MIN(h-7,sizeLimit)/glyph.size.height);
                NSSize dim=NSMakeSize(glyph.size.width*scale,glyph.size.height*scale);
                [glyph drawInRect:NSMakeRect((w-dim.width)*.5,(h-dim.height)*.5,dim.width,dim.height)];
            } else {
                [NSGraphicsContext restoreGraphicsState];
                return {};
            }
            text=@"";
        }
        if (text.length) {
            NSFont *font=[NSFont systemFontOfSize:size weight:kind?NSFontWeightSemibold:NSFontWeightBold];
            int fg=kind==4?0xffd889:kind==3?0xcbd3ea:disabled?0x9aa4b3:active?0xffe9d9:0xf4f5ff;
            if (kind==1) fg=disabled?0xadb4bf:mo_card::accent(state);
            if (kind==11) {
                fg=state==0?0xd3bdff:state==1?0xe1e6f6:state==2?0xff9b87:state==3?0xffd889:0x86ebc2;
                font=[NSFont monospacedDigitSystemFontOfSize:size weight:NSFontWeightSemibold];
            }
            NSDictionary *style=@{NSFontAttributeName:font,NSForegroundColorAttributeName:ink(fg)};
            NSSize span=[text sizeWithAttributes:style];
            CGFloat width=w-(kind==4?0:kind?3:18),ratio=MIN(1.,width/MAX(span.width,1.));
            NSAffineTransform *tr=[NSAffineTransform transform];
            [tr translateXBy:(w-span.width*ratio)*.5 yBy:(h-span.height)*.5-(down?1.:0.)];
            [tr scaleXBy:ratio yBy:1.]; [tr concat];
            [text drawAtPoint:NSZeroPoint withAttributes:style];
        }
        [NSGraphicsContext restoreGraphicsState];
        size_t bytes=size_t(pw)*ph*4;
        auto *copy=(unsigned char *)malloc(bytes);
        if (copy) memcpy(copy,rep.bitmapData,bytes);
        return {copy,pw,ph};
    }
}
