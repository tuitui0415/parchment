"""Template canvas edits layout; component declarations define step controls."""
import copy
import uuid
import tempfile
from pathlib import Path
from PySide6.QtCore import Qt,QRectF,Signal,QTimer
from PySide6.QtGui import QColor,QPainter,QPen,QImage
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QSplitter,QComboBox,QLineEdit,
    QFormLayout,QScrollArea,QDoubleSpinBox,QCheckBox,QLabel,QInputDialog,QMessageBox,QColorDialog,QTreeWidget,QTreeWidgetItem,QDialog,QDialogButtonBox)
import hs_core as core
from .document import Document,FONT_SUFFIXES,IMAGE_SUFFIXES
from .preview import PreviewCanvas,WIDTH,HEIGHT
from .script_ui import ScriptWorkbench
from .story import button

ui=core.templates


class TemplateCanvas(PreviewCanvas):
    selected=Signal(str)
    moved=Signal(str,dict)
    def __init__(self):
        super().__init__(); self.setMinimumSize(420,260); self.components=[]; self.current=''; self.picture=QImage(); self.drag=None
        self.setContextMenuPolicy(Qt.PreventContextMenu); self.remove_action.setShortcuts([])
        self.interactive=False; self.button_state='normal';self.setMouseTracking(True); self.setFocusPolicy(Qt.StrongFocus)
    def canvas_rect(self):
        scale=min(self.width()/WIDTH,self.height()/HEIGHT)
        return QRectF((self.width()-WIDTH*scale)/2,(self.height()-HEIGHT*scale)/2,WIDTH*scale,HEIGHT*scale)
    def bounds(self,c):
        r=self.canvas_rect(); return QRectF(r.x()+c['x']*r.width(),r.y()+c['y']*r.height(),c['w']*r.width(),c['h']*r.height())
    def paintEvent(self,event):
        p=QPainter(self); p.fillRect(self.rect(),QColor('#202124')); p.drawImage(self.canvas_rect(),self.picture)
        if self.interactive: p.end(); return
        selected=next((c for c in self.components if c['id']==self.current and c['kind']=='button'),None)
        if selected and self.button_state!='normal' and self.document:p.drawImage(self.bounds(selected),self.renderer.button_image(self.document,selected,self.button_state))
        for c in self.components:
            selected=c['id']==self.current; p.setPen(QPen(QColor('#b5c6e0' if selected else '#626870'),2 if selected else 1,Qt.SolidLine if selected else Qt.DashLine))
            r=self.bounds(c); p.setBrush(Qt.NoBrush); p.drawRect(r)
            if selected: p.fillRect(QRectF(r.right()-6,r.bottom()-6,12,12),QColor('#b5c6e0'))
        p.end()
    def mousePressEvent(self,event):
        if self.interactive: self.setFocus(); self.send_mouse(event,'button',True); return
        if event.button()!=Qt.LeftButton: return
        for c in reversed(self.components):
            r=self.bounds(c)
            if c['kind']=='frame' and r.adjusted(6,6,-6,-6).contains(event.position()): continue
            if r.adjusted(-6,-6,6,6).contains(event.position()):
                if c['kind']=='button' and c.get('hit_mask') and r.contains(event.position()) and self.document:
                    mask=self.renderer.image(self.document,c['hit_mask']);x=int((event.position().x()-r.x())/r.width()*mask.width());y=int((event.position().y()-r.y())/r.height()*mask.height())
                    if not mask.isNull() and mask.pixelColor(x,y).alphaF()<c.get('mask_threshold',.1):continue
                self.current=c['id']; self.selected.emit(c['id'])
                resize=QRectF(r.right()-10,r.bottom()-10,20,20).contains(event.position())
                self.drag=(c,event.position(),dict(c),resize); self.update(); return
    def mouseMoveEvent(self,event):
        if self.interactive: self.send_mouse(event,'move'); return
        if not self.drag: return
        c,start,old,resize=self.drag; r=self.canvas_rect(); delta=event.position()-start
        if resize:
            c['w']=max(.01,min(1-old['x'],old['w']+delta.x()/r.width())); c['h']=max(.01,min(1-old['y'],old['h']+delta.y()/r.height()))
        else:
            c['x']=max(0,min(1-c['w'],old['x']+delta.x()/r.width())); c['y']=max(0,min(1-c['h'],old['y']+delta.y()/r.height()))
        if self.live:
            target='button:'+c['id'] if c['kind']=='button' else ui.target(c)
            self.live.override(target,{k:c[k] for k in ('x','y','w','h')})
        self.update()
    def mouseReleaseEvent(self,event):
        if self.interactive: self.send_mouse(event,'button',False); return
        if self.drag:
            self.mouseMoveEvent(event); c,_,_,_=self.drag; self.drag=None
            self.moved.emit(c['id'],{k:c[k] for k in ('x','y','w','h')})
    def send_mouse(self,event,kind,pressed=False):
        if not self.live: return
        r=self.canvas_rect(); point=event.position()
        data=dict(type=kind,x=(point.x()-r.x())/r.width(),y=(point.y()-r.y())/r.height(),pressed=pressed)
        if kind=='button': data['button']={Qt.LeftButton:1,Qt.RightButton:2,Qt.MiddleButton:3}.get(event.button(),2)
        if kind=='wheel': data['button']=4 if event.angleDelta().y()>=0 else 5
        self.live.send_input(data)
    def wheelEvent(self,event):
        if self.interactive: self.send_mouse(event,'wheel',True)
        super().wheelEvent(event)
    def leaveEvent(self,event):
        if self.interactive and self.live:self.live.send_input(dict(type='move',x=-1,y=-1))
        super().leaveEvent(event)
    def keyPressEvent(self,event):
        if self.interactive: self.send_key(event,True)
        else: super().keyPressEvent(event)
    def keyReleaseEvent(self,event):
        if self.interactive:self.send_key(event,False)
        else:super().keyReleaseEvent(event)
    def event(self,event):
        from PySide6.QtCore import QEvent
        if getattr(self,'interactive',False) and event.type() in (QEvent.KeyPress,QEvent.KeyRelease) and event.key() in (Qt.Key_Tab,Qt.Key_Backtab):
            self.send_key(event,event.type()==QEvent.KeyPress);return True
        return super().event(event)
    def send_key(self,event,pressed):
        keys={Qt.Key_Escape:4194305,Qt.Key_Tab:4194306,Qt.Key_Backtab:4194306,Qt.Key_Return:4194309,Qt.Key_Enter:4194309,Qt.Key_Space:32}
        if self.live:self.live.send_input(dict(type='key',key=keys.get(event.key(),0),pressed=pressed,shift=bool(event.modifiers() & Qt.ShiftModifier),echo=event.isAutoRepeat()))
    def live_frame(self,picture,time):
        if self.interactive:self.picture=picture;self.update()
        else:super().live_frame(picture,time)
    def showEvent(self,event):
        if self.interactive:
            if self.live:self.live.set_transport(active=True)
        else:super().showEvent(event)
    def hideEvent(self,event):
        if self.interactive:
            if self.live:self.live.set_transport(active=False)
        else:super().hideEvent(event)


