import copy
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'desktop'))
from parchment.document import Document
import hs_core as core
import hs_templates as ui


class TemplateTests(unittest.TestCase):
    def project(self):
        d=Document.new(); d.set_text(0,'保留的正文'); d.set_speaker(0,'说话人')
        d.insert_step(0); d.set_text(1,'第二步')
        templates=ui.presets()
        d.doc['ui_templates']=templates
        for n in d.doc['nodes']: n['ui_template']='reading'
        d._changed()
        return d

    def test_shared_template_updates_layout_without_rewriting_content(self):
        d=self.project(); original=copy.deepcopy(d.doc['nodes'])
        body=next(c for c in d.doc['ui_templates']['reading']['components'] if c['kind']=='body')
        body.update(x=.55,y=.2,w=.4,h=.6); d._changed()
        for i in range(2): self.assertEqual(d.state(i)['dialogue']['x'],.55)
        self.assertEqual(d.doc['nodes'],original)
        self.assertEqual(d.state(0)['dialogue']['text'],'保留的正文')
        self.assertEqual(d.state(1)['dialogue']['text'],'第二步')

    def test_template_controls_available_features_and_preserves_hidden_data(self):
        d=self.project(); d.doc['nodes'][0]['ui_template']='menu'; d._changed()
        self.assertFalse(d.state(0)['scene']['visible'])
        self.assertFalse(d.state(0)['dialogue']['visible'])
        self.assertEqual(d.runtime_nodes()[0]['advance'],'button')
        self.assertEqual(d.text(0),'保留的正文')
        d.set_node(0,ui_template='reading')
        self.assertTrue(d.state(0)['scene']['visible'])
        self.assertEqual(d.state(0)['dialogue']['text'],'保留的正文')

    def test_name_body_and_decoration_are_independent_components(self):
        d=self.project(); t=d.doc['ui_templates']['reading']
        name=next(c for c in t['components'] if c['kind']=='speaker'); name.update(x=.7,y=.1)
        d._changed(); s=d.state(0)
        self.assertEqual(s[ui.target(name)]['text'],'说话人')
        self.assertEqual(s[ui.target(name)]['x'],.7)
        self.assertFalse(s['dialogue']['name_visible'])
        self.assertTrue(any(obj.get('decoration_enabled') for key,obj in s.items() if not key.startswith('_')))

    def test_voiceover_fades_without_replacing_or_fading_the_dialogue(self):
        from parchment.motion import motions_at,preview_pose
        d=self.project(); target='image_text:ui_voiceover'
        c=ui.component('text',id='voiceover',fields=['text','animation'],align='center')
        d.doc['ui_templates']['reading']['components'].append(c)
        d.set_patch(0,target,dict(text='现实画外音'))
        d.set_node(0,animations=[core.stage.new_animation(target,effect='fade_in',duration=2)])
        self.assertEqual(core.validate(d.doc),[])
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'project.json'; d.save(path); d=Document.open(path)
        motions=motions_at(d,0); state=d.state(0)
        self.assertNotIn('dialogue',motions)
        self.assertEqual([preview_pose(state[target],motions[target],t,(1600,900))['alpha'] for t in (0,1,2)],[0,.5,1])
        self.assertEqual(state['dialogue']['text'],'保留的正文')
        self.assertEqual(d.state(1)['dialogue']['text'],'第二步')
        self.assertEqual(d.state(1)[target]['text'],'现实画外音')
        self.assertIn('fade_in',core.export_rpy(d.doc))
        d.doc['ui_templates']['reading']['components'][-1]['fields']=['text']; d._changed()
        self.assertEqual(d.runtime_nodes()[0]['animations'],[])

    def test_save_reopen_export_and_legacy_compatibility(self):
        d=self.project(); d.doc['nodes'][0]['ui_template']='menu'
        button=next(c for c in d.doc['ui_templates']['menu']['components'] if c['kind']=='button' and c['action']=='jump')
        d.doc['nodes'][0]['ui_values']={button['id']:dict(destination=d.doc['nodes'][1]['id'])}; d._changed()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'project.json'; d.save(path)
            reopened=Document.open(path)
            self.assertEqual(reopened.state(1),d.state(1))
            output=core.export_rpy(reopened.doc)
            self.assertIn('hs_ui_buttons',output)
            self.assertIn('label .ui_'+d.doc['nodes'][1]['id']+':',output)
        legacy=Document.new()
        self.assertEqual(legacy.runtime_nodes(),legacy.doc['nodes'])
        self.assertEqual(core.validate(legacy.doc),[])

    def test_invalid_references_and_template_assets_are_reported(self):
        d=self.project(); d.doc['nodes'][0]['ui_template']='missing'
        self.assertTrue(any('模板' in x for x in core.validate(d.doc)))
        d.doc['nodes'][0]['ui_template']='reading'
        d.doc['ui_templates']['reading']['components'][0]['w']=0
        self.assertTrue(any('尺寸' in x for x in core.validate(d.doc)))

    def test_template_layout_does_not_restart_loop_on_every_step(self):
        d=self.project(); d.set_node(0,animations=[core.stage.new_animation('scene.image',effect='border_shake',loop=True)])
        nodes=d.runtime_nodes()
        self.assertNotIn('x',nodes[1]['changes'].get('scene.image',{}))
        from parchment.motion import motions_at
        self.assertEqual(motions_at(d,1)['scene.image'][0]['effect'],'border_shake')

    def test_editing_late_step_reuses_unchanged_template_results(self):
        from unittest.mock import patch
        d=self.project()
        for i in range(80): d.doc['nodes'].append(core.new_node('step',ui_template='reading'))
        d._changed(); d.state(81)
        with patch.object(ui,'compose',wraps=ui.compose) as compose:
            d.set_text(81,'新的文字'); self.assertEqual(d.state(81)['dialogue']['text'],'新的文字')
            self.assertEqual(compose.call_count,1)

    def test_fixed_parameters_are_enforced_and_open_parameters_inherit(self):
        d=self.project(); t=d.doc['ui_templates']['reading']
        body=next(c for c in t['components'] if c['kind']=='body')
        scene=next(c for c in t['components'] if c['kind']=='stage')
        body['fields']=['text']; body.update(align='center',x=.4)
        scene['fields']=['asset']; scene.update(stage_face=2,stage_form='triptych')
        d.set_patch(0,'dialogue',dict(align='right',x=.9))
        d.set_patch(0,'scene',dict(stage_face=1,stage_form='depth_center'))
        self.assertEqual(d.state(0)['dialogue']['x'],.4); self.assertEqual(d.state(0)['dialogue']['align'],'center')
        self.assertEqual(d.state(0)['scene']['stage_face'],2); self.assertEqual(d.state(0)['scene']['stage_form'],'triptych')
        body['fields'].append('align'); d._changed()
        self.assertEqual(d.state(1)['dialogue']['align'],'right')

    def test_button_destination_survives_reordering_and_prevents_dangling_reference(self):
        d=self.project(); destination=d.doc['nodes'][1]['id']
        d.set_ui_value(0,'start','destination',destination); d.move_step(1,0)
        self.assertEqual(ui.route(dict(action='jump',destination=destination),d.doc['nodes'],1,[]),0)
        before=copy.deepcopy(d.doc)
        with self.assertRaisesRegex(ValueError,'跳转目标'): d.delete_steps([0])
        self.assertEqual(d.doc,before)

    def test_four_faces_keep_content_when_a_template_moves_the_stage(self):
        d=self.project(); d.set_patch(0,'scene',dict(stage_form='triptych'))
        d.set_patch(0,'scene.image',dict(asset='red.png',visible=True))
        d.set_patch(1,'scene',dict(stage_face=1,stage_form='depth_center')); d.set_patch(1,'scene.image',dict(asset='blue.png',visible=True))
        d.insert_step(1); d.set_patch(2,'scene',dict(stage_face=0))
        c=next(c for c in d.doc['ui_templates']['reading']['components'] if c['kind']=='stage'); c['x']=.1; d._changed()
        self.assertEqual(d.state(2)['scene.image']['asset'],'red.png')
        self.assertEqual(d.state(2)['scene']['stage_form'],'triptych')
        self.assertEqual(d.state(2)['scene']['x'],.1)

    def test_open_fields_use_template_defaults_until_explicitly_overridden(self):
        doc=core.new_project(); doc['nodes']=[core.new_node('step'),core.new_node('step')]
        doc['ui_templates']=ui.presets()
        for n in doc['nodes']: n['ui_template']='reading'
        parts={c['kind']:c for c in doc['ui_templates']['reading']['components']}
        parts['stage'].update(stage_face=2,stage_form='triptych',fit='contain')
        parts['body'].update(typewriter=True,text_speed=12)
        parts['decoration'].update(decoration_mode='heartbeat',decoration_value=100)
        d=Document(doc); state=d.state(0)
        self.assertEqual(state['scene']['stage_face'],2)
        self.assertEqual(state['scene']['stage_form'],'triptych')
        self.assertEqual(state['scene.image']['fit'],'contain')
        self.assertTrue(state['dialogue']['typewriter'])
        self.assertEqual(state['dialogue']['text_speed'],12)
        self.assertEqual(state[ui.target(parts['decoration'])]['decoration_value'],100)
        d.set_patch(0,'dialogue',dict(typewriter=False,decoration_value=20))
        self.assertFalse(d.state(1)['dialogue']['typewriter'])
        self.assertEqual(d.state(1)[ui.target(parts['decoration'])]['decoration_value'],20)

    def test_template_audio_permission_covers_legacy_and_step_cues(self):
        d=self.project(); d.doc['ui_templates']['reading']['audio']=False
        d.set_node(0,kind='music',asset='music.ogg',audio=[core.stage.new_audio(asset='sound.ogg')])
        self.assertEqual(d.runtime_nodes()[0]['kind'],'step')
        self.assertEqual(d.runtime_nodes()[0]['audio'],[])
        self.assertEqual(d.state(1)['_audio'],{})


if __name__=='__main__': unittest.main()
