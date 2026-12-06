extends Node

var mounted={}
var feedback_sequence=0
var nodes={}
var context={}

func encoded(value):
	if value is Color: return "#"+value.to_html()
	if value is Vector2: return [value.x,value.y]
	return value

func sync(packet: Dictionary,targets: Dictionary) -> void:
	nodes=targets
	context={"canvas":nodes.get("page"),"stage":nodes.get("scene"),"body":nodes.get("dialogue"),
		"asset_root":packet.get("asset_root",""),"editor":packet.get("editor_mode",false),"targets":nodes,
		"editor_preview":packet.get("editor_mode",false) and not packet.get("game_mode",false),
		"screen_fade":packet.get("screen_fade",0.0)}
	var alive=[]; var feedback=[]
	for binding in packet.get("script_bindings",[]):
		var id=str(binding.id); alive.append(id)
		var key=JSON.stringify([binding.path,packet.get("script_revision",[])])
		var item=mounted.get(id,{})
		if item.get("key","")!=key or item.has("instance") and not is_instance_valid(item.instance):
			var path="res://"+str(binding.path)
			var script=ResourceLoader.load(path,"GDScript",ResourceLoader.CACHE_MODE_IGNORE_DEEP) if FileAccess.file_exists(path) else null
			item["key"]=key
			if script is GDScript and script.can_instantiate() and script.get_instance_base_type()=="Node":
				if is_instance_valid(item.get("output")): item.output.queue_free()
				item["output"]=Control.new(); item.output.mouse_filter=Control.MOUSE_FILTER_IGNORE
				var parent=nodes.get(binding.target,nodes.page); parent.add_child(item.output)
				item.output.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
				item["instance"]=script.new(); item.output.add_child(item.instance)
				item.instance.set_process(false); item.instance.set_physics_process(false)
				item["properties"]=[]; item["error"]=""
				for p in item.instance.get_property_list():
					if p.usage&PROPERTY_USAGE_SCRIPT_VARIABLE and p.usage&PROPERTY_USAGE_EDITOR and p.type in [TYPE_BOOL,TYPE_INT,TYPE_FLOAT,TYPE_STRING,TYPE_COLOR,TYPE_VECTOR2]:
						item.properties.append({"name":p.name,"type":p.type,"hint":p.hint,"hint_string":p.hint_string,"default":encoded(item.instance.get(p.name))})
			else: item["error"]="脚本无法加载："+str(binding.path)+"；需要 extends Node，详情见错误信息。"
		item["target"]=binding.target
		if is_instance_valid(item.get("output")) and item.output.get_parent()!=nodes.get(binding.target):
			item.output.reparent(nodes.get(binding.target,nodes.page))
		if item.has("instance"):
			for p in item.properties:
				var value=binding.get("parameters",{}).get(p.name,p.default)
				var valid=typeof(value)==p.type or p.type in [TYPE_FLOAT,TYPE_INT] and typeof(value) in [TYPE_FLOAT,TYPE_INT] or p.type==TYPE_VECTOR2 and value is Array and value.size()==2 or p.type==TYPE_COLOR and value is String
				if not valid: value=p.default
				if p.type==TYPE_COLOR: value=Color(str(value))
				elif p.type==TYPE_VECTOR2 and value is Array and value.size()==2: value=Vector2(value[0],value[1])
				item.instance.set(p.name,value)
		mounted[id]=item
		feedback.append({"id":id,"path":binding.path,"properties":item.get("properties",[]),"error":item.get("error","")})
	for id in mounted.keys():
		if id not in alive:
			if is_instance_valid(mounted[id].get("output")): mounted[id].output.queue_free()
			mounted.erase(id)
	feedback_sequence+=1
	var file=FileAccess.open("res://script_feedback.json.tmp",FileAccess.WRITE)
	file.store_string(JSON.stringify({"sequence":feedback_sequence,"bindings":feedback})); file.close()
	DirAccess.rename_absolute("res://script_feedback.json.tmp","res://script_feedback.json")

func apply(time: float) -> void:
	for item in mounted.values():
		var target=nodes.get(item.target)
		if is_instance_valid(target) and item.has("instance") and item.instance.has_method("apply"):
			var scope=context.duplicate(); scope["target"]=target; scope["output"]=item.output
			item.instance.call("apply",scope,time)

func input_requests_advance(event: InputEvent, time: float) -> bool:
	for item in mounted.values():
		var instance=item.get("instance")
		if is_instance_valid(instance) and instance.has_method("on_input") and instance.call("on_input",event,time):
			return true
	return false
