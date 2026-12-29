// SPDX-License-Identifier: GPL-3.0-or-later
// Offscreen AppKit test. Pass a local mission index to check all installed entries as well.
// clang++ -std=c++17 -fobjc-arc -framework AppKit -framework Foundation \
//   mo/vibe39/branding/mission_test.mm -o "$tmp/mission" && "$tmp/mission"
#define main legacy_dialog_test
#include "../../test_dialog.mm"
#undef main
#include <cassert>

static void search(MOMissionPicker *panel, NSString *query) {
    panel.search.stringValue=query;
    [NSNotificationCenter.defaultCenter postNotificationName:NSControlTextDidChangeNotification object:panel.search];
}
static void checkIndex(NSString *file,NSButton *start) {
    NSString *lines=[NSString stringWithContentsOfFile:file encoding:NSUTF8StringEncoding error:nil];
    assert(lines.length);
    MOMissionPicker *panel=[[MOMissionPicker alloc] initWithIndex:lines startButton:start];
    NSPopUpButton *menu=panel.missions;
    NSInteger row=0;
    for (NSString *line in [lines componentsSeparatedByCharactersInSet:NSCharacterSet.newlineCharacterSet]) {
        if (!line.length) continue;
        NSArray<NSString *> *fields=[line componentsSeparatedByString:@"\t"];
        assert(fields.count==2 && row<menu.numberOfItems);
        [menu selectItemAtIndex:row];
        assert([menu.selectedItem.representedObject isEqual:fields[0]]);
        assert([menu.selectedItem.title hasPrefix:fields[1]]);
        search(panel,fields[0]);
        assert(menu.enabled && [menu.selectedItem.representedObject isEqual:fields[0]]);
        search(panel,fields[1]);
        assert(menu.enabled && [menu.selectedItem.representedObject isEqual:fields[0]]);
        for (int level=0;level<3;++level) {
            [panel.level selectItemAtIndex:level];
            assert([panel applySelection]);
            assert(!strcmp(getenv("MO_MISSION_ID"),fields[0].UTF8String));
            assert(atoi(getenv("MO_DIFFICULTY"))==level);
        }
        search(panel,@"");
        assert(menu.indexOfSelectedItem==row);
        ++row;
    }
    assert(row>0 && row==menu.numberOfItems);
    printf("PASS %ld installed titles, IDs, order, filters and %ld difficulty selections\n",(long)row,(long)row*3);
}
int main(int argc,char **argv) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        NSButton *start=[NSButton buttonWithTitle:@"Start Mission" target:nil action:NULL];
        assert(argc==1 || argc==2);
        if (argc==2) checkIndex(@(argv[1]),start);
        NSString *index=@"t_1\tGold Group  ·  01   First Light\r\n"
                         "t_2\tGold Group  ·  02   Last Light\n"
                         "u1\tTeal Group  ·  01   Crossing\n"
                         "U2\tTeal Group  ·  01   Crossing\n"
                         "T_1\tDuplicate key\n\tNo ID\nempty\t  \n"
                         "bad/id\tInvalid\nbad\tthree\tcolumns\nbroken\n";
        MOMissionPicker *panel=[[MOMissionPicker alloc] initWithIndex:index startButton:start];
        NSPopUpButton *menu=panel.missions;
        assert(start.enabled && menu.numberOfItems==4 && panel.level.indexOfSelectedItem==1);
        assert([menu.selectedItem.representedObject isEqual:@"t_1"]);
        assert([menu.selectedItem.title hasSuffix:@"First Light"]);
        assert(panel.search.accessibilityLabel.length && menu.accessibilityLabel.length && panel.level.accessibilityLabel.length);
        assert(panel.search.nextKeyView==menu && menu.nextKeyView==panel.level && panel.level.nextKeyView==start);
        for (NSView *view in panel.subviews) {
            assert(NSContainsRect(panel.bounds,view.frame));
            for (NSView *other in panel.subviews)
                assert(view==other || !NSIntersectsRect(view.frame,other.frame));
        }
        assert([panel applySelection] && !strcmp(getenv("MO_DIFFICULTY"),"1"));
        [panel.level selectItemAtIndex:2];
        [menu selectItemAtIndex:1];
        search(panel,@"   gOlD     ");
        assert(menu.numberOfItems==2 && [menu.selectedItem.representedObject isEqual:@"t_2"]);
        search(panel,@"   TeAL   cROSSing  ");
        assert(menu.numberOfItems==2 && ![menu.itemArray[0].title isEqual:menu.itemArray[1].title]);
        [menu selectItemAtIndex:1];
        assert([menu sendAction:menu.action to:menu.target]);
        search(panel,@"\n ");
        assert(menu.numberOfItems==4 && [menu.selectedItem.representedObject isEqual:@"U2"]);
        assert([panel applySelection] && !strcmp(getenv("MO_MISSION_ID"),"U2") && !strcmp(getenv("MO_DIFFICULTY"),"2"));
        search(panel,@"missing");
        assert(!menu.enabled && !start.enabled && panel.status.stringValue.length && ![panel applySelection]);
        assert(panel.status.intrinsicContentSize.width<=panel.status.frame.size.width);
        assert(!strcmp(getenv("MO_MISSION_ID"),"U2"));
        search(panel,@"teal");
        assert(start.enabled && menu.enabled && menu.numberOfItems==2 && [menu.selectedItem.representedObject isEqual:@"U2"]);
        search(panel,@"T_2");
        assert(menu.numberOfItems==1 && [menu.selectedItem.representedObject isEqual:@"t_2"]);
        search(panel,@"FIRSTlight");
        [panel.level selectItemAtIndex:0];
        assert([panel applySelection] && !strcmp(getenv("MO_MISSION_ID"),"t_1") && !strcmp(getenv("MO_DIFFICULTY"),"0"));
        panel=[[MOMissionPicker alloc] initWithIndex:nil startButton:start];
        assert(!start.enabled && ![panel applySelection]);
        puts("PASS mission search, order, IDs, duplicate titles, accessibility, no results, recovery and all difficulties");
    }
}
