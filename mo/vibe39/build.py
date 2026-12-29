# SPDX-License-Identifier: GPL-3.0-or-later
"""Build and stage Vibe Edition 39. Reuse the maps and advertise the new LAN version.

  python -B mo/vibe39/build.py private --iterate --out mo/vibe39/dev
  python -B mo/vibe39/build.py both

Use --iterate only for local rendering tests. A normal build seals each app.
The checked ARM64 rendering paths are enabled by default. Use --no-fast-rows,
--no-regions, --no-tile-rows or --no-stream for a specific regression test.
"""
import argparse
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import plistlib
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / 'vibe38'
PROJECT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / 'vibe35'))
import build as previous

stage = previous.stage
if 'platform/sdl/enhancements.cpp' not in stage.HOST:
    stage.HOST = [*stage.HOST, 'platform/sdl/enhancements.cpp']
previous.here = stage.HERE = HERE
stage.VERSION = '39'
APP = stage.NAME
EXE = stage.EXE
OBJ = HERE / 'objects'
DONORS = {
    'private': ('local.mo.arm64', 'f18176f65f8991be63ebcb11bdf547abf4862db981c45499eefc9c2ee2a6b506'),
    'public': ('local.mo.native.public', 'e5ef2e7610c8c2c9e5139aa0a19f7687a941d2b3e258c533fbce9a8afe205214'),
}
PORT = ['port/src/' + name + '.cpp' for name in ('user32', 'run_progress', 'wsock32', 'storage', 'port_core')]
GLUE = ['yr/glue/yr_' + name + '.cpp' for name in ('app_hooks', 'harness', 'lan', 'enhancements')]


def ensure_source_alias():
    """Restore the space-free CMake source path after macOS clears /tmp."""
    cache = (stage.BUILD / 'CMakeCache.txt').read_text()
    origin = Path(re.search(r'^CMAKE_HOME_DIRECTORY:INTERNAL=(.+)$', cache, re.M)[1])
    if origin == PROJECT:
        return
    if not re.fullmatch(r'(?:/private)?/tmp/ra2mac\.[a-zA-Z0-9]+/project/NativeRetail', str(origin)):
        if origin.resolve() != PROJECT:
            raise ValueError('Unexpected CMake source tree')
        return
    base = origin.parents[1]
    base.mkdir(mode=0o700, exist_ok=True)
    if base.is_symlink() or base.stat().st_uid != os.getuid() or base.stat().st_mode & 0o077:
        raise ValueError('The CMake alias directory must be private to this account')
    link = origin.parent
    if not link.exists() and not link.is_symlink():
        link.symlink_to(PROJECT.parent, target_is_directory=True)
    if origin.resolve(strict=True) != PROJECT:
        raise ValueError('CMake points at a different checkout')


def generated_units(custom, fast_rows=False):
    """Regenerate only under this build and reuse object files for unchanged inputs."""
    source = custom.resolve() if custom else HERE / 'generated'
    if not custom:
        # Seed both trees together. Preserve times so the normal compiler flag
        # and dependency checks in make_object work for each cached object.
        if not source.exists() and not OBJ.exists():
            for name in ('generated', 'objects', 'generation.sha256'):
                stage.run('cp', '-cpR', PRIOR / name, HERE / name)
            for flags in [*OBJ.glob('*/*.args'), *OBJ.glob('*/*.d')]:
                flags.write_text(flags.read_text().replace('/mo/vibe38/', '/mo/vibe39/'))
        stamp = HERE / 'generation.sha256'
        inputs = ['yr/fixups.json', 'yr/tools/yr_units.py', 'yr/data/member_aliases.tsv',
                  'tools/native_units.py', *sorted((PROJECT / 'yr/glue').glob('*.inc'))]
        digest = sha256(b''.join(sha256((PROJECT / p).read_bytes()).digest() for p in inputs)).hexdigest()
        if not stamp.exists() or stamp.read_text() != digest or not (source / 'report.json').exists():
            stage.run(sys.executable, '-B', 'yr/tools/yr_units.py', '--out', source, cwd=PROJECT)
            stamp.write_text(digest)
    OBJ.mkdir(exist_ok=True)
    if {p.name for p in (source / 'units').glob('*.cpp')} != {
            p.name for p in (stage.BUILD / 'gen-yr/units').glob('*.cpp')}:
        raise ValueError('Expected all generated units')
    def changed_units(source, objdir):
        # Both peers must understand the build 39 technology option.
        stage.run('diff', '-qr', source / 'hdr', stage.BUILD / 'gen-yr/hdr')
        assert "PlayerInfo.BuildNumber = 39u" in (source / 'units/netdlg2.cpp').read_text()
        return {'gen-yr/units/'+f.name: f for f in sorted((source/'units').glob('*.cpp'))
                if (stage.BUILD / 'gen-yr/units' / f.name).read_bytes() != f.read_bytes()}
    scanline = None
    if fast_rows:
        from blit_trial import blit39
        scanline = blit39.transform
    return previous.units(source, OBJ, base=changed_units, scanline=scanline)


