"""Hidden-window control lifecycle, fake backend and fake camera frames only."""
import time
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import tkinter as tk
import numpy as np
import app
import core
import native_control
from compact_ui import SpeedDial,CompactView
from test_native_control import Fake


class ControlAppTests(unittest.TestCase):
    def test_button_enable_pause_close_without_native_input(self):
        self.exercise()
    def test_auto_enable_without_button(self):
        self.exercise(auto=True)
    def test_auto_cancel_does_not_reenable(self):
        self.exercise(auto=True,cancel_auto=True)
    def test_corner_does_not_pause_control(self):
        self.exercise(auto=True,emergency=True)
    def exercise(self,auto=False,cancel_auto=False,emergency=False):
        original_tk=tk.Tk
        original_queue=app.queue.Queue
        original_thread=app.threading.Thread
        original_sink=native_control.NativeControl
        original_recorder=app.Recorder
        state={};errors=[]
        def recorder_factory(root,**kw):
            # Keep synthetic frame logs out of the user's camera recordings.
            path=Path(__file__).parent/'v29_validation/native-control-ui-tests'/Path(root).name
            state['logdir']=path
            return original_recorder(path,**kw)
        class NoWorker:
            def __init__(self,*a,**kw):pass
            def start(self):pass
        def thread_factory(*a,**kw):
            if getattr(kw.get('target'),'__name__','')=='worker':return NoWorker()
            return original_thread(*a,**kw)
        def queue_factory(*a,**kw):
            q=original_queue(*a,**kw)
            if kw.get('maxsize')==8:state['queue']=q
            return q
        def sink_factory(backend):
            state['sink']=original_sink(backend,watchdog=False)
            return state['sink']
        def tk_factory():
            root=original_tk();root.attributes('-alpha',0.);root.withdraw()
            root.report_callback_exception=lambda *exc:errors.append(str(exc))
            original_loop=root.mainloop
            def loop():
                def descendants(widget):
                    return [child for w in widget.winfo_children() for child in [w]+descendants(w)]
                widgets=descendants(root)
                buttons=[b for b in widgets if isinstance(b,tk.Button)]
                button=next(b for b in buttons if '启用' in b.cget('text'))
                close=next(b for b in buttons if '退出并保存' in b.cget('text'))
                dials=[b for b in widgets if isinstance(b,SpeedDial)]
                self.assertEqual(len(dials),1)
                self.assertEqual(float(dials[0].get()),1.)
                dials[0].set(1.2);self.assertEqual(state['sink'].sensitivity,1.2)
                dials[0].set(1.)
                self.assertFalse(any('虚拟示例' in b.cget('text') for b in buttons))
                # Withdrawn roots don't lay out their children (remain 1px).
                # Map a fully transparent test window to exercise real geometry.
                root.deiconify();root.update()
                self.assertTrue(root.attributes('-topmost'))
                self.assertLessEqual(root.winfo_width(),420)
                self.assertLessEqual(root.winfo_height(),320)
                view=next(w for w in widgets if isinstance(w,CompactView))
                self.assertGreaterEqual(view.camera.winfo_width(),200)
                running=[True]
                def feed():
                    if not running[0]:return
                    now=time.monotonic()
                    app.publish_result(state['queue'],dict(at=now,sequence=1,
                        rgb=np.zeros((480,640,3),dtype=np.uint8),image=None,world=None,hands=[],
                        width=640,height=480,cue_at_capture={},observation=None,ms=0.),preserve=True)
                    root.after(40,feed)
                def finish():
                    try:
                        if cancel_auto:
                            self.assertFalse(state['sink'].enabled)
                        else:
                            self.assertTrue(state['sink'].enabled, state['sink'].reason)
                            button.invoke()
                        self.assertFalse(state['sink'].enabled)
                    except Exception as exc:errors.append(str(exc))
                    finally:
                        running[0]=False;close.invoke()
                root.after(0,feed)
                if not auto or cancel_auto:root.after(100,button.invoke)
                if emergency:
                    def stop_by_corner():
                        try:self.assertTrue(state['sink'].enabled)
                        except Exception as exc:errors.append(str(exc))
                        state['sink'].backend.em=True;state['sink'].check()
                        state['sink'].backend.em=False
                    root.after(2300,stop_by_corner)
                root.after(2800 if emergency else 2400,finish)
                original_loop()
            root.mainloop=loop
            return root
        with patch.dict(core.CFG,dict(core.CFG)),\
             patch.object(tk,'Tk',tk_factory),patch.object(app.queue,'Queue',queue_factory),\
             patch.object(app.threading,'Thread',thread_factory),\
             patch.object(app,'Recorder',recorder_factory),\
             patch.object(native_control,'windows_backend',lambda:Fake()),\
             patch.object(native_control,'NativeControl',sink_factory):
            app.run(0,learned_contact=True,natural_move=True,thumb_scroll=True,double_preview=True,
                    reliable_clicks=True,full_gestures=True,v_zoom=True,real_mouse=True,auto_enable=auto)
        self.assertEqual(errors,[])
        self.assertFalse(state['sink'].enabled)
        self.assertFalse(state['sink'].owned)
        summary=json.loads((state['logdir']/'summary.json').read_text('utf8'))
        self.assertTrue(summary['complete'])
        self.assertEqual(summary['dropped'],0)
        self.assertFalse(summary['no_native_mouse'])  # Real-mode metadata, fake backend in this test.
        rows=[json.loads(line) for line in (state['logdir']/'numeric.jsonl').read_text('utf8').splitlines()]
        self.assertTrue(next(r for r in rows if r['kind']=='metadata')['config']['unbounded_pointer'])


if __name__=='__main__':unittest.main()
