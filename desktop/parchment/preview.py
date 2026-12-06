"""Resizable composition preview; the same images feed the Godot stage."""
import copy
import hashlib
import json
import math
import time
from pathlib import Path
from PySide6.QtCore import Qt, QRectF, QPointF, Signal, QSize, QTimer
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QPainter, QPen, QPolygonF, QTextDocument, QTextOption, QTransform, QPainterPath,QAction,QKeySequence
from PySide6.QtWidgets import QWidget,QSizePolicy,QApplication,QHBoxLayout,QToolButton,QSlider,QLabel,QMessageBox,QMenu
import hs_core as core

WIDTH, HEIGHT = 1600, 900


class Renderer:
    def __init__(self): self.images = {}; self.fonts = {}; self.form_images={}

    def image(self, document, asset):
        path = document.asset_path(asset)
        stamp = path.stat().st_mtime_ns if path.is_file() else 0
        key = (str(path),stamp)
        if key not in self.images:
            if len(self.images)>150: self.images.clear()
            self.images[key] = QImage(str(path)) if stamp else QImage()
        return self.images[key]

    def font(self, document, asset, size):
        path = document.asset_path(asset) if asset else None
        name = 'PingFang SC'
        if path and path.is_file():
            key = str(path)
            if key not in self.fonts:
                ident = QFontDatabase.addApplicationFont(key)
                self.fonts[key] = QFontDatabase.applicationFontFamilies(ident)[0] if ident >= 0 else name
            name = self.fonts[key]
        font = QFont(name); font.setPixelSize(max(8,round(size))); return font

    def rect(self, target, obj, state):
        pw,ph,px,py = WIDTH,HEIGHT,0,0
        if core.stage.in_scene(target,obj):
            parent = state['scene']; px,py = parent['x']*WIDTH,parent['y']*HEIGHT; pw,ph = parent['w']*WIDTH,parent['h']*HEIGHT
        w,h = obj['w']*pw,obj['h']*ph
        return QRectF(px+obj['x']*pw-w*obj['anchor_x'],py+obj['y']*ph-h*obj['anchor_y'],w,h)

    def draw_image(self,painter,image,rect,obj):
        if image.isNull():
            painter.setPen(QColor('#8b8d87')); painter.drawText(rect,Qt.AlignCenter,'素材缺失'); return
        if '_scroll_left' in obj or '_film_offset' in obj or obj.get('_blur',0)>0:
            key=('effect',image.cacheKey(),rect.width(),rect.height(),obj.get('fit'),obj.get('image_zoom'),obj.get('image_x'),obj.get('image_y'),obj.get('_blur',0))
            if key not in self.form_images:
                if len(self.form_images)>16: self.form_images.clear()
                neutral={k:v for k,v in obj.items() if k not in ('_blur','_scroll_left','_film_offset')}
                surface=QImage(max(1,round(rect.width())),max(1,round(rect.height())),QImage.Format_ARGB32_Premultiplied); surface.fill(Qt.transparent)
                layer=QPainter(surface); self.draw_image(layer,image,QRectF(surface.rect()),neutral); layer.end()
                if obj.get('_blur',0)>0:
                    blurred=QImage(surface.size(),surface.format()); blurred.fill(Qt.transparent); layer=QPainter(blurred); layer.setCompositionMode(QPainter.CompositionMode_Plus)
                    for x in (-1,0,1):
                        for y in (-1,0,1):
                            layer.setOpacity(.2 if x==0 and y==0 else .1); layer.drawImage(QPointF(x*obj['_blur'],y*obj['_blur']),surface)
                    layer.end(); surface=blurred
                self.form_images[key]=surface
            surface=self.form_images[key]; x,y=obj.get('_film_offset',(obj.get('_scroll_left',0),0))
            shift_x,shift_y=round(x*rect.width()),round(y*rect.height())
            painter.save(); painter.setClipRect(rect,Qt.IntersectClip)
            for dx in ([0,rect.width()] if shift_x else [0]):
                for dy in ([0,rect.height()] if shift_y else [0]):
                    painter.drawImage(rect.translated(dx-shift_x,dy-shift_y),surface)
            painter.restore(); return
        source = QRectF(image.rect())
        fit = obj.get('fit','cover')
        if fit == 'cover':
            scale = max(rect.width()/image.width(),rect.height()/image.height())*obj.get('image_zoom',1)
            w,h = rect.width()/scale,rect.height()/scale
            source = QRectF((image.width()-w)*obj.get('image_x',.5),(image.height()-h)*obj.get('image_y',.5),w,h)
        elif fit in ('contain','native'):
            scale = min(rect.width()/image.width(),rect.height()/image.height()) if fit=='contain' else 1
            scale *= obj.get('image_zoom',1)
            w,h = image.width()*scale,image.height()*scale
            rect = QRectF(rect.x()+(rect.width()-w)*obj.get('image_x',.5),rect.y()+(rect.height()-h)*obj.get('image_y',.5),w,h)
        painter.drawImage(rect,image,source)

    def draw_object(self,painter,document,target,obj,state,elapsed=0,decoration=True):
        if not obj.get('visible'): return
        rect = self.rect(target,obj,state)
        painter.save()
        if core.stage.in_scene(target,obj): painter.setClipRect(self.rect('scene',state['scene'],state))
        painter.setOpacity(obj['alpha'])
        center = QPointF(rect.x()+rect.width()*obj['anchor_x'],rect.y()+rect.height()*obj['anchor_y']); painter.translate(center); painter.rotate(obj['rotate'])
        painter.scale(-obj['zoom'] if obj['mirror'] else obj['zoom'],obj['zoom']); painter.translate(-center)
        painter.setClipRect(rect,Qt.IntersectClip)
        if obj['box']: painter.fillRect(rect,QColor(obj['background']))
        if obj.get('frame'): self.draw_image(painter,self.image(document,obj['frame']),rect,dict(fit='stretch'))
        if obj.get('asset'):
            if target=='scene.image' and state['scene']['stage_form']!='flat':
                image=self.image(document,obj['asset'])
                key=(image.cacheKey(),rect.width(),rect.height(),state['scene']['stage_form'],obj['fit'],obj['image_zoom'],obj['image_x'],obj['image_y'],obj.get('_blur',0),obj.get('_scroll_left',0))
                if key not in self.form_images:
                    if len(self.form_images)>16: self.form_images.clear()
                    surface=QImage(max(1,round(rect.width())),max(1,round(rect.height())),QImage.Format_ARGB32_Premultiplied); surface.fill(Qt.black)
                    layer=QPainter(surface); self.draw_image(layer,image,QRectF(surface.rect()),obj); layer.end()
                    self.form_images[key]=self.form_image(surface,state['scene']['stage_form'])
                painter.drawImage(rect,self.form_images[key])
            else: self.draw_image(painter,self.image(document,obj['asset']),rect,obj)
        pad = obj['padding']; body = rect.adjusted(pad,pad,-pad,-pad)
        if obj.get('decoration_enabled') and decoration:
            painter.setPen(QPen(QColor(obj['color']),max(1,obj['border_width'])))
            for trace in core.stage.decoration.traces(obj['decoration_mode'],body.width(),elapsed,obj['decoration_value']):
                painter.drawPolyline(QPolygonF([QPointF(body.x()+x,body.center().y()+dy) for x,dy in trace]))
        if target=='dialogue':
            font = self.font(document,obj.get('name_font') or obj['font'],obj['name_size'])
            painter.setFont(font); painter.setPen(QColor(obj.get('name_color',obj['color'])))
            if obj['speaker'] and obj['name_visible']:
                painter.drawText(body,Qt.AlignTop|{'left':Qt.AlignLeft,'center':Qt.AlignHCenter,'right':Qt.AlignRight}[obj['name_align']],obj['speaker'])
            if obj['dialogue_style']=='reading':
                if decoration:
                    y = rect.y()+obj['name_size']*1.75
                    painter.setPen(QPen(QColor(obj['color']),1))
                    for trace in core.stage.decoration.traces(obj['decoration_mode'],body.width(),elapsed,obj['decoration_value']):
                        painter.drawPolyline(QPolygonF([QPointF(body.x()+x,y+dy) for x,dy in trace]))
                body.setTop(body.top()+obj['name_size']*2.5)
            elif obj['speaker'] and obj['name_visible']: body.setTop(body.top()+obj['size']+12)
            if obj['portrait_visible'] and obj.get('portrait'):
                side = min(body.height(),150); portrait = QRectF(body.right()-side,body.top(),side,side)
                self.draw_image(painter,self.image(document,obj['portrait']),portrait,dict(fit='contain'))
                body.setRight(portrait.left()-20)
        if obj.get('text'):
            text = QTextDocument(); text.setDocumentMargin(0); text.setDefaultFont(self.font(document,obj['font'],obj['size']))
            text.setPlainText(obj['text']); text.setTextWidth(max(1,body.width()))
            option = text.defaultTextOption(); option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
            option.setAlignment({'left':Qt.AlignLeft,'center':Qt.AlignHCenter,'right':Qt.AlignRight}[obj['align']]); text.setDefaultTextOption(option)
            painter.translate(body.topLeft())
            from PySide6.QtGui import QAbstractTextDocumentLayout, QPalette
            context = QAbstractTextDocumentLayout.PaintContext(); context.palette.setColor(QPalette.Text,QColor(obj['color']))
            text.documentLayout().draw(painter,context)
            painter.translate(-body.topLeft())
        if target!='scene.image': self.blink(painter,rect,obj.get('_blink',0))
        if target!='scene.image' and obj['border']:
            r=rect.adjusted(1,1,-1,-1); self.border(painter,[r.topLeft(),r.topRight(),r.bottomRight(),r.bottomLeft()],obj)
        painter.restore()

    def blink(self,painter,rect,closure):
        if closure<=0: return
        painter.save(); painter.setPen(Qt.NoPen); painter.setBrush(Qt.black)
        for points in core.stage.blink_polygons(closure,rect.width(),rect.height()):
            painter.drawPolygon(QPolygonF([QPointF(rect.x()+x,rect.y()+y) for x,y in points]))
        painter.restore()

    def curtain(self,painter,rect,scene):
        effect,phase=scene.get('_curtain',('curtain_close',1 if scene.get('curtain_closed') else 0))
        progress,lines=core.stage.curtain.geometry(effect,phase)
        if progress<=0: return
        def points(values): return QPolygonF([QPointF(rect.x()+x*rect.width(),rect.y()+y*rect.height()) for x,y in values])
        painter.save(); painter.setClipRect(rect); painter.setPen(Qt.NoPen); painter.setBrush(Qt.black)
        for polygon in core.stage.curtain.covers(progress,lines): painter.drawPolygon(points(polygon))
        painter.setPen(QPen(Qt.white,1)); painter.setBrush(Qt.NoBrush)
        for line in lines: painter.drawPolyline(points(line))
        painter.drawRect(rect.adjusted(.5,.5,-.5,-.5)); painter.restore()

    def border(self,painter,points,obj,force=False):
        motion=obj.get('_border_motion')
        if motion:
            effect,phase,amount=motion
            if effect=='border_shake': points=[p+QPointF(math.sin(phase)*amount,math.cos(phase)*amount) for p in points]
            else:
                rough=[]
                for i,a in enumerate(points):
                    b=points[(i+1)%len(points)]
                    for j in range(16):
                        p=a+(b-a)*(j/16); wobble=math.sin(int(phase*2)+i*17+j*9)*amount*.35
                        rough.append(p+QPointF(wobble if a.x()==b.x() else 0,wobble if a.y()==b.y() else 0))
                points=rough
        painter.setPen(QPen(QColor('#ededdf' if force else obj['border_color']),1 if force else obj['border_width']))
        painter.setBrush(Qt.NoBrush); painter.drawPolygon(QPolygonF(points))

    def form_image(self,image,form):
        result=QImage(image.size(),QImage.Format_ARGB32_Premultiplied); result.fill(Qt.black)
        painter=QPainter(result); painter.setRenderHint(QPainter.SmoothPixmapTransform)
        for points,(left,right) in core.stage.parchment.form_panels(form,image.width(),image.height()):
            if right-left<.1: continue
            source=QPolygonF([QPointF(left,0),QPointF(right,0),QPointF(right,image.height()),QPointF(left,image.height())])
            destination=QPolygonF([QPointF(*p) for p in points]); transform=QTransform()
            if QTransform.quadToQuad(source,destination,transform):
                painter.save(); clip=QPainterPath(); clip.addPolygon(destination); painter.setClipPath(clip)
                painter.setTransform(transform,True); painter.drawImage(0,0,image); painter.restore()
        painter.end(); return result

    def draw_turn(self,painter,document,index,state,turn):
        scene=state['scene']; frame=self.rect('scene',scene,state); width,height=frame.width(),frame.height()
        rotation,camera=core.stage.parchment.turn_pose(*turn,width)
        painter.save(); painter.setClipRect(frame)
        for face in range(4):
            angle=math.radians(rotation+90*face); c,s=math.cos(angle),math.sin(angle)
            if c*camera<=width*.5: continue
            face_state=copy.deepcopy(state)
            if face!=scene['stage_face']:
                for target,obj in face_state.items():
                    if core.stage.parchment.nested(target,obj): obj['visible']=False
                face_state.update(copy.deepcopy(state.get('_stage_faces',{}).get(face,{})))
            face_state['scene']['stage_form']=state.get('_stage_forms',{}).get(face,'flat')
            face_state['scene.image']['_blink']=0
            texture=self.render(document,index,face_state,part='face').copy(frame.toRect())
            source=QPolygonF([QPointF(0,0),QPointF(texture.width(),0),QPointF(texture.width(),texture.height()),QPointF(0,texture.height())])
            destination=QPolygonF()
            for x,y in [(0,0),(width,0),(width,height),(0,height)]:
                local=x-width*.5; depth=(camera-(-local*s+width*.5*c))/(width*1.875)
                destination.append(QPointF(frame.center().x()+(local*c+width*.5*s)/depth,frame.center().y()+(y-height*.5)/depth))
            transform=QTransform()
            if QTransform.quadToQuad(source,destination,transform):
                painter.save(); painter.setTransform(transform,True); painter.drawImage(0,0,texture); painter.restore()
        painter.restore()

    def render(self,document,index,state=None,part='all',decoration=True,hide_dialogue=False,turn=None,button_styles=None):
        state = state or document.state(index)
        image = QImage(WIDTH,HEIGHT,QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent if part=='overlay' else Qt.black)
        painter = QPainter(image); painter.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        scene = state['scene']
        for target in core.stage.layer_order(state):
            nested = target=='scene' or core.stage.in_scene(target,state[target])
            if part=='face' and not nested or part=='overlay' and nested: continue
            if turn and nested:
                if target=='scene' and scene['visible']: self.draw_turn(painter,document,index,state,turn)
                continue
            obj = dict(state[target],text='') if hide_dialogue and target=='dialogue' else state[target]
            if target=='scene': obj=dict(obj,border=False)
            self.draw_object(painter,document,target,obj,state,decoration=decoration)
            if target=='scene.image' and part!='overlay' and scene['visible'] and obj['visible']:
                frame=self.rect('scene',scene,state); picture=obj
                r=self.rect('scene.image',picture,state)
                painter.save(); painter.setClipRect(frame); painter.setOpacity(picture['alpha'])
                if scene['stage_form']!='flat':
                    for points,(left,right) in core.stage.parchment.form_panels(scene['stage_form'],r.width(),r.height()):
                        if right-left>.1: self.border(painter,[QPointF(x+r.x(),y+r.y()) for x,y in points],picture,force=True)
                elif picture['border']:
                    r=r.adjusted(1,1,-1,-1); self.border(painter,[r.topLeft(),r.topRight(),r.bottomRight(),r.bottomLeft()],picture)
                painter.restore()
        if part!='overlay' and scene['visible']:
            frame=self.rect('scene',scene,state); inset=4*frame.width()/1280
            self.blink(painter,frame.adjusted(inset,inset,-inset,-inset),state['scene.image'].get('_blink',0))
        if scene['reading_ui']:
            frame = self.rect('scene',scene,state); painter.setPen(QPen(QColor('#ededdf'),1)); painter.setBrush(Qt.NoBrush)
            if part!='overlay' and not turn:
                r=frame.adjusted(4,4,-5,-5)
                self.border(painter,[r.topLeft(),r.topRight(),r.bottomRight(),r.bottomLeft()],state['scene.image'],force=True)
            if part!='face':
                scale = min(WIDTH/1280,HEIGHT/800); left,top = (WIDTH-1280*scale)/2,(HEIGHT-800*scale)/2
                painter.drawRect(QRectF(left,top,1280*scale-1,800*scale-1))
                painter.drawLine(QPointF(left,frame.bottom()-1),QPointF(left+1280*scale-1,frame.bottom()-1))
        if part=='all' and scene['visible']:
            if scene['border']:
                r=self.rect('scene',scene,state).adjusted(1,1,-1,-1)
                painter.setOpacity(scene['alpha']); self.border(painter,[r.topLeft(),r.topRight(),r.bottomRight(),r.bottomLeft()],scene); painter.setOpacity(1)
            self.curtain(painter,self.rect('scene',scene,state),scene)
        if part=='all':
            for button in document.runtime_nodes(index)[index].get('ui_buttons',[]):
                rect=QRectF(button['x']*WIDTH,button['y']*HEIGHT,button['w']*WIDTH,button['h']*HEIGHT)
                style=button_styles.get(button['id'],'normal') if button_styles else 'normal'
                painter.drawImage(rect,self.button_image(document,button,style))
        painter.end()
        return image

    def button_image(self,document,button,state='normal'):
        image=QImage(max(1,round(button['w']*WIDTH)),max(1,round(button['h']*HEIGHT)),QImage.Format_ARGB32_Premultiplied); image.fill(Qt.transparent)
        if state=='normal' and button.get('hover_only'): return image
        painter=QPainter(image); rect=QRectF(image.rect())
        if button.get('hit_mask') and state!='normal':
            painter.drawImage(rect,self.image(document,button['hit_mask']))
            painter.setCompositionMode(QPainter.CompositionMode_SourceIn); painter.fillRect(rect,Qt.black)
            painter.setCompositionMode(QPainter.CompositionMode_SourceOver)
        if button['box']: painter.fillRect(rect,QColor(button['background'] if state=='normal' else button[state+'_background']))
        if button.get('asset'):
            picture=rect.adjusted(0,0,0,-max(42,button['size']*1.6)) if button.get('thumbnail') else rect
            self.draw_image(painter,self.image(document,button['asset']),picture,dict(fit='cover'))
        if button['border']:
            painter.setPen(QPen(QColor(button['border_color']),button['border_width'])); painter.drawRect(rect.adjusted(.5,.5,-.5,-.5))
        painter.setFont(self.font(document,button['font'],button['size'])); painter.setPen(QColor(button.get(state+'_color',button['color'])))
        align={'left':Qt.AlignLeft,'center':Qt.AlignHCenter,'right':Qt.AlignRight}[button['align']]
        pad=button['padding']; text=button['text']
        if button.get('vertical'): text='\n'.join(text)
        if button.get('hover_only'):
            metrics=painter.fontMetrics(); lines=text.splitlines() or ['']; width=max(metrics.horizontalAdvance(line) for line in lines)+12
            height=metrics.lineSpacing()*len(lines)+8
            rect=QRectF(image.width()*button.get('label_x',.5)-width/2,image.height()*button.get('label_y',.5)-height/2,width,height)
            align=Qt.AlignHCenter
        elif button.get('thumbnail'):rect.setTop(rect.bottom()-max(42,button['size']*1.6))
        painter.drawText(rect.adjusted(pad,pad,-pad,-pad),align|Qt.AlignVCenter,text); painter.end()
        return image

    def button_mask(self,document,button):
        width,height=max(1,round(button['w']*WIDTH)),max(1,round(button['h']*HEIGHT))
        image=QImage(width,height,QImage.Format_ARGB32_Premultiplied); image.fill(Qt.transparent)
        painter=QPainter(image)
        if button.get('hit_mask'): painter.drawImage(QRectF(image.rect()),self.image(document,button['hit_mask']))
        else: painter.fillRect(image.rect(),Qt.white)
        polygon=button.get('hit_polygon',[])
        if polygon:
            path=QPainterPath(); path.addPolygon(QPolygonF([QPointF(p[0]*width,p[1]*height) for p in polygon]))
            painter.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            clip=QImage(image.size(),image.format());clip.fill(Qt.transparent)
            brush=QPainter(clip);brush.fillPath(path,Qt.white);brush.end();painter.drawImage(0,0,clip)
        painter.end();return image

    def face_images(self,document,index):
        state = document.state(index); frame = self.rect('scene',state['scene'],state).toRect()
        result = []
        for face in range(4):
            temp = copy.deepcopy(state)
            for key,obj in temp.items():
                if not key.startswith('_') and core.stage.in_scene(key,obj): obj['visible']=False
            temp.update(copy.deepcopy(state.get('_stage_faces',{}).get(face,{})))
            if not state['scene']['four_sides']:
                temp = state
            result.append(self.render(document,index,temp,part='face').copy(frame))
        return result

    def playback_layers(self,document,index,directory,motions):
        """Separate object textures retain ordering while Godot animates them."""
        state = document.state(index); frame = self.rect('scene',state['scene'],state)
        result = []
        for face in [-1,0,1,2,3]:
            temp = copy.deepcopy(state)
            if face>=0 and state['scene']['four_sides']:
                for target,obj in temp.items():
                    if not target.startswith('_') and core.stage.in_scene(target,obj): obj['visible']=False
                temp.update(copy.deepcopy(state.get('_stage_faces',{}).get(face,{})))
            for order,target in enumerate(core.stage.layer_order(temp)):
                obj = dict(temp[target]); nested = target=='scene' or core.stage.in_scene(target,obj)
                if nested!=(face>=0): continue
                motion_face=face if state['scene']['four_sides'] else -1
                effects = [a for a in motions.get(target,[]) if a.get('face',-1)==motion_face]
                if any(a['effect'] in ('fade_out','slide_out','zoom_out') and a['from']['visible'] for a in effects): obj['visible']=True
                if not obj['visible']: continue
                if target=='dialogue': obj['text']=''
                # Keep pixels neutral; all animated geometry is applied once in Godot.
                rect = self.rect(target,obj,temp)
                picture = bool(obj.get('asset')) and (core.stage.is_image(target) or target.startswith('actor:'))
                neutral = dict(obj,zoom=1,rotate=0,alpha=1,mirror=False)
                if target=='scene': neutral['border']=False
                signature=json.dumps([target,neutral,[rect.x(),rect.y(),rect.width(),rect.height()],temp['scene']['stage_form']],sort_keys=True)
                name='layer_'+hashlib.sha256(signature.encode()).hexdigest()[:20]+'.png'
                if picture:
                    image=self.image(document,obj['asset'])
                    if not image.isNull(): name=str(document.asset_path(obj['asset']))
                    else:
                        image=QImage(2,2,QImage.Format_ARGB32_Premultiplied); image.fill(Qt.gray)
                        if not (directory/name).is_file(): image.save(str(directory/name))
                else:
                    if not (directory/name).is_file():
                        image=QImage(max(1,round(rect.width())),max(1,round(rect.height())),QImage.Format_ARGB32_Premultiplied); image.fill(Qt.transparent)
                        painter=QPainter(image); painter.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform); painter.translate(-rect.x(),-rect.y())
                        self.draw_object(painter,document,target,neutral,temp,decoration=False); painter.end()
                        image.save(str(directory/name))
                texture_size=[image.width(),image.height()] if picture else [max(1,round(rect.width())),max(1,round(rect.height()))]
                origin=frame.topLeft() if nested else QPointF()
                if target=='scene': obj=dict(obj,x=0,y=0,w=1,h=1,zoom=1,rotate=0,alpha=1,mirror=False,anchor_x=0,anchor_y=0); effects=[]
                result.append(dict(target=target,face=face,path=name,order=order,rect=[rect.x()-origin.x(),rect.y()-origin.y(),rect.width(),rect.height()],
                    parent_size=[frame.width(),frame.height()] if nested else [WIDTH,HEIGHT],
                    pose=obj,picture=picture,texture_size=texture_size,animations=effects))
        # The fixed reading rules remain outside object motion.
        rules_key=json.dumps([state['scene'][k] for k in ('reading_ui','x','y','w','h')])
        rules_name='rules_'+hashlib.sha256(rules_key.encode()).hexdigest()[:20]+'.png'
        if not (directory/rules_name).is_file():
            empty = copy.deepcopy(state)
            for target,obj in empty.items():
                if not target.startswith('_'): obj['visible']=False
            border = self.render(document,index,empty,part='overlay'); border.save(str(directory/rules_name))
        return result,rules_name


