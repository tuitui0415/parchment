from pathlib import Path
from PySide6.QtCore import Signal,QTimer
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QLabel,QComboBox,QDoubleSpinBox,QLineEdit,QCheckBox,QScrollArea,QGroupBox,QPlainTextEdit
import hs_core as core
import hs_parchment as paper
from .story import button


class Inspector(QWidget):
    changed = Signal()
    browseRequested = Signal(str,str)
    locateRequested = Signal(int)
    targetSelected = Signal(str)
    addActorRequested = Signal()
    previewRequested = Signal()
    animationPreviewRequested = Signal(str,str)
    textEdited = Signal(int,str)
    speakerEdited = Signal(int,str)
    targetTextEdited = Signal(int,str,str)
    templateRequested = Signal()
    def __init__(self):
        super().__init__(); self.document = None; self.index = 0; self.section = 'text'
        self.body=None; self.text_node_id=None; self.font_size=16; self.edit_target='dialogue'
        outer = QVBoxLayout(self); outer.setContentsMargins(8,8,8,8)
        row=QHBoxLayout(); self.template_choice=QComboBox(); row.addWidget(self.template_choice); row.addWidget(button('设计模板',self.templateRequested.emit)); outer.addLayout(row)
        self.template_choice.currentIndexChanged.connect(self.choose_template)
        self.category = QComboBox()
        for key,label in [('frame','图片框'),('line','装饰条'),('sound','声音'),('text','文字'),('advance','推进与步骤')]: self.category.addItem(label,key)
        self.category.setCurrentIndex(self.category.findData(self.section))
        outer.addWidget(self.category); self.category.currentIndexChanged.connect(self.change_section)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True); outer.addWidget(self.scroll)
        self.content = QWidget(); self.form = QFormLayout(self.content); self.form.setContentsMargins(8,12,8,12); self.form.setSpacing(12); self.scroll.setWidget(self.content)
    def set_document(self,document,index,section=None):
        self.document,self.index = document,index
        if section:
            self.section = section; self.category.blockSignals(True); self.category.setCurrentIndex(self.category.findData(section)); self.category.blockSignals(False)
        self.refresh()
    def change_section(self):
        self.section = self.category.currentData(); self.refresh()
    def choose_template(self):
        if self.document:
            self.document.apply_ui_template(self.template_choice.currentData(),self.index); self.changed.emit()
    def choose_text(self,target): self.edit_target=target; self.refresh()
    def patch(self,target,**values):
        self.document.set_patch(self.index,target,values); self.changed.emit()
    def node(self,**values):
        self.document.set_node(self.index,**values); self.changed.emit()
    def note(self,text):
        label = QLabel(text); label.setWordWrap(True); label.setProperty('muted',True); self.form.addRow(label)
    def combo(self,label,choices,value,callback):
        box = QComboBox()
        for key,text in choices: box.addItem(text,key)
        box.setCurrentIndex(max(0,box.findData(value))); box.currentIndexChanged.connect(lambda *_: callback(box.currentData())); self.form.addRow(label,box); return box
    def number(self,label,value,low,high,callback,step=.1):
        box = QDoubleSpinBox(); box.setRange(low,high); box.setSingleStep(step); box.setDecimals(2 if step<1 else 0); box.setValue(value)
        initial=box.value(); box.editingFinished.connect(lambda: callback(box.value()) if box.value()!=initial else None); self.form.addRow(label,box); return box
    def origin(self,target,field):
        index = self.document.origin(self.index,target,field)
        if index is not None and index!=self.index:
            self.form.addRow(button('沿用第 %03d 步 · 定位来源'%(index+1),lambda: self.locateRequested.emit(index)))
    def refresh(self):
        cursor_state=None
        if self.body is not None and self.document and self.text_node_id==self.document.doc['nodes'][self.index]['id']:
            cursor=self.body.textCursor(); cursor_state=(cursor.position(),cursor.anchor(),self.body.hasFocus(),self.body.verticalScrollBar().value())
        self.body=None
        while self.form.rowCount(): self.form.removeRow(0)
        if self.document is None: return
        d = self.document; i = self.index; state = d.state(i); n = d.doc['nodes'][i]
        template=d.template(i); ui=core.templates; components=template['components'] if template else []
        def part(kind): return next((c for c in components if c['kind']==kind),None)
        def allow(kind,field): return template is None or ui.allowed(part(kind),field)
        self.template_choice.blockSignals(True); self.template_choice.clear(); self.template_choice.addItem('UI 模板 · 原有排版','')
        pages=d.doc.get('game_ui',{}).get('pages',{}).values()
        for key,t in d.doc.get('ui_templates',{}).items():
            if key not in pages:self.template_choice.addItem(t['name'],key)
        self.template_choice.setCurrentIndex(max(0,self.template_choice.findData(n.get('ui_template','')))); self.template_choice.blockSignals(False)
        choices=[('frame','图片框'),('line','装饰条'),('sound','声音'),('text','文字'),('buttons','按钮'),('parameters','模板参数'),('advance','推进与步骤')]
        available={'frame','line','sound','text','advance'} if template is None else {'advance'}
        if template:
            if any(c['kind'] in ('stage','image') and c['fields'] for c in components): available.add('frame')
            if part('decoration') and part('decoration')['fields']: available.add('line')
            if template['audio']: available.add('sound')
            if any(c['kind'] in ('body','speaker','text') and c['fields'] for c in components): available.add('text')
            if part('button'): available.add('buttons')
            from .scripts import bindings
            if any(b.get('exposed') for b in bindings(d,i)): available.add('parameters')
        if self.section not in available: self.section=next(key for key,_ in choices if key in available)
        self.category.blockSignals(True); self.category.clear()
        for key,label in choices:
            if key in available: self.category.addItem(label,key)
        self.category.setCurrentIndex(self.category.findData(self.section)); self.category.blockSignals(False)
        if self.section=='frame':
            scene=state['scene']
            if scene['four_sides'] and allow('stage','face'):
                self.combo('本步展示面',list(enumerate(paper.FACES)),scene['stage_face'],lambda value:self.patch('scene',stage_face=value))
                self.number('转面时长（秒）',scene['stage_turn_time'],.05,10,lambda value:self.patch('scene',stage_turn_time=value))
            if allow('stage','form'):
                self.combo('本面形态',list(paper.FORMS.items()),scene['stage_form'],lambda value:self.patch('scene',stage_form=value))
                self.number('形态过渡（秒，0 为直接切换）',scene['stage_form_time'],0,10,lambda value:self.patch('scene',stage_form_time=value))
            if allow('stage','animation'):
                group=QGroupBox('外框特效'); outer_form=self.form; self.form=QFormLayout(group)
                self.combo('添加效果',[('', '选择效果…')]+list(core.stage.curtain.EFFECTS.items()),'',lambda effect:self.add_animation('scene',effect) if effect else None)
                self.note('当前外框：'+('闭幕' if scene['curtain_closed'] else '开幕'))
                self.animation_cards([a for a in n['animations'] if a['target']=='scene' and a['effect'] in core.stage.curtain.EFFECTS])
                self.form=outer_form; self.form.addRow(group)
            images=[]
            for key,obj in state.items():
                if key.startswith('_') or not (key=='scene.image' or obj.get('added') and (core.stage.is_image(key) or key.startswith('actor:'))): continue
                c=ui.bound_component(template,key)
                if template and not (key.startswith('actor:') and allow('stage','actors') or c and any(f in c['fields'] for f in ('asset','crop','animation'))): continue
                images.append((key,obj.get('label') or {'scene.image':'背景','cg':'CG','memory':'回忆图片'}.get(key,key)))
            if allow('stage','actors'): self.form.addRow(button('添加角色…',self.addActorRequested.emit))
            if images:
                target=getattr(self,'image_target','scene.image')
                if target not in dict(images): target=images[0][0]
                self.image_target=target; c=ui.bound_component(template,target); actor=target.startswith('actor:')
                self.combo('编辑对象',images,target,self.choose_target)
                obj=state[target]; frame=c is not None and c['kind']=='frame'
                if not frame: self.note(obj.get('asset') or '尚未指定图片')
                if template is None or actor or ui.allowed(c,'asset'): self.form.addRow(button('从素材库选择…',lambda:self.browseRequested.emit('image',target)))
                if template is None or actor:
                    visible=QCheckBox('显示此对象'); visible.setChecked(obj['visible']); visible.toggled.connect(lambda value:self.patch(target,visible=value)); self.form.addRow(visible)
                if not frame: self.origin(target,'asset')
                if target!='scene.image' and (template is None or actor):
                    for field,label in [('x','水平位置 %'),('y','垂直位置 %')]: self.number(label,obj[field]*100,-200,200,lambda value,k=field:self.patch(target,**{k:value/100}),1)
                    self.number('对象大小',obj['zoom'],.05,5,lambda value:self.patch(target,zoom=value))
                    self.number('旋转角度',obj['rotate'],-360,360,lambda value:self.patch(target,rotate=value),1)
                    mirror=QCheckBox('左右镜像'); mirror.setChecked(obj['mirror']); mirror.toggled.connect(lambda value:self.patch(target,mirror=value)); self.form.addRow(mirror)
                if template is None or actor or ui.allowed(c,'crop'):
                    self.combo('框内适配',[('cover','填满并裁切'),('contain','完整显示'),('stretch','拉伸'),('native','原始尺寸')],obj['fit'],lambda value:self.patch(target,fit=value))
                    for field,label in [('image_x','横向取景'),('image_y','纵向取景')]: self.number(label,obj[field],0,1,lambda value,k=field:self.patch(target,**{k:value}),.05)
                    self.number('图片缩放',obj['image_zoom'],.05,5,lambda value:self.patch(target,image_zoom=value))
                if template is None or ui.allowed(c,'animation'):
                    frame=c is not None and c['kind']=='frame'
                    self.form.addRow(QLabel('框线动画' if frame else '内框动画'))
                    choices=[(key,label) for key,label in core.stage.ANIMATIONS.items() if key not in core.stage.curtain.EFFECTS and (key not in ('blink','film_grain','film_dust','scroll_left') or core.stage.is_image(target)) and (not frame or key in ('fade_in','fade_out','border_shake','boil','stop'))]
                    self.combo('添加动画',[('', '选择效果…')]+choices,'',lambda value:self.add_animation(target,value) if value else None)
                    self.animation_cards([a for a in n['animations'] if a['target']==target])
            self.form.addRow(button('播放本步演出',self.previewRequested.emit))
        elif self.section=='line':
            obj = state['dialogue']
            if allow('decoration','mode'): self.combo('样式',list(core.stage.decoration.MODES.items()),obj['decoration_mode'],lambda value:self.patch('dialogue',decoration_mode=value))
            if obj['decoration_mode']!='line' and allow('decoration','value'):
                heartbeat = obj['decoration_mode']=='heartbeat'
                self.number('每分钟心跳' if heartbeat else '数值',obj['decoration_value'],40 if heartbeat else 0,180 if heartbeat else 100,lambda value:self.patch('dialogue',decoration_value=value),1)
            self.origin('dialogue','decoration_mode')
            self.form.addRow(button('恢复沿用前步',lambda:self.inherit('dialogue',['decoration_mode','decoration_value'])))
            self.note('装饰条位于说话人与正文之间。样式保持到下一次更改；播放时查看运动。')
        elif self.section=='sound':
            for channel,label in [('music','音乐'),('ambience','环境声'),('sound','音效')]:
                cue = next((c for c in n['audio'] if c['channel']==channel),None)
                self.combo(label,[('inherit','沿用前步'),('play','播放'),('stop','停止')],cue['action'] if cue else 'inherit',lambda value,c=channel:self.audio_action(c,value))
                if cue and cue['action']=='play':
                    self.note(cue['asset'] or '请选择声音文件')
                    self.form.addRow(button('选择'+label+'…',lambda checked=False,c=channel:self.browseRequested.emit('audio',c)))
                    self.number('音量',cue['volume'],0,1,lambda value,c=channel:self.audio_value(c,'volume',value))
                    loop = QCheckBox('循环'); loop.setChecked(cue['loop']); loop.toggled.connect(lambda value,c=channel:self.audio_value(c,'loop',value)); self.form.addRow(loop)
                if cue:
                    self.number('淡入 / 淡出',cue['fade'],0,10,lambda value,c=channel:self.audio_value(c,'fade',value))
            self.note('沿用的音乐不会每步重播。音效只在设置它的步骤触发。')
        elif self.section=='text':
            if allow('speaker','text'):
                self.speaker=QLineEdit(d.speaker(i)); self.speaker.setObjectName('step-speaker'); self.speaker.setPlaceholderText('留空为旁白')
                self.speaker.textEdited.connect(lambda value:self.speakerEdited.emit(i,value)); self.form.addRow('说话人',self.speaker)
            choices=[('left','左对齐'),('center','居中'),('right','右对齐')]
            name_align=state[ui.target(part('speaker'))]['align'] if template and part('speaker') else state['dialogue']['name_align']
            if allow('speaker','align'): self.combo('说话人对齐',choices,name_align,lambda value:self.patch('dialogue',name_align=value)).setObjectName('name-align')
            texts=[(d.text_target(i),'正文')] if template is None else [(ui.target(c),c['name']) for c in components if c['kind'] in ('body','text') and c['fields']]
            if texts:
                if self.edit_target not in dict(texts): self.edit_target=texts[0][0]
                if len(texts)>1: self.combo('文字组件',texts,self.edit_target,self.choose_text)
                target=self.edit_target; obj=state[target]; c=ui.bound_component(template,target)
                if template is None or ui.allowed(c,'text'):
                    self.body=QPlainTextEdit(); self.body.setObjectName('step-text'); self.body.setPlaceholderText('输入正文…'); self.body.setMinimumHeight(180)
                    self.body.setUndoRedoEnabled(False); self.body.setPlainText(d.text(i) if target==d.text_target(i) else obj['text']); self.set_font_size(self.font_size)
                    body=self.body
                    body.textChanged.connect(lambda:self.textEdited.emit(i,body.toPlainText()) if target==d.text_target(i) else self.targetTextEdited.emit(i,target,body.toPlainText()))
                    self.form.addRow(dict(texts)[target],body); self.text_node_id=n['id']
                    if cursor_state:
                        position,anchor,focused,scroll=cursor_state; cursor=body.textCursor(); limit=body.document().characterCount()-1
                        cursor.setPosition(min(anchor,limit)); cursor.setPosition(min(position,limit),QTextCursor.KeepAnchor); body.setTextCursor(cursor)
                        if focused: body.setFocus()
                        body.verticalScrollBar().setValue(scroll)
                if template is None or ui.allowed(c,'align'): self.combo('正文对齐',choices,obj['align'],lambda value:self.patch(target,align=value)).setObjectName('body-align')
                if template is None or ui.allowed(c,'typewriter'):
                    toggle=QCheckBox('逐字显示'); toggle.setChecked(obj['typewriter']); toggle.toggled.connect(lambda value:self.patch(target,typewriter=value)); self.form.addRow(toggle)
                    self.number('字 / 秒',obj['text_speed'],1,200,lambda value:self.patch(target,text_speed=value),1)
                if ui.allowed(c,'animation'):
                    self.form.addRow(QLabel('文字动画'))
                    self.combo('添加动画',[('', '选择效果…')]+[(key,core.stage.ANIMATIONS[key]) for key in ('fade_in','fade_out','stop')],
                               '',lambda value:self.add_animation(target,value) if value else None)
                    self.animation_cards([a for a in n['animations'] if a['target']==target])
        elif self.section=='parameters':
            from .scripts import bindings
            from .script_ui import parameter_control
            for binding in bindings(d,i):
                if not binding.get('exposed'): continue
                self.form.addRow(QLabel(Path(binding['path']).name))
                specs=getattr(d,'script_metadata',{}).get(binding['id'],{}).get('properties',[])
                if not specs: self.note('正在等待画面预览读取脚本参数。')
                for spec in specs:
                    name=spec['name']
                    if name in binding['exposed']:
                        value=binding['parameters'].get(name,spec['default'])
                        self.form.addRow(name,parameter_control(spec,value,lambda value,b=binding,n=name:self.script_value(b['id'],n,value)))
        elif self.section=='buttons':
            for c in ui.buttons(template,n):
                self.form.addRow(QLabel(c['name']+' · '+ui.ACTIONS[c['action']]))
                if 'text' in c['fields']:
                    field=QLineEdit(c['text']); field.editingFinished.connect(lambda c=c,field=field:self.button_value(c['id'],'text',field.text())); self.form.addRow('文字',field)
                if c['action']=='jump' and 'destination' in c['fields']:
                    self.combo('目标步骤',[('', '下一步')]+[(step['id'],'%03d · %s'%(j+1,d.text(j)[:20] or step['chapter'])) for j,step in enumerate(d.doc['nodes'])],c['destination'],lambda value,key=c['id']:self.button_value(key,'destination',value))
        else:
            import hs_flow
            graph=d.flow();group=hs_flow.parent(graph,hs_flow.owner(graph,n['id']))
            self.combo('故事分组',[('', '未分组')]+[(g['id'],hs_flow.path(graph,g['id'])) for g in graph['groups']],group,lambda value:self.story_group(value))
            if template and not template['click']: self.note('本步由模板按钮推进。')
            else: self.combo('本步结束',[(k,v) for k,v in core.stage.ADVANCE.items() if k!='button' or part('button')],n['advance'],lambda value:self.node(advance=value))
            if n['advance']=='delay' and (template is None or template['click']):
                self.number('等待（秒）',n['advance_delay'],0,600,lambda value:self.node(advance_delay=value))
                self.combo('计时起点',[('text','文字显示完成'),('start','本步开始')],n['delay_anchor'],lambda value:self.node(delay_anchor=value))
            if template is None or template['click']:
                click = QCheckBox('允许点击提前继续'); click.setChecked(n['allow_click']); click.toggled.connect(lambda value:self.node(allow_click=value)); self.form.addRow(click)
            notes = QLineEdit(n['notes']); notes.editingFinished.connect(lambda:self.node(notes=notes.text())); self.form.addRow('制作备注',notes)
            end = d.impact(i); self.note('画面变化可能影响到第 %03d 步；后续已明确覆盖的属性保持各自设置。'%(end+1))
    def story_group(self,value):
        self.document.edit_flow('steps',[self.document.doc['nodes'][self.index]['id']],value);self.changed.emit()
    def button_value(self,key,field,value):
        self.document.set_ui_value(self.index,key,field,value); self.changed.emit()
    def script_value(self,key,field,value):
        import copy
        values=copy.deepcopy(self.document.doc['nodes'][self.index].get('script_values',{})); values.setdefault(key,{})[field]=value
        self.node(script_values=values)
    def animation_cards(self,effects):
        for ordinal,animation in enumerate(effects,1):
            card=QGroupBox('%02d · %s'%(ordinal,core.stage.ANIMATIONS[animation['effect']]))
            outer_form=self.form; self.form=QFormLayout(card); self.form.setSpacing(10)
            if animation['effect']!='stop':
                effect=animation['effect']; target=animation['target']
                fields=[('duration','时长（秒）',.01,60),('delay','延后（秒）',0,60)]
                if effect=='blink': fields.append(('hold','闭眼停留（秒）',0,max(0,animation['duration']-.01)))
                if effect in ('slide_in','slide_out','shake','float','breathe','blur','border_shake','boil'): fields.append(('amount','幅度',0,100))
                if effect in ('shake','float','breathe','flicker','border_shake','boil'): fields.append(('frequency','频率',.1,60))
                if effect in ('film_grain','film_dust'): fields.append(('amount','强度 %',0,100))
                if effect=='film_grain': fields.append(('frequency','颗粒更新 / 秒',1,30))
                for key,label,low,high in fields:
                    self.number(label,animation.get(key,.1),low,high,lambda value,a=animation,k=key:self.animation_value(a,k,value))
                if effect in ('shake','float','breathe','flicker','blur','border_shake','boil','scroll_left','film_grain','film_dust'):
                    loop = QCheckBox('循环'); loop.setChecked(animation['loop']); loop.toggled.connect(lambda value,a=animation:self.animation_value(a,'loop',value)); self.form.addRow(loop)
                if effect=='move':
                    self.combo('变化曲线',list(core.stage.EASINGS.items()),animation['easing'],lambda value,a=animation:self.animation_value(a,'easing',value))
                    self.note('从上一步的位置、大小、角度与取景过渡到本步设置。先拖动对象到终点，再播放检查。')
                if effect in ('border_shake','boil'):
                    self.note('作用于舞台框线与分割线。' if target=='scene.image' else '作用于这个对象的边框线条。')
                if effect=='blink': self.note('上下眼睑闭合，再睁开。时长包含闭眼停留；只作用于图片内框，正文保持可见。')
            if animation['effect']!='stop':
                self.form.addRow(button('在上方预览此动画',lambda checked=False,a=animation:self.animationPreviewRequested.emit(a['target'],a['effect'])))
            self.form.addRow(button('移除此动画',lambda checked=False,a=animation:self.remove_animation(a)))
            self.form=outer_form; self.form.addRow(card)

    def choose_target(self,target): self.image_target = target; self.targetSelected.emit(target); QTimer.singleShot(0,self.refresh)
    def add_animation(self,target,effect):
        node = self.document.doc['nodes'][self.index]
        family = core.stage.animation_family(effect)
        node['animations'] = [a for a in node['animations'] if a['target']!=target or (effect!='stop' and core.stage.animation_family(a['effect'])!=family)]
        node['animations'].append(core.stage.new_animation(target,effect=effect))
        if effect in ('border_shake','boil'):
            node['changes'][target]=dict(node['changes'].get(target) or {},border=True,border_width=1,border_color='#ededdf')
        self.document._changed(); self.changed.emit()
    def animation_value(self,animation,key,value):
        animation[key]=value
        if animation['effect']=='blink' and key=='duration': animation['hold']=min(animation.get('hold',.1),max(0,value-.01))
        self.document._changed(); self.changed.emit()
    def remove_animation(self,animation): self.document.doc['nodes'][self.index]['animations'].remove(animation); self.document._changed(); self.changed.emit()
    def inherit(self,target,fields): self.document.inherit_property(self.index,target,fields); self.changed.emit()
    def set_font_size(self,size):
        self.font_size=size
        if self.body is not None:
            font=self.body.font(); font.setPointSize(size); self.body.setFont(font)
    def audio_action(self,channel,action):
        state = self.document.state(self.index)['_audio'].get(channel,{})
        self.document.set_audio(self.index,channel,action,state.get('asset','')); self.changed.emit()
    def audio_value(self,channel,key,value):
        cue = next(c for c in self.document.doc['nodes'][self.index]['audio'] if c['channel']==channel)
        cue[key]=value; self.document._changed(); self.changed.emit()
