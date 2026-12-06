"""Four independent scene faces; reading panels stay outside the rotating stage."""
import math

DEFAULTS = dict(four_sides=False, stage_face=0, stage_turn_time=2.2,
                reading_ui=False, stage_form='flat', stage_form_time=1.15)
FACES = ('感觉', '想象', '记忆', '现实')
FORMS = {'flat':'整幅', 'triptych':'三联画', 'depth_center':'立体空间 · 居中', 'depth_top':'立体空间 · 顶部固定'}
FORM_POSES = {'flat':(0,0,0,0), 'triptych':(1,1,0,0), 'depth_center':(1,0,.075,.075), 'depth_top':(1,0,0,.15)}


def nested(key, obj):
    return not key.startswith('_') and obj.get('parent') == 'scene'


def switch_face(state, node):
    patch = node.get('changes', {}).get('scene') or {}
    scene = state['scene']
    if not patch.get('four_sides', scene['four_sides']): return
    old, new = scene['stage_face'], patch.get('stage_face', scene['stage_face'])
    faces = dict(state.get('_stage_faces', {}))
    forms = dict(state.get('_stage_forms', {}))
    if old != new:
        forms[old] = scene['stage_form']
        scene['stage_form'] = forms.get(new,'flat')
        faces[old] = {k: dict(v) for k, v in state.items() if nested(k, v)}
        for key, obj in state.items():
            if nested(key, obj): state[key] = dict(obj, visible=False, added=False)
        state.update({k: dict(v) for k, v in faces.get(new, {}).items()})
    state['_stage_faces'] = faces
    state['_stage_forms'] = forms


def remember_face(state):
    if state['scene']['four_sides']:
        faces = dict(state.get('_stage_faces', {}))
        faces[state['scene']['stage_face']] = {k: dict(v) for k, v in state.items() if nested(k, v)}
        state['_stage_faces'] = faces
        forms = dict(state.get('_stage_forms', {}))
        forms[state['scene']['stage_face']] = state['scene']['stage_form']
        state['_stage_forms'] = forms


def form_panels(form, width, height):
    """Projected background panels, matching the original Godot study."""
    progress,split,top,bottom = FORM_POSES[form] if isinstance(form,str) else form
    inset = width*4/14*(top+bottom)
    cuts = [0,width*3/14*progress,width*(1-3/14*progress),width]
    xs = [0,cuts[1]+inset,cuts[2]-inset,width]
    ys_top,ys_bottom = [0,height*top,height*top,0],[height,height*(1-bottom),height*(1-bottom),height]
    panels=[]
    for i in range(3):
        gap_left=3*split if i else 0; gap_right=3*split if i<2 else 0
        panels.append(([(xs[i]+gap_left,ys_top[i]),(xs[i+1]-gap_right,ys_top[i+1]),
                        (xs[i+1]-gap_right,ys_bottom[i+1]),(xs[i]+gap_left,ys_bottom[i])],
                       (cuts[i]+gap_left,cuts[i+1]-gap_right)))
    return panels


def form_pose(source,target,time):
    start=list(FORM_POSES[source] if isinstance(source,str) else source)
    end=list(FORM_POSES[target] if isinstance(target,str) else target)
    if time<=0: return start
    if time>=1 or start==end: return end
    closing=.2 if start[1]>0 else 0
    opening=.2 if end[1]>0 else 0
    if closing and time<closing: start[1]*=1-time/closing; return start
    amount=smooth(0,1,(time-closing)/(1-closing-opening))
    result=[start[i]+(end[i]-start[i])*amount for i in range(4)]
    result[1]=max(0,min(1,(time-(1-opening))/opening))*end[1] if opening else 0
    return result


def turn_delta(source, destination):
    delta = (destination-source) % 4
    return delta-4 if delta > 2 else delta


def smooth(a, b, value):
    t = max(0, min(1, (value-a)/(b-a)))
    return t*t*(3-2*t)


def turn_pose(source, destination, progress, width):
    delta = turn_delta(source, destination)
    amount = smooth(.12, .88, progress)
    pullback = smooth(0, .25, progress)*(1-smooth(.75, 1, progress))
    angle = abs(delta)*math.pi*.5*amount
    cosine, sine = abs(math.cos(angle)), abs(math.sin(angle))
    corner = math.sqrt((cosine-sine)**2+.04)-math.sqrt(1.04)+1
    camera = width*.5*corner + width*(2400/1280)*(cosine+sine)/(1-.1*pullback)
    return (-90*(source+delta*amount), camera)


def reading_layout(width, height):
    # Fit the original 1280 x 800 composition, including its 21:9 stage.
    scale = min(width/1280, height/800)
    left = (width-1280*scale)/2
    top = (height-800*scale)/2
    stage_height = 1280*9/21
    return {
        'scene': dict(x=left/width, y=top/height, w=1280*scale/width,
                      h=stage_height*scale/height, visible=True, box=True, border=False, reading_ui=True),
        'dialogue': dict(x=(left+130*scale)/width, y=(top+(stage_height+26)*scale)/height,
                         w=1020*scale/width, h=182*scale/height, padding=0, size=round(26*scale),
                         line_spacing=round(10*scale), box=False, border=False, frame='',
                         dialogue_style='reading', name_size=round(24*scale), portrait_visible=False, name_visible=True,
                         font='assets/parchment/ZhaohuaTypewriter.ttf'),
        'subtitle': dict(x=(left+902*scale)/width, y=(top+(stage_height+32)*scale)/height,
                         w=248*scale/width, h=28*scale/height, padding=0, size=round(18*scale),
                         align='right', box=False, border=False, font='assets/parchment/CourierPrime-Regular.ttf'),
    }
