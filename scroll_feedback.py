"""Read-only scroll feedback. Never changes observations or emits input."""


def scroll_feedback(engine, observation, *, paused=False, stale=False):
    if paused:
        return '滚动已暂停'
    if stale or not observation or not observation.get('valid', False):
        return '滚动停止：没有新鲜、完整的手部结果'
    if engine.pressed:
        return '左键按住中：先松开，再做滚动手势'
    pose = observation['pose']
    if observation.get('gesture_route')=='thumb_sideways':
        return '已识别拇指手形：请朝上或朝下；侧向时不滚动'
    if pose in ('UP', 'DOWN'):
        direction = '上' if pose == 'UP' else '下'
        if engine.active == pose:
            return f'正在向{direction}滚动：保持手势继续，收回拇指停止'
        elapsed = max(0., (engine.previous or 0.) - engine.since)
        remaining = max(0., engine.cfg['thumb_confirm_seconds'] - elapsed)
        return f'拇指向{direction}：确认中，还需约 {remaining:.2f} 秒'
    if observation.get('gesture_route')=='contact' and observation.get('geometry_pose') in ('UP','DOWN'):
        return '旧规则像拇指，但拇指模型未确认；暂保留原捏合判定'
    if observation.get('geometry_pose') in ('UP', 'DOWN'):
        return '判断有冲突：手形像拇指手势，但捏合模型未判为松开'
    curls = observation.get('curls', [])
    compact = observation.get('compact', [])
    if len(curls) != 4 or len(compact) != 4:
        return '未进入滚动：等待手形数据'
    if min(curls) < 50 or max(compact) > .70:
        return '未进入滚动：其余四指需收拢，只伸出大拇指'
    if not observation.get('thumb_extended'):
        return '未进入滚动：大拇指尚未判为伸直'
    if not observation.get('vertical'):
        return '未进入滚动：大拇指需指向画面上方或下方'
    if max(observation.get('thumb_up_margin', 0), observation.get('thumb_down_margin', 0)) < .5:
        return '未进入滚动：拇指未明显伸出四指轮廓'
    return '滚动待命：只伸大拇指，向上或向下保持'
