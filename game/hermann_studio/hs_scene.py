"""Three-part stage state. Shared by authoring, preview and exported playback."""
import copy
import math
import os
import re
import hs_characters as characters
import hs_parchment as parchment
import hs_decoration as decoration
import hs_curtain as curtain

FONT = 'hermann_studio/SourceHanSansSC-Regular.otf'
ADVANCE = {'immediate': '立即继续', 'click': '等待点击', 'delay': '延时继续', 'complete': '本节点演出完成后'}
ADVANCE['button']='等待按钮'
ANIMATIONS = {'move': '构图过渡', 'fade_in': '淡入', 'fade_out': '淡出',
              'slide_in': '滑入', 'slide_out': '滑出', 'zoom_in': '缩放出现', 'zoom_out': '缩放退出',
              'shake': '整体抖动', 'float': '轻微浮动', 'breathe': '呼吸缩放',
              'flicker': '闪烁', 'blink': '眨眼', 'blur': '模糊', 'border_shake': '边框抖动',
              'boil': '手绘边线', 'scroll_left': '向左循环滚动', 'stop': '停止此对象效果'}
ANIMATIONS.update(film_grain='胶片颗粒',film_dust='胶片划痕与灰尘')
ANIMATIONS.update(curtain.EFFECTS)
EASINGS = {'linear': '匀速', 'smooth': '缓入缓出', 'in': '缓入', 'out': '缓出'}
GEOMETRY = ('x', 'y', 'w', 'h', 'zoom', 'rotate', 'alpha', 'image_zoom', 'image_x', 'image_y')
OBJECT_NUMBERS = {'x': (-2, 2), 'y': (-2, 2), 'w': (.01, 3), 'h': (.01, 3),
                  'anchor_x': (0, 1), 'anchor_y': (0, 1), 'zoom': (.05, 5), 'rotate': (-360, 360),
                  'alpha': (0, 1), 'image_zoom': (.05, 5), 'image_x': (0, 1), 'image_y': (0, 1),
                  'size': (8, 160), 'line_spacing': (0, 80), 'paragraph_spacing': (0, 120),
                  'padding': (0, 160), 'border_width': (0, 20), 'z': (-float('inf'), float('inf')),
                  'frame_left': (0, 512), 'frame_top': (0, 512), 'frame_right': (0, 512), 'frame_bottom': (0, 512),
                  'text_speed': (1, 200), 'text_strength': (0, 20)}
BOOLS = ('added', 'visible', 'mirror', 'box', 'border', 'name_visible', 'portrait_visible', 'typewriter', 'text_shake')
TEXTS = ('asset', 'text', 'speaker', 'portrait', 'font', 'label', 'frame')
TEXTS += characters.SELECTION + ('head_asset',)
OBJECT_NUMBERS.update(characters.NUMBERS)
COLORS = ('color', 'background', 'border_color')
DIALOGUE_DEFAULTS = dict(dialogue_style='classic', portrait_side='left', portrait_size=240,
    portrait_gap=16, portrait_fit='cover', portrait_zoom=1.0, portrait_x=.5, portrait_y=.5,
    portrait_frame='', portrait_frame_slice=16,
    portrait_frame_alpha=1.0, frame_alpha=1.0, tape_asset='', tape_alpha=.4, tape_size=80,
    tape_x=0, tape_y=0, name_side='right', name_align='left', name_size=28, name_font='', name_color='#ffffff',
    nameplate_asset='', nameplate_slice=8, nameplate_alpha=1.0,
    clip_asset='', clip_alpha=1.0, clip_size=48, clip_x=0, clip_y=0)
DIALOGUE_ASSETS = ('portrait_frame', 'tape_asset', 'nameplate_asset', 'clip_asset', 'name_font')
TEXTS += DIALOGUE_ASSETS
COLORS += ('name_color',)
OBJECT_NUMBERS.update({key: (0, 1) for key in ('frame_alpha', 'portrait_frame_alpha', 'tape_alpha', 'nameplate_alpha', 'clip_alpha')})
OBJECT_NUMBERS.update({key: (0, 512) for key in ('portrait_frame_slice', 'nameplate_slice', 'portrait_gap')})
OBJECT_NUMBERS.update({key: (8, 600) for key in ('portrait_size', 'tape_size', 'clip_size')})
OBJECT_NUMBERS.update({key: (-300, 300) for key in ('tape_x', 'tape_y', 'clip_x', 'clip_y')})
OBJECT_NUMBERS['name_size'] = (8, 160)
OBJECT_NUMBERS.update(portrait_zoom=(.1, 10), portrait_x=(0, 1), portrait_y=(0, 1))
OBJECT_NUMBERS.update(image_duration=(0, 600), image_fade=(0, 10))
PARALLAX_GLOBAL = dict(parallax_enabled=False, parallax_x=40.0, parallax_y=20.0, parallax_smooth=.15)
OBJECT_NUMBERS.update(parallax_x=(0, 500), parallax_y=(0, 500), parallax_smooth=(0, 2), parallax_depth=(.1, 100))
BOOLS += ('parallax_enabled', 'parallax', 'parallax_fill')
BOOLS += ('four_sides', 'reading_ui', 'curtain_closed')
BOOLS += ('decoration_enabled',)
OBJECT_NUMBERS.update(stage_turn_time=(.05, 10))
OBJECT_NUMBERS.update(stage_form_time=(0, 10))
OBJECT_NUMBERS.update(stage_inset=(0,64))
OBJECT_NUMBERS.update(decoration_value=(0, 180))


