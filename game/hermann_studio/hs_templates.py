"""UI templates bind layout and capabilities to the same step model."""
import copy
import re
import uuid
import hs_scene as stage
import hs_parchment as paper

# Each component declares the only properties a story step may override.
COMPONENTS={
    'stage':('图片舞台',{'asset':'背景素材','crop':'图片取景','face':'展示面与转面','form':'舞台形态','actors':'角色','animation':'动画'}),
    'body':('正文',{'text':'正文内容','align':'对齐','typewriter':'逐字显示'}),
    'speaker':('说话人',{'text':'说话人内容','align':'对齐'}),
    'decoration':('装饰条',{'mode':'装饰条样式','value':'数值'}),
    'image':('图片',{'asset':'图片素材','crop':'图片取景','animation':'动画'}),
    'frame':('结构框',{'animation':'框线动画'}),
    'text':('文字',{'text':'文字内容','align':'对齐','animation':'动画'}),
    'button':('按钮',{'text':'按钮文字','destination':'目标步骤'}),
    'panel':('游戏功能面板',{})}
KINDS={key:value[0] for key,value in COMPONENTS.items()}
ACTIONS={'next':'下一步','jump':'跳转步骤','back':'返回','quit':'退出游戏'}
GAME_ACTIONS={'new_game':'开始新游戏','continue':'继续游戏','load':'打开读档','save':'打开存档','settings':'打开设置','gallery':'打开 CG 鉴赏','main_menu':'返回主菜单'}
READING_ACTIONS={'reading_log':'回看','reading_auto':'自动','reading_skip':'快进',
                 'reading_save':'存档','reading_load':'读档','reading_settings':'设置'}
GAME_ACTIONS.update(READING_ACTIONS)
ACTIONS.update(GAME_ACTIONS)
PAGE_ROLES={'main_menu':'主菜单','load':'读档','save':'存档','settings':'游戏设置','gallery':'CG 鉴赏','pause':'暂停菜单'}
SINGLE={'stage','body','speaker','decoration'}
LAYOUT=('x','y','w','h','font','size','color','background','border_color','border_width','box','border','padding','align')


def component(kind,**values):
    c=dict(id=uuid.uuid4().hex[:12],kind=kind,name=KINDS[kind],x=.1,y=.1,w=.3,h=.1,
           font='assets/parchment/ZhaohuaTypewriter.ttf',size=28,color='#ffffff',background='#101112',
           border_color='#777777',border_width=1,box=False,border=False,padding=0,align='left',
           asset='',text='',fit='cover',image_zoom=1.0,image_x=.5,image_y=.5,decoration_mode='line',decoration_value=72.0,fields=list(COMPONENTS[kind][1]) if kind not in ('text','button') else (['destination'] if kind=='button' else []),
           four_sides=True,stage_face=0,stage_form='flat',stage_inset=4,scripts=[],typewriter=False,text_speed=35,action='next',destination='',
           hover_background='#303236',pressed_background='#484b50',hit_mask='',hover_only=False,vertical=False,
           label_x=.5,label_y=.5,mask_threshold=.1,hit_polygon=[],panel_kind='load',columns=3,rows=2)
    if kind=='button': c.update(text='按钮',box=True,border=True,align='center',h=.07)
    if kind=='stage': c.update(w=.9,h=.65)
    if kind=='frame': c.update(border=True,border_color='#ededdf')
    if kind=='decoration': c.update(h=.04)
    c.update(values)
    return c


def reading_components(body):
    width=min(.056,body['w']/8);gap=.016;height=.039
    x=body['x']+(body['w']-6*width-5*gap)/2
    y=min(1-height,body['y']+body['h']+.006)
    return [component('button',id=action,action=action,name=text,text=text,
                      x=x+i*(width+gap),y=y,w=width,h=height,box=False,border=False,fields=[],
                      font=body['font'],size=18,color=body['color'],
                      hover_color='#dcc7a1',pressed_color='#aa977b')
            for i,(action,text) in enumerate(READING_ACTIONS.items())]


def has_reading_buttons(template):
    return any(c['kind']=='button' and c['action'] in READING_ACTIONS for c in template['components'])


def target(c):
    if c['kind']=='stage': return 'scene'
    if c['kind']=='body': return 'dialogue'
    if c.get('binding'): return c['binding']
    return ('image:' if c['kind'] in ('image','frame') else 'image_text:')+'ui_'+c['id']


