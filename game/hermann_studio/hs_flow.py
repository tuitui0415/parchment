"""Shared story groups and executable routes; layout never determines execution."""
import copy
import hashlib
import math
import uuid


def uid(): return uuid.uuid4().hex[:12]
def node(graph,ident): return next((n for n in graph['nodes']+graph['groups'] if n['id']==ident),None)
def parent(graph,ident): return (node(graph,ident) or {}).get('parent','')
def owner(graph,step): return next((n['id'] for n in graph['nodes'] if step in n.get('steps',[])),'')
def children(graph,group): return [n for n in graph['groups']+graph['nodes'] if n.get('parent','')==group]
def target(graph,source,port='next'): return next((e['target'] for e in graph['edges'] if e['source']==source and e['port']==port),None)

def ancestors(graph,ident):
    result=[];current=parent(graph,ident)
    while current and current not in result:
        result.append(current);current=parent(graph,current)
    return result

def path(graph,ident):
    return ' / '.join((node(graph,key) or {}).get('name','') for key in list(reversed(ancestors(graph,ident)))+[ident])

def descendants(graph,group):
    return [n for n in graph['nodes'] if n.get('parent')==group or group in ancestors(graph,n['id'])] if group else graph['nodes']

def get(doc):
    if 'flow' in doc:return doc['flow']
    groups=[];nodes=[];edges=[];by_name={};previous=None
    for step in doc['nodes']:
        name=step['chapter'] or '未分组'
        if name not in by_name:
            ident='g_'+hashlib.sha256(name.encode()).hexdigest()[:12];by_name[name]=ident
            groups.append(dict(id=ident,name=name,parent=''))
        group=by_name[name]
        if not previous or previous['parent']!=group:
            block=dict(id='s_'+step['id'],kind='story',name='连续剧情',parent=group,steps=[])
            if previous:edges.append(dict(source=previous['id'],port='next',target=block['id']))
            nodes.append(block);previous=block
        previous['steps'].append(step['id'])
    if previous:edges.append(dict(source=previous['id'],port='next',target='end'))
    start=doc.get('game_ui',{}).get('start') or doc['nodes'][0]['id']
    graph=dict(version=1,groups=groups,nodes=nodes,edges=edges,positions={})
    beginning=split(graph,start) if owner(graph,start) else nodes[0]['id']
    graph['edges'].insert(0,dict(source='entry',port='next',target=beginning))
    return graph


def ports(item):
    if item['kind']=='choice':return [(o['id'],o['text']) for o in item['options']]
    return [] if item['kind']=='end' else [('next','继续')]


def pages(doc):
    import hs_templates as templates
    from_default=[('new_game','开始游戏'),('load','读取回忆'),('settings','设置'),('gallery','鉴赏'),('quit','退出')]
    result=[]
    for role,name in templates.PAGE_ROLES.items():
        key=doc.get('game_ui',{}).get('pages',{}).get(role)
        template=doc.get('ui_templates',{}).get(key)
        if template:buttons=[c for c in template['components'] if c['kind']=='button']
        else:
            actions=from_default if role=='main_menu' else [('continue','继续游戏'),('save','保存'),('load','读档'),('settings','设置'),('main_menu','主菜单')] if role=='pause' else [('back','返回')]
            buttons=[dict(id=a,text=t,action=a) for a,t in actions]
        result.append(dict(id='page:'+role,kind='page',name=name,parent='',template=key,buttons=buttons))
    return result


def page_target(action):
    if action=='new_game':return 'entry'
    if action in ('continue','back','quit'):return 'action:'+action
    return 'page:'+action if action in ('load','save','settings','gallery','main_menu','pause') else None


def edges(doc,graph=None):
    graph=graph or get(doc);overrides={(e['source'],e['port']) for e in graph['edges']};result=[copy.deepcopy(e) for e in graph['edges'] if e['target'] is not None]
    for page in pages(doc):
        for b in page['buttons']:
            dest=page_target(b['action'])
            if dest and (page['id'],b['id']) not in overrides:result.append(dict(source=page['id'],port=b['id'],target=dest))
    return result


def connect(graph,source,port,destination):
    graph['edges']=[e for e in graph['edges'] if (e['source'],e['port'])!=(source,port)]
    if destination is not None or source.startswith('page:'):graph['edges'].append(dict(source=source,port=port,target=destination))


def split(graph,step):
    block=node(graph,owner(graph,step))
    if not block:raise ValueError('找不到对应剧情')
    at=block['steps'].index(step)
    if at==0:return block['id']
    new=dict(id=uid(),kind='story',name='连续剧情',parent=block['parent'],steps=block['steps'][at:]);block['steps']=block['steps'][:at]
    graph['nodes'].insert(graph['nodes'].index(block)+1,new)
    dest=target(graph,block['id']);connect(graph,new['id'],'next',dest);connect(graph,block['id'],'next',new['id'])
    return new['id']


