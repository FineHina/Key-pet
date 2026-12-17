"""V3.3 stage programming, registration, real controller events and opt-out."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication

from pet.behaviors import Behaviors
from pet.bubbles import BubbleManager
from pet.character_renderer import image_alpha, BUBBLE_BAND
from pet.ensemble import POSES, BLINK
from pet.idle_rig import SOLE
from pet.scene import PetScene
from tools.preview_idle import sheet
from tools.preview_ensemble import live, ORDER

app = QApplication.instance() or QApplication([])


def parts(frame):
    return {layer.name:layer for layer in frame.layers}


class EnsembleTests(unittest.TestCase):
    def setUp(self):
        self.scene = PetScene()
        self.scene.idle_v3 = True
        self.state = {}
        self.actor = Behaviors(self.state,BubbleManager(),clock=lambda:0.,
                               animation_clips=self.scene.animations.metadata)

    def frame(self,key,u=.5,blink=0):
        return self.scene.sample(*live(self.scene,key,u,blink), .44)

    def at(self,t):
        self.actor.tick(t)
        return parts(self.scene.sample(t,self.state,.44))

    def test_actions_and_idle_return(self):
        for key in ORDER[1:]:
            with self.subTest(key=key):
                self.actor.preview_animation(key,0.)
                duration=self.scene.animations[key].duration
                self.assertIn(key,self.at(duration*.5))
                self.assertIn("forelock",self.at(duration+.01))
        self.assertFalse(self.scene.gesture_errors)

    def test_explicit_preview_supersedes_a_recent_click(self):
        self.actor.on_click("body",0.)
        self.actor.preview_animation("wave",.1)
        self.assertIn("wave",self.at(.9))
        self.assertIn("forelock",self.at(2.1))

    def test_passing_frames_and_seat(self):
        # Keep coverage of the V3.5 fallback independently from the new atlas.
        self.scene.release_v4=False
        for key in ("work","sleep"):
            duration=self.scene.animations[key].duration
            for t,name in ((0,"forelock"),(.08,"prepare"),(.24,"relax"),(.8,key)):
                for u in (t/duration,1-t/duration):
                    self.assertIn(name,parts(self.frame(key,u)))
        self.assertIn("prepare",parts(self.frame("delight",.075)))

    def test_independent_contacts_and_blink(self):
        for key in BLINK:
            opened=parts(self.frame(key))
            shut=parts(self.frame(key,blink=1))
            self.assertNotIn("closed",opened)
            self.assertEqual(shut["closed"].transform,opened[key].transform)
            self.assertEqual(shut["halo"].transform,opened["halo"].transform)
        # Original discrete cels are still required for the local fallback.
        self.scene.joints_v34 = False
        for key,mark,a,b in (("work","tap",.09,.22),("wave","palm",.25,.4),
                              ("yawn","rub",.36,.5)):
            self.assertIn(mark,parts(self.frame(key,a)))
            self.assertNotIn(mark,parts(self.frame(key,b)))

    def test_legacy_leg_changes_and_hand_pass(self):
        self.scene.joints_v34 = False
        self.assertIn("middle",parts(self.frame("wave",.5)))
        self.assertIn("kick",parts(self.frame("lift",.36)))
        self.assertIn("swing",parts(self.frame("relax",.36)))
        self.assertIn("base",parts(self.frame("relax",.16)))
        self.assertNotIn("kick",parts(self.frame("lift",.16)))

    def test_hit_zones_and_planted_baseline(self):
        for key,spec in POSES.items():
            if key=="prepare":
                continue
            for phase in (.28,.62):
                frame=self.frame(key,phase)
                layers=parts(frame)
                for name,x,y,expected in (("halo",140,240,"halo"),(key,570,235,"head"),
                                          (key,574,780,"body")):
                    pos=layers[name].transform.map(QPointF(x,y))
                    self.assertEqual(frame.hit_region(pos),expected,(key,name))
                if key!="lift":
                    foot=(layers.get("base") or layers["swing"]).transform.map(QPointF(spec.axis,spec.sole))
                    self.assertAlmostEqual(foot.y(),BUBBLE_BAND+SOLE*.44)

    def test_scales_and_clearance(self):
        for key in ORDER:
            for height in (128,192,256):
                for i in range(11):
                    state=live(self.scene,key,i/10,i%2)
                    a=image_alpha(sheet(self.scene,[state],height,clear=True))
                    self.assertFalse(a[0].any() or a[-1].any() or a[:,0].any() or a[:,-1].any(),
                                     (key,height,i))
                    self.assertGreater(a[height*45//100:height*63//100,
                                         a.shape[1]*45//100:a.shape[1]*55//100].min(),235)

    def test_hold_and_repeat_press(self):
        self.actor.on_press("head",0.)
        self.actor.on_long_press("head",.7)
        self.assertIn("blush",self.at(.95))
        self.actor.on_release(1.)
        for i in range(3):
            self.actor.on_press("body",1.1+i*.16)
            self.actor.on_release(1.14+i*.16)
        self.assertIn("angry",self.at(1.61))
        self.assertIn("forelock",self.at(8.))

    def test_drag_overrides_focus_then_lands(self):
        self.state.update(focus_weight=1.,focus_quiet=True)
        self.assertIn("work",self.at(.1))
        self.actor.on_drag_start(.2)
        self.assertIn("lift",self.at(.21))
        for sign in (-1,1):
            self.state["sway"]=sign*8
            a=image_alpha(sheet(self.scene,[(.5,self.state)],602,clear=True))
            self.assertFalse(a[0].any() or a[:,0].any() or a[:,-1].any())
        self.actor.on_drag_end(.7)
        self.assertIn("lift",self.at(.76))
        self.assertIn("prepare",self.at(.90))
        self.assertIn("work",self.at(1.1))

    def test_rest_and_no_conflict_with_cry(self):
        self.actor.play_interaction_pose("relax","default",8.,0.)
        self.assertIn("relax",self.at(2.))
        self.assertIn("forelock",self.at(8.1))
        self.actor.play_interaction_pose("relax","cry",.85,9.)
        self.assertNotIn("relax",self.at(9.48))

    def test_missing_cel_and_user_switch(self):
        with patch("pet.ensemble.layers_for",side_effect=ValueError("wave.png")) as loader:
            with self.assertWarns(RuntimeWarning):
                self.assertIn("bangs",parts(self.frame("wave")))
            self.frame("wave")
            loader.assert_called_once()
        self.assertIn("yawn",parts(self.frame("yawn")))
        self.scene.idle_v3=False
        for key in ORDER:
            self.assertIn("bangs",parts(self.frame(key)))


if __name__ == "__main__":
    unittest.main()
