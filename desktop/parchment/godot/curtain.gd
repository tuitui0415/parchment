extends Control

var values=PackedFloat32Array()
var opening=0
var closing=0
const STRIDE=3251
var current: Array = []

func _ready() -> void:
	mouse_filter=Control.MOUSE_FILTER_IGNORE
	clip_contents=true
	resized.connect(queue_redraw)
	var file=FileAccess.open("res://curtain_motion.bin",FileAccess.READ)
	assert(file.get_buffer(4).get_string_from_ascii()=="PCT1")
	opening=file.get_16(); closing=file.get_16()
	assert(file.get_16()==50 and file.get_16()==65)
	values=file.get_buffer(file.get_length()-12).to_float32_array()

func show_pose(obj: Dictionary) -> void:
	var pose: Array=obj.get("curtain",["curtain_close",1.0 if obj.get("curtain_closed",false) else 0.0])
	if pose!=current: current=pose; queue_redraw()

func geometry(effect: String, phase: float) -> Array:
	if (effect=="curtain_open" and phase>=1.0) or (effect=="curtain_close" and phase<=0.0): return [0.0,[]]
	var count=opening if effect=="curtain_open" else closing
	var cursor=clampf(phase,0.0,1.0)*(count-1)
	var left=int(cursor); var blend=cursor-left
	var base=0 if effect=="curtain_open" else opening*STRIDE
	var a=base+left*STRIDE; var b=base+mini(left+1,count-1)*STRIDE
	var progress=lerpf(values[a],values[b],blend); var lines=[]
	var height=1280.0*9.0/21.0
	for line in range(50):
		var points=PackedVector2Array()
		for row in range(65):
			var index=1+line*65+row
			points.append(Vector2(lerpf(values[a+index],values[b+index],blend),(.5+(height-1.0)*row/64.0)/height))
		lines.append(points)
	return [progress,lines]

func _draw() -> void:
	if current.is_empty() or values.is_empty(): return
	var shape=geometry(current[0],current[1]); var progress=shape[0]
	if progress<=0.0: return
	var lines=shape[1]
	for points in lines:
		for i in range(points.size()): points[i]*=size
	if progress>=1.0: draw_rect(Rect2(Vector2.ZERO,size),Color.BLACK)
	else:
		for side in range(2):
			var polygon: PackedVector2Array=lines[48+side].duplicate()
			polygon[0].y=0.0; polygon[-1].y=size.y
			polygon.append(Vector2(size.x*side,size.y)); polygon.append(Vector2(size.x*side,0))
			draw_colored_polygon(polygon,Color.BLACK)
	for points in lines: draw_polyline(points,Color.WHITE,1.0,true)
	draw_rect(Rect2(Vector2.ZERO,size).grow(-.5),Color.WHITE,false,1.0)
