"""Independent graph window over the same story groups used by the outline."""
import copy
import math
from PySide6.QtCore import Qt,Signal,QPointF,QRectF,QTimer
from PySide6.QtGui import QColor,QPen,QPainter,QPainterPath,QPainterPathStroker,QFont
from PySide6.QtWidgets import (QMainWindow,QWidget,QVBoxLayout,QSplitter,QTreeWidget,QTreeWidgetItem,
    QGraphicsView,QGraphicsScene,QGraphicsObject,QGraphicsEllipseItem,QGraphicsPathItem,QLabel,QLineEdit,
    QFormLayout,QScrollArea,QComboBox,QInputDialog,QMenu,QMessageBox,QListWidget)
import hs_flow as flow
from .story import button

COLORS={'story':'#9caeb7','group':'#b8af97','choice':'#c9ad75','merge':'#88aaa1','page':'#ada1bc','entry':'#8faba0','end':'#8c8d94','external':'#73777d'}
LABELS={'story':'剧情','group':'集合','choice':'选项','merge':'汇合','page':'界面','entry':'入口','end':'结束','external':'跨组连接'}


class Port(QGraphicsEllipseItem):
    def __init__(self,item,ident,label,output,y):
        super().__init__(-6,-6,12,12,item);self.ident=ident;self.output=output;self.label=label
        self.setPos(242 if output else 0,y);self.setBrush(QColor(COLORS[item.value['kind']]))
        self.setPen(QPen(QColor('#17191d'),2));self.setZValue(3);self.setToolTip(label+' · 拖动连接')


class Node(QGraphicsObject):
    def __init__(self,editor,value,inputs,outputs,detail=''):
        super().__init__();self.editor=editor;self.value=value;self.detail=detail
        self.height=90+max(len(inputs),len(outputs),1)*25
        self.setFlags(QGraphicsObject.ItemIsSelectable|QGraphicsObject.ItemSendsGeometryChanges|QGraphicsObject.ItemIsMovable)
        self.inputs=[Port(self,ident,label,False,99+i*25) for i,(ident,label) in enumerate(inputs)]
        self.outputs=[Port(self,ident,label,True,99+i*25) for i,(ident,label) in enumerate(outputs)]
        self.setToolTip(value['name']+'\n'+detail+'\n双击进入或定位；拖动圆点连接')
    def boundingRect(self):return QRectF(-8,-2,258,self.height+5)
    def paint(self,painter,option,widget=None):
        painter.setRenderHint(QPainter.Antialiasing);selected=self.isSelected();color=QColor(COLORS[self.value['kind']])
        painter.setBrush(QColor('#25282d' if selected else '#1d2025'));painter.setPen(QPen(color if selected else QColor('#3c4047'),1.6 if selected else 1))
        painter.drawRoundedRect(QRectF(0,0,242,self.height),8,8)
        painter.setPen(color);font=QFont();font.setPixelSize(11);painter.setFont(font);painter.drawText(QRectF(14,10,214,18),Qt.AlignLeft,LABELS[self.value['kind']])
        font.setPixelSize(15);font.setBold(True);painter.setFont(font);painter.setPen(QColor('#e4e5e7'))
        painter.drawText(QRectF(14,32,214,24),Qt.AlignLeft,painter.fontMetrics().elidedText(self.value['name'],Qt.ElideRight,212))
        font.setPixelSize(11);font.setBold(False);painter.setFont(font);painter.setPen(QColor('#989da6'))
        painter.drawText(QRectF(14,60,214,20),Qt.AlignLeft,painter.fontMetrics().elidedText(self.detail,Qt.ElideRight,214))
        for port in self.inputs+self.outputs:
            painter.drawText(QRectF(13 if not port.output else 126,port.y()-9,104,20),Qt.AlignRight if port.output else Qt.AlignLeft,painter.fontMetrics().elidedText(port.label,Qt.ElideRight,103))
    def itemChange(self,change,value):
        if change==QGraphicsObject.ItemPositionHasChanged and not self.editor.building:self.editor.update_edges()
        return super().itemChange(change,value)
    def mouseDoubleClickEvent(self,event):
        QTimer.singleShot(0,lambda:self.editor.open_node(self.value['id']));event.accept()


