import copy, importlib, os, sys, tempfile, unittest
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'desktop'))
from parchment.document import Document
import hs_core as core


def fixture():
    nodes=[core.new_node('step',chapter='开场' if i<2 else '调查',changes={'dialogue':dict(text=t,visible=True)}) for i,t in enumerate(['起点','选择之前','房间','庭院','汇合'])]
    nodes[0]['changes']['scene.image']={'asset':'base.png'}
    nodes[2]['changes']['scene.image']={'asset':'room.png'}
    nodes[3]['changes']['actor:visitor']={'visible':True,'asset':'visitor.png','added':True}
    return Document(dict(version=2,title='测试',nodes=nodes))


class FlowModelTests(unittest.TestCase):
    def model(self):
        self.assertTrue((ROOT/'game/hermann_studio/hs_flow.py').exists(),'尚未实现共享分组与流程模型')
        return importlib.import_module('hs_flow')
    def test_opening_flow_preserves_content_and_legacy_export(self):
        flow=self.model();d=fixture();before=copy.deepcopy(d.doc);export=core.export_rpy(d.doc)
        graph=flow.get(d.doc)
        self.assertEqual([g['name'] for g in graph['groups']],['开场','调查'])
        self.assertEqual(d.doc,before);self.assertFalse(d.dirty)
        d.edit_flow('rename',graph['groups'][0]['id'],'序幕')
        self.assertEqual(d.doc['nodes'],before['nodes']);self.assertEqual(core.export_rpy(d.doc),export)
        d.undo();self.assertEqual(d.doc,before)
    def test_nested_group_move_and_dissolve_preserve_routes(self):
        f=self.model();d=fixture();g=f.get(d.doc);first=g['groups'][0]['id'];second=g['groups'][1]['id']
        group=d.edit_flow('group','故事线','', [first,second]);edges=copy.deepcopy(d.doc['flow']['edges'])
        self.assertEqual(f.parent(d.doc['flow'],first),group)
        with self.assertRaises(ValueError):d.edit_flow('move',[group],first)
        d.edit_flow('rename',group,'主线');self.assertEqual(f.path(d.doc['flow'],first),'主线 / 开场')
        d.edit_flow('dissolve',group)
        self.assertEqual(f.parent(d.doc['flow'],first),'');self.assertEqual(d.doc['flow']['edges'],edges)
    def test_split_insert_delete_undo_and_roundtrip_keep_step_ownership(self):
        f=self.model();d=fixture();original=[n['id'] for n in d.doc['nodes']]
        block=f.owner(f.get(d.doc),original[2]);tail=d.edit_flow('split',original[3])
        self.assertEqual(f.node(d.doc['flow'],tail)['steps'],original[3:])
        index=d.insert_step(2);new=d.doc['nodes'][index]['id']
        self.assertEqual(f.node(d.doc['flow'],block)['steps'],[original[2],new])
        d.delete_steps([index]);self.assertNotIn(new,str(d.doc['flow']))
        d.undo();self.assertEqual(f.owner(d.doc['flow'],new),block)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'project.parchment';d.save(path);loaded=Document.open(path)
            self.assertEqual(loaded.doc['flow'],d.doc['flow']);self.assertEqual(f.validate(loaded.doc),[])
    def test_group_only_does_not_change_editor_states_or_start_step(self):
        f=self.model();d=fixture();d.doc['game_ui']=dict(start=d.doc['nodes'][1]['id'])
        before=[copy.deepcopy(d.state(i)) for i in range(5)]
        d.edit_flow('group','主线','',[g['id'] for g in d.flow()['groups']])
        self.assertEqual([d.state(i) for i in range(5)],before)
        from parchment.game_session import GameSession
        with tempfile.TemporaryDirectory() as tmp:
            game=GameSession(d,directory=tmp);game.activate('new_game');self.assertEqual(game.index,1)

    def test_template_start_and_group_scope_use_shared_flow(self):
        f=self.model();d=fixture();start=d.doc['nodes'][3]['id'];d.edit_flow('group','容器','',[])
        d.doc['game_ui']=dict(start=start);d._changed()
        entry=f.node(d.flow(),f.target(d.flow(),'entry'));self.assertEqual(entry['steps'][0],start)
        group=d.edit_flow('group','只应用这里','',[]);d.edit_flow('steps',[start],group)
        d.ensure_templates();d.apply_ui_template('reading',3,scope='chapter')
        self.assertEqual([i for i,n in enumerate(d.doc['nodes']) if n.get('ui_template')=='reading'],[3])
    def test_choice_disconnect_and_repeated_labels_keep_port_identity(self):
        f=self.model();d=fixture();choice=d.edit_flow('add','choice','选择','')
        first=f.owner(d.flow(),d.doc['nodes'][0]['id']);d.edit_flow('connect',choice,'option1',first)
        d.edit_flow('options',choice,[dict(id='option1',text='同名'),dict(id='option2',text='同名')])
        self.assertEqual(f.target(d.flow(),choice,'option1'),first);self.assertIsNone(f.target(d.flow(),choice,'option2'))
        d.edit_flow('connect',choice,'option1',None);self.assertIsNone(f.target(d.flow(),choice,'option1'))

    def test_removing_all_steps_retains_a_connected_empty_story(self):
        f=self.model();d=fixture();d.edit_flow('group','空组','',[]);d.delete_steps(list(range(5)))
        self.assertEqual(len(d.doc['nodes']),1)
        self.assertEqual(f.target(d.flow(),'entry'),f.owner(d.flow(),d.doc['nodes'][0]['id']))

    def test_immediate_story_cycle_is_rejected(self):
        f=self.model();d=fixture()
        for i in range(5):d.set_node(i,advance='immediate')
        first=f.owner(d.flow(),d.doc['nodes'][0]['id'])
        with self.assertRaises(ValueError):d.edit_flow('connect',first,'next',first)

    def test_connect_rejects_wrong_port_and_control_cycle(self):
        f=self.model();d=fixture();a=d.edit_flow('add','merge','汇合','');b=d.edit_flow('add','merge','另一汇合','')
        d.edit_flow('connect',a,'next',b);before=copy.deepcopy(d.doc)
        with self.assertRaises(ValueError):d.edit_flow('connect',b,'next',a)
        self.assertEqual(d.doc,before)
        with self.assertRaises(ValueError):d.edit_flow('connect',a,'missing',b)
    def test_group_only_export_compatible_but_branch_export_not_silently_flattened(self):
        f=self.model();d=fixture();d.edit_flow('group','嵌套','',[]);core.export_rpy(d.doc)
        d.edit_flow('add','choice','选择','')
        with self.assertRaisesRegex(ValueError,'分支|流程'):core.export_rpy(d.doc)


class FlowSessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app=QApplication.instance() or QApplication([])
    def branch(self):
        self.assertTrue(hasattr(Document,'edit_flow'),'尚未实现流程编辑')
        import hs_flow as f
        d=fixture();ids=[n['id'] for n in d.doc['nodes']]
        d.edit_flow('split',ids[1]);d.edit_flow('split',ids[3]);d.edit_flow('split',ids[4])
        graph=d.doc['flow'];before=f.owner(graph,ids[1]);a=f.owner(graph,ids[2]);b=f.owner(graph,ids[3]);after=f.owner(graph,ids[4])
        choice=d.edit_flow('add','choice','去哪调查？',f.parent(graph,before));merge=d.edit_flow('add','merge','汇合',f.parent(graph,after))
        d.edit_flow('connect',before,'next',choice);d.edit_flow('connect',choice,'option1',a);d.edit_flow('connect',choice,'option2',b)
        d.edit_flow('connect',a,'next',merge);d.edit_flow('connect',b,'next',merge);d.edit_flow('connect',merge,'next',after)
        return d,choice
    def test_choice_blocks_continue_and_merge_only_inherits_chosen_route(self):
        from parchment.game_session import GameSession
        for option,asset,actor in [('option1','room.png',False),('option2','base.png',True)]:
            with self.subTest(option=option),tempfile.TemporaryDirectory() as tmp:
                d,choice=self.branch();before=copy.deepcopy(d.doc);s=GameSession(d,directory=tmp)
                s.activate('new_game');s.next();s.next();self.assertEqual(s.pending_choice,choice)
                s.next();self.assertEqual(s.index,1)
                s.choose(option);s.next();self.assertEqual(s.index,4)
                state=s.view.state(s.view_index)
                self.assertEqual(state['scene.image']['asset'],asset);self.assertEqual('actor:visitor' in state,actor)
                self.assertEqual(d.doc,before)
    def test_save_load_at_choice_and_after_merge_preserves_route(self):
        from parchment.game_session import GameSession
        with tempfile.TemporaryDirectory() as tmp:
            d,choice=self.branch();s=GameSession(d,directory=tmp);s.activate('new_game');s.next();s.next();s.pause({'elapsed':2,'revealed':True});s.state.save('1')
            restored=GameSession(d,directory=tmp);restored.restore_position(restored.state.load('1'))
            self.assertEqual(restored.pending_choice,choice)
            restored.choose('option2');restored.next();restored.state.save('2')
            again=GameSession(d,directory=tmp);again.restore_position(again.state.load('2'))
            self.assertEqual(again.index,4);self.assertEqual(again.view.state(again.view_index)['scene.image']['asset'],'base.png')
            self.assertIn('actor:visitor',again.view.state(again.view_index))
    def test_editor_preview_of_second_branch_excludes_first_branch(self):
        d,_=self.branch()
        self.assertEqual(d.state(3)['scene.image']['asset'],'base.png')
        self.assertIn('actor:visitor',d.state(3))
    def test_page_return_preserves_pending_choice(self):
        from parchment.game_session import GameSession
        with tempfile.TemporaryDirectory() as tmp:
            d,choice=self.branch();s=GameSession(d,directory=tmp);s.activate('new_game');s.next();s.next()
            s.pause({'elapsed':1});s.activate('settings');s.back();s.activate('continue')
            self.assertEqual(s.pending_choice,choice);self.assertEqual(s.view.runtime_nodes(s.view_index)[s.view_index]['advance'],'button')
            s.button('flow_option2');self.assertEqual(s.index,3)

    def test_disconnected_menu_port_does_not_fall_back_to_old_action(self):
        from parchment.game_session import GameSession
        d=fixture();d.edit_flow('connect','page:main_menu','gallery',None)
        with tempfile.TemporaryDirectory() as tmp:
            s=GameSession(d,directory=tmp);errors=[];s.error.connect(errors.append);s.start();s.button('gallery')
            self.assertEqual(s.page,'main_menu');self.assertTrue(errors)

    def test_template_next_button_follows_branch_merge(self):
        from parchment.game_session import GameSession
        d,choice=self.branch();d.ensure_templates()
        d.doc['ui_templates']['reading']['components'].append(core.templates.component('button',id='continue',text='继续',action='next'))
        d.apply_ui_template('reading',0,scope='project')
        with tempfile.TemporaryDirectory() as tmp:
            s=GameSession(d,directory=tmp);s.activate('new_game');s.next();s.next();s.choose('option1');s.button('continue')
            self.assertEqual(s.index,4)
    def test_unconnected_merge_after_choice_keeps_choice_available(self):
        from parchment.game_session import GameSession
        d,choice=self.branch();merge=d.edit_flow('add','merge','未完成','');d.edit_flow('connect',choice,'option1',merge)
        with tempfile.TemporaryDirectory() as tmp:
            s=GameSession(d,directory=tmp);s.activate('new_game');s.next();s.next()
            with self.assertRaises(ValueError):s.choose('option1')
            self.assertEqual(s.pending_choice,choice);s.choose('option2');self.assertEqual(s.index,3)
    def test_preview_origin_and_script_values_follow_same_route(self):
        from parchment.scripts import bindings
        d,_=self.branch();d.ensure_templates();d.apply_ui_template('reading',0,scope='project')
        d.doc['ui_templates']['reading']['scripts']=[dict(id='tone',path='scripts/tone.gd',parameters={'amount':1},exposed=['amount'])]
        d.doc['nodes'][2]['script_values']={'tone':{'amount':5}};d._changed()
        self.assertEqual(d.origin(3,'scene.image','asset'),0)
        self.assertEqual(bindings(d,3)[0]['parameters']['amount'],1)

    def test_regrouping_saved_step_does_not_invalidate_save(self):
        from parchment.game_session import GameSession
        d=fixture()
        with tempfile.TemporaryDirectory() as tmp:
            s=GameSession(d,directory=tmp);s.activate('new_game');s.next();s.next();s.next();s.state.save('1')
            step=d.doc['nodes'][3]['id'];d.edit_flow('group_steps','新位置','',[],[step])
            restored=GameSession(d,directory=tmp);restored.restore_position(restored.state.load('1'))
            self.assertEqual(restored.index,3);restored.next();self.assertEqual(restored.index,4)
    def test_menu_story_target_starts_without_previous_playthrough_state(self):
        from parchment.game_session import GameSession
        import hs_flow as f
        d,choice=self.branch();d.edit_flow('connect','page:main_menu','new_game',f.owner(d.flow(),d.doc['nodes'][0]['id']))
        with tempfile.TemporaryDirectory() as tmp:
            s=GameSession(d,directory=tmp);s.activate('new_game');s.next();s.next();s.choose('option2');s.next();s.activate('main_menu');s.button('new_game')
            self.assertEqual(s.index,0);self.assertEqual(len(s.trail),1);self.assertNotIn('actor:visitor',s.view.state(s.view_index))

    def test_page_edge_uses_stable_button_id_without_changing_template(self):
        from parchment.game_session import GameSession
        from parchment.game_pages import default_pages
        self.assertTrue(hasattr(Document,'edit_flow'),'尚未实现流程编辑')
        d=fixture();d.doc['ui_templates']=default_pages();d.doc['game_ui']=dict(pages={k:k for k in default_pages()})
        templates=copy.deepcopy(d.doc['ui_templates']);d.edit_flow('connect','page:main_menu','gallery','page:settings')
        with tempfile.TemporaryDirectory() as tmp:
            s=GameSession(d,directory=tmp);s.start();s.button('gallery');self.assertEqual(s.page,'settings')
        self.assertEqual(d.doc['ui_templates'],templates)

if __name__=='__main__':unittest.main()