def dialogue_skin(style):
    if style == 'plain':
        return dict(box=False, border=False, portrait_visible=False, name_visible=False)
    if style == 'classic':
        return dict(dialogue_style='classic', box=True, border=False, frame='assets/ui/dialogue_frame.png',
                    frame_left=48, frame_top=48, frame_right=48, frame_bottom=48, frame_alpha=1.0)
    if style != 'collage': raise ValueError('未知对白外观')
    return dict(DIALOGUE_DEFAULTS, dialogue_style='collage', box=True, border=False,
                frame='assets/ui/collage_frame.png', frame_left=16, frame_top=16, frame_right=16, frame_bottom=16,
                portrait_frame='assets/ui/collage_frame.png', tape_asset='assets/ui/collage_tape.png',
                nameplate_asset='assets/ui/collage_nameplate.png', clip_asset='assets/ui/collage_clip.png')


def dialogue_layout(obj, width, height, name_width=0, name_height=0):
    """Local rectangles shared by native text, editor and runtime composition."""
    width, height = max(1, int(width)), max(1, int(height))
    margin = min(12, width*.03, height*.08) if obj['box'] else 0
    has_name = bool(obj['speaker'].strip() and obj['name_visible'])
    nh = min(name_height or obj['name_size']+16, height*.35) if has_name else 0
    overlap = min(8, nh*.2)
    clip_head = obj['clip_size']*.24 if obj['box'] and obj['clip_asset'] else 0
    top = margin+overlap+clip_head if has_name else margin
    top = min(top, height*.4)
    fh = max(1, height-top-margin)
    side = min(obj['portrait_size'], fh, width*.32) if obj['portrait_visible'] and obj['portrait'] else 0
    gap = min(obj['portrait_gap'], width*.1) if side else 0
    fx = margin+(side+gap if side and obj['portrait_side'] == 'left' else 0)
    fw = max(1, width-2*margin-side-gap)
    portrait = ((margin if obj['portrait_side'] == 'left' else width-margin-side), height-margin-side, side, side) if side else None
    name = None
    if has_name:
        nw = min(name_width or 320, max(1, fw*.6))
        nx = fx+fw-nw if obj['name_side'] == 'right' else fx
        name = (nx, top-overlap, nw, nh)
    pad = min(obj['padding'], fw*.2, fh*.2)
    body_y = max(top+pad, (name[1]+nh+8) if name else 0)
    body_y = min(body_y, height-margin-1)
    return dict(frame=(fx, top, fw, fh), portrait=portrait, name=name,
                body=(fx+pad, body_y, max(1, fw-2*pad), max(1, height-margin-pad-body_y)))


def object_defaults(**values):
    obj = dict(added=False, visible=True, x=0.0, y=0.0, w=1.0, h=1.0, anchor_x=0.0, anchor_y=0.0,
               zoom=1.0, rotate=0.0, alpha=1.0, mirror=False, asset='', text='', speaker='', portrait='',
               font=FONT, label='', size=32, color='#ffffff', background='#000000',
               border_color='#d9e2e4', border_width=2, border=False, box=False, padding=30,
               line_spacing=6, paragraph_spacing=20, align='left', fit='cover', image_zoom=1.0,
               image_x=.5, image_y=.5, name_visible=True, portrait_visible=True,
               typewriter=False, text_speed=35.0, text_shake=False, text_strength=3.0, z=0,
               frame='', frame_left=48, frame_top=48, frame_right=48, frame_bottom=48,
               parent='screen', image_owner='', lifetime='hold', image_duration=2.0, image_fade=0.0)
    obj.update(DIALOGUE_DEFAULTS)
    obj.update(characters.DEFAULTS)
    obj.update(PARALLAX_GLOBAL, parallax=False, parallax_depth=3.0, parallax_fill=False)
    obj.update(parchment.DEFAULTS)
    obj.update(decoration_mode='line', decoration_value=72.0,curtain_closed=False,decoration_enabled=False,stage_inset=0)
    obj.update(values)
    return obj