def presets(state=None):
    if state is None:
        state=stage.initial_state()
        for key,patch in paper.reading_layout(1600,900).items(): state[key].update(patch)
        state['scene']['four_sides']=True
    s,d=state['scene'],state['dialogue']; pad=d['padding']; offset=d['name_size']*2.5 if d['dialogue_style']=='reading' else d['size']+12
    common=dict(font=d['font'],color=d['color'])
    parts=[component('frame',id='outline',name='页面外框',x=.05,y=0,w=.9,h=1),
           component('stage',id='stage',x=s['x'],y=s['y'],w=s['w'],h=s['h'],four_sides=s['four_sides'],border=False),
           component('frame',id='stage_frame',name='上方外框',x=s['x'],y=s['y'],w=s['w'],h=s['h']),
           component('speaker',id='speaker',x=d['x']+pad/1600,y=d['y']+pad/900,w=d['w']-2*pad/1600,h=d['name_size']*1.5/900,size=d['name_size'],align=d['name_align'],**common),
           component('decoration',id='rule',x=d['x']+pad/1600,y=d['y']+(d['name_size']*1.75-20)/900,w=d['w']-2*pad/1600,h=40/900,**common),
           component('body',id='body',x=d['x']+pad/1600,y=d['y']+(pad+offset)/900,w=d['w']-2*pad/1600,h=max(.03,d['h']-(2*pad+offset)/900),size=d['size'],align=d['align'],**common)]
    for key in ('subtitle','cg','memory','scene.text','memory.text'):
        obj=state[key]
        if obj['added'] and obj['visible']:
            c=component('image' if stage.is_image(key) else 'text',binding=key,name=obj.get('label') or key,fields=['asset','crop','animation'] if stage.is_image(key) else ['text','align'])
            c.update({k:obj[k] for k in LAYOUT}); c['asset']=obj['asset']; c['text']=obj['text']; parts.append(c)
    menu=[component('text',id='title',name='标题',text='作品名称',x=.15,y=.2,w=.7,h=.15,size=56,align='center'),
          component('button',id='start',text='开始游戏',name='开始游戏',x=.36,y=.5,w=.28,action='jump'),
          component('button',id='quit',text='退出',name='退出',x=.36,y=.61,w=.28,action='quit')]
    return {'reading':dict(name='四面阅读',components=parts,audio=True,click=True),
            'menu':dict(name='开始菜单',components=menu,audio=True,click=False)}


def selected(doc,index):
    if index<0: return None
    key=doc['nodes'][index].get('ui_template','')
    return doc.get('ui_templates',{}).get(key)


def allowed(c,field): return c is not None and field in c['fields']


def bound_component(template,object_id):
    if template is None: return None
    if object_id=='scene.image' or object_id.startswith('actor:'):
        return next((c for c in template['components'] if c['kind']=='stage'),None)
    return next((c for c in template['components'] if target(c)==object_id),None)


def buttons(template,node):
    values=node.get('ui_values',{})
    return [dict(c,**{k:v for k,v in values.get(c['id'],{}).items() if k in c['fields'] and k in ('destination','text')})
            for c in template['components'] if c['kind']=='button'] if template else []


def route(button,nodes,index,history):
    ids=[n['id'] for n in nodes]; action=button['action']
    if action in GAME_ACTIONS: raise ValueError('游戏功能请从游戏入口试玩。')
    if action=='quit': return None
    if action=='back':
        while history:
            previous=history.pop()
            if previous in ids: return ids.index(previous)
        return index
    destination=button.get('destination','') if action=='jump' else ''
    result=ids.index(destination) if destination in ids else index+1
    if action=='jump' and result!=index and result<len(nodes): history.append(ids[index])
    return result if result<len(nodes) else None


