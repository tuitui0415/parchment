"""Engine-independent project format and safe Ren'Py source export."""
import copy
import json
import math
import os
import re
import shutil
import uuid
import hs_scene as stage
import hs_characters as characters
import hs_templates as templates
import hs_flow as flow

KINDS = {'say': '对白 / 旁白', 'hide_dialogue': '隐藏对话框',
         'scene': '背景 / 清场', 'cg': 'CG 覆盖', 'hide_cg': '关闭 CG',
         'show': '显示立绘', 'hide': '移除立绘', 'clear': '清空立绘',
         'music': '背景音乐', 'ambience': '环境声', 'sound': '音效',
         'stop': '停止声音', 'memory': '回忆叠加', 'effect': '画面特效', 'wait': '等待'}
KINDS.update(step='演出步骤', scene='图片场景', scene_text='场景文字', layout='构图变化',
             subtitle='独立字幕', hide_memory='关闭回忆', hide_subtitle='关闭字幕')
IMAGE_KINDS = ('scene', 'cg', 'show', 'memory')
AUDIO_KINDS = ('music', 'ambience', 'sound')
EFFECTS = {'none': '无', 'dissolve': '溶解', 'flash': '白光',
           'shake': '抖动', 'blur': '模糊', 'black': '黑场',
           'flicker': '闪烁', 'blink': '眨眼'}
NUMBERS = {'x': (0, 1), 'y': (0, 1), 'zoom': (.05, 3), 'duration': (0, 60),
           'fade': (0, 10), 'volume': (0, 1), 'strength': (0, 30),
           'text_speed': (1, 200), 'text_strength': (0, 20)}
STRINGS = ('id', 'kind', 'chapter', 'speaker', 'text', 'asset', 'tag', 'effect', 'channel', 'notes')

def new_node(kind='say', **kwargs):
    if kind not in KINDS:
        raise ValueError('不支持的节点类型')
    node = dict(id=uuid.uuid4().hex[:12], kind=kind, chapter='第一章 序章',
                speaker='', text='', asset='', tag='actor', x=.5, y=1.0,
                zoom=1.0, duration=0.0, fade=.4, volume=.7, strength=8.0,
                loop=kind != 'sound', effect='none', channel='music', notes='',
                typewriter=False, text_speed=35.0,
                text_shake=False, text_strength=3.0)
    if kind in ('wait', 'memory', 'effect'): node['duration'] = 2.0
    node.update(kwargs)
    stage.node_defaults(node)
    return node

def new_project():
    return dict(version=2, title='未命名演出', nodes=[new_node('step', reset_visuals=True, fade=0)])

def normalize_project(doc):
    if not isinstance(doc, dict) or doc.get('version') not in (1, 2): return doc
    legacy = doc['version'] == 1
    nodes = doc.get('nodes', []) if isinstance(doc, dict) else []
    if not isinstance(nodes, list):
        return doc
    for node in nodes:
        if isinstance(node, dict):
            node.setdefault('typewriter', False)
            node.setdefault('text_speed', 35.0)
            node.setdefault('text_shake', False)
            node.setdefault('text_strength', 3.0)
            if 'kind' in node and 'duration' in node: stage.node_defaults(node, legacy)
    doc['version'] = 2
    return doc

