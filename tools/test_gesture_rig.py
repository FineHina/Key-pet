"""Exercise the V3.2 keys through the actual behavior controller and scene."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication
from pet.behaviors import Behaviors
from pet.bubbles import BubbleManager
from pet.character_renderer import BUBBLE_BAND, image_alpha
from pet.gesture_rig import KEYS
from pet.idle_rig import SOLE
from pet.scene import PetScene

app = QApplication.instance() or QApplication([])


def layers(frame):
    return {layer.name: layer for layer in frame.layers}


class GestureTests(unittest.TestCase):
    def setUp(self):
        self.scene = PetScene()
        self.scene.idle_v3 = True
        self.state = {}
        self.controller = Behaviors(self.state, BubbleManager(), clock=lambda: 0.,
                                    animation_clips=self.scene.animations.metadata)

    def at(self, t):
        return layers(self.scene.sample(t, self.state, .44))

    def clip(self, key, phase=.5, scale=1., **state):
        t = phase*self.scene.animations[key].duration
        return self.scene.sample(t, dict(state, animation={"clip": key, "t0": 0}), scale)

    def test_body_double_click_and_return(self):
        self.controller.on_double_click("body", now=0.)
        self.assertIn("delight", self.at(.4))
        self.controller.tick(1.3)
        self.assertIn("forelock", self.at(1.3))

    def test_waiting_delay(self):
        self.state["thinking"] = 0.
        self.assertIn("forelock", self.at(.3))
        self.assertIn("think", self.at(1.))
        self.state["thinking"] = None
        self.assertIn("forelock", self.at(1.1))

    def test_image_observation_and_release(self):
        ticket = object()
        self.assertTrue(self.controller.begin_observation(ticket, 0.))
        self.assertNotIn("inspect", self.at(.2))
        self.assertIn("inspect", self.at(1.))
        self.assertTrue(self.controller.finish_observation(ticket, 1.1))
        self.assertIn("forelock", self.at(2.))

    def test_eyes_do_not_displace_contacts(self):
        for key in KEYS:
            opened = layers(self.clip(key))
            blink = layers(self.clip(key, closure=1.))
            for name in ("head", "halo", key):
                self.assertEqual(opened[name].transform, blink[name].transform)
            self.assertNotIn("closed", opened)
            if key != "delight":
                self.assertEqual(blink["closed"].transform, blink["head"].transform)
            else:
                self.assertNotIn("closed", blink)

    def test_sole_and_lift(self):
        for key, spec in KEYS.items():
            for phase in (.42, .8):
                body = layers(self.clip(key, phase))[key]
                foot = body.transform.map(QPointF(spec.axis, spec.sole))
                if key == "delight" and phase < .6:
                    self.assertLess(foot.y(), BUBBLE_BAND + SOLE - 20)
                else:
                    self.assertAlmostEqual(foot.y(), BUBBLE_BAND + SOLE)

    def test_hit_regions_and_alpha(self):
        for key in KEYS:
            for h in (128, 192, 256, 602):
                s = h/602
                frame = self.clip(key, scale=s)
                parts = layers(frame)
                for name, point, region in (("halo", (140,240), "halo"),
                                             ("head", (600,360), "head"),
                                             (key, (560,790), "body")):
                    p = parts[name].transform.map(QPointF(*point))
                    self.assertEqual(frame.hit_region(p), region, (key, name, h))
                img = QImage(*self.scene.size_for(s), QImage.Format_ARGB32_Premultiplied)
                img.fill(Qt.transparent)
                with QPainter(img) as painter:
                    frame.paint(painter)
                a = image_alpha(img)
                self.assertFalse(a[0].any() or a[-1].any() or a[:,0].any() or a[:,-1].any())
                self.assertGreater(a.max(), 246)

    def test_opt_out_and_expression_priority(self):
        self.assertNotIn("delight", layers(self.clip("delight", expression="angry")))
        self.scene.idle_v3 = False
        for key in KEYS:
            self.assertIn("bangs", layers(self.clip(key)))

    def test_failure_is_isolated(self):
        with patch("pet.gesture_rig.layers_for", side_effect=ValueError("think.png")) as loader:
            with self.assertWarns(RuntimeWarning):
                self.assertIn("bangs", layers(self.clip("think")))
            self.clip("think")
            loader.assert_called_once()
        self.assertIn("inspect", layers(self.clip("inspect")))
        self.assertIn("forelock", self.at(1.))


if __name__ == "__main__":
    unittest.main()
