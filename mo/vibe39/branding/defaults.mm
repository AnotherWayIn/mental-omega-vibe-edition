// SPDX-License-Identifier: GPL-3.0-or-later
// Run the production launcher settings reader in a dedicated, empty HOME.
#define main legacy_dialog_test
#include "../../test_dialog.mm"
#undef main
#include <cassert>
#include <cstdlib>

static void readProfile(NSString *expected) {
    for (NSString *key in mo_video::keys()) unsetenv(key.UTF8String);
    mo_video::load();
    assert([@(getenv("MO_GRAPHICS")) isEqual:expected]);
    assert(!strcmp(getenv("MO_DISPLAY_MODE"),"auto"));
    assert(!strcmp(getenv("MO_SIDEBAR_SCALE"),"auto"));
}

static NSPopUpButton *control(NSAlert *dialog, NSString *title) {
    NSView *holder=dialog.accessoryView;
    NSView *panel=[holder isKindOfClass:MODisplayPanel.class] ? holder : holder.subviews.lastObject;
    for (NSView *view in panel.subviews) {
        if (![view isKindOfClass:NSPopUpButton.class]) continue;
        NSPopUpButton *item=(NSPopUpButton *)view;
        if ([item.accessibilityLabel isEqual:title]) return item;
    }
    assert(false);
}
static void selectItem(NSPopUpButton *menu, NSInteger index) {
    [menu selectItemAtIndex:index];
    assert([menu sendAction:menu.action to:menu.target]);
}
static void checkChoices(NSString *file) {
    NSFileManager *files=NSFileManager.defaultManager;
    NSDictionary *initial=@{@"MO_GRAPHICS":@"modern",@"MO_DISPLAY_MODE":@"hd",@"MO_SIDEBAR_SCALE":@"1.5"};
    assert([initial writeToFile:file atomically:YES]);
    for (NSString *key in mo_video::keys()) setenv(key.UTF8String,"invalid",1);
    mo_video::load();
    assert([mo_video::summary() containsString:@"Modern HD"] && [mo_video::summary() containsString:@"Windowed"]);
    assert(!strcmp(getenv("MO_SIDEBAR_SCALE"),"1.5"));
    auto change=[](NSAlert *dialog) {
        assert(!dialog.window.visible);
        auto *resolution=control(dialog,@"Battlefield");
        auto *sidebar=control(dialog,@"Sidebar");
        assert(sidebar.enabled && [sidebar.title isEqual:@"150%"]);
        assert([control(dialog,@"Graphics").title hasPrefix:@"Modern"]);
        selectItem(resolution,4);
        assert(!sidebar.enabled && [sidebar.title isEqual:@"100%"]);
        assert([control(dialog,@"Graphics").title hasPrefix:@"Modern"]);
        selectItem(resolution,2);
        assert(sidebar.enabled && [sidebar.title isEqual:@"150%"]);
        [sidebar selectItemAtIndex:4];
        selectItem(resolution,4);
        [control(dialog,@"Graphics") selectItemAtIndex:1];
        [control(dialog,@"Window mode") selectItemAtIndex:1];
    };
    mo_video::editUsing([&](NSAlert *dialog) {change(dialog);return NSAlertSecondButtonReturn;});
    assert([[NSDictionary dictionaryWithContentsOfFile:file] isEqual:initial]);
    assert(!strcmp(getenv("MO_GRAPHICS"),"modern") && !mo_video::fullscreen);
    mo_video::editUsing([&](NSAlert *dialog) {change(dialog);return NSAlertFirstButtonReturn;});
    assert([mo_video::summary() containsString:@"Classic"] && [mo_video::summary() containsString:@"Full Screen"]);
    assert([files fileExistsAtPath:file]);
    for (NSString *key in mo_video::keys()) unsetenv(key.UTF8String);
    mo_video::load();
    assert(!strcmp(getenv("MO_DISPLAY_MODE"),"classic") && !strcmp(getenv("MO_SIDEBAR_SCALE"),"2"));
    mo_video::editUsing([](NSAlert *dialog) {
        auto *sidebar=control(dialog,@"Sidebar");
        assert(!sidebar.enabled && [sidebar.title isEqual:@"100%"]);
        selectItem(control(dialog,@"Battlefield"),0);
        assert(sidebar.enabled && [sidebar.title isEqual:@"200%"]);
        [control(dialog,@"Graphics") selectItemAtIndex:2];
        return NSAlertFirstButtonReturn;
    });
    assert([mo_video::summary() containsString:@"Performance"]);
    setenv("MO_GRAPHICS","modern",1);
    mo_video::load();
    assert([mo_video::summary() containsString:@"Modern HD"]);
}
int main() {
    @autoreleasepool {
        char path[] = "sprite-default-XXXXXX";
        assert(mkdtemp(path));
        NSString *root = [NSFileManager.defaultManager.currentDirectoryPath stringByAppendingPathComponent:@(path)];
        assert(!setenv("HOME",root.fileSystemRepresentation,1));
        NSString *file = mo_video::path();
        assert([file hasPrefix:[root stringByAppendingString:@"/Library/Application Support/"]]);
        assert(![NSFileManager.defaultManager fileExistsAtPath:file]);
        readProfile(@"modern");
        assert([NSFileManager.defaultManager createDirectoryAtPath:file.stringByDeletingLastPathComponent
                                      withIntermediateDirectories:YES attributes:nil error:nil]);
        for (NSString *choice in @[@"classic", @"performance", @"modern", @"invalid"]) {
            NSDictionary *dict = @{@"MO_GRAPHICS":choice,@"MO_DISPLAY_MODE":@"bogus"};
            assert([dict writeToFile:file atomically:YES]);
            readProfile([choice isEqual:@"invalid"] ? @"modern" : choice);
            assert([[NSDictionary dictionaryWithContentsOfFile:file] isEqual:dict]);
        }
        [NSApplication sharedApplication];
        checkChoices(file);
        assert([NSFileManager.defaultManager removeItemAtPath:root error:nil]);
        puts("PASS fresh and invalid preferences default to Modern, art, resolution and sidebar choices survive Save, Cancel and reload");
    }
}
