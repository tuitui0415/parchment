extends SceneTree

var packet: Dictionary = {}
var revision = -1
var received_revision = -1
var elapsed = 0.0
var poll_time = 0.0
var command_sequence = 0
var sent = false
var auto_requested = false
var body: RichTextLabel
var rule: Control
var viewport: SubViewport
var display: TextureRect
var overlay: TextureRect
var rig: Node3D
var camera: Camera3D
var faces: Array[MeshInstance3D] = []
var font_path = ""
var canvas: Control
var face_views: Array[SubViewport] = []
var face_overlay_views: Array[SubViewport] = []
var face_overlays: Array[MeshInstance3D] = []
var face_inks: Array[MeshInstance3D] = []
var form_poses: Array = [null,null,null,null]
var layers: Array = []
var flash: ColorRect
var stage_blink: Control
var stage_margin: Control
var global_blink: Control
var curtain: Control
var scene_border: Control
var shader: Shader
var textures: Dictionary = {}
var ui_buttons: Array = []
var editor_surface: RefCounted
var script_host: Node
var fade_cover: ColorRect
var fade_tween: Tween
const Motion = preload("res://motion.gd")
const Forms = preload("res://forms.gd")

func _initialize() -> void:
	root.title = "parchment — 演出预览"
	if not FileAccess.file_exists("res://editor_control.json"):
		root.size = Vector2i(1120, 630)
		root.min_size = Vector2i(640, 360)
	root.content_scale_size = Vector2i(1600, 900)
	root.content_scale_mode = Window.CONTENT_SCALE_MODE_CANVAS_ITEMS
	root.content_scale_aspect = Window.CONTENT_SCALE_ASPECT_KEEP
	root.close_requested.connect(quit)
	root.window_input.connect(_input)
	call_deferred("_build")

