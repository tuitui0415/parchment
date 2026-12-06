"""Human-readable performance script, derived from the current project state."""
import json
import hs_scene as stage

NAMES = {'scene': '场景框', 'scene.image': '背景图片', 'scene.text': '场景文字',
         'dialogue': '对白', 'cg': 'CG', 'memory': '回忆画面', 'memory.text': '回忆文字', 'subtitle': '独立字幕'}
FIELDS = dict(zip(
    'added visible x y w h anchor_x anchor_y zoom rotate alpha mirror asset text speaker portrait font label size color background border_color border_width border box padding line_spacing paragraph_spacing align fit image_zoom image_x image_y name_visible portrait_visible typewriter text_speed text_shake text_strength z frame frame_left frame_top frame_right frame_bottom legacy lifetime'.split(),
    '已加入 显示 横坐标 纵坐标 宽度 高度 水平锚点 垂直锚点 整体缩放 旋转 透明度 横向镜像 素材 正文 说话人 头像 字体 名称 字号 字色 底板颜色 边框颜色 边框粗细 边框 底板 内边距 行距 段距 对齐 适配 图片缩放 图片水平取景 图片垂直取景 显示姓名 显示头像 逐字显示 文字速度 文字抖动 文字抖动强度 层级 文本框素材 左切片 上切片 右切片 下切片 旧版对白 回忆结束方式'.split()))
CHANNELS = {'music': '音乐', 'ambience': '环境声', 'sound': '音效'}
VALUES = {'contain': '等比完整显示', 'cover': '等比填充裁切', 'stretch': '拉伸', 'native': '原始尺寸',
          'left': '左对齐', 'center': '居中', 'right': '右对齐', 'timed': '定时结束', 'hold': '保持到关闭'}


GEOMETRY = set('x y w h anchor_x anchor_y zoom rotate alpha mirror z'.split())
PANEL_STYLE = set('box background border border_color border_width frame frame_left frame_top frame_right frame_bottom'.split())
TEXT_STYLE = set('font size color padding line_spacing paragraph_spacing align typewriter text_speed text_shake text_strength'.split())
FIELDS.update(dict(zip(
    'dialogue_style portrait_side portrait_size portrait_gap portrait_fit portrait_frame portrait_frame_slice portrait_frame_alpha frame_alpha tape_asset tape_alpha tape_size tape_x tape_y name_side name_size name_font name_color nameplate_asset nameplate_slice nameplate_alpha clip_asset clip_alpha clip_size clip_x clip_y'.split(),
    '对白布局 头像方位 头像尺寸 框间距 头像适配 头像边框 头像边框切片 头像边框不透明度 文字边框不透明度 胶带素材 胶带不透明度 胶带尺寸 胶带水平偏移 胶带垂直偏移 姓名牌方位 姓名字号 姓名字体 姓名颜色 姓名牌素材 姓名牌切片 姓名牌不透明度 回形针素材 回形针不透明度 回形针尺寸 回形针水平偏移 回形针垂直偏移'.split())))
VALUES.update(classic='现有样式', collage='胶带与回形针')
VALUES.update(reading='纸面阅读')
FIELDS.update(four_sides='四面舞台',stage_face='舞台面',stage_turn_time='旋转秒数',
              reading_ui='阅读细线框')
FIELDS.update(portrait_zoom='头像取景缩放', portrait_x='头像水平取景', portrait_y='头像垂直取景')
FIELDS.update(parent='所属区域', image_owner='关联图片', lifetime='显示时长', image_duration='停留', image_fade='淡入淡出各')
FIELDS.update(parallax_enabled='场景视差', parallax_x='视差水平范围', parallax_y='视差垂直范围', parallax_smooth='视差平滑秒数',
              parallax='参与视差', parallax_depth='视差距离', parallax_fill='视差边缘预留')
FIELDS.update(character_id='角色库标识', outfit='服装', pose='姿势', expression='表情', head_asset='透明头部素材')
for prefix,label in [('head_','头部'),('head_source_','头部取景'),('head_clear_','原头部移除区域')]:
    FIELDS.update({prefix+axis:label+caption for axis,caption in [('x','横坐标'),('y','纵坐标'),('w','宽度'),('h','高度')]})
