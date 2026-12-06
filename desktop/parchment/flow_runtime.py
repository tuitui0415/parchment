"""Render only the visited story path, including a temporary choice overlay."""
import hs_core as core
from .document import Document


class RouteDocument(Document):
    def __init__(self,source,trail=()):
        data=dict(source.doc,nodes=[]);data.pop('flow',None)
        super().__init__(data,path=source.path,asset_root=source.asset_root)
        self.source=source;self.by_id={n['id']:n for n in source.doc['nodes']};self.choice_buttons=[];self.reading_buttons={}
        for ident in trail:self.append(ident)
    def append(self,ident):
        self.choice_buttons=[];self.reading_buttons={};self.doc['nodes'].append(self.by_id[ident]);self.revision+=1
    def runtime_nodes(self,end=None):
        result=super().runtime_nodes(end)
        if self.choice_buttons and result:
            result=list(result);result[-1]=dict(result[-1],ui_buttons=self.choice_buttons,advance='button',allow_click=False)
        elif self.reading_buttons and len(result)==len(self.doc['nodes']):
            buttons=[dict(b,**self.reading_buttons.get(b['id'],{})) for b in result[-1]['ui_buttons']]
            result=list(result);result[-1]=dict(result[-1],ui_buttons=buttons)
        return result
    def choice(self,value):
        self.choice_buttons=[]
        if value:
            body=self.state(len(self.doc['nodes'])-1)['dialogue'];count=len(value['options'])
            width=max(.3,min(.75,body['w']));x=(1-width)/2
            height=min(.07,.45/count);y=max(.1,min(.85-count*(height+.012),body['y']))
            for i,option in enumerate(value['options']):
                self.choice_buttons.append(core.templates.component('button',id='flow_'+option['id'],name=option['text'],text=option['text'],action='jump',command='flow:'+option['id'],x=x,y=y+i*(height+.012),w=width,h=height,size=min(28,body['size']),font=body['font'],background='#111111',color='#eeeeee',border_color='#666666'))
        self.revision+=1


def validate_position(document,position):
    import hs_flow as flow
    route=position.get('route')
    if route is None:return
    if not isinstance(route,dict) or not isinstance(route.get('trail'),list) or not route['trail']:raise ValueError('存档流程记录无效')
    ids={n['id'] for n in document.doc['nodes']};trail=route['trail']
    if any(not isinstance(s,str) or s not in ids for s in trail) or trail[-1]!=position['node']:raise ValueError('存档引用的剧情已被移除')
    graph=flow.get(document.doc);current=flow.node(graph,flow.owner(graph,position['node']));pending=route.get('choice','')
    if not current or current.get('kind')!='story' or position['node'] not in current['steps']:raise ValueError('存档中的剧情归属已变更')
    if pending:
        choice=flow.node(graph,pending)
        if not choice or choice.get('kind')!='choice':raise ValueError('存档中的选项已被移除')
