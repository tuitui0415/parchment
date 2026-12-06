extends Control

enum Mode { LINE, HEALTH, HEARTBEAT, SAN }

const TRACE_SAMPLES = 513
const STRAND_COUNT = 9
const STRAND_SAMPLES = 97
const SWEEP_SECONDS = 60.0 / 72.0

var mode: Mode = Mode.LINE:
	set(value):
		if value == Mode.HEARTBEAT and mode != value:
			_trace.fill(0.0)
			var period = 60.0 / bpm
			_beat_phase = 1.0 - minf(0.47, period * 0.94) / period
			_trace_position = 0.0
			_shown_bpm = bpm
			_shown_sweep = sweep_speed
		mode = value
		_refresh()
var health = 75.0:
	set(value):
		health = clampf(value, 0.0, 100.0)
		_refresh()
var bpm = 72.0:
	set(value):
		bpm = clampf(value, 40.0, 180.0)
		_refresh()
var sweep_speed = 1.0:
	set(value):
		sweep_speed = clampf(value, 0.6, 1.4)
		_refresh()
var sanity = 60.0:
	set(value):
		sanity = clampf(value, 0.0, 100.0)
		_refresh()

var _shown_health = 75.0
var _shown_bpm = 72.0
var _beat_phase = 0.0
var _shown_sweep = 1.0
var _trace_position = 0.0
var _trace = PackedFloat32Array()
var _points = PackedVector2Array()
var _threads: Array[PackedVector2Array] = []
var _san_knots: Array[PackedVector2Array] = []
var _san_ticks = PackedInt32Array()
var _san_wait = PackedFloat32Array()

func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	clip_contents = true
	# Two extra history points keep interpolation at the right edge away from new ink.
	_trace.resize(TRACE_SAMPLES + 1)
	_trace.fill(0.0)
	_san_ticks.resize(STRAND_COUNT)
	_san_wait.resize(STRAND_COUNT)
	for strand in range(STRAND_COUNT):
		var path = PackedVector2Array()
		path.resize(STRAND_SAMPLES)
		_threads.append(path)
		var knots = PackedVector2Array()
		knots.resize(9 + strand % 4)
		_san_knots.append(knots)
		_san_wait[strand] = 0.3 + (_noise(strand * 19.0 + 7.0) + 1.0) * 0.7
	resized.connect(_refresh)
	_refresh()

func adjust_value(direction: float) -> void:
	match mode:
		Mode.HEALTH:
			health += direction * 10.0
		Mode.HEARTBEAT:
			bpm += direction * 10.0
		Mode.SAN:
			sanity += direction * 10.0

func adjust_sweep(direction: float) -> void:
	if mode == Mode.HEARTBEAT:
		sweep_speed += direction * 0.1

func caption() -> String:
	match mode:
		Mode.HEALTH:
			return "HEALTH %d%%" % roundi(health)
		Mode.HEARTBEAT:
			return "HEART %d BPM | SPEED %.1fx" % [roundi(bpm), sweep_speed]
		Mode.SAN:
			return "SAN %d / 100" % roundi(sanity)
	return "LINE"

func _refresh() -> void:
	if not is_node_ready():
		return
	_rebuild()
	set_process(mode == Mode.HEARTBEAT or (mode == Mode.SAN and sanity < 100.0)
		or (mode == Mode.HEALTH and _shown_health != health))
	queue_redraw()

func _process(delta: float) -> void:
	match mode:
		Mode.HEALTH:
			_shown_health = lerpf(_shown_health, health, 1.0 - exp(-12.0 * delta))
			if absf(_shown_health - health) < 0.01:
				_shown_health = health
				set_process(false)
		Mode.HEARTBEAT:
			_advance_heartbeat(delta)
		Mode.SAN:
			var changed = false
			for strand in range(STRAND_COUNT):
				_san_wait[strand] -= delta * lerpf(6.0, 26.0, 1.0 - sanity / 100.0)
				if _san_wait[strand] <= 0.0:
					_san_ticks[strand] += 1
					var seed = strand * 37.0 + _san_ticks[strand] * 113.0
					_san_wait[strand] = 0.8 + (_noise(seed + 23.0) + 1.0) * 0.95
					changed = true
			if not changed:
				return
		_:
			return
	_rebuild()
	queue_redraw()

func _advance_heartbeat(delta: float) -> void:
	var previous_bpm = _shown_bpm
	var previous_sweep = _shown_sweep
	_shown_bpm = lerpf(_shown_bpm, bpm, 1.0 - exp(-8.0 * delta))
	_shown_sweep = lerpf(_shown_sweep, sweep_speed, 1.0 - exp(-6.0 * delta))
	var cycles = (previous_bpm + _shown_bpm) * 0.5 * delta / 60.0
	var steps = (previous_sweep + _shown_sweep) * 0.5 * delta / SWEEP_SECONDS * (TRACE_SAMPLES - 1)
	var end = _trace_position + steps
	# New samples enter at the left; fixed-size history moves the whole wave right.
	var first = maxi(int(floor(_trace_position)) + 1, int(floor(end)) - _trace.size() + 1)
	for sample in range(first, int(floor(end)) + 1):
		var fraction = (sample - _trace_position) / steps
		var period = 60.0 / lerpf(previous_bpm, _shown_bpm, fraction)
		var phase = fposmod(_beat_phase + cycles * fraction, 1.0)
		# Reverse emission time so the travelling shape still reads P-QRS-T left to right.
		_trace[sample % _trace.size()] = _ecg_height(fposmod(-phase, 1.0) * period, period)
	_beat_phase = fposmod(_beat_phase + cycles, 1.0)
	_trace_position = fposmod(end, _trace.size())

