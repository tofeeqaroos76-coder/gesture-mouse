"""Conservative release-confirmed short-cycle path, separate from held drag.

Does not turn one close sample into an immediate press. A strictly decreasing
two-OPEN approach, one close sample, and confirmed OPEN can complete a short tap.
Skeleton-only false contact with the same trajectory remains indistinguishable.
"""
import math


class ShortPinch:
    def __init__(self,cfg):
        self.cfg=cfg;self.reset()

    def reset(self):
        self.history=[];self.pending=None;self.previous=None;self.approach_ratio=None

    def observe(self,t,observation,armed,pressed):
        if not self.cfg.get('short_pinch_enabled',False) or not armed or pressed:
            self.reset();return None
        ratio=observation.get('image_pinch_ratio')
        if ratio is None or not math.isfinite(ratio) or ratio<0:
            self.reset();return None
        if self.previous is not None and t-self.previous>self.cfg['maximum_frame_gap']:
            self.reset()
        self.previous=t
        pose=observation['pose'];center=observation['center']
        if self.pending is not None:
            p=self.pending
            # Same 600x400 pointer units/gain, conservatively before smoothing.
            # Check every observed position, so moving out and back cannot pass.
            travel=math.hypot((center[0]-p['center'][0])*600,(center[1]-p['center'][1])*400)*self.cfg['cursor_gain']
            if travel>=self.cfg['drag_pixels']-1e-8 or t-p['at']>self.cfg['maximum_frame_gap']:
                self.reset();return None
            p['max_travel']=max(p['max_travel'],travel)
            if pose=='PINCH' and ratio<=self.cfg['pinch_close'] and p['open_since'] is None:
                # Two very close samples may still span less than 40ms. The
                # original engine takes over immediately if its hold confirms.
                return None
            if pose!='OPEN' or ratio<self.cfg['pinch_open']:
                self.reset();return None
            if p['open_since'] is None:p['open_since']=t
            release=self.cfg.get('click_release_confirm_seconds',self.cfg['release_confirm_seconds'])
            if t>p['open_since'] and t-p['open_since']>=release-1e-8:
                result=dict(candidate_at=p['at'],notified_at=t,max_travel=p['max_travel'])
                self.reset();return result
            return None
        if pose=='PINCH' and ratio<=self.cfg['pinch_close'] and len(self.history)==2:
            a,b=self.history
            if (a[1]>b[1]>=self.cfg['pinch_open']
                    and t-b[0]<=self.cfg['maximum_frame_gap']
                    and self.approach_ratio is not None and ratio<self.approach_ratio):
                self.pending=dict(at=t,center=tuple(center),open_since=None,max_travel=0.)
            self.history=[];self.approach_ratio=None
        elif pose=='OPEN' and ratio>=self.cfg['pinch_open']:
            self.history=(self.history+[(t,ratio)])[-2:]
            self.approach_ratio=ratio
        elif (pose=='HOLD' and len(self.history)==2
                and self.cfg['pinch_close']<ratio<self.cfg['pinch_open']
                and self.history[0][1]>self.history[1][1]
                and t-self.history[-1][0]<=self.cfg['maximum_frame_gap']
                and self.approach_ratio is not None and ratio<self.approach_ratio):
            # Before contact, HOLD is a normal approach, not evidence of OPEN.
            # Do not append it or refresh the last OPEN's 250ms deadline.
            self.approach_ratio=ratio
        else:self.history=[];self.approach_ratio=None
        return None
