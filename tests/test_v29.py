import math,unittest
from v29_engine import VZoomEngine,ZoomClutch
from input_session import InputSession

def single(pose='OPEN',v=0.,zoom=0.,gap=1.,center=(.5,.5)):
 return dict(valid=True,pose=pose,uncorrected_pose=pose,center=center,hands=[{}],width=640,height=480,
             new_scores=[dict(v=v,zoom=zoom,gap_bone=gap)],contact_correction_score=1.,contact_xy_score=0. if pose=='OPEN' else 1.)
class V29Tests(unittest.TestCase):
 def ready(self):
  e=VZoomEngine()
  for t in (0,.06,.12):e.update(t,single())
  return e
 def test_one_v_cycle_one_right_click(self):
  e=self.ready();ev=[]
  for t in (.2,.26,.32,.4,.5):ev+=e.update(t,single(v=1))
  for t in (.55,.62):ev+=e.update(t,single())
  self.assertEqual(sum(x['kind']=='click' for x in ev),1)
  self.assertEqual([x.get('button') for x in ev if x['kind']=='click'],['right'])
 def test_held_v_no_repeated_click_and_loss_cancels(self):
  e=self.ready();ev=[]
  for i in range(2,30):ev+=e.update(i*.1,single(v=1))
  self.assertTrue(e.right.pressed);self.assertFalse(any(x['kind']=='click' for x in ev))
  self.assertEqual(e.update(3.,None)[0]['kind'],'cancel');self.assertFalse(e.pressed)
 def test_v_formation_motion_not_drag(self):
  e=self.ready();ev=[]
  for i in range(2,9):ev+=e.update(i*.06,single(v=1,center=(.5+min(i-2,3)*.02,.5)))
  ev+=e.update(.54,single());ev+=e.update(.61,single())
  self.assertTrue(any(x['kind']=='click' for x in ev))
  self.assertFalse(any(x.get('drag') for x in ev))
 def test_intentional_v_drag_after_settling_no_click(self):
  e=self.ready();ev=[]
  for i in range(2,9):ev+=e.update(i*.1,single(v=1))
  for i in range(9,15):ev+=e.update(i*.1,single(v=1,center=(.5+(i-8)*.04,.5)))
  ev+=e.update(1.5,single());ev+=e.update(1.58,single())
  self.assertTrue(any(x['kind']=='up' and x.get('drag') for x in ev))
  self.assertFalse(any(x['kind']=='click' for x in ev))
 def test_enter_already_v_requires_natural_preparation(self):
  e=VZoomEngine();ev=[]
  for i in range(20):ev+=e.update(i*.1,single(v=1))
  self.assertFalse(any(x['kind']=='down' for x in ev))
 def test_existing_left_drag_not_stolen(self):
  e=self.ready()
  for t in (.2,.26,.35):e.update(t,single('PINCH',zoom=1,gap=.15))
  self.assertTrue(e.left.pressed)
  ev=e.update(.4,single('PINCH',v=1,zoom=1,gap=.15,center=(.6,.5)))
  self.assertTrue(e.left.pressed);self.assertFalse(e.right.pressed)
  self.assertFalse(any(x.get('button')=='right' for x in ev))
 def test_visible_separation_veto_new_press_only(self):
  e=self.ready();ev=[]
  for t in (.2,.26,.35):ev+=e.update(t,single('PINCH',zoom=.001,gap=.65))
  self.assertFalse(any(x['kind']=='down' for x in ev))
 def test_pause_releases_right(self):
  e=self.ready()
  for t in (.2,.26):e.update(t,single(v=1))
  s=InputSession(e);ev=s.toggle(.3)
  self.assertTrue(any(x['kind']=='cancel' and x.get('button')=='right' for x in ev));self.assertFalse(e.pressed)
 def test_gap_releases_right(self):
  e=self.ready();e.update(.2,single(v=1));e.update(.26,single(v=1))
  self.assertFalse(any(x['kind']=='click' for x in e.update(.7,single(v=1))));self.assertFalse(e.pressed)
 def zoom(self):
  z=ZoomClutch();z.update(0,['OPEN','OPEN'],100);z.update(.12,['OPEN','OPEN'],100)
  z.update(.2,['PINCH','PINCH'],100);z.update(.3,['PINCH','PINCH'],100);return z
 def test_brief_lowering_motion_not_zoom(self):
  z=self.zoom();ev=z.update(.34,['PINCH','PINCH'],105)+z.update(.37,['PINCH','PINCH'],110)+z.cancel()
  self.assertFalse(any(x['kind']=='zoom' for x in ev));self.assertEqual(z.state,'WAIT_OPEN')
 def test_sustained_motion_zoom_and_release_freezes(self):
  z=self.zoom();ev=[]
  for t,d in ((.35,105),(.4,110),(.45,115),(.5,120)):ev+=z.update(t,['PINCH','PINCH'],d)
  self.assertTrue(any(x['kind']=='zoom' and x['requested_factor']>1 for x in ev))
  ev=z.update(.55,['OPEN','PINCH'],180)+z.update(.63,['OPEN','PINCH'],200)
  self.assertFalse(any(x['kind']=='zoom' for x in ev));self.assertEqual(z.state,'WAIT_OPEN')
 def test_stationary_pinch_never_zoom(self):
  z=self.zoom();ev=[]
  for i in range(4,30):ev+=z.update(i*.1,['PINCH','PINCH'],100)
  self.assertFalse(any(x['kind']=='zoom' for x in ev))
 def test_zoom_limit_preserves_requested_direction(self):
  z=self.zoom();z.scale=4.;ev=[]
  for t,d in ((.35,105),(.4,110),(.45,115)):ev+=z.update(t,['PINCH','PINCH'],d)
  part=[x for x in ev if x['kind']=='zoom'];self.assertTrue(part)
  self.assertTrue(all(x['requested_factor']>1 and x['factor']==1 for x in part))
if __name__=='__main__':unittest.main()
