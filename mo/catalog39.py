# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep the map picker cheap without caching user maps or network metadata."""


def integrate(change):
    unit = 'src/session.cpp'
    old = 'int percent = 0;\n\tint size;\n\tchar *head = 0;'
    change(unit, old, '''int percent = 0;
    const int fileSize=file.Size();
    if (fileSize<=0) return;
    char *basic=0;
    int size;
    char *head=0;''', 'measure each map once and retain the beginning of its settings section.')
    change(unit, 'percent += 5;\n\t\tsize = file.Size() * percent / 100;',
           '''percent = percent==0 ? 20 : percent>=50 ? 100 : percent*2;
        size = int((long long)fileSize * percent / 100);''',
           'grow the header probe geometrically when a large preview precedes the map settings.')
    change(unit, 'length = file.Size() * percent / 100;',
           'length = int((long long)fileSize * percent / 100);',
           'keep the exact tail search and avoid re-querying the file size.')
    old = r'''if (end > start) {
				break;
			}'''
    change(unit, old, r'''if (end && end > start) {
                // Only skip whole, unrelated sections. Keep the old parser
                // for custom maps with a token in the middle of a line.
                basic = start==head || start[-1]=='\n' ? start : head;
                break;
            }''', 'skip the preview payload on the way into the Basic section.')
    change(unit, 'BufferStraw straw(head, end - head);',
           'BufferStraw straw(basic, end - basic);',
           'parse the actual map fields and leave the original digest reader in charge of the tail.')
