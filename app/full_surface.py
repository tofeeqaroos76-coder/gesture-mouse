"""Isolated right-button and zoom demo; no native input or file operations."""
from surface import Surface
class FullSurface(Surface):
    def __init__(self):
        super().__init__();self.right=Surface();self.right.items=self.items
        self.zoom_scale=1.;self.right_message='右键菜单尚未触发'
    def consume(self,events):
        for event in events:
            if event['kind']=='zoom':self.zoom_scale=event['scale'];continue
            if event.get('button')=='right':
                e=dict(event)
                if e['kind']=='click':
                    e['double']=False
                    target=self.right.hit(self.right.point(e['cursor']))
                    self.right_message='右键菜单：'+('空白处' if target is None else self.items[target]['name'])
                if e['kind']=='up' and e.get('drag'):self.right_message='右键拖动完成（虚拟演示）'
                self.right.consume([e]);self.selected=set(self.right.selected)
            else:super().consume([event])
