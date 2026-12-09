"""Chinese CPU preview; native output is opt-in and starts paused."""
import argparse
from collections import deque
import hashlib
import importlib.util
import json
import queue
from pathlib import Path
import threading
import time

ROOT=Path(__file__).resolve().parent
from core import Engine
from input_session import InputSession
from geometry import observe
from surface import Surface
from scroll_feedback import scroll_feedback
from double_diagnostics import explain as explain_double
from recording import Recorder
from capture_protocol import CaptureProtocol,TASKS
from single_diagnostics import geometry_diagnostics,engine_snapshot,decision_diagnostics
from evidence_capture import EvidenceWriter
from frame_delivery import publish_result,take_results

POSES=dict(FIST='握拳',OPEN='两指分开／待命',PINCH='捏合',HOLD='捏合过渡区',UP='大拇指向上',DOWN='大拇指向下',UNKNOWN='暂不确定',TWO='双手模式',V='V手形')

def run(camera,render_check=False,capture_mode=False,pinch_network=False,network_weights=None,save_evidence=False,disable_short_pinch=False,learned_contact=False,final_check=False,natural_move=False,thumb_scroll=False,double_preview=False,double_check=False,reliable_clicks=False,full_gestures=False,v_zoom=False,real_mouse=False,auto_enable=False):
    if auto_enable and not real_mouse:raise ValueError('自动启用需要真实鼠标模式')
    if real_mouse and (not v_zoom or render_check or capture_mode):
        raise ValueError('真实控制只允许V2.9普通入口，不能用于渲染检查或采集')
    if thumb_scroll and not (natural_move and learned_contact):
        raise ValueError('--thumb-scroll 需要 --natural-move 和 --learned-contact')
    if natural_move and not learned_contact:
        raise ValueError('--natural-move 需要 --learned-contact')
    import core
    core.CFG['natural_move']=bool(natural_move)
    detector_observe=observe
    if learned_contact:
        import core
        from learned_contact import load,configure,observe as learned_observe
        load()  # Fail before opening the camera if our frozen weights mismatch.
        configure(core.CFG)
        if natural_move:core.CFG['version']='pinch-click-v2.4-natural-move'
        detector_observe=learned_observe
    if thumb_scroll:
        from thumb_scroll.detector import load as load_thumb,observe as thumb_observe
        load_thumb()
        detector_observe=thumb_observe
        core.CFG['version']='pinch-click-v2.5-learned-thumb-scroll'
    if double_preview:core.CFG['version']='pinch-click-v2.6-double-check'
    core.CFG['rapid_contact']=False
    if reliable_clicks:
        from contact_candidate import load as load_candidate,configure as configure_candidate,observe as candidate_observe
        load_candidate();core.CFG.update(configure_candidate(core.CFG))
        detector_observe=candidate_observe
    if disable_short_pinch:
        import core
        core.CFG['short_pinch_enabled']=False
    if pinch_network:
        import core
        core.CFG['pinch_detector']='network'
        if network_weights:
            core.CFG['network_weights']=network_weights
            core.CFG['network_use_model_threshold']=True
    import tkinter as tk
    import cv2
    import numpy as np
    from PIL import Image,ImageDraw,ImageFont,ImageTk
    version='V2.4 自然未捏合移动' if natural_move else ('V2.3 独立训练捏合模块' if learned_contact else 'V2.2 状态保护')
    if thumb_scroll:version='V2.5 拇指滚动模型'
    if double_preview:version='V2.6 双击检查'
    if reliable_clicks:version='V2.7 短捏合与双击'
    if full_gestures:version='V2.8 全手势候选'
    if v_zoom:version='V2.9 V右键与学习缩放'
    ui=tk.Tk();ui.title('捏合鼠标 '+version+('｜真实鼠标（启动后自动启用）' if auto_enable else '｜真实鼠标（默认暂停）' if real_mouse else '｜虚拟预览'))
    if real_mouse:
        ui.title('手势鼠标');ui.geometry('400x290');ui.minsize(340,260)
        ui.attributes('-topmost',True)  # Stay visible without taking keyboard focus.
    else:
        ui.geometry('1120x1045' if capture_mode else '1120x885');ui.minsize(850,760 if capture_mode else 650)
    if render_check:ui.withdraw()
    engine_factory=Engine;surface_factory=Surface
    if full_gestures:
        from full_gestures import FullEngine,observation as full_observation
        from full_surface import FullSurface
        from extra_capture import pack_hands
        engine_factory=lambda:FullEngine(enable_experimental_zoom=True)
        surface_factory=FullSurface
        if v_zoom:
            from v29_engine import VZoomEngine,observation as full_observation
            engine_factory=VZoomEngine
    native=None
    if real_mouse:
        from native_control import NativeControl,windows_backend,configure_pointer
        native=NativeControl(windows_backend())
        preview_engine_factory=engine_factory
        engine_factory=lambda:configure_pointer(preview_engine_factory())
        base_surface=surface_factory
        class ControlSurface(base_surface):
            def consume(self,events):
                # Illustration stays inside its canvas; native events don't.
                display=[dict(e,cursor=tuple(max(0.,min(1.,v)) for v in e['cursor']))
                         if 'cursor' in e else e for e in events]
                super().consume(display)
                native.consume(events)
        surface_factory=ControlSurface
    engine=engine_factory();surface=surface_factory();stop=threading.Event();updates=queue.Queue(maxsize=8 if reliable_clicks else 1)
    input_session=InputSession(engine)
    current=None;last_seen=time.monotonic();fault='';closing=False;input_paused=bool(real_mouse)
    input_session.paused=input_paused
    enable_pending=False
    auto_enable_waiting=bool(auto_enable)
    previous_diag_image=None;last_double=None
    protocol=CaptureProtocol()
    fonts={s:ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',s) for s in (14,16,19,24)}
    source=ROOT/'runtime_support/preview.py'
    source_sha=hashlib.sha256(source.read_bytes()).hexdigest()
    logdir=ROOT/'diagnostics'/('run-'+time.strftime('%Y%m%d-%H%M%S')+'-'+str(time.time_ns()))
    recorder=Recorder(logdir,no_images=not save_evidence,no_native_mouse=not real_mouse)
    image_cap=3000 if final_check or double_check else 600
    evidence=EvidenceWriter(logdir/'evidence',enabled=save_evidence,max_frames=image_cap,allow_double=double_check)
    if save_evidence:print(f'已启用本地画面保存：仅手动采集动作段，可能包含脸和背景，最多{image_cap}帧，不上传。',flush=True)
    def record(kind,**values):
        recorder.put(dict(kind=kind,at=time.monotonic(),**values))
    record('metadata',config=engine.cfg,version=engine.cfg.get('version','initial'),
        source_sha256={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
                       for name in ('core.py','geometry.py','config.json','app.py','capture_protocol.py','recording.py','pinch_network.py','single_diagnostics.py','evidence_capture.py','input_session.py','surface.py','short_pinch.py','double_diagnostics.py')},source_preview_sha256=source_sha,
        model_sha256='fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1',
        no_native_mouse=not real_mouse,no_images_saved=not save_evidence,capture_mode=capture_mode,double_preview=double_preview,double_check=double_check,
        image_policy=f'Opt-in mirrored original frames in manual perform blocks; {image_cap}-frame cap; async bounded queue; no upload',
        capture_policy='Manual blocks; countdown prepare excluded; no per-event labels')
    if learned_contact:
        from learned_contact import MODEL_SHA256
        record('learned_contact_metadata',weights_sha256=MODEL_SHA256,source_sha256={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in ('learned_contact.py','learned_click/features.py')},final_check=final_check)
    if thumb_scroll:
        from thumb_scroll.detector import MODEL_SHA256 as THUMB_SHA,THRESHOLD,VERTICAL
        record('thumb_scroll_metadata',weights_sha256=THUMB_SHA,threshold=THRESHOLD,vertical=VERTICAL,
               source_sha256={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in ('thumb_scroll/features.py','thumb_scroll/detector.py')})
    if reliable_clicks:
        from contact_candidate import MODELS
        record('contact_correction_metadata',models=MODELS,
               source_sha256=hashlib.sha256((ROOT/'contact_candidate.py').read_bytes()).hexdigest(),
               policy='Original detector retained; reviewed shape corrections plus completed short cycles; development replay only')
    if full_gestures and not v_zoom:
        record('full_gestures_metadata',version='V2.8-preview',new_zoom_live_verified=False,
               source_sha256={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in ('full_gestures.py','pinch_zoom.py','full_surface.py')},
               fist_weights_sha256=hashlib.sha256((ROOT/'extra_validation/fist-02/model.npz').read_bytes()).hexdigest())
    if v_zoom:
        from v29_engine import MODELS
        record('v29_metadata',version='V2.9',replaces_fist=True,live_verified=False,
               source_sha256=hashlib.sha256((ROOT/'v29_engine.py').read_bytes()).hexdigest(),
               models={n:hashlib.sha256((MODELS/(n+'.npz')).read_bytes()).hexdigest() for n in ('v','zoom')})
    if native:
        record('native_output_metadata',default_paused=True,auto_enable_once=bool(auto_enable),click_source='down/up only; Windows owns double clicks',
               source_sha256=hashlib.sha256((ROOT/'native_control.py').read_bytes()).hexdigest(),
               zoom_mapping='Ctrl+wheel, app-dependent',watchdog_seconds=.5,
               pointer_mapping='unbounded relative, captured-time acceleration; precise/click gain1; primary screen only',
               gain_source_sha256=hashlib.sha256((ROOT/'pointer_gain.py').read_bytes()).hexdigest(),
               sensitivity=native.sensitivity,corner_or_keyboard_auto_pause=False,stall_release_auto_continue=True)
    def publish(item):
        publish_result(updates,item,preserve=reliable_clicks)
    def worker():
        cap=None
        try:
            spec=importlib.util.spec_from_file_location('_pinch_landmark_source',source)
            detector_api=importlib.util.module_from_spec(spec);spec.loader.exec_module(detector_api)
            with detector_api.create_detector() as detector:
                cap=cv2.VideoCapture(camera,cv2.CAP_DSHOW)
                if not cap.isOpened():raise RuntimeError('摄像头不可用，请先关闭其他手势预览')
                cap.set(cv2.CAP_PROP_FRAME_WIDTH,640);cap.set(cv2.CAP_PROP_FRAME_HEIGHT,480)
                if reliable_clicks:cap.set(cv2.CAP_PROP_FPS,30)  # Request, not a promise of delivered FPS.
                previous=-1;sequence=0
                while not stop.is_set():
                    ok,frame=cap.read();at=time.monotonic()
                    if not ok:raise RuntimeError('摄像头断开')
                    cue=protocol.snapshot(at)
                    stamp=max(previous+1,int(at*1000));previous=stamp
                    result=detector_api.detect(detector,frame,stamp)
                    landmark_done=time.monotonic()
                    world=image=None
                    if len(result.hand_landmarks)==1:
                        image=[[p.x,p.y,p.z] for p in result.hand_landmarks[0]]
                        world=[[p.x,p.y,p.z] for p in result.hand_world_landmarks[0]]
                    height,width=frame.shape[:2]
                    hands=pack_hands(result) if full_gestures else None
                    # Full observation already includes the contact/thumb chain.
                    # Do not compute and discard that chain a second time.
                    obs=(full_observation(hands,width,height) if full_gestures
                         else detector_observe(image,world,width,height))
                    observation_done=time.monotonic()
                    sequence+=1
                    publish(dict(at=at,sequence=sequence,rgb=cv2.cvtColor(cv2.flip(frame,1),cv2.COLOR_BGR2RGB),
                        image=image,world=world,hands=hands,width=width,height=height,cue_at_capture=cue,
                        observation=obs,ms=(time.monotonic()-at)*1000,
                        landmark_ms=(landmark_done-at)*1000,
                        observation_ms=(observation_done-landmark_done)*1000))
        except Exception as exc:publish(dict(error=str(exc)))
        finally:
            if cap is not None:cap.release()
    def close():
        nonlocal closing
        if closing:return
        closing=True;stop.set();surface.consume(engine.cancel('预览已关闭'))
        if native:native.close()
        block=protocol.finish(time.monotonic(),reason='window_closed')
        if block:record('capture_end',block=block)
        if capture_mode:
            (logdir/'capture_blocks.json').write_text(json.dumps(protocol.blocks,ensure_ascii=False,indent=2),encoding='utf-8')
        record('evidence_summary',**evidence.close())
        record('close',click_releases=engine.releases,doubles=engine.doubles,drags=engine.drags)
        try:
            summary=recorder.close()
            if not summary['complete']:print('数值记录不完整：'+str(summary),flush=True)
            print('数值记录：'+str(logdir),flush=True)
        except Exception as exc:print('记录保存失败：'+str(exc),flush=True)
        for job in ui.tk.call('after','info'):
            ui.after_cancel(job)
        ui.destroy()
    def reset():
        nonlocal engine,surface,last_double,input_paused,enable_pending,auto_enable_waiting
        auto_enable_waiting=False
        if native:
            native.pause('重置后已暂停');input_paused=True;enable_pending=False
            input_session.paused=True;input_session.cutoff=time.monotonic()
        last_double=None
        surface.consume(engine.cancel('手动重置'));record('reset');engine=engine_factory();surface=surface_factory();surface.page=600.
        input_session.engine=engine
    toolbar=tk.Frame(ui);toolbar.pack(fill='x')
    if not native:tk.Button(toolbar,text='重置虚拟示例',command=reset).pack(side='left')
    def toggle_input(automatic=False):
        nonlocal input_paused,enable_pending,auto_enable_waiting
        if native:
            cancel_auto=auto_enable_waiting and not automatic
            auto_enable_waiting=False
            if native.enabled or enable_pending or cancel_auto:
                enable_pending=False;native.pause('手动暂停');input_paused=True
                input_session.paused=True;input_session.cutoff=time.monotonic()
                surface.consume(engine.cancel('真实控制已暂停'))
                record('native_pause',reason=native.reason)
            else:
                enable_pending=True
                pause_button.configure(text='取消启用')
                def activate():
                    nonlocal enable_pending,input_paused
                    if closing or not enable_pending:return
                    enable_pending=False
                    if current is None or time.monotonic()-current['at']>.25 or fault:
                        native.reason='相机画面未就绪，请稍后启用';return
                    engine.cancel('重新准备：先分开两指')
                    engine.left.cursor=(.5,.5);engine.right.cursor=(.5,.5)
                    if native.enable(engine.cursor):
                        input_paused=False;input_session.paused=False
                        input_session.cutoff=time.monotonic();input_session.last_delivery=None
                    record('native_enable',enabled=native.enabled,reason=native.reason)
                ui.after(2000,activate)
            return
        input_paused=not input_paused
        events=input_session.toggle(time.monotonic())
        surface.consume(events);record('input_pause',paused=input_paused,events=events)
        pause_button.configure(text='恢复手势输入' if input_paused else '暂停／模拟追踪中断')
    pause_button=tk.Button(toolbar,text='取消自动启用' if auto_enable else '启用' if native else '暂停／模拟追踪中断',command=toggle_input)
    pause_button.pack(side='left')
    if native:
        def set_speed(value):
            native.set_sensitivity(value)
            record('pointer_sensitivity',value=native.sensitivity)
    tk.Button(toolbar,text='退出并保存记录',command=close).pack(side='right')
    if capture_mode:
        panel=tk.Frame(ui,bg='#e5edf7');panel.pack(fill='x')
        chosen=tk.StringVar(value='single');actual=tk.StringVar();capture_note=tk.StringVar(value='先选动作，再点“开始这一段”。一次可以做多次，按自己的节奏。')
        choices=tk.Frame(panel,bg='#e5edf7');choices.pack(fill='x')
        panel_note=('双击素材：本地保存画面和骨架，可能含脸和背景，不上传；自行选择按钮和开始/结束。' if double_check else ('本轮只查自然单击；可保存脸和背景画面，仅本地、不上传。先按自然节奏，不刻意慢做。' if save_evidence else '每段按自己的节奏，可手动选择动作；默认只保存骨架数值。'))
        tk.Label(panel,text=panel_note,bg='#e5edf7',fg='#184d79',anchor='w',font=('Microsoft YaHei',11)).pack(fill='x',padx=5)
        pose_choices=tk.Frame(panel,bg='#e5edf7');pose_choices.pack(fill='x')
        radios=[]
        task_keys=('single','fist','near_no_contact','hold_pinch','drag','loss_pinch') if final_check else ('single','fist','drag','no_click')
        if double_check:task_keys=('single','double','hold_pinch','drag')
        tasks={k:TASKS[k] for k in task_keys} if save_evidence else TASKS
        for key,name in tasks.items():
            parent=pose_choices if key.startswith('pose_') or (final_check and key in ('hold_pinch','drag','loss_pinch')) else choices
            button=tk.Radiobutton(parent,text=name,variable=chosen,value=key,indicatoron=False,padx=12,pady=5)
            button.pack(side='left',padx=3,pady=4);radios.append(button)
        controls=tk.Frame(panel,bg='#e5edf7');controls.pack(fill='x')
        def begin_block():
            try:
                block=protocol.start(chosen.get(),time.monotonic());record('capture_start',block=block)
                actual.set('');begin_button.configure(state='disabled');end_button.configure(state='normal')
                for button in radios:button.configure(state='disabled')
            except ValueError as exc:capture_note.set(str(exc))
        def end_block():
            value=actual.get().strip()
            if value and (not value.isdigit() or int(value)>1000):
                capture_note.set('实际次数填写整数；记不清可以留空，再点结束。');return
            block=protocol.finish(time.monotonic(),int(value) if value else None)
            if block:
                record('capture_end',block=block)
                (logdir/'capture_blocks.json').write_text(json.dumps(protocol.blocks,ensure_ascii=False,indent=2),encoding='utf-8')
            begin_button.configure(state='normal');end_button.configure(state='disabled')
            for button in radios:button.configure(state='normal')
            capture_note.set('这段已结束。可重复同一动作，也可换动作。')
        begin_button=tk.Button(controls,text='开始这一段',command=begin_block);begin_button.pack(side='left',padx=4)
        end_button=tk.Button(controls,text='结束这一段',command=end_block,state='disabled');end_button.pack(side='left',padx=4)
        tk.Label(controls,text='本段实际做了几次（可留空）：',bg='#e5edf7').pack(side='left')
        tk.Entry(controls,textvariable=actual,width=7).pack(side='left')
        tk.Label(panel,textvariable=capture_note,bg='#e5edf7',fg='#184d79',anchor='w',font=('Microsoft YaHei',12)).pack(fill='x',padx=5,pady=4)
    compact=None
    if native:
        from compact_ui import CompactView
        compact=CompactView(ui,set_speed);compact.pack(fill='both',expand=True)
    else:
        label=tk.Label(ui,bg='#f4f7fb');label.pack(fill='both',expand=True)
    def draw():
        nonlocal current,last_seen,fault,previous_diag_image,last_double,input_paused
        if closing:return
        if native:
            if native.heartbeat():
                released=engine.cancel('处理间断后重置：自然分开两指即可继续')
                native.rearm(engine.cursor)
                surface.consume(released)
                input_session.cutoff=time.monotonic();input_session.last_delivery=None
                record('native_stall_release',events=released,automatic_continue=True)
            if not native.enabled and not input_paused:
                input_paused=True;input_session.paused=True;input_session.cutoff=time.monotonic()
                surface.consume(engine.cancel(native.reason));record('native_safety_pause',reason=native.reason)
            if not enable_pending and not auto_enable_waiting:
                pause_button.configure(text='暂停' if native.enabled else '启用')
        batch=take_results(updates,preserve=reliable_clicks)
        now=time.monotonic()
        if capture_mode:
            cue_now=protocol.snapshot(now)
            if cue_now['phase']=='prepare':capture_note.set(f'准备：{cue_now["name"]}，还有 {max(1,int(cue_now["ready_at"]-now)+1)} 秒；先把手摆好。')
            elif cue_now['phase']=='perform':capture_note.set(f'正在录：{cue_now["name"]}。做几次都可以；做完填写次数，再点“结束这一段”。')
        for item in batch:
            last_seen=now
            if 'error' in item:
                fault=item['error'];surface.consume(engine.cancel('相机错误：已释放'));record('error',message=fault)
            else:
                current=item
                if item.get('queue_gap'):
                    cancelled=engine.cancel('处理积压：已释放，分开两指后恢复')
                    surface.consume(cancelled);record('processing_gap',skipped=item['queue_gap'],events=cancelled)
                observation=item['observation'] if now-item['at']<=.25 else None
                before_state=engine_snapshot(engine,item['at'])
                before_double=engine.last_click
                delivery_before=input_session.last_sample
                events=input_session.update(item['at'],observation,now)
                double_diag=explain_double(engine,before_double,[e for e in events if e.get('button')!='right'],item['at'])
                if double_diag['reason']!='no_completed_click':last_double=double_diag
                surface.consume(events)
                geo=geometry_diagnostics(item['image'],item['world'],item['width'],item['height'],observation,previous_diag_image)
                previous_diag_image=item['image']
                if full_gestures:
                    event_diag=dict(before=before_state,after=engine_snapshot(engine,item['at']),
                        event_first_blocker='see_active_route',route='two_hand_zoom' if engine.two else 'right' if engine.right_active else 'left',
                        right_pressed=engine.right.pressed,zoom_state=engine.zoom.state,
                        route_diagnostics=getattr(engine,'diagnostics',{}),
                        event_kinds=[e['kind'] for e in events])
                else:
                    event_diag=decision_diagnostics(before_state,engine,item['at'],observation,events,geo)
                accepted=input_session.last_sample==item['at'] and item['at']>delivery_before
                event_diag.update(input_accepted=accepted,input_paused=input_paused,frame_age_seconds=now-item['at'])
                if not accepted:event_diag['event_first_blocker']='input_delivery_ignored_or_rejected'
                image_ref=evidence.submit(item['rgb'],item['at'],item['cue_at_capture'])
                item['gate_diagnostics']=geo
                record('frame',captured_at=item['at'],sequence=item.get('sequence'),queue_gap=item.get('queue_gap',0),image_xyz=item['image'],world_xyz=item['world'],
                    width=item['width'],height=item['height'],hands=item.get('hands'),observation=observation,events=events,
                    cue_at_capture=item['cue_at_capture'],
                    cursor=engine.cursor,pressed=engine.pressed,status=engine.status,engine_pose=getattr(engine,'effective_pose',None),detector_ms=item['ms'],input_paused=input_paused,
                    landmark_ms=item.get('landmark_ms'),observation_ms=item.get('observation_ms'),
                    geometry_diagnostics=geo,event_diagnostics=event_diag,double_diagnostics=double_diag,evidence_ref=image_ref)
        if auto_enable_waiting and current is not None and now-current['at']<=.25 and not fault:
            toggle_input(automatic=True)  # Once per launch, never after a safety/manual pause.
        timeout_events=input_session.tick(now)
        if timeout_events:
            surface.consume(timeout_events);record('timeout',events=timeout_events)
        if compact:
            if fault:message=fault
            elif recorder.error:message='记录异常：'+recorder.error
            elif enable_pending:message='2秒后自动启用；可点上方取消'
            elif auto_enable_waiting:message='等待相机就绪，随后自动启用'
            else:
                obs=current.get('observation') if current else None
                pose=POSES.get(obs.get('display_pose',obs['pose']),'未知') if obs else '未见手部'
                message=('已启用' if native.enabled else '已暂停')+' · '+pose
                if native.owned:message+=' · '+('右键按住' if 'right' in native.owned else '左键按住')
                if not native.enabled:message+=' · '+native.reason
            compact.update_frame(current,message,native.enabled)
            ui.after(10,draw);return  # Poll promptly; CompactView redraws only new frames.
        im=Image.new('RGB',(1120,860),'#f4f7fb');d=ImageDraw.Draw(im)
        def text(x,y,s,size=19,color='#243046'):d.text((x,y),s,font=fonts[size],fill=color)
        text(18,8,'V2.7 · 短捏合与双击' if reliable_clicks else ('V2.6 · 双击检查' if double_preview else ('V2.5 · 拇指滚动' if thumb_scroll else ('V2.4 · 自然移动' if natural_move else ('V2.3 · 学习捏合' if learned_contact else 'V2.2 · 自然单击')))),24)
        text(420,12,('真实鼠标：'+('已启用' if native.enabled else '已暂停')) if native else '仅虚拟预览｜不控制真实鼠标',24,'#ac4e26')
        if full_gestures:
            d.rectangle((0,0,410,40),fill='#f4f7fb');text(18,8,'V2.9 · V右键与学习缩放' if v_zoom else 'V2.8 · 全手势候选',24)
        if current:
            camera_image=Image.fromarray(current['rgb']).resize((360,270));im.paste(camera_image,(20,45))
            if current['image']:
                points=[(20+(1-p[0])*360,45+p[1]*270) for p in current['image']]
                for chain in ((0,1,2,3,4),(0,5,6,7,8),(0,9,10,11,12),(0,13,14,15,16),(0,17,18,19,20)):
                    d.line([points[i] for i in chain],fill='#60f292',width=2)
            if full_gestures and current.get('hands'):
                for hand in current['hands']:
                    if not hand.get('numeric_valid'):continue
                    points=[(20+(1-p[0])*360,45+p[1]*270) for p in hand['image_xyz']]
                    for chain in ((0,1,2,3,4),(0,5,6,7,8),(0,9,10,11,12),(0,13,14,15,16),(0,17,18,19,20)):
                        d.line([points[i] for i in chain],fill='#60f292',width=2)
        else:text(50,150,'正在启动骨架模型／摄像头',19)
        obs=current['observation'] if current else None
        text(420,55,'识别手形：'+(POSES.get(obs.get('display_pose',obs['pose']),'未知') if obs else '没有一只完整手'))
        text(420,90,'当前：'+engine.status,16)
        text(420,122,'左键：'+('按住' if engine.pressed else '松开'),19,'#bd433c' if engine.pressed else '#287f54')
        text(420,156,(f'点击周期 {engine.releases} 次　双击组合 {engine.doubles} 次　拖动 {engine.drags} 次' if double_preview else f'单击释放 {engine.releases} 次　拖动 {engine.drags} 次（本轮不评估双击）'),16)
        if obs and obs.get('pose')!='TWO':
            if reliable_clicks and obs.get('contact_correction_score') is not None:
                text(420,188,f'捏合分数：基础 {obs["network_pinch_score"]:.2f}／修正 {obs["contact_correction_score"]:.2f}（辅助短动作）',16)
            elif obs.get('network_pinch_score') is not None:
                text(420,188,f'网络捏合分数：{obs["network_pinch_score"]:.2f}　捏合≥{engine.cfg["network_close"]:.2f}，松开≤{engine.cfg["network_open"]:.2f}',16)
            else:
                text(420,188,f'画面两指距离／掌宽：{obs["image_pinch_ratio"]:.2f}　捏合≤0.28，松开≥0.48',16)
            text(420,216,'四指弯曲：'+' / '.join(f'{v:.0f}°' for v in obs['curls']),16)
        text(420,250,'移动：自然未捏合时移动；捏合点击，握拳不移动。' if natural_move else '单击：先分开两指，再捏合、松开；自然移动入口暂未修改。',16)
        text(420,277,'拖动：保持捏合移动；滚动：大拇指朝上／朝下。',16)
        if thumb_scroll:
            score=obs.get('thumb_score') if obs else None
            text(420,302,'拇指模型分数：'+(f'{score:.3f}（≥0.95确认手形）' if score is not None else '等待手部结果'),16)
        elif learned_contact:
            text(420,302,'独立训练的局部骨架分类头；按自然手势，不必模仿 grip。',16)
        elif engine.cfg.get('pinch_detector')=='network':
            text(420,302,'网络模式：捏合请做成公开数据集 grip 的手形（拇指食指成环，其余三指自然半屈）。',16)
        elif current and current.get('gate_diagnostics'):
            gd=current['gate_diagnostics'];ratio=gd.get('ratio_width')
            if ratio is not None:text(420,302,f'距离比 {ratio:.4f}；首个条件：'+str(gd['first_blocker'] or '几何通过'),16)
        text(20,326,'左边：虚拟文件（单击、拖动、空白处框选）',16)
        text(660,326,'右边：滚动示例（初始在页面中间）',16)
        d.rectangle((20,360,620,760),fill='white',outline='#adbccc')
        for i,o in enumerate(surface.items):
            x,y=20+o['x'],360+o['y']
            d.rounded_rectangle((x-35,y-30,x+35,y+24),radius=5,fill='#d8ebff' if i in surface.selected else '#fce4a4',outline='#2c79c7' if i in surface.selected else '#d5ac4e',width=2)
            text(x-32,y-18,'文件',16);text(x-43,y+25,o['name'],14)
        if surface.box:
            l,t,r,b=surface.box;d.rectangle((20+l,360+t,20+r,360+b),outline='#268bd9',width=2)
        display_cursor=tuple(max(0.,min(1.,v)) for v in engine.cursor) if native else engine.cursor
        x,y=20+display_cursor[0]*600,360+display_cursor[1]*400
        d.ellipse((x-7,y-7,x+7,y+7),fill='#d34248' if engine.pressed else '#2276ca',outline='white',width=2)
        page=Image.new('RGB',(420,400),'white');pd=ImageDraw.Draw(page)
        for i in range(35):
            yy=i*65-surface.page+200
            if -60<yy<400:pd.text((15,yy),f'示例内容第 {i+1} 行',font=fonts[19],fill='#37546c')
        im.paste(page,(660,360));d=ImageDraw.Draw(im);d.rectangle((660,360,1080,760),outline='#adbccc')
        if surface.opened:text(30,765,'双击已打开：'+surface.opened,16,'#247248')
        elif fault:text(20,765,fault,16,'#b74335')
        elif recorder.error or recorder.dropped:text(20,765,'记录异常：'+(recorder.error or f'丢失 {recorder.dropped} 条'),16,'#b74335')
        elif evidence.error or evidence.dropped or evidence.capped:
            text(20,765,f'画面保存：{evidence.saved} 帧；丢图 {evidence.dropped}，超上限 {evidence.capped}；{evidence.error}',16,'#b74335')
        else:text(20,765,'本地保存画面＋骨架数值，不上传；关闭窗口退出。' if save_evidence else '只保存骨架数值，不保存画面。关闭窗口退出。',16)
        text(20,797,scroll_feedback(engine,obs,paused=input_paused,
             stale=bool(fault) or current is None or now-current['at']>.3),16)
        text(20,827,'滚动：四指收拢、拇指朝上或朝下；保持约0.25秒后持续滚动，收回即停。',16)
        if double_preview:
            d.rectangle((0,822,1120,860),fill='#f4f7fb')
            reasons={'double_pair':'双击已组合','first_click_of_pair':'第一次点击已立即发出',
                'gap_too_long':'两次点击间隔超过0.5秒','pointer_too_far':'两次点击位置相差超过6个虚拟像素',
                'drag_not_click':'本次为拖动，不算点击','cancelled_not_click':'本次按压取消，不算点击','not_paired':'未组合'}
            message='双击：同一位置自然捏合两次；2个点击周期合为1次双击。'
            if last_double:
                message=reasons.get(last_double['reason'],message)
                if last_double['pair_gap_seconds'] is not None:
                    message+=f'　间隔 {last_double["pair_gap_seconds"]:.2f}s，位移 {last_double["pair_distance_pixels"]:.1f}px'
            text(20,827,message,16)
        text(810,797,f'页面位置 {surface.page:.0f} / 1800',16)
        if full_gestures:
            d.rectangle((410,118,1110,149),fill='#f4f7fb')
            text(420,122,'左键：'+('按住' if engine.left.pressed else '松开')+'　右键：'+('按住' if engine.right.pressed else '松开'),19)
            d.rectangle((410,150,1110,325),fill='#f4f7fb')
            text(420,155,f'左点击 {engine.releases}／双击 {engine.doubles}／左拖动 {engine.drags}',16)
            text(420,185,f'右点击 {engine.right_clicks}／右拖动 {engine.right_drags}',16)
            text(420,215,'右键：比V再恢复；右拖动：V稳定片刻再移动。' if v_zoom else '右键：握拳松开；右拖动：握拳保持移动。',16)
            text(420,245,'缩放：双手先分开两指，再同时捏住移动；松开结束。',16)
            detail=surface.right_message
            if v_zoom and obs and obs.get('new_scores'):
                ss=obs['new_scores']
                detail=('双手捏合分数：'+' / '.join(f'{s["zoom"]:.2f}' for s in ss)) if len(ss)==2 else f'V分数 {ss[0]["v"]:.2f} ｜ '+surface.right_message
            text(420,275,detail,16)
            limit=('（已达上限，可点重置示例）' if surface.zoom_scale>=4 else '（已达下限，可点重置示例）' if surface.zoom_scale<=.25 else '（松手后归位）') if v_zoom else '（新动作待现场验证）'
            text(420,303,f'双手缩放示例：{surface.zoom_scale*100:.0f}%'+limit,16)
            # Draw a visibly resizable sample, separate from the scroll text.
            size=max(10 if v_zoom else 20,min(160,int((40 if v_zoom else 70)*surface.zoom_scale)))
            d.rectangle((870-size,560-size,870+size,560+size),fill='#b8d9f8',outline='#2674ad',width=3)
            text(835,550,'缩放图形',16)
        if native:
            d.rectangle((0,765,1120,860),fill='#f4f7fb')
            text(20,768,native.reason,16,'#ac4e26')
            text(20,795,'持续启用，不因角落或实体按键暂停。要停用请点暂停按钮或关闭窗口。',16)
            text(20,824,'慢移精细／快移跨屏；上方可调速度。捏合刚按下不加速，进入拖动后加速。',16)
        if final_check:
            d.rectangle((0,790,1120,860),fill='#f4f7fb')
            d.rectangle((400,45,1100,325),fill='#f4f7fb')
            text(420,65,'独立检查：暂不显示模型判断',24)
            text(420,110,'按自己的自然动作完成，不根据识别结果补做。',16)
            text(420,145,'做完填实际次数，点结束；所有按钮由你手动选择。',16)
            text(420,180,f'已保存画面 {evidence.saved} / {image_cap}；丢图 {evidence.dropped}',16)
            text(420,220,'这次不操作真实鼠标。若有保存错误请停止录制。',16)
            d.rectangle((20,326,1100,760),fill='#e5edf7')
            text(35,355,'本轮动作：单击、自然移动、靠近不接触、保持、拖动、丢手。',19)
            text(35,400,'单击：慢／自然／稍快各5次，分别录成三段；不是双击。',19)
            text(35,445,'自然移动15秒；靠近但不接触15秒，换两三个手朝向。',19)
            text(35,490,'保持3次（每次约2秒）；拖动3次；捏住移出画面2次。',19)
            text(35,535,'先看好动作，再点开始；准备时间之后按自己节奏做。',19)
        if double_check:
            d.rectangle((400,45,1100,325),fill='#f4f7fb')
            text(420,65,'双击素材：暂不显示判断，按自然节奏做',24)
            text(420,110,'先选上方动作，再点开始；做完手动点结束。',19)
            text(420,155,'双击实际次数按“成对动作”填写，5组双击填5。',16)
            text(420,200,f'本地已存 {evidence.saved}/{image_cap} 帧；丢图 {evidence.dropped}',16)
            d.rectangle((0,326,1120,860),fill='#e5edf7')
            text(30,365,'单击：做5次，每次之间稍停，按自己平时的节奏。',19)
            text(30,415,'双击：做5组，每组自然捏合两次；组间停约2秒。',19)
            text(30,465,'捏住不动：做2次，每次保持约2秒后松开。',19)
            text(30,515,'拖动：做2次，捏住移动后松开。',19)
            text(30,575,'不必为了识别刻意张大手；没拍好不补做，实际次数可留空。',19)
            text(30,625,'仅保存本地画面和骨架，不操作真实鼠标，不上传。',19)
        if render_check:
            (ROOT/'validation').mkdir(exist_ok=True)
            im.save(ROOT/'validation/preview.png')
            print('无摄像头界面渲染通过',flush=True)
            close();return
        width,height=max(1,label.winfo_width()),max(1,label.winfo_height())
        scale=min(width/1120,height/860)
        if scale>0:im=im.resize((max(1,int(1120*scale)),max(1,int(860*scale))))
        photo=ImageTk.PhotoImage(im);label.configure(image=photo);label.image=photo
        ui.after(30,draw)
    # Start mid-page so both thumb directions can be seen immediately.
    surface.page=600.
    ui.protocol('WM_DELETE_WINDOW',close)
    if not render_check:threading.Thread(target=worker,daemon=True).start()
    ui.after(30,draw)
    try:ui.mainloop()
    finally:
        if native:native.close()


def main():
    parser=argparse.ArgumentParser(description='手势鼠标提交版；请使用 start_preview.cmd 或 start_control.cmd')
    parser.add_argument('--camera',type=int,default=0)
    parser.add_argument('--render-check',action='store_true',help='只渲染界面，不打开摄像头')
    parser.add_argument('--capture',action='store_true',help='中文按钮手动分段采集')
    parser.add_argument('--pinch-network',action='store_true',help='用训练好的神经网络判断捏合（未现场验收）')
    parser.add_argument('--network-weights',default=None,help='网络权重路径，相对 gesture-public-neural-v1')
    parser.add_argument('--save-evidence',action='store_true',help='明确同意本地保存采集段画面（可能含脸和背景）；需配合--capture，最多600帧')
    parser.add_argument('--disable-short-pinch',action='store_true',help='同一v2内关闭短周期补偿作对照，不改配置文件')
    parser.add_argument('--learned-contact',action='store_true',help='使用独立训练的局部捏合模型')
    parser.add_argument('--natural-move',action='store_true',help='自然未捏合移动，握拳不移动；需要--learned-contact')
    parser.add_argument('--thumb-scroll',action='store_true',help='独立训练拇指识别器；需要 learned-contact 和 natural-move')
    parser.add_argument('--double-preview',action='store_true',help='显示双击组合与原因；需要thumb-scroll')
    parser.add_argument('--reliable-clicks',action='store_true',help='V2.7 自有捏合修正模型与短周期保护；需要double-preview')
    parser.add_argument('--full-gestures',action='store_true',help='V2.8 握拳右键与双手捏合缩放候选；仅虚拟预览')
    parser.add_argument('--v-zoom',action='store_true',help='V2.9 学习V右键与双手捏合；需要full-gestures')
    parser.add_argument('--real-mouse',action='store_true',help='V2.9真实鼠标，默认暂停；用户点中文按钮启用')
    parser.add_argument('--auto-enable',action='store_true',help='相机就绪后倒计时2秒自动启用一次；安全暂停后不自动恢复')
    parser.add_argument('--double-check',action='store_true',help='手动双击对照采集，明确保存本地画面；需要double-preview/capture/save-evidence')
    parser.add_argument('--final-check',action='store_true',help='冻结模型后的手动独立检查；配合capture/save-evidence，最多3000帧')
    args=parser.parse_args()
    if args.pinch_network or (args.full_gestures and not args.v_zoom):
        parser.error('提交版不包含历史分类器和握拳右键候选，请使用V2.9入口')
    if args.save_evidence and not args.capture:parser.error('--save-evidence 需要 --capture；普通预览默认不存图')
    if args.learned_contact and args.pinch_network:parser.error('两种模型入口不能混用')
    if args.natural_move and not args.learned_contact:parser.error('--natural-move 需要 --learned-contact')
    if args.thumb_scroll and not (args.natural_move and args.learned_contact):parser.error('--thumb-scroll 需要 --natural-move 和 --learned-contact')
    if args.thumb_scroll and args.final_check:parser.error('拇指模型未纳入旧版冻结清单；本轮请普通预览，不复用旧独立录制入口')
    if args.double_preview and not args.thumb_scroll:parser.error('--double-preview 需要 --thumb-scroll')
    if args.reliable_clicks and not args.double_preview:parser.error('--reliable-clicks 需要 --double-preview')
    if args.full_gestures and (not args.reliable_clicks or args.capture):parser.error('--full-gestures 需要 --reliable-clicks，暂不与旧采集入口混用')
    if args.v_zoom and not args.full_gestures:parser.error('--v-zoom 需要 --full-gestures')
    if args.real_mouse and (not args.v_zoom or args.render_check or args.capture):parser.error('--real-mouse 需要V2.9且不能与采集或render-check混用')
    if args.auto_enable and not args.real_mouse:parser.error('--auto-enable 需要 --real-mouse')
    if args.double_check and not (args.double_preview and args.capture and args.save_evidence):parser.error('--double-check 需要 --double-preview --capture --save-evidence')
    if args.final_check and not (args.learned_contact and args.capture and args.save_evidence):parser.error('--final-check 需要 learned-contact、capture 和 save-evidence')
    run(args.camera,args.render_check,args.capture,args.pinch_network,args.network_weights,args.save_evidence,args.disable_short_pinch,args.learned_contact,args.final_check,natural_move=args.natural_move,thumb_scroll=args.thumb_scroll,double_preview=args.double_preview,double_check=args.double_check,reliable_clicks=args.reliable_clicks,full_gestures=args.full_gestures,v_zoom=args.v_zoom,real_mouse=args.real_mouse,auto_enable=args.auto_enable)

if __name__=='__main__':main()
