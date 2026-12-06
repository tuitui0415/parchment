extends RefCounted

const GEOMETRY = ["x","y","w","h","zoom","rotate","alpha","image_zoom","image_x","image_y"]

static func pose(spec: Dictionary, time: float) -> Dictionary:
	var result = spec.pose.duplicate(true)
	var ordered = spec.animations.duplicate()
	ordered.sort_custom(func(a,b): return a.effect=="move" and b.effect!="move")
	for a in ordered:
		var local = time+float(a.get("age",0))-float(a.delay)
		var t = clampf(local/maxf(.01,float(a.duration)),0.0,1.0)
		var active = local>=0 and (a.loop or local<a.duration)
		var phase = local*float(a.frequency)*TAU
		var easing=a.get("easing","smooth")
		var eased = t*t*(3.0-2.0*t) if easing=="smooth" else t*t if easing=="in" else 1.0-pow(1.0-t,2) if easing=="out" else t
		if a.effect in ["fade_out","slide_out","zoom_out"]:
			if local>=a.duration: result.visible=false
			elif a.from.visible: result.visible=true
		match str(a.effect):
			"move":
				if a.easing=="smooth": t=t*t*(3.0-2.0*t)
				elif a.easing=="in": t=t*t
				elif a.easing=="out": t=1.0-pow(1.0-t,2)
				for key in GEOMETRY: result[key]=lerpf(float(a.from[key]),float(a.to[key]),t)
			"fade_in": result.alpha *= eased
			"fade_out": result.alpha *= 1.0-eased
			"slide_in": result.x += (1.0-t)*a.amount*.01
			"slide_out": result.x += t*a.amount*.01
			"zoom_in": result.zoom *= maxf(.01,t)
			"zoom_out": result.zoom *= maxf(.01,1.0-t)
			"scroll_left": result["scroll"]=fposmod(maxf(0,local)/a.duration if a.loop else t,1.0)
			"film_grain","film_dust":
				if active:
					var film=film_pose(a.effect,local,a.duration,a.frequency)
					result["film_offset"]=film[0]; result.alpha*=film[1]*a.amount*.01
			"blink": result["blink"]=blink_closure(fposmod(local,a.duration) if a.loop and local>=0 else local,a.duration,a.get("hold",.1))
			"curtain_open","curtain_close": result["curtain"]=[a.effect,1.0 if a.effect=="curtain_close" and a.from.get("curtain_closed",false) else t]
			"shake":
				if active:
					result.x += sin(phase)*a.amount/spec.parent_size[0]
					result.y += sin(phase*1.7)*a.amount*.4/spec.parent_size[1]
			"float":
				if active: result.y += sin(phase)*a.amount/spec.parent_size[1]
			"breathe":
				if active: result.zoom *= 1.0+sin(phase)*a.amount*.001
			"flicker":
				if active: result.alpha *= .35+.65*(.5+.5*sin(phase))
			"blur":
				if active: result["blur"]=float(a.amount)
			"border_shake","boil":
				if active: result["border_motion"]=[a.effect,phase,a.amount]
	return result

static func film_pose(effect: String, elapsed: float, duration: float, frequency: float) -> Array:
	var time=maxf(0,elapsed)
	var frame=int(time*frequency) if effect=="film_grain" else int(time/duration)
	var seed=(frame*frame*17+frame*137+1031)%65521
	var offset=Vector2((seed*73%257)/257.0,(seed*151%263)/263.0)
	var opacity=1.0
	if effect=="film_dust":
		var phase=time/duration-frame
		var start=.08+(seed%71)/100.0; var span=.08+(seed%19)/100.0
		var pulse=(phase-start)/span
		opacity=pow(sin(PI*pulse),2) if pulse>0 and pulse<1 and seed%5!=0 else 0.0
	return [offset,opacity]

static func blink_closure(elapsed: float, duration: float, hold: float) -> float:
	if elapsed<=0 or elapsed>=duration: return 0.0
	var edge=maxf(.005,(duration-hold)*.5)
	var t=clampf(minf(elapsed/edge,(duration-elapsed)/edge),0.0,1.0)
	return t*t*(3.0-2.0*t)

class Blink extends Control:
	var closure=0.0
	func _draw() -> void:
		if closure<=0: return
		var top=PackedVector2Array([Vector2.ZERO,Vector2(size.x,0)])
		var bottom=PackedVector2Array([Vector2(0,size.y),size])
		for i in range(32,-1,-1):
			var x=i/32.0
			var y=maxf(0.0,.5*closure-.125*sin(PI*closure)*(1.0-pow(2.0*x-1.0,2)))*size.y
			top.append(Vector2(x*size.x,y)); bottom.append(Vector2(x*size.x,size.y-y))
		draw_colored_polygon(top,Color.BLACK); draw_colored_polygon(bottom,Color.BLACK)

class Margin extends Control:
	var inset=0.0
	func _draw() -> void:
		if inset<=0: return
		draw_rect(Rect2(0,0,size.x,inset),Color.BLACK)
		draw_rect(Rect2(0,size.y-inset,size.x,inset),Color.BLACK)
		draw_rect(Rect2(0,0,inset,size.y),Color.BLACK)
		draw_rect(Rect2(size.x-inset,0,inset,size.y),Color.BLACK)

static func crop(obj: Dictionary, size: Vector2, texture_size: Vector2) -> Vector4:
	if obj.fit=="stretch": return Vector4(0,0,1,1)
	var ratio = size/texture_size
	var factor = maxf(ratio.x,ratio.y) if obj.fit=="cover" else minf(ratio.x,ratio.y)
	if obj.fit=="native": factor=1.0
	var span = size/(texture_size*factor*float(obj.image_zoom))
	return Vector4((1.0-span.x)*obj.image_x,(1.0-span.y)*obj.image_y,span.x,span.y)

class Border extends Control:
	var pose: Dictionary = {}
	func _draw() -> void:
		if not pose.get("border",false) or pose.get("border_width",0)<=0: return
		var points = PackedVector2Array([Vector2(1,1),Vector2(size.x-2,1),size-Vector2(2,2),Vector2(1,size.y-2)])
		var motion = pose.get("border_motion",[])
		if not motion.is_empty():
			if motion[0]=="border_shake":
				for i in range(4): points[i]+=Vector2(sin(motion[1]),cos(motion[1]))*motion[2]
			else:
				var rough = PackedVector2Array()
				for i in range(4):
					var a=points[i]; var b=points[(i+1)%4]
					for j in range(10):
						var wobble=sin(int(motion[1]*2)+i*17+j*9)*motion[2]*.35
						rough.append(a.lerp(b,j/10.0)+Vector2(wobble if a.x==b.x else 0,wobble if a.y==b.y else 0))
				points=rough
		points.append(points[0])
		draw_polyline(points,Color(pose.border_color),float(pose.border_width),true)