func _build() -> void:
	canvas = Control.new()
	if FileAccess.file_exists("res://editor_control.json"):
		editor_surface=preload("res://editor_surface.gd").new(self)
		editor_surface.surface.add_child(canvas); canvas.size=Vector2(1600,900)
		canvas.scale=Vector2(editor_surface.surface.size)/Vector2(1600,900)
	else:
		canvas.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
		root.add_child(canvas)
	script_host=preload("res://template_scripts.gd").new(); root.add_child(script_host)
	viewport = SubViewport.new()
	viewport.own_world_3d = true
	viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	canvas.add_child(viewport)
	var environment = WorldEnvironment.new()
	environment.environment = Environment.new()
	environment.environment.background_mode = Environment.BG_COLOR
	environment.environment.background_color = Color.BLACK
	viewport.add_child(environment)
	rig = Node3D.new()
	viewport.add_child(rig)
	camera = Camera3D.new()
	camera.near = 1.0
	camera.far = 20000.0
	camera.current = true
	viewport.add_child(camera)
	var ink_shader=Shader.new()
	ink_shader.code="""shader_type spatial;
render_mode unshaded, cull_disabled, depth_test_disabled, depth_draw_never;
uniform vec2 offset = vec2(0.0);
uniform float wobble = 0.0;
uniform float phase = 0.0;
void vertex() {
 VERTEX.xy += vec2(offset.x,-offset.y);
 VERTEX.xy += vec2(sin(dot(VERTEX.xy,vec2(.13,.27))+floor(phase*2.0)),
                   sin(dot(VERTEX.xy,vec2(.31,.19))+floor(phase*2.0)))*wobble;
}
void fragment() { ALBEDO=vec3(.93,.93,.88); ALPHA=1.0; }
"""
	for i in range(4):
		var face_view = SubViewport.new()
		face_view.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		canvas.add_child(face_view)
		face_views.append(face_view)
		var overlay_view=SubViewport.new()
		overlay_view.transparent_bg=true
		overlay_view.render_target_update_mode=SubViewport.UPDATE_ALWAYS
		canvas.add_child(overlay_view); face_overlay_views.append(overlay_view)
		var pivot = Node3D.new()
		pivot.rotation.y = i * PI * 0.5
		rig.add_child(pivot)
		var mesh = MeshInstance3D.new()
		mesh.mesh = QuadMesh.new()
		var material = StandardMaterial3D.new()
		material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR
		mesh.material_override = material
		pivot.add_child(mesh)
		faces.append(mesh)
		var overlay_mesh=MeshInstance3D.new(); overlay_mesh.mesh=QuadMesh.new()
		var overlay_material=StandardMaterial3D.new()
		overlay_material.shading_mode=BaseMaterial3D.SHADING_MODE_UNSHADED
		overlay_material.transparency=BaseMaterial3D.TRANSPARENCY_ALPHA
		overlay_material.render_priority=1
		overlay_material.albedo_texture=overlay_view.get_texture()
		overlay_mesh.material_override=overlay_material
		pivot.add_child(overlay_mesh); face_overlays.append(overlay_mesh)
		var ink=MeshInstance3D.new(); var ink_material=ShaderMaterial.new()
		ink_material.shader=ink_shader
		ink.material_override=ink_material
		pivot.add_child(ink); face_inks.append(ink)
	display = TextureRect.new()
	display.texture = viewport.get_texture()
	display.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	display.mouse_filter = Control.MOUSE_FILTER_IGNORE
	canvas.add_child(display)
	display.clip_contents=true
	stage_margin=Motion.Margin.new(); stage_margin.mouse_filter=Control.MOUSE_FILTER_IGNORE; display.add_child(stage_margin)
	stage_blink=Motion.Blink.new()
	stage_blink.mouse_filter=Control.MOUSE_FILTER_IGNORE
	display.add_child(stage_blink)
	curtain=preload("res://curtain.gd").new()
	curtain.z_index=4090
	canvas.add_child(curtain)
	scene_border=Motion.Border.new(); scene_border.z_index=4081
	scene_border.mouse_filter=Control.MOUSE_FILTER_IGNORE
	canvas.add_child(scene_border)
	overlay = TextureRect.new()
	overlay.z_index=4080
	overlay.size = Vector2(1600,900)
	overlay.mouse_filter = Control.MOUSE_FILTER_IGNORE
	canvas.add_child(overlay)
	body = RichTextLabel.new()
	body.bbcode_enabled = false
	body.scroll_active = false
	body.mouse_filter = Control.MOUSE_FILTER_IGNORE
	canvas.add_child(body)
	rule = load("res://status_rule.gd").new()
	canvas.add_child(rule)
	flash = ColorRect.new()
	flash.size = Vector2(1600,900)
	flash.mouse_filter = Control.MOUSE_FILTER_IGNORE
	flash.z_index = 4091
	display.add_child(flash)
	global_blink=Motion.Blink.new(); global_blink.size=Vector2(1600,900)
	global_blink.mouse_filter=Control.MOUSE_FILTER_IGNORE; global_blink.z_index=4092
	display.add_child(global_blink)
	fade_cover=ColorRect.new()
	fade_cover.size=Vector2(1600,900)
	fade_cover.color=Color(0,0,0,0)
	fade_cover.z_index=4095
	fade_cover.hide()
	canvas.add_child(fade_cover)
	shader = Shader.new()
	shader.code = """shader_type canvas_item;
uniform float scroll = 0.0;
uniform bool scrolling = false;
uniform vec2 film_offset = vec2(0.0);
uniform bool filming = false;
uniform float blur = 0.0;
uniform vec4 crop_rect = vec4(0.0,0.0,1.0,1.0);
varying vec4 tint;
void vertex() { tint = COLOR; }
vec4 sample_at(sampler2D source, vec2 uv) {
 if (uv.x<0.0 || uv.x>1.0 || uv.y<0.0 || uv.y>1.0) return vec4(0.0);
 return texture(source,uv);
}
void fragment() {
 vec2 uv = UV;
 if (scrolling) uv.x=fract(uv.x+scroll);
 if (filming) uv=fract(uv+film_offset);
 uv=crop_rect.xy+uv*crop_rect.zw;
 vec4 sample_color = sample_at(TEXTURE,uv);
 if (blur>0.0) { sample_color*=0.2;
 for(int x=-1;x<=1;x++) { for(int y=-1;y<=1;y++) {
  if(x!=0 || y!=0) sample_color += sample_at(TEXTURE,uv+vec2(float(x),float(y))*TEXTURE_PIXEL_SIZE*blur)*0.1;
 }}}
 COLOR = sample_color*tint;
}"""
	_read_packet()

