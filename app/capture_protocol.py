"""Manual intent labels. No automatic action switching or event truth claims."""
import threading

TASKS={'single':'单击','double':'双击','drag':'捏住拖动','fist':'自然移动（不点／不捏）','no_click':'不点击／自然摆手',
    'hold_pinch':'捏住不动再松开','near_no_contact':'靠近但不接触','loss_pinch':'捏住后移出画面',
    # Pose-hold blocks exist to train a personal pinch detector on the user's own hand.
    'pose_pinch_natural':'捏合·自然','pose_pinch_grip':'捏合·grip','pose_click_cycle':'连续捏合',
    'pose_open':'两指分开','pose_open_small':'分开·微开','pose_open_wide':'分开·全开',
    'pose_fist':'握拳','pose_thumb_up':'拇指向上',
    'pose_thumb_down':'拇指向下','pose_idle':'自然放松'}

class CaptureProtocol:
    def __init__(self,tasks=None):
        self.tasks=dict(TASKS if tasks is None else tasks)
        self.lock=threading.Lock();self.current=None;self.blocks=[]
    def start(self,task,at):
        if task not in self.tasks:raise ValueError('未知动作')
        with self.lock:
            if self.current is not None:raise ValueError('请先结束当前段')
            self.current=dict(block_id=len(self.blocks)+1,task=task,name=self.tasks[task],
                start=at,ready_at=at+3.,end=None,actual_count=None,
                label_policy='User-selected block intent, not frame/event ground truth')
            return dict(self.current)
    def snapshot(self,at):
        with self.lock:
            if self.current is None:return dict(phase='idle',block_id=None,task=None)
            b=self.current
            return dict(phase='prepare' if at<b['ready_at'] else 'perform',
                block_id=b['block_id'],task=b['task'],name=b['name'],ready_at=b['ready_at'])
    def finish(self,at,count=None,reason='user_finished'):
        if count is not None and (type(count) is not int or not 0<=count<=1000):raise ValueError('次数应为0到1000的整数，或留空')
        with self.lock:
            if self.current is None:return None
            b=dict(self.current,end=at,actual_count=count,end_reason=reason,
                performed=at>=self.current['ready_at'])
            self.blocks.append(b);self.current=None
            return b
