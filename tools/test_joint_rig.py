"""Movement budgets, occlusion and fallback for the five V3.4 actions."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF
from pet.joint_rig import AXES, MissingJoint
from pet.scene import PetScene
from tools.preview_joints import state
from tools.preview_idle import sheet
from pet.character_renderer import image_alpha

app = QApplication.instance() or QApplication([])

# Visible points in each original drawing, not window coordinates.
LANDMARKS = {
    "wave": [(320,490)], "work": [(596,714)],
    "yawn": [(410,517),(780,452)], "relax": [(550,1291),(760,1222)],
    "lift": [(400,1277),(816,1126)],
}


class JointTests(unittest.TestCase):
    def setUp(self):
        self.scene=PetScene()
        self.scene.idle_v3=True

    def frame(self,key,t,**override):
        return self.scene.sample(t,dict(state(key,t),**override),256/602)

    def parts(self,key,t,**override):
        return {l.name:l for l in self.frame(key,t,**override).layers}

    def test_continuous_travel_at_30fps(self):
        for key,points in LANDMARKS.items():
            samples=[]
            for i in range(12,round((self.scene.animations[key].duration-.4)*30)+1):
                layers=self.parts(key,i/30)
                samples.append([layers["joint-"+name].transform.map(QPointF(*point)).toTuple()
                                for name,point in zip(AXES[key],points)])
            travel=np.linalg.norm(np.diff(samples,axis=0),axis=-1)
            self.assertLess(travel.max(),3.5,key)
            self.assertGreater(np.linalg.norm(np.ptp(samples,axis=0),axis=-1).min(),4,key)

    def test_blink_and_limb_motion_are_independent(self):
        for key,axes in AXES.items():
            for t in (.54,.91,1.06):
                a=self.parts(key,t)
                b=self.parts(key,t,closure=1.)
                for name in axes:
                    layer=a["joint-"+name]
                    self.assertEqual(layer.transform,b[layer.name].transform)
                    self.assertEqual(layer.image.cacheKey(),b[layer.name].image.cacheKey())
                self.assertEqual("closed" in b,key!="yawn")

    def test_pointer_tracks_the_actual_drawings(self):
        for key,points in LANDMARKS.items():
            for t in (.51,.81,1.17):
                frame=self.frame(key,t)
                layers={l.name:l for l in frame.layers}
                for name,point in zip(AXES[key],points):
                    local=layers["joint-"+name].transform.map(QPointF(*point))
                    self.assertEqual(frame.hit_region(local),"body",(key,t,point))

    def test_contact_and_return_relative_to_tablet(self):
        def fingertip(t):
            layers=self.parts("work",t)
            tip=layers["joint-arm"].transform.map(QPointF(596,714))
            return layers["work"].transform.inverted()[0].map(tip)
        for center in (.54,.95):
            p=fingertip(center)
            self.assertGreater(p.x(),603)
            self.assertGreater(p.y()-fingertip(center-.14).y(),25)
            self.assertGreater(p.y()-fingertip(center+.2).y(),25)

    def test_missing_layer_isolated_to_one_action(self):
        with patch("pet.joint_rig.load",side_effect=MissingJoint("wave-arm.png")) as loader:
            with self.assertWarns(RuntimeWarning):
                self.assertIn("palm",self.parts("wave",.45))
            self.parts("wave",.5)
            loader.assert_called_once()
        self.assertIn("joint-arm",self.parts("work",1.))
        self.assertFalse(self.scene.gesture_errors)

    def test_drag_clearance_and_release(self):
        for i in range(64):
            t=i/30
            st={"dragging":True,"drag_start":0.,"sway":8*(-1)**i}
            alpha=image_alpha(sheet(self.scene,[(t,st)],256,clear=True))
            self.assertFalse(alpha[:,0].any() or alpha[:,-1].any() or alpha[0].any())
        release={"drag_start":0.,"reaction":{"kind":"land","t0":2.,"dur":.25}}
        for t in (2.,2.06,2.13):
            layers=self.scene.sample(t,release,.5).layers
            self.assertIn("joint-left",[layer.name for layer in layers])
        self.assertIn("prepare",[l.name for l in self.scene.sample(2.2,release,.5).layers])


if __name__=="__main__":
    unittest.main()
