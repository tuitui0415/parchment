import json,os,sys,tempfile,time,unittest
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'desktop'),str(ROOT/'tests')]
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage,QColor
from PySide6.QtTest import QTest
from parchment.game_session import GameSession
from parchment.live_preview import LivePreview
from parchment.preview import Renderer
import test_game_flow as fixtures


class FlowRenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def test_actual_godot_choice_click_merge_and_saved_route(self):
        with tempfile.TemporaryDirectory(prefix='parchment-flow-render-') as tmp:
            root=Path(tmp);d,choice=fixtures.FlowSessionTests().branch();d.asset_root=root
            d.set_patch(0,'scene.image',dict(visible=True))
            for name,color in [('base.png','blue'),('room.png','red'),('visitor.png','green')]:
                image=QImage(80,80,QImage.Format_RGBA8888);image.fill(QColor(color));image.save(str(root/name))
            d.ensure_templates();d.apply_ui_template('reading',0,scope='project')
            live=LivePreview(Renderer());self.addCleanup(live.stop)
            if not live.engine():self.skipTest('Godot unavailable')
            frames=[];errors=[];live.frameReady.connect(lambda image,t:frames.append(image));live.runtimeError.connect(errors.append)
            game=GameSession(d,live,root/'saves');game.error.connect(errors.append)
            def until(predicate):
                deadline=time.monotonic()+12
                while not predicate() and time.monotonic()<deadline:QTest.qWait(25)
                self.assertTrue(predicate(),str(errors))
            game.activate('new_game');until(lambda:frames and frames[-1].pixelColor(100,60).blueF()>.9 and frames[-1].pixelColor(100,60).redF()<.1);game.next();game.next()
            self.assertEqual(game.pending_choice,choice)
            count=len(frames);until(lambda:len(frames)>count+2)
            packet=json.loads((live.directory/'preview.json').read_text());self.assertEqual(packet['advance'],'button')
            target=next(b for b in packet['buttons'] if b['id']=='flow_option2');x,y,w,h=target['rect']
            frames[-1].save('/tmp/parchment-flow-choice-render.png')
            for pressed in (True,False):live.send_input(dict(type='button',x=(x+w/2)/1600,y=(y+h/2)/900,pressed=pressed));QTest.qWait(45)
            until(lambda:game.index==3);game.next();self.assertEqual(game.index,4)
            until(lambda:frames[-1].pixelColor(100,60).blueF()>.9 and frames[-1].pixelColor(100,60).redF()<.1)
            self.assertEqual(game.view.state(game.view_index)['scene.image']['asset'],'base.png')
            self.assertGreater(frames[-1].pixelColor(100,60).blueF(),.9)
            self.assertLess(frames[-1].pixelColor(100,60).redF(),.1)
            game.state.save('1');game.activate('main_menu');game.restore_position(game.state.load('1'))
            until(lambda:frames[-1].pixelColor(100,60).blueF()>.9 and frames[-1].pixelColor(100,60).redF()<.1)
            self.assertEqual(game.index,4);self.assertIn('actor:visitor',game.view.state(game.view_index))
            self.assertFalse(errors,str(errors))

if __name__=='__main__':unittest.main()
