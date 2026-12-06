extends RefCounted

static func transition(source: Array, target: Array, time: float) -> Array:
	if time<=0: return source
	if time>=1: return target
	if source==target: return target
	var start=source.duplicate(); var t=clampf(time,0,1)
	var close_time=.2 if source[1]>0 else 0.0
	var open_time=.2 if target[1]>0 else 0.0
	if close_time>0 and t<close_time:
		start[1]=lerpf(float(source[1]),0,t/close_time); return start
	start[1]=0.0
	var amount=clampf((t-close_time)/(1.0-close_time-open_time),0,1)
	amount=amount*amount*(3.0-2.0*amount)
	for i in [0,2,3]: start[i]=lerpf(float(source[i]),float(target[i]),amount)
	if open_time>0: start[1]=clampf((t-(1.0-open_time))/open_time,0,1)*target[1]
	return start

static func point(x: float, y: float, depth: float, size: Vector2) -> Vector3:
	var scale = 1.0+depth/(size.x*1.875)
	return Vector3((x-size.x*.5)*scale,(size.y*.5-y)*scale,-depth)

static func meshes(pose: Array, size: Vector2, outline: bool, inset: float = 0.0) -> Array:
	var progress=float(pose[0]); var split=float(pose[1]); var top=float(pose[2]); var bottom=float(pose[3])
	var depth_inset=size.x*4.0/14.0*(top+bottom)
	var cuts=[0.0,size.x*3.0/14.0*progress,size.x*(1.0-3.0/14.0*progress),size.x]
	var xs=[0.0,cuts[1]+depth_inset,cuts[2]-depth_inset,size.x]
	var tops=[0.0,size.y*top,size.y*top,0.0]
	var bottoms=[size.y,size.y*(1.0-bottom),size.y*(1.0-bottom),size.y]
	var depth=size.x*150.0/1280.0*clampf((top+bottom)/.15,0,1)
	var depths=[0.0,depth,depth,0.0]
	var vertices=PackedVector3Array(); var uvs=PackedVector2Array(); var indices=PackedInt32Array(); var lines=PackedVector3Array()
	for panel in range(3):
		var left_gap=3.0*split if panel>0 else 0.0
		var right_gap=3.0*split if panel<2 else 0.0
		if cuts[panel+1]-cuts[panel]<.01: continue
		var start=vertices.size()
		var points=[point(xs[panel]+left_gap,tops[panel],depths[panel],size),
			point(xs[panel+1]-right_gap,tops[panel+1],depths[panel+1],size),
			point(xs[panel+1]-right_gap,bottoms[panel+1],depths[panel+1],size),
			point(xs[panel]+left_gap,bottoms[panel],depths[panel],size)]
		for i in range(points.size()):
			points[i].x*=1.0-2.0*inset/size.x; points[i].y*=1.0-2.0*inset/size.y
		vertices.append_array(points)
		uvs.append_array([Vector2((cuts[panel]+left_gap)/size.x,0),Vector2((cuts[panel+1]-right_gap)/size.x,0),
			Vector2((cuts[panel+1]-right_gap)/size.x,1),Vector2((cuts[panel]+left_gap)/size.x,1)])
		for i in range(start,start+4): uvs[i]=Vector2(inset,inset)/size+uvs[i]*(Vector2.ONE-Vector2(inset,inset)*2.0/size)
		indices.append_array([start,start+1,start+2,start,start+2,start+3])
		if outline or progress>0:
			for edge in range(4):
				for segment in range(16):
					lines.append_array([points[edge].lerp(points[(edge+1)%4],segment/16.0)+Vector3(0,0,.2),
						points[edge].lerp(points[(edge+1)%4],(segment+1)/16.0)+Vector3(0,0,.2)])
	var arrays=[]; arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX]=vertices; arrays[Mesh.ARRAY_TEX_UV]=uvs; arrays[Mesh.ARRAY_INDEX]=indices
	var background=ArrayMesh.new(); background.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,arrays)
	var ink=ArrayMesh.new()
	if not lines.is_empty():
		var line_arrays=[]; line_arrays.resize(Mesh.ARRAY_MAX); line_arrays[Mesh.ARRAY_VERTEX]=lines
		ink.add_surface_from_arrays(Mesh.PRIMITIVE_LINES,line_arrays)
	return [background,ink]