VALUES.update(screen='整个画面', scene='场景框内')
PANEL_STYLE |= set(stage.DIALOGUE_DEFAULTS)


def relevant_fields(key):
    fields = GEOMETRY | {'visible', 'label'}
    if key == 'scene': fields |= set(stage.PARALLAX_GLOBAL) | set(stage.parchment.DEFAULTS)
    if stage.is_image(key) or key.startswith('actor:'): fields |= {'parallax', 'parallax_depth'}
    if stage.is_image(key): fields.add('parallax_fill')
    if key == 'scene' or stage.is_text(key):
        fields |= PANEL_STYLE
        if key != 'scene': fields |= TEXT_STYLE | {'speaker'}
        if key == 'dialogue': fields |= {'portrait', 'name_visible', 'portrait_visible', 'legacy'} | set(stage.DIALOGUE_DEFAULTS)
    else:
        fields |= {'asset', 'fit'}
        if stage.is_image(key): fields |= {'image_zoom', 'image_x', 'image_y', 'parent', 'lifetime', 'image_duration', 'image_fade'}
    if key.startswith('image_text:'): fields |= {'parent', 'image_owner'}
    if key.startswith('actor:'): fields |= set(stage.characters.DEFAULTS)
    return fields


def name(key, state):
    if key.startswith(('image:', 'image_text:')):
        obj = state.get(key, {})
        label = obj.get('label') or obj.get('asset', '').replace('\\', '/').rsplit('/', 1)[-1] or key.split(':', 1)[1]
        return ('图片·' if stage.is_image(key) else '图片文字·')+label
    if key.startswith('actor:'):
        label = state.get(key, {}).get('label') or key[6:]
        return '人物·'+label
    return NAMES.get(key, key)


def value(key, v):
    if isinstance(v, bool): return '是' if v else '否'
    if isinstance(v, (int, float)):
        if key in ('image_duration', 'image_fade', 'parallax_smooth'): return '%g秒' % v
        if key in ('parallax_x', 'parallax_y'): return '%g像素' % v
        if key in ('x', 'y', 'w', 'h', 'alpha'): return '%g%%' % (v*100)
        if key == 'rotate': return '%g度' % v
        if key in ('zoom', 'image_zoom'): return '%g倍' % v
        if key == 'text_speed': return '%g字/秒' % v
        if key in ('size', 'padding', 'line_spacing', 'paragraph_spacing', 'border_width', 'text_strength', 'frame_left', 'frame_top', 'frame_right', 'frame_bottom'):
            return '%g像素' % v
        return '%g' % v
    if v == '': return '（空）'
    if '\n' in str(v): return json.dumps(v, ensure_ascii=False)
    return VALUES.get(v, str(v))


