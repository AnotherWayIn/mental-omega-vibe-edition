# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage the user's original Red Alert 2 data and seal a private Mac package."""
import json,hashlib,plistlib,shutil,subprocess,sys,tempfile
from pathlib import Path
project = Path(__file__).resolve().parents[1]
workspace = project.parent
private = project/'private'
private.mkdir(exist_ok=True)
asset_dir = private/'Game'
app_name='Red Alert 2 Native.app'
manifest = private/'retail-files.json'
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def stage():
    source = workspace/'NativeBuild'/'game'
    expected = json.loads((source.parent/'work/assets.json').read_text())
    originals = workspace/'Westwood'/'RA2'
    backup = originals/'game.exe.old'
    items = {'game.exe':(backup,'e6418111c2c36081a1795fb000e0927beea1630170b334c5013d12102602e70f')}
    for name,digest in expected.items():
        src=source/name
        if name.startswith('Media/'): continue
        if name.lower() in ('binkw32.dll','keyboard.ini','ra2.ini') or src.suffix.lower() in ('.mix','.mmx','.mpr','.wav'):
            items[name]=(src,digest)
    for name in ('ra2.mix','language.mix','MAPS01.MIX','MAPS02.MIX','MOVIES01.MIX','MOVIES02.MIX','MULTI.MIX','THEME.MIX','BINKW32.DLL'):
        if name not in items: raise ValueError(name)
    files={}
    for name,(src,digest) in items.items():
        dst=asset_dir/name
        dst.parent.mkdir(exist_ok=True,parents=True)
        if not dst.exists() or sha(dst)!=digest: shutil.copyfile(src,dst)
        if sha(dst)!=digest: raise ValueError(name)
        files[name]=digest
    manifest.write_text(json.dumps(files,sort_keys=True,indent=2)+'\n')
    print(len(files),'files verified for local retail build')
def bundle():
    target=workspace/app_name
    with tempfile.TemporaryDirectory(dir=private) as tmp:
        app=Path(tmp)/app_name
        shutil.copytree(project/'build/mac/RA2.app',app,symlinks=True)
        c=app/'Contents'
        res=c/'Resources'
        info=plistlib.loads((c/'Info.plist').read_bytes())
        info.update(CFBundleDisplayName='Red Alert 2 Native', CFBundleName='Red Alert 2', CFBundleIdentifier='local.ra2.native', CFBundleVersion='2',CFBundleShortVersionString='1.006',CFBundleIconFile='RA2.icns',NSLocalNetworkUsageDescription='Join a local network game of Red Alert 2.')
        (c/'Info.plist').write_bytes(plistlib.dumps(info))
        shutil.copyfile(workspace/'Red Alert 2.app/Contents/Resources/RA2.icns',res/'RA2.icns')
        files=json.loads(manifest.read_text())
        for name,digest in files.items():
            dest=res/'Game'/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(asset_dir/name,dest)
            if sha(dest)!=digest: raise ValueError(name)
        if any(p.is_symlink() for p in app.rglob('*')): raise ValueError('Verify links before packaging')
        subprocess.run(['codesign','--force','--sign','-',app],check=True)
        subprocess.run(['codesign','--verify','--strict','--deep',app],check=True)
        if target.exists():
            old=plistlib.loads((target/'Contents/Info.plist').read_bytes())
            if old.get('CFBundleIdentifier')!='local.ra2.native': raise ValueError(target)
            target.rename(Path(tempfile.mkdtemp(dir=private,prefix='superseded-'))/'previous-build')
        app.rename(target)
        print(target,len(files),'verified files and verified signature')
if __name__=='__main__':
    {'stage':stage,'bundle':bundle}[sys.argv[1]]()
