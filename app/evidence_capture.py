"""Opt-in, bounded asynchronous JPEG evidence. Does not open cameras."""
import json
from pathlib import Path
import queue
import threading


class EvidenceWriter:
    def __init__(self,root,enabled=False,max_frames=600,allow_double=False,allowed_tasks=None):
        self.root=Path(root);self.enabled=enabled;self.max_frames=max_frames
        self.allowed_tasks={'single','no_click','fist','drag','hold_pinch','near_no_contact','loss_pinch'}
        if allow_double:self.allowed_tasks.add('double')
        if allowed_tasks is not None:self.allowed_tasks=set(allowed_tasks)
        self.saved=0;self.queued=0;self.dropped=0;self.capped=0;self.error=''
        self.queue=queue.Queue(maxsize=4);self.stop=threading.Event();self.thread=None
        if enabled:
            (self.root/'frames').mkdir(parents=True,exist_ok=False)
            self.thread=threading.Thread(target=self._run,daemon=True);self.thread.start()

    def submit(self,rgb,captured_at,cue):
        if not self.enabled or cue.get('phase')!='perform' or cue.get('task') not in self.allowed_tasks:
            return None
        if self.queued>=self.max_frames:
            self.capped+=1;return None
        if self.error or self.queue.full():
            self.dropped+=1;return None
        ref=f'frames/frame-{self.queued+1:06d}.jpg'
        row=dict(file=ref,captured_at=captured_at,mirror=True,block_id=cue.get('block_id'),
                 task=cue.get('task'),width=int(rgb.shape[1]),height=int(rgb.shape[0]))
        try:self.queue.put_nowait((rgb.copy(),row))
        except queue.Full:
            self.dropped+=1;return None
        self.queued+=1
        return ref

    def _run(self):
        try:
            from PIL import Image
            with (self.root/'index.jsonl').open('x',encoding='utf-8') as index:
                while not self.stop.is_set() or not self.queue.empty():
                    try:rgb,row=self.queue.get(timeout=.1)
                    except queue.Empty:continue
                    Image.fromarray(rgb).save(self.root/row['file'],quality=90)
                    index.write(json.dumps(row,ensure_ascii=False)+'\n');index.flush()
                    self.saved+=1
        except Exception as exc:self.error=str(exc)

    def close(self):
        self.stop.set()
        if self.thread is not None:self.thread.join(2)
        result=dict(enabled=self.enabled,queued=self.queued,saved=self.saved,dropped=self.dropped,
                    capped=self.capped,error=self.error,
                    complete=(self.thread is None or not self.thread.is_alive()) and not self.error and self.saved==self.queued)
        if self.enabled:(self.root/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        return result