def compose(template,raw,node,overrides):
    if template is None: return copy.deepcopy(raw)
    result=copy.deepcopy(raw); allowed=set(); dialogue=raw['dialogue']; structure=[]
    for order,c in enumerate(template['components']):
        kind=c['kind']
        if kind in ('button','panel'): continue
        key=target(c); allowed.add(key)
        base=raw.get(key,stage.object_defaults())
        obj=dict(base,**{k:c[k] for k in LAYOUT},anchor_x=0,anchor_y=0,rotate=0,zoom=1,alpha=1,mirror=False,added=True,visible=True,parent='screen')
        obj['label']=c['name']
        obj['z']=-10+order*10
        # Structural lines are outside the content stack, independent of list order.
        if kind in ('frame','decoration'): structure.append(key)
        if kind=='stage':
            obj.update(reading_ui=False,four_sides=c['four_sides'],stage_inset=c.get('stage_inset',0) if c['four_sides'] else 0); allowed.add('scene.image')
            if 'face' not in c['fields'] or 'stage_face' not in overrides.get('scene',set()): obj['stage_face']=c['stage_face']
            if 'form' not in c['fields'] or 'stage_form' not in overrides.get('scene',set()): obj['stage_form']=c['stage_form']
            image=dict(raw['scene.image'],x=0,y=0,w=1,h=1,anchor_x=0,anchor_y=0)
            if 'asset' not in c['fields'] or 'asset' not in overrides.get('scene.image',set()): image['asset']=c['asset']
            image.update({k:c[k] for k in ('fit','image_zoom','image_x','image_y') if 'crop' not in c['fields'] or k not in overrides.get('scene.image',set())})
            result['scene.image']=image
            if 'actors' in c['fields']: allowed.update(k for k in raw if k.startswith('actor:'))
        elif kind=='frame':
            obj.update(asset='',text='',box=False)
        elif kind=='body':
            obj.update(dialogue_style='classic',name_visible=False,portrait_visible=False,visible=base['visible'])
            if 'text' not in c['fields'] or 'text' not in overrides.get(key,set()): obj['text']=c['text']
            obj.update({k:c[k] for k in ('typewriter','text_speed') if 'typewriter' not in c['fields'] or k not in overrides.get(key,set())})
            if 'align' in c['fields']: obj['align']=dialogue['align'] if 'align' in overrides.get('dialogue',set()) else c['align']
        elif kind=='speaker':
            obj.update(text=dialogue['speaker'] if 'text' in c['fields'] and 'speaker' in overrides.get('dialogue',set()) else c['text'],visible=dialogue['name_visible'])
            obj['visible']=obj['visible'] and bool(obj['text'])
            if 'align' in c['fields']: obj['align']=dialogue['name_align'] if 'name_align' in overrides.get('dialogue',set()) else c['align']
        elif kind=='decoration':
            obj['decoration_enabled']=True
            for field in ('mode','value'):
                prop='decoration_'+field
                obj[prop]=dialogue[prop] if field in c['fields'] and prop in overrides.get('dialogue',set()) else c[prop]
        else:
            field='asset' if kind=='image' else 'text'
            obj[field]=base[field] if field in c['fields'] and field in overrides.get(key,set()) else c[field]
            if kind=='image': obj.update({k:c[k] for k in ('fit','image_zoom','image_x','image_y') if 'crop' not in c['fields'] or k not in overrides.get(key,set())})
            if kind=='text' and 'align' in c['fields'] and 'align' in overrides.get(key,set()): obj['align']=base['align']
        result[key]=obj
    for key,obj in result.items():
        if not key.startswith('_') and key not in allowed: obj.update(visible=False,added=False)
    top=max((obj['z'] for key,obj in result.items() if not key.startswith('_') and key not in structure),default=0)
    for order,key in enumerate(structure): result[key]['z']=top+(order+1)*10
    if 'scene' not in allowed: result['scene']['reading_ui']=False
    return result


class CompileCache:
    def __init__(self,library=None):
        self.raw=stage.StateCache(library); self.output=stage.StateCache(library); self.nodes=[]; self.overrides=[]
    def invalidate(self,start,library=None):
        del self.nodes[start:]; del self.overrides[start:]
        for cache in (self.raw,self.output): cache.invalidate(start); cache.library=library
    def get(self,doc,end):
        for index in range(len(self.nodes),min(end+1,len(doc['nodes']))):
            original=doc['nodes'][index]; raw=self.raw.get(doc['nodes'],index); output=self.output.get(self.nodes,index-1)
            overrides=copy.deepcopy(self.overrides[-1]) if self.overrides and not original['reset_visuals'] else {}
            for key,patch in original['changes'].items():
                if patch is not None: overrides.setdefault(key,set()).update(patch)
                else: overrides.pop(key,None)
            if original['kind']=='scene': overrides.setdefault('scene.image',set()).add('asset')
            elif original['kind']=='say': overrides.setdefault('dialogue',set()).update(('text','speaker','typewriter','text_speed'))
            elif original['kind'] in ('cg','memory'): overrides.setdefault(original['kind'],set()).add('asset')
            if original['kind'] in ('scene_text','subtitle','memory'):
                key={'scene_text':'scene.text','subtitle':'subtitle','memory':'memory.text'}[original['kind']]
                overrides.setdefault(key,set()).add('text')
            template=selected(doc,index); desired=compose(template,raw,original,overrides); n=copy.deepcopy(original)
            if template:
                n['animations']=[a for a in n['animations'] if (c:=bound_component(template,a['target'])) and allowed(c,'animation') and (not a['target'].startswith('actor:') or allowed(c,'actors'))]
                if not template['audio']:
                    n['audio']=[]
                    if n['kind'] in ('music','ambience','sound','stop'): n['kind']='step'
                if not template['click']: n.update(advance='button',allow_click=False)
                n['ui_buttons']=buttons(template,n)
            else: n['ui_buttons']=[]
            applied=stage.apply_node(output,n,doc.get('characters',{}))
            for key,obj in desired.items():
                if key.startswith('_'): continue
                old=applied.get(key,{})
                defaults=old or (stage.image_defaults() if key.startswith('image:') else stage.image_text_defaults() if key.startswith('image_text:') else stage.object_defaults())
                patch={k:v for k,v in obj.items() if defaults.get(k)!=v}
                if patch: n['changes'][key]=dict(n['changes'].get(key) or {},**patch)
            for key in set(applied)-set(desired):
                if key.startswith(('image:ui_','image_text:ui_')): n['changes'][key]=None
            self.nodes.append(n); self.overrides.append(overrides)
        return self.nodes


