"""Project folders, asset ownership and recent-project records."""
import json
from pathlib import Path
import shutil
import hs_core as core

from . import ROOT

PROJECT_FILE = 'project.parchment'
LAYOUT = 'parchment-folder-v1'


def project_file(path):
    path=Path(path).resolve()
    return path/PROJECT_FILE if path.is_dir() else path


def managed(doc): return doc.get('project_layout')==LAYOUT


def asset_root(doc,path):
    path=Path(path).resolve()
    if 'project_layout' in doc:
        if not managed(doc): raise ValueError('这个项目的目录格式不受支持，请使用较新版本的 parchment。')
        return path.parent
    for parent in path.parents:
        if parent.name=='game': return parent
        if (parent/'game').is_dir(): return parent/'game'
        if parent==ROOT: break
    return path.parent/'game'


def create_project(parent,title,document):
    title=title.strip()
    if not title or title in ('.','..') or any(c in title for c in '/\\\0:'):
        raise ValueError('请输入有效的项目名称，不包含斜线或冒号。')
    parent=Path(parent).expanduser().resolve()
    if not parent.is_dir(): raise ValueError('请选择已存在的保存位置。')
    folder=parent/title
    if folder.exists(): raise ValueError('这个位置已有同名文件夹，请更换项目名称或保存位置。')
    folder.mkdir()
    try:
        for name in ('assets/images','assets/audio','assets/fonts','sources','scripts','exports'):
            (folder/name).mkdir(parents=True)
        document.doc.update(title=title,project_layout=LAYOUT)
        document.save(folder/PROJECT_FILE,copy_assets=True)
        document.history=core.History(document.doc)
    except Exception:
        shutil.rmtree(folder)
        raise
    return document


def import_source(document,path):
    source=Path(path); directory=document.path.parent/'sources'; directory.mkdir(exist_ok=True)
    destination=directory/source.name; count=2
    while destination.exists() and destination.read_bytes()!=source.read_bytes():
        destination=directory/(source.stem+'-'+str(count)+source.suffix); count+=1
    if not destination.exists(): shutil.copy2(source,destination)
    return destination


def recent_projects(settings):
    try: records=json.loads(settings.value('recent_projects','[]'))
    except (ValueError,TypeError): records=[]
    records=[r for r in records if isinstance(r,dict) and isinstance(r.get('path'),str) and isinstance(r.get('title'),str)] if isinstance(records,list) else []
    last=settings.value('last_project')
    if last and not any(r['path']==last for r in records):
        records.insert(0,dict(path=last,title=Path(last).parent.name))
    return records[:10]


def remember_project(settings,document):
    if document.path is None: return
    path=str(document.path)
    records=[dict(path=path,title=document.doc['title'])]+[r for r in recent_projects(settings) if r['path']!=path]
    settings.setValue('recent_projects',json.dumps(records[:10],ensure_ascii=False))
    settings.setValue('last_project',path)
    settings.sync()