func _texture(path: String) -> ImageTexture:
	if path.is_absolute_path():
		var stamp=FileAccess.get_modified_time(path)
		if textures.has(path) and textures[path].stamp==stamp: return textures[path].texture
		var texture=ImageTexture.create_from_image(Image.load_from_file(path))
		textures[path]={"stamp":stamp,"texture":texture}
		return texture
	var image = Image.load_from_file(path)
	return ImageTexture.create_from_image(image)

func _read_packet() -> void:
	if not FileAccess.file_exists("res://preview.json"):
		return
	var data = JSON.parse_string(FileAccess.get_file_as_string("res://preview.json"))
	if not data is Dictionary or int(data.get("sequence",-1)) == received_revision:
		return
	received_revision = int(data.sequence)
	var duration=maxf(float(packet.get("screen_fade",0)),float(data.get("screen_fade",0)))
	if duration>0 and (not editor_surface or data.get("game_mode",false)) and (data.get("restart",true) or fade_cover.visible):
		if packet.is_empty(): fade_cover.color.a=1.0
		_fade_to_black(duration)
		fade_tween.tween_callback(_apply_packet.bind(data))
		fade_tween.tween_property(fade_cover,"color:a",0.0,duration).set_trans(Tween.TRANS_SINE)
		fade_tween.tween_callback(fade_cover.hide)
	else:
		if fade_tween: fade_tween.kill()
		fade_cover.hide()
		fade_cover.color.a=0.0
		_apply_packet(data)

func _fade_to_black(duration: float) -> void:
	if fade_tween: fade_tween.kill()
	fade_cover.show()
	fade_tween=create_tween()
	if fade_cover.color.a<1.0:
		fade_tween.tween_property(fade_cover,"color:a",1.0,duration).set_trans(Tween.TRANS_SINE)

