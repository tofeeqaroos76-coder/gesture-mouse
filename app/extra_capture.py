"""Manual four-action capture only. No gesture decisions or mouse outputs.

The detector thread records every processed perform-frame before the UI can
discard preview frames. RGB is mirrored; numeric landmarks are camera-space.
Hand array indices/handedness are detections, not persistent tracking IDs.
"""
import argparse,hashlib,importlib.util,json,math,queue,threading,time
from pathlib import Path
from capture_protocol import CaptureProtocol
from evidence_capture import EvidenceWriter
from recording import Recorder
from frame_delivery import publish_result,take_results

ROOT=Path(__file__).resolve().parent
TASKS={'right_click':'右键：握拳再松开','right_drag':'右键拖动：握拳移动',
       'zoom_in':'放大：双手分开','zoom_out':'缩小：双手靠近'}
GUIDES={
    'right_click':'一只手：自然张开 → 握拳 → 松开，算1次。自然做5次，每次之间稍停。',
    'right_drag':'一只手：握拳保持 → 移动一段距离 → 松开，算1次。做5次，可换方向和幅度。',
    'zoom_in':'两只手完整入镜：从较近开始，向两侧分开，算1次。做5次；每次结束先放下双手再准备。',
    'zoom_out':'两只手完整入镜：从较远开始，逐渐靠近，算1次。做5次；每次结束先放下双手再准备。'}

V_ZOOM_TASKS={'v_right_click':'V 右键','pinch_zoom_in':'放大：双手捏合拉开','pinch_zoom_out':'缩小：双手捏合靠近'}
V_ZOOM_GUIDES={
    'v_right_click':'自然手形 → 食指、中指伸直分开比 V（拇指不碰食指）→ 恢复自然手形，算1次。自然做5次，每次稍停。',
    'pinch_zoom_in':'双手完整入镜：先分开各自的拇指和食指 → 同时捏住 → 保持捏住并把双手拉开 → 松开，算1次。做5次；松开后再归位。',
    'pinch_zoom_out':'双手完整入镜并相距较远：先分开各自的拇指和食指 → 同时捏住 → 保持捏住并把双手靠近 → 松开，算1次。做5次；松开后再归位。'}

def pack_hands(result):
    """Keep both raw hand sets and model labels, including missing world data."""
    hands=[]
    for i,landmarks in enumerate(result.hand_landmarks):
        world=result.hand_world_landmarks[i] if i<len(result.hand_world_landmarks) else None
        categories=result.handedness[i] if i<len(result.handedness) else []
        image=[[float(p.x),float(p.y),float(p.z)] for p in landmarks]
        xyz=None if world is None else [[float(p.x),float(p.y),float(p.z)] for p in world]
        valid=(len(image)==21 and xyz is not None and len(xyz)==21
               and all(math.isfinite(v) for p in image+xyz for v in p))
        def finite(points):
            return None if points is None else [[v if math.isfinite(v) else None for v in p] for p in points]
        hands.append(dict(detection_index=i,image_xyz=finite(image),world_xyz=finite(xyz),numeric_valid=valid,
            handedness=[dict(label=c.category_name,score=float(c.score) if math.isfinite(c.score) else None) for c in categories]))
    return hands

