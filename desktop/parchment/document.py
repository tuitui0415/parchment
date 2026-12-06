"""Desktop authoring transactions over the existing, compatible JSON format."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import time

import hs_core as core
import hs_parchment as paper
import hs_script
from . import ROOT
from . import projects

ASSET_FIELDS = {'asset', 'portrait', 'font', 'frame', 'head_asset', 'hit_mask', *core.stage.DIALOGUE_ASSETS}
IMAGE_SUFFIXES = {'.png', '.jpg', '.jpeg', '.webp'}
AUDIO_SUFFIXES = {'.ogg', '.opus', '.wav', '.mp3'}
FONT_SUFFIXES = {'.ttf', '.otf'}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest() if Path(path).exists() else None


def atomic_json(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    temporary.replace(path)


class Document:
    def __init__(self, doc, path=None, asset_root=None):
        self.doc = core.normalize_project(copy.deepcopy(doc))
        for template in self.doc.get('ui_templates',{}).values():
            if template.pop('reading_toolbar',False) and not core.templates.has_reading_buttons(template):
                body=next((c for c in template['components'] if c['kind']=='body'),None)
                if body:template['components'].extend(core.templates.reading_components(body))
        self.path = Path(path).resolve() if path else None
        self.asset_root = Path(asset_root) if asset_root else (projects.asset_root(self.doc,self.path) if self.path else ROOT / 'game')
        self.saved = copy.deepcopy(self.doc)
        self.disk_hash = digest(self.path) if self.path else None
        self.history = core.History(self.doc)
        self._merge_key = None
        self._merge_time = 0
        self._cache = core.stage.StateCache(self.doc.get('characters', {}))
        self.revision = 0
        self._origins = {}

    @classmethod
    def open(cls, path, asset_root=None):
        path=projects.project_file(path)
        return cls(core.load_project(path), path, asset_root)

    @classmethod
    def new(cls):
        doc = core.new_project()
        doc['title'] = '未命名作品'
        doc['nodes'][0]['changes'] = paper.reading_layout(1600, 900)
        doc['nodes'][0]['changes']['scene']['four_sides'] = True
        doc['nodes'][0]['changes']['dialogue'].update(text='', speaker='', visible=True)
        return cls(doc)

    @classmethod
    def recover(cls, path):
        snapshot = json.loads(Path(path).read_text(encoding='utf-8'))
        document = cls(snapshot['document'],snapshot['path'],snapshot['asset_root'])
        issues = core.validate(document.doc)
        if issues: raise ValueError('恢复草稿格式错误：'+str(issues[0]))
        document.saved = (cls.open(document.path).doc if document.path and document.path.exists() else cls.new().doc)
        document.disk_hash = snapshot['base_hash']
        return document

    @property
    def dirty(self): return self.doc != self.saved

    def preview_at(self,index):
        import hs_flow
        if index<0 or 'flow' not in self.doc:return self,index
        if getattr(self,'_route_revision',None)!=self.revision:
            self._route_revision=self.revision;self._route_linear=hs_flow.linear(self.doc);self._route_previews={}
        if self._route_linear:return self,index
        if index not in self._route_previews:
            from .flow_runtime import RouteDocument
            trail=hs_flow.preview_trail(self.doc,self.doc['nodes'][index]['id'])
            if len(self._route_previews)>=4:self._route_previews.pop(next(iter(self._route_previews)))
            self._route_previews[index]=RouteDocument(self,trail)
        preview=self._route_previews[index];return preview,len(preview.doc['nodes'])-1

    def state(self, index):
        preview,position=self.preview_at(index)
        if preview is not self:return preview.state(position)
        return self._cache.get(self.runtime_nodes(index), index)

    def runtime_nodes(self,end=None):
        if not self.doc.get('ui_templates'): return self.doc['nodes']
        if not hasattr(self,'_compiler'): self._compiler=core.templates.CompileCache(self.doc.get('characters',{}))
        return self._compiler.get(self.doc,len(self.doc['nodes'])-1 if end is None else end)

    def template(self,index): return core.templates.selected(self.doc,index)

    def ensure_templates(self,index=0):
        if not self.doc.get('ui_templates'):
            self.doc['ui_templates']=core.templates.presets(self.state(index)); self._changed()

    def update_template(self,key,value,merge=False):
        self.doc.setdefault('ui_templates',{})[key]=copy.deepcopy(value)
        self._changed(('template',key) if merge else None)

    def group_indices(self,index):
        import hs_flow
        graph=self.flow();group=hs_flow.parent(graph,hs_flow.owner(graph,self.doc['nodes'][index]['id']))
        ids={step for block in hs_flow.descendants(graph,group) for step in block.get('steps',[])}
        return [i for i,n in enumerate(self.doc['nodes']) if n['id'] in ids]

    def apply_ui_template(self,key,index,scope='step'):
        if key and key not in self.doc.get('ui_templates',{}): raise ValueError('模板不存在')
        if key and key in self.doc.get('game_ui',{}).get('pages',{}).values():raise ValueError('游戏页面通过游戏入口访问，不应用到剧情步骤。')
        members=set(self.group_indices(index))
        for i,n in enumerate(self.doc['nodes']):
            if scope=='project' or scope=='chapter' and i in members or i==index: n['ui_template']=key
        self._changed()

    def set_ui_value(self,index,component,field,value):
        n=self.doc['nodes'][index]; n.setdefault('ui_values',{}).setdefault(component,{})[field]=value
        self._changed(('ui-value',n['id'],component,field))

    def flow(self):
        import hs_flow
        key=self.revision
        if getattr(self,'_flow_revision',None)!=key:
            self._flow_graph=hs_flow.get(self.doc);self._flow_revision=key
        return self._flow_graph

    def edit_flow(self,operation,*args):
        import hs_flow
        graph=copy.deepcopy(self.flow())
        result=hs_flow.edit(self.doc,graph,operation,*args)
        problems=hs_flow.validate(dict(self.doc,flow=graph))
        if problems:raise ValueError(problems[0])
        if self.doc.get('flow')==graph:return result
        self.doc['flow']=graph
        if operation=='connect' and args[:2]==('entry','next'):
            entry=hs_flow.node(graph,args[2])
            if entry and entry.get('steps'):self.doc.setdefault('game_ui',{})['start']=entry['steps'][0]
        self._changed();return result

    def text_target(self, index):
        n = self.doc['nodes'][index]
        intrinsic = {'say': 'dialogue', 'scene_text': 'scene.text', 'subtitle': 'subtitle', 'memory': 'memory.text'}
        if n['kind'] in intrinsic: return intrinsic[n['kind']]
        for target in ('dialogue', 'scene.text', 'memory.text', 'subtitle'):
            if 'text' in (n['changes'].get(target) or {}): return target
        return 'dialogue'

    def text(self, index):
        n = self.doc['nodes'][index]; target = self.text_target(index)
        patch = n['changes'].get(target) or {}
        if 'text' in patch: return patch['text']
        return n['text'] if n['kind'] in ('say', 'scene_text', 'subtitle', 'memory') else ''

    def speaker(self, index):
        n = self.doc['nodes'][index]
        patch=n['changes'].get('dialogue') or {}
        if 'speaker' in patch: return patch['speaker']
        return n['speaker'] if n['kind']=='say' else self.state(index)['dialogue']['speaker']

    def _changed(self, merge_key=None):
        previous=self.history.items[self.history.index]
        if 'flow' in self.doc:
            import hs_flow
            graph=self.doc['flow']
            if previous['nodes']!=self.doc['nodes']:hs_flow.sync_steps(graph,previous['nodes'],self.doc['nodes'])
            start=self.doc.get('game_ui',{}).get('start','')
            if start!=previous.get('game_ui',{}).get('start',''):
                step=start or self.doc['nodes'][0]['id']
                if hs_flow.owner(graph,step):hs_flow.connect(graph,'entry','next',hs_flow.split(graph,step))
            if previous.get('ui_templates')!=self.doc.get('ui_templates') or previous.get('game_ui',{}).get('pages')!=self.doc.get('game_ui',{}).get('pages'):
                ports={p['id']:{b['id'] for b in p['buttons']} for p in hs_flow.pages(self.doc)}
                graph['edges']=[e for e in graph['edges'] if not e['source'].startswith('page:') or e['port'] in ports.get(e['source'],set())]
        start=0
        if previous.get('ui_templates')==self.doc.get('ui_templates') and previous.get('characters')==self.doc.get('characters'):
            start=next((i for i,(a,b) in enumerate(zip(previous['nodes'],self.doc['nodes'])) if a!=b),min(len(previous['nodes']),len(self.doc['nodes'])))
        self._cache.invalidate(start); self._cache.library=self.doc.get('characters',{})
        for entries in self._origins.values(): del entries[start:]
        if hasattr(self,'_compiler'): self._compiler.invalidate(start,self.doc.get('characters',{}))
        now = time.monotonic()
        can_merge = (merge_key is not None and merge_key == self._merge_key and now-self._merge_time < 1.2
                     and self.history.index > 0 and self.history.index == len(self.history.items)-1)
        if can_merge: self.history.items[self.history.index] = copy.deepcopy(self.doc)
        else: self.history.record(self.doc)
        self._merge_key, self._merge_time = merge_key, now
        self.revision += 1

    def break_merge(self): self._merge_key = None

    def set_text(self, index, text, merge=False):
        n = self.doc['nodes'][index]
        if text == self.text(index): return
        target = self.text_target(index)
        if n['kind'] in ('say', 'scene_text', 'subtitle', 'memory') and 'text' not in (n['changes'].get(target) or {}):
            n['text'] = text
        else:
            if n['changes'].get(target) is None: n['changes'][target] = {}
            n['changes'][target].update(text=text, visible=True)
        self._changed(('text', n['id']) if merge else None)

    def set_object_text(self,index,target,text):
        n=self.doc['nodes'][index]
        if n['changes'].get(target) is None: n['changes'][target]={}
        n['changes'][target].update(text=text,visible=True)
        self._changed(('object-text',n['id'],target))

    def set_speaker(self, index, speaker, merge=False):
        if speaker == self.speaker(index): return
        n = self.doc['nodes'][index]
        if n['kind'] == 'say' and 'speaker' not in (n['changes'].get('dialogue') or {}): n['speaker'] = speaker
        else:
            if n['changes'].get('dialogue') is None: n['changes']['dialogue'] = {}
            n['changes']['dialogue']['speaker'] = speaker
        self._changed(('speaker', n['id']) if merge else None)

    def set_patch(self, index, target, patch):
        changes = self.doc['nodes'][index]['changes']
        if changes.get(target) is None: changes[target] = {}
        changes[target].update(patch)
        self._changed()

    def add_actor(self,index,label,asset=''):
        target='actor:'+core.new_node()['id']
        self.set_patch(index,target,dict(parent='scene',label=label,asset=asset,visible=True,added=True,
                                       x=.5,y=1.0,w=.25,h=.8,anchor_x=.5,anchor_y=1.0,fit='contain'))
        return target

    def can_remove_object(self,index,target):
        obj=self.state(index).get(target)
        if not obj or not obj.get('added') or target in ('scene','dialogue'): return False
        template=self.template(index)
        if template:
            component=core.templates.bound_component(template,target)
            if target.startswith('actor:'): return core.templates.allowed(component,'actors')
            if component is not None: return False
        return target.startswith(('actor:','image:','image_text:')) or target in ('scene.image','cg','memory','subtitle','scene.text','memory.text')

    def remove_object(self,index,target):
        if not self.can_remove_object(index,target): return
        targets={target,*core.stage.linked_targets(self.state(index),target)}
        node=self.doc['nodes'][index]
        for key in targets: node['changes'][key]=None
        node['animations']=[a for a in node['animations'] if a['target'] not in targets]
        self._changed()

    def inherit_property(self, index, target, fields):
        patch = self.doc['nodes'][index]['changes'].get(target)
        if isinstance(patch, dict):
            for field in fields: patch.pop(field, None)
            if not patch: self.doc['nodes'][index]['changes'].pop(target)
            self._changed()

    def set_node(self, index, **values):
        self.doc['nodes'][index].update(values); self._changed()

    def set_audio(self, index, channel, action, asset='', **values):
        n = self.doc['nodes'][index]
        n['audio'] = [cue for cue in n['audio'] if cue['channel'] != channel]
        if action != 'inherit': n['audio'].append(core.stage.new_audio(channel, action=action, asset=asset, **values))
        self._changed()

    def insert_step(self, after, fresh=False):
        previous = self.doc['nodes'][after]
        n = core.new_node('step', chapter=previous['chapter'], reset_visuals=fresh,
                          changes={'dialogue': dict(text='', speaker=self.speaker(after), visible=True)})
        if previous.get('ui_template'): n['ui_template']=previous['ui_template']
        if fresh and self.state(after)['scene']['reading_ui']:
            n['changes'].update(paper.reading_layout(1600, 900))
            n['changes']['scene']['four_sides'] = self.state(after)['scene']['four_sides']
            n['changes']['dialogue'].update(text='', speaker=self.speaker(after), visible=True)
        self.doc['nodes'].insert(after+1, n); self._changed(); return after+1

    def duplicate_step(self, index):
        n = copy.deepcopy(self.doc['nodes'][index]); n['id'] = core.new_node()['id']
        self.doc['nodes'].insert(index+1, n); self._changed(); return index+1

    def delete_steps(self, indexes):
        chosen = set(indexes)
        self.check_step_removal(chosen)
        self.doc['nodes'] = [n for i, n in enumerate(self.doc['nodes']) if i not in chosen] or self.new().doc['nodes']
        self._changed()

    def check_step_removal(self,indexes):
        ids={self.doc['nodes'][i]['id'] for i in indexes}
        game=self.doc.get('game_ui',{})
        if game.get('start') in ids or any(c.get('unlock') in ids for c in game.get('gallery',[])):raise ValueError('此步骤是游戏入口或 CG 解锁条件。请先在 UI 模板窗口调整，再删除或合并。')
        values=[c for t in self.doc.get('ui_templates',{}).values() for c in t['components'] if c['kind']=='button']
        values += [v for i,n in enumerate(self.doc['nodes']) if i not in indexes for v in n.get('ui_values',{}).values()]
        if any(v.get('destination') in ids for v in values): raise ValueError('此步骤是模板按钮的跳转目标。请先调整按钮目标，再删除或合并。')

    def move_step(self, source, destination):
        destination = max(0, min(destination, len(self.doc['nodes'])-1))
        n = self.doc['nodes'].pop(source); self.doc['nodes'].insert(destination, n)
        self._changed(); return destination

    def split_step(self, index, position):
        text = self.text(index); previous = copy.deepcopy(self.doc)
        self.set_text(index, text[:position].rstrip())
        new_index = self.insert_step(index)
        self.set_text(new_index, text[position:].lstrip())
        result = copy.deepcopy(self.doc)
        while self.history.items[self.history.index] != previous: self.history.undo()
        self.doc = result; self._changed(); return new_index

    def replace_text(self, query, replacement):
        if not query: return 0
        count = 0
        for i, n in enumerate(self.doc['nodes']):
            text = self.text(i)
            if query not in text: continue
            count += text.count(query); text = text.replace(query, replacement)
            target = self.text_target(i)
            if n['kind'] in ('say', 'scene_text', 'subtitle', 'memory') and 'text' not in (n['changes'].get(target) or {}): n['text'] = text
            else: n['changes'][target] = dict(n['changes'].get(target) or {}, text=text, visible=True)
        if count: self._changed()
        return count

    def undo(self):
        self._origins.clear()
        self.doc = self.history.undo(); self._cache = core.stage.StateCache(self.doc.get('characters', {})); self.break_merge(); self.revision += 1
        if hasattr(self,'_compiler'): self._compiler.invalidate(0,self.doc.get('characters',{}))

    def redo(self):
        self._origins.clear()
        self.doc = self.history.redo(); self._cache = core.stage.StateCache(self.doc.get('characters', {})); self.break_merge(); self.revision += 1
        if hasattr(self,'_compiler'): self._compiler.invalidate(0,self.doc.get('characters',{}))

    def origin(self, index, target, field):
        preview,position=self.preview_at(index)
        if preview is not self:
            origin=preview.origin(position,target,field)
            if origin is None:return None
            ident=preview.doc['nodes'][origin]['id'];return next(i for i,n in enumerate(self.doc['nodes']) if n['id']==ident)
        entries=self._origins.setdefault((target,field),[])
        if index<len(entries): return entries[index][0] if index>=0 else None
        origin,before=entries[-1] if entries else (None,self.state(-1).get(target,{}).get(field))
        for i in range(len(entries),index+1):
            current = self.state(i).get(target, {}).get(field)
            if current != before or field in (self.doc['nodes'][i]['changes'].get(target) or {}) or self.doc['nodes'][i]['reset_visuals']: origin=i
            before=current
            entries.append((origin,current))
        return origin

    def impact(self, index):
        end = index
        for i in range(index+1, len(self.doc['nodes'])):
            if self.doc['nodes'][i]['reset_visuals']: break
            end = i
        return end

    def asset_path(self, relative):
        if not core.stage.valid_path(relative): raise ValueError('素材路径必须位于工程内')
        for root in (self.asset_root, ROOT / 'game'):
            path = root / relative
            if path.is_file(): return path
        return self.asset_root / relative

    def assets(self):
        paths = set()
        for root in ((self.asset_root/'assets' if projects.managed(self.doc) else self.asset_root), ROOT / 'game/assets/parchment'):
            if not root.exists(): continue
            base = ROOT / 'game' if root == ROOT / 'game/assets/parchment' else self.asset_root
            for path in root.rglob('*'):
                if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES | AUDIO_SUFFIXES | FONT_SUFFIXES:
                    paths.add(path.relative_to(base).as_posix())
        paths.update(asset for asset in self.references() if self.asset_path(asset).is_file())
        return sorted(paths)

    def references(self):
        result = set()
        def visit(value):
            if isinstance(value,dict):
                for key,item in value.items():
                    if key in ASSET_FIELDS and isinstance(item,str) and item: result.add(item)
                    else: visit(item)
            elif isinstance(value,list):
                for item in value: visit(item)
        visit(self.doc)
        for index in range(len(self.doc['nodes'])): result.update(self.used_assets(index))
        return result

    def used_assets(self, index):
        state = self.state(index); result = set()
        for key, obj in state.items():
            if key.startswith('_') or not isinstance(obj, dict) or not obj.get('visible'): continue
            for field in ASSET_FIELDS:
                if obj.get(field): result.add(obj[field])
        for channel, cue in state['_audio'].items():
            if channel != 'sound' and cue.get('asset'): result.add(cue['asset'])
        n = self.doc['nodes'][index]
        for cue in n['audio']:
            if cue.get('action') == 'play' and cue['asset']: result.add(cue['asset'])
        if n['kind'] == 'sound' and n['asset']: result.add(n['asset'])
        return result

    def asset_usage(self, relative):
        return [i for i in range(len(self.doc['nodes'])) if relative in self.used_assets(i)]

    def asset_directory(self, relative='assets'):
        if not core.stage.valid_path(relative): raise ValueError('请选择项目 assets 内的文件夹')
        directory=self.asset_root/relative; root=(self.asset_root/'assets').resolve()
        if not directory.resolve().is_relative_to(root): raise ValueError('请选择项目 assets 内的文件夹')
        return directory

    def create_asset_folder(self,parent,name):
        name=name.strip()
        if not name or name in ('.','..') or any(c in name for c in '/\\\0:'):
            raise ValueError('请输入有效的文件夹名称，不包含斜线或冒号。')
        directory=self.asset_directory(parent)/name
        directory.mkdir(parents=True)
        return directory.relative_to(self.asset_root).as_posix()

    def import_asset(self, source, directory=None):
        source = Path(source)
        if source.suffix.lower() not in IMAGE_SUFFIXES | AUDIO_SUFFIXES | FONT_SUFFIXES: raise ValueError('请选择图片、声音或字体素材')
        kind='images' if source.suffix.lower() in IMAGE_SUFFIXES else ('audio' if source.suffix.lower() in AUDIO_SUFFIXES else 'fonts')
        directory=self.asset_directory(directory or 'assets/'+(kind if projects.managed(self.doc) else 'imported'))
        directory.mkdir(parents=True, exist_ok=True)
        destination = directory / source.name
        if destination.resolve() != source.resolve():
            count = 2
            while destination.exists() and digest(destination) != digest(source):
                destination = directory / (source.stem + '-' + str(count) + source.suffix); count += 1
            if not destination.exists(): shutil.copy2(source, destination)
        return destination.relative_to(self.asset_root).as_posix()

    def relink_asset(self, old, new):
        def replace(value):
            if isinstance(value, dict):
                for key, item in value.items():
                    if key in ASSET_FIELDS and item == old: value[key] = new
                    else: replace(item)
            elif isinstance(value, list):
                for item in value: replace(item)
        replace(self.doc); self._changed()

    def apply_template(self, name, scope='project', index=0, font=None, size=None):
        if name not in ('four_sides', 'reading', 'existing'): raise ValueError('未知模板')
        indexes = list(range(len(self.doc['nodes']))) if scope=='project' else self.group_indices(index)
        geometry = set(core.stage.GEOMETRY) | {'anchor_x', 'anchor_y', 'padding', 'box', 'border', 'frame', 'size', 'line_spacing', 'reading_ui', 'dialogue_style', 'name_size', 'portrait_visible', 'name_visible', 'font'}
        patches = paper.reading_layout(1600, 900) if name != 'existing' else {}
        boundaries = {i+1: copy.deepcopy(self.state(i+1)) for i in indexes if i+1<len(self.doc['nodes']) and i+1 not in indexes}
        for i in indexes:
            n = self.doc['nodes'][i]
            for target in patches:
                patch = n['changes'].get(target)
                if isinstance(patch, dict):
                    for field in geometry: patch.pop(field, None)
            if i == indexes[0] or n['reset_visuals']:
                for target, patch in patches.items():
                    n['changes'][target] = dict(n['changes'].get(target) or {}, **patch)
                if name != 'existing': n['changes']['scene']['four_sides'] = name == 'four_sides'
            if font or size:
                if n['changes'].get('dialogue') is None: n['changes']['dialogue'] = {}
                patch = n['changes']['dialogue']
                if font: patch['font'] = font
                if size: patch['size'] = size
        for boundary,state in boundaries.items():
            changes = self.doc['nodes'][boundary]['changes']
            for target in set(patches) | ({'dialogue'} if font or size else set()):
                fields = set(patches.get(target,{}))
                if target=='dialogue': fields.update(({'font'} if font else set())|({'size'} if size else set()))
                if target=='scene' and name!='existing': fields.add('four_sides')
                previous = {field:state[target][field] for field in fields}
                changes[target] = dict(changes.get(target) or {},**previous)
        self._changed()

    def save(self, path=None, copy_assets=False):
        target = Path(path).resolve() if path else self.path
        if target is None: raise ValueError('请先选择工程保存位置')
        if target == self.path and digest(target) != self.disk_hash: raise ValueError('工程文件已被外部修改，请另存为或重新读取，避免覆盖其他修改。')
        if copy_assets and target != self.path:
            destination = target.parent if projects.managed(self.doc) else target.parent/'game'
            assets = self.references()
            from .scripts import project_scripts
            assets.update(p.relative_to(self.asset_root).as_posix() for p in project_scripts(self))
            if projects.managed(self.doc) and self.asset_root!=ROOT/'game':
                for name in ('assets','sources','scripts'):
                    assets.update(p.relative_to(self.asset_root).as_posix() for p in (self.asset_root/name).rglob('*') if p.is_file())
            for asset in assets:
                source = self.asset_path(asset); copied = destination / asset
                if source.is_file() and copied.is_file() and digest(source)!=digest(copied):
                    raise ValueError('目标文件夹已有不同的同名素材：'+asset+'。请选择新的工程文件夹。')
            for asset in assets:
                source = self.asset_path(asset); copied = destination / asset
                if source.is_file() and source.resolve() != copied.resolve():
                    copied.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(source, copied)
        core.save_project(target, self.doc)
        if copy_assets and target != self.path: self.asset_root = destination
        self.path = target; self.disk_hash = digest(target); self.saved = copy.deepcopy(self.doc); self.break_merge()

    def write_recovery(self, path):
        atomic_json(path, dict(path=str(self.path) if self.path else None, asset_root=str(self.asset_root),
                              base_hash=self.disk_hash, document=self.doc))

    def script(self): return core.export_script(self.doc)