func _apply_packet(data: Dictionary) -> void:
	packet = data
	if editor_surface: editor_surface.wake()
	revision = int(data.sequence)
	_set_buttons(data.get("buttons",[]))
	if data.get("restart",true):
		elapsed = float(data.get("start_time",0.0))
		sent = false
		auto_requested = false
		if editor_surface and fade_cover.visible: editor_surface.clock=elapsed
	if data.get("game_mode",false) and not editor_surface:
		root.title=str(data.get("game_title","parchment"))
		if bool(data.get("fullscreen",false)) != (root.mode==Window.MODE_FULLSCREEN):
			root.mode=Window.MODE_FULLSCREEN if data.get("fullscreen",false) else Window.MODE_WINDOWED
	var frame = data.frame
	var inset=float(data.scene_spec.pose.get("stage_inset",0))*float(frame[2])/1280.0
	viewport.size = Vector2i(maxi(1,int(frame[2])),maxi(1,int(frame[3])))
	display.position = Vector2(frame[0],frame[1])
	display.size = Vector2(frame[2],frame[3])
	display.visible = data.scene_visible
	display.z_index=int(data.get("stage_order",0))
	for i in range(4):
		face_views[i].size = viewport.size
		face_overlay_views[i].size = viewport.size
		faces[i].position.z = frame[2]*0.5-inset
		faces[i].material_override.albedo_texture = face_views[i].get_texture()
		face_overlays[i].mesh.size=Vector2(frame[2],frame[3])
		face_overlays[i].position.z=frame[2]*.5-inset+.5
		face_inks[i].position.z=frame[2]*.5-inset+.75
		face_inks[i].material_override.set_shader_parameter("offset",Vector2.ZERO)
		face_inks[i].material_override.set_shader_parameter("wobble",0.0)
		form_poses[i]=null
	var focal = frame[2] * 2400.0 / 1280.0
	camera.fov = rad_to_deg(2.0 * atan(frame[3] * 0.5 / focal))
	for item in layers:
		item.node.get_parent().remove_child(item.node)
		item.node.queue_free()
	layers.clear()
	for spec in data.layers:
		var node = TextureRect.new()
		node.texture = _texture(str(spec.path) if str(spec.path).is_absolute_path() else "res://"+str(spec.path))
		node.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		node.mouse_filter = Control.MOUSE_FILTER_IGNORE
		node.material = ShaderMaterial.new()
		node.material.shader = shader
		if spec.face >= 0:
			if spec.target in ["scene","scene.image"]: face_views[int(spec.face)].add_child(node)
			else: face_overlay_views[int(spec.face)].add_child(node)
		else:
			node.z_index=int(spec.get("order",0))
			canvas.add_child(node)
			canvas.move_child(node,overlay.get_index())
		var blink=Motion.Blink.new(); blink.mouse_filter=Control.MOUSE_FILTER_IGNORE
		node.add_child(blink)
		var border = Motion.Border.new()
		border.mouse_filter=Control.MOUSE_FILTER_IGNORE
		node.add_child(border)
		layers.append({"node":node,"spec":spec,"border":border,"blink":blink})
	overlay.texture = _texture(data.rules)
	canvas.move_child(curtain,overlay.get_index())
	var text = data.text
	body.z_index=int(text.get("order",0))
	body.position = Vector2(text.rect[0],text.rect[1])
	body.size = Vector2(text.rect[2],text.rect[3])
	body.scroll_active = data.get("reading_log",false)
	body.mouse_filter = Control.MOUSE_FILTER_STOP if body.scroll_active else Control.MOUSE_FILTER_IGNORE
	body.text = text.body
	body.horizontal_alignment = {"left":HORIZONTAL_ALIGNMENT_LEFT,"center":HORIZONTAL_ALIGNMENT_CENTER,"right":HORIZONTAL_ALIGNMENT_RIGHT}.get(text.align,HORIZONTAL_ALIGNMENT_LEFT)
	body.add_theme_font_size_override("normal_font_size",int(text.size))
	body.add_theme_color_override("default_color",Color(text.color))
	body.add_theme_constant_override("line_separation",int(text.line_spacing))
	if font_path != text.font and FileAccess.file_exists(text.font):
		font_path = text.font
		var font = FontFile.new()
		font.data = FileAccess.get_file_as_bytes(font_path)
		if font_path.ends_with("ZhaohuaTypewriter.ttf") and FileAccess.file_exists(text.latin):
			var latin = FontFile.new()
			latin.data = FileAccess.get_file_as_bytes(text.latin)
			latin.fallbacks = [font]
			font = latin
		body.add_theme_font_override("normal_font",font)
	body.visible_characters = 0 if text.speed > 0 and not data.get("revealed",false) else -1
	if body.scroll_active: body.scroll_to_line(maxi(0,body.get_line_count()-1))
	var style = data.rule
	rule.z_index=int(style.get("order",0))
	rule.position = Vector2(style.rect[0],style.rect[1])
	rule.size = Vector2(style.rect[2],style.rect[3])
	rule.visible = style.visible
	rule.mode = {"line":0,"health":1,"heartbeat":2,"san":3}.get(style.mode,0)
	if style.mode == "heartbeat": rule.bpm = style.value
	elif style.mode == "health": rule.health = style.value
	elif style.mode == "san": rule.sanity = style.value
	_pose()
	_animate_layers()
	var targets={"page":canvas,"scene":display,"dialogue":body}
	for item in layers:
		if item.spec.face<0 or item.spec.face==packet.face: targets[item.spec.target]=item.node
	# Scene and text are rendered by their dedicated nodes, not their backing textures.
	targets["scene"]=display; targets["dialogue"]=body
	if style.has("target"): targets[str(style.target)]=rule
	for item in ui_buttons: targets["button:"+str(item.get_meta("component_id",""))]=item
	script_host.sync(packet,targets)
	if data.get("screen_fade",0)>0: script_host.apply(elapsed)

