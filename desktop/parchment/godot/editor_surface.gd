extends RefCounted

var surface: SubViewport
var owner: SceneTree
var playing=false
var active=true
var time=-1.0
var clock=0.0
var sequence=-1
var seek_sequence=-1
var frame_sequence=0
var dirty=4
var input_sequence=0

func _init(tree: SceneTree):
	owner=tree
	surface=SubViewport.new(); surface.size=Vector2i(800,450)
	surface.render_target_update_mode=SubViewport.UPDATE_ALWAYS
	owner.root.add_child(surface)
	RenderingServer.frame_post_draw.connect(publish)
	read_control()

func read_control() -> void:
	if not FileAccess.file_exists("res://editor_control.json"): return
	var data=JSON.parse_string(FileAccess.get_file_as_string("res://editor_control.json"))
	if not data is Dictionary or int(data.sequence)==sequence: return
	sequence=int(data.sequence); playing=bool(data.playing); active=bool(data.get("active",true))
	if int(data.get("seek_sequence",data.sequence))!=seek_sequence:
		seek_sequence=int(data.get("seek_sequence",data.sequence)); time=float(data.time)
		if time>=0: clock=time
	surface.size=Vector2i(int(data.size[0]),int(data.size[1])); wake()
	for item in data.get("inputs",[]):
		if int(item.sequence)<=input_sequence: continue
		input_sequence=int(item.sequence)
		var event: InputEvent
		if item.type=="move": event=InputEventMouseMotion.new()
		elif item.type in ["button","wheel"]:
			event=InputEventMouseButton.new(); event.button_index=int(item.get("button",MOUSE_BUTTON_LEFT)); event.pressed=bool(item.pressed)
		elif item.type=="key":
			event=InputEventKey.new(); event.keycode=int(item.key); event.pressed=bool(item.pressed); event.shift_pressed=bool(item.get("shift",false))
			event.echo=bool(item.get("echo",false))
		else: continue
		if event is InputEventMouse: event.position=Vector2(item.x,item.y)*Vector2(surface.size); event.global_position=event.position
		surface.push_input(event,true)
		if owner.packet.get("game_mode",false): owner.game_input(event)

func wake() -> void:
	dirty=4; surface.render_target_update_mode=SubViewport.UPDATE_ALWAYS

func tick(delta: float, final_time: float) -> bool:
	if not active: return false
	if playing: clock+=delta; dirty=4
	elif time<0: clock=final_time
	return dirty>0

func publish() -> void:
	if dirty<=0 or not is_instance_valid(owner.canvas): return
	var img=surface.get_texture().get_image()
	if img.is_empty(): return
	img.convert(Image.FORMAT_RGBA8)
	frame_sequence+=1
	var name="editor_frame_%d.rgba"%(frame_sequence%2)
	var file=FileAccess.open("res://"+name,FileAccess.WRITE)
	file.store_buffer(img.get_data()); file.close()
	var meta={"sequence":frame_sequence,"file":name,"width":img.get_width(),"height":img.get_height(),"time":clock,
		"overflow":owner.body.get_content_height()>owner.body.size.y+1}
	file=FileAccess.open("res://editor_frame.json.tmp",FileAccess.WRITE); file.store_string(JSON.stringify(meta)); file.close()
	DirAccess.rename_absolute("res://editor_frame.json.tmp","res://editor_frame.json")
	dirty-=1
	if dirty<=0 and not playing:
		surface.render_target_update_mode=SubViewport.UPDATE_DISABLED
		owner.viewport.render_target_update_mode=SubViewport.UPDATE_DISABLED
		for view in owner.face_views+owner.face_overlay_views: view.render_target_update_mode=SubViewport.UPDATE_DISABLED