def initial_state():
    return {'scene': object_defaults(added=True, x=.04, y=.09, w=.92, h=.63, box=True, border=True),
            'scene.image': object_defaults(visible=False, parent='scene', z=10),
            'scene.text': object_defaults(visible=False, parent='scene', padding=60, z=20),
            'dialogue': object_defaults(visible=False, x=.04, y=.76, w=.92, h=.21, box=True, border=True, z=60),
            'cg': object_defaults(visible=False, z=40),
            'memory': object_defaults(visible=False, alpha=.65, z=50),
            'memory.text': object_defaults(visible=False, image_owner='memory', x=.11, y=.1, w=.78, h=.24, box=True, background='#13212bd9', z=70),
            'subtitle': object_defaults(visible=False, x=.12, y=.55, w=.76, h=.17, align='center', z=80),
            '_audio': {}, '_restore': None}


def node_defaults(node, legacy=False):
    kind = node['kind']
    advance = 'click' if kind in ('step', 'say', 'scene_text', 'wait') else 'immediate'
    if legacy:
        advance = 'click' if kind in ('say', 'hide_dialogue') else 'immediate'
    if kind in ('say', 'wait') and number(node['duration'], 0, 60) and node['duration'] > 0:
        advance = 'delay'
    for key, value in dict(legacy=legacy, changes={}, animations=[], advance=advance,
                           advance_delay=node['duration'], delay_anchor='text' if kind in ('say', 'scene_text') else 'start',
                           clear_scene=legacy, breakpoint=False, allow_click=False, preset='', text_action='replace',
                           lifetime='timed', audio=[], reset_visuals=False, memory_action='').items():
        node.setdefault(key, value)


def new_animation(target='scene', **values):
    anim = dict(target=target, effect='move', duration=1.0, delay=0.0, amount=8.0,
                frequency=8.0, loop=False, easing='smooth')
    if values.get('effect') == 'scroll_left':
        anim.update(duration=8.0, loop=True, easing='linear')
    if values.get('effect') == 'blink': anim.update(duration=.6,hold=.1)
    if values.get('effect') in ('film_grain','film_dust'): anim.update(duration=1.6,frequency=16,amount=100,loop=True)
    if values.get('effect') in tuple(curtain.EFFECTS): anim['duration']=curtain.DURATIONS[values['effect']]
    anim.update(values)
    return anim


def film_pose(effect,elapsed,duration,frequency):
    """Discrete grain exposures and sparse, uneven dust pulses; no brightness flicker."""
    time=max(0,elapsed)
    frame=int(time*frequency) if effect=='film_grain' else int(time/duration)
    seed=(frame*frame*17+frame*137+1031)%65521
    x=(seed*73%257)/257.0; y=(seed*151%263)/263.0
    opacity=1.0
    if effect=='film_dust':
        phase=time/duration-frame
        start=.08+(seed%71)/100.0; span=.08+(seed%19)/100.0
        pulse=(phase-start)/span
        opacity=math.sin(math.pi*pulse)**2 if 0<pulse<1 and seed%5!=0 else 0.0
    return (x,y),opacity


def actor_defaults(tag):
    return object_defaults(added=True, label=tag, x=.5, y=.75, w=.23, h=.68, anchor_x=.5, anchor_y=1.0, fit='contain', z=30)


def is_image(target):
    return isinstance(target, str) and (target in ('scene.image', 'cg', 'memory') or target.startswith('image:'))


def is_text(target):
    return target in ('scene.text', 'dialogue', 'memory.text', 'subtitle') or target.startswith('image_text:')


def in_scene(target, obj):
    return obj.get('parent', 'scene' if target.startswith('scene.') else 'screen') == 'scene'


class ParallaxPointer:
    """Transient mouse position; smoothing survives steps and screen rebuilds."""
    def __init__(self):
        self.target = self.position = (0.0, 0.0)
        self.updated = None

    def set_target(self, x, y, width, height, inside=True):
        self.target = (2*x/width-1, 2*y/height-1) if inside and 0 <= x <= width and 0 <= y <= height else (0.0, 0.0)

    def sample(self, now, smoothing):
        elapsed = max(0, now-self.updated) if self.updated is not None else 0
        self.updated = now
        blend = 1-math.exp(-elapsed/smoothing) if smoothing else 1
        self.position = tuple(a+(b-a)*blend for a, b in zip(self.position, self.target))
        return self.position


def parallax_offset(state, target, pointer):
    owner = state[target].get('image_owner') or target
    obj = state.get(owner, {})
    if not state['scene']['parallax_enabled'] or not (is_image(owner) or owner.startswith('actor:')) or not obj.get('parallax'):
        return (0.0, 0.0)
    return tuple(-p*state['scene'][axis]/obj['parallax_depth'] for p, axis in zip(pointer, ('parallax_x', 'parallax_y')))


