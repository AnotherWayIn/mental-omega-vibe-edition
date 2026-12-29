// SPDX-License-Identifier: GPL-3.0-or-later
// Only the invitation reader runs. Supply responses to offscreen alerts without
// opening a tunnel, running an app, reading a clipboard or launching a session.
#define main legacy_panel_main
#include "../../test_dialog.mm"
#undef main
#include <cassert>

static NSTextField *editor(NSAlert *dialog) {
    assert(!dialog.window.visible);
    assert([dialog.buttons.firstObject.title isEqual:@"Review Invite"]);
    assert([dialog.buttons.lastObject.title isEqual:@"Back"]);
    NSTextField *field=(NSTextField *)findControl(dialog.accessoryView,NSTextField.class,nil);
    assert(field.editable && field.accessibilityLabel.length);
    assert([field.placeholderString containsString:@"mo-native://"] &&
           [field.placeholderString containsString:@"mo-native-public://"]);
    return field;
}
int main() {
    @autoreleasepool {
        [NSApplication sharedApplication];
        using namespace mo_link;
        // An invitation must use only its supplied address and a fresh session.
        // These are synthetic peers. No local interface or saved player is read.
        NSString *key=new_key(),*nextKey=new_key();
        assert(key_valid(key.UTF8String) && key_valid(nextKey.UTF8String) && ![key isEqual:nextKey]);
        in_addr address{},remote{};
        assert(inet_pton(AF_INET,"100.64.0.26",&address)==1);
        NSString *fallback=nil,*parsedKey=nil;
        assert(parse(make(address,key),remote,&parsedKey,&fallback));
        assert(remote.s_addr==address.s_addr && [fallback isEqual:@"MacHost"] && [key isEqual:parsedKey]);
        in_addr second{};
        assert(inet_pton(AF_INET,"100.64.0.27",&second)==1);
        assert(parse(make(second,nextKey),remote,&parsedKey,&fallback));
        assert(remote.s_addr==second.s_addr && [fallback isEqual:@"MacHost"] && [nextKey isEqual:parsedKey]);
        assert(![parsedKey isEqual:key]);
        NSString *own=make(address,key,@"Host A");
        NSString *other=[own stringByReplacingOccurrencesOfString:@MO_LAUNCH_SCHEME @":"
            withString:[own hasPrefix:@"mo-native:"] ? @"mo-native-public:" : @"mo-native:"];
        assert(![own isEqual:other]);
        NSString *invalid=[other stringByAppendingString:@"?trailing"];
        for (NSString *valid in @[own,other]) {
            NSString *secret=nil,*name=nil;
            int prompts=0;
            bool accepted=read_invite(nil,remote,&secret,&name,[&](NSAlert *dialog) {
                NSTextField *field=editor(dialog);
                if (++prompts==1) {
                    assert(!field.stringValue.length);
                    field.stringValue=invalid;
                } else {
                    assert(prompts==2 && [field.stringValue isEqual:invalid]);
                    assert([dialog.informativeText containsString:@"Edit"] && ![dialog.informativeText containsString:key]);
                    field.stringValue=[NSString stringWithFormat:@" %@\n",valid];
                }
                return NSAlertFirstButtonReturn;
            });
            assert(accepted && prompts==2 && [secret isEqual:key] && [name isEqual:@"Host A"]);
            assert(remote.s_addr==address.s_addr);
            // Valid external links advance directly to the existing confirmation.
            assert(read_invite(valid,remote,&secret,&name,[](NSAlert *) {
                assert(false); return NSAlertFirstButtonReturn;
            }));
        }
        NSString *secret=nil,*name=nil;
        int attempts=0;
        bool accepted=read_invite(nil,remote,&secret,&name,[&](NSAlert *dialog) {
            NSTextField *field=editor(dialog);
            if (++attempts==1) {field.stringValue=@"incomplete"; return NSAlertFirstButtonReturn;}
            assert(attempts==2 && [field.stringValue isEqual:@"incomplete"]);
            return NSAlertSecondButtonReturn;
        });
        assert(!accepted && attempts==2 && !secret && !name);
        for (bool retry : {false,true}) {
            int prompts=0;
            accepted=read_invite(invalid,remote,&secret,&name,[&](NSAlert *dialog) {
                if (++prompts==1) {
                    assert([dialog.messageText isEqual:@"Check the link"] && !dialog.accessoryView);
                    assert(![dialog.informativeText containsString:key] && [dialog.buttons.firstObject.title isEqual:@"Back"]);
                    return retry ? NSAlertSecondButtonReturn : NSAlertFirstButtonReturn;
                }
                assert(retry && prompts==2);
                NSTextField *field=editor(dialog);
                assert(!field.stringValue.length);
                field.stringValue=other;
                return NSAlertFirstButtonReturn;
            });
            assert(accepted==retry && prompts==(retry ? 2 : 1));
        }
        for (NSString *bad in @[@"",[own stringByReplacingOccurrencesOfString:@MO_EDITION_VERSION withString:@"0"],
                                make(address,@"short"),[own stringByAppendingString:@"/extra"]]) {
            assert(!read_invite(bad,remote,&secret,&name,[](NSAlert *dialog) {
                assert(!dialog.accessoryView); return NSModalResponseAbort;
            }));
        }
        assert([connection_timeout(true).informativeText containsString:@"five minutes"]);
        assert([connection_timeout(true).informativeText containsString:@"Host Game"]);
        assert([connection_timeout(false).informativeText containsString:@"30 seconds"]);
        assert([connection_timeout(false).informativeText containsString:@"same link"]);
        puts("PASS invitation correction, cancel, both link schemes, safe external handling and role-specific timeouts");
    }
}
