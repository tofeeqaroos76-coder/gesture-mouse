"""Virtual files, selection rectangle and page. Never accesses real files."""
import math

class Surface:
    def __init__(self):
        self.items=[dict(name='示例文件 '+str(i+1),x=60+(i%3)*150,y=65+(i//3)*130) for i in range(6)]
        self.selected=set();self.down=None;self.drag=None;self.offset=(0,0);self.box=None
        self.opened=None;self.page=0.;self.saved_positions=None
    def point(self,c):return (c[0]*600,c[1]*400)
    def hit(self,p):
        return next((i for i,o in enumerate(self.items) if abs(p[0]-o['x'])<42 and abs(p[1]-o['y'])<38),None)
    def consume(self,events):
        for e in events:
            kind=e['kind']
            if kind=='scroll':self.page=max(0.,min(1800.,self.page-e['delta']))
            elif kind=='down':
                self.down=self.point(e['cursor']);self.drag=self.hit(self.down)
                self.saved_positions=[(o['x'],o['y']) for o in self.items]
                self.offset=(0,0) if self.drag is None else (self.items[self.drag]['x']-self.down[0],self.items[self.drag]['y']-self.down[1])
                if self.drag is not None:self.selected={self.drag}
                else:self.selected=set()
            elif kind=='move' and self.down is not None:
                p=self.point(e['cursor'])
                if math.dist(p,self.down)>=8:
                    if self.drag is not None:
                        o=self.items[self.drag];o['x']=max(43,min(557,p[0]+self.offset[0]));o['y']=max(40,min(360,p[1]+self.offset[1]))
                    else:
                        self.box=(min(self.down[0],p[0]),min(self.down[1],p[1]),max(self.down[0],p[0]),max(self.down[1],p[1]))
                        l,t,r,b=self.box
                        self.selected={i for i,o in enumerate(self.items) if l<=o['x']<=r and t<=o['y']<=b}
            elif kind in ('up','cancel'):
                if kind=='cancel' and self.saved_positions:
                    for o,(x,y) in zip(self.items,self.saved_positions):o['x'],o['y']=x,y
                self.down=None;self.drag=None;self.box=None;self.saved_positions=None
            elif kind=='click' and e['double']:
                i=self.hit(self.point(e['cursor']))
                if i is not None:self.opened=self.items[i]['name']