def edit(doc,graph,operation,*args):
    if operation=='organize':
        selected,steps,where=args
        edit(doc,graph,'move',selected,where);edit(doc,graph,'steps',steps,where)
    elif operation=='group_steps':
        name,where,selected,steps=args
        ident=edit(doc,graph,'group',name,where,selected);edit(doc,graph,'steps',steps,ident);return ident
    elif operation=='rename':
        ident,name=args
        if not name.strip():raise ValueError('名称不能为空')
        node(graph,ident)['name']=name.strip()
    elif operation=='group':
        name,where,selected=args
        group=dict(id=uid(),name=name.strip() or '新分组',parent=where);graph['groups'].append(group)
        edit(doc,graph,'move',selected,group['id']);return group['id']
    elif operation=='move':
        selected,where=args;group_ids={g['id'] for g in graph['groups']}
        if where and where not in group_ids:raise ValueError('目标分组不存在')
        for ident in selected:
            if ident==where or ident in ancestors(graph,where):raise ValueError('不能把分组移入它自己的子分组')
            if node(graph,ident) is None:raise ValueError('请选择故事节点或分组')
        selected=set(selected)
        for ident in selected:
            if not selected.intersection(ancestors(graph,ident)):node(graph,ident)['parent']=where
    elif operation=='dissolve':
        ident=args[0];group=node(graph,ident)
        for child in children(graph,ident):child['parent']=group['parent']
        graph['groups']=[g for g in graph['groups'] if g['id']!=ident]
        graph['positions'].pop(ident,None)
    elif operation=='split':return split(graph,args[0])
    elif operation=='steps':
        steps,where=args
        # Split only at selected boundaries, retaining every existing route.
        chosen=set(steps)
        for block in list(graph['nodes']):
            sequence=list(block.get('steps',[]))
            for i,step in enumerate(sequence):
                if i and (step in chosen)!=(sequence[i-1] in chosen):split(graph,step)
        edit(doc,graph,'move',[b['id'] for b in graph['nodes'] if b.get('steps') and b['steps'][0] in chosen],where)
    elif operation=='add':
        kind,name,where=args
        if kind not in ('choice','merge','end'):raise ValueError('未知流程类型')
        value=dict(id=uid(),kind=kind,name=name,parent=where)
        if kind=='choice':value['options']=[dict(id='option1',text='选项一'),dict(id='option2',text='选项二')]
        graph['nodes'].append(value);return value['id']
    elif operation=='options':
        ident,options=args
        if not 2<=len(options)<=6 or any(not o['text'].strip() for o in options):raise ValueError('请设置 2–6 个非空选项')
        node(graph,ident)['options']=copy.deepcopy(options)
        graph['edges']=[e for e in graph['edges'] if e['source']!=ident or e['port'] in {o['id'] for o in options}]
    elif operation=='connect':connect(graph,*args)
    elif operation=='positions':graph['positions'].update(copy.deepcopy(args[0]))
    elif operation=='remove':
        ident=args[0];value=node(graph,ident)
        if value.get('steps'):raise ValueError('剧情内容请在故事结构中删除；从流程断开不会删除正文')
        graph['nodes']=[n for n in graph['nodes'] if n['id']!=ident]
        graph['edges']=[e for e in graph['edges'] if e['source']!=ident and e['target']!=ident]
        graph['positions'].pop(ident,None)
    else:raise ValueError('未知流程操作')


def sync_steps(graph,before,after):
    ids=[n['id'] for n in after];existing=set(ids)
    for block in list(graph['nodes']):
        if block['kind']!='story':continue
        block['steps']=[s for s in block['steps'] if s in existing]
        if not block['steps']:
            destination=target(graph,block['id'])
            graph['edges']=[dict(e,target=destination) if e['target']==block['id'] and destination else e for e in graph['edges'] if e['source']!=block['id'] and (e['target']!=block['id'] or destination)]
            graph['nodes'].remove(block)
    for i,step in enumerate(ids):
        if owner(graph,step):continue
        adjacent=ids[i-1] if i else (ids[1] if len(ids)>1 else '')
        block=node(graph,owner(graph,adjacent))
        if not block:
            block=dict(id=uid(),kind='story',name='连续剧情',parent='',steps=[]);graph['nodes'].append(block)
            if not target(graph,'entry') or sum(n['kind']=='story' for n in graph['nodes'])==1:connect(graph,'entry','next',block['id'])
            connect(graph,block['id'],'next','end')
        block['steps'].append(step)
    order={key:i for i,key in enumerate(ids)}
    for block in graph['nodes']:
        if block['kind']=='story':block['steps'].sort(key=order.__getitem__)