def parallax_pose(target, obj, state, pointer, width, height):
    obj = dict(obj)
    dx, dy = parallax_offset(state, target, pointer)
    mx, my = (abs(v) for v in parallax_offset(state, target, (1, 1)))
    pw, ph = width, height
    if in_scene(target, obj):
        scene = state['scene']
        c, s = math.cos(math.radians(scene['rotate'])), math.sin(math.radians(scene['rotate']))
        dx, dy = (c*dx+s*dy)/scene['zoom'], (-s*dx+c*dy)/scene['zoom']
        mx, my = (abs(c)*mx+abs(s)*my)/scene['zoom'], (abs(s)*mx+abs(c)*my)/scene['zoom']
        if scene['mirror']: dx = -dx
        pw, ph = width*scene['w'], height*scene['h']
    obj['x'] += dx/pw
    obj['y'] += dy/ph
    if is_image(target) and obj['parallax_fill'] and (mx or my): obj['_parallax_reserve'] = (mx, my)
    return obj


def image_defaults():
    return object_defaults(added=True, z=40)


def image_text_defaults():
    return object_defaults(added=True, x=.1, y=.1, w=.8, h=.2, padding=12, z=70)


def linked_targets(state, image):
    return [key for key, obj in state.items() if not key.startswith('_') and obj.get('image_owner') == image]


def image_starts(node, state):
    """Timing is an image event; position/style changes do not restart its clock."""
    starts = {}
    for key, obj in state.items():
        if not is_image(key) or not obj['visible']: continue
        patch = node.get('changes', {}).get(key) or {}
        explicit = any(prop in patch for prop in ('asset', 'lifetime', 'image_duration', 'image_fade')) or patch.get('visible') is True
        legacy = key == 'memory' and (node['kind'] == 'memory' or node.get('memory_action') == 'start')
        if explicit or legacy:
            starts[key] = {field: obj[field] for field in ('lifetime', 'image_duration', 'image_fade')}
    return starts


def layer_order(state):
    """Back to front; scene children keep their coordinates but have independent z."""
    return sorted((key for key in state if not key.startswith('_')), key=lambda key: (state[key]['z'], key))


def added_layers(state):
    return [key for key in layer_order(state) if state[key]['added']]


def translated_positions(state, selected, locked, dx, dy, vw, vh):
    """Translate in screen pixels, preserving distances across coordinate spaces."""
    targets = set(selected).difference(locked).intersection(state)
    for key in list(targets):
        if is_image(key): targets.update(set(linked_targets(state, key)).difference(locked))
    scene = state['scene']
    angle = math.radians(scene['rotate'])
    local_x = (math.cos(angle)*dx + math.sin(angle)*dy)/scene['zoom']
    local_y = (-math.sin(angle)*dx + math.cos(angle)*dy)/scene['zoom']
    if scene['mirror']: local_x = -local_x
    local = (local_x/(scene['w']*vw), local_y/(scene['h']*vh))
    deltas = {}
    for key in targets:
        if in_scene(key, state[key]):
            if 'scene' not in targets: deltas[key] = local
        else:
            deltas[key] = (dx/vw, dy/vh)
    if 'scene' in targets:
        for key in locked.intersection(state):
            if in_scene(key, state[key]):
                deltas[key] = (-local[0], -local[1])
    fraction = 1.0
    for key, delta in deltas.items():
        for axis, amount in zip(('x', 'y'), delta):
            if amount:
                limit = 2 if amount > 0 else -2
                fraction = min(fraction, max(0, (limit-state[key][axis])/amount))
    return {key: (state[key]['x']+delta[0]*fraction, state[key]['y']+delta[1]*fraction)
            for key, delta in deltas.items()}


def new_audio(channel='sound', **values):
    cue = dict(channel=channel, action='play', asset='', volume=.7, loop=channel != 'sound', fade=.4, delay=0.0)
    cue.update(values)
    return cue


