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
        const char *override=getenv(key.UTF8String);
        if (override && [options()[i] containsObject:@(override)]) continue;
        id value=saved[key];
        if (![options()[i] containsObject:value]) value=options()[i].firstObject;
        setenv(key.UTF8String, [value UTF8String], 1);
    }
}
static NSString *summary() {
    const char *mode=getenv("MO_GRAPHICS");
    NSString *graphics=mode && !strcmp(mode,"classic") ? @"Classic" :
                       mode && !strcmp(mode,"performance") ? @"Performance" : @"Modern HD";
    return [NSString stringWithFormat:@"3.3.6   ·   Apple Silicon\n%@   ·   %@",graphics,
        fullscreen ? @"Full Screen" : @"Windowed"];
}
}

// The 800 × 600 surface has room for a 100% sidebar only. Remember the
// preferred size separately so leaving this mode restores it immediately.
@interface MODisplayPanel : NSView
@property(nonatomic,weak) NSPopUpButton *sidebar;
@property(nonatomic) NSInteger preferredScale;
-(void)resolutionChanged:(NSPopUpButton *)resolution;
-(NSInteger)scaleToSave;
@end
@implementation MODisplayPanel
-(void)resolutionChanged:(NSPopUpButton *)resolution {
    BOOL fixed=[mo_video::options()[1][resolution.indexOfSelectedItem] isEqual:@"classic"];
    NSPopUpButton *sidebar=self.sidebar;
    if (fixed && sidebar.enabled) {
        self.preferredScale=sidebar.indexOfSelectedItem;
        [sidebar selectItemAtIndex:[mo_video::options()[2] indexOfObject:@"1"]];
        sidebar.enabled=NO;
        sidebar.toolTip=@"At 800 × 600 the sidebar stays at 100%. Choose a larger battlefield to change it.";
    } else if (!fixed && !sidebar.enabled) {
        sidebar.enabled=YES;
        [sidebar selectItemAtIndex:self.preferredScale];
        sidebar.toolTip=nil;
    }
}
-(NSInteger)scaleToSave {
    return self.sidebar.enabled ? self.sidebar.indexOfSelectedItem : self.preferredScale;
}
@end

namespace mo_video {
template<class Choose>
static void editUsing(Choose choose) {
    NSAlert *dialog=mo_alert(@"Graphics & Display",
        @"Modern uses updated sprites. Classic keeps the original art. Higher resolutions show more terrain.");
    NSArray *titles=@[@"Graphics", @"Battlefield", @"Sidebar", @"Window mode"];
    NSArray<NSArray<NSString *> *> *choices=@[
        @[@"Modern  ·  HD artwork", @"Classic  ·  Original artwork", @"Performance  ·  Metal, 1× units"],
        @[@"Automatic", @"720p  ·  Larger units", @"1080p  ·  More terrain",
          @"1440p  ·  Widest view", @"800 × 600  ·  100% sidebar"],
        @[@"Automatic", @"100%", @"125%", @"150%", @"200%"],
        @[@"Windowed", @"Full Screen"]];
    MODisplayPanel *view=[[MODisplayPanel alloc] initWithFrame:NSMakeRect(0,0,366,177)];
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
    view.sidebar=menus[2];
    menus[1].target=view;
    menus[1].action=@selector(resolutionChanged:);
    [view resolutionChanged:menus[1]];
    NSTextField *note=[NSTextField wrappingLabelWithString:
        @"Press ⌘ Return to switch between windowed and full screen. This Mac remembers your choice."];
    note.font=[NSFont systemFontOfSize:11];
    note.textColor=NSColor.secondaryLabelColor;
    note.frame=NSMakeRect(1,0,360,31);
    [view addSubview:note];
    mo_brand(dialog,view);
    [dialog addButtonWithTitle:@"Save Settings"];
    [dialog addButtonWithTitle:@"Cancel"];
    if (choose(dialog)!=NSAlertFirstButtonReturn) return;
    NSMutableDictionary *saved=[NSMutableDictionary dictionary];
    fullscreen=menus.lastObject.indexOfSelectedItem==1;
    if (save_mode) save_mode(fullscreen);
    for (NSUInteger i=0;i<keys().count;i++) {
        NSInteger selected=i==2 ? [view scaleToSave] : menus[i].indexOfSelectedItem;
        NSString *value=options()[i][selected];
        saved[keys()[i]]=value;
        setenv(keys()[i].UTF8String,value.UTF8String,1);
    }
    NSString *file=path();
    if (!file || ![NSFileManager.defaultManager createDirectoryAtPath:file.stringByDeletingLastPathComponent
        withIntermediateDirectories:YES attributes:nil error:nil] || ![saved writeToFile:file atomically:YES])
        [mo_alert(@"Couldn’t save display settings", @"These settings will apply this time. Check the permissions for the game’s Application Support folder.") runModal];
}
static void edit() { editUsing([](NSAlert *dialog) {return mo_link::choose(dialog);}); }
}
extern "C" void mo_window_choice(bool full, void (*save)(bool)) {
    mo_video::fullscreen=full;
    mo_video::save_mode=save;
}
