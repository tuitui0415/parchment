"""Character library: one body per outfit/pose, independent expression heads."""
import math

SELECTION = ('character_id', 'outfit', 'pose', 'expression')
DRAW_DEFAULTS = dict(head_asset='', head_x=0.0, head_y=0.0, head_w=1.0, head_h=1.0,
                     head_source_x=0.0, head_source_y=0.0, head_source_w=1.0, head_source_h=1.0,
                     head_clear_x=0.0, head_clear_y=0.0, head_clear_w=0.0, head_clear_h=0.0)
DEFAULTS = dict(DRAW_DEFAULTS, character_id='', outfit='', pose='', expression='')
NUMBERS = {k: ((.001, 1) if k.startswith('head_source_') and k.endswith(('_w','_h')) else
               (.001, 3) if k in ('head_w','head_h') else
               (-2, 2) if k in ('head_x','head_y') else (0, 1))
           for k in DRAW_DEFAULTS if k != 'head_asset'}


def options(library, character_id, field, current):
    appearances = library.get(character_id, {}).get('appearances', [])
    if field == 'outfit': return list(dict.fromkeys(a['outfit'] for a in appearances))
    appearances = [a for a in appearances if a['outfit'] == current.get('outfit')]
    if field == 'pose': return [a['pose'] for a in appearances]
    appearance = next((a for a in appearances if a['pose'] == current.get('pose')), {})
    return [e['name'] for e in appearance.get('expressions', [])]


def select(library, character_id, current, **changes):
    result = dict(current, character_id=character_id)
    for field in ('outfit', 'pose', 'expression'):
        choices = options(library, character_id, field, result)
        value = changes.get(field, result.get(field))
        if not choices: raise ValueError('请先在角色库中添加服装、姿势和表情')
        if field in changes and value not in choices: raise ValueError('角色组合不存在：'+str(value))
        result[field] = value if value in choices else choices[0]
    return {key: result[key] for key in SELECTION}


def resolve(library, obj):
    character = library.get(obj['character_id'])
    if not character: raise ValueError('角色不存在：'+obj['character_id'])
    appearance = next((a for a in character['appearances'] if
                       a['outfit'] == obj['outfit'] and a['pose'] == obj['pose']), None)
    if not appearance: raise ValueError('角色的服装 / 姿势不存在')
    expression = next((e for e in appearance['expressions'] if e['name'] == obj['expression']), None)
    if not expression: raise ValueError('角色表情不存在：'+obj['expression'])
    result = dict(DRAW_DEFAULTS, asset=appearance['asset'], label=character['name'])
    for key in ('head_clear_x','head_clear_y','head_clear_w','head_clear_h'):
        result[key] = appearance.get(key, result[key])
    result['head_asset'] = expression['asset']
    for key in DRAW_DEFAULTS:
        if key.startswith('head_clear_') or key == 'head_asset': continue
        result[key] = expression.get(key[5:], result[key])
    return result


def validate(library, assets=None):
    issues = []
    if not isinstance(library, dict): return ['角色库必须是字典']
    def path(value, required=False):
        if not isinstance(value,str) or required and not value: return False
        if value.startswith(('/', '\\')) or ':' in value or '..' in value.replace('\\','/').split('/'): return False
        return not value or assets is None or value in assets
    def rect(row, mapping):
        for field, key in mapping.items():
            low, high = NUMBERS[key]
            value = row.get(field,DRAW_DEFAULTS[key])
            if type(value) not in (int,float) or not math.isfinite(value) or not low <= value <= high: return False
        return True
    for cid, character in library.items():
        label = '角色 '+str(cid)+'：'
        if not isinstance(cid,str) or not cid or not isinstance(character,dict) or not isinstance(character.get('name'),str) or not character['name'].strip():
            issues.append(label+'名称错误'); continue
        appearances = character.get('appearances')
        if not isinstance(appearances,list): issues.append(label+'服装姿势列表错误'); continue
        seen = set()
        for a in appearances:
            if not isinstance(a,dict) or any(not isinstance(a.get(k),str) or not a[k].strip() for k in ('outfit','pose')):
                issues.append(label+'服装 / 姿势名称错误'); continue
            combo = (a['outfit'],a['pose'])
            if combo in seen: issues.append(label+'服装 / 姿势重复')
            seen.add(combo)
            if not path(a.get('asset'),True): issues.append(label+'身体素材缺失或路径错误')
            if not rect(a,{k:k for k in NUMBERS if k.startswith('head_clear_')}): issues.append(label+'原头部移除区域错误')
            expressions = a.get('expressions')
            if not isinstance(expressions,list) or not expressions: issues.append(label+'至少需要一个表情'); continue
            names = set()
            for e in expressions:
                if not isinstance(e,dict) or not isinstance(e.get('name'),str) or not e['name'].strip():
                    issues.append(label+'表情名称错误'); continue
                if e['name'] in names: issues.append(label+'表情重复')
                names.add(e['name'])
                if not path(e.get('asset')): issues.append(label+'头部素材缺失或路径错误')
                valid_rect = rect(e,{k[5:]:k for k in NUMBERS if not k.startswith('head_clear_')})
                if not valid_rect: issues.append(label+'头部对齐区域错误')
                elif any(e.get('source_'+axis,0)+e.get('source_'+size,1)>1.000001 for axis,size in (('x','w'),('y','h'))):
                    issues.append(label+'头部素材取景超出图片')
    return issues
