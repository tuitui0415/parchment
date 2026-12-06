"""Build a portable Windows x64 application from official Windows runtimes."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def build(dependencies,zig,project,destination):
    if destination.exists() or Path(str(destination)+'.zip').exists():
        raise SystemExit('目标已存在，请使用 --output 选择新的位置：'+str(destination))
    python=dependencies/'python-3.12.10-embed-amd64.zip'
    godot=dependencies/'Godot_v4.7-stable_win64.exe.zip'
    wheels=sorted((dependencies/'wheels').glob('*-win_amd64.whl'))
    if len(wheels)!=4 or not python.is_file() or not godot.is_file():
        raise SystemExit('需要 CPython 3.12.10、Godot 4.7 和四个 PySide6 6.11.3 Windows wheel。')
    with tempfile.TemporaryDirectory(prefix='parchment-windows-build-') as folder:
        app=Path(folder)/'parchment'; app.mkdir()
        runtime=app/'runtime'; runtime.mkdir()
        with zipfile.ZipFile(python) as archive: archive.extractall(runtime)
        site=runtime/'Lib/site-packages'; site.mkdir(parents=True)
        for wheel in wheels:
            with zipfile.ZipFile(wheel) as archive: archive.extractall(site)
        (runtime/'python312._pth').write_text('python312.zip\n.\nLib/site-packages\n../desktop\nimport site\n',encoding='utf-8')
        desktop=app/'desktop'; desktop.mkdir()
        shutil.copy2(ROOT/'desktop/run_parchment.py',desktop)
        shutil.copytree(ROOT/'desktop/parchment',desktop/'parchment',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        core=app/'game/hermann_studio'; core.mkdir(parents=True)
        for source in (ROOT/'game/hermann_studio').iterdir():
            if source.suffix in ('.py','.rpy','.otf','.ttf','.txt','.bin'): shutil.copy2(source,core/source.name)
        shutil.copytree(ROOT/'game/assets/parchment',app/'game/assets/parchment')
        shutil.copytree(ROOT/'examples/parchment',app/'examples/parchment',ignore=shutil.ignore_patterns('*.bak','game','__pycache__'))
        (app/'godot_vn/examples').mkdir(parents=True)
        shutil.copy2(ROOT/'godot_vn/examples/status_rule.gd',app/'godot_vn/examples/status_rule.gd')
        shutil.copytree(ROOT/'desktop/third_party',app/'third_party')
        shutil.copy2(runtime/'LICENSE.txt',app/'third_party/Python.txt')
        with (app/'third_party/NOTICE.txt').open('a',encoding='utf-8') as file:
            file.write('\nWindows: Qt/PySide6/FFmpeg DLLs are in runtime/Lib/site-packages/PySide6.\n'
                       'These dynamic libraries may be replaced with compatible modified builds.\n'
                       'Windows build: desktop/build_native_windows.py; launcher: desktop/windows_launcher.c.\n')
        engine=app/'engine'; engine.mkdir()
        with zipfile.ZipFile(godot) as archive:
            name=next(n for n in archive.namelist() if n.endswith('_win64.exe'))
            (engine/'Godot.exe').write_bytes(archive.read(name))
        if project:
            if not (project/'project.parchment').is_file(): raise SystemExit('项目目录缺少 project.parchment')
            shutil.copytree(project,app/'projects'/project.name,ignore=shutil.ignore_patterns('*.bak','__pycache__','.DS_Store'))
        environment=os.environ.copy(); environment['ZIG_GLOBAL_CACHE_DIR']=str(Path(folder)/'zig-cache')
        subprocess.run([str(zig),'cc','-target','x86_64-windows-gnu','-municode','-Wl,--subsystem,windows','-O2',
                        str(ROOT/'desktop/windows_launcher.c'),'-o',str(app/'parchment.exe')],env=environment,check=True)
        open_project=(
            f'3. 点击“打开项目”，选择 projects/{project.name}/project.parchment。\n'
            if project else '3. 在首页创建作品，或打开已有作品目录中的 project.parchment。\n'
        )
        (app/'使用说明.txt').write_text(
            'parchment 0.8.0 · Windows 10/11 x64\n\n'
            '1. 将整个 ZIP 解压到可写文件夹，不要在压缩包内直接运行。\n'
            '2. 双击 parchment.exe。无需另装 Python、Qt 或 Godot。\n'
            +open_project+
            '4. 从“文件 → 打开四面舞台示例”可体验内置示例。\n\n'
            '点击“试玩游戏”从主菜单进入；Esc 打开暂停菜单。\n'
            '顶部“游戏流程”打开节点窗口；故事分组与节点集合同步，支持嵌套、选项分支与汇合。\n'
            '双击集合进入、拖动圆点连线；空格 / 中键平移、滚轮缩放，Ctrl+Z 撤销。\n'
            '新增非线性路线使用 parchment 独立播放；旧线性工程仍兼容 Ren’Py 导出。\n'
            '在“UI 模板”选择游戏页面，可修改布局、人物蒙版、按钮功能与 CG 解锁。\n'
            '“测试交互”在模板窗口内试玩，使用隔离的测试存档。\n\n'
            '此包在 macOS 上组装并检查 Windows 二进制及依赖，尚未在 Windows 实机运行验收。\n'
            '第三方许可见 third_party 和 runtime 内的许可文件。\n',encoding='utf-8-sig')
        (app/'version.json').write_text(json.dumps(dict(application='parchment',version='0.8.0',platform='windows-x64',python='3.12.10',qt='6.11.3',godot='4.7'),indent=2)+'\n',encoding='utf-8')
        destination.parent.mkdir(parents=True,exist_ok=True)
        shutil.copytree(app,destination)
    archive=shutil.make_archive(str(destination),'zip',destination.parent,destination.name)
    print('APP='+str(destination)); print('ZIP='+archive)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dependencies',type=Path,required=True)
    parser.add_argument('--zig',type=Path,required=True)
    parser.add_argument('--project',type=Path)
    parser.add_argument('--output',type=Path,default=ROOT/'builds/parchment-0.8.0-windows-x64')
    args=parser.parse_args()
    build(args.dependencies.resolve(),args.zig.resolve(),args.project.resolve() if args.project else None,args.output.resolve())
