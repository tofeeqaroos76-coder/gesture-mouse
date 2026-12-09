"""Two-hand clutch: prepare open -> pinch both -> move -> release either.
No direction guessing or gesture labels from a recording are used here.
"""
import math
class PinchZoom:
    def __init__(self):
        self.state='WAIT_OPEN';self.since=None;self.previous=None;self.release_since=None
        self.distance=None;self.scale=1.
    def cancel(self):
        events=[dict(kind='zoom_end',cancelled=True)] if self.state=='ACTIVE' else []
        self.state='WAIT_OPEN';self.since=None;self.release_since=None;self.distance=None
        return events
    def update(self,t,poses,distance):
        if not math.isfinite(t):return self.cancel()
        if self.previous is not None and t<=self.previous:return []
        gap=self.previous is not None and t-self.previous>.25;self.previous=t
        if gap or len(poses)!=2 or not math.isfinite(distance) or distance<30:return self.cancel()
        if any(p not in ('OPEN','PINCH','HOLD') for p in poses):return self.cancel()
        if self.state=='WAIT_OPEN':
            if poses==['OPEN','OPEN']:
                if self.since is None:self.since=t
                if t-self.since>=.1-1e-8:self.state='READY';self.since=None
            else:self.since=None
            return []
        if self.state=='READY':
            if poses==['PINCH','PINCH']:
                if self.since is None:self.since=t
                if t-self.since>=.08-1e-8:
                    self.state='ACTIVE';self.distance=distance;self.since=None
                    return [dict(kind='zoom_start')]
            else:self.since=None
            return []
        if 'OPEN' in poses:
            if self.release_since is None:self.release_since=t
            if t-self.release_since>=.06-1e-8:
                events=self.cancel()
                for e in events:e['cancelled']=False
                return events
            return []  # Opening motion must never resize the target.
        if self.release_since is not None:
            self.distance=distance;self.release_since=None;return []
        if 'HOLD' in poses:
            self.distance=distance;return []
        ratio=distance/self.distance
        if abs(math.log(ratio))<.02:return []
        # Large landmark jumps are not an intentional zoom.
        if ratio<.65 or ratio>1.55:return self.cancel()
        factor=max(.85,min(1.18,ratio));new=max(.25,min(4.,self.scale*factor))
        factor=new/self.scale;self.scale=new;self.distance=distance
        return [dict(kind='zoom',factor=factor,scale=new)]