func _animate_layers() -> void:
	stage_blink.closure=0.0
	for item in layers:
		var node = item.node
		var spec = item.spec
		var obj = Motion.pose(spec,elapsed)
		node.visible=obj.visible
		var parent_size=Vector2(spec.parent_size[0],spec.parent_size[1])
		node.size=Vector2(obj.w,obj.h)*parent_size
		node.pivot_offset=Vector2(obj.anchor_x,obj.anchor_y)*node.size
		node.position=Vector2(obj.x,obj.y)*parent_size-node.pivot_offset
		if spec.target=="scene": node.position=Vector2.ZERO
		node.scale=Vector2(-obj.zoom if obj.mirror else obj.zoom,obj.zoom)
		node.rotation=deg_to_rad(obj.rotate)
		node.modulate.a=obj.alpha
		node.material.set_shader_parameter("blur",obj.get("blur",0.0))
		node.material.set_shader_parameter("scroll",obj.get("scroll",0.0))
		node.material.set_shader_parameter("scrolling",obj.has("scroll"))
		node.material.set_shader_parameter("film_offset",obj.get("film_offset",Vector2.ZERO))
		node.material.set_shader_parameter("filming",obj.has("film_offset"))
		node.material.set_shader_parameter("crop_rect",Motion.crop(obj,node.size,Vector2(spec.texture_size[0],spec.texture_size[1])) if spec.picture else Vector4(0,0,1,1))
		item.border.size=node.size
		item.blink.size=node.size
		item.blink.closure=obj.get("blink",0.0) if spec.target!="scene.image" else 0.0
		item.blink.queue_redraw()
		if spec.target=="scene.image" and spec.face==packet.face and obj.visible: stage_blink.closure=obj.get("blink",0.0)
		item.border.pose=obj if spec.picture else {}
		if spec.target=="scene.image" and spec.face>=0:
			item.border.pose={}
			var motion=obj.get("border_motion",[])
			var ink=face_inks[int(spec.face)].material_override
			ink.set_shader_parameter("offset",Vector2(sin(motion[1]),cos(motion[1]))*motion[2] if not motion.is_empty() and motion[0]=="border_shake" else Vector2.ZERO)
			ink.set_shader_parameter("wobble",motion[2]*.35 if not motion.is_empty() and motion[0]=="boil" else 0.0)
			ink.set_shader_parameter("phase",motion[1] if not motion.is_empty() else 0.0)
		item.border.queue_redraw()
	var scene=Motion.pose(packet.scene_spec,elapsed)
	display.size=Vector2(scene.w*1600.0,scene.h*900.0)
	display.pivot_offset=Vector2(scene.anchor_x,scene.anchor_y)*display.size
	display.position=Vector2(scene.x*1600.0,scene.y*900.0)-display.pivot_offset
	display.scale=Vector2(-scene.zoom if scene.mirror else scene.zoom,scene.zoom)
	display.rotation=deg_to_rad(scene.rotate)
	display.modulate.a=scene.alpha
	display.visible=scene.visible
	scene_border.position=display.position; scene_border.size=display.size
	scene_border.visible=scene.visible; scene_border.modulate.a=scene.alpha
	scene_border.pose=scene; scene_border.queue_redraw()
	var inset=4.0*display.size.x/1280.0
	stage_margin.inset=float(scene.get("stage_inset",0))*display.size.x/1280.0
	stage_margin.size=display.size; stage_margin.queue_redraw()
	stage_blink.position=Vector2(inset,inset)
	stage_blink.size=display.size-Vector2(inset,inset)*2.0; stage_blink.queue_redraw()
	curtain.position=Vector2(packet.frame[0],packet.frame[1]); curtain.size=Vector2(packet.frame[2],packet.frame[3])
	curtain.visible=scene.visible; curtain.show_pose(scene)
	flash.color = Color.TRANSPARENT
	flash.size=display.size; global_blink.size=display.size
	var effect = packet.effect
	var duration = maxf(.01,float(effect.duration))
	var fade = maxf(.01,float(effect.fade))
	var opacity = clampf(minf(elapsed/fade,(duration+2*fade-elapsed)/fade),0.0,1.0)
	global_blink.closure=Motion.blink_closure(elapsed,duration+2*fade,duration) if effect.kind=="blink" else 0.0
	global_blink.queue_redraw()
	if effect.kind in ["flash","black"]:
		flash.color = Color(1,1,1,opacity) if effect.kind=="flash" else Color(0,0,0,opacity)
	elif effect.kind=="flicker" and elapsed<duration:
		flash.color = Color(0,0,0,.35+.3*sin(elapsed*40.0))
	elif effect.kind=="shake" and elapsed<duration:
		var offset=Vector2(sin(elapsed*50.0),cos(elapsed*71.0)*.4)*effect.strength
		display.position+=offset; scene_border.position+=offset; curtain.position+=offset

func _smooth(a: float, b: float, t: float) -> float:
	t = clampf((t-a)/(b-a),0.0,1.0)
	return t*t*(3.0-2.0*t)

