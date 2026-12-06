"""Script source browser and exported-parameter controls for the template workbench."""
import copy
import uuid
from pathlib import Path
from PySide6.QtCore import Qt,QUrl
from PySide6.QtGui import QDesktopServices,QFontDatabase,QColor
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QSplitter,QTreeWidget,QTreeWidgetItem,
    QPlainTextEdit,QLabel,QInputDialog,QMessageBox,QCheckBox,QDoubleSpinBox,QSpinBox,QLineEdit,QColorDialog)
from .story import button
from .scripts import project_scripts,script_path,write_script,NEW_SCRIPT


def parameter_control(spec,value,changed):
    kind={1:'bool',2:'int',3:'float',4:'String',5:'Vector2',20:'Color'}.get(spec['type'],spec['type'])
    valid=(type(value) is bool if kind=='bool' else type(value) in (int,float) if kind in ('int','float') else isinstance(value,list) and len(value)==2 if kind=='Vector2' else isinstance(value,str))
    if not valid: value=spec['default']
    if kind=='bool':
        field=QCheckBox(); field.setChecked(bool(value)); field.toggled.connect(changed)
    elif kind in ('int','float'):
        field=QSpinBox() if kind=='int' else QDoubleSpinBox(); field.setRange(-1000000,1000000)
        if kind=='float': field.setDecimals(4); field.setSingleStep(.1)
        if spec.get('hint')==1:
            parts=spec.get('hint_string','').split(',')
            try:
                cast=int if kind=='int' else float
                field.setRange(cast(float(parts[0])),cast(float(parts[1])))
                if len(parts)>2: field.setSingleStep(cast(float(parts[2])))
            except (ValueError,IndexError): pass
        field.setValue(value); field.editingFinished.connect(lambda:changed(field.value()))
    elif kind=='Color':
        field=button(str(value),lambda:None)
        def choose():
            color=QColorDialog.getColor(QColor(value),field,'颜色',QColorDialog.ShowAlphaChannel)
            if color.isValid(): changed('#%02x%02x%02x%02x'%(color.red(),color.green(),color.blue(),color.alpha()))
        field.clicked.connect(choose)
    elif kind=='Vector2':
        field=QWidget(); row=QHBoxLayout(field); row.setContentsMargins(0,0,0,0); boxes=[]
        for item in value:
            box=QDoubleSpinBox(); box.setRange(-1000000,1000000); box.setDecimals(3); box.setValue(item); row.addWidget(box); boxes.append(box)
        for box in boxes: box.editingFinished.connect(lambda:changed([b.value() for b in boxes]))
    else:
        field=QLineEdit(str(value)); field.editingFinished.connect(lambda:changed(field.text()))
    return field


