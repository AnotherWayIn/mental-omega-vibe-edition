// SPDX-License-Identifier: GPL-3.0-or-later
// The index supplies the complete title, including the campaign or faction.
// Keep its order and identity even when two missions have the same title.
@interface MOMissionPicker : NSView <NSSearchFieldDelegate>
@property(nonatomic,readonly) NSSearchField *search;
@property(nonatomic,readonly) NSPopUpButton *missions, *level;
@property(nonatomic,readonly) NSTextField *status;
-(instancetype)initWithIndex:(NSString *)lines startButton:(NSButton *)start;
-(BOOL)applySelection;
@end

@implementation MOMissionPicker {
    NSArray<NSMenuItem *> *_entries;
    __weak NSButton *_start;
    NSString *_selection;
}
-(instancetype)initWithIndex:(NSString *)lines startButton:(NSButton *)start {
    if (!(self=[super initWithFrame:NSMakeRect(0,0,460,106)])) return nil;
    _start=start;
    NSMutableArray<NSMenuItem *> *entries=[NSMutableArray array];
    NSMutableSet *seen=[NSMutableSet set];
    NSCountedSet *titles=[NSCountedSet set];
    NSCharacterSet *space=NSCharacterSet.whitespaceAndNewlineCharacterSet;
    NSCharacterSet *invalid=[NSCharacterSet characterSetWithCharactersInString:
        @"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_"].invertedSet;
    for (NSString *line in [lines componentsSeparatedByString:@"\n"]) {
        NSArray<NSString *> *parts=[line componentsSeparatedByString:@"\t"];
        if (parts.count!=2) continue;
        NSString *key=[parts[0] stringByTrimmingCharactersInSet:space];
        NSString *title=[parts[1] stringByTrimmingCharactersInSet:space];
        if (!key.length || !title.length || [key rangeOfCharacterFromSet:invalid].location!=NSNotFound ||
            [seen containsObject:key.lowercaseString]) continue;
        [seen addObject:key.lowercaseString];
        [titles addObject:title];
        NSMenuItem *entry=[[NSMenuItem alloc] initWithTitle:title action:NULL keyEquivalent:@""];
        entry.representedObject=key;
        [entries addObject:entry];
    }
    for (NSMenuItem *entry in entries)
        if ([titles countForObject:entry.title]>1)
            entry.title=[NSString stringWithFormat:@"%@  ·  %@",entry.title,entry.representedObject];
    _entries=entries;
    _search=[[NSSearchField alloc] initWithFrame:NSMakeRect(0,79,460,26)];
    _search.placeholderString=@"Search by title, faction or ID";
    _search.accessibilityLabel=@"Search missions by title, faction or ID";
    _search.delegate=self;
    [self addSubview:_search];
    _missions=[[NSPopUpButton alloc] initWithFrame:NSMakeRect(76,39,384,28) pullsDown:NO];
    _missions.target=self;
    _missions.action=@selector(selected:);
    _missions.lineBreakMode=NSLineBreakByTruncatingMiddle;
    _level=[[NSPopUpButton alloc] initWithFrame:NSMakeRect(76,1,130,28) pullsDown:NO];
    [_level addItemsWithTitles:@[@"Easy",@"Normal",@"Hard"]];
    [_level selectItemAtIndex:1];
    _search.nextKeyView=_missions;
    _missions.nextKeyView=_level;
    _level.nextKeyView=start;
    for (NSPopUpButton *menu in @[_missions,_level]) {
        menu.accessibilityLabel=menu==_missions ? @"Mission" : @"Difficulty";
        NSTextField *label=[NSTextField labelWithString:menu.accessibilityLabel];
        label.frame=NSMakeRect(1,menu.frame.origin.y+4,74,20);
        [self addSubview:label];
        [self addSubview:menu];
    }
    _status=[NSTextField labelWithString:@""];
    _status.frame=NSMakeRect(211,5,247,20);
    _status.alignment=NSTextAlignmentRight;
    _status.font=[NSFont systemFontOfSize:12];
    _status.textColor=NSColor.secondaryLabelColor;
    [self addSubview:_status];
    [self filter];
    return self;
}
-(void)selected:(id)sender {
    NSMenuItem *item=_missions.selectedItem;
    if (item.representedObject) _selection=item.representedObject;
    _missions.toolTip=item.title;
    _status.stringValue=item.representedObject ?
        [NSString stringWithFormat:@"%ld of %lu  ·  ID %@",(long)_missions.numberOfItems,
            (unsigned long)_entries.count,_selection] : @"Clear the search to see all missions.";
}
-(void)filter {
    // Keep the last selection through an empty result. A popup's convenience
    // addItemWithTitle: can discard titles it already contains, so add by item.
    NSCharacterSet *space=NSCharacterSet.whitespaceAndNewlineCharacterSet;
    NSArray *words=[_search.stringValue componentsSeparatedByCharactersInSet:space];
    NSString *joined=[words componentsJoinedByString:@""];
    NSString *current=_missions.selectedItem.representedObject ?: _selection;
    [_missions removeAllItems];
    for (NSMenuItem *entry in _entries) {
        NSString *text=[NSString stringWithFormat:@"%@ %@",entry.title,entry.representedObject];
        NSString *compact=[[text componentsSeparatedByCharactersInSet:space] componentsJoinedByString:@""];
        if (joined.length && ![compact localizedCaseInsensitiveContainsString:joined]) {
            BOOL matches=YES;
            for (NSString *word in words)
                if (word.length && ![text localizedCaseInsensitiveContainsString:word]) { matches=NO; break; }
            if (!matches) continue;
        }
        [_missions.menu addItem:entry];
    }
    BOOL found=_missions.numberOfItems>0;
    if (found) {
        NSInteger index=current ? [_missions indexOfItemWithRepresentedObject:current] : -1;
        [_missions selectItemAtIndex:index<0 || index>=_missions.numberOfItems ? 0 : index];
    } else [_missions addItemWithTitle:@"No matching missions"];
    _missions.enabled=found;
    _start.enabled=found;
    [self selected:nil];
}
-(void)controlTextDidChange:(NSNotification *)note { [self filter]; }
-(BOOL)applySelection {
    NSString *entry=_missions.selectedItem.representedObject;
    if (!entry.length || !_missions.enabled) return NO;
    setenv("MO_MISSION_ID",entry.UTF8String,1);
    setenv("MO_DIFFICULTY",_level.indexOfSelectedItem==0 ? "0" : _level.indexOfSelectedItem==2 ? "2" : "1",1);
    return YES;
}
@end

static bool mo_mission() {
    NSString *path=[NSBundle.mainBundle pathForResource:@"Missions" ofType:@"tsv" inDirectory:@"Game"];
    NSString *lines=path ? [NSString stringWithContentsOfFile:path encoding:NSUTF8StringEncoding error:nil] : nil;
    NSAlert *choose=mo_alert(@"Choose a mission", @"Choose a mission and difficulty. Campaigns are experimental. Objectives, triggers and saves can still fail.");
    NSButton *start=[choose addButtonWithTitle:@"Start Mission"];
    [choose addButtonWithTitle:@"Back"].keyEquivalent=@"\033";
    MOMissionPicker *panel=[[MOMissionPicker alloc] initWithIndex:lines startButton:start];
    if (!start.enabled) {
        [mo_alert(@"Mission list unavailable", @"The Game folder has no readable mission index.") runModal];
        return false;
    }
    mo_brand(choose,panel);
    choose.window.initialFirstResponder=panel.search;
    return [choose runModal]==NSAlertFirstButtonReturn && [panel applySelection];
}
