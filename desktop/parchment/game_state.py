"""Player progress and preferences, stored separately from the authored project."""
import copy
import json
import math
from datetime import datetime
from pathlib import Path
from .document import atomic_json


class GameState:
    def __init__(self,document,directory):
        self.document=document; self.directory=Path(directory); self.directory.mkdir(parents=True,exist_ok=True)
        self.project=document.doc.get('game_ui',{}).get('id') or document.doc['nodes'][0]['id']
        self.settings=dict(music=.8,ambience=.8,sound=.8,text_speed=1.0,fullscreen=False)
        self.unlocked=set(); self.read_steps=set(); self.position={}
        path=self.directory/'profile.json'
        if path.is_file():
            try:
                profile=json.loads(path.read_text(encoding='utf-8'))
                for key,default in self.settings.items():
                    value=profile.get('settings',{}).get(key,default)
                    if key=='fullscreen' and type(value) is bool: self.settings[key]=value
                    elif key!='fullscreen' and type(value) in (int,float) and math.isfinite(value) and 0<=value<=(3 if key=='text_speed' else 1): self.settings[key]=max(.25,value) if key=='text_speed' else value
                self.unlocked={v for v in profile.get('unlocked',[]) if isinstance(v,str)}
                if isinstance(steps:=profile.get('read_steps'),list):
                    self.read_steps={step for step in steps if isinstance(step,str)}
            except (OSError,ValueError,TypeError,AttributeError): pass
    def persist(self):
        profile=dict(settings=self.settings,unlocked=sorted(self.unlocked))
        if self.read_steps: profile['read_steps']=sorted(self.read_steps)
        atomic_json(self.directory/'profile.json',profile)
    def mark_read(self,step):
        if step not in self.read_steps:
            self.read_steps.add(step);self.persist()
    def index_for(self,position):
        return next((i for i,n in enumerate(self.document.doc['nodes']) if n['id']==position.get('node')),-1)
    def enter(self,index):
        node=self.document.doc['nodes'][index]['id'];self.position=dict(node=node,elapsed=0.0,revealed=False,audio={})
        for item in self.document.doc.get('game_ui',{}).get('gallery',[]):
            if item.get('unlock')==node: self.unlocked.add(item['id'])
        self.persist()
    def new_game(self):
        start=self.document.doc.get('game_ui',{}).get('start','');index=self.index_for({'node':start})
        self.enter(max(0,index));return max(0,index)
    def save(self,slot,snapshot=None):
        if slot not in ('auto','1','2','3','4','5','6'): raise ValueError('无效存档位置')
        if not self.position: raise ValueError('尚未开始游戏')
        position=dict(self.position,**(snapshot or {}))
        position['node']=self.position['node']
        self.position=position
        atomic_json(self.directory/('slot_'+slot+'.json'),dict(version=1,project=self.project,position=position,date=datetime.now().isoformat(timespec='seconds')))
    def read(self,slot):
        if slot not in ('auto','1','2','3','4','5','6'): raise ValueError('无效存档位置')
        try:
            value=json.loads((self.directory/('slot_'+slot+'.json')).read_text(encoding='utf-8')); position=value['position']
            if value.get('version')!=1 or value.get('project')!=self.project or not isinstance(position,dict) or self.index_for(position)<0: raise ValueError()
            if not isinstance(value.get('date'),str):raise ValueError()
            datetime.fromisoformat(value['date'])
            elapsed=position.get('elapsed',0)
            if type(elapsed) not in (int,float) or not math.isfinite(elapsed) or elapsed<0 or type(position.get('revealed',False)) is not bool: raise ValueError()
            audio=position.get('audio',{})
            if not isinstance(audio,dict) or any(k not in ('music','ambience','sound') or type(v) is not int or v<0 for k,v in audio.items()): raise ValueError()
            from .flow_runtime import validate_position
            validate_position(self.document,position)
            return value
        except (OSError,ValueError,KeyError,TypeError): raise ValueError('存档无法读取，或对应剧情已被移除。') from None
    def load(self,slot):
        value=self.read(slot);self.position=copy.deepcopy(value['position']);return self.position
    def slots(self):
        result=[]
        for slot in ('auto','1','2','3','4','5','6'):
            path=self.directory/('slot_'+slot+'.json');item=dict(slot=slot,exists=path.is_file(),valid=False)
            if path.is_file():
                try: item.update(self.read(slot),valid=True)
                except ValueError: pass
            result.append(item)
        return result