func _pose() -> void:
	if packet.is_empty(): return
	for face in range(4):
		var form_progress=elapsed/float(packet.form_duration) if float(packet.form_duration)>0 else 1.0
		var form=Forms.transition(packet.from_forms[face],packet.forms[face],form_progress)
		if form!=form_poses[face]:
			var inset=float(packet.scene_spec.pose.get("stage_inset",0))*float(packet.frame[2])/1280.0
			var meshes=Forms.meshes(form,Vector2(packet.frame[2],packet.frame[3]),packet.reading_ui or inset>0,inset+.5 if inset>0 else 0)
			faces[face].mesh=meshes[0]; face_inks[face].mesh=meshes[1]; form_poses[face]=form
	var progress = minf(1.0,elapsed/float(packet.duration)) if packet.turn and packet.face!=packet.from_face else 1.0
	var delta = posmod(int(packet.face)-int(packet.from_face),4)
	if delta > 2: delta -= 4
	var amount = _smooth(0.12,0.88,progress)
	rig.rotation.y = -PI*0.5*(packet.from_face+delta*amount)
	var angle = absf(delta)*PI*0.5*amount
	var cosine = absf(cos(angle))
	var sine = absf(sin(angle))
	var corner = sqrt(pow(cosine-sine,2.0)+0.04)-sqrt(1.04)+1.0
	var pullback = _smooth(0.0,0.25,progress)*(1.0-_smooth(0.75,1.0,progress))
	var width = float(packet.frame[2])*(1.0-2.0*float(packet.scene_spec.pose.get("stage_inset",0))/1280.0)
	camera.position.z = width*0.5*corner+float(packet.frame[2])*(2400.0/1280.0)*(cosine+sine)/(1.0-0.1*pullback)
	for face in range(4):
		var visible=cos(rig.rotation.y+face*PI*.5)*camera.position.z>width*.5
		faces[face].get_parent().visible=visible
		face_views[face].render_target_update_mode=SubViewport.UPDATE_ALWAYS if visible else SubViewport.UPDATE_DISABLED
		face_overlay_views[face].render_target_update_mode=SubViewport.UPDATE_ALWAYS if visible else SubViewport.UPDATE_DISABLED

func _process(delta: float) -> bool:
	if body == null: return false
	poll_time += delta
	if poll_time > 0.08:
		poll_time = 0.0
		_read_packet()
		if editor_surface: editor_surface.read_control()
	if packet.is_empty(): return false
	if editor_surface:
		if fade_cover.visible: editor_surface.wake()
		var final_time=maxf(float(packet.motion_duration),maxf(float(packet.duration),float(packet.form_duration)))+.01
		if packet.text.speed>0: final_time=maxf(final_time,body.get_total_character_count()/float(packet.text.speed)+.01)
		if not editor_surface.tick(delta,final_time): return false
		if received_revision==revision: elapsed=editor_surface.clock
		viewport.render_target_update_mode=SubViewport.UPDATE_ALWAYS
		canvas.scale=Vector2(editor_surface.surface.size)/Vector2(1600,900)
	else: elapsed += delta
	var output_size=Vector2(editor_surface.surface.size) if editor_surface else Vector2(root.size)
	var output_scale=minf(output_size.x/1600.0,output_size.y/900.0)
	viewport.size=Vector2i(maxi(1,roundi(packet.frame[2]*output_scale)),maxi(1,roundi(packet.frame[3]*output_scale)))
	_pose()
	_animate_layers()
	script_host.apply(elapsed)
	if body.visible_characters >= 0:
		body.visible_characters = mini(body.get_total_character_count(),int(elapsed*float(packet.text.speed)))
	if editor_surface:
		RenderingServer.force_draw(false)
		if not packet.get("game_mode",false): return false
	if fade_cover.visible: return false
	var text_duration = body.get_total_character_count()/float(packet.text.speed) if packet.text.speed > 0 else 0.0
	var turn_duration = maxf(float(packet.motion_duration),float(packet.duration) if packet.turn and packet.face != packet.from_face else 0.0)
	var advance = str(packet.advance)
	var reading_mode = str(packet.get("reading_mode",""))
	if advance=="click" and reading_mode=="skip":
		if elapsed>=maxf(0.16,turn_duration): _next()
	elif advance=="click" and reading_mode=="auto":
		var hold=minf(3.4,1.0+0.045*body.get_total_character_count())
		if not sent and not auto_requested and elapsed>=maxf(turn_duration,text_duration)+hold:
			auto_requested=true
			_command("auto_next")
	elif advance == "delay":
		var until = float(packet.delay)+(text_duration if packet.anchor == "text" else 0.0)
		if elapsed >= maxf(until,turn_duration): _next()
	elif advance in ["immediate","complete"] and elapsed >= maxf(0.05,maxf(turn_duration,text_duration)):
		_next()
	return false

