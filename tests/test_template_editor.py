import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
import sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'desktop'))
from PySide6.QtWidgets import QApplication,QComboBox,QPlainTextEdit
from PySide6.QtCore import Qt,QPoint
from PySide6.QtTest import QTest
from parchment.window import MainWindow
from parchment.document import Document
import hs_core as core


class TemplateEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.w=MainWindow(Document.new(),state_dir=self.tmp.name); self.w.show(); self.w.template_dialog(); self.app.processEvents()
        self.addCleanup(self.close)
    def close(self): self.w.document.saved=self.w.document.doc.copy(); self.w.close(); self.app.processEvents()
    def test_canvas_changes_shared_layout_and_undo_restores_it(self):
        e=self.w.template_editor; e.apply_template(); self.app.processEvents(); e.render()
        c=next(c for c in e.draft['components'] if c['kind']=='body'); e.select_component(c['id'])
        before=c['x']; center=e.canvas.bounds(c).center().toPoint()
        QTest.mousePress(e.canvas,Qt.LeftButton,pos=center); QTest.mouseMove(e.canvas,center+QPoint(20,-15)); QTest.mouseRelease(e.canvas,Qt.LeftButton,pos=center+QPoint(20,-15)); self.app.processEvents()
        self.assertGreater(self.w.document.state(0)['dialogue']['x'],before)
        self.w.undo(); self.app.processEvents(); self.assertAlmostEqual(self.w.document.state(0)['dialogue']['x'],before)
    def test_template_fields_control_inspector_and_keep_existing_content(self):
        d=self.w.document; d.set_text(0,'原有正文'); d.apply_ui_template('menu',0); self.w.refresh()
        categories=[self.w.inspector.category.itemData(i) for i in range(self.w.inspector.category.count())]
        self.assertIn('buttons',categories); self.assertNotIn('text',categories); self.assertNotIn('frame',categories)
        d.apply_ui_template('reading',0); self.w.inspect(0,'text')
        self.assertEqual(self.w.inspector.body.toPlainText(),'原有正文')
        body=next(c for c in d.doc['ui_templates']['reading']['components'] if c['kind']=='body'); body['fields']=['text']; d._changed(); self.w.refresh()
        self.assertIsNone(self.w.inspector.findChild(QComboBox,'body-align'))
        self.assertIsNotNone(self.w.inspector.findChild(QPlainTextEdit,'step-text'))

    def test_outer_frame_does_not_intercept_selecting_content_inside_it(self):
        e=self.w.template_editor; e.render()
        stage=next(c for c in e.draft['components'] if c['kind']=='stage')
        center=e.canvas.bounds(stage).center().toPoint()
        QTest.mouseClick(e.canvas,Qt.LeftButton,pos=center)
        self.assertEqual(e.current,stage['id'])
    def test_menu_routes_to_story_and_returns_without_changing_template(self):
        d=self.w.document; d.insert_step(0); d.set_text(1,'剧情'); d.apply_ui_template('menu',0); d.apply_ui_template('reading',1); self.w.refresh()
        self.w.play_history=[]; self.w.play_button('start')
        self.assertEqual(self.w.index,1)
        self.assertEqual(d.doc['nodes'][0]['ui_template'],'menu')
        self.assertEqual(core.templates.route(dict(action='back'),d.doc['nodes'],1,self.w.play_history),0)

    def test_template_window_opens_floating_and_remembers_docking(self):
        self.assertTrue(self.w.docks['templates'].isFloating())
        self.w.docks['templates'].setFloating(False); self.w.persist_layout()
        other=MainWindow(Document.new(),state_dir=self.tmp.name); other.show(); other.template_dialog(); self.app.processEvents()
        try: self.assertFalse(other.docks['templates'].isFloating())
        finally: other.document.saved=other.document.doc.copy(); other.close()


if __name__=='__main__': unittest.main()