def validate(doc):
    if 'flow' not in doc:return []
    g=doc['flow']
    try:
        if not isinstance(g,dict) or g.get('version')!=1:raise ValueError('流程版本不受支持')
        groups=g['groups'];nodes=g['nodes'];group_ids={v['id'] for v in groups};ids=[v['id'] for v in groups+nodes]
        if len(ids)!=len(set(ids)) or any(not isinstance(i,str) or not i or i in ('entry','end') or ':' in i for i in ids):raise ValueError('流程标识错误或重复')
        for v in groups+nodes:
            if not isinstance(v['name'],str) or not v['name'].strip():raise ValueError('流程名称不能为空')
            if v['parent'] and v['parent'] not in group_ids:raise ValueError('分组不存在')
            if v['id'] in ancestors(g,v['id']):raise ValueError('分组不能循环嵌套')
        step_ids=[s['id'] for s in doc['nodes']];assigned=[];sources={'entry':{'next'}};destinations={'entry','end','action:continue','action:back','action:quit'}
        for p in pages(doc):sources[p['id']]={b['id'] for b in p['buttons']};destinations.add(p['id'])
        for n in nodes:
            if n['kind'] not in ('story','choice','merge','end'):raise ValueError('未知流程类型')
            if n['kind']=='story':
                if not n['steps']:raise ValueError('剧情节点没有步骤')
                assigned+=n['steps']
            if n['kind']=='choice':
                opts=n['options']
                if not 2<=len(opts)<=6 or len({o['id'] for o in opts})!=len(opts) or any(not isinstance(o['id'],str) or not o['id'] or not isinstance(o['text'],str) or not o['text'].strip() for o in opts):raise ValueError('选项内容无效')
            sources[n['id']]={p for p,_ in ports(n)};destinations.add(n['id'])
        if sorted(assigned)!=sorted(step_ids):raise ValueError('故事步骤必须且只能归属一个剧情节点')
        seen=set()
        for e in g['edges']:
            key=e['source'],e['port']
            if e['port'] not in sources.get(e['source'],set()) or (e['target'] not in destinations and not (e['target'] is None and e['source'].startswith('page:'))) or key in seen:raise ValueError('流程连线的接口或目标无效')
            seen.add(key)
        for key,pos in g.get('positions',{}).items():
            if not isinstance(pos,list) or len(pos)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) for v in pos):raise ValueError('节点位置无效')
        by_id={n['id']:n for n in doc['nodes']}
        controls={n['id'] for n in nodes if n['kind']=='merge' or n['kind']=='story' and all(by_id[s]['advance']=='immediate' for s in n['steps'])}|{'entry'}
        for origin in controls:
            seen=set();current=origin
            while current in controls:
                if current in seen:raise ValueError('连线形成了没有等待点的循环')
                seen.add(current);current=target(g,current)
    except (TypeError,KeyError,AttributeError,ValueError) as error:return ['流程：'+(str(error) if isinstance(error,ValueError) else '数据格式错误')]
    return []


def linear(doc):
    if 'flow' not in doc:return True
    g=doc['flow']
    if any(n['kind']=='choice' for n in g['nodes']):return False
    result=[];seen=set();current=owner(g,doc['nodes'][0]['id'])
    while current and current not in seen and current!='end':
        seen.add(current);value=node(g,current)
        if not value or value.get('kind') not in ('story','merge'):return False
        result+=value.get('steps',[]);current=target(g,current)
    return result==[n['id'] for n in doc['nodes']] and current=='end'


def diagnostics(doc):
    errors=validate(doc)
    if errors:return errors
    g=get(doc);issues=[];seen=set();pending=[target(g,'entry')]
    while pending:
        key=pending.pop()
        if key in seen:continue
        seen.add(key);value=node(g,key)
        if not value:continue
        for port,label in ports(value):
            dest=target(g,key,port)
            if dest is None:issues.append(value['name']+' · '+label+' 尚未连接')
            else:pending.append(dest)
    issues += [n['name']+' 未接入游戏入口' for n in g['nodes'] if n['id'] not in seen]
    if not target(g,'entry'):issues.insert(0,'游戏入口尚未连接')
    return issues


def preview_trail(doc,step):
    from collections import deque
    graph=get(doc);goal=owner(graph,step);queue=deque([(target(graph,'entry'),[])]);seen=set()
    while queue:
        ident,trail=queue.popleft()
        if ident in seen:continue
        seen.add(ident);value=node(graph,ident)
        if not value:continue
        if ident==goal:return trail+value['steps'][:value['steps'].index(step)+1]
        trail=trail+value.get('steps',[])
        for port,_ in ports(value):queue.append((target(graph,ident,port),trail))
    value=node(graph,goal)
    return value['steps'][:value['steps'].index(step)+1] if value else [step]
