import copy
import hashlib
import json
import tempfile
from pathlib import Path
from PySide6.QtCore import Qt,QSettings,QStandardPaths,QTimer,QByteArray,QUrl
from PySide6.QtGui import QAction,QKeySequence,QDesktopServices,QTextCursor,QGuiApplication
from PySide6.QtWidgets import (QMainWindow,QWidget,QDockWidget,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,
    QTreeWidget,QTreeWidgetItem,QFileDialog,QMessageBox,QInputDialog,QDialog,QDialogButtonBox,QFormLayout,
    QTabWidget,QPlainTextEdit,QApplication,QHeaderView,QMenu)
import hs_core as core
from . import ROOT
from .document import Document,IMAGE_SUFFIXES,AUDIO_SUFFIXES,FONT_SUFFIXES
from .story import button
from .story_groups import StoryTree,GROUP_ROLE
import hs_flow as flow
from .preview import PreviewCanvas
from .library import AssetLibrary
from .inspector import Inspector
from .home import NewProjectDialog
from .projects import managed,remember_project,import_source


class MainWindow(QMainWindow):
    def __init__(self,document=None,state_dir=None):
        super().__init__(); self.document = document or Document.new(); self.index = 0; self._refreshing = False; self.playback = None; self.play_origin = None;self.game_session=None
        self._pending_advance=False
        self.state_dir = Path(state_dir or QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)); self.state_dir.mkdir(parents=True,exist_ok=True)
        self.settings = QSettings(str(self.state_dir/'workspace.ini'),QSettings.IniFormat)
        self.setWindowTitle('parchment'); self.resize(1400,920); self.setMinimumSize(860,580)
        self.setDockOptions(QMainWindow.AllowNestedDocks|QMainWindow.AllowTabbedDocks|QMainWindow.AnimatedDocks)
        center = QWidget(); center.setMaximumSize(0,0); self.setCentralWidget(center)
        self.template_editor=None;self.flow_editor=None; self.docks = {}; self.asset_destination = ('image','scene.image')
        self.outline = StoryTree(); self.outline.setHeaderLabels(['步骤','说话人','正文摘要']); self.outline.setMinimumWidth(320)
        # Qt 6.11 Cocoa can invalidate other selected cells while exposing a tree row.
        self.outline.setSelectionBehavior(QTreeWidget.SelectItems)
        self.outline.header().setSectionResizeMode(0,QHeaderView.ResizeToContents); self.outline.header().setSectionResizeMode(1,QHeaderView.ResizeToContents)
        self.outline.header().setSectionResizeMode(2,QHeaderView.Stretch); self.outline_items={}
        self.dock('outline','故事结构',self.outline)
        preview_panel = QWidget(); preview_layout = QVBoxLayout(preview_panel); preview_layout.setContentsMargins(10,10,10,10)
        self.preview = PreviewCanvas(show_reading_toolbar=True); preview_layout.addWidget(self.preview)
        preview_layout.addWidget(self.preview.transport())
        self.inherited = QLabel(); self.inherited.setWordWrap(True); self.inherited.setProperty('muted',True); preview_layout.addWidget(self.inherited)
        preview_layout.addWidget(button('从当前步骤播放',self.play)); preview_layout.addStretch(); self.dock('preview','画面预览',preview_panel)
        self.inspector = Inspector(); self.dock('inspector','本步演出',self.inspector)
        self.inspector.set_font_size(int(self.settings.value('editor_font_size',16)))
        self.library = AssetLibrary(); library_dock=self.dock('library','素材库',self.library)
        library_dock.setAllowedAreas(Qt.NoDockWidgetArea); library_dock.setFeatures(QDockWidget.DockWidgetClosable|QDockWidget.DockWidgetMovable)
        library_dock.setFloating(True); library_dock.resize(1100,700); library_dock.hide()
        self.script_tabs = QTabWidget(); self.source_text = QPlainTextEdit(); self.source_text.setReadOnly(True)
        source_panel = QWidget(); source_layout = QVBoxLayout(source_panel); source_tools = QHBoxLayout()
        source_tools.addWidget(button('打开原稿…',self.open_source)); source_tools.addWidget(button('将所选文字加入步骤…',self.import_selected_source)); source_tools.addStretch()
        source_layout.addLayout(source_tools); source_layout.addWidget(self.source_text); self.script_tabs.addTab(source_panel,'原稿参考')
        self.generated_text = QPlainTextEdit(); self.generated_text.setReadOnly(True); self.script_tabs.addTab(self.generated_text,'演出脚本 TXT')
        self.generated_code = QPlainTextEdit(); self.generated_code.setReadOnly(True); self.script_tabs.addTab(self.generated_code,'生成的 .rpy')
        self.dock('scripts','脚本',self.script_tabs)
        self.issues = QTreeWidget(); self.issues.setHeaderHidden(True); self.dock('issues','工程检查',self.issues)
        self.create_menus(); self.create_toolbar(); self.restore_default_layout(); self.restore_layout()
        self.inspector.templateRequested.connect(self.template_dialog); self.inspector.targetTextEdited.connect(self.edit_target_text)
        self.inspector.textEdited.connect(self.edit_text); self.inspector.speakerEdited.connect(self.edit_speaker)
        self.outline.currentItemChanged.connect(self.outline_selected)
        self.outline.setContextMenuPolicy(Qt.CustomContextMenu);self.outline.customContextMenuRequested.connect(self.outline_menu)
        self.outline.itemChanged.connect(self.outline_group_renamed);self.outline.moveRequested.connect(self.move_story_groups)
        self.inspector.changed.connect(self.document_changed); self.inspector.browseRequested.connect(self.browse_asset); self.inspector.locateRequested.connect(self.select_and_locate)
        self.library.useRequested.connect(self.use_asset); self.library.importRequested.connect(self.import_assets)
        self.library.relinkRequested.connect(self.relink_asset); self.library.locateRequested.connect(self.select_and_locate)
        self.library.openFolderRequested.connect(self.open_assets_folder); self.library.newFolderRequested.connect(self.new_asset_folder)
        self.preview.assetDropped.connect(self.drop_asset)
        self.preview.objectSelected.connect(self.select_object); self.preview.objectMoved.connect(self.move_object)
        self.preview.objectEdited.connect(self.edit_object)
        self.preview.objectRemoveRequested.connect(self.remove_object)
        self.preview.scriptFeedback.connect(self.script_feedback)
        self.preview.runtimeError.connect(lambda text:self.record_preview_error('画面预览',text))
        self.inspector.targetSelected.connect(self.preview.select_target)
        self.inspector.addActorRequested.connect(self.add_actor); self.inspector.previewRequested.connect(self.play)
        self.inspector.animationPreviewRequested.connect(self.preview.start_animation_preview)
        self.script_tabs.currentChanged.connect(self.refresh_scripts)
        self.docks['scripts'].visibilityChanged.connect(lambda visible: self.refresh_scripts() if visible else None)
        self.issues.itemActivated.connect(lambda item: self.select_and_locate(item.data(0,Qt.UserRole)) if item.data(0,Qt.UserRole) is not None else None)
        self.autosave = QTimer(self); self.autosave.setSingleShot(True); self.autosave.setInterval(1200); self.autosave.timeout.connect(self.save_recovery)
        self.preview_timer = QTimer(self); self.preview_timer.setSingleShot(True); self.preview_timer.setInterval(90); self.preview_timer.timeout.connect(self.refresh_preview)
        self.library.set_document(self.document); self.refresh()

    def dock(self,key,title,widget):
        dock = QDockWidget(title,self); dock.setObjectName('parchment-'+key); dock.setWidget(widget)
        dock.setFeatures(QDockWidget.DockWidgetMovable|QDockWidget.DockWidgetFloatable|QDockWidget.DockWidgetClosable)
        self.docks[key]=dock; self.addDockWidget(Qt.LeftDockWidgetArea,dock)
        return dock

    def action(self,menu,title,callback,shortcut=None):
        action = QAction(title,self); action.triggered.connect(callback)
        if shortcut: action.setShortcut(QKeySequence(shortcut)); action.setShortcutContext(Qt.ApplicationShortcut)
        menu.addAction(action); return action

    def create_menus(self):
        file = self.menuBar().addMenu('文件')
        self.action(file,'新建项目…',self.new_project,'Ctrl+N'); self.action(file,'打开项目…',self.open_project,'Ctrl+O')
        self.action(file,'打开四面舞台示例',self.open_demo); file.addSeparator()
        self.action(file,'保存',self.save_project,'Ctrl+S'); self.action(file,'另存为…',lambda:self.save_project(True),'Ctrl+Shift+S')
        self.action(file,'导入原稿…',self.open_source); self.action(file,'导入素材…',self.import_assets)
        file.addSeparator(); self.action(file,'导出 Ren’Py 脚本…',lambda:self.export('rpy')); self.action(file,'导出演出脚本 TXT…',lambda:self.export('txt'))
        self.action(file,'打开工程所在文件夹',self.open_folder)
        edit = self.menuBar().addMenu('编辑')
        self.undo_action = self.action(edit,'撤销',self.undo,'Ctrl+Z'); self.redo_action = self.action(edit,'重做',self.redo,'Ctrl+Shift+Z')
        edit.addSeparator(); self.action(edit,'查找步骤',lambda:self.search.setFocus(),'Ctrl+F'); self.action(edit,'替换正文…',self.replace_dialog,'Ctrl+Alt+F')
        self.action(edit,'编辑字号…',self.editor_font)
        story = self.menuBar().addMenu('故事')
        self.action(story,'插入下一步',self.insert_at_cursor,'Ctrl+Return'); self.action(story,'插入新场景',lambda:self.add_step(fresh=True))
        self.action(story,'复制当前步骤',self.duplicate_step,'Ctrl+D'); self.action(story,'合并到上一步',self.merge_step)
        self.action(story,'上移步骤',lambda:self.move_step(-1),'Ctrl+Alt+Up'); self.action(story,'下移步骤',lambda:self.move_step(1),'Ctrl+Alt+Down')
        self.action(story,'删除当前步骤…',self.delete_step); story.addSeparator()
        self.action(story,'游戏流程…',self.flow_dialog);self.action(story,'新建故事分组…',self.new_story_group)
        self.action(story,'UI 模板…',self.template_dialog); self.action(story,'作品名称…',self.rename_project)
        play = self.menuBar().addMenu('播放')
        self.action(play,'从当前步骤播放',self.play,'Ctrl+P'); self.action(play,'从头播放',lambda:self.play(0))
        self.action(play,'从游戏入口试玩',self.play_game)
        self.action(play,'停止播放',self.stop,'Escape'); self.action(play,'检查工程',self.validate_project)
        windows = self.menuBar().addMenu('窗口'); self.window_menu=windows
        for dock in self.docks.values(): windows.addAction(dock.toggleViewAction())
        self.action(windows,'游戏流程',self.flow_dialog)
        windows.addSeparator(); self.action(windows,'专注写作',self.focus_writing,'Ctrl+Shift+F')
        self.action(windows,'保存当前布局',self.persist_layout); self.action(windows,'恢复默认布局',self.restore_default_layout)
        help_menu = self.menuBar().addMenu('帮助'); self.action(help_menu,'操作方式',self.show_help)

    def create_toolbar(self):
        toolbar = self.addToolBar('创作'); toolbar.setMovable(False); toolbar.setObjectName('creation-toolbar')
        self.breadcrumb = QLabel(); toolbar.addWidget(self.breadcrumb)
        spacer = QWidget(); from PySide6.QtWidgets import QSizePolicy
        spacer.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred); toolbar.addWidget(spacer)
        self.search = QLineEdit(); self.search.setPlaceholderText('查找正文 / 角色'); self.search.setMaximumWidth(210); self.search.textChanged.connect(self.refresh_outline); toolbar.addWidget(self.search)
        toolbar.addWidget(button('＋ 下一步',self.add_step)); toolbar.addWidget(button('游戏流程',self.flow_dialog)); toolbar.addWidget(button('UI 模板',self.template_dialog)); toolbar.addWidget(button('素材库',lambda:self.show_panel('library'))); toolbar.addWidget(button('试玩游戏',self.play_game))

    def restore_default_layout(self):
        for key,dock in self.docks.items():
            if key!='library': dock.setFloating(False); self.removeDockWidget(dock)
        self.addDockWidget(Qt.LeftDockWidgetArea,self.docks['outline'])
        self.splitDockWidget(self.docks['outline'],self.docks['preview'],Qt.Horizontal)
        self.splitDockWidget(self.docks['preview'],self.docks['inspector'],Qt.Vertical)
        self.addDockWidget(Qt.BottomDockWidgetArea,self.docks['scripts'])
        self.tabifyDockWidget(self.docks['scripts'],self.docks['issues'])
        for key,dock in self.docks.items(): dock.setVisible(key in ('outline','preview','inspector'))
        self.resizeDocks([self.docks[x] for x in ('outline','preview')],[440,900],Qt.Horizontal)
        self.resizeDocks([self.docks[x] for x in ('preview','inspector')],[460,380],Qt.Vertical)

    def persist_layout(self):
        if self.flow_editor:self.settings.setValue('flow_geometry',self.flow_editor.saveGeometry())
        self.settings.setValue('library_geometry',self.docks['library'].saveGeometry())
        self.settings.setValue('layout',self.saveState()); self.settings.setValue('layout_version',2); self.settings.setValue('geometry',self.saveGeometry()); self.settings.sync()
        self.statusBar().showMessage('已记住窗口布局',2500)

    def restore_layout(self):
        state = self.settings.value('layout'); geometry = self.settings.value('geometry')
        if geometry: self.restoreGeometry(geometry)
        if state and int(self.settings.value('layout_version',0))==2: self.restoreState(state)
        self.docks['library'].setFloating(True)
        if self.settings.value('library_geometry'): self.docks['library'].restoreGeometry(self.settings.value('library_geometry'))
        screens = [screen.availableGeometry() for screen in QGuiApplication.screens()]
        for widget in [self]+[d for d in self.docks.values() if d.isFloating()]:
            if screens and not any(rect.intersects(widget.frameGeometry()) for rect in screens): widget.move(screens[0].topLeft()+self.rect().topLeft())

    def show_panel(self,key):
        if key=='library': self.docks[key].setFloating(True)
        dock=self.docks[key]; was_visible=dock.isVisible(); dock.show(); dock.raise_()
        if key=='inspector' and not was_visible and not dock.isFloating():
            QTimer.singleShot(0,lambda:self.resizeDocks([self.docks['preview'],dock],[300,max(300,self.height()-400)],Qt.Vertical))
    def focus_writing(self):
        focused = not self.docks['preview'].isVisible() and self.docks['inspector'].isVisible()
        if focused: self.restore_layout()
        else:
            self.persist_layout()
            for key,dock in self.docks.items(): dock.setVisible(key in ('outline','inspector'))
            self.inspect(self.index,'text')
    def refresh_outline(self,*_):
        key=(id(self.document),self.document.revision,self.search.text().casefold())
        if key==getattr(self,'_outline_key',None):
            self.outline.blockSignals(True); self.outline.setCurrentItem(self.outline_items.get(self.index)); self.outline.blockSignals(False)
            return
        old_groups=getattr(self,'outline_groups',{})
        collapsed={key for key,item in old_groups.items() if not item.isExpanded()}
        current=self.outline.currentItem();selected_group=current.data(0,GROUP_ROLE) if current else None
        scroll=self.outline.verticalScrollBar().value();graph=self.document.flow();query=self.search.text().casefold()
        self.outline.blockSignals(True);self.outline.clear();self.outline_items={};self.outline_groups={}
        def add_groups(parent):
            for group in graph['groups']:
                if group['parent']!=parent:continue
                container=self.outline_groups.get(parent,self.outline)
                item=QTreeWidgetItem(container,[group['name']]);item.setFirstColumnSpanned(True);item.setData(0,GROUP_ROLE,group['id'])
                item.setFlags(item.flags()|Qt.ItemIsEditable|Qt.ItemIsDragEnabled|Qt.ItemIsDropEnabled)
                item.setExpanded(bool(query) or group['id'] not in collapsed);self.outline_groups[group['id']]=item;add_groups(group['id'])
        add_groups('')
        for i,n in enumerate(self.document.doc['nodes']):
            text=self.document.text(i);speaker=self.document.speaker(i);block=flow.node(graph,flow.owner(graph,n['id']))
            group=block['parent'] if block else '';group_path=flow.path(graph,group) if group else ''
            if query and query not in (text+' '+speaker+' '+group_path).casefold():continue
            container=self.outline_groups.get(group,self.outline)
            item=QTreeWidgetItem(container,['%03d'%(i+1),speaker or '旁白',(text.replace('\n',' ') or '无正文')[:80]])
            item.setData(0,Qt.UserRole,i);item.setToolTip(0,group_path+' / '+(block['name'] if block else ''))
            item.setToolTip(2,text);self.outline_items[i]=item
        if query:
            def visible(group):
                item=self.outline_groups[group];found=any(item.child(i).data(0,Qt.UserRole) is not None for i in range(item.childCount()))
                for child in graph['groups']:
                    if child['parent']==group:found=visible(child['id']) or found
                item.setHidden(not found);return found
            for group in graph['groups']:
                if not group['parent']:visible(group['id'])
        self.outline.setCurrentItem(self.outline_groups.get(selected_group) if selected_group in self.outline_groups else self.outline_items.get(self.index))
        self.outline.verticalScrollBar().setValue(scroll);self.outline.blockSignals(False);self._outline_key=key
    def selected_story(self):
        groups=list({item.data(0,GROUP_ROLE) for item in self.outline.selectedItems() if item.data(0,GROUP_ROLE) is not None})
        indexes=sorted({item.data(0,Qt.UserRole) for item in self.outline.selectedItems() if item.data(0,Qt.UserRole) is not None})
        return groups,[self.document.doc['nodes'][i]['id'] for i in indexes]
    def new_story_group(self,checked=False,pack=False):
        groups,steps=self.selected_story();graph=self.document.flow()
        parent=groups[0] if len(groups)==1 and not pack else ''
        if not groups and steps:parent=flow.parent(graph,flow.owner(graph,steps[0]))
        name,ok=QInputDialog.getText(self,'新建故事分组','分组名称')
        if ok and name.strip():
            try:self.document.edit_flow('group_steps',name,parent,groups if pack else [],steps if pack else []);self.document_changed()
            except ValueError as error:self.error(str(error))
    def move_story_groups(self,groups,indexes,target):
        try:
            self.document.edit_flow('organize',groups,[self.document.doc['nodes'][i]['id'] for i in indexes],target);self.document_changed()
        except ValueError as error:self.error(str(error))
    def outline_group_renamed(self,item,column):
        ident=item.data(0,GROUP_ROLE)
        if ident is None or column!=0:return
        try:self.document.edit_flow('rename',ident,item.text(0));self.document_changed()
        except ValueError as error:self.error(str(error));self._outline_key=None;self.refresh_outline()
    def outline_menu(self,pos):
        item=self.outline.itemAt(pos);menu=QMenu(self)
        menu.addAction('新建分组…',self.new_story_group);menu.addAction('将所选内容打包…',lambda:self.new_story_group(pack=True))
        if item is not None:
            group=item.data(0,GROUP_ROLE);index=item.data(0,Qt.UserRole)
            if group is not None:
                menu.addAction('重命名',lambda:self.outline.editItem(item,0))
                menu.addAction('解散分组，保留内容',lambda:(self.document.edit_flow('dissolve',group),self.document_changed()))
                menu.addAction('在流程中定位',lambda:self.locate_flow(group))
            elif index is not None:
                menu.addAction('在流程中定位',lambda:self.locate_flow(flow.owner(self.document.flow(),self.document.doc['nodes'][index]['id'])))
                menu.addAction('从此步骤拆开剧情节点',lambda:(self.document.edit_flow('split',self.document.doc['nodes'][index]['id']),self.document_changed()))
        menu.exec(self.outline.viewport().mapToGlobal(pos))
    def update_outline_step(self,index):
        item=self.outline_items.get(index)
        if item is not None:
            text=self.document.text(index); item.setText(1,self.document.speaker(index) or '旁白')
            item.setText(2,(text.replace('\n',' ') or '无正文')[:80]); item.setToolTip(2,text)
    def outline_selected(self,item,*_):
        if item is None: return
        index = item.data(0,Qt.UserRole)
        if index is not None: self.select(index)
    def select(self,index):
        if self._refreshing or index==self.index: return
        self.document.break_merge(); self.index = max(0,min(index,len(self.document.doc['nodes'])-1)); self.refresh()
    def select_and_locate(self,index):
        self.select(index)
        item=self.outline_items.get(self.index)
        if item is not None: self.outline.scrollToItem(item)
    def inspect(self,index,section):
        self.select(index); self.inspector.set_document(self.document,self.index,section); self.show_panel('inspector')
    def select_object(self,target):
        if core.stage.is_text(target):
            self.inspector.edit_target=target; self.inspect(self.index,'line' if self.document.state(self.index)[target].get('decoration_enabled') else 'text')
        else: self.inspector.image_target=target; self.inspect(self.index,'frame')
        self.preview.select_target(target)
    def edit_object(self,target,patch):
        self.document.set_patch(self.index,target,patch); self.document_changed()
    def remove_object(self,target):
        if not self.document.can_remove_object(self.index,target): return
        self.document.remove_object(self.index,target); self.preview.select_target('')
        self.inspector.image_target='scene.image'; self.document_changed()
    def script_feedback(self,data):
        metadata={item['id']:item for item in data.get('bindings',[])}
        if metadata!=getattr(self.document,'script_metadata',{}):
            self.document.script_metadata=metadata
            if self.inspector.section=='parameters': self.inspector.refresh()
    def record_preview_error(self,source,text):
        from datetime import datetime
        path=self.state_dir/'preview-errors.log'
        previous=path.read_text(encoding='utf-8')[-40000:] if path.exists() else ''
        path.write_text(previous+'\n%s · %s · 第 %03d 步\n%s\n'%(datetime.now().isoformat(timespec='seconds'),source,self.index+1,text),encoding='utf-8')
    def move_object(self,target,x,y):
        self.document.set_patch(self.index,target,dict(x=x,y=y)); self.document_changed()
    def add_actor(self):
        name,ok=QInputDialog.getText(self,'添加角色','角色名称')
        if not ok or not name.strip(): return
        target=self.document.add_actor(self.index,name.strip()); self.inspector.image_target=target
        self.document_changed(); self.browse_asset('image',target)
    def refresh(self):
        self._refreshing = True
        try:
            self.index = min(self.index,len(self.document.doc['nodes'])-1)
            self.refresh_outline(); self.refresh_preview()
            if self.flow_editor is not None:
                if self.flow_editor.document is not self.document:
                    self.flow_editor.document=self.document;self.flow_editor.scope='';self.flow_editor.cameras={};self.flow_editor.revision=-1
                self.flow_editor.refresh()
            self.inspector.set_document(self.document,self.index); self.library.set_document(self.document); self.refresh_status()
            if self.template_editor is not None:
                editor=self.template_editor; editor.index=self.index
                if editor.document is not self.document:
                    editor.document=self.document; self.docks['templates'].hide()
                elif editor.revision!=self.document.revision: editor.refresh()
                elif self.docks['templates'].isVisible(): editor.timer.start()
        finally:
            self._refreshing = False
            if self._pending_advance:
                self._pending_advance=False; QTimer.singleShot(0,self.play_next)
    def refresh_preview(self):
        self.preview.set_document(self.document,self.index,animate=not (self.playback and self.playback.running))
        state = self.document.state(self.index); lines = []
        for target,label,field in [('scene.image','图片','asset'),('dialogue','装饰条','decoration_mode')]:
            origin = self.document.origin(self.index,target,field)
            value = state[target].get(field,'')
            if value: lines.append(label+' · '+(Path(value).name if field=='asset' else core.stage.decoration.MODES[value])+'  /  '+('本步设置' if origin==self.index else ('沿用第 %03d 步'%(origin+1) if origin is not None else '模板默认')))
        self.inherited.setText('\n'.join(lines))
        if self.playback and self.playback.running: self.playback.update(self.document,self.index)
    def refresh_status(self):
        self.setWindowTitle(('● ' if self.document.dirty else '')+self.document.doc['title']+' — parchment')
        self.breadcrumb.setText('  parchment   /   '+flow.path(self.document.flow(),flow.parent(self.document.flow(),flow.owner(self.document.flow(),self.document.doc['nodes'][self.index]['id']))))
        self.undo_action.setEnabled(self.document.history.can_undo); self.redo_action.setEnabled(self.document.history.can_redo)
        self.statusBar().showMessage(('%03d / %03d　'%(self.index+1,len(self.document.doc['nodes'])))+('已保存' if not self.document.dirty else '未保存 · 正在保留恢复草稿'))
    def edit_text(self,index,text):
        self.document.set_text(index,text,merge=True); self.update_outline_step(index); self.refresh_status(); self.autosave.start(); self.preview_timer.start()
    def edit_target_text(self,index,target,text):
        self.document.set_object_text(index,target,text); self.refresh_status(); self.autosave.start(); self.preview_timer.start()
    def edit_speaker(self,index,speaker):
        self.document.set_speaker(index,speaker,merge=True); self.update_outline_step(index); self.refresh_status(); self.autosave.start(); self.preview_timer.start()
    def document_changed(self):
        self.autosave.start(); QTimer.singleShot(0,self.refresh)
    def add_step(self,checked=False,fresh=False):
        self.index = self.document.insert_step(self.index,fresh); self.document_changed()
    def insert_at_cursor(self):
        body=self.inspector.body
        if body is not None and body.hasFocus() and self.inspector.edit_target==self.document.text_target(self.index):
            cursor=body.textCursor(); cursor.setPosition(0,QTextCursor.KeepAnchor)
            self.split_step(self.index,len(cursor.selectedText()))
        else: self.add_step()
    def split_step(self,index,position): self.index = self.document.split_step(index,position); self.document_changed()
    def duplicate_step(self): self.index = self.document.duplicate_step(self.index); self.document_changed()
    def merge_step(self):
        if self.index==0: return
        try: self.document.check_step_removal({self.index})
        except ValueError as error: self.error(str(error)); return
        n = self.document.doc['nodes'][self.index]
        if n['audio'] or n['animations'] or any(k!='dialogue' for k in n['changes']):
            QMessageBox.information(self,'保留演出','这一步包含独立演出。请先调整演出归属，再合并正文。'); return
        previous = copy.deepcopy(self.document.doc); text = self.document.text(self.index-1)+'\n'+self.document.text(self.index)
        self.document.set_text(self.index-1,text); self.document.delete_steps([self.index]); merged = copy.deepcopy(self.document.doc)
        self.document.undo(); self.document.undo(); self.document.doc=merged; self.document._changed(); self.index-=1; self.document_changed()
    def move_step(self,delta): self.index = self.document.move_step(self.index,self.index+delta); self.document_changed()
    def delete_step(self):
        try: self.document.check_step_removal({self.index})
        except ValueError as error: self.error(str(error)); return
        end = self.document.impact(self.index)
        answer = QMessageBox.question(self,'删除步骤','删除第 %03d 步？\n后续至第 %03d 步将重新计算继承，可用撤销恢复。'%(self.index+1,end+1))
        if answer==QMessageBox.Yes: self.document.delete_steps([self.index]); self.index=min(self.index,len(self.document.doc['nodes'])-1); self.document_changed()
    def undo(self): self.document.undo(); self.refresh(); self.autosave.start()
    def redo(self): self.document.redo(); self.refresh(); self.autosave.start()
    def recovery_path(self):
        key = hashlib.sha256(str(self.document.path or 'untitled').encode()).hexdigest()[:16]
        return self.state_dir / ('recovery-'+key+'.json')
    def save_recovery(self):
        if self.document.dirty:
            try: self.document.write_recovery(self.recovery_path()); self.statusBar().showMessage('恢复草稿已保留 · Cmd+S 保存工程',3000)
            except OSError as error: self.error(str(error))
    def save_project(self,save_as=False):
        if self.template_editor and not self.template_editor.scripts.save_source(): return False
        if save_as and managed(self.document.doc):
            dialog=NewProjectDialog(self,location=self.document.path.parent.parent,source=self.document)
            if dialog.exec()!=QDialog.Accepted: return False
            self.set_document(dialog.document); remember_project(self.settings,self.document); return True
        path = self.document.path
        if save_as or path is None:
            name,_ = QFileDialog.getSaveFileName(self,'保存项目',str(path or Path.home()/'Documents/未命名作品.json'),'Parchment 工程 (*.json)')
            if not name: return False
            path = Path(name)
        old_recovery = self.recovery_path()
        try:
            self.document.save(path,copy_assets=save_as or self.document.path is None)
            if old_recovery.exists(): old_recovery.unlink()
            remember_project(self.settings,self.document); self.refresh_status(); return True
        except (ValueError,OSError) as error: self.error(str(error)); return False
    def confirm_leave(self):
        if self.template_editor and not self.template_editor.scripts.confirm_leave(): return False
        if not self.document.dirty: return True
        answer = QMessageBox.question(self,'保存修改','离开前保存当前作品？',QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel)
        if answer==QMessageBox.Save: return self.save_project()
        if answer==QMessageBox.Discard:
            path = self.recovery_path()
            if path.exists(): path.unlink()
            return True
        return False
    def set_document(self,document):
        self.autosave.stop(); self.preview_timer.stop(); self.stop(); self.document = document; self.index = 0; self.search.clear(); self.library.set_document(document); self.refresh()
    def new_project(self):
        if not self.confirm_leave(): return
        dialog=NewProjectDialog(self,location=self.settings.value('project_parent'))
        if dialog.exec()==QDialog.Accepted:
            self.set_document(dialog.document); remember_project(self.settings,self.document)
            self.settings.setValue('project_parent',str(self.document.path.parent.parent))
    def open_project(self):
        name,_ = QFileDialog.getOpenFileName(self,'打开项目',str(self.document.path or ROOT),'Parchment 工程 (*.parchment *.json)')
        if name: self.open_path(name)
    def open_path(self,path):
        if not self.confirm_leave(): return
        try: document = Document.open(path)
        except (ValueError,OSError,json.JSONDecodeError) as error: self.error(str(error)); return
        self.set_document(document); remember_project(self.settings,self.document)
        self.offer_recovery()
    def offer_recovery(self):
        recovery = self.recovery_path()
        if recovery.exists():
            try:
                restored = Document.recover(recovery)
                if restored.doc!=self.document.doc and QMessageBox.question(self,'恢复草稿','发现尚未保存的恢复草稿。恢复到编辑器中？\n若原文件已被外部修改，恢复后需要另存为。')==QMessageBox.Yes:
                    self.set_document(restored)
            except (ValueError,OSError,KeyError): self.statusBar().showMessage('恢复草稿不可读取，原工程保持完整。',5000)
    def restore_session(self):
        path = self.settings.value('last_project')
        if path and Path(path).is_file(): self.open_path(path)
        else: self.offer_recovery()
    def open_demo(self):
        if not self.confirm_leave(): return
        path = ROOT/'examples/parchment/project.json'
        try: self.set_document(Document(core.load_project(path),asset_root=ROOT/'game'))
        except (OSError,ValueError) as error: self.error(str(error))
    def browse_asset(self,kind,target):
        self.asset_destination = (kind,target); self.library.kind.setCurrentIndex({'image':1,'audio':2,'font':3}[kind]); self.show_panel('library')
    def use_asset(self,path):
        kind,target = self.asset_destination; suffix = Path(path).suffix.lower()
        if kind=='image' and suffix in IMAGE_SUFFIXES:
            patch=dict(asset=path,visible=True)
            if target=='scene.image': patch.update(x=0,y=0,w=1,h=1,zoom=1,rotate=0,anchor_x=0,anchor_y=0,fit='cover',parent='scene')
            self.document.set_patch(self.index,target,patch)
        elif kind=='audio' and suffix in AUDIO_SUFFIXES: self.document.set_audio(self.index,target,'play',path)
        elif suffix in FONT_SUFFIXES:
            self.template_dialog(font=path); return
        else: self.error('这个素材类型与当前内容位置不匹配。'); return
        self.document_changed()
    def drop_asset(self,path):
        self.asset_destination = ('image','scene.image'); self.use_asset(path)
    def import_assets(self):
        if self.document.path is None and not self.save_project(): return
        folder=self.library.current_folder() or None
        try:
            files,_ = QFileDialog.getOpenFileNames(self,'导入素材',str(self.document.asset_directory(folder or 'assets')),'素材 (*.png *.jpg *.jpeg *.webp *.ogg *.opus *.mp3 *.wav *.ttf *.otf)')
            for path in files: self.document.import_asset(path,directory=folder)
            self.show_panel('library'); self.library.refresh()
            if self.template_editor is not None:
                self.template_editor.assets=self.document.assets(); self.template_editor.show_properties()
        except (ValueError,OSError) as error: self.error(str(error))
    def open_assets_folder(self):
        if self.document.path is None and not self.save_project(): return
        try:
            directory=self.document.asset_directory(); directory.mkdir(parents=True,exist_ok=True)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(directory)))
        except (ValueError,OSError) as error: self.error(str(error))
    def new_asset_folder(self):
        if self.document.path is None and not self.save_project(): return
        parent=self.library.current_folder()
        if not parent: return
        name,ok=QInputDialog.getText(self,'新建分类文件夹',parent+' / 文件夹名称')
        if ok:
            try:
                folder=self.document.create_asset_folder(parent,name); self.library.refresh(); self.library.select_folder(folder)
            except FileExistsError: self.error('这个位置已有同名文件夹或文件，请使用其他名称。')
            except (ValueError,OSError) as error: self.error(str(error))
    def relink_asset(self,old):
        if not old: return
        if self.document.path is None and not self.save_project(): return
        name,_ = QFileDialog.getOpenFileName(self,'重新关联 '+Path(old).name)
        if name:
            try: new = self.document.import_asset(name); self.document.relink_asset(old,new); self.document_changed()
            except (ValueError,OSError) as error: self.error(str(error))
    def open_source(self):
        name,_ = QFileDialog.getOpenFileName(self,'打开原稿','','文字 (*.txt *.md *.rpy)')
        if name:
            try:
                text=Path(name).read_text(encoding='utf-8-sig')
                if managed(self.document.doc): import_source(self.document,name)
                self.source_text.setPlainText(text); self.show_panel('scripts'); self.script_tabs.setCurrentIndex(0)
            except (OSError,UnicodeError) as error: self.error(str(error))
    def import_selected_source(self):
        text = self.source_text.textCursor().selectedText().replace('\u2029','\n')
        if not text.strip(): self.error('请先在原稿中选中要加入的文字。'); return
        paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
        if QMessageBox.question(self,'确认分步','将选中文字按空行分成 %d 步，插入当前步骤之后？\n\n%s'%(len(paragraphs),'\n\n'.join(paragraphs)[:600]))!=QMessageBox.Yes: return
        for paragraph in paragraphs:
            self.index = self.document.insert_step(self.index); self.document.set_text(self.index,paragraph)
        self.document_changed()
    def refresh_scripts(self,*_):
        if not self.docks['scripts'].isVisible(): return
        try:
            if self.script_tabs.currentIndex()==1: self.generated_text.setPlainText(self.document.script())
            if self.script_tabs.currentIndex()==2: self.generated_code.setPlainText(core.export_rpy(self.document.doc))
        except ValueError as error: self.error(str(error))
    def export(self,kind):
        try:
            problems = core.validate(self.document.doc,self.document.assets())
            if problems: self.validate_project(); return
            text = core.export_rpy(self.document.doc) if kind=='rpy' else self.document.script()
            folder=self.document.path.parent if self.document.path else Path.home()/'Documents'
            if managed(self.document.doc): folder=folder/'exports'
            name,_ = QFileDialog.getSaveFileName(self,'导出脚本',str(folder/('parchment_story.'+kind)),'脚本 (*.'+kind+')')
            if name:
                path = Path(name); temporary = path.with_name(path.name+'.tmp'); temporary.write_text(text,encoding='utf-8'); temporary.replace(path)
                self.statusBar().showMessage(('已导出剧情（游戏菜单、存档与设置使用 parchment 独立游戏） · ' if kind=='rpy' and self.document.doc.get('game_ui') else '已导出 ')+name,8000)
        except (ValueError,OSError) as error: self.error(str(error))
    def validate_project(self):
        import re
        problems = core.validate(self.document.doc,self.document.assets()); self.issues.clear()
        for problem in problems or ['检查通过：工程结构与素材引用完整。']:
            item = QTreeWidgetItem(self.issues,[problem]); match = re.match(r'节点 (\d+)',problem)
            if match: item.setData(0,Qt.UserRole,int(match.group(1))-1)
        self.show_panel('issues')
    def flow_dialog(self):
        from .flow_editor import FlowEditor
        if self.flow_editor is None:
            self.flow_editor=FlowEditor(self.document,self);self.flow_editor.changed.connect(self.document_changed)
            self.flow_editor.locateRequested.connect(self.select_and_locate);self.flow_editor.templateRequested.connect(self.flow_template)
            self.flow_editor.playRequested.connect(self.play_flow)
            if self.settings.value('flow_geometry'):self.flow_editor.restoreGeometry(self.settings.value('flow_geometry'))
        self.flow_editor.refresh();self.flow_editor.show();self.flow_editor.raise_();self.flow_editor.activateWindow()
    def locate_flow(self,ident):self.flow_dialog();self.flow_editor.reveal(ident)
    def flow_template(self,key):
        if key not in self.document.doc.get('ui_templates',{}):
            from .game_pages import default_pages
            defaults=default_pages()
            if key in defaults:
                self.document.doc.setdefault('ui_templates',{})[key]=defaults[key]
                self.document.doc.setdefault('game_ui',{}).setdefault('pages',{})[key]=key;self.document._changed()
        self.template_dialog()
        if key in self.document.doc.get('ui_templates',{}):self.template_editor.key=key;self.template_editor.refresh()
    def play_flow(self,ident):
        self.play_game(start=ident)
    def template_dialog(self,checked=False,font=None):
        from .templates import TemplateEditor
        self.document.ensure_templates(self.index)
        if self.template_editor is None:
            self.template_editor=TemplateEditor(self.document,self.index)
            self.template_editor.changed.connect(self.document_changed); self.template_editor.previewRequested.connect(self.play)
            self.template_editor.flowRequested.connect(self.locate_flow)
            self.template_editor.canvas.runtimeError.connect(lambda text:self.record_preview_error('模板预览',text))
            dock=QDockWidget('UI 模板',self); dock.setObjectName('parchment-templates'); dock.setWidget(self.template_editor)
            self.docks['templates']=dock; self.window_menu.addAction(dock.toggleViewAction())
            if not self.restoreDockWidget(dock):
                self.addDockWidget(Qt.LeftDockWidgetArea,dock); dock.setFloating(True); dock.resize(1280,800)
        else:
            self.template_editor.document=self.document; self.template_editor.index=self.index
            self.template_editor.assets=self.document.assets(); self.template_editor.refresh()
        self.show_panel('templates'); self.refresh_status(); self.autosave.start()
        if font:
            editor=self.template_editor
            c=next((c for c in editor.draft['components'] if c['kind']=='body'),None)
            if c: editor.select_component(c['id']); editor.property('font',font); editor.show_properties()
    def replace_dialog(self):
        dialog = QDialog(self); dialog.setWindowTitle('替换正文'); layout = QFormLayout(dialog); query = QLineEdit(); replacement = QLineEdit()
        layout.addRow('查找',query); layout.addRow('替换为',replacement); layout.addRow(QLabel('仅修改各步骤正文；整个替换操作可一次撤销。'))
        buttons = QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel); buttons.accepted.connect(dialog.accept); buttons.rejected.connect(dialog.reject); layout.addRow(buttons)
        if dialog.exec()==QDialog.Accepted:
            count = self.document.replace_text(query.text(),replacement.text()); self.document_changed(); self.statusBar().showMessage('已替换 %d 处'%count,4000)
    def editor_font(self):
        size,ok = QInputDialog.getInt(self,'编辑字号','只影响编辑器，不改变作品排版',self.inspector.font_size,12,32)
        if ok: self.inspector.set_font_size(size); self.settings.setValue('editor_font_size',size)
    def rename_project(self):
        name,ok = QInputDialog.getText(self,'作品名称','名称',text=self.document.doc['title'])
        if ok and name.strip(): self.document.doc['title']=name.strip(); self.document._changed(); self.document_changed()
    def open_folder(self):
        path = self.document.path.parent if self.document.path else self.state_dir; QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
    def play(self,start=None):
        from .playback import Playback
        index=start if isinstance(start,int) and not isinstance(start,bool) else self.index
        if not flow.linear(self.document.doc):
            self.play_game(start_step=self.document.doc['nodes'][index]['id']);return
        if any(core.templates.has_reading_buttons(t) for t in self.document.doc.get('ui_templates',{}).values()):
            self.play_game(start_step=self.document.doc['nodes'][index]['id'],editor_preview=True);return
        self.stop()
        body=self.inspector.body
        self.play_origin = (self.document.doc['nodes'][self.index]['id'],body.textCursor().position() if body is not None else None,self.inspector.section)
        self.play_history=[]
        if isinstance(start,int) and not isinstance(start,bool): self.select(start)
        try:
            if self.playback is None:
                self.playback = Playback(self.preview.renderer,self)
                self.playback.nextRequested.connect(self.play_next); self.playback.failed.connect(self.error)
                self.playback.buttonRequested.connect(self.play_button)
                self.playback.closed.connect(self.return_to_editing)
            self.playback.start(self.document,self.index)
        except (OSError,ValueError) as error: self.return_to_editing(); self.error(str(error))
    def play_game(self,checked=False,start=None,start_step=None,editor_preview=False):
        from .playback import Playback
        from .game_session import GameSession
        self.stop()
        playback=Playback(self.preview.renderer,self)
        preview_data=tempfile.TemporaryDirectory(prefix='parchment-story-preview-') if editor_preview else None
        session=GameSession(self.document,playback,directory=preview_data.name if preview_data else None,parent=self,editor_preview=editor_preview)
        if preview_data:session.destroyed.connect(lambda:preview_data.cleanup())
        self.game_session=session
        playback.failed.connect(self.error);playback.closed.connect(lambda:self.game_closed(session))
        session.error.connect(self.error)
        try:
            if start_step:session.start_at(start_step)
            elif start:session.start_at(flow.node(self.document.flow(),start)['steps'][0])
            else:session.start()
        except (OSError,ValueError) as error:
            session.stop()
            if self.game_session is session:self.game_closed(session)
            self.error(str(error))
    def game_closed(self,session):
        if self.game_session is session:self.game_session=None
        session.playback.deleteLater();session.deleteLater()
    def play_next(self):
        if self.playback is None or not self.playback.running: return
        if self._refreshing: self._pending_advance=True; return
        if self.index+1<len(self.document.doc['nodes']): self.select_and_locate(self.index+1)
        else: self.stop(); self.statusBar().showMessage('已到作品末尾',4000)
    def play_button(self,key):
        button=next((b for b in self.document.runtime_nodes()[self.index].get('ui_buttons',[]) if b['id']==key),None)
        if button is None: return
        index=core.templates.route(button,self.document.doc['nodes'],self.index,self.play_history)
        if index is None: self.stop()
        else: self.select_and_locate(index)
    def stop(self):
        if self.game_session:
            session=self.game_session;self.game_session=None;session.stop()
        if self.playback: self.playback.stop()
        self.return_to_editing()
    def return_to_editing(self):
        if self.play_origin is None: return
        node_id,position,section = self.play_origin; self.play_origin = None
        index = next((i for i,n in enumerate(self.document.doc['nodes']) if n['id']==node_id),None)
        if index is not None:
            self.select_and_locate(index)
            self.inspector.set_document(self.document,index,section)
            if position is not None and self.inspector.body is not None:
                body=self.inspector.body; cursor=body.textCursor(); cursor.setPosition(min(position,body.document().characterCount()-1)); body.setTextCursor(cursor); body.setFocus()
    def error(self,text): QMessageBox.warning(self,'parchment',text)
    def show_help(self):
        QMessageBox.information(self,'操作方式','在故事结构中选中步骤，在“本步演出 → 文字”编辑说话人和正文、设置各自对齐方式。图片框、装饰条和声音在同一面板切换。\n\n拖动面板标题可拆成独立窗口；窗口菜单可以重新打开面板。\n\nCmd+Enter：正文中按光标拆分，否则插入下一步\nCmd+S：保存　Cmd+Z：撤销\nCmd+P：播放　Esc：停止\n\n素材可拖入预览画框。模板与字体在故事菜单中统一设置。')
    def closeEvent(self,event):
        if not self.confirm_leave(): event.ignore(); return
        self.autosave.stop(); self.stop(); self.preview.shutdown(); self.library.player.stop(); self.persist_layout()
        if self.template_editor:
            if self.template_editor.session:self.template_editor.end_test()
            self.template_editor.timer.stop();self.template_editor.canvas.shutdown()
        if self.flow_editor:self.flow_editor.close()
        for dock in self.docks.values(): dock.close()
        event.accept()
