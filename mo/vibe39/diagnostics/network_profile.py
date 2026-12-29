# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the production LAN sync preference selector on temporary settings.

From NativeRetail run
  ../.native-tools/bin/python3 -B mo/vibe39/diagnostics/network_profile.py

No game, SDL renderer or real player settings are used. True means the
renderer may select automatic sync. False leaves the interval to the user.
"""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
SDL = HERE.parents[2]/'platform/sdl'
PROBE = r'''
#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <string>
#include <sys/stat.h>
#include <unistd.h>
#include "app_settings.hpp"

namespace app {
std::string support_dir() { return std::getenv("HOME"); }
void make_dirs(std::string const &) { std::abort(); }  // Settings::save is never expected.
@settings_path@
@trim@
}
constexpr auto SDL_HINT_RENDER_VSYNC = "SDL_RENDER_VSYNC";
const char *SDL_GetHint(const char *key) {
    if (std::strcmp(key, SDL_HINT_RENDER_VSYNC)) std::abort();
    return std::getenv("TEST_HINT");
}
@automaticNetworkSync@

int main() {
    std::string value;
    while (std::getline(std::cin, value)) {
        if (value.empty() || setenv("HOME", value.c_str(), 1)) return 2;
        for (const char *key : {"RA2_NATIVE_SETTINGS", "RA2_NATIVE_ENHANCEMENTS",
                                "RA2_NATIVE_UNCAPPED", "TEST_HINT"}) {
            if (!std::getline(std::cin, value)) return 3;
            if (value == "-" ? unsetenv(key) : setenv(key, value.c_str(), 1)) return 4;
        }
        // Reopen repeatedly, including after another profile has supplied Off.
        bool enabled = automaticNetworkSync();
        for (int i=1; i<4; ++i) if (automaticNetworkSync() != enabled) return 5;
        std::cout << (enabled ? "auto" : "defer") << '\n';
    }
}
'''


def extract(text, signature):
    # Extract a whole production definition, including any nested scopes.
    definitions = re.findall('^'+re.escape(signature)+r'\s*\{.*?^\}', text, re.M | re.S)
    if len(definitions) != 1:
        raise ValueError(f'Expected one definition of {signature}')
    return definitions[0]


def source():
    app = (SDL/'app_mode.hpp').read_text()
    host = (SDL/'host.cpp').read_text()
    code = (PROBE.replace('@settings_path@', extract(app, 'std::string settings_path()'))
            .replace('@trim@', extract(app, 'std::string trim(std::string const &text)'))
            .replace('@automaticNetworkSync@', extract(host, 'bool automaticNetworkSync()')))
    print('Probe SHA-256', sha256(code.encode()).hexdigest())
    print('app_settings.hpp SHA-256', sha256((SDL/'app_settings.hpp').read_bytes()).hexdigest())
    return code


def snapshot(home):
    result = {}
    for path in (home, *home.rglob('*')):
        stat = path.lstat()
        content = None
        if path.is_file():
            try:
                content = path.read_bytes()
            except PermissionError:
                content = 'unreadable'
        result[path.relative_to(home)] = (stat.st_ino, stat.st_mode, stat.st_size,
                                          stat.st_mtime_ns, stat.st_ctime_ns, content)
    return result


def controls(home):
    labels, inputs = [], []

    def case(label, auto, text=None, *, options=None, hint=None, uncapped=None,
             mode=0o600, override=False, directory=False):
        folder = home/str(len(labels))
        folder.mkdir()
        path = folder/'settings'
        if override:
            # Contradict the override file. Falling back to HOME would fail.
            path.write_text('enh_vsync=off\n' if auto else 'fullscreen=1\n')
            path = folder/'alternate settings'
        if directory:
            path.mkdir()
        elif text is not None:
            path.write_bytes(text.encode())
            path.chmod(mode)
            if mode == 0:
                try:
                    path.read_bytes()
                except PermissionError:
                    pass
                else:
                    raise RuntimeError('Run without elevated permissions to test access denial')
        labels.append((label, 'auto' if auto else 'defer'))
        values = [folder, path if override else None, options, uncapped, hint]
        inputs.extend('-' if v is None else str(v) for v in values)

    case('fresh', True)
    case('saved off', False, 'enh_vsync=off\n')
    case('fresh again', True)
    case('saved on', False, 'enh_vsync=on')
    case('empty file', True, '')
    case('empty key', True, 'enh_vsync=  \t\r\n')
    case('comments and malformed lines', True, '#enh_vsync=off\n  # enh_vsync=on\n\nenh_vsync\n')
    case('unrelated values', True, 'fullscreen=1\nenh_vsync_alt=off\nname=enh_vsync=on\n')
    case('spaces and CRLF', False, '   enh_vsync \t =\toff  \r\n#enh_vsync=\r\n')
    case('last occurrence wins', False, 'enh_vsync=\nenh_vsync=off\n')
    case('last occurrence clears', True, 'enh_vsync=off\nenh_vsync= \t\n')
    case('explicit path absent', True, override=True)
    case('explicit path saved', False, 'enh_vsync=on\n', override=True)
    case('unrelated read-only settings', True, 'enh_scaling=smooth\n', mode=0o400)
    case('saved read-only settings', False, 'enh_vsync=off\n', mode=0o400)
    case('cannot establish absence when access denied', False, 'enh_vsync=off\n', mode=0)
    case('settings path is a directory', False, directory=True)
    case('override path is a directory', False, override=True, directory=True)
    for item in ('vsync=off', 'vsync=on', 'preset=original', 'preset=enhanced'):
        case(item, False, options=item)
        case('mixed '+item, False, options='scaling=sharp,'+item+',queuefive=off')
    case('other menu choices', True, options='scaling=smooth,hdvehicles=2')
    case('saved off with unrelated override', False, 'enh_vsync=off\n', options='scaling=sharp')
    for item in ('report_vsync=off', 'other_preset=enhanced', 'note=vsync=on'):
        case('unrelated '+item, True, options=item)
    for item in ('vsync=', 'preset=unknown', 'vsync=offx', 'vsync=0', ' vsync=off', 'vsync =on'):
        case('invalid '+item, True, options=item)
    case('empty tokens before valid override', False, options=',,invalid,vsync=off,')
    for value in ('0', '1', ''):
        case(f'uncapped {value!r}', False, uncapped=value)
        case(f'SDL hint {value!r}', False, hint=value)
    case('cleared overrides', True, options='')
    return labels, '\n'.join(inputs)+'\n'


def main():
    with tempfile.TemporaryDirectory(prefix='network-profile-', dir=HERE) as tmp:
        root = Path(tmp)
        home = root/'profiles'
        home.mkdir()
        env = dict(HOME=str(home), TMPDIR=tmp, PATH='/usr/bin:/bin:/usr/sbin:/sbin')
        probe = root/'probe'
        subprocess.run(['clang++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-O0',
                        '-I', SDL, '-x', 'c++', '-', '-o', probe],
                       input=source(), text=True, env=env, cwd=root, check=True)
        labels, stdin = controls(home)
        before = snapshot(home)
        result = subprocess.run([probe], input=stdin, text=True, env=env, cwd=root,
                                stdout=subprocess.PIPE, timeout=10, check=True)
        after = snapshot(home)
        if before != after:
            changed = [str(p) for p in before.keys() | after.keys() if before.get(p) != after.get(p)]
            raise SystemExit(f'FAIL settings files changed {changed}')
        answers = result.stdout.splitlines()
        if len(answers) != len(labels):
            raise SystemExit('FAIL incomplete profile probe')
        failures = [f'{label} expected {wanted}, got {actual}'
                    for (label, wanted), actual in zip(labels, answers) if wanted != actual]
        print(f'{len(labels)} isolated profiles, four reads each, no settings or metadata changed')
        if failures:
            raise SystemExit('FAIL '+'\nFAIL '.join(failures))
        print('PASS LAN automatic sync preference selection')


if __name__ == '__main__':
    main()