class Edge(QGraphicsPathItem):
    def __init__(self,source,target,spec):
        super().__init__();self.source=source;self.target=target;self.spec=spec
        self.setZValue(-1);self.setFlag(QGraphicsPathItem.ItemIsSelectable);self.setToolTip('选择连线后按 Delete 断开')
        self.update_path()
    def shape(self):
        stroke=QPainterPathStroker();stroke.setWidth(12);return stroke.createStroke(self.path())
    def update_path(self):
        a=self.source.scenePos();b=self.target.scenePos();path=QPainterPath(a);bend=max(65,abs(b.x()-a.x())*.5)
        path.cubicTo(a+QPointF(bend,0),b-QPointF(bend,0),b);self.setPath(path)
    def paint(self,painter,option,widget=None):
        self.setPen(QPen(QColor('#e0c899' if self.isSelected() else '#6d7785'),2.2 if self.isSelected() else 1.5));super().paint(painter,option,widget)
        point=self.path().pointAtPercent(.96);before=self.path().pointAtPercent(.94);angle=math.atan2(point.y()-before.y(),point.x()-before.x())
        painter.drawLine(point,point-QPointF(math.cos(angle-.5)*8,math.sin(angle-.5)*8));painter.drawLine(point,point-QPointF(math.cos(angle+.5)*8,math.sin(angle+.5)*8))


class Canvas(QGraphicsView):
    def __init__(self,editor,scene):
        super().__init__(scene);self.editor=editor;self.wire=None;self.start=None;self.pan=None;self.space=False;self.before={}
        self.setRenderHints(QPainter.Antialiasing|QPainter.TextAntialiasing);self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse);self.setBackgroundBrush(QColor('#131519'));self.setMinimumWidth(360)
        self.setViewportUpdateMode(QGraphicsView.BoundingRectViewportUpdate)
    def drawBackground(self,painter,rect):
        super().drawBackground(painter,rect);painter.setPen(QPen(QColor('#272b31'),1))
        size=32
        for x in range(int(rect.left())//size*size,int(rect.right())+size,size):
            for y in range(int(rect.top())//size*size,int(rect.bottom())+size,size):painter.drawPoint(QPointF(x,y))
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self.editor,'mini'):self.editor.mini.move(max(8,self.viewport().width()-180),max(8,self.viewport().height()-118))
    def wheelEvent(self,event):
        if event.modifiers()&Qt.ShiftModifier:
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value()-event.angleDelta().y());return
        factor=1.0015**event.angleDelta().y();scale=self.transform().m11()
        if .2<scale*factor<2.5:self.scale(factor,factor)
        self.editor.mini.update();event.accept()
    def mousePressEvent(self,event):
        item=self.itemAt(event.position().toPoint())
        if event.button()==Qt.MiddleButton or self.space and event.button()==Qt.LeftButton:
            self.pan=event.position();self.setCursor(Qt.ClosedHandCursor);event.accept();return
        if event.button()==Qt.LeftButton and isinstance(item,Port) and item.output:
            self.start=item;self.wire=QGraphicsPathItem();self.wire.setZValue(-.5);self.wire.setPen(QPen(QColor('#dbca9e'),2,Qt.DashLine));self.scene().addItem(self.wire);event.accept();return
        self.before={key:[n.x(),n.y()] for key,n in self.editor.items.items()}
        if event.button()==Qt.LeftButton and event.modifiers()&Qt.ShiftModifier and isinstance(item,Node):
            item.setSelected(not item.isSelected());event.accept();return
        super().mousePressEvent(event)
    def mouseMoveEvent(self,event):
        if self.pan is not None:
            delta=event.position()-self.pan;self.pan=event.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value()-round(delta.x()));self.verticalScrollBar().setValue(self.verticalScrollBar().value()-round(delta.y()));return
        if self.wire:
            a=self.start.scenePos();b=self.mapToScene(event.position().toPoint());p=QPainterPath(a);p.cubicTo(a+QPointF(90,0),b-QPointF(90,0),b);self.wire.setPath(p);return
        super().mouseMoveEvent(event)
    def mouseReleaseEvent(self,event):
        if self.pan is not None:self.pan=None;self.unsetCursor();event.accept();return
        if self.wire:
            port=self.start;item=self.itemAt(event.position().toPoint());source,key=port.ident
            self.scene().removeItem(self.wire);self.wire=None;self.start=None
            if isinstance(item,Port) and not item.output:
                destination=item.ident;QTimer.singleShot(0,lambda:self.editor.connect_port(source,key,destination))
            elif item is None:
                pos=self.mapToScene(event.position().toPoint());screen=event.globalPosition().toPoint()
                QTimer.singleShot(0,lambda:self.editor.create_menu(screen,pos,(source,key)))
            event.accept();return
        super().mouseReleaseEvent(event)
        positions={key:[n.x(),n.y()] for key,n in self.editor.items.items() if self.before.get(key)!=[n.x(),n.y()]}
        if positions:QTimer.singleShot(0,lambda:self.editor.commit('positions',positions))
    def keyPressEvent(self,event):
        if event.key()==Qt.Key_A and event.modifiers()&Qt.ControlModifier:
            for item in self.editor.items.values():item.setSelected(True)
            event.accept()
        elif event.key()==Qt.Key_Space:self.space=True;event.accept()
        elif event.key()==Qt.Key_F:self.editor.fit(selection=True)
        elif event.key() in (Qt.Key_Delete,Qt.Key_Backspace):self.editor.remove_selected()
        elif event.key()==Qt.Key_Escape:
            if self.wire:self.scene().removeItem(self.wire);self.wire=None;self.start=None
            else:self.scene().clearSelection()
        else:super().keyPressEvent(event)
    def keyReleaseEvent(self,event):
        if event.key()==Qt.Key_A and event.modifiers()&Qt.ControlModifier:
            for item in self.editor.items.values():item.setSelected(True)
            event.accept()
        elif event.key()==Qt.Key_Space:self.space=False
        super().keyReleaseEvent(event)
    def contextMenuEvent(self,event):self.editor.context_menu(event.globalPos(),self.mapToScene(event.pos()))