func _input(event: InputEvent) -> void:
	if editor_surface: return
	game_input(event)

func game_input(event: InputEvent) -> void:
	if packet.is_empty() or fade_cover.visible: return
	if script_host.input_requests_advance(event,elapsed):
		_next()
		return
	if event is InputEventMouseMotion:
		var view=editor_surface.surface if editor_surface else root
		if view.gui_get_focus_owner(): view.gui_release_focus()
	if event is InputEventMouseButton:
		for button in ui_buttons:
			if button.visible and button.get_global_rect().has_point(event.position): return
	var input_view=editor_surface.surface if editor_surface else root
	if event is InputEventKey and input_view.gui_get_focus_owner() is BaseButton and event.keycode in [KEY_SPACE,KEY_ENTER]: return
	if event is InputEventKey and event.pressed and event.keycode == KEY_ESCAPE:
		if event.echo: return
		if packet.get("game_mode",false): _command("back" if packet.get("game_page",false) else "pause")
		else: quit()
	elif (event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT) or (event is InputEventKey and event.pressed and not event.echo and event.keycode in [KEY_SPACE,KEY_ENTER]):
		if body.visible_characters >= 0 and body.visible_characters < body.get_total_character_count():
			body.visible_characters = -1
		elif packet.advance == "click" or packet.allow_click:
			_next()

func _next() -> void:
	if sent: return
	sent = true
	_advance("next")

func _advance(action: String,id: String = "") -> void:
	var duration=float(packet.get("screen_fade",0))
	if duration>0 and (not editor_surface or packet.get("game_mode",false)):
		_fade_to_black(duration)
		fade_tween.tween_callback(_command.bind(action,id))
	else:
		_command(action,id)

func _set_buttons(specs: Array) -> void:
	for button in ui_buttons:
		button.get_parent().remove_child(button)
		button.queue_free()
	ui_buttons.clear()
	for spec in specs:
		var button = TextureButton.new()
		button.set_meta("component_id",str(spec.id))
		button.position = Vector2(spec.rect[0],spec.rect[1])
		button.size = Vector2(spec.rect[2],spec.rect[3])
		button.ignore_texture_size = true
		button.stretch_mode = TextureButton.STRETCH_SCALE
		button.texture_normal = _texture(str(spec.normal))
		button.texture_hover = _texture(str(spec.hover))
		button.texture_pressed = _texture(str(spec.pressed))
		button.texture_focused = button.texture_hover
		button.disabled=bool(spec.get("disabled",false))
		if button.disabled: button.modulate=Color(.4,.4,.4,1)
		if spec.has("mask"):
			var mask=BitMap.new(); mask.create_from_image_alpha(Image.load_from_file(str(spec.mask)),float(spec.get("mask_threshold",.1)))
			button.texture_click_mask=mask
		button.focus_mode = Control.FOCUS_ALL
		if spec.get("reading_button",false):
			if editor_surface and not packet.get("game_mode",false):
				button.focus_mode = Control.FOCUS_NONE
			else:
				button.button_down.connect(func(): button.texture_focused = null)
				button.button_up.connect(func(): button.texture_focused = button.texture_hover)
		button.z_index = 4093
		button.pressed.connect(_button_pressed.bind(str(spec.id)))
		canvas.add_child(button)
		ui_buttons.append(button)
	for i in range(ui_buttons.size()):
		ui_buttons[i].focus_next=ui_buttons[(i+1)%ui_buttons.size()].get_path()
		ui_buttons[i].focus_previous=ui_buttons[(i-1+ui_buttons.size())%ui_buttons.size()].get_path()

func _button_pressed(id: String) -> void:
	if editor_surface and not packet.get("game_mode",false): return
	if not fade_cover.visible: _advance("button",id)

func _command(action: String,id: String = "") -> void:
	command_sequence += 1
	var file = FileAccess.open("res://command.json.tmp",FileAccess.WRITE)
	file.store_string(JSON.stringify({"sequence":command_sequence,"revision":revision,"action":action,"id":id,"elapsed":elapsed,"revealed":body.visible_characters<0}))
	file.close()
	DirAccess.rename_absolute(ProjectSettings.globalize_path("res://command.json.tmp"),ProjectSettings.globalize_path("res://command.json"))
