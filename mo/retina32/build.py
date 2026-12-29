# SPDX-License-Identifier: GPL-3.0-or-later
"""Incremental host / port / dialog build for the two build 32 bundles.

From NativeRetail: python -B mo/retina32/build.py public --quick
Run without arguments to stage and verify both editions. Requires the verified
build 31 apps and the matching Ninja build tree. It never edits those inputs.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import plistlib
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
WORKSPACE = PROJECT.parent
BUILD = PROJECT/'build/mac'
sys.path.insert(0,str(PROJECT/'tools'))
from weaken_duplicates import weaken
VERSION='32'
NAME = 'Mental Omega Native.app'
EXE = Path('Contents/MacOS/MentalOmega')
INFO = Path('Contents/Info.plist')
VARIANTS = {
    'private': (WORKSPACE/NAME, 'local.mo.arm64', '0694b8b2b7dc77d56e6ff8ca13e4143ffc0bba3916b6a7e00c8b0bd66452d2ea'),
    'public': (WORKSPACE/'Public'/NAME, 'local.mo.native.public', '048821dea16d6abc651fa527edbc90628852c6921dac42ed2a5b3373fa966782')
}
HOST = ['platform/sdl/'+x for x in ('main.cpp','host.cpp','host_apple.mm')]


def run(*args, cwd=BUILD):
    proc = subprocess.run(args, cwd=cwd)
    if proc.returncode:
        raise RuntimeError(f'{args[0]} failed ({proc.returncode})')


def units(custom, objdir):
    source = custom or HERE/'generated'
    hooks = PROJECT/'mo/retina_controls.py'
    if not custom and hooks.is_file():
        # The loader regenerates the same extension rows as a full build.
        stamp = objdir/'generated.stamp'
        inputs = [hooks, *PROJECT.glob('mo/*33.py'), *PROJECT.glob('mo/*34.py'), PROJECT/'mo/extend.py', PROJECT/'yr/fixups.json', PROJECT/'yr/tools/yr_units.py']
        if not stamp.exists() or not (source/'report.json').exists() or any(f.stat().st_mtime_ns > stamp.stat().st_mtime_ns for f in inputs):
            run(sys.executable, '-B', 'mo/extend.py', cwd=PROJECT)
            run(sys.executable, '-B', 'yr/tools/yr_units.py', '--out', source, cwd=PROJECT)
            stamp.touch()
    if not source.exists():
        if custom: raise FileNotFoundError(custom)
        return {}
    if (source/'hdr').is_dir():
        run('diff','-qr',source/'hdr', BUILD/'gen-yr/hdr')
    result = {}
    for f in sorted(((source/'units') if (source/'units').is_dir() else source).glob('*.cpp')):
        rel = 'gen-yr/units/'+f.name
        if (BUILD/rel).read_bytes()!=f.read_bytes():
            if f.name=='netdlg2.cpp':
                raise RuntimeError('Build 32 must preserve the LAN compatibility version from build 31')
            result[rel] = f
    print('Changed generated units:',list(result),flush=True)
    return result


def make_object(job, commands):
    src, override, folder, public = job
    [raw]=[s for s in commands if s.endswith('/'+src) and ' -c ' in s]
    args=shlex.split(raw)
    obj=args[args.index('-o')+1]
    folder.mkdir(parents=True,exist_ok=True)
    output=folder/Path(obj).name
    deps=output.with_suffix('.d')
    flags=output.with_suffix('.args')
    if override: args[args.index('-c')+1]=str(override)
    if public: args.insert(1,'-DMO_PUBLIC_BUILD=1')
    for key,val in [('-o',output), ('-MT',output), ('-MF',deps)]:
        args[args.index(key)+1]=str(val)
    encoded=json.dumps([args,2])
    if output.is_file() and flags.is_file() and deps.is_file() and flags.read_text()==encoded:
        files=shlex.split(deps.read_text().replace('\\\n',' ').split(':',1)[1])
        if files and all((BUILD/x).is_file() and (BUILD/x).stat().st_mtime_ns<=output.stat().st_mtime_ns for x in files):
            return obj, str(output)
    print('Compiling',src,folder.name,flush=True)
    flags.write_text('')
    run(*args)
    if override:
        # Restore just the matching object's original weak definitions.
        # The global pre-link pass would modify other objects in build/mac.
        symbols=subprocess.check_output(['nm','-gm',BUILD/obj],text=True)
        weaken(output, {row.split()[-1] for row in symbols.splitlines() if ' weak external ' in row})
        run(sys.executable,'-B',PROJECT/'yr/tools/defer_initializers.py','--object',output)
    flags.write_text(encoded)
    return obj,str(output)


def stage(variant, output, commands, replacements, resources, quick, iterate):
    original, identifier, expected=VARIANTS[variant]
    props=plistlib.loads((original/INFO).read_bytes())
    assert props['CFBundleIdentifier']==identifier and props['CFBundleVersion']=='31'
    assert sha256((original/EXE).read_bytes()).hexdigest()==expected
    app=output/variant/NAME
    app.parent.mkdir(parents=True,exist_ok=True)
    if app.is_symlink() or app.parent.is_symlink() or not app.resolve().is_relative_to(HERE):
        raise RuntimeError('Only disposable builds inside mo/retina32 can be staged')
    # Preserve prior resources and signature until a new binary has linked.
    [link] = [shlex.split(s) for s in commands[-1].split(' && ') if ' -o yr-native ' in s]
    for old,new in replacements:
        assert link.count(old)==1,old
        link[link.index(old)] = new
    with tempfile.TemporaryDirectory(dir=app.parent) as tmp:
        binary=Path(tmp)/'MentalOmega'
        link[link.index('-o')+1]=str(binary)
        link=[x if not x.startswith('-Wl,-rpath,') else '-Wl,-rpath,@executable_path/../Frameworks' for x in link]
        run(*link)
        run('install_name_tool','-change','@rpath/libSDL3.0.dylib','@executable_path/../Frameworks/libSDL3.0.dylib',binary)
        if variant=='public': run('strip','-S','-x',binary)
        if iterate:
            # codesign auto-detects a bundle when given Contents/MacOS paths.
            run('codesign','--force','--sign','-','--timestamp=none','--identifier',identifier,binary)
        if not app.exists():
            run('cp','-cR',original,app)
        current=plistlib.loads((app/INFO).read_bytes())
        assert current['CFBundleIdentifier']==identifier and current['CFBundleVersion'] in ('31','32',VERSION)
        props['CFBundleVersion']=VERSION
        props['CFBundleName']=props['CFBundleDisplayName']='Mental Omega Vibe Edition'
        (app/INFO).write_bytes(plistlib.dumps(props))
        binary.replace(app/EXE)
    target=app/'Contents/Resources'
    files=list(resources)
    folder=HERE/'Interface'
    if folder.exists():
        (target/'Interface').mkdir(exist_ok=True)
        for f in sorted(folder.iterdir()):
            if f.name.startswith('.'): continue
            if f.is_symlink() or not f.is_file() or f.suffix.lower() not in {'.png','.jpg','.jpeg','.webp','.ttf','.otf','.heic'}:
                raise ValueError('Unexpected interface resource '+str(f))
            shutil.copyfile(f,target/'Interface'/f.name)
    if (HERE/'structures.png').is_file():
        shutil.copyfile(HERE/'structures.png',target/'HDArt/structures.png')
    if VERSION in ('34','35','36') and (not iterate or (HERE/'animations.mof').exists()):
        bank=HERE/'animations.mof'
        if not bank.is_file() or bank.is_symlink(): raise ValueError(bank)
        new=target/'HDArt/animations.tmp'
        run('cp','-c',bank,new)
        new.replace(target/'HDArt/animations.mof')
    for f in files:
        if f.is_symlink() or not f.is_file() or f.name.startswith('.'): raise ValueError(f)
        shutil.copyfile(f,target/f.name)
    if iterate:
        print('Test executable only. Rebuild without --iterate before distributing.',flush=True)
    else:
        run('codesign','--force','--sign','-','--timestamp=none','--identifier',identifier,app)
        if not quick:
            run('codesign','--verify','--strict','--deep',app)
    print('Executable SHA-256',sha256((app/EXE).read_bytes()).hexdigest(),flush=True)
    print(app,flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('edition',choices=['private','public','both'],nargs='?',default='both')
    parser.add_argument('--out',type=Path,default=HERE)
    parser.add_argument('--quick',action='store_true',help='Skip final signature read-back')
    parser.add_argument('--iterate',action='store_true',help='CLI testing only. Sign the executable without sealing the entire resource bundle.')
    parser.add_argument('--resource',type=Path,action='append',default=[])
    parser.add_argument('--generated',type=Path,help='Use a specific generated source directory without regenerating it')
    cfg=parser.parse_args()
    out=cfg.out.resolve()
    if not out.is_relative_to(HERE): parser.error('--out must be under mo/retina32')
    obj=(HERE if VERSION in ('34','35','36') else out)/'objects'
    obj.mkdir(parents=True,exist_ok=True)
    variants=list(VARIANTS) if cfg.edition=='both' else [cfg.edition]
    generated=units(cfg.generated.resolve() if cfg.generated else None,obj)
    commands=subprocess.check_output(['ninja','-t','commands','yr-native'],cwd=BUILD,text=True).splitlines()
    jobs=[('port/src/user32.cpp',None,obj/'common',False), ('yr/glue/yr_app_hooks.cpp',None,obj/'common',False)]
    jobs.extend((s,f,obj/'common',False) for s,f in generated.items())
    shared_count=len(jobs)
    for v in variants:
        jobs.extend((s,None,obj/v,v=='public') for s in HOST)
    with ThreadPoolExecutor(max_workers=5) as pool:
        compiled=list(pool.map(lambda j:make_object(j,commands),jobs))
    lib=obj/'libra2_port.a'
    shutil.copyfile(BUILD/lib.name,lib)
    run('/usr/bin/ar','-rs',lib,compiled[0][1])
    common=[(lib.name,str(lib))]+compiled[1:shared_count]
    for index,variant in enumerate(variants):
        start=shared_count+index*len(HOST)
        stage(variant,out,commands,common+compiled[start:start+len(HOST)],cfg.resource,cfg.quick,cfg.iterate)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    main()
