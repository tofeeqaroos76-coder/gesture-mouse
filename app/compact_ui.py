"""Compact native-control view. Presentation only; no gesture decisions."""
import math
import tkinter as tk
from PIL import Image,ImageDraw,ImageTk


class SpeedDial(tk.Canvas):
    def __init__(self,parent,command):
        super().__init__(parent,width=94,height=150,bg='#f4f7fb',highlightthickness=0,takefocus=True)
        self.command=command;self.value=1.;self.drag_y=None;self.drag_value=1.
        self.bind('<ButtonPress-1>',self.begin)
        self.bind('<B1-Motion>',self.drag)
        self.bind('<ButtonRelease-1>',lambda e:setattr(self,'drag_y',None))
        self.bind('<MouseWheel>',lambda e:self.set(self.value+(.1 if e.delta>0 else -.1)))
        self.bind('<Up>',lambda e:self.set(self.value+.1))
        self.bind('<Down>',lambda e:self.set(self.value-.1))
        self.paint()
    def get(self):return self.value
    def set(self,value):
        new=round(max(.6,min(1.6,float(value))),1)
        if new!=self.value:
            self.value=new;self.paint();self.command(new)
    def begin(self,event):
        self.focus_set();self.drag_y=event.y;self.drag_value=self.value
    def drag(self,event):
        if self.drag_y is not None:self.set(self.drag_value+(self.drag_y-event.y)/100.)
    def paint(self):
        self.delete('all')
        self.create_text(47,13,text='跨屏速度',fill='#243046',font=('Microsoft YaHei',10))
        self.create_arc(13,34,81,102,start=225,extent=-270,style='arc',outline='#cdd9e5',width=6)
        fraction=(self.value-.6)
        if fraction>0:self.create_arc(13,34,81,102,start=225,extent=-270*fraction,style='arc',outline='#287dcc',width=6)
        self.create_oval(23,44,71,92,fill='#ffffff',outline='#aebed0',width=1)
        angle=math.radians(135+270*fraction)
        self.create_line(47,68,47+19*math.cos(angle),68+19*math.sin(angle),fill='#287dcc',width=3)
        self.create_text(47,116,text=f'{self.value:.1f}×',fill='#243046',font=('Microsoft YaHei',13,'bold'))
        self.create_text(47,140,text='拖动 / 滚轮',fill='#63758a',font=('Microsoft YaHei',9))


def camera_image(current,size):
    """Keep the camera aspect ratio; image is already mirrored by acquisition."""
    width,height=max(1,size[0]),max(1,size[1])
    canvas=Image.new('RGB',(width,height),'#192431')
    if current is None:
        return canvas
    frame=Image.fromarray(current['rgb'])
    fw,fh=frame.size;scale=min(width/fw,height/fh)
    w,h=max(1,round(fw*scale)),max(1,round(fh*scale))
    frame=frame.resize((w,h));d=ImageDraw.Draw(frame)
    hands=current.get('hands') or []
    if not hands and current.get('image'):
        hands=[dict(image_xyz=current['image'])]
    for hand in hands:
        points=hand.get('image_xyz')
        if not hand.get('numeric_valid',True) or points is None or len(points)!=21:continue
        p=[((1-v[0])*w,v[1]*h) for v in points]
        for chain in ((0,1,2,3,4),(0,5,6,7,8),(0,9,10,11,12),(0,13,14,15,16),(0,17,18,19,20)):
            d.line([p[i] for i in chain],fill='#63ee8c',width=2)
    canvas.paste(frame,((width-w)//2,(height-h)//2))
    return canvas


class CompactView(tk.Frame):
    def __init__(self,parent,set_speed):
        super().__init__(parent,bg='#f4f7fb')
        self.status=tk.Label(self,text='正在启动摄像头…',anchor='w',justify='left',
            font=('Microsoft YaHei',9),bg='#f4f7fb',fg='#37546c',wraplength=380,height=2)
        self.status.pack(side='bottom',fill='x',padx=6,pady=3)
        self.dial=SpeedDial(self,set_speed);self.dial.pack(side='right',padx=3)
        self.camera=tk.Label(self,bg='#192431');self.camera.pack(side='left',fill='both',expand=True,padx=(5,0),pady=4)
        self._current=None;self._size=None;self._status=None
    def update_frame(self,current,message,enabled):
        size=(self.camera.winfo_width(),self.camera.winfo_height())
        if current is not self._current or size!=self._size:
            im=camera_image(current,size)
            if size==self._size:
                self.camera.image.paste(im)
            else:
                photo=ImageTk.PhotoImage(im);self.camera.configure(image=photo);self.camera.image=photo
            self._current=current;self._size=size
        status=(message,enabled,max(180,self.winfo_width()-12))
        if status!=self._status:
            self.status.configure(text=message,fg='#257548' if enabled else '#9a5a22',wraplength=status[2])
            self._status=status
