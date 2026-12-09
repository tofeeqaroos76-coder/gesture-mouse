import queue,unittest
from frame_delivery import publish_result,take_results
from core import Engine,CFG
from contact_candidate import configure
def obs(pose):
    close=pose=='PINCH'
    return dict(valid=True,pose=pose,center=(.5,.5),
                contact_correction_score=.95 if close else .02,
                contact_xy_score=.98 if close else .01)

class DeliveryTests(unittest.TestCase):
    def test_preserves_three_contact_edges_before_ui_redraw(self):
        inbox=queue.Queue(maxsize=8);engine=Engine(configure(dict(CFG)))
        engine.update(0,obs('OPEN'));engine.update(.12,obs('OPEN'))
        for at,pose in ((.2,'PINCH'),(.3,'OPEN'),(.4,'PINCH'),(.5,'OPEN')):
            publish_result(inbox,dict(at=at,obs=obs(pose)),True)
        events=[]
        for item in take_results(inbox,True):events+=engine.update(item['at'],item['obs'])
        self.assertEqual(sum(x['kind']=='click' for x in events),2)
        self.assertEqual(sum(bool(x.get('double')) for x in events),1)

    def test_overflow_is_marked_not_silently_stitched(self):
        inbox=queue.Queue(maxsize=2)
        for i in range(3):publish_result(inbox,dict(sequence=i),True)
        self.assertEqual(take_results(inbox,True),[dict(sequence=2,queue_gap=2)])

    def test_legacy_single_slot_still_latest_only(self):
        inbox=queue.Queue(maxsize=1)
        for i in range(4):publish_result(inbox,dict(sequence=i))
        self.assertEqual(take_results(inbox),[dict(sequence=3)])

    def test_error_retained_in_preserved_fifo(self):
        inbox=queue.Queue(maxsize=8)
        publish_result(inbox,dict(sequence=1),True);publish_result(inbox,dict(error='disconnected'),True)
        self.assertEqual(take_results(inbox,True),[dict(sequence=1),dict(error='disconnected')])

    def test_empty_poll(self):self.assertEqual(take_results(queue.Queue(),True),[])

    def test_app_wires_gap_cancel_and_fifo(self):
        from pathlib import Path
        source=(Path(__file__).resolve().parents[1]/'app/app.py').read_text('utf8')
        self.assertIn('take_results(updates,preserve=reliable_clicks)',source)
        self.assertIn("cancelled=engine.cancel('处理积压：已释放，分开两指后恢复')",source)

if __name__=='__main__':unittest.main()
