"""Resolve persisted loop effects and this step's finite effects for preview."""
import copy
import math
import hs_core as core


def preview_pose(obj, animations, elapsed, parent_size):
    """Lightweight editor preview using the same effect timings as playback."""
    result=dict(obj)
    for a in sorted(animations,key=lambda a:a['effect']!='move'):
        local=elapsed-a['delay']; t=max(0,min(1,local/max(.01,a['duration'])))
        active=local>=0 and (a['loop'] or local<a['duration'])
        effect=a['effect']; phase=local*a['frequency']*math.tau
        eased=core.stage.ease(t,a['easing'])
        if effect in ('fade_out','slide_out','zoom_out'):
            if local>=a['duration']: result['visible']=False
            elif a['from']['visible']: result['visible']=True
        if effect=='move': result.update(core.stage.interpolate(a['from'],a['to'],t,a['easing']))
        elif effect=='fade_in': result['alpha']*=eased
        elif effect=='fade_out': result['alpha']*=1-eased
        elif effect=='slide_in': result['x']+=(1-t)*a['amount']*.01
        elif effect=='slide_out': result['x']+=t*a['amount']*.01
        elif effect=='zoom_in': result['zoom']*=max(.01,t)
        elif effect=='zoom_out': result['zoom']*=max(.01,1-t)
        elif effect=='scroll_left': result['_scroll_left']=(max(0,local)/a['duration'] if a['loop'] else t)%1
        elif effect in ('film_grain','film_dust') and active:
            offset,opacity=core.stage.film_pose(effect,local,a['duration'],a['frequency'])
            result['_film_offset']=offset; result['alpha']*=opacity*a['amount']*.01
        elif effect=='blink': result['_blink']=core.stage.blink_closure(local%a['duration'] if a['loop'] and local>=0 else local,a['duration'],a.get('hold',.1))
        elif effect in core.stage.curtain.EFFECTS: result['_curtain']=core.stage.curtain.pose(effect,local,a['duration'],a['from'].get('curtain_closed',False))
        elif active:
            if effect=='shake':
                result['x']+=math.sin(phase)*a['amount']/parent_size[0]
                result['y']+=math.sin(phase*1.7)*a['amount']*.4/parent_size[1]
            elif effect=='float': result['y']+=math.sin(phase)*a['amount']/parent_size[1]
            elif effect=='breathe': result['zoom']*=1+math.sin(phase)*a['amount']*.001
            elif effect=='flicker': result['alpha']*=.35+.65*(.5+.5*math.sin(phase))
            elif effect=='blur': result['_blur']=a['amount']
            elif effect in ('border_shake','boil'): result['_border_motion']=(effect,phase,a['amount'])
    return result


def motions_at(document,index):
    motions = {}
    for i,node in enumerate(document.runtime_nodes(index)[:index+1]):
        if node['reset_visuals'] or node.get('preset'): motions.clear()
        old,state = document.state(i-1),document.state(i)
        def face_of(target):
            return state['scene']['stage_face'] if state['scene']['four_sides'] and core.stage.in_scene(target,state.get(target,old.get(target,{}))) else -1
        for target,patch in node['changes'].items():
            face=face_of(target)
            if patch is None: motions[target]=[a for a in motions.get(target,[]) if a['face']!=face]
            elif any(key in patch for key in core.stage.GEOMETRY):
                motions[target] = [a for a in motions.get(target,[]) if a['face']!=face or core.stage.animation_family(a['effect'])!='geometry']
        specs = copy.deepcopy(node['animations'])
        if i==index:
            kind = node['kind']
            targets = {'scene':['scene'],'show':['actor:'+node['tag']],'cg':['cg'],'hide_cg':['cg'],
                       'hide_memory':['memory','memory.text'],'hide_dialogue':['dialogue'],'hide_subtitle':['subtitle'],
                       'hide':['actor:'+node['tag']],'clear':[k for k in old if k.startswith('actor:')]}.get(kind,[])
            if node['fade']:
                for target in targets:
                    if not any(a['target']==target and core.stage.animation_family(a['effect'])=='alpha' for a in specs):
                        specs.append(core.stage.new_animation(target,effect='fade_out' if kind.startswith('hide') or kind=='clear' else 'fade_in',duration=max(.01,node['fade'])))
            for target,timing in core.stage.image_starts(node,state).items():
                for child in [target]+core.stage.linked_targets(state,target):
                    fade = timing['image_fade']
                    if fade and not any(a['target']==child and core.stage.animation_family(a['effect'])=='alpha' for a in specs):
                        specs.append(core.stage.new_animation(child,effect='fade_in',duration=fade))
                    if timing['lifetime']=='timed': specs.append(core.stage.new_animation(child,effect='fade_out',duration=max(.01,fade),delay=timing['image_duration']+fade))
        for spec in specs:
            target,effect = spec['target'],spec['effect']
            face=face_of(target)
            if effect=='stop': motions[target]=[a for a in motions.get(target,[]) if a['face']!=face]; continue
            if target not in state: continue
            family = core.stage.animation_family(effect)
            motions[target] = [a for a in motions.get(target,[]) if a['face']!=face or core.stage.animation_family(a['effect'])!=family or (i==index and a['effect']=='fade_in' and effect=='fade_out' and spec['delay']>0)]
            if i==index or spec['loop']:
                before=old.get(target,state[target])
                if face>=0 and old['scene']['stage_face']!=face:
                    before=old.get('_stage_faces',{}).get(face,{}).get(target,state[target])
                motions[target].append(dict(spec,**{'from':dict(before),'to':dict(state[target]),'source':node['id'],'face':face}))
    return {key:value for key,value in motions.items() if value}
