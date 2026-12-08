import unittest
from types import SimpleNamespace
import tkinter as tk
import numpy as np
from compact_ui import SpeedDial,CompactView,camera_image
from unittest.mock import patch


class CompactTests(unittest.TestCase):
    def test_only_redraw_new_frame_or_size_but_update_status(self):
        root=tk.Tk();root.withdraw()
        try:
            view=CompactView(root,lambda value:None)
            current=dict(rgb=np.zeros((480,640,3),dtype=np.uint8),hands=[])
            with patch('compact_ui.camera_image',wraps=camera_image) as render:
                view.update_frame(current,'one',True)
                photo=view.camera.image
                view.update_frame(current,'two',False)
                self.assertEqual(render.call_count,1)
                self.assertEqual(view.status.cget('text'),'two')
                view.update_frame(dict(current),'three',True)
                self.assertEqual(render.call_count,2)
                self.assertIs(view.camera.image,photo)
                with patch.object(view.camera,'winfo_width',return_value=20):
                    view.update_frame(current,'four',True)
                self.assertEqual(render.call_count,3)
                self.assertIsNot(view.camera.image,photo)
        finally:root.destroy()
    def test_blank_frame_size(self):
        self.assertEqual(camera_image(None,(290,210)).size,(290,210))
    def test_letterboxed_camera_not_distorted(self):
        current=dict(rgb=np.full((480,640,3),255,dtype=np.uint8),hands=[])
        image=camera_image(current,(300,200))
        self.assertEqual(image.getpixel((150,100)),(255,255,255))
        self.assertNotEqual(image.getpixel((0,100)),(255,255,255))
    def test_dial_drag_bounds_callback(self):
        root=tk.Tk();root.withdraw();values=[]
        try:
            d=SpeedDial(root,values.append)
            d.begin(SimpleNamespace(y=100));d.drag(SimpleNamespace(y=70))
            self.assertEqual(d.get(),1.3);self.assertEqual(values[-1],1.3)
            d.set(9);self.assertEqual(d.get(),1.6)
            d.set(-9);self.assertEqual(d.get(),.6)
        finally:root.destroy()


if __name__=='__main__':unittest.main()
