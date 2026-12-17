"""Integration tests for the v2 rig, its event arbitration and resource ownership."""
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPointF

from pet.scene import PetScene
from pet.behaviors import Behaviors
from pet.bubbles import BubbleManager

APP = QApplication.instance() or QApplication([])


class AnimationTests(unittest.TestCase):
    def setUp(self):
        self.scene=PetScene()
        self.state={}
        self.behavior=Behaviors(self.state,BubbleManager(),clock=lambda:0,
                                animation_clips=self.scene.animations.metadata)

    def sample(self,name,u):
        return self.scene.sample(self.scene.animations[name].duration*u,
                                 {"animation":{"clip":name,"t0":0}},1)

    def test_all_previews_have_visible_bounded_art_and_stop(self):
        for key,clip in self.scene.animations.clips.items():
            with self.subTest(key=key):
                self.behavior.preview_animation(key,0)
                for i in range(21):
                    frame=self.sample(key,i/20)
                    self.assertIn("head",{l.name for l in frame.layers})
                    self.assertGreater(frame.bounds().height(),390)
                    for layer in frame.layers:
                        self.assertTrue(layer.transform.isInvertible(),(key,layer.name))
                        self.assertGreater(layer.opacity,0)
                        self.assertLessEqual(layer.opacity,1)
                self.behavior.tick(clip.duration+.01)
                self.assertIsNone(self.state["animation"])

    def test_greeting_feet_planted_hand_moves_and_is_clickable(self):
        for scale in (.25,.42,1.6):
            idle=self.scene.sample(.8,{},scale)
            waving=self.scene.sample(.8,{"animation":{"clip":"wave","t0":0}},scale)
            self.assertEqual([l.transform for l in idle.layers if l.name=="boot"],
                             [l.transform for l in waving.layers if l.name=="boot"])
            palm=next(l for l in waving.layers if l.name=="palm")
            pos=palm.transform.map(QPointF(171,442))
            self.assertEqual(waving.hit_region(pos),"body")
            self.assertLess(pos.y(),120+320*scale)

    def test_chin_clears_the_tie_and_stays_connected_to_neck(self):
        # Measure in collar coordinates so scale, sway and body lean cancel.
        for key in ("wave", "work", "yawn", "proud", "bow", "nod", "sleep", "inspect"):
            for step in range(21):
                with self.subTest(key=key, step=step):
                    layers = {layer.name: layer for layer in self.sample(key,step/20).layers}
                    jaw = layers["head"].transform.map(QPointF(223,301))
                    point = layers["neck"].transform.inverted()[0].map(jaw)
                    gap = 306 - point.y()  # top of the tie
                    self.assertLess(abs(point.x()-223), 10)
                    self.assertGreater(gap, 5)
                    self.assertLess(gap, 26)
                    if key == "wave":
                        self.assertGreater(gap, 12)

    def test_yawn_hands_follow_the_tilted_cheeks(self):
        for phase in (.26,.42,.59,.73):
            frame = self.sample("yawn",phase)
            head = next(l for l in frame.layers if l.name=="head")
            fists = [l for l in frame.layers if l.name=="rub"]
            self.assertEqual(len(fists),2)
            for fist, x in zip(fists,(180,266)):
                center = head.transform.inverted()[0].map(fist.transform.map(QPointF(170,444)))
                self.assertAlmostEqual(center.x(),x)
                self.assertLessEqual(abs(center.y()-263),3.01)
                self.assertEqual(frame.hit_region(fist.transform.map(QPointF(170,444))),"body")

    def test_seated_feet_clear_the_floor(self):
        for pose in ("work","sleep"):
            frame = self.sample(pose,.5)
            seat = next(l for l in frame.layers if l.name=="seat")
            legs = [l for l in frame.layers if l.name=="sittingLeg"]
            self.assertEqual(len(legs),2)
            self.assertNotIn("boot", [l.name for l in frame.layers])
            for leg in legs:
                self.assertLess(leg.transform.mapRect(leg.rect).bottom(),
                                seat.transform.mapRect(seat.rect).bottom())

    def test_automatic_sleep_yields_to_gift_then_drag(self):
        self.behavior.start_animation("sleep",0)
        self.assertTrue(self.behavior.play_interaction_pose("receive","happy",2,now=1))
        self.assertIsNone(self.state["animation"])
        self.assertIn("gift",{l.name for l in self.scene.sample(2,self.state,1).layers})
        self.behavior.on_drag_start(now=2)
        self.assertNotIn("gift",{l.name for l in self.scene.sample(2,self.state,1).layers})
        self.assertFalse(self.behavior.play_interaction_pose("receive","happy",2,now=2))

    def test_keyed_clips_start_and_end_in_neutral_pose(self):
        from pet.motion.timeline import BEATS
        for name,beat in BEATS.items():
            with self.subTest(name=name):
                self.assertEqual(beat.sample(0),beat.sample(1))
                for key in beat.keys:
                    self.assertEqual(beat.sample(key[0]),key[1:])

    def test_animation_preview_is_silent_and_no_card(self):
        for name in self.scene.animations:
            self.behavior.preview_animation(name,0)
            self.assertIsNone(self.behavior.bubbles.active)

    def test_focus_returns_after_drag(self):
        self.behavior.set_focus_quiet(True,0)
        self.behavior.on_press("head",1)
        self.behavior.on_drag_start(1.1)
        self.assertNotIn("tablet",{l.name for l in self.scene.sample(1.2,self.state,1).layers})
        self.behavior.on_drag_end(2)
        self.behavior.tick(3)
        self.assertIn("tablet",{l.name for l in self.scene.sample(3,self.state,1).layers})

    def test_press_during_preview_repeatedly(self):
        for i in range(100):
            self.behavior.preview_animation("wave",i)
            self.behavior.on_press("head",i+.1)
            self.behavior.on_drag_start(i+.2)
            self.behavior.on_drag_end(i+.3)
            self.behavior.tick(i+.75)
            for key in ("animation","dragging","pressed","reaction","petting"):
                self.assertFalse(self.state[key])

    def test_long_press_until_release(self):
        self.behavior.on_press("head",0)
        self.behavior.on_long_press("head",.7)
        self.behavior.tick(2)
        self.assertIn("closed",{l.name for l in self.scene.sample(2,self.state,1).layers})
        self.behavior.on_release(2.1)
        self.behavior.tick(8)
        self.assertIn("iris",{l.name for l in self.scene.sample(8,self.state,1).layers})

    def test_gaze_and_voice_are_independent(self):
        a=self.scene.sample(1,{},1)
        b=self.scene.sample(1,{"gaze":(1,0),"head_track":0,"voice_level":.7},1)
        def part(frame,key):
            return next(l.transform for l in frame.layers if l.name==key)
        self.assertEqual(part(a,"head"),part(b,"head"))
        self.assertNotEqual(part(a,"iris"),part(b,"iris"))
        self.assertIn("open",{l.name for l in b.layers})
        self.assertNotIn("open",{l.name for l in a.layers})


if __name__=="__main__":
    unittest.main()