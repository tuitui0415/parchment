"""Start screen and the shared create-project dialog."""
from pathlib import Path
from PySide6.QtCore import Qt,QSettings,QStandardPaths,Signal
from PySide6.QtWidgets import (QMainWindow,QWidget,QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,
                              QLabel,QLineEdit,QPushButton,QFileDialog,QListWidget,QListWidgetItem)
from .document import Document
from .projects import create_project,recent_projects,remember_project


class NewProjectDialog(QDialog):
    def __init__(self,parent=None,location=None,source=None):
        super().__init__(parent); self.document=None; self.source=source
        self.setWindowTitle('创建项目'); self.setMinimumWidth(540)
        layout=QVBoxLayout(self); layout.setContentsMargins(28,24,28,24); layout.setSpacing(16)
        form=QFormLayout(); form.setSpacing(12); layout.addLayout(form)
        self.name=QLineEdit(); self.name.setPlaceholderText('作品名称'); self.name.setObjectName('project-name')
        if source: self.name.setText(source.doc['title']+' 副本')
        form.addRow('项目名称',self.name)
        row=QHBoxLayout(); self.location=QLineEdit(str(location or Path.home()/'Documents')); self.location.setObjectName('project-location')
        row.addWidget(self.location,1); browse=QPushButton('选择…'); browse.clicked.connect(self.browse); row.addWidget(browse)
        form.addRow('保存位置',row)
        template=QLabel('四面阅读模板 · 黑色画面 · 中文打字机字体'); template.setProperty('muted',True); layout.addWidget(template)
        self.destination=QLabel(); self.destination.setWordWrap(True); self.destination.setProperty('muted',True); layout.addWidget(self.destination)
        self.error=QLabel(); self.error.setWordWrap(True); self.error.setStyleSheet('color: #e5a89b;'); layout.addWidget(self.error)
        buttons=QHBoxLayout(); buttons.addStretch(); cancel=QPushButton('取消'); cancel.clicked.connect(self.reject); buttons.addWidget(cancel)
        self.create=QPushButton('创建项目'); self.create.setProperty('primary',True); self.create.setDefault(True); self.create.clicked.connect(self.create_document); buttons.addWidget(self.create); layout.addLayout(buttons)
        self.name.textChanged.connect(self.update_destination); self.location.textChanged.connect(self.update_destination); self.update_destination()
    def update_destination(self):
        self.destination.setText('项目文件夹：'+str(Path(self.location.text()).expanduser()/(self.name.text().strip() or '作品名称')))
        self.create.setEnabled(bool(self.name.text().strip()) and bool(self.location.text().strip()))
        self.error.clear()
    def browse(self):
        path=QFileDialog.getExistingDirectory(self,'选择项目保存位置',self.location.text())
        if path: self.location.setText(path)
    def create_document(self):
        document=Document(self.source.doc,asset_root=self.source.asset_root) if self.source else Document.new()
        try: self.document=create_project(self.location.text(),self.name.text(),document)
        except (ValueError,OSError) as error: self.error.setText(str(error)); return
        self.accept()


class ProjectHome(QMainWindow):
    projectOpened=Signal(object)
    def __init__(self,state_dir=None):
        super().__init__(); self.setWindowTitle('parchment'); self.resize(920,600); self.setMinimumSize(720,480)
        self.state_dir=Path(state_dir or QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)); self.state_dir.mkdir(parents=True,exist_ok=True)
        self.settings=QSettings(str(self.state_dir/'workspace.ini'),QSettings.IniFormat)
        body=QWidget(); self.setCentralWidget(body); layout=QVBoxLayout(body); layout.setContentsMargins(48,40,48,32); layout.setSpacing(18)
        title=QLabel('parchment'); title.setStyleSheet('font-family: Courier; font-size: 42px;'); layout.addWidget(title)
        actions=QHBoxLayout(); actions.setSpacing(12)
        create=QPushButton('创建项目'); create.setProperty('primary',True); create.setMinimumHeight(42); create.clicked.connect(self.new_project); actions.addWidget(create)
        open_button=QPushButton('打开项目…'); open_button.setProperty('chip',True); open_button.setMinimumHeight(42); open_button.clicked.connect(self.open_project); actions.addWidget(open_button); actions.addStretch(); layout.addLayout(actions)
        layout.addSpacing(12); layout.addWidget(QLabel('最近项目'))
        self.recent=QListWidget(); self.recent.setSpacing(5); self.recent.itemActivated.connect(lambda item:self.open_path(item.data(Qt.UserRole))); layout.addWidget(self.recent,1)
        self.message=QLabel(); self.message.setWordWrap(True); self.message.setProperty('muted',True); layout.addWidget(self.message)
        self.recover=QPushButton('恢复未保存草稿'); self.recover.clicked.connect(self.open_recovery); layout.addWidget(self.recover,alignment=Qt.AlignLeft)
        self.refresh()
    def refresh(self):
        self.recent.clear()
        for record in recent_projects(self.settings):
            path=Path(record['path']); available=path.is_file()
            item=QListWidgetItem(record['title']+('' if available else '  ·  文件已移动')+'\n'+str(path.parent)); item.setData(Qt.UserRole,str(path)); item.setToolTip(str(path)); self.recent.addItem(item)
        self.message.setText('' if self.recent.count() else '暂无最近项目')
        self.recover.setVisible(any(self.state_dir.glob('recovery-*.json')))
    def new_project(self):
        dialog=NewProjectDialog(self,location=self.settings.value('project_parent'))
        if dialog.exec()==QDialog.Accepted:
            self.settings.setValue('project_parent',str(dialog.document.path.parent.parent)); self.open_document(dialog.document)
    def open_project(self):
        path,_=QFileDialog.getOpenFileName(self,'打开项目',str(Path.home()/'Documents'),'Parchment 工程 (*.parchment *.json)')
        if path: self.open_path(path)
    def open_path(self,path):
        try: document=Document.open(path)
        except (ValueError,OSError) as error: self.message.setText('无法打开项目：'+str(error)); return
        self.open_document(document)
    def open_document(self,document):
        remember_project(self.settings,document); self.projectOpened.emit(document)
    def open_recovery(self):
        paths=sorted(self.state_dir.glob('recovery-*.json'),key=lambda p:p.stat().st_mtime,reverse=True)
        if paths:
            try: self.open_document(Document.recover(paths[0]))
            except (ValueError,OSError,KeyError) as error: self.message.setText('无法恢复草稿：'+str(error))
