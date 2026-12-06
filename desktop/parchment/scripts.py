"""Project GDScript files and template-bound public parameters."""
import copy
from pathlib import Path
import hs_core as core


def script_path(root,path):
    relative=Path(path)
    if relative.is_absolute() or relative.suffix!='.gd' or '..' in relative.parts or relative.parts[:1]!=('scripts',):
        raise ValueError('功能脚本必须是 scripts 文件夹中的 .gd 文件。')
    result=(Path(root)/relative).resolve()
    if not result.is_relative_to((Path(root)/'scripts').resolve()): raise ValueError('脚本路径超出 scripts 文件夹。')
    return result


def bindings(document,index):
    document,index=document.preview_at(index)
    template=document.template(index)
    if not template: return []
    key=document.doc['nodes'][index].get('ui_template','')
    values={}
    for n in document.doc['nodes'][:index+1]:
        if n['reset_visuals']: values.clear()
        if n.get('ui_template','')==key:
            for ident,fields in n.get('script_values',{}).items(): values.setdefault(ident,{}).update(fields)
    result=[]
    for component in [dict(id='',kind='page',scripts=template.get('scripts',[]))]+template['components']:
        target='page' if component['kind']=='page' else 'button:'+component['id'] if component['kind']=='button' else core.templates.target(component)
        for binding in component.get('scripts',[]):
            if not binding.get('enabled',True): continue
            params=copy.deepcopy(binding.get('parameters',{}))
            params.update({k:v for k,v in values.get(binding['id'],{}).items() if k in binding.get('exposed',[])})
            result.append(dict(binding,target=target,parameters=params))
    return result


def project_scripts(document):
    if document.path is None: return []
    root=document.asset_root/'scripts'
    return sorted(path for path in root.rglob('*.gd') if path.is_file()) if root.is_dir() else []


def write_script(document,relative,source):
    if document.path is None: raise ValueError('请先保存项目，再创建功能脚本。')
    path=script_path(document.asset_root,relative); path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix('.gd.tmp'); temporary.write_text(source,encoding='utf-8'); temporary.replace(path)
    return path


NEW_SCRIPT='''extends Node

# Inspector 显示 @export 参数；勾选“本步可改”后，演出步骤可以覆盖它。
@export var enabled: bool = true

# context.target 是挂载组件；新节点添加到 context.output，重新加载时自动清理。
# time 是预览或播放的时间，可暂停和拖动进度。apply 每次应设置完整状态。
func apply(context: Dictionary, time: float) -> void:
    pass
'''