def validate(doc, assets=None):
    if not isinstance(doc, dict) or doc.get('version') not in (1, 2):
        return ['工程格式或版本不受支持']
    if not isinstance(doc.get('title'), str) or not isinstance(doc.get('nodes'), list):
        return ['工程缺少标题或节点列表']
    if not doc['nodes']: return ['请至少添加一个节点']
    issues, seen = characters.validate(doc.get('characters', {}), assets)+templates.validate(doc,assets)+flow.validate(doc), set()
    for i, n in enumerate(doc['nodes']):
        prefix = '节点 %d：' % (i+1)
        if not isinstance(n, dict):
            issues.append(prefix+'节点必须是对象'); continue
        if any(not isinstance(n.get(k), str) for k in STRINGS):
            issues.append(prefix+'文字字段缺失或类型错误'); continue
        if not re.fullmatch('[a-f0-9]{12}', n['id']) or n['id'] in seen:
            issues.append(prefix+'节点 ID 错误或重复')
        seen.add(n['id'])
        if n['kind'] not in KINDS: issues.append(prefix+'未知类型')
        if n['kind'] in ('show', 'hide') and not re.fullmatch(r'\S+', n['tag']):
            issues.append(prefix+'角色标识必须非空且不能含空白')
        if n['effect'] not in EFFECTS: issues.append(prefix+'未知特效')
        if n['channel'] not in AUDIO_KINDS: issues.append(prefix+'未知声音轨道')
        if not isinstance(n.get('loop'), bool): issues.append(prefix+'循环开关错误')
        if not isinstance(n.get('typewriter'), bool) or not isinstance(n.get('text_shake'), bool):
            issues.append(prefix+'文字效果开关错误')
        for k, (low, high) in NUMBERS.items():
            v = n.get(k)
            if doc['version'] == 2 and k in ('x', 'y', 'zoom'):
                low, high = stage.OBJECT_NUMBERS[k]
            if type(v) not in (int, float) or not math.isfinite(v) or not low <= v <= high:
                issues.append(prefix+k+' 数值超出范围')
        asset = n['asset']
        if asset and (asset.startswith(('/', '\\')) or '..' in asset.replace('\\', '/').split('/') or ':' in asset):
            issues.append(prefix+'素材必须为 game 内相对路径')
        if n['kind'] in IMAGE_KINDS + AUDIO_KINDS and assets is not None:
            # Empty visual assets intentionally show a placeholder; audio requires a file.
            if (asset and asset not in assets) or (not asset and n['kind'] in AUDIO_KINDS):
                issues.append(prefix+'素材缺失：'+(asset or '未选择声音'))
        if doc['version'] == 2:
            issues.extend(prefix+problem for problem in stage.validate_node(n, assets))
    if not issues:
        state = stage.initial_state()
        for i, n in enumerate(doc['nodes']):
            try: state = stage.apply_node(state,n,doc.get('characters', {}))
            except ValueError as error:
                issues.append('节点 %d：%s' % (i+1,error)); break
    return issues


def change_character(doc, index, target, patch):
    """Plan one undoable edit, repairing only this instance's inherited choices."""
    candidate = dict(doc, nodes=list(doc['nodes']))
    candidate['nodes'][index] = copy.deepcopy(doc['nodes'][index])
    candidate['nodes'][index]['changes'].setdefault(target, {}).update(patch)
    library = doc.get('characters', {})
    state = stage.build_state(doc['nodes'], index-1, library)
    original = stage.apply_node(state, doc['nodes'][index], library).get(target, {})
    old_role = original.get('character_id', '')
    new_role = patch.get('character_id', old_role)
    adjusted = 0
    for i in range(index, len(doc['nodes'])):
        node = candidate['nodes'][i]
        current = node['changes'].get(target, {})
        if i > index:
            if node['reset_visuals'] or current is None or node['kind'] == 'clear': break
            if node['kind'] == 'scene' and node['clear_scene']: break
            if node['kind'] == 'hide' and target == 'actor:'+node['tag']: break
            # Old expression pickers copied the same role ID into every patch.
            # Only a different role (or explicit detachment) ends inheritance.
            if 'character_id' in current and (current['character_id'] != old_role or not current['character_id']):
                if current['character_id']:
                    original = stage.build_state(doc['nodes'], i, library)[target]
                    inherited = stage.apply_node(state, node)[target]
                    choices = {key:original[key] for key in characters.SELECTION if inherited[key] != original[key]}
                    if choices:
                        node = copy.deepcopy(node)
                        node['changes'][target].update(choices)
                        candidate['nodes'][i] = node
                        adjusted += 1
                break
        state = stage.apply_node(state, node)
        obj = state.get(target)
        if obj is None or not new_role: break
        selection = characters.select(library, new_role, obj)
        values = dict(selection, **characters.resolve(library, selection))
        corrections = {key:value for key,value in values.items() if obj.get(key) != value}
        if corrections:
            if i > index:
                node = copy.deepcopy(node)
                candidate['nodes'][i] = node
                adjusted += 1
            node['changes'].setdefault(target, {}).update(corrections)
            obj.update(corrections)
    return candidate, adjusted


