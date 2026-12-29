# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep the save list usable after a load or delete fails."""


def integrate(change):
    source = 'src/loaddlg.cpp'
    change(source,
           'ShowWindow(dialog, SW_HIDE);\n' + '\t' * 10 + 'State = STATE_PENDING;',
           'UI::FocusOnWindow(dialog);\n' + '\t' * 10 + 'State = STATE_PENDING;',
           'leave the load dialog visible and focused after dismissing a failed load.')
    change(source,
           '''Delete_File(entry->Filename);
								ListBox_DeleteString(list, row);
								ListBox_SetCurSel(list, 0);
								if (ListBox_GetCount(list) > 0) {
									State = STATE_PENDING;
								}''',
           '''if (!Delete_File(entry->Filename)) {
									WWMessageBox().Process(L"Could not delete this saved game.",
										StringTable::LoadString("TXT_OK", NULL, "LoadDlg.CPP", __LINE__), NULL, NULL);
									UI::FocusOnWindow(dialog);
									State = STATE_PENDING;
								} else {
									ListBox_DeleteString(list, row);
									if (ListBox_GetCount(list) > 0) {
										ListBox_SetCurSel(list, 0);
										State = STATE_PENDING;
									}
								}''',
           'only remove a save row after successful deletion and report failures without changing selection.')