class TemplateEditor(QWidget):
    changed=Signal()
    previewRequested=Signal()
    flowRequested=Signal(str)
    def __init__(self,document,index=0):
        super().__init__(); self.document=document; self.index=index; self.key=''; self.current=''; self.loading=False; self.assets=document.assets()
        self.session=None; self.test_data=None
        layout=QVBoxLayout(self); toolbar=QHBoxLayout(); layout.addLayout(toolbar)
        self.templates=QComboBox(); self.templates.setMinimumWidth(170); toolbar.addWidget(self.templates)
        toolbar.addWidget(button('新建',self.new_template)); toolbar.addWidget(button('复制',self.duplicate_template)); toolbar.addWidget(button('删除模板',self.delete_template)); toolbar.addStretch()
        self.scope=QComboBox()
        for key,label in [('step','当前步骤'),('chapter','当前分组'),('project','整个作品')]: self.scope.addItem(label,key)
        toolbar.addWidget(self.scope); self.apply_button=button('应用模板',self.apply_template);toolbar.addWidget(self.apply_button)
        self.test_button=button('测试交互',self.toggle_test);toolbar.addWidget(self.test_button)
        self.states=QComboBox()
        for value,label in [('normal','编辑 · 默认'),('hover','编辑 · 悬停'),('pressed','编辑 · 按下')]:self.states.addItem(label,value)
        self.states.currentIndexChanged.connect(lambda:self.preview_button_state());toolbar.addWidget(self.states)
        split=QSplitter(); layout.addWidget(split)
        left=QWidget(); left_layout=QVBoxLayout(left); left_layout.setContentsMargins(0,0,0,0)
        self.name=QLineEdit(); self.name.setPlaceholderText('模板名称'); left_layout.addWidget(self.name)
        self.role=QComboBox();self.role.addItem('剧情模板','')
        for key,label in ui.PAGE_ROLES.items():self.role.addItem('游戏页面 · '+label,key)
        left_layout.addWidget(self.role);self.role.currentIndexChanged.connect(self.set_role)
        self.audio=QCheckBox('允许步骤设置声音'); self.click=QCheckBox('允许点击空白处推进'); left_layout.addWidget(self.audio); left_layout.addWidget(self.click)
        self.components=QTreeWidget(); self.components.setHeaderLabels(['组件层级']); left_layout.addWidget(self.components)
        self.kind=QComboBox()
        for key,label in ui.KINDS.items(): self.kind.addItem(label,key)
        left_layout.addWidget(self.kind); left_layout.addWidget(button('添加组件',self.add_component))
        row=QHBoxLayout(); row.addWidget(button('上移',lambda:self.reorder(-1))); row.addWidget(button('下移',lambda:self.reorder(1))); row.addWidget(button('删除',self.delete_component)); left_layout.addLayout(row)
        split.addWidget(left); self.canvas=TemplateCanvas(); center=QWidget(); center_layout=QVBoxLayout(center); center_layout.setContentsMargins(0,0,0,0)
        center_split=QSplitter(Qt.Vertical); center_layout.addWidget(center_split)
        viewport=QWidget(); viewport_layout=QVBoxLayout(viewport); viewport_layout.setContentsMargins(0,0,0,0); viewport_layout.addWidget(self.canvas,1); viewport_layout.addWidget(self.canvas.transport())
        center_split.addWidget(viewport); self.scripts=ScriptWorkbench(self); center_split.addWidget(self.scripts); center_split.setSizes([430,300]); split.addWidget(center)
        scroll=QScrollArea(); scroll.setWidgetResizable(True); self.properties=QWidget(); self.form=QFormLayout(self.properties); self.form.setSpacing(10); scroll.setWidget(self.properties); split.addWidget(scroll); split.setSizes([220,700,290])
        self.status=QLabel('拖动组件移动；拖动右下角调整大小。勾选的参数才会开放给本步演出。'); self.status.setWordWrap(True); layout.addWidget(self.status)
        self.timer=QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(80); self.timer.timeout.connect(self.render)
        self.templates.currentIndexChanged.connect(self.choose_template); self.components.currentItemChanged.connect(self.choose_component)
        self.name.editingFinished.connect(lambda:self.template_property('name',self.name.text().strip() or '未命名模板'))
        self.audio.toggled.connect(lambda v:self.template_property('audio',v)); self.click.toggled.connect(lambda v:self.template_property('click',v))
        self.canvas.selected.connect(self.select_component); self.canvas.moved.connect(self.move_component)
        self.canvas.scriptFeedback.connect(self.scripts.receive_feedback); self.canvas.runtimeError.connect(self.scripts.runtime_error)
        self.refresh()
    def refresh(self):
        if getattr(self,'script_document',None) is not self.document:
            self.scripts.open_path=None; self.scripts.baseline=''; self.scripts.code.clear(); self.scripts.feedback={}; self.scripts.refresh_tree(); self.script_document=self.document
        self.revision=self.document.revision; self.loading=True; key=self.key or self.document.doc['nodes'][self.index].get('ui_template','reading')
        self.templates.clear()
        for k,t in self.document.doc.get('ui_templates',{}).items(): self.templates.addItem(t['name'],k)
        self.templates.setCurrentIndex(max(0,self.templates.findData(key))); self.loading=False; self.choose_template()
    def choose_template(self,*_):
        if self.loading: return
        if self.session:self.end_test()
        self.key=self.templates.currentData()
        if not self.key: return
        self.draft=copy.deepcopy(self.document.doc['ui_templates'][self.key]); self.loading=True
        self.name.setText(self.draft['name']); self.audio.setChecked(self.draft['audio']); self.click.setChecked(self.draft['click'])
        role=self.page_role();self.role.setCurrentIndex(max(0,self.role.findData(role)));self.scope.setEnabled(not role);self.apply_button.setEnabled(not role);self.loading=False
        self.refresh_components(); self.timer.start()
    def refresh_components(self):
        self.components.blockSignals(True); self.components.clear()
        root=QTreeWidgetItem(self.components,['页面']); root.setData(0,Qt.UserRole,''); selected=root
        for c in self.draft['components']:
            item=QTreeWidgetItem(root,[c['name']+' · '+ui.KINDS[c['kind']]]); item.setData(0,Qt.UserRole,c['id'])
            if c['id']==self.current: selected=item
        root.setExpanded(True); self.components.setCurrentItem(selected); self.components.blockSignals(False); self.choose_component(selected)
    def choose_component(self,item,*_):
        self.current=item.data(0,Qt.UserRole) if item else ''
        self.canvas.current=self.current; self.canvas.update(); self.show_properties()
    def select_component(self,key):
        root=self.components.topLevelItem(0)
        for i in range(root.childCount()):
            if root.child(i).data(0,Qt.UserRole)==key: self.components.setCurrentItem(root.child(i)); return
    def current_component(self): return next((c for c in self.draft['components'] if c['id']==self.current),None)
    def commit(self,refresh=False):
        self.document.update_template(self.key,self.draft,merge=True); self.revision=self.document.revision; self.changed.emit(); self.timer.start()
        if refresh: QTimer.singleShot(0,self.refresh_components)
    def template_property(self,key,value):
        if self.loading: return
        self.draft[key]=value; self.commit()
        if key=='name': self.templates.setItemText(self.templates.currentIndex(),value)
    def property(self,key,value):
        c=self.current_component()
        if c is None: return
        c[key]=value; self.commit(key=='name')
    def move_component(self,key,values):
        self.current=key; self.current_component().update(values); self.commit(); self.show_properties()
    def text(self,label,key,c):
        field=QLineEdit(str(c[key])); field.editingFinished.connect(lambda:self.property(key,field.text())); self.form.addRow(label,field)
    def number(self,label,key,c,low,high,scale=1):
        field=QDoubleSpinBox(); field.setRange(low,high); field.setDecimals(2); field.setValue(c[key]*scale)
        field.editingFinished.connect(lambda:self.property(key,field.value()/scale)); self.form.addRow(label,field)
    def combo(self,label,key,c,choices):
        field=QComboBox()
        for value,name in choices: field.addItem(name,value)
        field.setCurrentIndex(max(0,field.findData(c[key]))); field.currentIndexChanged.connect(lambda:self.property(key,field.currentData())); self.form.addRow(label,field)
    def flag(self,label,key,c):
        field=QCheckBox(label); field.setChecked(c[key]); field.toggled.connect(lambda value:self.property(key,value)); self.form.addRow(field)
    def color(self,label,key,c):
        def choose():
            value=QColorDialog.getColor(QColor(c[key]),self,label)
            if value.isValid(): self.property(key,value.name()); self.show_properties()
        self.form.addRow(label,button(c[key],choose))
    def show_properties(self):
        while self.form.rowCount(): self.form.removeRow(0)
        c=self.current_component()
        if c is None:
            self.form.addRow(QLabel('页面 · 1600 × 900 输出画布'))
            start=QComboBox();start.addItem('第一步','')
            for i,n in enumerate(self.document.doc['nodes']):start.addItem('%03d · %s'%(i+1,self.document.text(i)[:18] or n['chapter']),n['id'])
            start.setCurrentIndex(max(0,start.findData(self.document.doc.get('game_ui',{}).get('start',''))))
            start.currentIndexChanged.connect(lambda:self.game_property('start',start.currentData()));self.form.addRow('新游戏入口',start)
            self.form.addRow(button('配置 CG 鉴赏与解锁',self.gallery_dialog))
            self.scripts.show_bindings(self.form,self.draft); return
        c=dict(ui.component(c['kind']),**c)
        self.text('组件名称','name',c)
        for key,label in [('x','横向 %'),('y','纵向 %'),('w','宽度 %'),('h','高度 %')]: self.number(label,key,c,1 if key in ('w','h') else 0,100,100)
        if c['kind'] in ('body','speaker','text','button','panel'):
            self.text('默认文字','text',c); self.number('字号','size',c,8,160)
            fonts=[('', '系统字体')]+[(p,Path(p).stem) for p in self.assets if Path(p).suffix.lower() in FONT_SUFFIXES]
            self.combo('字体','font',c,fonts); self.combo('对齐','align',c,[('left','左对齐'),('center','居中'),('right','右对齐')]); self.color('文字颜色','color',c)
        if c['kind'] in ('image','stage'):
            assets=[('', '无图片')]+[(p,Path(p).name) for p in self.assets if Path(p).suffix.lower() in IMAGE_SUFFIXES]
            self.combo('默认图片','asset',c,assets)
            self.combo('默认适配','fit',c,[('cover','填满并裁切'),('contain','完整显示'),('stretch','拉伸'),('native','原始尺寸')])
            self.number('默认图片缩放','image_zoom',c,.05,5)
            for key,label in [('image_x','默认横向取景 %'),('image_y','默认纵向取景 %')]: self.number(label,key,c,0,100,100)
        if c['kind']=='stage':
            self.flag('四面 3D 场景','four_sides',c); self.combo('默认展示面','stage_face',c,list(enumerate(core.stage.parchment.FACES)))
            self.combo('默认形态','stage_form',c,list(core.stage.parchment.FORMS.items()))
            self.number('内外框间距（1280 基准）','stage_inset',dict(c,stage_inset=c.get('stage_inset',0)),0,64)
        if c['kind']=='decoration':
            self.combo('默认样式','decoration_mode',c,list(core.stage.decoration.MODES.items())); self.number('默认数值','decoration_value',c,0,180)
        if c['kind']=='body':
            self.flag('默认逐字显示','typewriter',c); self.number('默认字 / 秒','text_speed',c,1,200)
        if c['kind']!='frame': self.flag('填充底色','box',c); self.color('底色','background',c)
        self.flag('显示边框','border',c); self.color('边框颜色','border_color',c); self.number('线宽','border_width',c,0,20)
        if c['kind']=='button':
            import hs_flow
            role=self.page_role();destination=hs_flow.target(self.document.flow(),'page:'+role,c['id']) if role else None
            if destination:
                target=hs_flow.node(self.document.flow(),destination)
                self.form.addRow(QLabel('流程连接：'+(target['name'] if target else destination)))
                self.form.addRow(button('在流程中修改去向',lambda:self.flowRequested.emit('page:'+role)))
            self.combo('点击功能','action',c,list(ui.ACTIONS.items())); self.combo('默认目标','destination',c,[('', '下一步')]+[(n['id'],'%03d · %s'%(i+1,self.document.text(i)[:18] or n['chapter'])) for i,n in enumerate(self.document.doc['nodes'])])
            self.color('悬停底色','hover_background',c); self.color('按下底色','pressed_background',c)
            if c['action'] in ui.READING_ACTIONS:
                self.color('悬停文字颜色','hover_color',dict(c,hover_color=c.get('hover_color',c['color'])))
                self.color('按下文字颜色','pressed_color',dict(c,pressed_color=c.get('pressed_color',c['color'])))
            assets=[('', '矩形区域')]+[(p,Path(p).name) for p in self.assets if Path(p).suffix.lower() in IMAGE_SUFFIXES]
            self.combo('人物剪影 / 点击蒙版','hit_mask',c,assets)
            self.flag('仅悬停或键盘选中时显示','hover_only',c);self.flag('标签竖排','vertical',c)
            self.number('标签横向 %','label_x',c,0,100,100);self.number('标签纵向 %','label_y',c,0,100,100)
            self.number('点击透明度阈值 %','mask_threshold',c,0,100,100)
            self.form.addRow(QLabel('蒙版透明处不接收点击；黑色剪影与标签只在人物区域内显示。'))
        if c['kind']=='panel':
            self.combo('功能内容','panel_kind',c,[(k,ui.PAGE_ROLES[k]) for k in ('load','save','settings','gallery')])
            for key,label in [('columns','列数'),('rows','行数')]:
                field=QComboBox()
                for n in range(1,7):field.addItem(str(n),n)
                field.setCurrentIndex(c[key]-1);field.currentIndexChanged.connect(lambda _,f=field,k=key:self.property(k,f.currentData()));self.form.addRow(label,field)
        self.form.addRow(QLabel('允许本步演出修改'))
        for field,label in ui.COMPONENTS[c['kind']][1].items():
            flag=QCheckBox(label); flag.setChecked(field in c['fields']); flag.toggled.connect(lambda enabled,f=field:self.allow_field(f,enabled)); self.form.addRow(flag)
        self.scripts.show_bindings(self.form,c)
    def allow_field(self,field,enabled):
        c=self.current_component(); fields=set(c['fields']); fields.add(field) if enabled else fields.discard(field); self.property('fields',sorted(fields))
    def new_template(self):
        name,ok=QInputDialog.getText(self,'新建模板','名称')
        if ok and name.strip():
            self.key=uuid.uuid4().hex[:12]; self.document.update_template(self.key,dict(name=name.strip(),components=[],audio=True,click=True)); self.changed.emit(); self.refresh()
    def duplicate_template(self):
        self.document.break_merge(); draft=copy.deepcopy(self.draft); draft['name']+=' 副本'; self.key=uuid.uuid4().hex[:12]
        for owner in [draft]+draft['components']:
            for binding in owner.get('scripts',[]): binding['id']=uuid.uuid4().hex[:12]
        self.document.update_template(self.key,draft); self.changed.emit(); self.refresh()
    def delete_template(self):
        if self.page_role():QMessageBox.information(self,'模板正在使用','请先将此模板改为剧情模板，解除游戏页面绑定。');return
        if len(self.document.doc['ui_templates'])==1: QMessageBox.information(self,'保留模板','模板库至少保留一个模板。'); return
        if any(n.get('ui_template')==self.key for n in self.document.doc['nodes']): QMessageBox.information(self,'模板正在使用','请先为引用此模板的步骤选择其他模板。'); return
        self.document.doc['ui_templates'].pop(self.key); self.document._changed(); self.key=''; self.changed.emit(); self.refresh()
    def add_component(self):
        kind=self.kind.currentData()
        if kind in ui.SINGLE and any(c['kind']==kind for c in self.draft['components']): self.status.setText('此模板已包含'+ui.KINDS[kind]+'。'); return
        self.document.break_merge(); c=ui.component(kind); self.draft['components'].append(c); self.current=c['id']; self.commit(True)
    def delete_component(self):
        self.document.break_merge(); self.draft['components']=[c for c in self.draft['components'] if c['id']!=self.current]; self.current=''; self.commit(True)
    def reorder(self,offset):
        row=next((i for i,c in enumerate(self.draft['components']) if c['id']==self.current),-1); other=row+offset
        if row>=0 and 0<=other<len(self.draft['components']):
            self.document.break_merge(); items=self.draft['components']; items[row],items[other]=items[other],items[row]; self.commit(True)
    def apply_template(self):
        if self.page_role():return
        problems=ui.validate(self.document.doc)
        if problems: QMessageBox.warning(self,'检查模板','\n'.join(problems)); return
        self.document.apply_ui_template(self.key,self.index,self.scope.currentData()); self.changed.emit(); self.status.setText('已应用；后续修改模板会同步更新引用它的步骤。')
    def render(self):
        if self.session:return
        if self.page_role():
            from .game_pages import page_document
            preview=page_document(self.document,self.page_role());index=0
        else:
            doc=copy.deepcopy(self.document.doc); doc['nodes'][self.index]['ui_template']=self.key
            preview=Document(doc,path=self.document.path,asset_root=self.document.asset_root);index=self.index
        self.canvas.components=copy.deepcopy(self.draft['components']); self.canvas.set_document(preview,index,animate=False)
    def page_role(self):return next((r for r,k in self.document.doc.get('game_ui',{}).get('pages',{}).items() if k==self.key),'')
    def preview_button_state(self):self.canvas.button_state=self.states.currentData();self.canvas.update()
    def game_property(self,key,value):
        config=self.document.doc.setdefault('game_ui',dict(id=uuid.uuid4().hex,pages={}))
        config[key]=value;self.document._changed();self.revision=self.document.revision;self.changed.emit();self.timer.start()
    def set_role(self,*_):
        if self.loading:return
        if self.role.currentData() and any(n.get('ui_template')==self.key for n in self.document.doc['nodes']):
            self.loading=True;self.role.setCurrentIndex(0);self.loading=False
            QMessageBox.information(self,'模板仍用于剧情','请先复制此模板，再把副本设为游戏页面。');return
        pages=dict(self.document.doc.get('game_ui',{}).get('pages',{}));pages={r:k for r,k in pages.items() if k!=self.key}
        role=self.role.currentData()
        if role:pages[role]=self.key
        self.game_property('pages',pages);self.scope.setEnabled(not role);self.apply_button.setEnabled(not role)
    def toggle_test(self):
        if self.session:self.end_test();return
        from .game_session import GameSession
        self.timer.stop();self.test_data=tempfile.TemporaryDirectory(prefix='parchment-interaction-test-')
        live=self.canvas.ensure_live();live.stop();live.packet_options={};live.control['inputs']=[]
        self.session=GameSession(self.document,live,self.test_data.name,self)
        self.session.error.connect(lambda text:self.status.setText(text));self.session.viewChanged.connect(self.test_view);self.session.finished.connect(self.end_test)
        self.canvas.interactive=True;self.canvas.transport_bar.hide();self.test_button.setText('结束测试')
        self.templates.setEnabled(False);self.properties.setEnabled(False);self.components.setEnabled(False);self.role.setEnabled(False)
        self.status.setText('交互测试 · 点击人物或按钮；Tab 切换，Enter 确认，Esc 返回 / 暂停。测试存档与正式游戏隔离。')
        try:
            if self.page_role():self.session.show_page(self.page_role(),False)
            else:
                self.session.document.doc['nodes'][self.index]['ui_template']=self.key;self.session.start_at(self.session.document.doc['nodes'][self.index]['id'])
        except (OSError,ValueError) as error:self.end_test();QMessageBox.warning(self,'无法测试',str(error))
    def test_view(self,document,index):self.canvas.document=document;self.canvas.index=index
    def end_test(self):
        if self.session:
            self.session.playback.gameCommand.disconnect(self.session.command);self.session.playback.stop();self.session.deleteLater();self.session=None
        if self.canvas.live:self.canvas.live.packet_options={};self.canvas.live.managed_audio=False;self.canvas.live.control['inputs']=[]
        if self.test_data:self.test_data.cleanup();self.test_data=None
        self.canvas.interactive=False;self.canvas.transport_bar.show();self.test_button.setText('测试交互')
        for widget in (self.templates,self.properties,self.components,self.role):widget.setEnabled(True)
        self.status.setText('拖动组件移动；拖动右下角调整大小。勾选的参数才会开放给本步演出。');self.timer.start()
    def gallery_dialog(self):
        dialog=QDialog(self);dialog.setWindowTitle('CG 鉴赏');dialog.resize(850,480);layout=QVBoxLayout(dialog)
        layout.addWidget(QLabel('选择素材与解锁步骤；留空表示初始可查看。游玩解锁进度不写入工程。'))
        tree=QTreeWidget();tree.setHeaderLabels(['名称','图片','首次解锁步骤']);layout.addWidget(tree)
        entries=copy.deepcopy(self.document.doc.get('game_ui',{}).get('gallery',[]));rows=[]
        def add(entry=None):
            entry=entry or dict(id=uuid.uuid4().hex[:12],title='CG',asset='',unlock='')
            item=QTreeWidgetItem(tree);name=QLineEdit(entry['title']);asset=QComboBox();unlock=QComboBox();unlock.addItem('初始可查看','')
            for p in self.assets:
                if Path(p).suffix.lower() in IMAGE_SUFFIXES:asset.addItem(Path(p).name,p)
            asset.setCurrentIndex(max(0,asset.findData(entry['asset'])))
            for i,n in enumerate(self.document.doc['nodes']):unlock.addItem('%03d · %s'%(i+1,self.document.text(i)[:20]),n['id'])
            unlock.setCurrentIndex(max(0,unlock.findData(entry.get('unlock',''))))
            for j,widget in enumerate((name,asset,unlock)):tree.setItemWidget(item,j,widget)
            rows.append((item,entry['id'],name,asset,unlock))
        for entry in entries:add(entry)
        row=QHBoxLayout();row.addWidget(button('添加图片',lambda:add()));row.addWidget(button('移除',lambda:tree.takeTopLevelItem(tree.indexOfTopLevelItem(tree.currentItem())) if tree.currentItem() else None));row.addStretch();layout.addLayout(row)
        buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
        if dialog.exec()==QDialog.Accepted:self.game_property('gallery',[dict(id=ident,title=name.text().strip() or 'CG',asset=asset.currentData(),unlock=unlock.currentData()) for item,ident,name,asset,unlock in rows if tree.indexOfTopLevelItem(item)>=0 and asset.currentData()])