def apply_node(state, n, library=None):
    """Return a new state; a patch only overrides properties named in this node."""
    # Objects contain scalar properties. Copy only the object dictionaries;
    # archived restore points and unchanged audio cues are immutable here.
    s = {key: dict(value) if isinstance(value, dict) and key != '_restore' else value for key, value in state.items()}
    if n.get('reset_visuals'):
        audio = s['_audio']
        s = initial_state()
        s['_audio'] = audio
        for key, obj in s.items():
            if not key.startswith('_'): obj.update(visible=False, added=False)
    k = n['kind']
    if n.get('preset') == 'pure_text' and s['_restore'] is None:
        s['_restore'] = {key: copy.deepcopy(obj) for key, obj in s.items() if not key.startswith('_')}
    elif n.get('preset') == 'restore' and s['_restore']:
        s.update(copy.deepcopy(s['_restore']))
        s['_restore'] = None
    s['scene']['curtain_closed']=state['scene'].get('curtain_closed',False)
    parchment.switch_face(s, n)
    if k == 'scene':
        if n.get('clear_scene', True):
            s = {key: obj for key, obj in s.items() if not key.startswith('actor:')}
            s['cg']['visible'] = False
        s['scene']['visible'] = True
        s['scene.image'].update(visible=True, asset=n['asset'])
        if n.get('legacy', True):
            s['scene.text']['visible'] = False
            s['scene.image']['fit'] = 'stretch'
            s['scene'].update(x=0.0, y=0.0, w=1.0, h=1.0, border=False)
    elif k == 'show':
        key = 'actor:' + n['tag']
        obj = s.setdefault(key, actor_defaults(n['tag']))
        obj.update(visible=True, asset=n['asset'], x=n['x'], y=n['y'], zoom=n['zoom'])
        if n.get('legacy', True):
            obj.update(fit='native', anchor_x=n['x'], anchor_y=n['y'])
    elif k == 'hide':
        s.pop('actor:' + n['tag'], None)
    elif k == 'clear':
        s = {key: obj for key, obj in s.items() if not key.startswith('actor:')}
    elif k in ('cg', 'memory'):
        s[k].update(visible=True, asset=n['asset'])
        if n.get('legacy', True): s[k]['fit'] = 'stretch'
        if k == 'memory':
            s['memory.text'].update(visible=bool(n['text']), text=n['text'])
            s['memory']['lifetime'] = n.get('lifetime', 'timed')
    elif k in ('hide_cg', 'hide_memory', 'hide_subtitle'):
        target = k[5:]
        s[target]['visible'] = False
        if target == 'memory': s['memory.text']['visible'] = False
    elif k == 'say':
        s['dialogue'].update(visible=True, text=n['text'], speaker=n['speaker'],
                             typewriter=n.get('typewriter', False), text_speed=n.get('text_speed', 35),
                             text_shake=n.get('text_shake', False), text_strength=n.get('text_strength', 3))
        s['dialogue']['legacy'] = n.get('legacy', True)
    elif k == 'hide_dialogue':
        s['dialogue']['visible'] = False
    elif k in ('scene_text', 'subtitle'):
        target = 'scene.text' if k == 'scene_text' else 'subtitle'
        obj = s[target]
        action = n.get('text_action', 'replace')
        obj['text'] = '' if action == 'clear' else (obj['text'] + '\n\n' + n['text'] if action == 'append' and obj['text'] else n['text'])
        obj.update(visible=action != 'clear', typewriter=n.get('typewriter', False),
                   text_speed=n.get('text_speed', 35), text_shake=n.get('text_shake', False), text_strength=n.get('text_strength', 3))
        if k == 'scene_text': s['scene']['visible'] = True
    elif k in ('music', 'ambience', 'sound'):
        s['_audio'][k] = copy.deepcopy(n)
    elif k == 'stop':
        s['_audio'].pop(n['channel'], None)
    for cue in n.get('audio', []):
        if cue['action'] == 'stop': s['_audio'].pop(cue['channel'], None)
        else: s['_audio'][cue['channel']] = dict(cue)
    if k == 'memory' or n.get('memory_action') == 'start':
        s['memory'].update(lifetime=n['lifetime'], image_duration=n['duration'], image_fade=n['fade'])
    if n.get('preset') == 'pure_text':
        s['scene'].update(visible=True, x=0.0, y=0.0, w=1.0, h=1.0, border=False, box=True, background='#000000')
        s['scene.image']['visible'] = False
        s['scene.text'].update(visible=True, box=False, border=False)
        for key in s:
            if key.startswith(('actor:', 'image:', 'image_text:')) or key in ('dialogue', 'cg', 'memory', 'memory.text', 'subtitle'):
                s[key]['visible'] = False
    for target, patch in n.get('changes', {}).items():
        if patch is None:
            if target.startswith(('actor:', 'image:', 'image_text:')): s.pop(target, None)
            else: s[target] = dict(initial_state()[target], visible=False, added=False)
        else:
            if target.startswith('actor:') and target not in s:
                s[target] = actor_defaults(target[6:])
            elif target.startswith('image:') and target not in s:
                s[target] = image_defaults()
            elif target.startswith('image_text:') and target not in s:
                s[target] = image_text_defaults()
            if target in s:
                s[target].update(copy.deepcopy(patch))
                if any(key != 'z' for key in patch): s[target]['added'] = patch.get('added', True)
                if target == 'dialogue': s[target]['legacy'] = False
    intrinsic = {'scene': ['scene', 'scene.image'], 'say': ['dialogue'], 'scene_text': ['scene', 'scene.text'], 'subtitle': ['subtitle'], 'cg': ['cg'], 'memory': ['memory', 'memory.text']}.get(k, [])
    for target in intrinsic:
        if n.get('changes', {}).get(target, {}) is not None: s[target]['added'] = True
    if n.get('preset') == 'pure_text':
        s['scene']['added'] = s['scene.text']['added'] = True
    for a in n.get('animations', []):
        if a['target'] == 'dialogue': s['dialogue']['legacy'] = False
        if a['target'] in s:
            if a['effect'] in ('fade_in', 'slide_in', 'zoom_in'): s[a['target']].update(visible=True, added=True)
            elif a['effect'] in ('fade_out', 'slide_out', 'zoom_out'): s[a['target']]['visible'] = False
            elif a['target']=='scene' and a['effect'] in curtain.EFFECTS:
                s['scene']['curtain_closed']=a['effect']=='curtain_close'
    # An explicit hide/removal of a picture also closes its associated captions.
    for target, patch in n.get('changes', {}).items():
        if not is_image(target): continue
        for child in linked_targets(s, target):
            if patch is None:
                if child.startswith('image_text:'): s.pop(child, None)
                else: s[child].update(visible=False, added=False)
            elif 'visible' in patch:
                s[child]['visible'] = patch['visible']
    if library is not None:
        for target, obj in s.items():
            if target.startswith('actor:') and obj['character_id']:
                obj.update(characters.resolve(library, obj))
    parchment.remember_face(s)
    return s


