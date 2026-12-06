"""Run the Qt desktop application; no Ren'Py UI or launcher is involved."""
import argparse
from pathlib import Path
import sys
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
from parchment.document import Document
from parchment.theme import apply_theme
from parchment.window import MainWindow
from parchment.home import ProjectHome


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--project',type=Path)
    parser.add_argument('--settings-dir',type=Path)
    parser.add_argument('--play',action='store_true',help='直接运行 --project 指定的游戏，不打开编辑器')
    args = parser.parse_args()
    app = QApplication(sys.argv[:1]); app.setApplicationName('parchment'); app.setOrganizationName('ParchmentDesktop')
    apply_theme(app)
    if args.play:
        if not args.project:parser.error('--play 需要 --project')
        from parchment.game_session import GameSession
        from parchment.playback import Playback
        from parchment.preview import Renderer
        from PySide6.QtWidgets import QMessageBox
        app.setQuitOnLastWindowClosed(False)
        player=Playback(Renderer());session=GameSession(Document.open(args.project),player)
        player.closed.connect(app.quit);session.finished.connect(app.quit)
        player.failed.connect(lambda text:QMessageBox.warning(None,'parchment',text))
        session.error.connect(lambda text:QMessageBox.warning(None,'parchment',text))
        session.start();sys.exit(app.exec())
    windows=[]
    home=ProjectHome(state_dir=args.settings_dir)
    def open_document(document):
        window=MainWindow(document,state_dir=home.state_dir); windows.append(window)
        window.show(); home.hide()
        if not document.dirty: QTimer.singleShot(0,window.offer_recovery)
    home.projectOpened.connect(open_document)
    if args.project:
        home.open_path(args.project)
        if not windows: home.show()
    else: home.show()
    sys.exit(app.exec())


if __name__=='__main__': main()
