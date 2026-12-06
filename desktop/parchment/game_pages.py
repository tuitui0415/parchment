"""Game pages use the same template components without entering the story timeline."""
import copy
import hs_core as core
from .document import Document

ROLES=core.templates.PAGE_ROLES


def reading_log_page(document,entries,body):
    component=core.templates.component
    text='\n\n'.join(speaker+'\n'+line if speaker else line for speaker,line in entries)
    style=dict(font=body['font'],color=body['color'])
    components=[
        component('text',id='title',text='对白记录',x=.14,y=.075,w=.62,h=.09,size=33,**style),
        component('body',id='body',text=text or '目前还没有读完的对白。',x=.14,y=.21,w=.72,h=.68,
                  size=26,padding=4,fields=[],**style),
        component('button',id='back',text='返回',action='back',x=.765,y=.087,w=.095,h=.05,
                  size=22,box=False,border=False,**style),
    ]
    return render_page(document,dict(name='对白记录',components=components,audio=False,click=False),
                       changes={'dialogue':{'visible':True}})


def default_pages():
    c=core.templates.component
    result={}
    for role,title in ROLES.items():
        parts=[c('text',id='title',name='页面标题',text=title,x=.1,y=.08,w=.8,h=.1,size=42)]
        if role in ('load','save','gallery','settings'):
            parts.append(c('panel',id='content',name=title+'内容',panel_kind=role,x=.1,y=.23,w=.8,h=.58))
        if role=='main_menu':
            for i,(action,text) in enumerate([('new_game','开始游戏'),('load','读取回忆'),('settings','游戏设置'),('gallery','CG 鉴赏'),('quit','退出')]):
                parts.append(c('button',id=action,name=text,text=text,action=action,x=.35,y=.3+i*.1,w=.3,h=.07))
        elif role=='pause':
            for i,(action,text) in enumerate([('continue','继续游戏'),('save','保存进度'),('load','读取回忆'),('settings','游戏设置'),('main_menu','返回主菜单')]):
                parts.append(c('button',id=action,name=text,text=text,action=action,x=.35,y=.25+i*.11,w=.3,h=.07))
        else: parts.append(c('button',id='back',name='返回',text='返回',action='back',x=.1,y=.87,w=.13,h=.06))
        result[role]=dict(name=title,components=parts,audio=False,click=False)
    return result


