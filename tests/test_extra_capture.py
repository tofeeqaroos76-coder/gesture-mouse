import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as Obj
import numpy as np
from extra_capture import TASKS,V_ZOOM_TASKS,pack_hands
from capture_protocol import CaptureProtocol,TASKS as OLD_TASKS
from evidence_capture import EvidenceWriter

def hand(offset=0):return [Obj(x=.1+i*.01+offset,y=.2+i*.01,z=.001*i) for i in range(21)]

class ExtraCaptureTests(unittest.TestCase):
    def test_v_zoom_test_profile_saves_three_distinct_tasks(self):
        self.assertFalse(set(TASKS)&set(V_ZOOM_TASKS))
        p=CaptureProtocol(V_ZOOM_TASKS)
        with tempfile.TemporaryDirectory() as tmp:
            writer=EvidenceWriter(Path(tmp)/'evidence',enabled=True,allowed_tasks=V_ZOOM_TASKS)
            rgb=np.zeros((24,32,3),np.uint8)
            for task in V_ZOOM_TASKS:
                p.start(task,0)
                self.assertIsNone(writer.submit(rgb,1,p.snapshot(1)))
                self.assertIsNotNone(writer.submit(rgb,4,p.snapshot(4)))
                self.assertEqual(p.finish(20,5)['actual_count'],5)
            result=writer.close()
            self.assertTrue(result['complete']);self.assertEqual(result['saved'],3)
            rows=[json.loads(l) for l in (Path(tmp)/'evidence/index.jsonl').read_text('utf8').splitlines()]
            self.assertEqual([r['task'] for r in rows],list(V_ZOOM_TASKS))

    def test_new_protocol_does_not_modify_existing_tasks(self):
        old=dict(OLD_TASKS);p=CaptureProtocol(TASKS)
        for task in TASKS:
            p.start(task,0);self.assertEqual(p.snapshot(3)['task'],task);self.assertEqual(p.finish(20,5)['actual_count'],5)
        self.assertEqual(OLD_TASKS,old)
        with self.assertRaises(ValueError):CaptureProtocol().start('right_click',0)

    def test_two_hands_and_metadata_preserved_without_identity_claim(self):
        r=Obj(hand_landmarks=[hand(),hand(.4)],hand_world_landmarks=[hand(),hand(.2)],
              handedness=[[Obj(category_name='Right',score=.9)],[Obj(category_name='Left',score=.8)]])
        hands=pack_hands(r)
        self.assertEqual(len(hands),2);self.assertTrue(all(h['numeric_valid'] for h in hands))
        self.assertEqual(hands[1]['image_xyz'][0][0],.5)
        self.assertEqual(hands[1]['handedness'][0]['label'],'Left')
        self.assertNotIn('track_id',hands[0]);json.dumps(hands,allow_nan=False)

    def test_zero_hands_still_recordable(self):
        self.assertEqual(pack_hands(Obj(hand_landmarks=[],hand_world_landmarks=[],handedness=[])),[])

    def test_missing_world_not_silently_dropped(self):
        h=pack_hands(Obj(hand_landmarks=[hand()],hand_world_landmarks=[],handedness=[]))[0]
        self.assertFalse(h['numeric_valid']);self.assertIsNone(h['world_xyz']);self.assertEqual(len(h['image_xyz']),21)

    def test_bad_coordinates_json_safe_not_valid(self):
        image=hand();image[0].x=float('nan')
        h=pack_hands(Obj(hand_landmarks=[image],hand_world_landmarks=[hand()],handedness=[]))[0]
        self.assertFalse(h['numeric_valid']);self.assertIsNone(h['image_xyz'][0][0]);json.dumps(h,allow_nan=False)

    def test_four_new_tasks_save_only_perform_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            writer=EvidenceWriter(Path(tmp)/'evidence',enabled=True,max_frames=10,allowed_tasks=TASKS)
            rgb=np.zeros((24,32,3),np.uint8)
            for task in TASKS:
                self.assertIsNone(writer.submit(rgb,0,dict(phase='prepare',task=task)))
                self.assertIsNotNone(writer.submit(rgb,1,dict(phase='perform',task=task)))
            self.assertIsNone(writer.submit(rgb,2,dict(phase='perform',task='single')))
            result=writer.close();self.assertEqual(result['saved'],4);self.assertTrue(result['complete'])
            rows=[json.loads(l) for l in (Path(tmp)/'evidence/index.jsonl').read_text('utf8').splitlines()]
            self.assertEqual({r['task'] for r in rows},set(TASKS));self.assertTrue(all(r['mirror'] for r in rows))

    def test_old_image_policy_rejects_new_tasks_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            writer=EvidenceWriter(Path(tmp)/'evidence',enabled=True)
            for task in TASKS:self.assertIsNone(writer.submit(np.zeros((2,2,3),np.uint8),1,dict(phase='perform',task=task)))
            self.assertEqual(writer.close()['saved'],0)

    def test_capture_has_no_control_engine(self):
        import ast
        source=(Path(__file__).resolve().parents[1]/'app/extra_capture.py').read_text('utf8');tree=ast.parse(source)
        imports=[n.module for n in ast.walk(tree) if isinstance(n,ast.ImportFrom)]
        self.assertFalse(set(imports)&{'core','input_session','surface','windows_mouse'})
        self.assertIn("if cue['phase']=='perform':",source)
        self.assertLess(source.index("record('frame'"),source.index("publish_result(inbox,dict(at=at"))

if __name__=='__main__':unittest.main()