class MiniMap(QWidget):
    def __init__(self,editor):
        super().__init__(editor.view.viewport());self.editor=editor;self.setFixedSize(168,106);self.mapping=None
        self.setToolTip('点击缩略图定位')
    def paintEvent(self,event):
        p=QPainter(self);p.fillRect(self.rect(),QColor('#191c21'));p.setPen(QColor('#454a53'));p.drawRect(self.rect().adjusted(0,0,-1,-1))
        rect=self.editor.scene.itemsBoundingRect().adjusted(-30,-30,30,30)
        if rect.isEmpty():return
        scale=min(152/rect.width(),90/rect.height());self.mapping=(rect,scale)
        p.translate(8,8);p.scale(scale,scale);p.translate(-rect.left(),-rect.top())
        for item in self.editor.items.values():p.fillRect(item.sceneBoundingRect(),QColor(COLORS[item.value['kind']]))
        visible=self.editor.view.mapToScene(self.editor.view.viewport().rect()).boundingRect();p.setBrush(Qt.NoBrush);p.setPen(QPen(QColor('#eeeeee'),1/scale));p.drawRect(visible)
    def mousePressEvent(self,event):
        if self.mapping:
            rect,scale=self.mapping;self.editor.view.centerOn(rect.topLeft()+(event.position()-QPointF(8,8))/scale);self.update()


