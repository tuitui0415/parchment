from PySide6.QtGui import QColor, QPalette, QFont


STYLE = '''
QMainWindow, QWidget { background: #141517; color: #deded9; font-size: 13px; }
QMenuBar, QStatusBar { background: #191a1c; }
QMenuBar::item { padding: 6px 12px; background: transparent; }
QMenuBar::item:selected, QMenu::item:selected { background: #343538; }
QMenu { background: #252629; border: 1px solid #45464a; padding: 5px; }
QMenu::item { padding: 7px 28px 7px 12px; }
QToolBar { border: 0; border-bottom: 1px solid #303135; spacing: 8px; padding: 8px; }
QToolButton, QPushButton { background: transparent; border: 1px solid transparent; border-radius: 4px; padding: 5px 9px; }
QToolButton:hover, QPushButton:hover { background: #303135; }
QPushButton:checked { background: #deded7; color: #18191a; }
QPushButton:disabled { color: #6f7073; }
QPushButton[primary="true"] { background: #d4d4ce; color: #18191a; }
QPushButton[chip="true"] { background: #28292c; border-color: #343539; font-size: 12px; }
QDockWidget::title { background: #1c1d20; padding: 8px 11px; color: #b5b5b0; font-size: 12px; }
QMainWindow::separator { background: #303135; width: 2px; height: 2px; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox { background: #202124; border: 1px solid #37383c; border-radius: 4px; padding: 6px; selection-background-color: #51535a; }
QComboBox::drop-down { border: 0; width: 19px; }
QComboBox QAbstractItemView { background: #28292c; selection-background-color: #414247; }
QPlainTextEdit, QTextBrowser { border: 0; background: #141517; selection-background-color: #484b52; }
QTreeWidget, QListWidget { background: #17181a; border: 0; outline: 0; }
QTreeWidget::item, QListWidget::item { padding: 7px 5px; }
QTreeWidget::item:selected, QListWidget::item:selected { background: #35373b; color: #f0f0e9; }
QScrollArea { border: 0; }
QScrollBar:vertical { background: #191a1d; width: 9px; }
QScrollBar::handle:vertical { background: #46484d; min-height: 32px; border-radius: 4px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QTabWidget::pane { border: 0; }
QTabBar::tab { background: #202124; padding: 8px 15px; color: #a9aaa5; }
QTabBar::tab:selected { background: #35363a; color: #eeeeea; }
QLabel[muted="true"] { color: #a2a39e; font-size: 12px; }
QFrame[step="true"] { border-left: 2px solid transparent; }
QFrame[active="true"] { background: #1d1e21; border-left: 2px solid #c4c5bd; }
QFrame[active="true"] QPlainTextEdit, QFrame[active="true"] QLabel { background: #1d1e21; }
QGroupBox { border: 1px solid #37383c; border-radius: 5px; margin-top: 12px; padding: 12px; }
QGroupBox::title { subcontrol-origin: margin; left: 9px; padding: 0 5px; }
QToolTip { color: #e2e2db; background: #303236; border: 1px solid #55575b; padding: 5px; }
'''


def apply_theme(app):
    app.setStyle('Fusion')
    palette = QPalette()
    for role, value in ((QPalette.Window, '#141517'), (QPalette.WindowText, '#deded9'),
                        (QPalette.Base, '#17181a'), (QPalette.Text, '#deded9'),
                        (QPalette.Button, '#252629'), (QPalette.ButtonText, '#deded9'),
                        (QPalette.Highlight, '#494c52'), (QPalette.HighlightedText, '#ffffff')):
        palette.setColor(role, QColor(value))
    app.setPalette(palette); app.setFont(QFont('PingFang SC', 13)); app.setStyleSheet(STYLE)
