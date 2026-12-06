"""A player session shared by in-template testing and standalone game playback."""
import copy
import hashlib
from pathlib import Path
from PySide6.QtCore import QObject,Signal,QStandardPaths,QAbstractAnimation,QTimer
from PySide6.QtMultimedia import QMediaPlayer
from .document import Document
from .game_state import GameState
from .game_pages import page_document,reading_log_page
import hs_core as core
import hs_flow as flow
from .flow_runtime import RouteDocument,validate_position


class GameSession(QObject):
    viewChanged=Signal(object,int)
    finished=Signal()
    error=Signal(str)
    def __init__(self,document,playback=None,directory=None,parent=None,editor_preview=False):
        super().__init__(parent)
        self.editor_preview=editor_preview
        self.document=Document(copy.deepcopy(document.doc),path=document.path,asset_root=document.asset_root)
        ident=self.document.doc.get('game_ui',{}).get('id') or self.document.doc['nodes'][0]['id']
        folder=Path(directory) if directory else Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))/'games'/hashlib.sha256(ident.encode()).hexdigest()[:20]
        self.state=GameState(self.document,folder);self.playback=playback
        self.index=0;self.page='';self.history=[];self.offset=0;self.selected='';self.message='';self.options={};self.view=None;self.story_history=[];self.paused_timers={}
        self.graph=flow.get(self.document.doc);self.cursor='';self.pending_choice='';self.trail=[];self.route_document=None;self.view_index=0
        self.reading_enabled=any(core.templates.has_reading_buttons(t) for t in self.document.doc.get('ui_templates',{}).values())
        self.reading_mode='';self.dialogue_log=[];self.return_to_story=False;self.auto_snapshot={}
        self.auto_timer=QTimer(self);self.auto_timer.setSingleShot(True);self.auto_timer.timeout.connect(self.advance_after_voice)
        if playback:
            playback.managed_audio=True;playback.gameCommand.connect(self.command)
    def start(self): self.show_page('main_menu',False)
    def _publish(self,document,index,position=None):
        position=position or {}
        self.options=dict(game_mode=True,game_page=bool(self.page),game_title=self.document.doc['title'],fullscreen=self.state.settings['fullscreen'],text_speed_scale=self.state.settings['text_speed'],start_time=position.get('elapsed',0),revealed=position.get('revealed',False) or self.reading_mode=='skip',reading_mode=self.reading_mode,reading_log=self.page=='log')
        self.view=document;self.view_index=index
        p=self.playback
        if p:
            p.packet_options=self.options;p.volume_scale={k:self.state.settings[k] for k in ('music','ambience','sound')}
            if p.editor:
                p.flush_timer.stop();p.pending=None;p.current=None
                p.set_transport(playing=not bool(self.page),time=position.get('elapsed',0),active=True)
            if not p.running: p.start(document,index)
            else:
                p.previous_face=document.state(index-1)['scene']['stage_face'];p.update(document,index,force=True)
        self.viewChanged.emit(document,index)
    def show_page(self,role,push=True):
        if push and self.page and self.page!=role: self.history.append((self.page,self.offset,self.selected))
        self.page=role;self.offset=0;self.selected='';self.message='';self.refresh_page()
    def refresh_page(self):
        if self.page=='log':
            body=self.route_document.state(len(self.trail)-1)['dialogue']
            page=reading_log_page(self.document,self.dialogue_log,body)
        else: page=page_document(self.document,self.page,self.state,self.offset,self.selected,self.message)
        self._publish(page,0)
    def start_at(self,step):
        problems=flow.validate(self.document.doc)
        if problems:raise ValueError(problems[0])
        self.reset_audio();self.stop_reading();self.dialogue_log.clear();self.trail=flow.preview_trail(self.document.doc,step)[:-1]
        self.cursor=flow.owner(self.graph,step);self.pending_choice='';self.route_document=RouteDocument(self.document,self.trail);self.enter_story(step)
    def snapshot_route(self):
        if self.trail:
            self.state.position['route']=dict(trail=list(self.trail),cursor=self.cursor,choice=self.pending_choice)
    def show_story(self,index,position=None):
        self.page='';self.history=[];self.index=index;self.return_to_story=False
        if self.route_document is None:
            self.trail=[n['id'] for n in self.document.doc['nodes'][:index+1]]
            self.cursor=flow.owner(self.graph,self.trail[-1]);self.route_document=RouteDocument(self.document,self.trail)
        self.route_document.choice(flow.node(self.graph,self.pending_choice) if self.pending_choice else None)
        self.show_reading(position)
    def show_reading(self,position=None):
        route=self.route_document;index=len(self.trail)-1
        can_skip=self.trail[-1] in self.state.read_steps
        if self.reading_mode=='skip' and not can_skip:self.stop_reading()
        route.reading_buttons={}
        if self.reading_enabled and not self.pending_choice:
            for button in route.runtime_nodes(index)[index].get('ui_buttons',[]):
                action=button['action']
                if action not in core.templates.READING_ACTIONS:continue
                enabled=action!='reading_skip' or can_skip
                active=action=='reading_'+self.reading_mode
                route.reading_buttons[button['id']]=dict(disabled=not enabled,
                    color=button.get('hover_color',button['color']) if active else button['color'])
        if not route.reading_buttons:self.stop_reading()
        self._publish(route,index,position)
    def stop_reading(self):
        self.reading_mode='';self.auto_timer.stop()
    def reading_action(self,action,snapshot):
        if action in ('auto','skip'):
            active=self.reading_mode==action
            self.stop_reading()
            if not active:self.reading_mode=action
            self.show_reading(snapshot)
        else: self.pause(snapshot,action)
    def voice_pending(self):
        if not self.playback:return False
        player=self.playback.players.get('sound')
        if player is None:return False
        node=self.route_document.runtime_nodes()[-1]
        cue=next((cue for cue in node['audio'] if cue['channel']=='sound' and cue['action']=='play' and not cue['loop']),None)
        if cue is None:return False
        return self.playback.audio_timers['sound'].isActive() or (
            self.playback.audio_sources.get('sound')==cue['asset'] and
            (player.playbackState()==QMediaPlayer.PlayingState or player.mediaStatus()==QMediaPlayer.LoadingMedia))
    def advance_after_voice(self):
        if self.reading_mode!='auto' or self.page:return
        if self.voice_pending():self.auto_timer.start(80)
        else:self.command('next',self.auto_snapshot)
    def enter_story(self,step):
        self.index=self.state.index_for({'node':step})
        self.pending_choice='';self.trail.append(step)
        if self.route_document is None:self.route_document=RouteDocument(self.document)
        self.route_document.append(step);self.state.enter(self.index);self.snapshot_route();self.state.save('auto');self.show_story(self.index)
        if self.playback:self.playback.apply_audio(self.route_document,len(self.trail)-1,skip_sound=self.reading_mode=='skip')
    def follow(self,destination,snapshot=None):
        visited=set()
        while destination:
            if destination=='end':self.activate('main_menu');return
            if destination.startswith('page:'):self.show_page(destination[5:]);return
            if destination.startswith('action:'):self.activate(destination[7:]);return
            if destination=='entry':
                destination=flow.target(self.graph,'entry')
                if 'entry' in visited:raise ValueError('流程出现无等待循环')
                visited.add('entry');continue
            value=flow.node(self.graph,destination)
            if not value:raise ValueError('流程目标不存在')
            if value['kind']=='story':self.cursor=destination;self.enter_story(value['steps'][0]);return
            if value['kind']=='choice':
                if not self.trail:raise ValueError('选项前需要至少一段剧情')
                self.pending_choice=destination;self.state.position.update(elapsed=(snapshot or {}).get('elapsed',0),revealed=True)
                self.snapshot_route();self.state.save('auto');self.show_story(self.index,self.state.position);return
            if value['kind']=='end':self.activate('main_menu');return
            if destination in visited:raise ValueError('流程出现无等待循环')
            visited.add(destination);destination=flow.target(self.graph,destination)
        raise ValueError('当前流程出口尚未连接，请在游戏流程窗口连接后再试玩')
    def next(self,snapshot=None):
        self.auto_timer.stop()
        if self.page or self.pending_choice:return
        current=flow.node(self.graph,self.cursor)
        if current is None:return
        if self.reading_enabled:
            body=self.route_document.state(len(self.trail)-1)['dialogue']
            entry=(body['speaker'],body['text'])
            if body['visible'] and body['text'].strip() and (not self.dialogue_log or self.dialogue_log[-1]!=entry):
                self.dialogue_log.append(entry)
            if self.route_document.reading_buttons:self.state.mark_read(self.trail[-1])
        pos=current['steps'].index(self.document.doc['nodes'][self.index]['id'])
        if pos+1<len(current['steps']):self.enter_story(current['steps'][pos+1])
        else:self.follow(flow.target(self.graph,self.cursor),snapshot)
    def choose(self,option):
        if not self.pending_choice:return
        value=flow.node(self.graph,self.pending_choice)
        if option not in {o['id'] for o in value['options']}:raise ValueError('选项不存在')
        destination=flow.target(self.graph,self.pending_choice,option)
        if destination is None:raise ValueError('此选项尚未连接剧情')
        self.follow(destination)
    def restore_position(self,position):
        validate_position(self.document,position)
        route=position.get('route')
        if route:
            self.trail=list(route['trail']);self.cursor=flow.owner(self.graph,position['node']);self.pending_choice=route.get('choice','')
        else:
            index=self.state.index_for(position)
            self.trail=[n['id'] for n in self.document.doc['nodes'][:index+1]];self.cursor=flow.owner(self.graph,position['node']);self.pending_choice=''
        self.route_document=RouteDocument(self.document,self.trail)
        self.state.position=copy.deepcopy(position);self.snapshot_route()
        self.show_story(self.state.index_for(position),position)
    def pause(self,snapshot,role='pause'):
        if self.page: self.back();return
        self.stop_reading();self.return_to_story=role!='pause'
        audio={}
        if self.playback:
            for channel,player in self.playback.players.items(): audio[channel]=player.position();player.pause()
            self.paused_timers={c:t.remainingTime() for c,t in self.playback.audio_timers.items() if t.isActive()}
            for timer in self.playback.audio_timers.values():timer.stop()
            for fade in self.playback.fades.values():
                if fade.state()==QAbstractAnimation.Running:fade.pause()
        self.state.position.update(elapsed=max(0,float(snapshot.get('elapsed',0))),revealed=bool(snapshot.get('revealed',False)),audio=audio)
        self.state.save('auto');self.show_page(role,False)
    def back(self):
        if self.page in ('gallery','save') and self.selected:
            self.selected='';self.refresh_page()
        elif self.history:
            self.page,self.offset,self.selected=self.history.pop();self.message='';self.refresh_page()
        elif (self.page=='pause' or self.return_to_story) and self.state.position: self.activate('continue')
        elif self.page!='main_menu': self.show_page('main_menu',False)
    def reset_audio(self):
        self.paused_timers={}
        if not self.playback:return
        self.playback.clear_fades();self.playback.pending_audio.clear()
        for timer in self.playback.audio_timers.values():timer.stop()
        for player in self.playback.players.values():player.stop()
        self.playback.audio_sources.clear()
    def activate(self,action):
        if action=='new_game':
            problems=flow.validate(self.document.doc)
            if problems:raise ValueError(problems[0])
            self.story_history=[];self.dialogue_log.clear();self.stop_reading()
            self.reset_audio();self.trail=[];self.cursor='';self.pending_choice='';self.route_document=RouteDocument(self.document)
            destination=flow.target(self.graph,'entry');value=flow.node(self.graph,destination)
            start=self.document.doc.get('game_ui',{}).get('start')
            if value and start in value.get('steps',[]) and flow.linear(self.document.doc):
                index=self.state.index_for({'node':start});self.trail=[n['id'] for n in self.document.doc['nodes'][:index]]
                self.route_document=RouteDocument(self.document,self.trail)
            self.follow(destination)
        elif action=='continue' and self.state.position:
            self.restore_position(self.state.position)
            if self.playback:
                paused=any(p.playbackState()==QMediaPlayer.PausedState for p in self.playback.players.values())
                for player in self.playback.players.values():
                    if player.playbackState()==QMediaPlayer.PausedState:player.play()
                for channel,ms in self.paused_timers.items():self.playback.audio_timers[channel].start(ms)
                for fade in self.playback.fades.values():
                    if fade.state()==QAbstractAnimation.Paused:fade.resume()
                if not paused and not self.paused_timers:self.restore_audio(self.state.position)
                self.paused_timers={}
        elif action=='main_menu':
            if self.editor_preview:self.stop();return
            self.reset_audio();self.stop_reading();self.return_to_story=False;self.history=[];self.show_page('main_menu',False)
        elif action in ('load','settings','gallery','save'):self.show_page(action)
        elif action=='back':self.back()
        elif action=='quit':self.stop()
    def restore_audio(self,position):
        if not self.playback:return
        self.playback.apply_audio(self.route_document,len(self.trail)-1)
        for channel,timer in self.playback.audio_timers.items():
            if not timer.isActive():continue
            remaining=timer.remainingTime()-round(position.get('elapsed',0)*1000)
            if remaining>0:timer.start(remaining)
            else:
                timer.stop();self.playback.audio_cue(*self.playback.pending_audio.pop(channel))
        for channel,ms in position.get('audio',{}).items():
            if channel in self.playback.players:self.playback.players[channel].setPosition(ms)
    def button(self,ident,snapshot=None):
        if self.view is None:return
        button=next((b for b in self.view.runtime_nodes(self.view_index)[self.view_index].get('ui_buttons',[]) if b['id']==ident),None)
        if not button or button.get('disabled'):return
        source_page=self.page
        if not self.page and button['action'] in ('load','save','settings','gallery','main_menu'):self.pause(snapshot or {})
        command=button.get('command','')
        try:
            if not self.page and button['action'] in core.templates.READING_ACTIONS:
                self.reading_action(button['action'][8:],snapshot or {})
            elif command.startswith('flow:'):
                self.choose(command[5:])
            elif source_page and not command and any(e['source']=='page:'+source_page and e['port']==ident for e in self.graph['edges']):
                destination=flow.target(self.graph,'page:'+source_page,ident)
                if destination=='entry':self.activate('new_game')
                else:
                    value=flow.node(self.graph,destination)
                    if source_page=='main_menu' and value and value.get('kind')=='story':
                        self.reset_audio();self.dialogue_log.clear();self.trail=[];self.pending_choice='';self.route_document=RouteDocument(self.document)
                    self.follow(destination)
            elif command.startswith('setting:'):
                _,field,direction=command.split(':');value=self.state.settings[field]
                self.state.settings[field]=not value if field=='fullscreen' else round(max(.25 if field=='text_speed' else 0,min(3 if field=='text_speed' else 1,value+(.25 if field=='text_speed' else .1)*(1 if direction=='+' else -1))),2)
                self.state.persist()
                if self.playback:
                    for channel,output in self.playback.outputs.items():output.setVolume(self.playback.audio_levels.get(channel,1)*self.state.settings[channel])
                self.refresh_page()
            elif command.startswith('slot:'):
                _,action,slot=command.split(':')
                if action=='save':
                    if (self.state.directory/('slot_'+slot+'.json')).exists():self.selected=slot
                    else:self.state.save(slot);self.message='已保存到存档 '+slot
                    self.refresh_page()
                else:
                    position=self.state.load(slot);self.reset_audio();self.dialogue_log.clear();self.restore_position(position)
                    self.restore_audio(position)
            elif command.startswith('confirm_save:'):
                slot=command.split(':')[1];self.state.save(slot);self.selected='';self.message='已保存到存档 '+slot;self.refresh_page()
            elif command=='cancel_save':self.selected='';self.refresh_page()
            elif command.startswith('offset:'):self.offset=int(command.split(':')[1]);self.refresh_page()
            elif command.startswith('cg:'):self.selected=command[3:];self.refresh_page()
            elif not self.page and button['action']=='next':self.next(snapshot)
            elif button['action'] in core.templates.GAME_ACTIONS or self.page or button['action']=='quit':self.activate(button['action'])
            else:
                index=core.templates.route(button,self.document.doc['nodes'],self.index,self.story_history)
                if index is None:self.stop()
                else:
                    step=self.document.doc['nodes'][index]['id'];self.cursor=flow.owner(self.graph,step)
                    if button['action']=='back' and step in self.trail:
                        pos=len(self.trail)-1-self.trail[::-1].index(step)
                        self.trail=self.trail[:pos];self.route_document=RouteDocument(self.document,self.trail)
                    self.enter_story(step)
        except (OSError,ValueError) as error:
            self.message=str(error)
            if self.page:self.refresh_page()
            self.error.emit(str(error))
    def command(self,action,data):
        try:
            if action=='next':self.next(data)
            elif action=='auto_next':
                self.auto_snapshot=data;self.advance_after_voice()
            elif action=='button':self.button(data.get('id',''),data)
            elif action=='pause':
                if self.editor_preview:self.stop()
                else:self.pause(data)
            elif action=='back':self.back()
        except (OSError,ValueError) as error:self.error.emit(str(error))
    def stop(self):
        self.stop_reading()
        if self.playback:self.playback.stop()
        self.finished.emit()
