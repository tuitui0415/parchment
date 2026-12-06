from pathlib import Path
from PySide6.QtCore import Qt, QSize, Signal, QMimeData, QTimer, QFileSystemWatcher, QUrl
from PySide6.QtGui import QDrag, QIcon, QPixmap, QFont
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QComboBox, QListWidget, QListWidgetItem, QLabel, QSplitter, QTreeWidget, QTreeWidgetItem
from .document import IMAGE_SUFFIXES, AUDIO_SUFFIXES, FONT_SUFFIXES
from .story import button
from .preview import Renderer


class AssetList(QListWidget):
    def __init__(self):
        super().__init__(); self.setDragEnabled(True); self.setIconSize(QSize(100,65)); self.setSpacing(4)
    def startDrag(self,actions):
        if not self.currentItem(): return
        mime = QMimeData(); mime.setData('application/x-parchment-asset',self.currentItem().data(Qt.UserRole).encode('utf-8'))
        drag = QDrag(self); drag.setMimeData(mime); drag.exec(Qt.CopyAction)


class AssetLibrary(QWidget):
    useRequested = Signal(str)
    importRequested = Signal()
    relinkRequested = Signal(str)
    locateRequested = Signal(int)
    openFolderRequested = Signal()
    newFolderRequested = Signal()
    def __init__(self):
        super().__init__(); self.document = None; self.renderer = Renderer(); self._usage_revision = -1; self._usage = {}; self.folder_items={}; self._directories=None
        layout = QVBoxLayout(self); layout.setContentsMargins(10,10,10,10)
        top = QHBoxLayout(); self.search = QLineEdit(); self.search.setPlaceholderText('搜索素材名称或路径'); top.addWidget(self.search,1)
        self.kind = QComboBox(); self.kind.addItems(['全部素材','图片','声音','字体']); top.addWidget(self.kind)
        self.usage_filter = QComboBox(); self.usage_filter.addItems(['全部','已使用','未使用','缺失']); top.addWidget(self.usage_filter)
        top.addWidget(button('导入…',self.importRequested.emit)); layout.addLayout(top)
        tools=QHBoxLayout(); tools.addWidget(button('打开 assets 文件夹',self.openFolderRequested.emit))
        self.new_folder_button=button('新建分类文件夹…',self.newFolderRequested.emit); tools.addWidget(self.new_folder_button)
        tools.addWidget(button('刷新',self.refresh)); tools.addStretch(); layout.addLayout(tools)
        split = QSplitter(); layout.addWidget(split,1)
        self.folders=QTreeWidget(); self.folders.setHeaderHidden(True); self.folders.setMinimumWidth(150); self.folders.setSelectionBehavior(QTreeWidget.SelectItems); split.addWidget(self.folders)
        self.list = AssetList(); split.addWidget(self.list)
        info = QWidget(); info.setMinimumWidth(180); info_layout = QVBoxLayout(info)
        self.name = QLabel('选择素材'); self.name.setWordWrap(True); info_layout.addWidget(self.name)
        self.path = QLabel(); self.path.setWordWrap(True); self.path.setProperty('muted',True); info_layout.addWidget(self.path)
        self.font_sample = QLabel('中文字体预览\nParchment · 0123456789'); self.font_sample.setWordWrap(True); self.font_sample.hide(); info_layout.addWidget(self.font_sample)
        self.listen = button('试听 / 停止',self.audition); self.listen.hide(); info_layout.addWidget(self.listen)
        self.usages = QListWidget(); info_layout.addWidget(self.usages,1)
        self.use_button = button('用于当前步骤',self.use_selected); info_layout.addWidget(self.use_button)
        self.relink = button('重新关联文件…',lambda: self.relinkRequested.emit(self.current_asset())); info_layout.addWidget(self.relink)
        split.addWidget(info); split.setSizes([200,550,250]); split.setStretchFactor(1,3)
        self.folders.currentItemChanged.connect(lambda *_: self.refresh())
        self.search.textChanged.connect(self.refresh); self.kind.currentIndexChanged.connect(self.refresh); self.usage_filter.currentIndexChanged.connect(self.refresh)
        self.list.currentItemChanged.connect(lambda *_: self.show_asset()); self.list.itemDoubleClicked.connect(lambda *_: self.use_selected())
        self.usages.itemActivated.connect(lambda item: self.locateRequested.emit(item.data(Qt.UserRole)))
        self.audio = QAudioOutput(self); self.player = QMediaPlayer(self); self.player.setAudioOutput(self.audio)
        self.player.errorOccurred.connect(lambda *_: self.path.setText(self.player.errorString()))
        self.watcher = QFileSystemWatcher(self); self.refresh_timer = QTimer(self); self.refresh_timer.setSingleShot(True); self.refresh_timer.setInterval(350)
        self.watcher.directoryChanged.connect(lambda *_: self.refresh_timer.start()); self.refresh_timer.timeout.connect(self.refresh)
    def set_document(self,document):
        changed = self.document is not document
        if not changed and getattr(self,'_document_revision',None)==document.revision: return
        self.document = document; self._document_revision=document.revision
        if changed:
            self.player.stop(); self._usage_revision = -1; self._usage = {}; self._directories=None
            self.folders.blockSignals(True); self.folders.clear(); self.folder_items={}; self.folders.blockSignals(False)
            if self.watcher.directories(): self.watcher.removePaths(self.watcher.directories())
        if self.isVisible(): self.refresh()
    def current_folder(self):
        item=self.folders.currentItem()
        return item.data(0,Qt.UserRole) if item else 'assets'
    def select_folder(self,relative):
        if relative in self.folder_items: self.folders.setCurrentItem(self.folder_items[relative]); self.folders.scrollToItem(self.folder_items[relative])
    def refresh_folders(self):
        root=self.document.asset_root/'assets'
        directories=sorted(p.relative_to(self.document.asset_root).as_posix() for p in root.rglob('*') if p.is_dir() and p.resolve().is_relative_to(root.resolve())) if root.is_dir() else []
        wanted={str(self.document.asset_root)} if self.document.asset_root.is_dir() else set()
        if root.is_dir(): wanted.update([str(root)]+[str(self.document.asset_root/p) for p in directories])
        watched=set(self.watcher.directories())
        if watched-wanted: self.watcher.removePaths(sorted(watched-wanted))
        if wanted-watched: self.watcher.addPaths(sorted(wanted-watched))
        if directories==self._directories: return
        self._directories=directories; current=self.current_folder(); expanded={path for path,item in self.folder_items.items() if item.isExpanded()}
        self.folders.blockSignals(True); self.folders.clear(); self.folder_items={}
        root_item=QTreeWidgetItem(self.folders,['assets']); root_item.setData(0,Qt.UserRole,'assets'); root_item.setToolTip(0,str(root)); self.folder_items['assets']=root_item
        for relative in directories:
            path=Path(relative); item=QTreeWidgetItem(self.folder_items[path.parent.as_posix()],[path.name]); item.setData(0,Qt.UserRole,relative); self.folder_items[relative]=item
            item.setExpanded(relative in expanded)
        other=QTreeWidgetItem(self.folders,['内置与旧版素材']); other.setData(0,Qt.UserRole,''); self.folder_items['']=other
        root_item.setExpanded(True); self.folders.setCurrentItem(self.folder_items.get(current,root_item)); self.folders.blockSignals(False)
    def usage(self):
        if self.document.revision != self._usage_revision:
            self._usage = {}
            for i in range(len(self.document.doc['nodes'])):
                for path in self.document.used_assets(i): self._usage.setdefault(path,[]).append(i)
            self._usage_revision = self.document.revision
        return self._usage
    def showEvent(self,event):
        super().showEvent(event); self.refresh()
    def refresh(self,*_):
        if self.document is None: return
        self.refresh_folders(); folder=self.current_folder(); self.new_folder_button.setEnabled(bool(folder))
        current = self.current_asset(); usage = self.usage(); query = self.search.text().casefold(); kind = self.kind.currentIndex()
        self.list.blockSignals(True); self.list.clear()
        for path in sorted(set(self.document.assets())|set(usage)):
            local=self.document.asset_root/path; actual=self.document.asset_path(path)
            project_asset=Path(path).is_relative_to('assets') and (local.is_file() or not actual.is_file())
            if folder and (not project_asset or not Path(path).is_relative_to(folder)): continue
            if not folder and project_asset: continue
            suffix = Path(path).suffix.lower()
            if query not in path.casefold(): continue
            if kind and suffix not in (IMAGE_SUFFIXES,AUDIO_SUFFIXES,FONT_SUFFIXES)[kind-1]: continue
            exists = self.document.asset_path(path).is_file(); used = usage.get(path,[])
            if self.usage_filter.currentIndex()==1 and not used or self.usage_filter.currentIndex()==2 and used or self.usage_filter.currentIndex()==3 and exists: continue
            item = QListWidgetItem(Path(path).name+'\n'+('缺失' if not exists else ('用于 %d 步'%len(used) if used else '未使用')))
            item.setData(Qt.UserRole,path); item.setToolTip(path)
            if suffix in IMAGE_SUFFIXES and exists:
                picture = QPixmap.fromImage(self.renderer.image(self.document,path)).scaled(100,65,Qt.KeepAspectRatio,Qt.SmoothTransformation); item.setIcon(QIcon(picture))
            self.list.addItem(item)
            if path==current: self.list.setCurrentItem(item)
        self.list.blockSignals(False)
        if not self.list.currentItem() and self.list.count(): self.list.setCurrentRow(0)
        self.show_asset()
    def current_asset(self):
        return self.list.currentItem().data(Qt.UserRole) if self.list.currentItem() else ''
    def show_asset(self):
        path = self.current_asset(); self.usages.clear(); self.font_sample.hide(); self.listen.hide()
        self.use_button.setEnabled(bool(path)); self.relink.setEnabled(bool(path))
        if not path: self.name.setText('没有匹配的素材'); self.path.clear(); return
        self.name.setText(Path(path).name); self.path.setText(path)
        for index in self.usage().get(path,[]):
            n = self.document.doc['nodes'][index]; item = QListWidgetItem('%03d · %s'%(index+1,self.document.text(index)[:24] or n['chapter'])); item.setData(Qt.UserRole,index); self.usages.addItem(item)
        if Path(path).suffix.lower() in FONT_SUFFIXES:
            self.font_sample.setFont(self.renderer.font(self.document,path,21)); self.font_sample.show()
        self.listen.setVisible(Path(path).suffix.lower() in AUDIO_SUFFIXES)
    def select_asset(self,path):
        self.refresh_folders()
        folder=Path(path).parent.as_posix() if (self.document.asset_root/path).is_file() and Path(path).is_relative_to('assets') else ''
        self.select_folder(folder); self.search.setText(Path(path).name); self.refresh()
    def use_selected(self):
        if self.current_asset(): self.useRequested.emit(self.current_asset())
    def audition(self):
        if self.player.playbackState()==QMediaPlayer.PlayingState: self.player.stop(); return
        self.player.setSource(QUrl.fromLocalFile(str(self.document.asset_path(self.current_asset())))); self.player.play()
