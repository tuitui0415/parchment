from PySide6.QtWidgets import QPushButton


def button(text, callback, parent=None, chip=False):
    b = QPushButton(text, parent); b.setProperty('chip', chip); b.clicked.connect(callback); return b