def build_state(nodes, end, library=None):
    state = initial_state()
    for node in nodes[:max(0, end+1)]:
        state = apply_node(state, node, library)
    return state


class StateCache:
    """Sparse checkpoints plus one current state; invalidated by editor mutations."""
    def __init__(self, library=None):
        self.library = library
        self.states = {-1: initial_state()}
        self.current = (-1, self.states[-1])

    def invalidate(self, start=0):
        self.states = {i: s for i, s in self.states.items() if i < start}
        if self.current[0] >= start: self.current = (-1, self.states[-1])

    def get(self, nodes, end):
        end = max(-1, min(end, len(nodes)-1))
        if self.current[0] == end: return self.current[1]
        start = max(i for i in self.states if i <= end)
        state = self.states[start]
        if start < self.current[0] <= end: start, state = self.current
        for i in range(start+1, end+1):
            state = apply_node(state, nodes[i], self.library)
            if (i+1) % 32 == 0: self.states[i] = state
        self.current = (end, state)
        return state


def ease(progress, easing='smooth'):
    t = max(0.0, min(1.0, progress))
    if easing == 'smooth': t = t*t*(3-2*t)
    elif easing == 'in': t = t*t
    elif easing == 'out': t = 1-(1-t)**2
    return t


def interpolate(start, end, progress, easing='smooth'):
    t = ease(progress,easing)
    result = dict(end)
    for key in GEOMETRY:
        if key in start and key in end:
            result[key] = start[key] + (end[key]-start[key])*t
    return result


def blink_closure(elapsed, duration, hold=.1):
    """0 is fully open; 1 is closed. Duration includes the closed hold."""
    if elapsed <= 0 or elapsed >= duration: return 0.0
    edge=max(.005,(duration-hold)/2)
    t=max(0.0,min(1.0,elapsed/edge,(duration-elapsed)/edge))
    return t*t*(3-2*t)


def blink_polygons(closure,width,height):
    if closure<=0: return []
    curve=[]
    for i in range(33):
        x=i/32.0
        y=max(0,.5*closure-.125*math.sin(math.pi*closure)*(1-(2*x-1)**2))*height
        curve.append((x*width,y))
    return [[(0,0),(width,0)]+list(reversed(curve)),
            [(0,height),(width,height)]+[(x,height-y) for x,y in reversed(curve)]]


def narrative_target(n):
    if n['kind'] == 'say': return 'dialogue'
    if n['kind'] == 'scene_text' and n.get('text_action') != 'clear': return 'scene.text'
    for target in ('dialogue', 'scene.text'):
        patch = n.get('changes', {}).get(target) or {}
        if 'text' in patch and patch.get('visible') is not False: return target
    return ''


