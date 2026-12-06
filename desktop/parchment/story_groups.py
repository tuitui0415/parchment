"""Story tree drag/drop reports intent; the shared document owns every mutation."""
from PySide6.QtCore import Qt,Signal,QTimer
from PySide6.QtWidgets import QTreeWidget,QAbstractItemView

GROUP_ROLE=Qt.UserRole+1


class StoryTree(QTreeWidget):
    moveRequested=Signal(object,object,str)
    def __init__(self):
        super().__init__();self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragEnabled(True);self.setAcceptDrops(True);self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.InternalMove)
    def dropEvent(self,event):
        item=self.itemAt(event.position().toPoint())
        if item is not None and item.data(0,GROUP_ROLE) is None:item=item.parent()
        group=item.data(0,GROUP_ROLE) if item is not None else ''
        groups=list({i.data(0,GROUP_ROLE) for i in self.selectedItems() if i.data(0,GROUP_ROLE) is not None})
        steps=list({i.data(0,Qt.UserRole) for i in self.selectedItems() if i.data(0,Qt.UserRole) is not None})
        QTimer.singleShot(0,lambda:self.moveRequested.emit(groups,steps,group or ''));event.accept()
