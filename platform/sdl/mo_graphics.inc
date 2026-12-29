// SPDX-License-Identifier: GPL-3.0-or-later
// Loaded before the launcher receives a cold Tailscale invitation. Resolution
// belongs to this Mac and never becomes part of the invitation or a save.
namespace mo_video {
static bool fullscreen=false;
static void (*save_mode)(bool)=nullptr;
static NSArray<NSString *> *keys() {
    return @[@"MO_GRAPHICS", @"MO_DISPLAY_MODE", @"MO_SIDEBAR_SCALE"];
}
static NSArray<NSArray<NSString *> *> *options() {
    return @[@[@"modern",@"classic",@"performance"], @[@"auto",@"compact",@"hd",@"qhd",@"classic"],
             @[@"auto",@"1",@"1.25",@"1.5",@"2"]];
}
static NSString *path() {
    const char *home = getenv("HOME");
    if (!home || !*home) return nil;
    return [@(home) stringByAppendingPathComponent:@"Library/Application Support/" @MO_PROFILE_DIR @"/Display.plist"];
}
static void load() {
    NSDictionary *saved = path() ? [NSDictionary dictionaryWithContentsOfFile:path()] : nil;
    for (NSUInteger i=0; i<keys().count; ++i) {
        NSString *key=keys()[i];
        id value=saved[key];
        if (![options()[i] containsObject:value]) value=options()[i].firstObject;
        setenv(key.UTF8String, [value UTF8String], 0);
    }
}
static void edit() {
    NSAlert *dialog=mo_alert(@"Graphics & Display",
        @"Higher resolutions show more terrain. Increase the sidebar size for larger build icons.");
    NSArray *titles=@[@"Graphics", @"Battlefield", @"Sidebar", @"Window mode"];
    NSArray<NSArray<NSString *> *> *choices=@[
        @[@"Modern  ·  HD battlefield + units", @"Classic  ·  Original pixels", @"Performance  ·  Metal, 1× units"],
        @[@"Automatic", @"720p  ·  Larger units", @"1080p  ·  More terrain",
          @"1440p  ·  Widest view", @"800 × 600  ·  Classic"],
        @[@"Automatic", @"100%", @"125%", @"150%", @"200%"],
        @[@"Windowed", @"Full Screen"]];
    NSView *view=[[NSView alloc] initWithFrame:NSMakeRect(0,0,366,177)];
    NSMutableArray<NSPopUpButton *> *menus=[NSMutableArray array];
    for (NSUInteger i=0;i<titles.count;++i) {
        CGFloat y=147-i*36;
        NSTextField *label=[NSTextField labelWithString:titles[i]];
        label.frame=NSMakeRect(1,y+4,97,20);
        label.font=[NSFont systemFontOfSize:13 weight:NSFontWeightMedium];
        [view addSubview:label];
        NSPopUpButton *menu=[[NSPopUpButton alloc] initWithFrame:NSMakeRect(100,y,266,28) pullsDown:NO];
        [menu addItemsWithTitles:choices[i]];
        menu.accessibilityLabel=titles[i];
        NSUInteger at=fullscreen ? 1 : 0;
        if (i<keys().count) {
            const char *value=getenv(keys()[i].UTF8String);
            at=value ? [options()[i] indexOfObject:@(value)] : NSNotFound;
        }
        [menu selectItemAtIndex:at==NSNotFound ? 0 : at];
        [view addSubview:menu];
        [menus addObject:menu];
    }
    NSTextField *note=[NSTextField wrappingLabelWithString:
        @"Press ⌘ Return to switch modes while playing. The game remembers your last window mode on this Mac."];
    note.font=[NSFont systemFontOfSize:11];
    note.textColor=NSColor.secondaryLabelColor;
    note.frame=NSMakeRect(1,0,360,31);
    [view addSubview:note];
    mo_brand(dialog,view);
    [dialog addButtonWithTitle:@"Save Settings"];
    [dialog addButtonWithTitle:@"Cancel"];
    if (mo_link::choose(dialog)!=NSAlertFirstButtonReturn) return;
    NSMutableDictionary *saved=[NSMutableDictionary dictionary];
    fullscreen=menus.lastObject.indexOfSelectedItem==1;
    if (save_mode) save_mode(fullscreen);
    for (NSUInteger i=0;i<keys().count;i++) {
        NSString *value=options()[i][menus[i].indexOfSelectedItem];
        saved[keys()[i]]=value;
        setenv(keys()[i].UTF8String,value.UTF8String,1);
    }
    NSString *file=path();
    if (!file || ![NSFileManager.defaultManager createDirectoryAtPath:file.stringByDeletingLastPathComponent
        withIntermediateDirectories:YES attributes:nil error:nil] || ![saved writeToFile:file atomically:YES])
        [mo_alert(@"Couldn’t save display settings", @"These settings will apply this time. Check the permissions for the game’s Application Support folder.") runModal];
}
}
extern "C" void mo_window_choice(bool full, void (*save)(bool)) {
    mo_video::fullscreen=full;
    mo_video::save_mode=save;
}