def node_duration(n, state=None):
    duration = max((a['delay'] + a['duration'] for a in n.get('animations', []) if not a['loop'] and a['effect'] != 'stop'), default=0.0)
    duration = max(duration, max((cue['delay']+cue['fade'] for cue in n.get('audio', [])), default=0.0))
    if n['kind'] == 'memory' or n.get('memory_action') == 'start':
        if n.get('lifetime') != 'hold': duration = max(duration, n['duration']+2*n['fade'])
    if n['kind'] == 'effect' or (n['kind'] == 'step' and n['effect'] != 'none'):
        effect = n['effect']
        if effect in ('flash', 'black', 'blink'): duration = max(duration, n['duration']+2*n['fade'])
        elif effect == 'blur': duration = max(duration, n['duration']+.4)
        elif effect in ('shake', 'flicker', 'dissolve'): duration = max(duration, n['duration'])
    elif n['kind'] in ('scene', 'show', 'hide', 'clear', 'cg', 'hide_cg', 'hide_dialogue', 'hide_memory', 'hide_subtitle', 'stop'):
        duration = max(duration, n['fade'])
    if state is not None:
        if 'stage_form' in (n.get('changes',{}).get('scene') or {}):
            duration=max(duration,state['scene']['stage_form_time'])
        if state['scene']['four_sides'] and 'stage_face' in (n.get('changes', {}).get('scene') or {}):
            duration = max(duration, state['scene']['stage_turn_time'])
        for timing in image_starts(n, state).values():
            duration = max(duration, timing['image_fade'] if timing['lifetime'] == 'hold' else timing['image_duration']+2*timing['image_fade'])
    return duration


def valid_path(path):
    return isinstance(path, str) and not (path.startswith(('/', '\\')) or ':' in path or '..' in path.replace('\\', '/').split('/'))