def render(doc, warnings=()):
    lines = [doc['title']+' 标准演出脚本', '格式版本：1',
             '来源：编辑器当前工程，包含尚未保存的有效修改。',
             '范围：全部章节、全部步骤；仅列本步修改，省略的内容继续继承。',
             '位置和尺寸以所属区域为基准：整个画面或场景框内；锚点取值0至1。',
             '图层属性表示本步结束状态；动画按本步参数从前一状态演出。',
             '正文与备注每行缩进四个空格；其中出现章节或区块标记仍是原文。正文操作“清空”与正文恰为“（清空）”不同。',
             '停止对象效果只停止动画；让图片消失需隐藏或移除图层。播放和停止是声音指令，省略声音区块表示继承。',
             '全新清空视觉内容和持续动画，声音继续；回忆文字和字幕不触发新对白。',
             '此文件供阅读和交接，编辑器工程仍保存为JSON；再次更新会覆盖此文件并备份上一版。']
    if warnings: lines += ['', '【校验提示】']+list(warnings)
    if doc.get('characters'):
        lines += ['', '【角色库】', '每种服装与姿势共用一张身体底图；透明头部按表情替换。对齐数值为图片比例。']
        for cid,role in doc['characters'].items():
            lines += ['角色：'+value('label',role['name'])+'；标识='+cid]
            for appearance in role['appearances']:
                lines += ['    服装='+value('outfit',appearance['outfit'])+'；姿势='+value('pose',appearance['pose'])+'；身体='+appearance['asset']]
                clear = ['%s=%s' % (FIELDS[k],value(k,appearance.get(k,v))) for k,v in stage.characters.DRAW_DEFAULTS.items() if k.startswith('head_clear_')]
                lines += ['    '+'；'.join(clear)]
                for expression in appearance['expressions']:
                    fields = ['表情='+value('expression',expression['name']),'透明头部='+ (expression['asset'] or '沿用身体原图')]
                    fields += ['%s=%s' % (FIELDS[k],value(k,expression.get(k[5:],v))) for k,v in stage.characters.DRAW_DEFAULTS.items() if k != 'head_asset' and not k.startswith('head_clear_')]
                    lines += ['        '+'；'.join(fields)]
    state = stage.initial_state()
    chapter = None
    for index, node in enumerate(doc['nodes']):
        before, state = state, stage.apply_node(state, node, doc.get('characters', {}))
        if chapter != node['chapter']:
            chapter = node['chapter']
            lines += ['', '# '+chapter]
        advance = stage.ADVANCE[node['advance']]
        if node['advance'] == 'delay':
            advance = '延时%g秒；从%s计时' % (node['advance_delay'], '文字显示完成后' if node['delay_anchor'] == 'text' else '本步开始')
            advance += '；允许点击提前推进='+('是' if node['allow_click'] else '否')
        lines += ['', '## %03d｜演出步骤' % (index+1), '步骤ID：'+node['id'],
                  '建立：'+('全新' if node['reset_visuals'] else '继承'), '推进：'+advance]
        visual, geometry, styles, texts = [], [], [], []
        explicit = {key for key, patch in node['changes'].items() if patch and 'text' in patch}
        intrinsic = {'say': 'dialogue', 'scene_text': 'scene.text', 'subtitle': 'subtitle', 'memory': 'memory.text'}.get(node['kind'])
        if intrinsic: explicit.add(intrinsic)
        targets = set(stage.added_layers(before)) | set(stage.added_layers(state)) | set(node['changes'])
        for key in sorted(targets, key=lambda k: (state.get(k, before.get(k, {})).get('z', 0), k)):
            old, new = before.get(key), state.get(key)
            label = name(key, state if new else before)
            if not new or not new['added']:
                if (old and old['added']) or key in node['changes'] and node['changes'][key] is None:
                    visual.append(label+'：从本步起移除；对象='+key)
                continue
            full = index == 0 or node['reset_visuals'] or not old or not old['added']
            patch = node['changes'].get(key) or {}
            keys = [prop for prop in new if prop in relevant_fields(key) and
                    (full or new[prop] != old.get(prop) or prop in patch and prop in GEOMETRY | {'visible'})]
            for destination, group in ((visual, [p for p in keys if p not in GEOMETRY | PANEL_STYLE | TEXT_STYLE]),
                                       (geometry, [p for p in keys if p in GEOMETRY]),
                                       (styles, [p for p in keys if p in PANEL_STYLE | TEXT_STYLE])):
                if group:
                    destination.append(label+'：对象='+key+'；'+'；'.join(FIELDS.get(prop, prop)+'='+value(prop, new[prop]) for prop in group))
            if key in explicit:
                block = {'dialogue': '台词', 'scene.text': '场景文字', 'subtitle': '字幕', 'memory.text': '回忆文字'}.get(key, '对象文字')
                text = new['text']
                speaker = new.get('speaker') or '旁白'
                execution = '发出新对白' if key == 'dialogue' else '主叙述文字' if stage.narrative_target(node) == key else '仅更新画面文字，不触发对白'
                if not text: execution = '仅清空画面文字'
                texts += ['', '【'+block+'】', '对象：'+key, '说话人：'+speaker,
                          '执行：'+execution, '正文操作：'+('替换' if text else '清空')]
                if text: texts += ['正文：']+['    '+line for line in text.split('\n')]
            elif new.get('text') and (full or not old or new['text'] != old.get('text')):
                visual.append(label+'：恢复画面文字（不发出新对白）='+json.dumps(new['text'], ensure_ascii=False))
        order = stage.added_layers(state)
        if index == 0 or node['reset_visuals'] or order != stage.added_layers(before):
            visual.append('层级从前到后：'+(' > '.join(name(k, state)+'〔'+k+'〕' for k in reversed(order)) or '空白画面'))
        if node['preset']:
            visual.append('构图预设：'+{'pure_text':'纯文字演出','restore':'恢复纯文字前构图'}[node['preset']])
        if node['kind'] == 'memory' or node['memory_action'] == 'start':
            visual.append('回忆：重新开始；结束方式='+VALUES[node['lifetime']]+'；停留=%g秒；淡入淡出各=%g秒' % (node['duration'], node['fade']))
        for key, timing in stage.image_starts(node, state).items():
            if key == 'memory' and (node['kind'] == 'memory' or node['memory_action'] == 'start'): continue
            visual.append(name(key, state)+'：重新开始显示；对象='+key+'；显示时长='+VALUES[timing['lifetime']]+
                          '；停留=%g秒；淡入淡出各=%g秒' % (timing['image_duration'], timing['image_fade']))
        if visual: lines += ['', '【画面】']+visual
        if geometry: lines += ['', '【构图】']+geometry
        if styles: lines += ['', '【样式】']+styles
        lines += texts
        cues = list(node['audio'])
        if node['kind'] in CHANNELS:
            cues.insert(0, dict(node, action='play', channel=node['kind'], delay=0))
        elif node['kind'] == 'stop': cues.insert(0, dict(node, action='stop', delay=0))
        if cues:
            lines += ['', '【声音】']
            for cue in cues:
                fields = ['延迟=%g秒' % cue['delay'], '淡入淡出=%g秒' % cue['fade']]
                if cue['action'] == 'play':
                    fields = ['素材='+cue['asset'], '音量=%g%%' % (cue['volume']*100), '循环='+value('loop',cue['loop'])]+fields
                lines.append(CHANNELS[cue['channel']]+'：'+('播放' if cue['action'] == 'play' else '停止')+'；'+'；'.join(fields))
        if node['animations'] or node['effect'] != 'none' or node['kind'] == 'effect':
            lines += ['', '【动画】']
            for anim in node['animations']:
                if anim['effect'] == 'stop':
                    lines.append('对象='+anim['target']+'（'+name(anim['target'],state)+'）；效果=停止此对象效果；画面=保持当前显隐')
                    continue
                lines.append('对象='+anim['target']+'（'+name(anim['target'],state)+'）；效果='+stage.ANIMATIONS[anim['effect']]+
                             '；时长=%g秒；延迟=%g秒；强度=%g；频率=%g；循环=%s；缓动=%s' %
                             (anim['duration'],anim['delay'],anim['amount'],anim['frequency'],value('loop',anim['loop']),stage.EASINGS[anim['easing']]))
                if anim['effect']=='blink': lines[-1]+='；闭眼停留=%g秒'%anim.get('hold',.1)
            if node['effect'] != 'none' or node['kind'] == 'effect':
                lines.append('全屏效果='+node['effect']+'；时长=%g秒；强度=%g' % (node['duration'],node['strength']))
        notes = []
        if node['fade'] and node['kind'] in ('scene','show','cg','hide_cg','hide_memory','hide_dialogue','hide_subtitle','hide','clear'): notes.append('步骤转场=%g秒' % node['fade'])
        if node['breakpoint']: notes.append('预览断点=是（仅编辑器使用）')
        if node['notes']: notes.append(node['notes'])
        if notes: lines += ['', '【备注】']+['    '+line for note in notes for line in note.rstrip().split('\n')]
    return '\n'.join(lines)+'\n'
