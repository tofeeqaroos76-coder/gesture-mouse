"""Bounded detector-result delivery; UI may render latest but must see edges."""
import queue

def publish_result(inbox,item,preserve=False):
    try:inbox.put_nowait(item)
    except queue.Full:
        skipped=0
        if preserve:
            try:
                while True:inbox.get_nowait();skipped+=1
            except queue.Empty:pass
            item=dict(item,queue_gap=skipped)
        else:
            try:inbox.get_nowait()
            except queue.Empty:pass
        try:inbox.put_nowait(item)
        except queue.Full:pass

def take_results(inbox,preserve=False):
    batch=[]
    try:
        while True:batch.append(inbox.get_nowait())
    except queue.Empty:pass
    return batch if preserve else batch[-1:]
