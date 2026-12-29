# SPDX-License-Identifier: GPL-3.0-or-later
"""Compile the load/delete branches against synthetic dialog and save entries.

Run with no argument for the generator, or pass generated/units/loaddlg.cpp.
"""
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from save_dialog39 import integrate


def patched_source():
    source = (HERE.parents[1] / 'vendor/ra2-decomp/src/loaddlg.cpp').read_text(encoding='latin1')

    def apply(file, old, new, why):
        nonlocal source
        if file != 'src/loaddlg.cpp' or source.count(old) != 1:
            raise ValueError(why)
        source = source.replace(old, new)

    integrate(apply)
    return source


def branches(source):
    start = source.index('ShowWindow(dialog, SW_HIDE);', source.index('if (!CD::Force_Available())'))
    load = source[start:source.index('\n' + '\t' * 8 + '}', start)]
    start = source.index('if (!WWMessageBox().Process(buffer,', source.index('HWND deletelist'))
    delete = source[start:source.index('if (frame != 0)', start)]
    return load, delete


FIXTURE = r"""
#include <cstdio>
#include <cstdlib>
#include <cstring>
#define CHECK(expr) do { if (!(expr)) { fprintf(stderr, "line %d failed %s\n", __LINE__, #expr); exit(1); } } while (0)

constexpr int dialog = 1, list = 2, SW_HIDE = 0, SW_SHOW = 1, STATE_PENDING = -1;
struct Entry { const char *Filename; } save = {"Slot2.SAV"}, *entry = &save;
int State, row = 1, remaining = 2, errors, deleteCalls;
bool visible = true, focused = true, cursor = true, succeed = false, cancel = false;
const wchar_t buffer[] = L"Delete?";

namespace UI { void FocusOnWindow(int id) { CHECK(id == dialog && visible); focused = true; } }
namespace StringTable { const wchar_t *LoadString(const char *, void *, const char *, int) { return L"text"; } }
struct WWMessageBox {
    int Process(const wchar_t *msg, const wchar_t *ok, const wchar_t *, const wchar_t *) {
        CHECK(visible && cursor && msg && *msg && ok && *ok);
        if (msg == buffer) return cancel;
        focused = false;
        ++errors;
        return 0;
    }
};
struct Mouse { void Hide_Mouse() { cursor = false; } void Show_Mouse() { cursor = true; } } mouse, *MouseCursor = &mouse;
void ShowWindow(int id, int mode) { CHECK(id == dialog); visible = mode == SW_SHOW; }
bool Load_File(const char *name) { CHECK(!visible && !cursor && !strcmp(name, save.Filename)); return succeed; }
bool Delete_File(const char *name) { CHECK(!strcmp(name, save.Filename)); ++deleteCalls; return succeed; }
int ListBox_GetCount(int id) { CHECK(id == list); return remaining; }
void ListBox_DeleteString(int id, int n) { CHECK(id == list && n == row && n < remaining); --remaining; row = -1; }
void ListBox_SetCurSel(int id, int n) { CHECK(id == list && n >= 0 && n < remaining); row = n; }

void load() {
    State = 0x40f;
    @LOAD@
}
void erase() {
    State = 0x6c8;
    @DELETE@
}
int main() {
    load();
    CHECK(visible && focused && cursor && State == STATE_PENDING && errors == 1 && row == 1);
    erase();
    CHECK(visible && focused && State == STATE_PENDING && errors == 2 && deleteCalls == 1);
    CHECK(row == 1 && remaining == 2);
    succeed = true;
    cancel = true;
    erase();
    CHECK(State == STATE_PENDING && errors == 2 && deleteCalls == 1 && row == 1 && remaining == 2);
    cancel = false;
    erase();
    CHECK(State == STATE_PENDING && errors == 2 && deleteCalls == 2 && row == 0 && remaining == 1);
    erase();
    CHECK(State == 0x6c8 && errors == 2 && deleteCalls == 3 && remaining == 0);
    row = 0;
    remaining = 1;
    load();
    CHECK(!visible && State == 0x40f && errors == 2);
    puts("Load retry, delete failure, cancellation and successful actions passed");
}
"""


def run(source):
    load, delete = branches(source)
    code = FIXTURE.replace('@LOAD@', load).replace('@DELETE@', delete)
    with tempfile.TemporaryDirectory(dir=HERE, prefix='save-dialog-') as tmp:
        exe = Path(tmp) / 'test'
        subprocess.run(['clang++', '-std=c++17', '-x', 'c++', '-', '-o', exe],
                       input=code, text=True, check=True)
        subprocess.run([exe], cwd=tmp, check=True)


if __name__ == '__main__':
    run(Path(sys.argv[1]).read_text() if len(sys.argv) > 1 else patched_source())
