"""Godot frames and transport for the editor; no second scene renderer."""
import copy
import json
import time
from PySide6.QtCore import Signal,QTimer
from PySide6.QtGui import QImage
from .playback import Playback
from .document import atomic_json


class LivePreview(Playback):
    frameReady=Signal(QImage,float)
    diagnosticsReady=Signal(dict)
    runtimeError=Signal(str)
    overflowChanged=Signal(bool)
    def __init__(self,renderer,parent=None):
        super().__init__(renderer,parent,editor=True)
        self.control=dict(sequence=0,seek_sequence=0,active=True,playing=False,time=-1,size=[800,450])
        self.output=''
        self.frame_sequence=-1; self.feedback_sequence=-1; self.pending=None; self.base_packet=None
        self.last_scan=0; self.current=None; self.last_overflow=False
        self.input_sequence=0
        self.flush_timer=QTimer(self); self.flush_timer.setSingleShot(True); self.flush_timer.setInterval(35)
        self.flush_timer.timeout.connect(self.flush)
        self.timer.setInterval(25); self.timer.timeout.disconnect(); self.timer.timeout.connect(self.read_frame)
        self.process.readyReadStandardOutput.connect(self.read_output)
        self.failed.connect(self.runtimeError)

    def set_document(self,document,index):
        if not self.control['active']: self.set_transport(active=True)
        self.current=(document,index)
        self.pending=(document,index)
        self.flush_timer.start()

    def flush(self):
        if self.pending is None: return
        document,index=self.pending; self.pending=None
        try:
            self.prepare()
            changed=self.key is None or self.key[:1]!=(id(document),) or self.key[2]!=index
            if changed: self.set_transport(False,-1)
            self.previous_face=document.state(index-1)['scene']['stage_face']
            if not self.running: self.start(document,index)
            else: self.update(document,index)
            self.base_packet=json.loads((self.directory/'preview.json').read_text())
            scene=document.state(index)['scene']; node=document.runtime_nodes(index)[index]
            self.base_packet['from_face']=document.state(index-1)['scene']['stage_face']
            self.base_packet['turn']=bool(scene['four_sides'] and not node['reset_visuals'] and 'stage_face' in (node['changes'].get('scene') or {}) and self.base_packet['from_face']!=scene['stage_face'])
            self.sequence+=1; self.base_packet['sequence']=self.sequence
            atomic_json(self.directory/'preview.json',self.base_packet)
        except (OSError,ValueError) as error: self.runtimeError.emit(str(error))

    def set_transport(self,playing=None,time=None,size=None,active=None):
        self.prepare(); self.control['sequence']+=1
        if playing is not None: self.control['playing']=playing
        if time is not None: self.control['time']=time; self.control['seek_sequence']+=1
        if size is not None: self.control['size']=size
        if active is not None: self.control['active']=active
        atomic_json(self.directory/'editor_control.json',self.control)

    def send_input(self,event):
        self.input_sequence+=1
        events=self.control.setdefault('inputs',[]);events.append(dict(event,sequence=self.input_sequence))
        self.control['inputs']=events[-32:];self.set_transport()

    def suspend(self):
        self.flush_timer.stop(); self.pending=None
        if self.directory is not None: self.set_transport(False,active=False)

    def restart(self,target=None,effect=None):
        self.flush()
        if self.base_packet is not None:
            packet=copy.deepcopy(self.base_packet)
            if target is not None or effect is not None:
                for spec in packet['layers']+[packet['scene_spec']]:
                    spec['animations']=[a for a in spec['animations'] if (target is None or a['target']==target) and (effect is None or a['effect']==effect)]
                packet['turn']=False
            self.sequence+=1; packet['sequence']=self.sequence
            atomic_json(self.directory/'preview.json',packet)
        self.set_transport(True,0)

    def override(self,target,patch):
        if self.base_packet is None: return
        packet=copy.deepcopy(self.base_packet)
        if target=='scene':
            pose=packet['scene_spec']['pose']; pose.update(patch)
            packet['frame']=[pose['x']*1600,pose['y']*900,pose['w']*1600,pose['h']*900]
        if target=='dialogue':
            rect=packet['text']['rect']
            for j,key in enumerate(('x','y','w','h')):
                if key in patch: rect[j]=patch[key]*(1600 if j%2==0 else 900)
        if target==packet['rule'].get('target'):
            for j,key in enumerate(('x','y','w','h')):
                if key in patch: packet['rule']['rect'][j]=patch[key]*(1600 if j%2==0 else 900)
        if target.startswith('button:'):
            for button in packet['buttons']:
                if button['id']==target[7:]:
                    for j,key in enumerate(('x','y','w','h')):
                        if key in patch: button['rect'][j]=patch[key]*(1600 if j%2==0 else 900)
        for layer in packet['layers']:
            if layer['target']==target: layer['pose'].update(patch)
        self.sequence+=1; packet['sequence']=self.sequence; packet['restart']=False
        atomic_json(self.directory/'preview.json',packet)

    def reload_scripts(self,document,index):
        self.key=None; self.set_document(document,index)

    def read_frame(self):
        if self.packet_options.get('game_mode') and self.directory is not None:self.poll()
        if self.directory is None: return
        try:
            if self.control['active'] and self.current and time.monotonic()-self.last_scan>.7:
                self.last_scan=time.monotonic()
                from .scripts import project_scripts
                d,i=self.current
                stamps={str(p):(str(p),p.stat().st_mtime_ns,p.relative_to(d.asset_root).as_posix()) for p in project_scripts(d)}
                if stamps!=self.script_stamps: self.reload_scripts(d,i)
            path=self.directory/'editor_frame.json'
            if path.exists():
                meta=json.loads(path.read_text())
                if meta['sequence']!=self.frame_sequence:
                    raw=(self.directory/meta['file']).read_bytes()
                    if len(raw)==meta['width']*meta['height']*4 and json.loads(path.read_text())['sequence']==meta['sequence']:
                        frame=QImage(raw,meta['width'],meta['height'],meta['width']*4,QImage.Format_RGBA8888).copy()
                        self.frame_sequence=meta['sequence']; self.frameReady.emit(frame,meta['time'])
                        if meta.get('overflow',False)!=self.last_overflow:
                            self.last_overflow=meta.get('overflow',False); self.overflowChanged.emit(self.last_overflow)
            feedback=self.directory/'script_feedback.json'
            if feedback.exists():
                value=json.loads(feedback.read_text())
                if value['sequence']!=self.feedback_sequence:
                    self.feedback_sequence=value['sequence']; self.diagnosticsReady.emit(value)
        except (OSError,ValueError,KeyError): pass  # The process may be starting or stopping.

    def read_output(self):
        text=bytes(self.process.readAllStandardOutput()).decode('utf-8',errors='replace')
        self.output=(self.output+text)[-16000:]
        if self.stopping: return
        if 'ERROR' in text or 'Error' in text:
            if self.control['playing']: self.set_transport(False)
            self.runtimeError.emit(self.output.strip())

    def stop(self):
        self.flush_timer.stop(); self.pending=None
        super().stop()
        self.frame_sequence=-1; self.feedback_sequence=-1; self.base_packet=None
