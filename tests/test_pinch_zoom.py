import unittest
from unittest.mock import patch
import numpy as np
from pinch_zoom import PinchZoom
from full_surface import FullSurface
from full_gestures import zoom_pose,observation
class ZoomTests(unittest.TestCase):
 def two(self):
  hands=[]
  for x in (.25,.75):
   p=np.zeros((21,3));p[:,0]=x;p[:,1]=.5
   hands.append(dict(image_xyz=p.tolist(),world_xyz=p.tolist()))
  return dict(valid=True,pose='TWO',hands=hands,width=640,height=480,center=(.5,.5))
 def test_invalid_second_hand_not_single_hand(self):
  hands=self.two()['hands'];hands[1]['numeric_valid']=False
  self.assertIsNone(observation(hands))
 def test_open_geometry_overrides_single_hand_contact_score(self):
  self.assertEqual(zoom_pose(dict(pose='PINCH',image_pinch_ratio=1.717)),'OPEN')
  self.assertEqual(zoom_pose(dict(pose='PINCH',image_pinch_ratio=.56)),'OPEN')
  self.assertEqual(zoom_pose(dict(pose='PINCH',image_pinch_ratio=.22)),'PINCH')
  self.assertEqual(zoom_pose(dict(pose='PINCH',image_pinch_ratio=.35)),'HOLD')
  self.assertEqual(zoom_pose(None),'UNKNOWN')
 def active(self):
  z=PinchZoom();z.update(0,['OPEN','OPEN'],100);z.update(.12,['OPEN','OPEN'],100)
  z.update(.2,['PINCH','PINCH'],100);self.assertEqual(z.update(.3,['PINCH','PINCH'],100),[{'kind':'zoom_start'}]);return z
 def test_preparation_movements_never_zoom(self):
  z=PinchZoom();events=[]
  for i in range(20):events+=z.update(i*.06,['OPEN','OPEN'],100+i*5)
  self.assertEqual(events,[]);self.assertEqual(z.state,'READY')
 def test_enter_already_pinched_requires_open(self):
  z=PinchZoom()
  for i in range(20):self.assertEqual(z.update(i*.05,['PINCH','PINCH'],100+i),[])
  self.assertEqual(z.state,'WAIT_OPEN')
 def test_only_one_pinched_not_start(self):
  z=PinchZoom();z.update(0,['OPEN','OPEN'],100);z.update(.1,['OPEN','OPEN'],100)
  for i in range(2,10):self.assertEqual(z.update(i*.1,['PINCH','OPEN'],100+i*5),[])
 def test_bidirectional_while_held(self):
  z=self.active();self.assertGreater(z.update(.4,['PINCH','PINCH'],112)[0]['factor'],1)
  self.assertLess(z.update(.5,['PINCH','PINCH'],98)[0]['factor'],1)
 def test_release_freezes_then_ends_and_return_not_zoom(self):
  z=self.active();self.assertEqual(z.update(.4,['OPEN','PINCH'],140),[])
  self.assertEqual(z.update(.48,['OPEN','PINCH'],180),[{'kind':'zoom_end','cancelled':False}])
  self.assertEqual(z.update(.55,['PINCH','PINCH'],130),[])
  self.assertEqual(z.state,'WAIT_OPEN')
 def test_loss_gap_invalid_end_and_no_closed_reentry(self):
  for t,p,d in ((.4,[],100),(.7,['PINCH','PINCH'],120),(.4,['PINCH','PINCH'],float('nan'))):
   z=self.active();self.assertEqual(z.update(t,p,d),[{'kind':'zoom_end','cancelled':True}]);self.assertEqual(z.state,'WAIT_OPEN')
 def test_small_noise_does_not_zoom(self):
  z=self.active()
  for i in range(4,15):self.assertEqual(z.update(i*.1,['PINCH','PINCH'],100+(i%2)),[])
 def test_duplicate_frame_does_not_confirm(self):
  z=PinchZoom();z.update(0,['OPEN','OPEN'],100)
  for _ in range(5):z.update(0,['OPEN','OPEN'],100)
  self.assertEqual(z.state,'WAIT_OPEN')
 def test_uncertain_shapes_do_not_resize(self):
  z=self.active();self.assertEqual(z.update(.4,['HOLD','PINCH'],120),[])
  self.assertEqual(z.update(.5,['PINCH','PINCH'],120),[])
 def test_surface_right_click_not_left_double(self):
  s=FullSurface();p=(.1,65/400)
  s.consume([dict(kind='down',cursor=p,button='right'),dict(kind='up',cursor=p,button='right',drag=False),dict(kind='click',cursor=p,button='right',double=True)])
  self.assertIsNone(s.opened);self.assertIn('文件 1',s.right_message)
 def test_surface_zoom_does_not_move_files(self):
  s=FullSurface();positions=[(i['x'],i['y']) for i in s.items]
  s.consume([dict(kind='zoom',factor=1.2,scale=1.2)])
  self.assertEqual(s.zoom_scale,1.2);self.assertEqual(positions,[(i['x'],i['y']) for i in s.items])
if __name__=='__main__':unittest.main()
