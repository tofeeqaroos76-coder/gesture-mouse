"""Opt-in arbitration: frozen left engine, own fist head, two-hand zoom clutch."""
import math
import hashlib
from pinch_zoom import PinchZoom
import numpy as np
from pathlib import Path
from thumb_scroll.features import features,Predictor
from core import Engine,CFG
from contact_candidate import observe,configure
from geometry import observe as geometry

def zoom_pose(p):
    """Do not extrapolate the personal single-hand head to visibly open hands.

    Reuse the original geometric hysteresis only for the new zoom clutch.
    These thresholds still need a new two-hand live check.
    """
    if not p:return 'UNKNOWN'
    ratio=p.get('image_pinch_ratio')
    if ratio is None or not math.isfinite(ratio):return 'UNKNOWN'
    if ratio>=CFG['pinch_open']:return 'OPEN'
    if p['pose']=='PINCH' and ratio<=CFG['pinch_close']:return 'PINCH'
    return 'HOLD'

def observation(hands,width=640,height=480):
    valid=[h for h in hands if h.get('numeric_valid',True)]
    if len(valid)!=len(hands):return None  # Do not turn an invalid two-hand frame into a single-hand click.
    if not valid:return None
    base=observe(valid[0]['image_xyz'],valid[0]['world_xyz'],width,height) if len(valid)==1 else dict(valid=True,pose='TWO',center=(.5,.5))
    if base is None:return None
    return dict(base,hands=valid,width=width,height=height)

class FullEngine:
    def __init__(self,enable_experimental_zoom=False):
        self.enable_experimental_zoom=enable_experimental_zoom
        self.left=Engine(configure(dict(CFG)))
        self.right=Engine(dict(CFG,short_pinch_enabled=False,rapid_contact=False,natural_move=False,drag_pixels=14))
        self.right_active=False;self.two=False;self.one_since=None;self.zoom_anchor=None;self.zoom_since=None
        self.zoom_last=None;self.previous_time=None;self.right_clicks=0;self.right_drags=0;self.zoom_scale=1.
        self.zoom_direction=0;self.absent_since=None
        self.direction_candidate=0;self.direction_since=None
        self.zoom=PinchZoom()
        model_path=Path(__file__).parent/'extra_validation/fist-02/model.npz'
        if hashlib.sha256(model_path.read_bytes()).hexdigest()!='7828a5b6f7153b4cea1a9d63147d16485c4590e5161c8d6fa85db7cbdf2820b1':raise ValueError('握拳模型校验失败')
        self.fist_model=Predictor(model_path)
    def __getattr__(self,key):return getattr(self.left,key)
    @property
    def pressed(self):return self.left.pressed or self.right.pressed
    def cancel(self,reason):
        events=self.left.cancel(reason)
        events += [dict(e,button='right') for e in self.right.cancel(reason)]
        self.right_active=False;self.two=False;self.one_since=None;self.zoom_anchor=None;self.zoom_since=None;self.zoom_last=None
        self.zoom_direction=0;self.absent_since=None
        self.direction_candidate=0;self.direction_since=None
        events+=self.zoom.cancel()
        return events
    def update(self,t,o):
        if not math.isfinite(t):return self.cancel('时间无效：已释放')
        if self.previous_time is not None and t<=self.previous_time:return []
        gap=self.previous_time is not None and t-self.previous_time>.25;self.previous_time=t
        if gap or o is None:return self.cancel('追踪中断：释放并重新准备')
        self.absent_since=None
        hands=o.get('hands',[])
        if len(hands)==2:
            if not self.enable_experimental_zoom:return self.cancel('双手缩放尚未验收，不触发控制')
            events=[]
            if not self.two:
                events=self.cancel('进入双手缩放：取消按压');self.two=True;self.zoom_since=t
            self.one_since=None
            # Camera-space pinch points; world origins differ across hands.
            points=[np.asarray(h['image_xyz'])[[4,8],:2].mean(0)*[o['width'],o['height']] for h in hands]
            distance=float(np.linalg.norm(points[0]-points[1]))
            observations=[observe(h['image_xyz'],h['world_xyz'],o['width'],o['height']) for h in hands]
            poses=[zoom_pose(p) for p in observations]
            events+=self.zoom.update(t,poses,distance);self.zoom_scale=self.zoom.scale
            self.left.status={'WAIT_OPEN':'双手先分开拇指食指，准备缩放','READY':'双手同时捏住，开始缩放','ACTIVE':'缩放中：保持双手捏住，松开任一只手结束'}[self.zoom.state]
            return events
        if self.two:
            # One hand disappearing during zoom is not a left/right gesture.
            events=self.zoom.cancel()
            self.left.status='双手追踪中断，已停止缩放；剩余手分开两指后恢复'
            if o['pose']=='OPEN':
                if self.one_since is None:self.one_since=t
                if t-self.one_since>=.2:events+=self.cancel('恢复单手，重新准备')
            else:self.one_since=None
            return events
        g=geometry(hands[0]['image_xyz'],hands[0]['world_xyz'],o['width'],o['height'])
        if g is None:return self.cancel('骨架无效')
        x,valid=features(hands[0]['image_xyz'],o['width']/o['height'])
        fist=bool(valid[0] and self.fist_model(x)[0]>=(.2 if self.right_active else .95) and o.get('gesture_route')!='thumb')
        if self.left.pressed:return self.left.update(t,o)
        if self.right_active or fist:
            events=[]
            if not self.right_active:
                events=self.left.cancel('握拳右键');self.right.cursor=self.left.cursor;self.right_active=True
            ro=dict(g,pose='PINCH' if fist else 'OPEN')
            part=self.right.update(t,ro)
            self.left.cursor=self.right.cursor
            for e in part:
                if e['kind']=='click':self.right_clicks+=1
                if e['kind']=='up' and e.get('drag'):self.right_drags+=1
                events.append(dict(e,button='right'))
            self.left.status='右键按住：移动拖动，松拳结束' if self.right.pressed else '正在确认握拳／松开'
            if any(e['kind'] in ('up','cancel') for e in part):self.right_active=False;self.left.cancel('右键结束，重新准备')
            if not fist and not self.right.pressed and self.right.candidate=='OPEN' and t-self.right.since>.15:self.right_active=False
            return events
        self.right.update(t,dict(g,pose='OPEN'))
        self.right.cursor=self.left.cursor
        return self.left.update(t,o)