class ScriptWorkbench(QWidget):
    def __init__(self,editor):
        super().__init__(); self.editor=editor; self.open_path=None; self.baseline=''; self.source_stamp=None; self.feedback={}; self.runtime_text=''
        layout=QVBoxLayout(self); layout.setContentsMargins(0,0,0,0)
        tools=QHBoxLayout(); layout.addLayout(tools)
        tools.addWidget(button('新建脚本',self.new_script)); tools.addWidget(button('新建文件夹',self.new_folder))
        tools.addWidget(button('打开 scripts',self.open_folder)); tools.addWidget(button('刷新',self.refresh_tree))
        self.save_button=button('保存脚本',self.save_source); tools.addWidget(self.save_button); tools.addStretch()
        split=QSplitter(); layout.addWidget(split)
        self.tree=QTreeWidget(); self.tree.setHeaderLabels(['功能脚本']); split.addWidget(self.tree)
        source=QWidget(); right=QVBoxLayout(source); right.setContentsMargins(0,0,0,0)
        self.path_label=QLabel('选择脚本查看源码'); right.addWidget(self.path_label)
        self.code=QPlainTextEdit(); self.code.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont)); self.code.setLineWrapMode(QPlainTextEdit.NoWrap); right.addWidget(self.code)
        self.errors=QPlainTextEdit(); self.errors.setReadOnly(True); self.errors.setMaximumHeight(85); self.errors.setPlaceholderText('脚本诊断'); right.addWidget(self.errors)
        split.addWidget(source); split.setSizes([210,640]); self.tree.itemClicked.connect(self.choose_file)
        self.code.textChanged.connect(lambda:self.save_button.setEnabled(not self.code.isReadOnly() and self.code.toPlainText()!=self.baseline))
        self.refresh_tree()
    @property
    def document(self): return self.editor.document
    def refresh_tree(self):
        self.tree.clear(); root=QTreeWidgetItem(self.tree,['scripts/']); folders={'':root}
        script_root=self.document.asset_root/'scripts'
        if self.document.path and script_root.is_dir():
            for path in sorted(script_root.rglob('*')):
                if path.is_dir():
                    rel=path.relative_to(script_root); parent=folders.get(rel.parent.as_posix() if rel.parent!=Path('.') else '',root)
                    folders[rel.as_posix()]=QTreeWidgetItem(parent,[path.name+'/'])
        for path in project_scripts(self.document):
            relative=path.relative_to(self.document.asset_root/'scripts'); parent=root; parts=[]
            for part in relative.parts[:-1]:
                parts.append(part); key='/'.join(parts)
                if key not in folders: folders[key]=QTreeWidgetItem(parent,[part+'/'])
                parent=folders[key]
            item=QTreeWidgetItem(parent,[path.name]); item.setData(0,Qt.UserRole,str(path)); item.setToolTip(0,str(path))
        engine=QTreeWidgetItem(self.tree,['内置实现 · 只读'])
        for name in ('live_preview.gd','forms.gd','rotating_stage.gd','motion.gd','template_scripts.gd'):
            path=Path(__file__).parent/'godot'/name
            if path.exists():
                item=QTreeWidgetItem(engine,[name]); item.setData(0,Qt.UserRole,str(path)); item.setData(0,Qt.UserRole+1,True)
        root.setExpanded(True)
        if self.open_path and self.code.toPlainText()==self.baseline and self.open_path.exists() and self.open_path.stat().st_mtime_ns!=self.source_stamp:
            path=self.open_path; readonly=self.code.isReadOnly(); self.open_path=None; self.open_source(path,readonly)
    def confirm_leave(self):
        if self.code.isReadOnly() or self.code.toPlainText()==self.baseline: return True
        answer=QMessageBox.question(self,'未保存的功能脚本','保存当前脚本的修改？',QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Save)
        if answer==QMessageBox.Cancel: return False
        if answer==QMessageBox.Save: return self.save_source()
        self.code.setPlainText(self.baseline); return True
    def choose_file(self,item,*_):
        path=item.data(0,Qt.UserRole)
        if path: self.open_source(Path(path),bool(item.data(0,Qt.UserRole+1)))
    def open_source(self,path,readonly=False):
        if self.open_path==path: return
        if not self.confirm_leave(): return
        try: text=path.read_text(encoding='utf-8')
        except OSError as error: self.errors.setPlainText(str(error)); return
        self.open_path=path; self.baseline=text; self.source_stamp=path.stat().st_mtime_ns
        self.code.setReadOnly(readonly); self.code.setPlainText(text); self.path_label.setText(str(path)+(' · 只读' if readonly else '')); self.save_button.setEnabled(False)
    def save_source(self):
        if self.open_path is None or self.code.isReadOnly() or self.code.toPlainText()==self.baseline: return True
        try:
            if self.open_path.exists() and self.open_path.stat().st_mtime_ns!=self.source_stamp:
                raise ValueError('文件已在外部修改。请先复制当前编辑内容，重新打开文件后合并。')
            relative=self.open_path.relative_to(self.document.asset_root).as_posix()
            write_script(self.document,relative,self.code.toPlainText()); self.baseline=self.code.toPlainText(); self.source_stamp=self.open_path.stat().st_mtime_ns
            self.save_button.setEnabled(False); self.editor.timer.start(); self.errors.clear(); self.runtime_text=''; return True
        except (OSError,ValueError) as error: self.errors.setPlainText(str(error)); return False
    def new_script(self):
        name,ok=QInputDialog.getText(self,'新建功能脚本','scripts/ 下的文件名（可包含分类文件夹）',text='effect.gd')
        if not ok or not name.strip() or not self.confirm_leave(): return
        try:
            relative='scripts/'+name.strip(); path=script_path(self.document.asset_root,relative)
            if path.exists(): raise ValueError('该脚本已存在。')
            write_script(self.document,relative,NEW_SCRIPT); self.refresh_tree(); self.open_source(path)
        except (OSError,ValueError) as error: self.errors.setPlainText(str(error))
    def new_folder(self):
        name,ok=QInputDialog.getText(self,'新建分类文件夹','scripts/ 下的路径')
        if not ok or not name.strip(): return
        try:
            if self.document.path is None: raise ValueError('请先保存项目。')
            script_path(self.document.asset_root,'scripts/'+name.strip()+'/_folder.gd').parent.mkdir(parents=True,exist_ok=True)
            self.refresh_tree()
        except (OSError,ValueError) as error: self.errors.setPlainText(str(error))
    def open_folder(self):
        if self.document.path is None: self.errors.setPlainText('请先保存项目。'); return
        path=self.document.asset_root/'scripts'; path.mkdir(exist_ok=True); QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
    def show_bindings(self,form,owner):
        form.addRow(QLabel('功能脚本'))
        form.addRow(button('挂载 scripts/ 中的脚本',lambda:self.attach(owner)))
        for binding in owner.get('scripts',[]):
            row=QWidget(); tools=QHBoxLayout(row); tools.setContentsMargins(0,0,0,0)
            enabled=QCheckBox(Path(binding['path']).name); enabled.setChecked(binding.get('enabled',True)); enabled.toggled.connect(lambda v,b=binding:self.set_binding(b,'enabled',v)); tools.addWidget(enabled)
            tools.addWidget(button('源码',lambda checked=False,b=binding:self.open_source(script_path(self.document.asset_root,b['path']))))
            tools.addWidget(button('移除',lambda checked=False,b=binding:self.detach(owner,b))); form.addRow(row)
            feedback=self.feedback.get(binding['id'],{})
            if feedback.get('error'): form.addRow(QLabel(feedback['error']))
            for spec in feedback.get('properties',[]):
                name=spec['name']; value=binding.get('parameters',{}).get(name,spec['default'])
                controls=QWidget(); line=QHBoxLayout(controls); line.setContentsMargins(0,0,0,0)
                line.addWidget(parameter_control(spec,value,lambda value,b=binding,n=name:self.set_parameter(b,n,value)),1)
                expose=QCheckBox('本步可改'); expose.setChecked(name in binding.get('exposed',[])); expose.toggled.connect(lambda enabled,b=binding,n=name:self.expose(b,n,enabled)); line.addWidget(expose); form.addRow(name,controls)
    def attach(self,owner):
        paths=[p.relative_to(self.document.asset_root).as_posix() for p in project_scripts(self.document)]
        if not paths: self.errors.setPlainText('请先在 scripts/ 中新建一个功能脚本。'); return
        path,ok=QInputDialog.getItem(self,'挂载功能脚本','脚本',paths,editable=False)
        if ok:
            owner.setdefault('scripts',[]).append(dict(id=uuid.uuid4().hex[:12],path=path,enabled=True,parameters={},exposed=[]))
            self.editor.commit(); self.editor.show_properties()
    def detach(self,owner,binding):
        owner['scripts'].remove(binding); self.editor.commit(); self.editor.show_properties()
    def set_binding(self,binding,key,value): binding[key]=value; self.editor.commit()
    def set_parameter(self,binding,name,value):
        binding.setdefault('parameters',{})[name]=value; self.editor.commit()
    def expose(self,binding,name,enabled):
        fields=set(binding.get('exposed',[])); fields.add(name) if enabled else fields.discard(name)
        self.set_binding(binding,'exposed',sorted(fields))
    def receive_feedback(self,data):
        feedback={b['id']:b for b in data.get('bindings',[])}
        if feedback==self.feedback: return
        self.feedback=feedback
        self.document.script_metadata=copy.deepcopy(feedback)
        messages='\n'.join(b['path']+': '+b['error'] for b in feedback.values() if b.get('error'))
        self.errors.setPlainText(messages+'\n'+self.runtime_text if messages else self.runtime_text)
        self.editor.show_properties()
    def runtime_error(self,text):
        self.runtime_text=text; self.errors.setPlainText(text)
