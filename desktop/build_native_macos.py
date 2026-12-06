"""Package the native Qt editor and its owned Godot preview engine."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def build(engine,destination):
    if destination.exists(): raise SystemExit('目标已存在，请使用 --output 选择新的位置：'+str(destination))
    if not engine.is_file(): raise SystemExit('缺少 Godot 引擎：'+str(engine))
    with tempfile.TemporaryDirectory(prefix='parchment-native-build-') as folder:
        temporary=Path(folder); data=temporary/'data'; data.mkdir()
        core=data/'game/hermann_studio'; core.mkdir(parents=True)
        for source in (ROOT/'game/hermann_studio').iterdir():
            if source.suffix in ('.py','.otf','.ttf','.txt','.bin'): shutil.copy2(source,core/source.name)
        shutil.copytree(ROOT/'game/assets/parchment',data/'game/assets/parchment')
        shutil.copytree(ROOT/'examples/parchment',data/'examples/parchment',ignore=shutil.ignore_patterns('*.bak','game'))
        (data/'godot_vn/examples').mkdir(parents=True)
        shutil.copy2(ROOT/'godot_vn/examples/status_rule.gd',data/'godot_vn/examples/status_rule.gd')
        shutil.copytree(ROOT/'desktop/third_party',data/'third_party')
        python_license=Path(sys.base_prefix).parents[3]/'LICENSE'
        if python_license.is_file(): shutil.copy2(python_license,data/'third_party/Python.txt')
        command=[sys.executable,'-m','PyInstaller','--noconfirm','--windowed','--onedir','--name','parchment',
                 '--osx-bundle-identifier','studio.parchment.desktop','--target-architecture','arm64',
                 '--distpath',str(temporary/'dist'),'--workpath',str(temporary/'work'),'--specpath',str(temporary),
                 '--paths',str(ROOT/'desktop'),'--paths',str(ROOT/'game/hermann_studio'),
                 '--add-data',str(data)+':.',
                 '--add-data',str(ROOT/'desktop/parchment/godot')+':parchment/godot',str(ROOT/'desktop/run_parchment.py')]
        subprocess.run(command,check=True,cwd=temporary)
        app=temporary/'dist/parchment.app'
        engine_dir=app/'Contents/Resources/engine'; engine_dir.mkdir()
        (app/'Contents/Frameworks/engine').symlink_to('../Resources/engine',target_is_directory=True)
        subprocess.run(['lipo',str(engine),'-thin','arm64','-output',str(engine_dir/'Godot')],check=True)
        (engine_dir/'Godot').chmod(0o755)
        subprocess.run(['codesign','--force','--sign','-','--identifier','studio.parchment.preview',str(engine_dir/'Godot')],check=True)
        subprocess.run([str(engine_dir/'Godot'),'--headless','--version'],check=True)
        import plistlib
        helper=engine_dir/'Preview.app/Contents'; (helper/'MacOS').mkdir(parents=True)
        shutil.copy2(engine_dir/'Godot',helper/'MacOS/Godot')
        (helper/'Info.plist').write_bytes(plistlib.dumps(dict(CFBundleIdentifier='studio.parchment.renderer',CFBundleName='parchment renderer',CFBundleExecutable='Godot',CFBundlePackageType='APPL',LSBackgroundOnly=True)))
        subprocess.run(['codesign','--force','--sign','-',str(helper.parent)],check=True)
        plist=app/'Contents/Info.plist'
        info=plistlib.loads(plist.read_bytes()); info.update(CFBundleDisplayName='parchment',CFBundleShortVersionString='0.8.0',LSMinimumSystemVersion='13.0',NSHighResolutionCapable=True)
        plist.write_bytes(plistlib.dumps(info))
        subprocess.run(['codesign','--force','--deep','--sign','-',str(app)],check=True)
        subprocess.run(['codesign','--verify','--deep','--strict',str(app)],check=True)
        destination.parent.mkdir(parents=True,exist_ok=True); shutil.copytree(app,destination,symlinks=True)
    print('APP='+str(destination))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--godot',type=Path,default=Path('/Applications/Godot.app/Contents/MacOS/Godot'))
    parser.add_argument('--output',type=Path,default=ROOT/'builds/native/parchment.app')
    args=parser.parse_args(); build(args.godot.resolve(),args.output.resolve())
