// SPDX-License-Identifier: GPL-3.0-or-later
// Exercise the same AppKit launch path and SDL delegate as the game, using a
// disposable Mac probe, isolated pasteboard and loopback-only handshake.
#include <SDL3/SDL.h>
#define main dialog_tests
#define MO_LOCAL_PANEL_TEST
#include "test_dialog.mm"
#undef main
#include <cassert>
using namespace mo_link;
static void writeStatus(const char *message) {
    NSString *path=[NSBundle.mainBundle.bundlePath.stringByDeletingLastPathComponent stringByAppendingPathComponent:@"progress"];
    FILE *f=fopen(path.fileSystemRepresentation,"a");
    assert(f);
    fprintf(f,"%s\n",message);
    fclose(f);
}
static BOOL label(NSView *view,NSString *text) {
    if ([view isKindOfClass:NSTextField.class] && [[(NSTextField *)view stringValue] containsString:text]) return YES;
    for (NSView *child in view.subviews) if (label(child,text)) return YES;
    return NO;
}
int main() {
    @autoreleasepool {
        alarm(28);
        mo_prepare_invitations();
        assert(SDL_Init(SDL_INIT_VIDEO|SDL_INIT_EVENTS));
        writeStatus("SDL started");
        in_addr loop{htonl(INADDR_LOOPBACK)};
        __block Channel host;
        assert(host.open(loop,8054,true));
        __block int stage=0;
        __block bool authorized=false,confirmed=false;
        static const char *fakeKey="1234567890abcdef1234567890abcdef";
        __block NSWindow *prev=nil;
        NSTimer *events=[NSTimer timerWithTimeInterval:0.055 repeats:YES block:^(NSTimer *timer){
            NSView *view=NSApp.modalWindow.contentView;
            if (!view) return;
            if (prev!=NSApp.modalWindow) {
                prev=NSApp.modalWindow;
                writeStatus("Panel visible");
            }
            char message=host.read(fakeKey);
            if (message) assert(authorized);
            if (message=='J') host.send('A',fakeKey);
            if (message=='C') confirmed=true;
            NSButton *join=(NSButton *)findControl(view,NSButton.class,@"Join Game");
            if (join && stage==0) {
                assert(label(view,@"Host") && label(view,@"100.64.0.25") && label(view,@MO_EDITION_VERSION));
                assert(!label(view,@(fakeKey)));
                assert(!getenv("MO_TAILSCALE_PAIR"));
                stage=1;
                [(NSButton *)findControl(view,NSButton.class,@"Cancel") performClick:nil];
                writeStatus("PASS cold URL reached host, address, version and Cancel without a packet");
            } else if (stage==1 && findControl(view,NSButton.class,@"Tailscale…")) {
                stage=2;
                writeStatus("Ready for warm URL");
            } else if (stage==2 && join) {
                assert(label(view,@"Guest C") && label(view,@"100.64.0.25") && label(view,@MO_EDITION_VERSION));
                assert(!getenv("MO_TAILSCALE_PAIR") && !host.peer.sin_port);
                stage=3;
                authorized=true;
                [join performClick:nil];
                writeStatus("PASS warm URL reached guest confirmation");
            } else if (stage==3 && findControl(view,NSButton.class,@"Open Game")) {
                stage=4;
                [(NSButton *)findControl(view,NSButton.class,@"Open Game") performClick:nil];
            } else if (stage==0 && findControl(view,NSButton.class,@"Tailscale…")) {
                writeStatus("Launcher waiting for cold URL");
            } else if (label(view,@"Check the link")) {
                writeStatus("Invalid URL");
                exit(9);
            }
        }];
        [NSRunLoop.mainRunLoop addTimer:events forMode:NSModalPanelRunLoopMode];
        assert(mo_native_session());
        [events invalidate];
        assert(stage==4 && confirmed);
        assert(!strcmp(getenv("MO_TAILSCALE_KEY"),fakeKey));
        assert(!strcmp(getenv("MO_TAILSCALE_PAIR"),"127.0.0.1:127.0.0.1:8055:8054"));
        assert(!strcmp(getenv("MO_NATIVE_ROLE"),"guest"));
        SDL_Quit();
        writeStatus("PASS confirmed after UDP exchange, correct peer and role");
    }
}