def compile_nodes(doc):
    if not doc.get('ui_templates'): return doc['nodes']
    return CompileCache(doc.get('characters',{})).get(doc,len(doc['nodes'])-1)


def validate(doc,assets=None):
    templates=doc.get('ui_templates',{})
    if not isinstance(templates,dict): return ['UI 模板格式错误']
    issues=[]; ids={n.get('id') for n in doc.get('nodes',[]) if isinstance(n,dict) and isinstance(n.get('id'),str)}
    def valid_id(value): return isinstance(value,str) and bool(re.fullmatch(r'[a-zA-Z0-9_]+',value))
    def valid_value(value):
        return type(value) in (bool,int,float,str) or isinstance(value,list) and len(value)==2 and all(type(x) in (int,float) for x in value)
    def scripts(owner,seen):
        items=owner.get('scripts',[])
        if not isinstance(items,list): issues.append('模板功能脚本格式错误'); return
        for b in items:
            if not isinstance(b,dict) or not valid_id(b.get('id')):
                issues.append('模板功能脚本标识错误'); continue
            if b['id'] in seen: issues.append('模板功能脚本标识重复')
            seen.add(b['id']); path=b.get('path')
            if not isinstance(path,str) or not path.startswith('scripts/') or not path.endswith('.gd') or not stage.valid_path(path): issues.append('功能脚本必须位于 scripts/ 文件夹')
            if type(b.get('enabled',True)) is not bool: issues.append('功能脚本开关错误')
            params=b.get('parameters',{}); exposed=b.get('exposed',[])
            if not isinstance(params,dict) or any(not valid_id(k) or not valid_value(v) for k,v in params.items()): issues.append('功能脚本参数错误')
            if not isinstance(exposed,list) or any(not valid_id(k) for k in exposed): issues.append('功能脚本开放参数错误')
    for key,t in templates.items():
        if not valid_id(key) or not isinstance(t,dict) or not isinstance(t.get('name'),str) or not isinstance(t.get('components'),list):
            issues.append('UI 模板格式错误'); continue
        if any(type(t.get(k)) is not bool for k in ('audio','click')): issues.append('模板功能开关错误')
        if not stage.number(t.get('screen_fade',0),0,2): issues.append('模板转场时长错误')
        seen=set(); unique=set(); script_ids=set(); scripts(t,script_ids)
        for c in t['components']:
            if not isinstance(c,dict) or not isinstance(c.get('kind'),str) or c['kind'] not in KINDS or not valid_id(c.get('id')):
                issues.append('模板组件格式错误'); continue
            if c['id'] in seen or c['kind'] in SINGLE and c['kind'] in unique: issues.append('模板组件重复')
            seen.add(c['id']); unique.add(c['kind'])
            scripts(c,script_ids)
            if not stage.number(c.get('stage_inset',0),0,64): issues.append('模板内外框间距错误')
            if any(not isinstance(c.get(k),str) for k in ('name','text','asset','font','destination')): issues.append('模板组件文字字段错误')
            for k in ('x','y','w','h'):
                if not stage.number(c.get(k),.01 if k in ('w','h') else 0,1): issues.append('模板组件位置或尺寸错误')
            for k in ('size','padding','border_width'):
                if not stage.number(c.get(k),*stage.OBJECT_NUMBERS[k]): issues.append('模板组件样式数值错误')
            if not isinstance(c.get('fields'),list) or any(not isinstance(field,str) or field not in COMPONENTS[c['kind']][1] for field in c.get('fields',[])): issues.append('模板开放参数错误')
            if c.get('stage_form') not in tuple(paper.FORMS) or type(c.get('stage_face')) is not int or c['stage_face'] not in range(4): issues.append('模板舞台形态错误')
            if c.get('decoration_mode') not in tuple(stage.decoration.MODES) or c.get('fit') not in ('cover','contain','stretch','native'): issues.append('模板组件样式错误')
            for k in ('image_zoom','image_x','image_y','text_speed','decoration_value'):
                if not stage.number(c.get(k),*stage.OBJECT_NUMBERS[k]): issues.append('模板默认参数错误')
            for k in ('four_sides','typewriter','box','border'):
                if type(c.get(k)) is not bool: issues.append('模板组件功能开关错误')
            if c.get('align') not in ('left','center','right') or c.get('action') not in tuple(ACTIONS): issues.append('模板组件功能错误')
            for k in ('color','background','border_color','hover_background','pressed_background','hover_color','pressed_color'):
                if k in ('hover_color','pressed_color') and k not in c:continue
                if not isinstance(c.get(k),str) or not re.fullmatch(r'#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?',c[k]): issues.append('模板组件颜色错误')
            for k in ('font','asset','hit_mask'):
                path=c.get(k,'')
                if path and (not isinstance(path,str) or not stage.valid_path(path)): issues.append('模板素材路径错误')
                elif path and assets is not None and path not in assets: issues.append('模板素材缺失：'+path)
            binding=c.get('binding','')
            if binding and binding not in ('subtitle','cg','memory','scene.text','memory.text'): issues.append('模板组件绑定错误')
            if isinstance(c.get('destination'),str) and c['destination'] and c['destination'] not in ids: issues.append('模板按钮目标步骤不存在')
            if any(type(c.get(k,False)) is not bool for k in ('hover_only','vertical')): issues.append('按钮交互开关错误')
            if any(not stage.number(c.get(k,default),0,1) for k,default in [('label_x',.5),('label_y',.5),('mask_threshold',.1)]): issues.append('按钮热区或文字位置错误')
            polygon=c.get('hit_polygon',[])
            if not isinstance(polygon,list) or len(polygon) not in (0,) and len(polygon)<3 or any(not isinstance(p,list) or len(p)!=2 or any(not stage.number(v,0,1) for v in p) for p in polygon): issues.append('按钮热区轮廓错误')
            if c['kind']=='panel' and (c.get('panel_kind') not in ('load','save','settings','gallery') or any(type(c.get(k)) is not int or not 1<=c[k]<=6 for k in ('columns','rows'))): issues.append('游戏功能面板参数错误')
        if t.get('click') is False and not any(c.get('kind') in ('button','panel') for c in t['components'] if isinstance(c,dict)): issues.append('等待按钮的模板至少需要一个按钮')
    for n in doc.get('nodes',[]):
        if not isinstance(n,dict): continue
        params=n.get('script_values',{})
        if not isinstance(params,dict) or any(not valid_id(k) or not isinstance(v,dict) or any(not valid_id(name) or not valid_value(value) for name,value in v.items()) for k,v in params.items()): issues.append('步骤功能脚本参数错误')
        if not isinstance(n.get('ui_template',''),str) or n.get('ui_template') and n['ui_template'] not in templates: issues.append('步骤引用的 UI 模板不存在')
        values=n.get('ui_values',{})
        if not isinstance(values,dict): issues.append('模板内容格式错误'); continue
        for v in values.values():
            if not isinstance(v,dict) or any(not isinstance(value,str) for value in v.values()): issues.append('模板内容字段错误')
            elif v.get('destination') and v['destination'] not in ids: issues.append('按钮目标步骤不存在')
    game=doc.get('game_ui',{})
    if not isinstance(game,dict): issues.append('游戏页面配置错误'); return issues
    pages=game.get('pages',{})
    if not isinstance(pages,dict) or any(role not in PAGE_ROLES or key not in templates for role,key in pages.items()): issues.append('游戏页面引用不存在')
    if game.get('start') and game['start'] not in ids: issues.append('游戏开始步骤不存在')
    gallery=game.get('gallery',[])
    if not isinstance(gallery,list): issues.append('鉴赏目录格式错误')
    else:
        seen=set()
        for item in gallery:
            if not isinstance(item,dict) or not valid_id(item.get('id')) or item['id'] in seen:
                issues.append('鉴赏条目标识错误'); continue
            seen.add(item['id'])
            if not isinstance(item.get('title'),str) or not isinstance(item.get('asset'),str) or not stage.valid_path(item['asset']): issues.append('鉴赏素材错误')
            elif assets is not None and item['asset'] not in assets: issues.append('鉴赏素材缺失：'+item['asset'])
            if item.get('unlock') and item['unlock'] not in ids: issues.append('鉴赏解锁步骤不存在')
    return issues