def run(camera=0,render_check=False,profile='original'):
    if profile not in ('original','v_zoom_test'):raise ValueError('未知采集方案')
    tasks=V_ZOOM_TASKS if profile=='v_zoom_test' else TASKS
    guides=V_ZOOM_GUIDES if profile=='v_zoom_test' else GUIDES
    import tkinter as tk
    from PIL import Image,ImageDraw,ImageFont,ImageTk
    ui=tk.Tk();ui.title('V右键＋捏合缩放测试采集｜不控制鼠标' if profile=='v_zoom_test' else '新增四手势采集｜握拳右键＋双手缩放｜不控制鼠标')
    ui.geometry('1000x830');ui.minsize(850,750)
    if render_check:ui.withdraw()
    protocol=CaptureProtocol(tasks);stop=threading.Event();inbox=queue.Queue(maxsize=1)
    source=ROOT/'runtime_support/preview.py'
    folder=ROOT/('diagnostics-v-zoom' if profile=='v_zoom_test' else 'diagnostics-extra')/('run-'+time.strftime('%Y%m%d-%H%M%S')+'-'+str(time.time_ns()))
    recorder=None if render_check else Recorder(folder,no_images=False)
    evidence=None if render_check else EvidenceWriter(folder/'evidence',enabled=True,max_frames=6000,allowed_tasks=tasks)
    def record(kind,**fields):
        if recorder:recorder.put(dict(kind=kind,at=time.monotonic(),**fields))
    record('metadata',schema='two_hand_manual_capture_v1',tasks=tasks,instructions=guides,profile=profile,
           intended_usage='test_only_initially_not_training' if profile=='v_zoom_test' else 'development_capture',
           no_native_mouse=True,no_control_engine=True,images_local_only=True,
           policy='Only manual perform frames saved; task is block intent, not per-frame action truth.',
           coordinates='image_xyz normalized unmirrored camera; RGB mirrored; x_display=1-x; world_xyz is estimated per-hand local space, NOT a shared two-hand metric coordinate system.',
           hand_identity='detection_index and handedness can swap; no persistent hand IDs claimed',
           source_sha256={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in ('extra_capture.py','capture_protocol.py','evidence_capture.py','recording.py')},
           detector_source_sha256=hashlib.sha256(source.read_bytes()).hexdigest())
    chosen=tk.StringVar(value=next(iter(tasks)));count=tk.StringVar(value='')
    note=tk.StringVar(value='选动作 → 开始这一段 → 等3秒准备 → 自然做5次 → 填次数 → 结束这一段。')
    guide=tk.StringVar(value=guides[chosen.get()]);closing=False;fault='';current=None;thread=None
    tk.Label(ui,text='本地保存画面与双手骨架（可能含脸和背景），不上传，不控制任何鼠标。',
             font=('Microsoft YaHei',12),fg='#9c4625',wraplength=950).pack(pady=7)
    choices=tk.Frame(ui);choices.pack(fill='x',padx=8);radios=[]
    for col,(key,name) in enumerate(tasks.items()):
        button=tk.Radiobutton(choices,text=name,variable=chosen,value=key,indicatoron=False,
            command=lambda:guide.set(guides[chosen.get()]),font=('Microsoft YaHei',11),padx=6,pady=9)
        button.grid(row=0,column=col,sticky='ew',padx=2);choices.columnconfigure(col,weight=1);radios.append(button)
    tk.Label(ui,textvariable=guide,font=('Microsoft YaHei',12),wraplength=950,fg='#244c73').pack(pady=7)
    controls=tk.Frame(ui);controls.pack()
    def save_blocks():
        if recorder:(folder/'capture_blocks.json').write_text(json.dumps(protocol.blocks,ensure_ascii=False,indent=2),encoding='utf8')
    def begin():
        if fault or closing:return
        if current is None or time.monotonic()-current['at']>.5:
            note.set('先等待摄像头画面正常显示，再开始录制。');return
        block=protocol.start(chosen.get(),time.monotonic());record('capture_start',block=block)
        count.set('');begin_button.configure(state='disabled');end_button.configure(state='normal')
        for b in radios:b.configure(state='disabled')
    def finish(reason='user_finished'):
        value=count.get().strip()
        if reason=='user_finished' and value and (not value.isdigit() or int(value)>1000):
            note.set('次数填0—1000的整数；记不清就留空，再点结束。');return
        actual=int(value) if value.isdigit() and int(value)<=1000 else None
        block=protocol.finish(time.monotonic(),actual,reason)
        if block:record('capture_end',block=block);save_blocks()
        begin_button.configure(state='normal' if not fault and not closing else 'disabled');end_button.configure(state='disabled')
        for b in radios:b.configure(state='normal' if not closing else 'disabled')
        note.set('本段已保存，可换一个动作。全部完成后点上方“退出并保存”。')
    begin_button=tk.Button(controls,text='开始这一段',command=begin,state='disabled',font=('Microsoft YaHei',12));begin_button.pack(side='left',padx=5)
    end_button=tk.Button(controls,text='结束这一段',command=finish,state='disabled',font=('Microsoft YaHei',12));end_button.pack(side='left',padx=5)
    tk.Label(controls,text='实际次数（可留空）：',font=('Microsoft YaHei',11)).pack(side='left')
    tk.Entry(controls,textvariable=count,width=5,font=('Microsoft YaHei',12)).pack(side='left')
    exit_button=tk.Button(controls,text='退出并保存',command=lambda:close(),font=('Microsoft YaHei',12))
    exit_button.pack(side='left',padx=12)
    tk.Label(ui,textvariable=note,font=('Microsoft YaHei',12),fg='#185980',wraplength=950).pack(pady=6)
    label=tk.Label(ui,bg='#eef3f8');label.pack(fill='both',expand=True)
    status=tk.StringVar(value='正在准备摄像头；尚未开始录制。')
    tk.Label(ui,textvariable=status,font=('Microsoft YaHei',11),wraplength=950).pack(pady=5)
    def close():
        nonlocal closing
        if closing:return
        closing=True;finish('window_closed');stop.set();note.set('正在关闭摄像头、保存记录，请稍等……')
        ui.after(30,finish_close)
    def finish_close():
        if thread is not None and thread.is_alive():ui.after(50,finish_close);return
        if evidence:
            es=evidence.close();record('evidence_summary',**es);record('close');summary=recorder.close()
            print('素材目录：'+str(folder),flush=True)
            print(json.dumps(dict(numeric=summary,evidence=es),ensure_ascii=False),flush=True)
        ui.destroy()
    def worker():
        cap=None
        try:
            import cv2
            spec=importlib.util.spec_from_file_location('_extra_hand_detector',source)
            api=importlib.util.module_from_spec(spec);spec.loader.exec_module(api)
            with api.create_detector() as detector:
                cap=cv2.VideoCapture(camera,cv2.CAP_DSHOW)
                if not cap.isOpened():raise RuntimeError('摄像头打不开，请关闭其他手势窗口后重开。')
                cap.set(cv2.CAP_PROP_FRAME_WIDTH,640);cap.set(cv2.CAP_PROP_FRAME_HEIGHT,480);cap.set(cv2.CAP_PROP_FPS,30)
                previous=-1;sequence=0
                while not stop.is_set():
                    ok,frame=cap.read();at=time.monotonic()
                    if not ok:raise RuntimeError('摄像头已断开。当前段请停止；已保存部分会保留。')
                    if stop.is_set():break
                    cue=protocol.snapshot(at);stamp=max(previous+1,int(at*1000));previous=stamp
                    result=api.detect(detector,frame,stamp);hands=pack_hands(result)
                    rgb=cv2.cvtColor(cv2.flip(frame,1),cv2.COLOR_BGR2RGB);h,w=frame.shape[:2];sequence+=1
                    if cue['phase']=='perform':
                        ref=evidence.submit(rgb,at,cue)
                        record('frame',captured_at=at,sequence=sequence,width=w,height=h,hands=hands,
                               hand_count=len(hands),cue_at_capture=cue,evidence_ref=ref,detector_ms=(time.monotonic()-at)*1000)
                    publish_result(inbox,dict(at=at,rgb=rgb,hands=hands,sequence=sequence))
        except Exception as exc:
            record('error',message=str(exc));publish_result(inbox,dict(error=str(exc)))
        finally:
            if cap is not None:cap.release()
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',18)
    def draw():
        nonlocal current,fault
        if closing:return
        items=take_results(inbox)
        if items:
            item=items[0]
            if 'error' in item:fault=item['error'];finish('camera_error')
            else:current=item
        now=time.monotonic();cue=protocol.snapshot(now)
        if cue['phase']=='idle':begin_button.configure(state='normal' if current is not None and now-current['at']<=.5 and not fault else 'disabled')
        if cue['phase']=='prepare':note.set(f'准备：{cue["name"]}，还有 {max(1,int(cue["ready_at"]-now)+1)} 秒。')
        elif cue['phase']=='perform':note.set('正在录：'+cue['name']+'。按自己的速度做5次，做完填次数并点结束。')
        canvas=Image.new('RGB',(800,560),'#eef3f8');d=ImageDraw.Draw(canvas)
        if current:
            photo=Image.fromarray(current['rgb']).resize((640,480));canvas.paste(photo,(80,15))
            for i,hand in enumerate(current['hands']):
                if not hand['numeric_valid']:continue
                points=[(80+(1-p[0])*640,15+p[1]*480) for p in hand['image_xyz']]
                color=('#41db82','#ffa742')[i%2]
                for chain in ((0,1,2,3,4),(0,5,6,7,8),(0,9,10,11,12),(0,13,14,15,16),(0,17,18,19,20)):
                    d.line([points[n] for n in chain],fill=color,width=3)
                for x,y in points:d.ellipse((x-3,y-3,x+3,y+3),fill=color)
            n=len(current['hands']);message=f'当前检测到 {n} 只手；这里只采集，不预测动作。'
            if now-current['at']>.5:message='画面暂时没有更新，请检查摄像头。'
            elif 'zoom' in chosen.get() and n<2:message='缩放需要两只手都完整入镜；没检测到的画面也会保留供检查。'
        else:message='正在启动摄像头；开始录制前先把手放入画面。'
        d.text((25,505),message,font=font,fill='#244c73')
        d.text((25,535),'绿色／橙色仅区分当前帧两只手，不表示固定身份。',font=font,fill='#244c73')
        if evidence:
            issue=evidence.error or recorder.error
            status.set(f'已保存 {evidence.saved} 张；丢图 {evidence.dropped}，数值丢帧 {recorder.dropped}。'+
                (('保存异常：'+issue) if issue else ('已达6000帧上限，请退出再开新一轮。' if evidence.capped else '未开始／准备阶段不存画面和骨架。')))
        if fault:status.set(fault)
        if render_check:
            path=ROOT/'validation'/('v-zoom-capture-preview.png' if profile=='v_zoom_test' else 'extra-capture-preview.png');path.parent.mkdir(exist_ok=True);canvas.save(path)
            ui.update_idletasks()
            assert [r.cget('text') for r in radios]==list(tasks.values())
            assert exit_button.winfo_y()<250
            print(f'{len(tasks)}个中文动作按钮与顶部保存按钮检查通过；未打开摄像头、未创建素材目录。',flush=True)
            ui.destroy();return
        scale=min(max(1,label.winfo_width())/800,max(1,label.winfo_height())/560)
        display=ImageTk.PhotoImage(canvas.resize((max(1,int(800*scale)),max(1,int(560*scale)))))
        label.configure(image=display);label.image=display
        ui.after(40,draw)
    ui.protocol('WM_DELETE_WINDOW',close)
    if not render_check:
        thread=threading.Thread(target=worker,daemon=True);thread.start()
        print('仅本地手动采集；包含画面，不控制鼠标。目录：'+str(folder),flush=True)
    ui.after(30,draw);ui.mainloop()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--camera',type=int,default=0);p.add_argument('--render-check',action='store_true')
    p.add_argument('--profile',choices=('original','v_zoom_test'),default='original')
    args=p.parse_args();run(args.camera,args.render_check,args.profile)
