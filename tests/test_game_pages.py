import copy,json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'desktop'))
from PySide6.QtCore import QCoreApplication,QEvent,QRect,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage,QColor
from parchment.document import Document
from parchment.preview import Renderer
import hs_core as core

class GamePageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
    def test_hotspot_keeps_normal_art_and_uses_only_mask_for_hover(self):
        d=Document.new();d.asset_root=self.root
        mask=QImage(100,100,QImage.Format_RGBA8888);mask.fill(QColor('transparent'))
        for y in range(20,80):
            for x in range(20,80):mask.setPixelColor(x,y,QColor('white'))
        mask.save(str(self.root/'mask.png'))
        b=core.templates.component('button',text='',x=0,y=0,w=.1,h=.1,box=False,border=False,hit_mask='mask.png',hover_only=True)
        r=Renderer();normal=r.button_image(d,b,'normal');hover=r.button_image(d,b,'hover')
        self.assertEqual(normal.pixelColor(50,50).alpha(),0)
        self.assertEqual(hover.pixelColor(50,50),QColor('black'))
        self.assertEqual(hover.pixelColor(0,0).alpha(),0)
    def test_pages_are_not_story_steps_and_leave_authored_content_unchanged(self):
        from parchment.game_pages import page_document,default_pages
        d=Document.new();d.set_text(0,'剧情原文');d.set_patch(0,'scene',dict(curtain_closed=True))
        d.doc['ui_templates']=default_pages();d.doc['game_ui']=dict(id='fixture',pages={'main_menu':'main_menu'},start=d.doc['nodes'][0]['id'],gallery=[])
        before=copy.deepcopy(d.doc);page=page_document(d,'main_menu')
        self.assertEqual(d.doc,before);self.assertEqual(len(d.doc['nodes']),1)
        self.assertFalse(page.state(0)['scene']['visible']);self.assertFalse(page.state(0)['scene']['curtain_closed'])
        self.assertEqual(page.state(0)['dialogue']['text'],'')
    def test_game_progress_roundtrip_uses_stable_ids_and_does_not_reset_unlocks(self):
        from parchment.game_state import GameState
        d=Document.new();d.insert_step(0);d.set_text(1,'第二句')
        d.doc['game_ui']=dict(id='fixture',pages={},start=d.doc['nodes'][0]['id'],gallery=[dict(id='cg_one',asset='cg.png',title='CG',unlock=d.doc['nodes'][1]['id'])])
        g=GameState(d,self.root);g.enter(1);g.save('1',dict(elapsed=2.5,revealed=True,audio={'music':1234}))
        restored=GameState(d,self.root);position=restored.load('1')
        self.assertEqual(position['node'],d.doc['nodes'][1]['id']);self.assertEqual(position['elapsed'],2.5)
        self.assertIn('cg_one',restored.unlocked)
        restored.new_game();self.assertIn('cg_one',restored.unlocked)
        d.insert_step(-1);self.assertEqual(restored.index_for(position),2)
    def test_bad_or_obsolete_save_does_not_replace_current_progress(self):
        from parchment.game_state import GameState
        d=Document.new();d.doc['game_ui']=dict(id='fixture',pages={},gallery=[])
        g=GameState(d,self.root);g.enter(0);before=g.position.copy()
        (self.root/'slot_1.json').write_text('{broken')
        with self.assertRaises(ValueError):g.load('1')
        self.assertEqual(g.position,before)
        (self.root/'slot_1.json').write_text(json.dumps(dict(version=1,project='other',position={'node':d.doc['nodes'][0]['id']})))
        with self.assertRaises(ValueError):g.load('1')
        self.assertEqual(g.position,before)

    def test_game_navigation_resumes_snapshot_without_editing_story(self):
        from parchment.game_pages import default_pages
        from parchment.game_session import GameSession
        d=Document.new();d.insert_step(0);d.set_text(1,'第二句')
        d.doc['ui_templates']=default_pages();d.doc['game_ui']=dict(id='fixture',pages={k:k for k in default_pages()},start=d.doc['nodes'][0]['id'],gallery=[])
        before=copy.deepcopy(d.doc);game=GameSession(d,directory=self.root)
        game.start();self.assertEqual(game.page,'main_menu')
        game.activate('new_game');self.assertEqual(game.page,'');self.assertEqual(game.index,0)
        game.next();game.pause(dict(elapsed=1.7,revealed=True));self.assertEqual(game.page,'pause')
        game.activate('settings');game.back();self.assertEqual(game.page,'pause')
        game.activate('continue');self.assertEqual(game.index,1);self.assertEqual(game.options['start_time'],1.7)
        self.assertTrue(game.options['revealed']);self.assertEqual(d.doc,before)

    def reading_game(self):
        from parchment.game_session import GameSession
        document=Document.new()
        for index,text in enumerate(('第一句对白','第二句对白','从未读过的第三句')):
            if index: document.insert_step(index-1)
            document.set_text(index,text)
            document.doc['nodes'][index]['ui_template']='reading'
        document.doc['ui_templates']=core.templates.presets()
        template=document.doc['ui_templates']['reading']
        body=next(c for c in template['components'] if c['kind']=='body')
        template['components'].extend(core.templates.reading_components(body))
        game=GameSession(document,directory=self.root)
        game.start_at(document.doc['nodes'][0]['id'])
        return document,game

    def test_play_from_current_step_shows_the_toolbar_with_isolated_saves(self):
        from parchment.playback import Playback
        from parchment.window import MainWindow
        document,_=self.reading_game()
        document.save(self.root/'project.parchment')
        window=MainWindow(document,state_dir=self.root/'workspace')
        self.addCleanup(window.close)
        with patch.object(Playback,'start'),patch.object(Playback,'apply_audio'):
            window.play(1)
        session=window.game_session
        self.assertIsNotNone(session)
        self.assertEqual(session.index,1)
        self.assertEqual(len(session.view.runtime_nodes()[-1]['ui_buttons']),6)
        directory=session.state.directory
        self.assertTrue((directory/'slot_auto.json').is_file())
        self.assertTrue(directory.name.startswith('parchment-story-preview-'))
        with patch.object(session.playback,'stop',side_effect=session.playback.closed.emit):
            session.command('pause',{})
        self.assertIsNone(window.game_session)
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.assertFalse(directory.exists())

    def test_reading_buttons_have_distinct_hover_and_pressed_images(self):
        document,game=self.reading_game()
        button=game.view.runtime_nodes()[-1]['ui_buttons'][0]
        renderer=Renderer()
        images=[renderer.button_image(document,button,state) for state in ('normal','hover','pressed')]
        self.assertNotEqual(images[0],images[1])
        self.assertNotEqual(images[0],images[2])
        self.assertNotEqual(images[1],images[2])

    def test_template_buttons_remain_visible_on_timed_and_empty_steps(self):
        document,game=self.reading_game()
        document.doc['ui_templates']['memory']=copy.deepcopy(document.doc['ui_templates']['reading'])
        document.doc['nodes'][1]['ui_template']='memory'
        document.set_text(1,'')
        document.set_node(1,advance='delay',advance_delay=2)
        game=type(game)(document,directory=self.root)
        game.start_at(document.doc['nodes'][1]['id'])
        step=game.view.runtime_nodes()[-1]
        self.assertEqual(step['advance'],'delay')
        self.assertEqual(len(step['ui_buttons']),6)
        self.assertEqual(step['ui_buttons'][0]['hover_color'],'#dcc7a1')
        game.button('reading_settings',{'elapsed':.8})
        self.assertEqual(game.page,'settings')
        game.back()
        self.assertEqual(game.options['start_time'],.8)
        self.assertEqual(game.index,1)

    def test_editor_preview_uses_game_button_bounds_and_shows_press_feedback(self):
        from parchment.preview import PreviewCanvas
        document,game=self.reading_game()
        canvas=PreviewCanvas(show_reading_toolbar=True)
        self.addCleanup(canvas.close)
        canvas.resize(800,450)
        canvas.set_document(document,0,animate=False)
        canvas.show()
        self.app.processEvents()
        button=game.view.runtime_nodes()[-1]['ui_buttons'][0]
        bounds=QRect(round(button['x']*800),round(button['y']*450),round(button['w']*800),round(button['h']*450))
        point=bounds.center()
        image=lambda:canvas.grab().toImage().copy(bounds)
        normal=image()
        self.assertTrue(canvas.reading_preview[button['id']].contains(canvas.stage_point(point)))
        before=copy.deepcopy(document.doc)
        QTest.mouseMove(canvas,point)
        hover=image()
        self.assertNotEqual(normal,hover)
        QTest.mousePress(canvas,Qt.LeftButton,pos=point)
        self.assertNotEqual(hover,image())
        QTest.mouseRelease(canvas,Qt.LeftButton,pos=point)
        self.assertEqual(hover,image())
        self.assertEqual(before,document.doc)
        self.assertEqual(canvas.index,0)

    def test_reading_toolbar_reuses_pages_and_resumes_the_same_line(self):
        document,game=self.reading_game()
        buttons=game.view.runtime_nodes()[-1]['ui_buttons']
        self.assertEqual([b['text'] for b in buttons],['回看','自动','快进','存档','读档','设置'])
        self.assertTrue(buttons[2]['disabled'])
        body=game.view.state(0)['dialogue']
        self.assertTrue(all(b['y']>=body['y']+body['h'] and b['y']+b['h']<=1 for b in buttons))
        self.assertAlmostEqual((buttons[0]['x']+buttons[-1]['x']+buttons[-1]['w'])/2,body['x']+body['w']/2)
        gaps=[right['x']-left['x']-left['w'] for left,right in zip(buttons,buttons[1:])]
        self.assertAlmostEqual(min(gaps),max(gaps))
        self.assertEqual([b['id'] for b in document.runtime_nodes()[0]['ui_buttons']],[b['id'] for b in buttons])
        self.assertFalse(any(b.get('disabled') for b in document.runtime_nodes()[0]['ui_buttons']))
        for role in ('save','load','settings'):
            game.button('reading_'+role,dict(elapsed=2.1,revealed=True))
            self.assertEqual(game.page,role)
            game.back()
            self.assertEqual((game.page,game.index),('',0))
            self.assertEqual(game.options['start_time'],2.1)

    def test_reading_log_uses_completed_dialogue_and_returns_to_the_current_line(self):
        _,game=self.reading_game()
        game.next()
        game.button('reading_log',dict(elapsed=.4,revealed=False))
        self.assertEqual(game.page,'log')
        self.assertTrue(game.view.state(0)['dialogue']['visible'])
        self.assertIn('第一句对白',game.view.state(0)['dialogue']['text'])
        self.assertNotIn('第二句对白',game.view.state(0)['dialogue']['text'])
        game.back()
        self.assertEqual((game.page,game.index),('',1))
        self.assertEqual(game.options['start_time'],.4)

    def test_fast_forward_uses_saved_read_history_and_stops_at_unread_dialogue(self):
        from parchment.game_session import GameSession
        document,game=self.reading_game()
        game.next()
        game.next()
        replay=GameSession(document,directory=self.root)
        replay.start_at(document.doc['nodes'][0]['id'])
        replay.button('reading_skip',{})
        self.assertEqual(replay.options['reading_mode'],'skip')
        replay.next()
        self.assertEqual(replay.options['reading_mode'],'skip')
        replay.next()
        self.assertEqual(replay.index,2)
        self.assertEqual(replay.options.get('reading_mode',''),'')
        self.assertTrue(next(b for b in replay.view.runtime_nodes()[-1]['ui_buttons'] if b['id']=='reading_skip')['disabled'])

    def test_fast_forward_stops_when_entering_an_authored_performance(self):
        from parchment.game_session import GameSession
        document,game=self.reading_game()
        game.next()
        game.next()
        document.doc['nodes'][1]['ui_template']=''
        replay=GameSession(document,directory=self.root)
        replay.start_at(document.doc['nodes'][0]['id'])
        replay.button('reading_skip',{})
        self.assertEqual(replay.options['reading_mode'],'skip')
        replay.next()
        self.assertEqual(replay.index,1)
        self.assertEqual(replay.options['reading_mode'],'')
        self.assertFalse(replay.view.runtime_nodes()[-1]['ui_buttons'])

    def test_auto_advance_waits_for_the_dialogue_audio_and_can_be_cancelled(self):
        from unittest.mock import patch
        _,game=self.reading_game()
        game.button('reading_auto',{})
        self.assertEqual(game.options['reading_mode'],'auto')
        with patch.object(game,'voice_pending',return_value=True):
            game.command('auto_next',{'elapsed':3,'revealed':True})
            self.assertEqual(game.index,0)
            self.assertTrue(game.auto_timer.isActive())
        game.button('reading_auto',{'elapsed':3,'revealed':True})
        self.assertFalse(game.auto_timer.isActive())
        game.command('auto_next',{})
        self.assertEqual(game.index,0)
        game.button('reading_auto',{})
        game.command('auto_next',{'elapsed':3,'revealed':True})
        self.assertEqual(game.index,1)

    def test_old_story_export_is_unchanged_when_game_pages_are_added(self):
        from parchment.game_pages import default_pages
        d=Document.new();d.set_text(0,'旧工程对白');before=core.export_rpy(d.doc)
        d.doc.setdefault('ui_templates',{}).update(default_pages());d.doc['game_ui']=dict(id='fixture',pages={k:k for k in default_pages()},gallery=[])
        self.assertEqual(core.export_rpy(d.doc),before)
    def test_gallery_never_exposes_locked_image_and_unlocks_on_entering_story(self):
        from parchment.game_pages import page_document,default_pages
        from parchment.game_state import GameState
        d=Document.new();d.doc['ui_templates']=default_pages();d.doc['game_ui']=dict(id='fixture',pages={k:k for k in default_pages()},gallery=[dict(id='cg',asset='secret.png',title='记忆',unlock=d.doc['nodes'][0]['id'])])
        state=GameState(d,self.root);page=page_document(d,'gallery',state)
        button=next(b for b in page.runtime_nodes()[0]['ui_buttons'] if b['id']=='cg_cg')
        self.assertTrue(button['disabled']);self.assertEqual(button['asset'],'')
        state.enter(0);page=page_document(d,'gallery',state)
        button=next(b for b in page.runtime_nodes()[0]['ui_buttons'] if b['id']=='cg_cg')
        self.assertFalse(button['disabled']);self.assertEqual(button['asset'],'secret.png')
    def test_template_page_edit_preserves_story_and_undoes_page_binding(self):
        from parchment.templates import TemplateEditor
        from parchment.game_pages import default_pages
        d=Document.new();d.doc['ui_templates']=default_pages();before=copy.deepcopy(d.doc['nodes'])
        editor=TemplateEditor(d);editor.key='main_menu';editor.refresh();editor.role.setCurrentIndex(editor.role.findData('main_menu'))
        self.assertEqual(d.doc['game_ui']['pages']['main_menu'],'main_menu');self.assertFalse(editor.apply_button.isEnabled())
        editor.render();self.assertEqual(d.doc['nodes'],before);self.assertEqual(editor.canvas.document.state(0)['dialogue']['text'],'')
        editor.select_component('new_game');editor.property('vertical',True)
        self.assertTrue(d.doc['ui_templates']['main_menu']['components'][1]['vertical'])
        d.undo();self.assertFalse(d.doc['ui_templates']['main_menu']['components'][1]['vertical'])
        d.undo();self.assertFalse(d.doc.get('game_ui'))
        editor.timer.stop();editor.canvas.shutdown();editor.close()

    def test_overwriting_manual_save_requires_confirmation(self):
        from parchment.game_session import GameSession
        d=Document.new();d.insert_step(0);game=GameSession(d,directory=self.root)
        game.activate('new_game');game.pause({'elapsed':1});game.activate('save');game.button('slot_1')
        before=(self.root/'slot_1.json').read_bytes();game.activate('continue');game.next();game.pause({'elapsed':2});game.activate('save');game.button('slot_1')
        self.assertEqual((self.root/'slot_1.json').read_bytes(),before)
        self.assertEqual(game.selected,'1');game.button('confirm_save')
        self.assertEqual(game.state.read('1')['position']['node'],d.doc['nodes'][1]['id'])
    def test_game_page_binding_prevents_accidental_story_application(self):
        from parchment.game_pages import default_pages
        d=Document.new();d.doc['ui_templates']=default_pages();d.doc['game_ui']=dict(pages={'main_menu':'main_menu'},start=d.doc['nodes'][0]['id'])
        with self.assertRaises(ValueError):d.apply_ui_template('main_menu',0)
        with self.assertRaises(ValueError):d.delete_steps([0])

if __name__=='__main__':unittest.main()
