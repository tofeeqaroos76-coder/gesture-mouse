"""V2.9 candidate: unchanged V2.7 left path, separate V and zoom heads.

Pure event processing. No camera, no native mouse; model outputs are not
calibrated probabilities. Never uses recording task labels at runtime.
"""
import hashlib,json,math
from pathlib import Path
import numpy as np
from core import Engine,CFG
from contact_candidate import configure,observe as left_observe
from thumb_scroll.features import features
from learned_click.features import extract,Predictor,PAIRS
from pinch_zoom import PinchZoom
ROOT=Path(__file__).parent
MODELS=ROOT/'v29_validation/models-02'
_models=None
def load():
 global _models
 if _models is None:
  report=json.loads((MODELS/'report.json').read_text('utf8'))
  _models={}
  for name in ('v','zoom'):
   p=MODELS/(name+'.npz')
   if hashlib.sha256(p.read_bytes()).hexdigest()!=report['models'][name]['sha256']:raise ValueError('V2.9 模型校验失败：'+name)
   _models[name]=Predictor(p)
 return _models

def scores(hand,width,height):
 p=np.asarray(hand.get('image_xyz'),float);w=np.asarray(hand.get('world_xyz'),float)
 if p.shape!=(21,3) or w.shape!=(21,3) or not np.isfinite(p).all() or not np.isfinite(w).all():return None
 x,v=features(p,width/height);z=extract(p,w,width,height)
 if not v[0] or z is None:return None
 models=load()
 return dict(v=float(models['v'](x)[0]),zoom=float(models['zoom'](z)),gap_bone=float(z[PAIRS.index((4,8))]))

def observation(hands,width=640,height=480):
 if width<=0 or height<=0:return None
 if not hands or len(hands)>2 or any(not h.get('numeric_valid',True) for h in hands):return None
 computed=[scores(h,width,height) for h in hands]
 if any(s is None for s in computed):return None
 base=left_observe(hands[0]['image_xyz'],hands[0]['world_xyz'],width,height) if len(hands)==1 else dict(valid=True,pose='TWO',center=(.5,.5))
 if base is None:return None
 return dict(base,hands=hands,width=width,height=height,new_scores=computed,
             display_pose='V' if len(hands)==1 and computed[0]['v']>=.85 else base['pose'])

class RightGestureEngine(Engine):
 """V formation is a pointer clutch, not drag motion.

 Mouse-down is not delayed. For the initial 300ms only the motion anchor is
 refreshed; clicks can release immediately. Deliberate drag begins afterward
 using the existing 14px distance threshold. This tradeoff needs live V-drag
 testing; no recorded V-drag ground truth was supplied.
 """
 def move(self,center,dt):
  if self.pressed and self.press_at is not None and self.previous-self.press_at<=.3:
   self.anchor=tuple(center);self.filtered=tuple(center);self.base=self.cursor
   return None
  return super().move(center,dt)

class ZoomClutch(PinchZoom):
 """Confirm motion separately from contact; expose scale limits honestly."""
 def __init__(self):
  super().__init__();self.motion_start=None;self.motion_log=0.;self.motion_confirmed=False
 def cancel(self):
  confirmed=self.motion_confirmed
  events=super().cancel()
  self.motion_start=None;self.motion_log=0.;self.motion_confirmed=False
  if not confirmed:
   for e in events:e['kind']='zoom_clutch_end'
  return events
 def update(self,t,poses,distance):
  scale=self.scale;self.scale=1.
  raw=super().update(t,poses,distance);events=[];self.scale=scale
  for e in raw:
   if e['kind']=='zoom_start':
    self.motion_start=t;self.motion_log=0.;self.motion_confirmed=False
    events.append(dict(e,kind='zoom_clutch_start'));continue
   if e['kind']=='zoom':
    requested=e['factor']
    if not self.motion_confirmed:
     self.motion_log+=math.log(requested)
     if t-self.motion_start<.12 or abs(self.motion_log)<.08:continue
     requested=math.exp(self.motion_log);self.motion_confirmed=True
     events.append(dict(kind='zoom_start'))
    new=max(.25,min(4.,scale*requested))
    e.update(requested_factor=requested,factor=new/scale,scale=new,at_limit=new in (.25,4.))
    self.scale=new
   events.append(e)
  return events

