"""An owned Godot preview process, synchronized through an isolated session."""
import json
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import time
from PySide6.QtCore import QObject,Signal,QProcess,QProcessEnvironment,QTimer,QUrl,QPropertyAnimation
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
from . import ROOT
from .document import atomic_json
from .motion import motions_at
import hs_core as core


class Playback(QObject):
    nextRequested = Signal()
    buttonRequested = Signal(str)
    gameCommand = Signal(str,dict)
    failed = Signal(str)
    closed = Signal()
    def __init__(self,renderer,parent=None,editor=False):
        super().__init__(parent); self.renderer = renderer; self.process = QProcess(self)
        self.editor=editor; self.script_stamps={}; self.packet_options={}; self.managed_audio=False
        self.volume_scale=dict(music=1.0,ambience=1.0,sound=1.0); self.audio_levels={}
        self.session = None; self.directory = None; self.key = None; self.sequence = 0; self.last_command = -1; self.previous_face = 0; self.stopping = False
        self.process.setProcessChannelMode(QProcess.MergedChannels)
        self.process.errorOccurred.connect(self.process_error)
        self.process.finished.connect(self.finished)
        self.timer = QTimer(self); self.timer.setInterval(80); self.timer.timeout.connect(self.poll)
        self.players = {}; self.outputs = {}; self.fades = {}; self.audio_sources = {}
        self.audio_timers = {}; self.pending_audio = {}; self.motion_starts = {}
        for channel in (() if editor else ('music','ambience','sound')):
            output = QAudioOutput(self); player = QMediaPlayer(self); player.setAudioOutput(output)
            self.players[channel],self.outputs[channel] = player,output
            timer=QTimer(self); timer.setSingleShot(True); self.audio_timers[channel]=timer
            timer.timeout.connect(lambda c=channel:self.audio_cue(*self.pending_audio.pop(c)))
    def process_error(self,*_):
        if not self.stopping: self.failed.emit('无法启动演出预览：'+self.process.errorString()); self.closed.emit()
    @property
    def running(self): return self.process.state()!=QProcess.NotRunning
    def engine(self):
        candidates = [ROOT/'engine'/('Godot.exe' if os.name=='nt' else 'Godot'),Path('/Applications/Godot.app/Contents/MacOS/Godot')]
        if self.editor: candidates[:0]=[ROOT/'engine/Preview.app/Contents/MacOS/Godot',Path('/Applications/parchment.app/Contents/Resources/engine/Preview.app/Contents/MacOS/Godot')]
        if shutil.which('godot'): candidates.append(Path(shutil.which('godot')))
        return next((p for p in candidates if p.is_file()),None)
    def prepare(self):
        if self.session is not None: return
        self.script_stamps={}
        self.session = tempfile.TemporaryDirectory(prefix='parchment-preview-'); self.directory = Path(self.session.name)
        for source in (Path(__file__).parent/'godot').glob('*.gd'): shutil.copy2(source,self.directory/source.name)
        shutil.copy2(ROOT/'game/hermann_studio/curtain_motion.bin',self.directory/'curtain_motion.bin')
        original_rule = ROOT/'godot_vn/examples/status_rule.gd'
        shutil.copy2(original_rule,self.directory/'status_rule.gd')
        (self.directory/'project.godot').write_text('config_version=5\n[application]\nconfig/name="Parchment Preview"\nboot_splash/show_image=false\n[rendering]\nrenderer/rendering_method="gl_compatibility"\nenvironment/defaults/default_clear_color=Color(0,0,0,1)\n[logging]\nfile_logging/enable_file_logging=false\n',encoding='utf-8')
        if self.editor:
            with (self.directory/'project.godot').open('a') as file:
                file.write('\n[display]\nwindow/size/mode=1\nwindow/size/no_focus=true\n')
    def start(self,document,index):
        engine = self.engine()
        if not engine: raise ValueError('未找到 Godot 播放引擎，请使用包含引擎的 Parchment 应用包。')
        if self.running: self.stop()
        self.stopping = False
        self.motion_starts.clear()
        self.prepare(); self.key=None; self.last_command=-1
        self.previous_face = document.state(index-1)['scene']['stage_face']
        self.update(document,index,force=True)
        environment=QProcessEnvironment.systemEnvironment()
        if self.editor and engine.parent.parent.parent.name=='Preview.app': environment.insert('__CFBundleIdentifier','studio.parchment.renderer')
        self.process.setProcessEnvironment(environment)
        self.process.start(str(engine),['--path',str(self.directory),'--script','res://live_preview.gd']+(['--max-fps','30','--disable-render-loop'] if self.editor else []))
        self.timer.start()
    def update(self,document,index,force=False):
        key = (id(document),document.revision,index)
        if key==self.key and not force: return
        self.prepare(); new_step = self.key is None or self.key[2]!=index or force
        state = document.state(index); scene = state['scene']; dialogue = state['dialogue']; n = document.runtime_nodes(index)[index]
        order={target:i for i,target in enumerate(core.stage.layer_order(state))}
        frame = self.renderer.rect('scene',scene,state); text = self.renderer.rect('dialogue',dialogue,state); pad = dialogue['padding']
        offset = dialogue['name_size']*2.5 if dialogue['dialogue_style']=='reading' else (dialogue['size']+12 if dialogue['speaker'] and dialogue['name_visible'] else 0)
        self.sequence += 1
        from .scripts import bindings,project_scripts
        sources=project_scripts(document)
        for old in set(self.script_stamps)-{str(p) for p in sources}:
            relative=self.script_stamps[old][2]
            (self.directory/relative).unlink(missing_ok=True); self.script_stamps.pop(old)
        for source in sources:
            stamp=(str(source),source.stat().st_mtime_ns,source.relative_to(document.asset_root).as_posix())
            if self.script_stamps.get(str(source))==stamp: continue
            target=self.directory/source.relative_to(document.asset_root); target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(source,target); self.script_stamps[str(source)]=stamp
        motions=motions_at(document,index); now=time.monotonic(); starts={}
        for effects in motions.values():
            for effect in effects:
                motion_key=(effect['source'],effect['target'],effect['effect'])
                starts[motion_key]=self.motion_starts.get(motion_key,now)
                effect['age']=now-starts[motion_key] if effect['loop'] else 0
        self.motion_starts=starts
        previous=document.state(index-1)
        forms=[state.get('_stage_forms',{}).get(face,'flat') for face in range(4)]
        forms[scene['stage_face']]=scene['stage_form']
        old_forms=[previous.get('_stage_forms',{}).get(face,'flat') for face in range(4)]
        turn=bool(new_step and scene['four_sides'] and not n['reset_visuals']
                  and 'stage_face' in (n['changes'].get('scene') or {}) and self.previous_face!=scene['stage_face'])
        layers,rules=self.renderer.playback_layers(document,index,self.directory,motions)
        template=document.template(index) or {}
        payload = dict(sequence=self.sequence,index=index,frame=[frame.x(),frame.y(),frame.width(),frame.height()],
            restart=new_step,stage_order=order['scene'],editor_mode=self.editor,
            screen_fade=template.get('screen_fade',0),
            script_bindings=bindings(document,index),script_revision=list(self.script_stamps.values()),asset_root=str(document.asset_root),
            forms=[core.stage.parchment.FORM_POSES[form] for form in forms],
            from_forms=[core.stage.parchment.FORM_POSES[form] for form in old_forms],form_duration=scene['stage_form_time'],reading_ui=scene['reading_ui'],
            scene_spec=dict(pose=scene,animations=motions.get('scene',[]),parent_size=[1600,900]),
            layers=layers,rules=rules,
            effect=dict(kind=n['effect'],duration=n['duration'],fade=n['fade'],strength=n['strength']),
            motion_duration=core.stage.node_duration(n,state),
            face=scene['stage_face'],from_face=self.previous_face if turn else scene['stage_face'],turn=turn,duration=scene['stage_turn_time'],
            four_sides=scene['four_sides'],scene_visible=scene['visible'],
            text=dict(body=dialogue['text'] if dialogue['visible'] else '',speaker=dialogue['speaker'],order=order['dialogue'],
                rect=[text.x()+pad,text.y()+pad+offset,max(1,text.width()-2*pad),max(1,text.height()-2*pad-offset)],
                font=str(document.asset_path(dialogue['font'])),latin=str(document.asset_path('assets/parchment/CourierPrime-Regular.ttf')),size=dialogue['size'],color=dialogue['color'],align=dialogue['align'],
                speed=dialogue['text_speed'] if dialogue['typewriter'] else 0,line_spacing=dialogue['line_spacing']),
            rule=dict(visible=dialogue['visible'] and dialogue['dialogue_style']=='reading',mode=dialogue['decoration_mode'],value=dialogue['decoration_value'],order=order['dialogue'],
                rect=[text.x()+pad,text.y()+dialogue['name_size']*1.75-20,text.width()-2*pad,40]),
            advance=n['advance'],delay=n['advance_delay'],anchor=n['delay_anchor'],allow_click=n['allow_click'])
        rule=next(((key,obj) for key,obj in state.items() if not key.startswith('_') and obj.get('decoration_enabled') and obj['visible']),None)
        if rule:
            target,obj=rule; rect=self.renderer.rect(target,obj,state)
            payload['rule']=dict(target=target,visible=True,mode=obj['decoration_mode'],value=obj['decoration_value'],order=order[target],rect=[rect.x(),rect.y(),rect.width(),rect.height()])
        payload['buttons']=[]
        for button in n.get('ui_buttons',[]):
            spec=dict(id=button['id'],rect=[button['x']*1600,button['y']*900,button['w']*1600,button['h']*900])
            if button['action'] in core.templates.READING_ACTIONS:spec['reading_button']=True
            stamps=[]
            for field in ('font','asset','hit_mask'):
                path=document.asset_path(button.get(field,''))
                stamps.append((str(path),path.stat().st_mtime_ns if path.is_file() else 0))
            digest=hashlib.sha256(json.dumps([button,stamps],sort_keys=True).encode()).hexdigest()[:20]
            for pose in ('normal','hover','pressed'):
                path=self.directory/('button_'+digest+'_'+pose+'.png')
                if not path.exists(): self.renderer.button_image(document,button,pose).save(str(path))
                spec[pose]=str(path)
            payload['buttons'].append(spec)
            spec['disabled']=button.get('disabled',False)
            if button.get('hit_mask') or button.get('hit_polygon'):
                mask=self.directory/('mask_'+digest+'.png')
                if not mask.exists(): self.renderer.button_mask(document,button).save(str(mask))
                spec['mask']=str(mask);spec['mask_threshold']=button.get('mask_threshold',.1)
        payload.update(self.packet_options)
        if payload.get('game_mode'):
            payload['text']['speed']*=payload.get('text_speed_scale',1.0)
        atomic_json(self.directory/'preview.json',payload)
        if new_step and not self.editor and not self.managed_audio: self.apply_audio(document,index)
        self.previous_face=scene['stage_face']; self.key=key
    def apply_audio(self,document,index,skip_sound=False):
        state=document.state(index); n=document.runtime_nodes(index)[index]
        explicit={cue['channel']:cue for cue in n['audio']}
        if n['kind'] in self.players: explicit[n['kind']]=dict(n,action='play')
        elif n['kind']=='stop': explicit[n['channel']]=dict(n,action='stop')
        for channel in self.players:
            self.audio_timers[channel].stop()
            if channel=='sound' and skip_sound:
                self.pending_audio.pop(channel,None)
                self.audio_cue(document,channel,dict(action='stop',fade=0))
                continue
            cue=explicit.get(channel)
            if cue is None and channel!='sound':
                inherited=state['_audio'].get(channel)
                if inherited and self.audio_sources.get(channel)!=inherited['asset']: cue=inherited
                elif not inherited and self.audio_sources.get(channel): cue=dict(action='stop',fade=0)
            if not cue: continue
            if cue.get('delay',0)>0:
                timer=self.audio_timers[channel]
                self.pending_audio[channel]=(document,channel,dict(cue)); timer.start(round(cue['delay']*1000))
            else: self.audio_cue(document,channel,cue)
    def audio_cue(self,document,channel,cue):
        cue=dict(cue); self.audio_levels[channel]=cue.get('volume',1.0)
        cue['volume']=cue.get('volume',1.0)*self.volume_scale.get(channel,1.0)
        player,output=self.players[channel],self.outputs[channel]
        animation=self.fades.pop(channel,None)
        if animation is not None: animation.stop(); animation.deleteLater()
        stop=cue.get('action')=='stop'; fade=cue.get('fade',0)
        if stop:
            self.audio_sources.pop(channel,None)
            if not fade: player.stop(); return
            initial,volume=output.volume(),0.0
        else:
            path=document.asset_path(cue['asset'])
            if not path.is_file(): return
            player.setSource(QUrl.fromLocalFile(str(path))); player.setLoops(QMediaPlayer.Infinite if cue.get('loop',channel!='sound') else QMediaPlayer.Once)
            self.audio_sources[channel]=cue['asset']; volume=cue.get('volume',.7); initial=0.0
            output.setVolume(initial if fade else volume); player.play()
        if fade:
            animation=QPropertyAnimation(output,b'volume',self); animation.setDuration(round(fade*1000)); animation.setStartValue(initial); animation.setEndValue(volume)
            if stop: animation.finished.connect(player.stop)
            animation.start(); self.fades[channel]=animation
    def poll(self):
        path=self.directory/'command.json'
        if not path.exists(): return
        try:
            command=json.loads(path.read_text())
            if command['sequence']!=self.last_command:
                self.last_command=command['sequence']
                if self.packet_options.get('game_mode'):
                    if command.get('revision')==self.sequence: self.gameCommand.emit(command['action'],command)
                    return
                if command['action']=='next': self.nextRequested.emit()
                elif command['action']=='button': self.buttonRequested.emit(str(command.get('id','')))
        except (OSError,ValueError,KeyError): pass
    def finished(self,code,*_):
        self.timer.stop()
        self.clear_fades()
        for timer in self.audio_timers.values(): timer.stop()
        self.pending_audio.clear()
        for player in self.players.values(): player.stop()
        self.audio_sources.clear()
        if code and not self.stopping:
            output=bytes(self.process.readAllStandardOutput()).decode('utf-8',errors='replace')
            self.failed.emit('演出预览退出：\n'+output[-1800:])
        self.closed.emit()
    def clear_fades(self):
        for animation in self.fades.values(): animation.stop(); animation.deleteLater()
        self.fades.clear()
    def stop(self):
        self.stopping = True
        self.timer.stop()
        self.clear_fades()
        for timer in self.audio_timers.values(): timer.stop()
        self.pending_audio.clear()
        if self.running:
            self.process.terminate()
            if not self.process.waitForFinished(1500): self.process.kill(); self.process.waitForFinished(1000)
        for player in self.players.values(): player.stop()
        self.audio_sources.clear(); self.key=None
        if self.session:
            self.session.cleanup(); self.session=None; self.directory=None