def stage_art(app, donor, folder, studio):
    from faithful.pack import artpack
    base = donor / artpack.ART / artpack.PRIMARY
    selected = studio if studio is not None else {artpack.PRIMARY: (base, sha256(base.read_bytes()).hexdigest())}
    artpack.reviewed_paths({name: item[1] for name,item in selected.items()})
    for name in artpack.LAYERS:
        target = app / artpack.ART / name
        if target.is_symlink() or target.resolve().parent != app / artpack.ART:
            raise ValueError('Unexpected art path')
        if name not in selected:
            if target.exists():
                # A reused development stage must not retain a preview-only
                # sheet when returning to a single-sheet or vanilla build.
                out = app.parents[1]
                if out.parent != HERE or not re.fullmatch('dev[0-9]+',out.name) or not target.is_file():
                    raise ValueError('Unexpected extra artwork outside a development stage')
                target.unlink()
            continue
        source, expected = selected[name]
        if not target.exists() or sha256(target.read_bytes()).hexdigest()!=expected:
            staged = Path(folder) / name
            stage.run('cp', '-c', source, staged)
            if staged.is_symlink() or sha256(staged.read_bytes()).hexdigest()!=expected:
                raise ValueError('Sprite sheet changed during the build')
            staged.replace(target)
        if studio:
            print('Artwork', name, expected, flush=True)


def stage_app(edition, out, commands, replacements, iterate, quick, stream=False, studio=None):
    identity, digest = DONORS[edition]
    donor = PRIOR / edition / APP
    props = plistlib.loads((donor / stage.INFO).read_bytes())
    assert props['CFBundleIdentifier'] == identity and props['CFBundleVersion'] == '38'
    assert sha256((donor / EXE).read_bytes()).hexdigest() == digest
    app = out / edition / APP
    if app.is_symlink() or app.parent.is_symlink() or not app.resolve().is_relative_to(HERE):
        raise ValueError(app)
    app.parent.mkdir(parents=True, exist_ok=True)
    [link] = [shlex.split(s) for s in commands[-1].split(' && ') if ' -o yr-native ' in s]
    for original, override in replacements:
        assert link.count(original) == 1, original
        link[link.index(original)] = override
    with tempfile.TemporaryDirectory(dir=app.parent) as folder:
        binary = Path(folder) / 'MentalOmega'
        link[link.index('-o') + 1] = str(binary)
        link = ['-Wl,-rpath,@executable_path/../Frameworks' if x.startswith('-Wl,-rpath,') else x for x in link]
        stage.run(*link)
        stage.run('install_name_tool', '-change', '@rpath/libSDL3.0.dylib',
                  '@executable_path/../Frameworks/libSDL3.0.dylib', binary)
        if edition == 'public':
            stage.run('strip', '-S', '-x', binary)
        if iterate:
            stage.run('codesign', '--force', '--sign', '-', '--timestamp=none', '--identifier', identity, binary)
        if not app.exists():
            stage.run('cp', '-cR', donor, app)
        framework = Path('Contents/Frameworks/libSDL3.0.dylib')
        library = HERE/'stream'/framework.name if stream else donor/framework
        if not library.is_file():
            raise RuntimeError('Build the SDL upload variant with stream_build.py first')
        if sha256(library.read_bytes()).digest()!=sha256((app/framework).read_bytes()).digest():
            shutil.copy2(library, app/framework)
        stage_art(app, donor, folder, studio)
        current = plistlib.loads((app / stage.INFO).read_bytes())
        assert current['CFBundleIdentifier'] == identity and current['CFBundleVersion'] in ('38', '39')
        props['CFBundleVersion'] = stage.VERSION
        (app / stage.INFO).write_bytes(plistlib.dumps(props))
        binary.replace(app / EXE)
    if iterate:
        print('CLI test only. Rebuild without --iterate before distribution.')
    else:
        stage.run('codesign', '--force', '--sign', '-', '--timestamp=none', '--identifier', identity, app)
        if not quick:
            stage.run('codesign', '--verify', '--strict', '--deep', app)
    print('Executable SHA-256', sha256((app / EXE).read_bytes()).hexdigest(), flush=True)
    print(app, flush=True)


