"""Pure virtual pointer/button engine. No camera, UI, threads or OS injection."""
import json
import math
from pathlib import Path
from short_pinch import ShortPinch

CFG=json.loads((Path(__file__).parent/'config.json').read_text('utf-8'))


class Engine:
    def __init__(self,cfg=None):
        self.cfg=dict(CFG if cfg is None else cfg)
        self.cfg.setdefault('natural_move',False)
        self.short_pinch=ShortPinch(self.cfg)
        self.cursor=(.5,.5);self.pressed=False;self.armed=False
        self.previous=None;self.candidate=None;self.since=0.;self.active=None
        self.anchor=None;self.base=None;self.filtered=None;self.press_position=None
        self.max_travel=0.;self.release_since=None;self.unknown_since=None
        self.last_click=None;self.releases=0;self.doubles=0;self.drags=0
        self.pending_contact=None;self.rapid_open=None;self.press_at=None
        self.status='先分开拇指食指，捏合才会按下'
        self.events=[]

    def cancel(self,reason):
        self.short_pinch.reset()
        events=[]
        if self.pressed:events.append(dict(kind='cancel',reason=reason,cursor=self.cursor))
        self.pressed=False;self.armed=False;self.active=None
        self.candidate=None;self.anchor=None;self.release_since=None;self.unknown_since=None
        self.last_click=None;self.status=reason
        self.pending_contact=None;self.rapid_open=None;self.press_at=None
        return events

    def finish_release(self,t,source=None):
        """One observed release; notification time is now, never backdated."""
        drag=self.max_travel>=self.cfg['drag_pixels']
        events=[dict(kind='up',cursor=self.cursor,drag=drag)]
        self.pressed=False;self.anchor=None;self.active=None;self.armed=True
        self.release_since=None;self.rapid_open=None;self.pending_contact=None
        if drag:
            self.drags+=1;self.last_click=None;self.status='已松开：拖动／框选结束'
        else:
            double=(self.last_click is not None and t-self.last_click[0]<=self.cfg['virtual_double_seconds']
                and math.hypot((self.cursor[0]-self.last_click[1][0])*600,(self.cursor[1]-self.last_click[1][1])*400)<=self.cfg['virtual_double_pixels'])
            self.releases+=1;self.doubles+=int(double)
            events.append(dict(kind='click',double=double,cursor=self.cursor))
            self.last_click=None if double else (t,self.cursor)
            self.status='双击' if double else '单击'
        if source:
            for event in events:event['source']=source
        return events

    def move(self,center,dt):
        if self.anchor is None:
            self.anchor=tuple(center);self.filtered=tuple(center);self.base=self.cursor
            return None
        alpha=1-math.exp(-max(dt,0)/self.cfg['smoothing_seconds'])
        self.filtered=tuple(a+alpha*(b-a) for a,b in zip(self.filtered,center))
        target=tuple(a+(b-c)*self.cfg['cursor_gain'] for a,b,c in zip(self.base,self.filtered,self.anchor))
        # Native control accumulates relative motion across hand re-entries.
        # Only the virtual preview has a 0..1 canvas. Keep its default unchanged.
        if not self.cfg.get('unbounded_pointer',False):
            target=tuple(max(0.,min(1.,v)) for v in target)
        old=self.cursor;self.cursor=target
        if self.pressed:
            self.max_travel=max(self.max_travel,math.hypot((target[0]-self.press_position[0])*600,(target[1]-self.press_position[1])*400))
        if target==old:return None
        event=dict(kind='move',cursor=target)
        if self.cfg.get('unbounded_pointer',False):
            event.update(motion_dt=dt,dragging=self.pressed and self.max_travel>=self.cfg['drag_pixels'])
        return event

    def update(self,t,observation):
        if not math.isfinite(t):return self.cancel('时间无效，已取消')
        # Only a new captured sample can advance confirmation or button state.
        if self.previous is not None and t<=self.previous:return []
        dt=0 if self.previous is None else t-self.previous
        self.previous=t
        if observation is None or not observation.get('valid',False):return self.cancel('未检测到一只完整手：已释放并暂停')
        center=observation.get('center',())
        if len(center)!=2 or not all(math.isfinite(x) and 0<=x<=1 for x in center):return self.cancel('位置无效')
        if dt<0 or dt>self.cfg['maximum_frame_gap']:
            return self.cancel('画面间断：已释放，分开两指后恢复')
        pose=observation['pose'];events=[]
        if (self.cfg.get('rapid_contact') and self.pressed and
            (self.max_travel>=self.cfg['drag_pixels'] or (self.press_at is not None and t-self.press_at>.6))):
            # New correction heads target short clicking only. Established
            # drag/hold states keep the original detector and release debounce.
            pose=observation.get('uncorrected_pose',pose)
        self.effective_pose=pose
        if pose in ('UP','DOWN') and not self.pressed:
            self.armed=False
        if pose!=self.candidate:self.candidate=pose;self.since=t
        stable=t-self.since
        # A transient fist classification must not revoke readiness before the
        # existing fist mode itself has confirmed. Held-button safety is below.
        if pose=='FIST' and not self.pressed and stable>=self.cfg['fist_confirm_seconds']:
            self.armed=False
        if self.pressed:
            self.short_pinch.reset()
            if pose!='UNKNOWN':self.unknown_since=None
            if pose in ('FIST','UP','DOWN'):
                return self.cancel('切换手势：取消当前按压，不补发点击')
            if pose=='OPEN':
                if self.release_since is None:self.release_since=t
                if self.cfg.get('rapid_contact'):
                    self.rapid_open=(t,tuple(center)) if observation.get('contact_xy_score',1)<=.1 else None
                # Faster click release, but preserve v1 drag interruption tolerance.
                dragging=self.max_travel>=self.cfg['drag_pixels']
                release_time=self.cfg.get('release_confirm_seconds',self.cfg['pinch_confirm_seconds'])
                if not dragging:release_time=self.cfg.get('click_release_confirm_seconds',release_time)
                if t>self.release_since and t-self.release_since>=release_time-1e-8:
                    events.extend(self.finish_release(t))
                # Freeze while releasing: no cursor displacement caused by opening.
                return events
            if (self.cfg.get('rapid_contact') and pose=='PINCH' and self.rapid_open is not None
                and self.max_travel<self.cfg['drag_pixels'] and self.press_at is not None
                and t-self.press_at<=.6
                and self.cfg.get('click_release_confirm_seconds',.04)-1e-8<=t-self.rapid_open[0]<=self.cfg['maximum_frame_gap']):
                # One observed OPEN between two short contacts is real evidence
                # of a release, not an invitation to widen the double interval.
                # Held pinches and established drags retain normal debouncing.
                events=self.finish_release(t,'observed_short_reopen')
                self.pending_contact=(t,tuple(center)) if observation.get('contact_correction_score',0)>=.8 else None
                self.candidate='PINCH';self.since=t
                return events
            self.rapid_open=None
            self.release_since=None
            if pose=='UNKNOWN':
                if self.unknown_since is None:self.unknown_since=t
                if t-self.unknown_since>.3:return self.cancel('捏合状态不明确：已取消')
                return events
            self.unknown_since=None
            event=self.move(center,dt)
            if event:events.append(event)
            self.status='左键保持：移动可拖动／框选，松开结束'
            return events
        if pose=='OPEN' and stable>=self.cfg['open_confirm_seconds']-1e-8:self.armed=True
        if self.cfg.get('rapid_contact'):
            pending=self.pending_contact
            if pending is not None and pose=='OPEN' and self.armed:
                elapsed=t-pending[0]
                self.pending_contact=None
                if (self.cfg.get('press_confirm_seconds',.04)-1e-8<=elapsed<=self.cfg['maximum_frame_gap']
                    and observation.get('contact_xy_score',1)<=.1):
                    # A whole OPEN->PINCH->OPEN cycle was captured. A solitary
                    # uncertain PINCH does not immediately issue a mouse down.
                    # As with ordinary release, opening-hand displacement is
                    # frozen; it is NOT movement observed while held down.
                    self.max_travel=0.;self.press_position=self.cursor
                    return [dict(kind='down',cursor=self.cursor,source='observed_short_contact')]+self.finish_release(t,'observed_short_contact')
            if (pose=='PINCH' and self.armed and pending is None
                and observation.get('contact_correction_score',0)>=.8):
                self.pending_contact=(t,tuple(center))
            elif pose not in ('PINCH','OPEN'):self.pending_contact=None
        short=self.short_pinch.observe(t,observation,self.armed,self.pressed)
        if short is not None:
            # Notify now; do not backdate a button event to candidate_at.
            self.releases+=1;self.armed=False;self.anchor=None;self.active=None
            self.candidate='OPEN';self.since=t;self.last_click=None
            self.status='单击：短捏合周期已确认'
            common=dict(cursor=self.cursor,source='short_pinch_cycle',**short)
            return [dict(kind='down',**common),dict(kind='up',drag=False,**common),
                    dict(kind='click',double=False,**common)]
        if pose=='PINCH' and self.armed and stable>=self.cfg.get('press_confirm_seconds',self.cfg['pinch_confirm_seconds'])-1e-8:
            self.short_pinch.reset()
            self.pressed=True;self.armed=False;self.press_position=self.cursor;self.max_travel=0.
            self.pending_contact=None;self.rapid_open=None;self.press_at=t
            self.anchor=None;self.move(center,0.);self.active='PINCH';self.release_since=None
            self.status='左键已按下'
            return [dict(kind='down',cursor=self.cursor)]
        if self.cfg['natural_move'] and pose=='OPEN' and stable>=self.cfg['open_confirm_seconds']-1e-8:
            if self.active!='OPEN':self.anchor=None;self.active='OPEN'
            event=self.move(center,dt)
            if event:events.append(event)
            self.status='自然未捏合移动：捏合点击，保持捏合可拖动'
        elif not self.cfg['natural_move'] and pose=='FIST' and stable>=self.cfg['fist_confirm_seconds']-1e-8:
            if self.active!='FIST':self.anchor=None;self.active='FIST'
            event=self.move(center,dt)
            if event:events.append(event)
            self.status='握拳移动：未按鼠标键'
        elif pose in ('UP','DOWN') and stable>=self.cfg['thumb_confirm_seconds']-1e-8:
            self.anchor=None;self.active=pose;self.armed=False
            self.last_click=None  # A completed scroll interrupts a click pair.
            events.append(dict(kind='scroll',delta=(1 if pose=='UP' else -1)*self.cfg['scroll_pixels_per_second']*dt))
            self.status='页面向上滚动' if pose=='UP' else '页面向下滚动'
        else:
            self.anchor=None;self.active=None
            if pose=='PINCH' and not self.armed:self.status='先分开拇指食指，再捏合；握拳不会按下'
            elif pose=='FIST' and self.cfg['natural_move']:self.status='握拳不移动；自然分开两指后移动'
            elif pose in ('UP','DOWN','FIST'):self.status='正在确认手形'
            elif pose=='OPEN':self.status='正在确认自然未捏合移动' if self.cfg['natural_move'] else '待命：握拳移动，捏合点击'
            else:self.status='手形过渡中：光标冻结'
        return events
