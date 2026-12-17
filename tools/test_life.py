"""V3.5 rig, inactivity clock, deterministic sampling and drag response."""
import math
import os
from pathlib import Path
import random
import sys
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication
from pet.behaviors import Behaviors
from pet.bubbles import BubbleManager
from pet.character_renderer import image_alpha,BUBBLE_BAND
from pet.life import ART, ROOTS, Inertia, split, breath
from pet.scene import PetScene
from tools.preview_idle import sheet

app=QApplication.instance() or QApplication([])


class LifeTests(unittest.TestCase):
    def setUp(self):
        self.scene=PetScene()
        self.scene.idle_v3=True
        self.state={"natural_idle":True}
        self.actor=Behaviors(self.state,BubbleManager(),clock=lambda:0.,rng=random.Random(17),
                             animation_clips=self.scene.animations.metadata)

    def parts(self,t,**state):
        return {l.name:l for l in self.scene.sample(t,state,1.).layers}

    def test_layers_and_foot_anchor(self):
        for n in range(181):
            t=n/3
            layers=self.parts(t,head_track=math.sin(t),turn_lag=math.cos(t))
            for name in ("boot-l","boot-r"):
                self.assertAlmostEqual(layers[name].transform.map(466.,1264.)[1],BUBBLE_BAND+570)
            for child,parent in (("forelock","head"),("curl-l","head"),("curl-r","head"),
                                 ("coat-l","torso"),("coat-r","torso"),("fall-r","fall-l")):
                self.assertNotEqual(layers[child].transform,layers[parent].transform)
            self.assertAlmostEqual(layers["halo"].transform.determinant(),(.475*.35)**2)

    def test_all_painted_poses(self):
        # Keep coverage of the V3.5 fallback independently from the new atlas.
        self.scene.release_v4=False
        for key in ROOTS:
            if key=="prepare":
                parts=self.parts(.072,animation={"clip":"wave","t0":0})
            else:
                t=self.scene.animations[key].duration*.5
                parts=self.parts(t,animation={"clip":key,"t0":0})
            self.assertIn("tips-l",parts,key)
            self.assertNotEqual(parts["tips-l"].transform,parts["tips-r"].transform)
            self.assertAlmostEqual(parts["halo"].transform.determinant(),(.475*.35)**2)

    def test_grooming_reaches_hair_and_holds_elbow(self):
        for i in range(4,75):
            parts=self.parts(i/30,animation={"clip":"comb","t0":0})
            arm=parts["brush"].transform
            target=parts["upper-l"].transform.map(QPointF(324,461))
            self.assertLess((arm.map(QPointF(424,703))-target).manhattanLength(),.01)
            if i in (23,43):
                finger=arm.map(QPointF(320,490))
                x,y=parts["head"].transform.inverted()[0].map(finger).toTuple()
                self.assertTrue(270<x<525 and 640<y<910,(x,y))
        self.assertNotIn("brush",self.parts(2.58,animation={"clip":"comb","t0":0}))

    def test_inertia_rate_independent_and_recovers(self):
        samples=[]
        for hz in (30,60,120):
            lag=Inertia()
            values=[lag.step(1/hz,18 if i==0 else 0) for i in range(hz)]
            self.assertGreater(max(values),.5)
            self.assertLess(min(values),0)
            self.assertAlmostEqual(lag.step(5.),0.)
            samples.append(values[hz//5-1])
        self.assertAlmostEqual(max(samples),min(samples))

    def test_same_time_replay_and_direction(self):
        a,b,c=[self.parts(.8,dragging=True,drag_start=0,drag_lag=x) for x in (1,-1,1)]
        for name in ("halo","tips-l","tips-r"):
            self.assertEqual(a[name].transform,c[name].transform)
            self.assertNotEqual(a[name].transform,b[name].transform)
        for name in ("halo","fall-l","torso"):
            self.assertNotEqual(self.parts(1.3,released_at=1.)[name].transform,self.parts(1.3)[name].transform)
            self.assertEqual(self.parts(3.,released_at=1.)[name].transform,self.parts(3.)[name].transform)

    def test_missing_art_is_local(self):
        split.cache_clear()
        try:
            with patch("pet.life.ART",ART/"missing"),self.assertWarns(RuntimeWarning):
                parts=self.parts(.7)
                self.assertEqual(parts["forelock"].transform,parts["head"].transform)
                self.assertFalse(self.scene.idle_error)
        finally:
            split.cache_clear()

    def test_edge_clearance(self):
        for h in (128,192,256):
            for i in range(18):
                sign=(-1)**i
                state=dict(dragging=True,drag_start=0,sway=8*sign,drag_lag=sign,vertical_lag=1.)
                alpha=image_alpha(sheet(self.scene,[(i*.13,state)],h,clear=True))
                self.assertFalse(alpha[0].any() or alpha[-1].any() or alpha[:,0].any()
                                 or alpha[:,-1].any(),(h,i))

    def test_scheduled_motion_preserves_inactivity(self):
        self.actor.next_idle=12.
        with patch.object(self.actor.rng,"choice",return_value="comb"):
            self.actor.tick(12.)
        self.assertEqual(self.state["animation"]["clip"],"comb")
        self.actor.tick(15.)
        self.actor.tick(91.)
        self.assertEqual(self.state["animation"]["clip"],"doze")
        self.actor.on_press(now=91.1)
        self.assertIsNone(self.state["animation"])
        self.assertGreater(self.actor._next_doze,180.)
        self.actor.on_release(now=92.)
        self.state["quiet"]=True
        self.actor.tick(300.)
        self.assertIsNone(self.state["animation"])
        self.assertIsNone(self.state["idle_action"])

    def test_double_blink_is_finite(self):
        t=self.actor.next_blink
        with patch.object(self.actor.rng,"random",return_value=.05):
            self.actor.tick(t+.06)
            self.assertTrue(self.state["blink"])
            self.actor.tick(t+.18)
            self.assertFalse(self.state["blink"])
            self.actor.tick(self.actor._second_blink+.06)
            self.assertTrue(self.state["blink"])
            self.actor.tick(t+2.)
            self.assertFalse(self.state["blink"])
            self.actor.tick(t+300.)
            self.assertEqual(self.state["closure"],0.)

    def test_breathing_rate(self):
        def cycles(key):
            samples=[breath(i/30,key) for i in range(1800)]
            return sum(a<0<=b for a,b in zip(samples,samples[1:]))
        self.assertLess(cycles("sleep"),cycles(""))
        self.assertLess(cycles(""),cycles("delight"))
        self.assertLess(cycles("delight"),cycles("angry"))


if __name__=="__main__":
    unittest.main()