def validate_node(n, assets=None):
    issues = []
    if not isinstance(n.get('advance'), str) or n['advance'] not in ADVANCE: issues.append('推进方式错误')
    if n.get('delay_anchor') not in ('start', 'text'): issues.append('计时起点错误')
    if not number(n.get('advance_delay'), 0, 600): issues.append('推进延时超出范围')
    for key in ('legacy', 'clear_scene', 'breakpoint', 'reset_visuals', 'allow_click'):
        if type(n.get(key)) is not bool: issues.append(key+' 开关错误')
    if n.get('text_action') not in ('replace', 'append', 'clear'): issues.append('文字页面操作错误')
    if n.get('lifetime') not in ('timed', 'hold'): issues.append('回忆结束方式错误')
    if n.get('memory_action') not in ('', 'start'): issues.append('回忆操作错误')
    if n.get('preset') not in ('', 'pure_text', 'restore'): issues.append('未知构图预设')
    changes = n.get('changes')
    if not isinstance(changes, dict):
        issues.append('对象修改必须是字典'); changes = {}
    for target, patch in changes.items():
        if not valid_target(target): issues.append('未知对象：'+str(target)); continue
        if patch is None: continue
        if not isinstance(patch, dict): issues.append(target+' 属性错误'); continue
        for key, value in patch.items():
            label = target+'.'+key
            if key == 'stage_face':
                if type(value) is not int or value not in range(4): issues.append(label+' 舞台面应为 0–3 的整数')
            elif key == 'stage_form':
                if not isinstance(value,str) or value not in parchment.FORMS: issues.append(label+' 舞台形态错误')
            elif key == 'decoration_mode':
                if value not in decoration.MODES: issues.append(label+' 装饰条样式错误')
            elif key in OBJECT_NUMBERS:
                if not number(value, *OBJECT_NUMBERS[key]): issues.append(label+' 数值超出范围')
            elif key in BOOLS:
                if type(value) is not bool: issues.append(label+' 开关错误')
            elif key in TEXTS:
                if not isinstance(value, str): issues.append(label+' 文字类型错误')
                elif key in ('asset', 'portrait', 'font', 'frame', 'head_asset') + DIALOGUE_ASSETS:
                    if not valid_path(value): issues.append(label+' 必须为 game 内相对路径')
                    elif value and assets is not None and value not in assets: issues.append(label+' 素材缺失：'+value)
            elif key in COLORS:
                if not isinstance(value, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?', value): issues.append(label+' 颜色应为 #RRGGBB 或 #RRGGBBAA')
            elif key == 'parent':
                if value not in ('screen', 'scene'): issues.append(label+' 所属区域错误')
            elif key == 'image_owner':
                if value and (not valid_target(value) or not is_image(value)):
                    issues.append(label+' 关联图片错误')
                elif not isinstance(value, str): issues.append(label+' 关联图片错误')
            elif key == 'lifetime':
                if value not in ('hold', 'timed'): issues.append(label+' 显示时长错误')
            elif key == 'fit':
                if value not in ('cover', 'contain', 'stretch', 'native'): issues.append(label+' 适配方式错误')
            elif key in ('align','name_align'):
                if value not in ('left', 'center', 'right'): issues.append(label+' 对齐方式错误')
            elif key == 'dialogue_style':
                if value not in ('classic', 'collage', 'reading'): issues.append(label+' 对白布局错误')
            elif key in ('portrait_side', 'name_side'):
                if value not in ('left', 'right'): issues.append(label+' 方位错误')
            elif key == 'portrait_fit':
                if value not in ('contain', 'cover'): issues.append(label+' 头像适配错误')
            else: issues.append(label+' 未知属性')
    cues = n.get('audio', [])
    if not isinstance(cues, list): issues.append('本步声音必须是列表'); cues = []
    channels = set()
    for cue in cues:
        if not isinstance(cue, dict): issues.append('声音设置错误'); continue
        channel = cue.get('channel')
        if not isinstance(channel, str) or channel not in ('music', 'ambience', 'sound'):
            issues.append('声音轨道错误'); continue
        if channel in channels: issues.append('同一步的声音轨道重复')
        channels.add(channel)
        if cue.get('action') not in ('play', 'stop'): issues.append('声音操作错误')
        if type(cue.get('loop')) is not bool: issues.append('声音循环开关错误')
        for key, low, high in [('volume', 0, 1), ('fade', 0, 10), ('delay', 0, 60)]:
            if not number(cue.get(key), low, high): issues.append('声音 '+key+' 数值错误')
        if cue.get('action') == 'play':
            path = cue.get('asset')
            if not isinstance(path, str) or not path or not valid_path(path): issues.append('请选择有效的声音素材')
            elif assets is not None and path not in assets: issues.append('声音素材缺失：'+path)
            if cue.get('loop') and n.get('advance') == 'complete': issues.append('循环声音不能等待完成，请选择点击或延时推进')
    animations = n.get('animations')
    if not isinstance(animations, list): issues.append('动画列表错误'); animations = []
    seen = set()
    for a in animations:
        if not isinstance(a, dict): issues.append('动画必须是对象'); continue
        if not valid_target(a.get('target')): issues.append('动画对象错误')
        if not isinstance(a.get('effect'), str) or a['effect'] not in ANIMATIONS: issues.append('动画类型错误')
        if not isinstance(a.get('easing'), str) or a['easing'] not in EASINGS: issues.append('缓动类型错误')
        for key, low, high in [('duration', .01, 60), ('delay', 0, 60), ('amount', 0, 100), ('frequency', .1, 30)]:
            if not number(a.get(key), low, high): issues.append('动画 '+key+' 数值错误')
        if type(a.get('loop')) is not bool: issues.append('动画循环开关错误')
        if a.get('loop') and n.get('advance') == 'complete': issues.append('循环动画不能等待完成')
        family = animation_family(a.get('effect'))
        identity = (str(a.get('target')), str(family))
        if identity in seen: issues.append('同一对象存在冲突动画：'+str(a.get('target')))
        seen.add(identity)
        if a.get('effect') == 'scroll_left' and not is_image(a.get('target')):
            issues.append('向左循环滚动仅用于图片')
        if a.get('effect') in ('film_grain','film_dust') and not is_image(a.get('target')):
            issues.append('胶片效果仅用于图片')
        if a.get('effect') == 'blink':
            if not is_image(a.get('target')): issues.append('眨眼仅用于图片框')
            hold=a.get('hold',.1)
            if not number(hold,0,60) or not number(a.get('duration'),.01,60) or hold>=a['duration']:
                issues.append('闭眼停留必须小于眨眼总时长')
        if a.get('effect') in tuple(curtain.EFFECTS):
            if a.get('target')!='scene': issues.append('开幕和闭幕仅用于上方外框')
            if a.get('loop'): issues.append('开幕和闭幕不能循环，请在后续步骤设置另一种效果')
    if n.get('advance') == 'complete' and ((n['kind'] in ('music', 'ambience', 'sound') and n.get('loop')) or ((n['kind'] == 'memory' or n.get('memory_action') == 'start') and n.get('lifetime') == 'hold')):
        issues.append('持续内容没有结束时间，请选择点击或延时推进')
    return issues


def animation_family(effect):
    if effect in tuple(curtain.EFFECTS): return 'curtain'
    if effect in ('move', 'slide_in', 'slide_out', 'zoom_in', 'zoom_out'): return 'geometry'
    if effect in ('fade_in', 'fade_out', 'flicker'): return 'alpha'
    if effect in ('border_shake', 'boil'): return 'border'
    if effect in ('film_grain','film_dust','scroll_left'): return 'texture'
    return effect


def valid_target(target):
    return isinstance(target, str) and (target in ('scene', 'scene.image', 'scene.text', 'dialogue', 'cg', 'memory', 'memory.text', 'subtitle') or bool(re.fullmatch(r'(actor|image|image_text):\S+', target)))


def number(value, low, high):
    return type(value) in (float, int) and math.isfinite(value) and low <= value <= high


def scan_assets(folder):
    result = []
    for directory, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('cache', 'saves')]
        for filename in files:
            if not filename.startswith('.'):
                result.append(os.path.relpath(os.path.join(directory, filename), folder).replace(os.sep, '/'))
    return sorted(result)
