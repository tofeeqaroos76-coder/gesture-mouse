"""Bounded asynchronous numeric-only recorder. Never receives RGB images."""
import json
import queue
import threading
from pathlib import Path

class Recorder:
    def __init__(self,root,no_images=True,no_native_mouse=True):
        self.no_images=no_images
        self.no_native_mouse=no_native_mouse
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=False)
        self.queue=queue.Queue(maxsize=128);self.dropped=0;self.written=0;self.error=''
        self.thread=threading.Thread(target=self._run,daemon=True);self.thread.start()
    def put(self,row):
        try:self.queue.put_nowait(row)
        except queue.Full:self.dropped+=1
    def _run(self):
        try:
            with (self.root/'numeric.jsonl').open('x',encoding='utf-8') as f:
                while True:
                    row=self.queue.get()
                    if row is None:break
                    f.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+'\n');self.written+=1
                    if self.written%20==0:f.flush()
                f.flush()
        except Exception as exc:self.error=str(exc)
    def close(self):
        try:self.queue.put(None,timeout=1)
        except queue.Full:self.error=self.error or '关闭时记录队列未排空'
        self.thread.join(2)
        result=dict(written=self.written,dropped=self.dropped,error=self.error,
            complete=not self.thread.is_alive() and not self.error,no_images=self.no_images,no_native_mouse=self.no_native_mouse)
        (self.root/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        return result
