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
        assert([NSFileManager.defaultManager removeItemAtPath:root error:nil]);
        puts("PASS fresh and invalid preferences default to Modern, explicit selections survive");
    }
}