func _rebuild() -> void:
	var middle = size.y * 0.5
	if mode == Mode.HEARTBEAT:
		_points.resize(TRACE_SAMPLES)
		var period = 60.0 / _shown_bpm
		for sample in range(TRACE_SAMPLES):
			var x = size.x * sample / (TRACE_SAMPLES - 1)
			var source = fposmod(_trace_position - sample, _trace.size())
			var index = int(floor(source)) % _trace.size()
			var height = lerpf(_trace[index], _trace[(index + 1) % _trace.size()], fposmod(source, 1.0))
			if sample == 0:
				height = _ecg_height(fposmod(-_beat_phase, 1.0) * period, period)
			_points[sample] = Vector2(x, middle + height)
	else:
		_points.resize(2)
		var width = size.x * _shown_health / 100.0 if mode == Mode.HEALTH else size.x
		_points[0] = Vector2(0.0, middle)
		_points[1] = Vector2(width, middle)
	if mode == Mode.SAN:
		_build_san()

func _pulse(time: float, center: float, radius: float) -> float:
	return maxf(0.0, 1.0 - absf(time - center) / radius)

func _rounded_wave(time: float, start: float, peak: float, end: float) -> float:
	if time <= start or time >= end:
		return 0.0
	var phase = (time - start) / (peak - start) if time < peak else (end - time) / (end - peak)
	return 0.5 - 0.5 * cos(PI * phase)

func _ecg_height(time: float, period: float) -> float:
	# Stylized P-QRS-T: rounded P/T, a narrow QRS, and a flat recovery interval.
	var y = -4.5 * _rounded_wave(time, 0.025, 0.065, 0.105)
	y += 3.0 * _pulse(time, 0.155, 0.014) - 18.0 * _pulse(time, 0.175, 0.009)
	y += 7.5 * _pulse(time, 0.2, 0.019)
	var recovery_end = minf(0.47, period * 0.94)
	y -= 6.0 * _rounded_wave(time, 0.235, lerpf(0.235, recovery_end, 0.6), recovery_end)
	return y

func _noise(seed: float) -> float:
	return fposmod(sin(seed * 12.9898) * 43758.5453, 1.0) * 2.0 - 1.0

func _build_san() -> void:
	var severity = pow(1.0 - sanity / 100.0, 1.35)
	for strand in range(STRAND_COUNT):
		var seed = strand * 37.0 + _san_ticks[strand] * 113.0
		var length = 0.0
		for knot in range(_san_knots[strand].size()):
			if knot > 0:
				length += 0.35 + (_noise(seed + knot * 43.0 + 11.0) + 1.0) * 0.725
			_san_knots[strand][knot] = Vector2(length, _noise(seed + knot * 17.0))
		for knot in range(_san_knots[strand].size()):
			_san_knots[strand][knot].x /= length
		var amplitude = severity * lerpf(2.0, 7.0, float(strand) / (STRAND_COUNT - 1))
		var shift = _noise(seed + 3.0) * severity * 12.0
		var bias = (float(strand % 3) - 1.0) * severity * 1.4
		var segment = 1
		for sample in range(STRAND_SAMPLES):
			var along = float(sample) / (STRAND_SAMPLES - 1)
			var edge = smoothstep(0.0, 0.04, along) * (1.0 - smoothstep(0.96, 1.0, along))
			while segment < _san_knots[strand].size() - 1 and along > _san_knots[strand][segment].x:
				segment += 1
			var start = _san_knots[strand][segment - 1]
			var end = _san_knots[strand][segment]
			# Hold flat through each unequal segment, then use a short straight join.
			var join = minf(0.012, (end.x - start.x) * 0.2)
			var offset = lerpf(start.y, end.y, clampf((along - end.x + join) / join, 0.0, 1.0))
			_threads[strand][sample] = Vector2(clampf(along * size.x + shift * edge, 0.0, size.x),
				size.y * 0.5 + (bias + offset * amplitude) * edge)

func _draw() -> void:
	if mode == Mode.LINE or (mode == Mode.SAN and sanity == 100.0):
		draw_line(_points[0], _points[1], Color.WHITE, 1.0)
	elif mode == Mode.SAN:
		var severity = 1.0 - sanity / 100.0
		if severity > 0.0:
			for path in _threads:
				draw_polyline(path, Color(1.0, 1.0, 1.0, lerpf(0.2, 0.85, severity)), 0.65, true)
		draw_polyline(_points, Color(1.0, 1.0, 1.0, 1.0 - severity * 0.65), 1.0, true)
	elif mode != Mode.HEALTH or _shown_health > 0.0:
		draw_polyline(_points, Color.WHITE, 1.0, true)