def main():
    if not __debug__:
        raise RuntimeError('Assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('edition', choices=['private', 'public', 'both'], nargs='?', default='both')
    parser.add_argument('--out', type=Path, default=HERE)
    parser.add_argument('--generated', type=Path)
    parser.add_argument('--art', choices=('preview','approved'), help='Pack the reviewed buildings into a separate development stage')
    parser.add_argument('--trace-cost', action='store_true', help='Instrument a disposable development copy only')
    parser.add_argument('--trace-roof', action='store_true', help='Inspect building coverage in a disposable development copy')
    for flag, description in (
            ('fast-rows','Use the extra ARM64 transparent span checks'),
            ('regions','Cull terrain objects once per group of redraw regions'),
            ('tile-rows','Handle unwrapped map tile spans together'),
            ('stream','Use cycling Metal texture uploads')):
        parser.add_argument('--'+flag, action=argparse.BooleanOptionalAction, default=True, help=description)
    parser.add_argument('--quick', action='store_true', help='Skip signature read-back')
    parser.add_argument('--iterate', action='store_true', help='CLI tests only, skip bundle seal')
    args = parser.parse_args()
    out = args.out.resolve()
    if not out.is_relative_to(HERE):
        parser.error('--out must be within mo/vibe39')
    studio = None
    if args.art:
        if out.parent!=HERE or not re.fullmatch('dev[0-9]+',out.name):
            parser.error('--art requires a separate devNN directory')
        if args.art=='preview' and not args.iterate:
            parser.error('Unapproved artwork requires a local --iterate session')
        from faithful.pack import artpack
        studio = artpack.build_inputs(HERE/'faithful', args.art)
    ensure_source_alias()
    if args.stream:
        from stream_build import variant, framework, make
        library=variant/framework
        sources=[HERE/'stream_upload.inc', HERE/'stream_build.py']
        if not library.is_file() or any(p.stat().st_mtime_ns>library.stat().st_mtime_ns for p in sources):
            make()
        if sha256(library.read_bytes()).hexdigest()!='c40b7633e6327fd3eab080a2ab832e607a6367d22d13ce5af8704711f2375837':
            raise ValueError('Expected the checked Metal upload library, without GPU instrumentation')
    editions = list(DONORS) if args.edition == 'both' else [args.edition]
    generated = generated_units(args.generated, args.fast_rows)
    from adjacent.render_sites import prepare as frame_sites
    frame_sites(generated, args.generated or HERE / 'generated', OBJ)
    commands = subprocess.check_output(['ninja', '-t', 'commands', 'yr-native'],
                                       cwd=stage.BUILD, text=True).splitlines()
    if args.regions:
        from terrain_trial.candidate import instrument as trial_regions
        trial_regions(generated, commands, PROJECT, OBJ)
    if args.tile_rows:
        from terrain_trial.tiles import instrument as trial_tiles
        trial_tiles(generated, commands, PROJECT, OBJ)
    if args.trace_roof:
        if args.trace_cost or not args.iterate or out == HERE or args.edition != 'private':
            parser.error('A roof probe needs private --iterate --out DEV without --trace-cost')
        from diagnostics.roof_trace import instrument as inspect_roof
        inspect_roof(commands, PROJECT, OBJ)
    if args.trace_cost:
        if not args.iterate or out == HERE or args.edition != 'private':
            parser.error('Trace builds need private --iterate --out DEV')
        from diagnostics.inject_cost import instrument
        instrument(generated, commands, PROJECT, OBJ)
        from terrain_trial.inject import instrument as instrument_terrain
        instrument_terrain(generated, commands, PROJECT, OBJ)
    jobs = [(src, None, OBJ / 'common', False) for src in PORT]
    jobs.extend((src, PROJECT / src, OBJ / 'common', False) for src in GLUE)
    jobs.extend((src, path, OBJ / 'common', False) for src, path in generated.items())
    common = len(jobs)
    for edition in editions:
        jobs.extend((src, None, OBJ / edition, edition == 'public') for src in stage.HOST)
    with ThreadPoolExecutor(max_workers=5) as pool:
        compiled = list(pool.map(lambda job: stage.make_object(job, commands), jobs))
    library = OBJ / 'libra2_port.a'
    shutil.copyfile(stage.BUILD / library.name, library)
    stage.run('/usr/bin/ar', '-rs', library, *(obj for _, obj in compiled[:len(PORT)]))
    shared = [(library.name, str(library))] + compiled[len(PORT):common]
    for index, edition in enumerate(editions):
        begin = common + index * len(stage.HOST)
        inputs = shared + compiled[begin:begin+len(stage.HOST)]
        stage_app(edition, out, commands, inputs, args.iterate, args.quick, args.stream, studio)
        # A diagnostic compile can leave extra objects in the cache. Record
        # the actual link inputs so audits never pull those into a clean build.
        inventory = [str(Path(src).relative_to(OBJ)) for _, src in inputs if src.endswith('.o')]
        (OBJ / edition / 'linked.json').write_text(json.dumps(inventory, indent=2)+'\n')


if __name__ == '__main__':
    main()