def resolved_nodes(doc):
    """Freeze library choices into runtime payloads; preview and export share it."""
    state = stage.initial_state()
    result = []
    for node in templates.compile_nodes(doc):
        before, state = state, stage.apply_node(state,node,doc.get('characters', {}))
        payload = copy.deepcopy(node)
        for target, obj in state.items():
            if not target.startswith('actor:') or not obj['character_id']: continue
            draw = characters.resolve(doc.get('characters', {}),obj)
            old = before.get(target,{})
            if any(obj[key] != old.get(key) for key in characters.SELECTION) or any(value != old.get(key) for key,value in draw.items()):
                payload['changes'].setdefault(target,{}).update(draw)
        result.append(payload)
    return result

def save_project(path, doc):
    problems = validate(doc)
    if problems: raise ValueError('\n'.join(problems))
    path = os.fspath(path)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    temp = path+'.tmp'
    try:
        with open(temp, 'w', encoding='utf-8') as f:
            json.dump(doc, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.flush(); os.fsync(f.fileno())
        if os.path.exists(path): shutil.copy2(path, path+'.bak')
        os.replace(temp, path)
    finally:
        if os.path.exists(temp): os.remove(temp)

def load_project(path):
    with open(path, encoding='utf-8') as f: doc = normalize_project(json.load(f))
    issues = validate(doc)
    if issues: raise ValueError('\n'.join(issues))
    return doc

def literal(text):
    return text.replace('[', '[[').replace('{', '{{')

def dialogue_text(node):
    text = literal(node['text'])
    shaders = []
    if node.get('typewriter'):
        shaders.append('typewriter')
    if node.get('text_shake'):
        amount = '%g' % node.get('text_strength', 3.0)
        shaders.append('jitter:u__jitter='+amount+','+amount)
    if shaders:
        text = '{shader='+'|'.join(shaders)+'}'+text+'{/shader}'
    if node.get('typewriter'):
        text = '{cps=%g}' % node.get('text_speed', 35.0)+text+'{/cps}'
    return text

def export_rpy(doc):
    doc = normalize_project(copy.deepcopy(doc))
    issues = validate(doc)
    if issues: raise ValueError('\n'.join(issues))
    if not flow.linear(doc): raise ValueError('此工程包含分支或非线性流程，请使用 parchment 独立游戏播放。旧版线性工程仍可导出 Ren’Py。')
    used={n.get('ui_template') for n in doc['nodes']}
    if doc.get('game_ui'):
        doc['ui_templates']={key:value for key,value in doc.get('ui_templates',{}).items() if key in used}
    for key,t in doc.get('ui_templates',{}).items():
        if key in used and any(b.get('enabled',True) for owner in [t]+t['components'] for b in owner.get('scripts',[])):
            raise ValueError('此工程使用 Godot 功能脚本，Ren’Py 无法执行。请在 parchment 播放；停用功能脚本后可以导出原有 Ren’Py 演出。')
    quote = lambda s: json.dumps(s, ensure_ascii=False)
    lines = ['# Generated by Hermann Studio. Requires hs_runtime.rpy.',
             '# Edit the JSON project in the studio; regeneration replaces this file.',
             'label hs_story:', '    $ hs_reset()']
    nodes=resolved_nodes(doc); has_ui=any(n.get('ui_template') for n in nodes)
    if has_ui:
        for n in nodes:
            n['ui_buttons']=[b for b in n.get('ui_buttons',[]) if b['action'] not in templates.READING_ACTIONS]
        lines += ['    $ hs_ui_entry = "hs_story"','    $ hs_ui_history = []','    $ hs_ui_pending = False','    $ hs_ui_nodes = '+repr(nodes)]
    for index,n in enumerate(nodes):
        if has_ui:
            lines += ['label .ui_'+n['id']+':','    $ hs_ui_enter('+str(index)+')']
        lines.append('    # node '+n['id'])
        payload = {k: v for k, v in n.items() if k != 'breakpoint'}
        lines.append('    $ hs_begin('+('hs_ui_nodes[%d]'%index if has_ui else repr(payload))+')')
        if has_ui:
            lines += ['    show screen hs_ui_buttons(hs_ui_nodes[%d].get("ui_buttons", []), %d)'%(index,index)]
        target = stage.narrative_target(n)
        text_node = bool(target) and n['advance']!='button'
        if text_node:
            lines.append('    $ hs_prepare_text(hs_active_node)')
            lines.append('    if hs_text_visible():')
            # Native say statements retain Ren'Py save/history/rollback checkpoints.
            if n['legacy'] and n['kind'] == 'say':
                text = dialogue_text(n)
                if n['advance'] == 'delay' and n['delay_anchor'] == 'text': text += '{w=%s}{nw}' % n['advance_delay']
                elif n['advance'] in ('immediate', 'complete'): text += '{nw}'
                who = quote(literal(n['speaker']))+' ' if n['speaker'] else ''
                lines.append('        '+who+quote(text or ' ')+(' what_textshader="typewriter"' if n['typewriter'] or n['text_shake'] else ''))
            else:
                lines.append('        $ hs_export_text = hs_node_text(hs_active_node)')
                who = 'hs_scene_character' if target == 'scene.text' else 'hs_dialogue_character'
                lines.append('        '+who+' "[hs_export_text!i]"')
        lines.append('    $ hs_finish_node(hs_active_node, '+('hs_text_visible()' if text_node else 'False')+')')
    lines += ['label .ui_end:','    hide screen hs_ui_buttons'] if has_ui else []
    lines += ['    $ hs_finish_story()', '    $ hs_reset()', '    return', '']
    return '\n'.join(lines)

def export_script(doc, assets=None):
    import hs_script
    doc = normalize_project(copy.deepcopy(doc))
    issues = validate(doc)
    if issues: raise ValueError('\n'.join(issues))
    warnings = validate(doc, assets) if assets is not None else []
    return hs_script.render(doc, warnings)


def save_script(path, doc, assets=None):
    text = export_script(doc, assets)
    path = os.fspath(path)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    try:
        with open(path+'.tmp', 'w', encoding='utf-8') as f: f.write(text)
        if os.path.exists(path): shutil.copy2(path, path+'.bak')
        os.replace(path+'.tmp', path)
    finally:
        if os.path.exists(path+'.tmp'): os.remove(path+'.tmp')
    return path


def visual_state(nodes, end):
    state = dict(background='', sprites={}, cg=None, say=None)
    for n in nodes[:end+1]:
        k = n['kind']
        if k == 'scene': state.update(background=n['asset'], sprites={}, cg=None)
        elif k == 'show': state['sprites'][n['tag']] = n
        elif k == 'hide': state['sprites'].pop(n['tag'], None)
        elif k == 'clear': state['sprites'] = {}
        elif k == 'cg': state['cg'] = n['asset']
        elif k == 'hide_cg': state['cg'] = None
        elif k == 'hide_dialogue': state['say'] = None
        elif k == 'say': state['say'] = n
    return state

class History:
    def __init__(self, doc):
        self.items = [copy.deepcopy(doc)]
        self.index = 0

    @property
    def can_undo(self): return self.index > 0

    @property
    def can_redo(self): return self.index < len(self.items)-1

    def record(self, doc):
        if doc == self.items[self.index]: return
        previous = self.items[self.index]
        by_id = {n['id']: n for n in previous['nodes']}
        nodes = [by_id[n['id']] if n['id'] in by_id and by_id[n['id']] == n else copy.deepcopy(n) for n in doc['nodes']]
        snapshot = {key: copy.deepcopy(value) for key, value in doc.items() if key != 'nodes'}
        snapshot['nodes'] = nodes
        first = next((i for i, pair in enumerate(zip(previous['nodes'], nodes)) if pair[0] != pair[1]), min(len(previous['nodes']), len(nodes)))
        self.items = self.items[:self.index+1]+[snapshot]
        self.items = self.items[-100:]
        self.index = len(self.items)-1
        return first

    def undo(self):
        if self.can_undo: self.index -= 1
        return copy.deepcopy(self.items[self.index])

    def redo(self):
        if self.can_redo: self.index += 1
        return copy.deepcopy(self.items[self.index])