class PreviewCanvas(QWidget):
    assetDropped = Signal(str)
    objectSelected = Signal(str)
    objectMoved = Signal(str,float,float)
    objectEdited = Signal(str,dict)
    objectRemoveRequested = Signal(str)
    scriptFeedback = Signal(dict)
    runtimeError = Signal(str)
    def __init__(self,show_reading_toolbar=False):
        super().__init__(); self.document = None; self.index = 0; self.renderer = Renderer(); self.picture = QImage(); self.selected_target=''; self.drag=None
        self.live=None; self.live_enabled=QApplication.platformName()!='offscreen'; self.transport_bar=None; self.duration=3.0; self.drag_mode='move'
        self.show_reading_toolbar=show_reading_toolbar; self.reading_preview={}; self.reading_hover=''; self.reading_pressed=''
        self.setMouseTracking(show_reading_toolbar)
        self.last_error=''
        self.animation_key=None; self.preview_effects={}; self.stage_turn=None; self.preview_turn=None; self.animation_timer=QTimer(self); self.animation_timer.setInterval(33); self.animation_timer.timeout.connect(self.animation_tick)
        self.setMinimumSize(240,170); self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.remove_action=QAction('从当前面移除',self); self.remove_action.setEnabled(False)
        self.remove_action.setShortcuts([QKeySequence(Qt.Key_Delete),QKeySequence(Qt.Key_Backspace)])
        self.remove_action.setShortcutContext(Qt.WidgetShortcut); self.addAction(self.remove_action)
        self.remove_action.triggered.connect(lambda:self.objectRemoveRequested.emit(self.selected_target))
        policy = QSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred); policy.setHeightForWidth(True); self.setSizePolicy(policy)
    def sizeHint(self): return QSize(480,270)
    def heightForWidth(self,width): return max(170,round(width*HEIGHT/WIDTH))
    def set_document(self,document,index,animate=True):
        document,index=document.preview_at(index)
        if self.show_reading_toolbar:
            self.reading_preview={
                b['id']:QRectF(b['x']*WIDTH,b['y']*HEIGHT,b['w']*WIDTH,b['h']*HEIGHT)
                for b in document.runtime_nodes(index)[index].get('ui_buttons',[])
                if b['action'] in core.templates.READING_ACTIONS}
            if self.reading_pressed and self.live:self.update_reading_preview(QPointF(-1,-1),False)
            self.reading_pressed='';self.set_reading_hover('',QPointF(-1,-1))
        self.remove_action.setEnabled(document.can_remove_object(index,self.selected_target))
        if self.live_enabled:
            self.document,self.index=document,index
            self.duration=max(3.0,core.stage.node_duration(document.runtime_nodes(index)[index],document.state(index)),document.state(index)['scene']['stage_turn_time'])
            body=document.state(index)['dialogue']
            if body['typewriter']: self.duration=max(self.duration,len(body['text'])/body['text_speed'])
            if self.isVisible(): self.ensure_live().set_document(document,index)
            self.update(); return
        self.document,self.index = document,index; self.picture = self.render_preview(); self.update()
        node=document.runtime_nodes(index)[index]; state=document.state(index)
        scene=state['scene']; previous=document.state(index-1)['scene']
        self.stage_turn=(previous['stage_face'],scene['stage_face'],scene['stage_turn_time']) if scene['four_sides'] and not node['reset_visuals'] and 'stage_face' in (node['changes'].get('scene') or {}) and previous['stage_face']!=scene['stage_face'] else None
        key=(id(document),index,json.dumps([node['animations'],{a['target']:state.get(a['target']) for a in node['animations']},self.stage_turn],sort_keys=True))
        if not animate:
            self.animation_timer.stop(); self.animation_key=None
        elif key!=self.animation_key:
            self.animation_key=key; self.start_animation_preview()
    def render_preview(self,state=None,turn=None):
        style='pressed' if self.reading_hover==self.reading_pressed else 'hover'
        return self.renderer.render(self.document,self.index,state,turn=turn,button_styles={self.reading_hover:style})
    def start_animation_preview(self,target_filter=None,effect_filter=None):
        if self.live_enabled:
            self.ensure_live().restart(target_filter,effect_filter); return
        from .motion import motions_at
        self.animation_timer.stop()
        state=self.document.state(self.index); face=state['scene']['stage_face']
        film_visible=state.get('image:ui_grain',{}).get('visible',False)
        effects=motions_at(self.document,self.index) if self.document.doc['nodes'][self.index]['animations'] or film_visible else {}
        self.preview_effects={target:[a for a in items if a.get('face',-1) in (-1,face) and (effect_filter is None or a['effect']==effect_filter)] for target,items in effects.items() if target_filter is None or target==target_filter}
        self.preview_turn=self.stage_turn if target_filter is None else None
        values=[a for items in self.preview_effects.values() for a in items]
        durations=[a['delay']+(3 if a['loop'] else a['duration']) for a in values]
        if self.preview_turn: durations.append(self.preview_turn[2])
        if not durations: return
        self.animation_started=time.monotonic(); self.animation_duration=max(durations)
        self.animation_timer.start(); self.animation_tick()
    def animation_tick(self):
        if not self.isVisible() or self.drag:
            self.animation_timer.stop(); return
        elapsed=time.monotonic()-self.animation_started
        if elapsed>=self.animation_duration:
            self.animation_timer.stop(); self.picture=self.render_preview(); self.update(); return
        from .motion import preview_pose
        state=copy.deepcopy(self.document.state(self.index)); frame=self.renderer.rect('scene',state['scene'],state)
        for target,effects in self.preview_effects.items():
            if target in state:
                size=(frame.width(),frame.height()) if core.stage.in_scene(target,state[target]) else (WIDTH,HEIGHT)
                state[target]=preview_pose(state[target],effects,elapsed,size)
        turn=(*self.preview_turn[:2],elapsed/self.preview_turn[2]) if self.preview_turn and elapsed<self.preview_turn[2] else None
        self.picture=self.render_preview(state,turn); self.update()
    def hideEvent(self,event):
        if self.live: self.live.suspend()
        self.animation_timer.stop(); super().hideEvent(event)
    def showEvent(self,event):
        super().showEvent(event)
        if self.live_enabled and self.document: self.ensure_live().set_document(self.document,self.index)
    def ensure_live(self):
        if self.live is None:
            from .live_preview import LivePreview
            self.live=LivePreview(self.renderer,self)
            self.live.frameReady.connect(self.live_frame)
            self.live.diagnosticsReady.connect(self.scriptFeedback)
            self.live.runtimeError.connect(self.live_error)
            self.live.overflowChanged.connect(lambda value:self.preview_status.setText('正文超出文字区，请调整文字或分步。' if value else '') if self.transport_bar else None)
            width=max(400,min(1600,round(min(self.width(),self.height()*16/9)*self.devicePixelRatioF())))
            self.live.set_transport(size=[width,round(width*9/16)])
        return self.live
    def live_frame(self,picture,time):
        self.picture=picture; self.update()
        if self.live and self.live.control['playing'] and time>=self.duration: self.live.set_transport(False,self.duration)
        if self.transport_bar:
            self.seek.blockSignals(True); self.seek.setValue(round(min(1,time/self.duration)*1000)); self.seek.blockSignals(False)
            self.time_label.setText('%.2f 秒'%time)
    def live_error(self,text):
        self.last_error=text
        if self.transport_bar:
            line=next((line for line in text.splitlines() if 'ERROR' in line or 'Error' in line),text.splitlines()[0] if text else '未知错误')
            self.preview_status.setText('预览错误：'+line[:80]); self.preview_status.setToolTip(text); self.error_button.show()
        self.runtimeError.emit(text)
    def error_details(self):
        message=QMessageBox(self); message.setWindowTitle('预览错误详情'); message.setText('预览发生错误。展开详细信息可以查看并复制完整原因。'); message.setDetailedText(self.last_error)
        message.setTextInteractionFlags(Qt.TextSelectableByMouse); message.exec()
    def transport(self):
        if self.transport_bar is not None: return self.transport_bar
        self.transport_bar=QWidget(); layout=QHBoxLayout(self.transport_bar); layout.setContentsMargins(0,0,0,0)
        play=QToolButton(); play.setText('播放 / 暂停动画'); layout.addWidget(play)
        play.clicked.connect(self.toggle_animation)
        reset=QToolButton(); reset.setText('复位'); reset.clicked.connect(self.reset_preview); layout.addWidget(reset)
        self.seek=QSlider(Qt.Horizontal); self.seek.setRange(0,1000); self.seek.valueChanged.connect(self.seek_preview); layout.addWidget(self.seek,1)
        self.time_label=QLabel(''); layout.addWidget(self.time_label)
        self.preview_status=QLabel(''); self.preview_status.setWordWrap(True); layout.addWidget(self.preview_status)
        self.error_button=QToolButton(); self.error_button.setText('错误详情'); self.error_button.clicked.connect(self.error_details); self.error_button.hide(); layout.addWidget(self.error_button)
        return self.transport_bar
    def toggle_animation(self):
        if self.live_enabled:
            live=self.ensure_live()
            if live.control['playing']: live.set_transport(False,time=self.seek.value()/1000*self.duration)
            elif 0<live.control['time']<self.duration: live.set_transport(True,live.control['time'])
            else: live.restart()
        else: self.start_animation_preview()
    def seek_preview(self,value):
        if self.live_enabled: self.ensure_live().set_transport(False,value/1000*self.duration)
    def reset_preview(self):
        if self.live:
            self.last_error=''
            if self.transport_bar: self.preview_status.clear(); self.error_button.hide()
            self.live.key=None; self.live.set_document(self.document,self.index); self.live.set_transport(False,-1)
    def shutdown(self):
        if self.live: self.live.stop()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.live and self.isVisible():
            width=max(400,min(1600,round(min(self.width(),self.height()*16/9)*self.devicePixelRatioF())))
            self.live.set_transport(size=[width,round(width*9/16)])
    def select_target(self,target):
        self.selected_target=target
        self.remove_action.setEnabled(bool(self.document and self.document.can_remove_object(self.index,target))); self.update()
    def contextMenuEvent(self,event):
        if not self.document: return
        state=self.document.state(self.index); point=self.stage_point(event.pos())
        for target in reversed(core.stage.layer_order(state)):
            if state[target].get('visible') and self.document.can_remove_object(self.index,target) and self.object_rect(target,state).contains(point):
                self.select_target(target); self.objectSelected.emit(target); break
        menu=QMenu(self); menu.addAction(self.remove_action); menu.exec(event.globalPos())
    def stage_point(self,point):
        scale=min(self.width()/WIDTH,self.height()/HEIGHT)
        return QPointF((point.x()-(self.width()-WIDTH*scale)/2)/scale,(point.y()-(self.height()-HEIGHT*scale)/2)/scale)
    def object_rect(self,target,state):
        obj=state[target]; rect=self.renderer.rect(target,obj,state)
        anchor=QPointF(rect.x()+rect.width()*obj['anchor_x'],rect.y()+rect.height()*obj['anchor_y'])
        transform=QTransform(); transform.translate(anchor.x(),anchor.y()); transform.rotate(obj['rotate']); transform.scale(obj['zoom'],obj['zoom']); transform.translate(-anchor.x(),-anchor.y())
        return transform.mapRect(rect)
    def reading_button_at(self,point):
        return next((ident for ident,bounds in self.reading_preview.items() if bounds.contains(point)),'')
    def update_reading_preview(self,point,pressed=None):
        if self.live:
            event=dict(type='move' if pressed is None else 'button',x=point.x()/WIDTH,y=point.y()/HEIGHT)
            if pressed is not None:event['pressed']=pressed
            self.live.send_input(event)
        elif self.document:
            self.picture=self.render_preview();self.update()
    def set_reading_hover(self,ident,point):
        if ident==self.reading_hover: return
        self.reading_hover=ident
        if ident:self.setCursor(Qt.PointingHandCursor)
        else:self.unsetCursor()
        self.update_reading_preview(point)
    def mousePressEvent(self,event):
        if not self.document or event.button()!=Qt.LeftButton: return
        point=self.stage_point(event.position())
        self.reading_pressed=self.reading_button_at(point)
        if self.reading_pressed:
            self.set_reading_hover(self.reading_pressed,point);self.update_reading_preview(point,True);return
        state=self.document.state(self.index)
        for target in reversed(core.stage.layer_order(state)):
            obj=state[target]
            if not obj.get('visible') or target=='scene' or not (target.startswith('actor:') or core.stage.is_image(target) or core.stage.is_text(target)): continue
            template=self.document.template(self.index); component=core.templates.bound_component(template,target)
            if component and component['kind']=='frame': continue
            if component and component['kind']=='image' and not core.templates.allowed(component,'asset') and not core.templates.allowed(component,'crop'): continue
            if self.object_rect(target,state).contains(point):
                self.select_target(target)
                if target.startswith('actor:'):
                    if template is not None and not core.templates.allowed(component,'actors'): continue
                    self.drag_mode='move'
                elif core.stage.is_image(target) and (template is None or core.templates.allowed(component,'crop')): self.drag_mode='crop'
                else:
                    self.objectSelected.emit(target); self.update(); return
                if self.live: self.live.set_transport(False,-1)
                self.drag=(point,copy.deepcopy(state),obj['x'],obj['y'])
                self.objectSelected.emit(target); self.update(); return
    def mouseMoveEvent(self,event):
        if not self.drag:
            point=self.stage_point(event.position())
            self.set_reading_hover(self.reading_button_at(point),point)
            return
        start,state,x,y=self.drag; target=self.selected_target; obj=state[target]
        delta=self.stage_point(event.position())-start
        parent=self.renderer.rect('scene',state['scene'],state) if core.stage.in_scene(target,obj) else QRectF(0,0,WIDTH,HEIGHT)
        if self.drag_mode=='crop':
            original=self.document.state(self.index)[target]
            obj['image_x']=max(0,min(1,original['image_x']-delta.x()/parent.width())); obj['image_y']=max(0,min(1,original['image_y']-delta.y()/parent.height()))
            patch={k:obj[k] for k in ('image_x','image_y')}
        else:
            obj['x']=max(-2,min(2,x+delta.x()/parent.width())); obj['y']=max(-2,min(2,y+delta.y()/parent.height())); patch=dict(x=obj['x'],y=obj['y'])
        if self.live: self.live.override(target,patch)
        else: self.picture=self.render_preview(state)
        self.update()
    def mouseReleaseEvent(self,event):
        if self.reading_pressed and event.button()==Qt.LeftButton:
            self.reading_pressed=''
            point=self.stage_point(event.position())
            self.set_reading_hover(self.reading_button_at(point),point)
            self.update_reading_preview(point,False);return
        if not self.drag: return
        self.mouseMoveEvent(event); _,state,x,y=self.drag; self.drag=None; obj=state[self.selected_target]
        if self.drag_mode=='crop': self.objectEdited.emit(self.selected_target,{k:obj[k] for k in ('image_x','image_y')})
        elif obj['x']!=x or obj['y']!=y: self.objectMoved.emit(self.selected_target,obj['x'],obj['y'])
    def leaveEvent(self,event):
        point=QPointF(-1,-1)
        if self.reading_pressed:
            self.reading_pressed='';self.update_reading_preview(point,False)
        self.set_reading_hover('',point)
        super().leaveEvent(event)
    def paintEvent(self,event):
        painter = QPainter(self); painter.fillRect(self.rect(),QColor('#080909'))
        if not self.picture.isNull():
            scale = min(self.width()/WIDTH,self.height()/HEIGHT)
            rect = QRectF((self.width()-WIDTH*scale)/2,(self.height()-HEIGHT*scale)/2,WIDTH*scale,HEIGHT*scale)
            painter.setRenderHint(QPainter.SmoothPixmapTransform); painter.drawImage(rect,self.picture)
            state=self.drag[1] if self.drag else (self.document.state(self.index) if self.document else {})
            if self.selected_target in state and state[self.selected_target].get('visible'):
                bounds=self.object_rect(self.selected_target,state)
                painter.setPen(QPen(QColor('#dddddd'),1,Qt.DashLine)); painter.setBrush(Qt.NoBrush)
                painter.drawRect(QRectF(rect.x()+bounds.x()*scale,rect.y()+bounds.y()*scale,bounds.width()*scale,bounds.height()*scale))
        painter.end()
    def dragEnterEvent(self,event):
        if event.mimeData().hasFormat('application/x-parchment-asset'): event.acceptProposedAction()
    def dropEvent(self,event):
        asset = bytes(event.mimeData().data('application/x-parchment-asset')).decode('utf-8')
        self.assetDropped.emit(asset); event.acceptProposedAction()
