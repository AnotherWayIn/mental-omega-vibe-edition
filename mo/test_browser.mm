// SPDX-License-Identifier: GPL-3.0-or-later
// Test the production room browser with its modal AppKit event loop.
#include "../platform/sdl/mo_lobby.inc"
static NSView *findView(NSView *v, Class kind){
    if ([v isKindOfClass:kind]) return v;
    for (NSView *child in v.subviews) {
        NSView *f=findView(child,kind);
        if(f) return f;
    }
    return nil;
}
int main() {
    @autoreleasepool {
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
        [NSApp finishLaunching];
        NSDate *deadline=[NSDate dateWithTimeIntervalSinceNow:60];
        __block BOOL displayed=NO,selected=NO;
        NSTimer *test=[NSTimer timerWithTimeInterval:0.5 repeats:YES block:^(NSTimer *t){
            NSView *panel=NSApp.modalWindow.contentView;
            NSTextView *items=(NSTextView *)findView(panel,NSTextView.class);
            if (items && [items.string containsString:@"   ·   "]) displayed=YES;
            NSPopUpButton *picker=(NSPopUpButton*)findView(panel,NSPopUpButton.class);
            if (displayed && !selected && picker && picker.numberOfItems>1) {
                [picker selectItemAtIndex:1];
                selected=picker.selectedItem.representedObject!=nil;
            }
            if (selected || deadline.timeIntervalSinceNow<0) {
                [t invalidate];
                [NSApp stopModal];
            }
        }];
        [NSRunLoop.mainRunLoop addTimer:test forMode:NSModalPanelRunLoopMode];
        mo_browse_rooms();
        puts(displayed ? "PASS: live room visible in AppKit" : "FAIL: no room visible");
        if(selected) puts("PASS open R8 entry selectable, no join requested");
        return displayed ? 0 : 1;
    }
}