def page_document(document,role,game=None,offset=0,selected='',message=''):
    library=document.doc.get('ui_templates',{}); key=document.doc.get('game_ui',{}).get('pages',{}).get(role)
    template=copy.deepcopy(library.get(key) or default_pages()[role]); components=template['components']
    for panel in list(components):
        if panel['kind']!='panel': continue
        components.remove(panel);kind=panel.get('panel_kind','load')
        x,y,w,h=[panel[k] for k in ('x','y','w','h')]
        def button(ident,text,action,x,y,w,h,**extra):
            value=core.templates.component('button',id=ident,name=text,text=text,action=action,x=x,y=y,w=w,h=h,size=panel['size'],font=panel['font'],color=panel['color'],background=panel['background'],border_color=panel['border_color'],**extra)
            components.append(value)
        if kind=='settings':
            settings=game.settings if game else dict(music=.8,ambience=.8,sound=.8,text_speed=1,fullscreen=False)
            for row,(field,label) in enumerate([('music','音乐音量'),('ambience','环境音量'),('sound','音效音量'),('text_speed','文字速度'),('fullscreen','全屏')]):
                yy=y+row*h/5; value=settings[field]
                text=label+'　'+(('开' if value else '关') if field=='fullscreen' else ('%g×'%value if field=='text_speed' else '%d%%'%round(value*100)))
                components.append(core.templates.component('text',id='value_'+field,name=label,text=text,x=x,y=yy,w=w*.7,h=h/6,size=panel['size'],font=panel['font']))
                if field=='fullscreen': button('setting_fullscreen','切换','settings',x+w*.75,yy,w*.25,h/6,command='setting:fullscreen:toggle')
                else:
                    button('minus_'+field,'−','settings',x+w*.75,yy,w*.1,h/6,command='setting:'+field+':-')
                    button('plus_'+field,'＋','settings',x+w*.9,yy,w*.1,h/6,command='setting:'+field+':+')
        else:
            cols,rows=panel.get('columns',3),panel.get('rows',2);count=cols*rows
            entries=(game.slots() if game else [dict(slot=s,exists=False,valid=False) for s in ('auto','1','2','3','4','5','6')]) if kind in ('load','save') else document.doc.get('game_ui',{}).get('gallery',[])
            if kind=='save': entries=[e for e in entries if e['slot']!='auto']
            for pos,item in enumerate(entries[offset:offset+count]):
                xx=x+(pos%cols)*w/cols;yy=y+(pos//cols)*h/rows;ww=w/cols-.015;hh=h/rows-.018
                if kind in ('load','save'):
                    slot=item['slot'];title='自动存档' if slot=='auto' else '存档 '+slot
                    if item.get('valid'):
                        idx=game.index_for(item['position']);title+='\n'+item['date'].replace('T',' ')+'\n'+document.text(idx)[:22]
                    else: title+='\n'+('存档不可用' if item['exists'] else '空')
                    button('slot_'+slot,title,kind,xx,yy,ww,hh,command='slot:'+kind+':'+slot,disabled=kind=='load' and not item.get('valid'))
                else:
                    unlocked=not item.get('unlock') or game and item['id'] in game.unlocked
                    button('cg_'+item['id'],item['title'] if unlocked else '未解锁','gallery',xx,yy,ww,hh,command='cg:'+item['id'],disabled=not unlocked,asset=item['asset'] if unlocked else '',thumbnail=bool(unlocked))
            if len(entries)>count:
                if offset: button('previous_page','上一页',kind,x+w*.5,y+h+.02,w*.2,.045,command='offset:'+str(max(0,offset-count)))
                if offset+count<len(entries): button('next_page','下一页',kind,x+w*.75,y+h+.02,w*.2,.045,command='offset:'+str(offset+count))
            if not entries:
                components.append(core.templates.component('text',id='empty',name='空状态',text='尚未添加鉴赏图片',x=x,y=y,w=w,h=h,align='center'))
    if role=='gallery' and selected:
        item=next((i for i in document.doc.get('game_ui',{}).get('gallery',[]) if i['id']==selected),None)
        if item and (not item.get('unlock') or game and item['id'] in game.unlocked):
            components[:]=[core.templates.component('image',id='cg_view',name=item['title'],asset=item['asset'],fit='contain',x=0,y=0,w=1,h=.9),core.templates.component('button',id='cg_close',text='返回鉴赏',action='gallery',command='cg:',x=.42,y=.92,w=.16,h=.06)]
    if message: components.append(core.templates.component('text',id='message',name='操作提示',text=message,x=.25,y=.87,w=.65,h=.06,size=24,color='#e5d5ad',align='right'))
    if role=='save' and selected:
        components[:]=[core.templates.component('text',id='confirm',text='覆盖存档 '+selected+'？',x=.2,y=.3,w=.6,h=.1,size=36,align='center'),core.templates.component('button',id='confirm_save',text='覆盖',action='save',command='confirm_save:'+selected,x=.32,y=.5,w=.16,h=.07),core.templates.component('button',id='cancel_save',text='取消',action='save',command='cancel_save',x=.52,y=.5,w=.16,h=.07)]
    return render_page(document,template)


def render_page(document,template,changes=None):
    node=core.new_node('step',reset_visuals=True,ui_template='page',advance='button',allow_click=False,changes=changes or {})
    return Document(dict(version=2,title=document.doc['title'],nodes=[node],ui_templates={'page':template}),path=document.path,asset_root=document.asset_root)