class VZoomEngine:
 def __init__(self):
  load();self.left=Engine(configure(dict(CFG)))
  self.right=RightGestureEngine(dict(CFG,short_pinch_enabled=False,rapid_contact=False,natural_move=False,drag_pixels=14))
  self.right_active=False;self.two=False;self.one_since=None;self.previous_time=None
  self.right_clicks=0;self.right_drags=0;self.zoom=ZoomClutch();self.zoom_scale=1.;self.diagnostics={}
 def __getattr__(self,k):return getattr(self.left,k)
 @property
 def pressed(self):return self.left.pressed or self.right.pressed
 def cancel(self,reason):
  events=self.left.cancel(reason)+[dict(e,button='right') for e in self.right.cancel(reason)]+self.zoom.cancel()
  self.right_active=False;self.two=False;self.one_since=None;return events
 def update(self,t,o):
  if not math.isfinite(t):return self.cancel('时间无效：释放')
  if self.previous_time is not None and t<=self.previous_time:return []
  gap=self.previous_time is not None and t-self.previous_time>.25;self.previous_time=t
  if gap or o is None:return self.cancel('追踪中断：已释放，重新准备')
  hands=o['hands'];sc=o['new_scores'];self.diagnostics=dict(scores=sc)
  if len(hands)==2:
   events=[]
   if not self.two:events=self.cancel('进入双手：取消单手按压');self.two=True
   self.one_since=None
   points=[np.asarray(h['image_xyz'])[[4,8],:2].mean(0)*[o['width'],o['height']] for h in hands]
   distance=float(np.linalg.norm(points[0]-points[1]))
   poses=['PINCH' if s['zoom']>=.8 else 'OPEN' if s['zoom']<=.2 else 'HOLD' for s in sc]
   events+=self.zoom.update(t,poses,distance);self.zoom_scale=self.zoom.scale
   self.diagnostics.update(zoom_poses=poses,distance_pixels=distance,zoom_state=self.zoom.state)
   self.left.status={'WAIT_OPEN':'双手先分开拇指食指','READY':'准备好：双手捏住后拉开／靠近','ACTIVE':'缩放中：保持捏住，松开任一只手结束'}[self.zoom.state]
   return events
  if self.two:
   events=self.zoom.cancel();self.left.status='缩放停止：剩余手先松开，再恢复单手'
   if o['pose']=='OPEN':
    if self.one_since is None:self.one_since=t
    if t-self.one_since>=.2:events+=self.cancel('恢复单手')
   else:self.one_since=None
   return events
  v=sc[0]['v'];is_v=v>=(.35 if self.right_active else .85)
  # Established left drags are never stolen by a transient V classification.
  if self.left.pressed:return self.left.update(t,o)
  if self.right_active or is_v:
   events=[]
   if not self.right_active:
    events=self.left.cancel('V右键');self.right.cursor=self.left.cursor;self.right_active=True
   part=self.right.update(t,dict(o,pose='PINCH' if is_v else 'OPEN'))
   self.left.cursor=self.right.cursor
   for e in part:
    if e['kind']=='click':self.right_clicks+=1
    if e['kind']=='up' and e.get('drag'):self.right_drags+=1
    events.append(dict(e,button='right'))
   self.left.status='V右键按住：保持V移动可拖动，恢复自然手形松开' if self.right.pressed else 'V手形确认中'
   if any(e['kind'] in ('up','cancel') for e in part):self.right_active=False;self.left.cancel('右键结束，恢复单手')
   if not is_v and not self.right.pressed and self.right.candidate=='OPEN' and t-self.right.since>.15:self.right_active=False
   return events
  self.right.update(t,dict(o,pose='OPEN'));self.right.cursor=self.left.cursor
  # A reviewed pre-V transition was visibly separated but the old personal
  # head called it contact. Veto ONLY a new press, with two independent pieces
  # of open evidence; never change an established left drag or release timing.
  if o['pose']=='PINCH' and sc[0]['zoom']<=.01 and sc[0]['gap_bone']>.5:
   o=dict(o,pose='OPEN');self.diagnostics['new_press_veto']='visible_separation'
  return self.left.update(t,o)
