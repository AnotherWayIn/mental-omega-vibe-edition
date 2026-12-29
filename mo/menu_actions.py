# SPDX-License-Identifier: GPL-3.0-or-later
"""Native menu behavior for the bundled Mental Omega data."""
def integrate(change):
    change('src/ownrdraw.cpp', 'if (pt.x < 18 && pt.y < 18) {',
           '''RECT bounds;
        GetClientRect(window, &bounds);
        if (IsWindowEnabled(window) && pt.x >= 0 && pt.x < bounds.right && pt.y >= 0 && pt.y < bounds.bottom) {''',
           'let players click the entire checkbox including its label.')
    change('src/init.cpp', 'if (SendMessage(list, LB_SETCURSEL, DAT_00825C80, 0) == -1) {',
           '''if (DAT_00825C80 < 0 || DAT_00825C80 >= SendMessage(list, LB_GETCOUNT, 0, 0) ||
                    SendMessage(list, LB_SETCURSEL, DAT_00825C80, 0) == -1) {''',
           'select a movie before the first Play click, even with no previous selection.')
    change('src/init.cpp', 'Play_Movie("RENEGADE.BIK", THEME_NONE, 1, 1, 1, 0);',
           'Play_Movie("RCKVID.BIK", THEME_NONE, 1, 1, 1, 1);',
           'show the bundled battlefield montage for Sneak Peeks.')
    change('src/init.cpp', 'if (CD().Force_Available((DiskID)movie->DiskRequired)) {',
           '''if (movie == MovieUnlockableInfo::Common) {
                            Play_Movie("AAAINT.BIK", THEME_NONE, 1, 1, 1, 1);
                            Darken_Surface(NULL, true);
                        } else if (CD().Force_Available((DiskID)movie->DiskRequired)) {''',
           'play the bundled Mental Omega introduction for the common intro entry.')