class FlowEditor(QMainWindow):
    changed=Signal();locateRequested=Signal(int);templateRequested=Signal(str);playRequested=Signal(str)
    def __init__(self,document,parent=None):
        super().__init__(parent,Qt.Window);self.document=document;self.scope='';self.building=False;self.items={};self.lines=[];self.cameras={};self.revision=-1
        self.setWindowTitle('游戏流程 — parchment');self.resize(1320,820);self.setMinimumSize(940,580)
        toolbar=self.addToolBar('流程');toolbar.setMovable(False)
        toolbar.addWidget(button('上一级',self.up));self.breadcrumb=QLabel('整个游戏');toolbar.addWidget(self.breadcrumb)
        toolbar.addSeparator();toolbar.addWidget(button('＋ 添加',lambda:self.create_menu(self.mapToGlobal(self.rect().center()),self.view.mapToScene(self.view.viewport().rect().center()))))
        toolbar.addWidget(button('打包为集合',self.pack));toolbar.addWidget(button('撤销',self.undo));toolbar.addWidget(button('重做',self.redo))
        toolbar.addSeparator();toolbar.addWidget(button('适应画布',self.fit));toolbar.addWidget(button('整理本层',self.arrange));toolbar.addWidget(button('检查流程',self.check))
        splitter=QSplitter();self.setCentralWidget(splitter)
        left=QWidget();layout=QVBoxLayout(left);layout.setContentsMargins(10,10,10,10)
        self.search=QLineEdit();self.search.setPlaceholderText('查找分组、节点或正文');layout.addWidget(self.search)
        self.tree=QTreeWidget();self.tree.setHeaderHidden(True);layout.addWidget(self.tree)
        self.results=QListWidget();self.results.hide();layout.addWidget(self.results);splitter.addWidget(left)
        self.scene=QGraphicsScene(self);self.view=Canvas(self,self.scene);splitter.addWidget(self.view);self.mini=MiniMap(self)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True);self.properties=QWidget();self.form=QFormLayout(self.properties);self.scroll.setWidget(self.properties);splitter.addWidget(self.scroll)
        splitter.setSizes([210,810,280]);left.setMinimumWidth(165);self.scroll.setMinimumWidth(240)
        self.tree.itemClicked.connect(lambda item:self.navigate(item.data(0,Qt.UserRole)))
        self.search.textChanged.connect(self.search_nodes);self.results.itemActivated.connect(lambda item:self.reveal(item.data(Qt.UserRole)))
        self.scene.selectionChanged.connect(self.selection_changed)
        self.view.horizontalScrollBar().valueChanged.connect(lambda *_:self.mini.update());self.view.verticalScrollBar().valueChanged.connect(lambda *_:self.mini.update())
        self.statusBar().showMessage('双击集合进入 · 拖动圆点连接 · 空格 / 中键平移 · 滚轮缩放 · Shift 多选 · F 定位')
        self.refresh();QTimer.singleShot(0,self.initial_view)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'mini'):self.mini.move(max(8,self.view.viewport().width()-180),max(8,self.view.viewport().height()-118))
    def navigate(self,scope):
        if scope==self.scope and self.items:return
        self.cameras[self.scope]=(self.view.transform(),self.view.mapToScene(self.view.viewport().rect().center()))
        self.scope=scope or '';self.refresh(force=True)
        if self.scope in self.cameras:
            transform,center=self.cameras[self.scope];self.view.setTransform(transform);self.view.centerOn(center)
        else:self.initial_view()
    def up(self):self.navigate(flow.parent(self.document.flow(),self.scope))
    def refresh(self,force=False):
        if not force and self.revision==self.document.revision:return
        self.building=True
        selected={n.value['id'] for n in self.scene.selectedItems() if isinstance(n,Node)}
        self.revision=self.document.revision;graph=self.document.flow()
        if self.scope and not flow.node(graph,self.scope):self.scope=''
        self.breadcrumb.setText('整个游戏'+(' / '+flow.path(graph,self.scope) if self.scope else ''))
        self.tree.blockSignals(True);self.tree.clear();root=QTreeWidgetItem(self.tree,['整个游戏']);root.setData(0,Qt.UserRole,'');root.setExpanded(True);tree_items={'':root}
        def add_groups(where):
            for g in graph['groups']:
                if g['parent']!=where:continue
                item=QTreeWidgetItem(tree_items[where],[g['name']]);item.setData(0,Qt.UserRole,g['id']);item.setExpanded(True);tree_items[g['id']]=item;add_groups(g['id'])
        add_groups('');self.tree.setCurrentItem(tree_items.get(self.scope,root));self.tree.blockSignals(False)
        if self.view.wire:self.scene.removeItem(self.view.wire);self.view.wire=None;self.view.start=None
        self.scene.clear();self.items={};self.lines=[]
        values={n['id']:dict(n,kind=n.get('kind','group')) for n in flow.children(graph,self.scope)}
        if not self.scope:
            values.update({p['id']:p for p in flow.pages(self.document.doc)})
            values.update(entry=dict(id='entry',kind='entry',name='开始剧情'),end=dict(id='end',kind='end',name='返回主菜单'))
        def project(ident):
            if ident in values:return ident
            for ancestor in flow.ancestors(graph,ident):
                if ancestor in values:return ancestor
            return None
        all_edges=flow.edges(self.document.doc,graph);projected=[];incoming={k:{} for k in values};outgoing={k:{} for k in values}
        for edge in all_edges:
            source=project(edge['source']);dest=project(edge['target'])
            if source==dest:continue
            if source is None and dest is None:continue
            if source is None:
                source='in:'+edge['source']+':'+edge['port'];original=flow.node(graph,edge['source']) or next((p for p in flow.pages(self.document.doc) if p['id']==edge['source']),{})
                values[source]=dict(id=source,kind='external',name='来自 '+original.get('name','游戏入口'),destination=edge['source']);incoming.setdefault(source,{});outgoing.setdefault(source,{})
            if dest is None:
                dest='out:'+edge['target'];original=flow.node(graph,edge['target']) or next((p for p in flow.pages(self.document.doc) if p['id']==edge['target']),{})
                names={'end':'返回主菜单','action:back':'返回调用界面','action:continue':'恢复当前进度','action:quit':'退出游戏'}
                values[dest]=dict(id=dest,kind='external',name=(flow.path(graph,edge['target']) if original.get('kind') in ('story','merge','choice') else original.get('name')) or names.get(edge['target'],edge['target'].replace('page:','界面 · ')),destination=edge['target'])
                incoming.setdefault(dest,{});outgoing.setdefault(dest,{})
            spec=flow.node(graph,edge['source']);label=dict(flow.ports(spec)).get(edge['port'],'继续') if spec else ('开始' if edge['source']=='entry' else edge['port'])
            if edge['source'].startswith('page:'):
                page=next(p for p in flow.pages(self.document.doc) if p['id']==edge['source']);label=next((b.get('name') or b.get('text') or b['id'] for b in page['buttons'] if b['id']==edge['port']),edge['port'])
            outgoing[source][(edge['source'],edge['port'])]=label;incoming[dest][edge['target']]='进入'
            projected.append((source,dest,edge))
        for key,value in list(values.items()):
            kind=value['kind']
            if kind=='group':
                leaves=flow.descendants(graph,key);inside={n['id'] for n in leaves}
                if leaves and not incoming[key]:incoming[key][leaves[0]['id']]='进入'
                incoming[key]={ident:self.short_name(ident) for ident in incoming[key]}
                for leaf in leaves:
                    for port,label in flow.ports(leaf):
                        if flow.target(graph,leaf['id'],port) not in inside:outgoing[key][(leaf['id'],port)]=label if leaf['kind']=='choice' else self.short_name(leaf['id'])+' · '+label
                detail='%d 个子分组 · %d 步'%(sum(g['parent']==key for g in graph['groups']),sum(len(n.get('steps',[])) for n in leaves))
            elif kind=='story':
                incoming[key][key]='进入';outgoing[key].update({(key,p):label for p,label in flow.ports(value)})
                indices=[i for i,n in enumerate(self.document.doc['nodes']) if n['id'] in value['steps']]
                detail='%03d–%03d · %d 步'%(min(indices)+1,max(indices)+1,len(indices))
            elif kind=='choice':incoming[key][key]='进入';outgoing[key].update({(key,p):label for p,label in flow.ports(value)});detail='玩家选择一条路线'
            elif kind=='merge':incoming[key][key]='进入';outgoing[key][(key,'next')]='继续';detail='任一路线抵达后继续'
            elif kind=='page':incoming[key][key]='打开';outgoing[key].update({(key,b['id']):b.get('name') or b.get('text') or b['id'] for b in value['buttons']});detail='UI 模板 · 双击设计'
            elif kind=='entry':outgoing[key][(key,'next')]='开始';detail='游戏剧情入口'
            elif kind=='end':incoming[key][key]='结束';detail='返回主菜单'
            else:detail='连接保留原始目标'
            item=Node(self,value,list(incoming[key].items()),list(outgoing[key].items()),detail);self.scene.addItem(item);self.items[key]=item
        defaults=self.layout_positions([(a,b) for a,b,_ in projected])
        for i,(key,item) in enumerate(self.items.items()):
            pos=graph.get('positions',{}).get(self.position_key(key))
            item.setPos(QPointF(*(pos or defaults[key])))
            item.setSelected(key in selected)
        for source,dest,spec in projected:
            a=next(p for p in self.items[source].outputs if p.ident==(spec['source'],spec['port']));b=next(p for p in self.items[dest].inputs if p.ident==spec['target'])
            edge=Edge(a,b,spec);self.scene.addItem(edge);self.lines.append(edge)
        self.scene.setSceneRect(self.scene.itemsBoundingRect().adjusted(-350,-300,350,300));self.building=False
        self.selection_changed();self.mini.update();self.place_minimap()
    def place_minimap(self):self.mini.move(max(8,self.view.viewport().width()-180),max(8,self.view.viewport().height()-118))
    def short_name(self,ident):
        value=flow.node(self.document.flow(),ident)
        if not value:return '进入'
        if value.get('steps'):
            indexes=[i+1 for i,n in enumerate(self.document.doc['nodes']) if n['id'] in value['steps']]
            return '%03d–%03d'%(min(indexes),max(indexes)) if value['name']=='连续剧情' else value['name']
        return value['name']
    def position_key(self,key):return self.scope+'|'+key if key.startswith(('in:','out:')) else key
    def update_edges(self):
        for edge in self.lines:edge.update_path()
        self.mini.update()
    def commit(self,operation,*args):
        try:
            if operation=='positions':args=({self.position_key(k):v for k,v in args[0].items()},)
            result=self.document.edit_flow(operation,*args);self.refresh();self.changed.emit();return result
        except ValueError as error:self.statusBar().showMessage(str(error),8000);return None
    def connect_port(self,source,port,destination):self.commit('connect',source,port,destination)
    def selected_nodes(self):return [n.value['id'] for n in self.scene.selectedItems() if isinstance(n,Node) and flow.node(self.document.flow(),n.value['id'])]
    def fit(self,checked=False,selection=False):
        items=self.scene.selectedItems() if selection else []
        rect=QRectF()
        for item in items:rect=rect.united(item.sceneBoundingRect())
        if rect.isEmpty():rect=self.scene.itemsBoundingRect()
        if not rect.isEmpty():self.view.fitInView(rect.adjusted(-65,-65,65,65),Qt.KeepAspectRatio)
        if self.view.transform().m11()>1.15:self.view.resetTransform();self.view.scale(1.15,1.15)
        self.mini.update()
    def initial_view(self):
        if self.scope:self.fit()
        else:
            self.view.resetTransform();self.view.scale(.85,.85)
            first=self.items.get('page:main_menu') or next(iter(self.items.values()),None)
            if first:self.view.centerOn(first.scenePos()+QPointF(360,200))
        self.place_minimap();self.mini.update()
    def layout_positions(self,connections):
        links={k:[] for k in self.items};indegree={k:0 for k in links}
        for a,b in connections:links[a].append(b);indegree[b]+=1
        seeds=['page:main_menu'] if 'page:main_menu' in links else []
        seeds += [k for k in links if indegree[k]==0 and k not in seeds]
        if not seeds and links:seeds=[next(iter(links))]
        queue=list(seeds);levels={k:0 for k in seeds}
        while queue:
            key=queue.pop(0)
            for dest in links[key]:
                if dest not in levels:levels[dest]=levels[key]+1;queue.append(dest)
        columns={};positions={}
        rank={key:i for i,key in enumerate(levels)}
        for key in sorted(self.items,key=lambda k:(levels.get(k,0),rank.get(k,10000))):
            level=levels.get(key,0);y=columns.get(level,0);positions[key]=[level*340,y];columns[level]=y+self.items[key].height+70
        return positions
    def arrange(self):
        pairs=[(e.source.parentItem().value['id'],e.target.parentItem().value['id']) for e in self.lines]
        self.commit('positions',self.layout_positions(pairs));self.fit()
    def reveal(self,ident):
        graph=self.document.flow();value=flow.node(graph,ident)
        self.navigate(value.get('parent','') if value else '')
        if ident in self.items:self.scene.clearSelection();self.items[ident].setSelected(True);self.view.centerOn(self.items[ident]);self.mini.update()
    def open_node(self,ident):
        graph=self.document.flow();value=flow.node(graph,ident)
        if value and 'kind' not in value:self.navigate(ident)
        elif value and value['kind']=='story':self.locateRequested.emit(next(i for i,n in enumerate(self.document.doc['nodes']) if n['id']==value['steps'][0]))
        elif ident in self.items and self.items[ident].value['kind']=='external':
            target=self.items[ident].value.get('destination','')
            if flow.node(graph,target) or target.startswith('page:'):self.reveal(target)
        elif ident.startswith('page:'):
            page=next(p for p in flow.pages(self.document.doc) if p['id']==ident);self.templateRequested.emit(page.get('template') or ident[5:])
    def search_nodes(self,text):
        self.results.clear();self.results.setVisible(bool(text));self.tree.setVisible(not bool(text))
        if not text:return
        for value in self.document.flow()['groups']+self.document.flow()['nodes']+flow.pages(self.document.doc):
            body=' '.join(self.document.text(i) for i,n in enumerate(self.document.doc['nodes']) if n['id'] in value.get('steps',[]))
            if text.casefold() not in (value['name']+' '+body).casefold():continue
            self.results.addItem(flow.path(self.document.flow(),value['id']) or value['name']);self.results.item(self.results.count()-1).setData(Qt.UserRole,value['id'])
    def pack(self):
        selected=self.selected_nodes()
        if not selected:self.statusBar().showMessage('请先多选需要打包的剧情或分组',5000);return
        name,ok=QInputDialog.getText(self,'打包为集合','分组名称')
        if ok and name.strip():
            ident=self.commit('group',name,self.scope,selected)
            if ident:self.reveal(ident)
    def add(self,kind,name=None):
        if kind=='group':return self.commit('group',name or '新分组',self.scope,[])
        return self.commit('add',kind,name or {'choice':'选择路线','merge':'汇合','end':'剧情结束'}[kind],self.scope)
    def create_menu(self,screen,pos,connection=None):
        menu=QMenu(self)
        for kind,title in [('group','新建分组'),('choice','选项分支'),('merge','汇合'),('end','结束')]:
            if connection and kind=='group':continue
            menu.addAction(title,lambda k=kind:self.create_at(k,pos,connection))
        if not connection:menu.addAction('新建剧情步骤',lambda:self.new_story())
        menu.exec(screen)
    def create_at(self,kind,pos,connection=None):
        ident=self.add(kind)
        if not ident:return
        self.commit('positions',{ident:[pos.x(),pos.y()]})
        if connection:self.connect_port(*connection,ident)
        self.reveal(ident)
    def new_story(self):
        graph=self.document.flow();steps=[s for n in flow.descendants(graph,self.scope) for s in n.get('steps',[])]
        index=next((i for i,n in reversed(list(enumerate(self.document.doc['nodes']))) if n['id'] in steps),len(self.document.doc['nodes'])-1)
        index=self.document.insert_step(index);step=self.document.doc['nodes'][index]['id'];self.document.edit_flow('steps',[step],self.scope)
        self.refresh();self.changed.emit();self.locateRequested.emit(index)
    def context_menu(self,screen,pos):
        hit=self.scene.itemAt(pos,self.view.transform())
        if isinstance(hit,Port):hit=hit.parentItem()
        if isinstance(hit,(Node,Edge)) and not hit.isSelected():self.scene.clearSelection();hit.setSelected(True)
        if hit is None or not self.scene.selectedItems():self.create_menu(screen,pos);return
        menu=QMenu(self);menu.addAction('打包为集合',self.pack);menu.addAction('移入分组…',self.move_selected);menu.addAction('定位 / 打开',lambda:[self.open_node(k) for k in self.selected_nodes()]);menu.addAction('断开 / 移除',self.remove_selected);menu.exec(screen)
    def move_selected(self):
        selected=self.selected_nodes();graph=self.document.flow();choices=[('', '整个故事')]+[(g['id'],flow.path(graph,g['id'])) for g in graph['groups'] if g['id'] not in selected and not set(selected).intersection(flow.ancestors(graph,g['id']))]
        label,ok=QInputDialog.getItem(self,'移入分组','目标',[v for _,v in choices],0,False)
        if ok:self.commit('move',selected,choices[[v for _,v in choices].index(label)][0])
    def remove_selected(self):
        selection=list(self.scene.selectedItems())
        for item in selection:
            if isinstance(item,Edge):self.commit('connect',item.spec['source'],item.spec['port'],None);return
        for ident in self.selected_nodes():
            value=flow.node(self.document.flow(),ident)
            if 'kind' not in value:self.commit('dissolve',ident)
            elif value['kind']=='story':self.statusBar().showMessage('剧情保留在故事结构中。请选择连线并删除，即可从流程断开。',8000)
            else:self.commit('remove',ident)
    def undo(self):self.document.undo();self.refresh();self.changed.emit()
    def redo(self):self.document.redo();self.refresh();self.changed.emit()
    def check(self):
        problems=flow.diagnostics(self.document.doc);QMessageBox.information(self,'流程检查','\n'.join(problems) if problems else '流程连接完整；分组与故事步骤一致。')
    def selection_changed(self):
        if self.building:return
        while self.form.rowCount():self.form.removeRow(0)
        selection=self.scene.selectedItems();nodes=[n for n in selection if isinstance(n,Node)]
        if not nodes:
            label=QLabel('选择节点查看内容与连接。\n\n分组与故事结构共用；\n画布位置不改变播放顺序。');label.setWordWrap(True);self.form.addRow(label);return
        if len(nodes)>1:self.form.addRow(QLabel('已选择 %d 个节点'%len(nodes)));self.form.addRow(button('打包为集合',self.pack));return
        item=nodes[0];value=item.value;ident=value['id'];graph=self.document.flow();actual=flow.node(graph,ident)
        name=QLineEdit(value['name']);name.setReadOnly(actual is None)
        if actual:name.editingFinished.connect(lambda:self.commit('rename',ident,name.text()) if name.text()!=actual['name'] else None)
        self.form.addRow('名称',name);detail=QLabel(item.detail);detail.setWordWrap(True);self.form.addRow(detail)
        if value['kind']=='group':
            self.form.addRow(button('进入集合',lambda:self.navigate(ident)));self.form.addRow(button('解散集合，保留内容',lambda:self.commit('dissolve',ident)))
        elif value['kind']=='story':
            self.form.addRow(button('在故事结构中定位',lambda:self.open_node(ident)));self.form.addRow(button('从这里试玩',lambda:self.playRequested.emit(ident)))
            steps=value['steps'];split=QComboBox()
            for i,n in enumerate(self.document.doc['nodes']):
                if n['id'] in steps[1:]:split.addItem('%03d · %s'%(i+1,self.document.text(i)[:22]),n['id'])
            if split.count():self.form.addRow('从此步拆开',split);self.form.addRow(button('拆成两个剧情节点',lambda:self.commit('split',split.currentData())))
        elif value['kind']=='page':self.form.addRow(button('在 UI 模板中设计',lambda:self.open_node(ident)))
        if actual:self.form.addRow(button('移入分组…',self.move_selected))
        if value['kind']=='choice':
            for i,option in enumerate(value['options']):
                field=QLineEdit(option['text']);field.editingFinished.connect(lambda i=i,field=field:self.edit_option(ident,i,field.text()));self.form.addRow('选项 %d'%(i+1),field)
            if len(value['options'])<6:self.form.addRow(button('＋ 选项',lambda:self.add_option(ident)))
            if len(value['options'])>2:self.form.addRow(button('删除最后一个选项',lambda:self.commit('options',ident,value['options'][:-1])))
        for port in item.outputs:
            source,key=port.ident;dest=flow.target(graph,source,key)
            if dest is None:dest=next((e['target'] for e in flow.edges(self.document.doc) if (e['source'],e['port'])==(source,key)),None)
            box=QComboBox();box.addItem('未连接',None)
            targets=[('end','返回主菜单')]+[(n['id'],(flow.path(graph,n['parent'])+' / ' if n['parent'] else '')+self.short_name(n['id'])) for n in graph['nodes']]+[(p['id'],p['name']) for p in flow.pages(self.document.doc)]+[('entry','开始剧情'),('action:back','返回调用页'),('action:continue','恢复当前进度'),('action:quit','退出游戏')]
            for key_id,label in targets:box.addItem(label,key_id)
            box.setCurrentIndex(max(0,box.findData(dest)));box.activated.connect(lambda _,box=box,source=source,key=key:self.connect_port(source,key,box.currentData()))
            self.form.addRow(port.label,box)
        self.mini.update()
    def edit_option(self,ident,index,text):
        options=copy.deepcopy(flow.node(self.document.flow(),ident)['options'])
        if options[index]['text']==text:return
        options[index]['text']=text;self.commit('options',ident,options)
    def add_option(self,ident):
        options=copy.deepcopy(flow.node(self.document.flow(),ident)['options']);options.append(dict(id=flow.uid(),text='新选项'));self.commit('options',ident,options)
