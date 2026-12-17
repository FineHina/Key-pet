"""Asset integrity and per-pixel input tests for the illustrated character."""
import os
import sys
from pathlib import Path
import unittest
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication
from pet.scene import PetScene

APP=QApplication.instance() or QApplication([])


class AlphaTests(unittest.TestCase):
    def test_cropped_images_have_visible_content(self):
        scene=PetScene()
        for name,(image,alpha,rect) in scene.parts.items():
            self.assertGreater(alpha.max(),30,name)
            self.assertEqual(alpha.shape,(image.height(),image.width()))
            self.assertGreaterEqual(image.width(),2*rect.width())

    def test_illustrated_parts_are_loaded_from_the_runtime_atlases(self):
        parts=PetScene().parts
        for name in ("bangs","back","torso","hand","boot","relaxed","tablet","cake","tea","gift"):
            with self.subTest(name=name):
                _,alpha,_=parts[name]
                self.assertEqual(alpha.min(),0)
                self.assertGreater(alpha.max(),230)

    def test_reading_hands_stay_on_the_tablet_edges(self):
        scene=PetScene()
        for t in (1.5,3,4.5):
            frame=scene.sample(t,{"focus_quiet":True},.44)
            parts=[layer for layer in frame.layers if layer.name=="hold"]
            self.assertEqual(len(parts),2)
            tablet=next(layer for layer in frame.layers if layer.name=="tablet")
            for hand in parts:
                x,y=tablet.transform.inverted()[0].map(hand.transform.map(hand.rect.center())).toTuple()
                self.assertTrue(155<x<185 or 261<x<291)
                self.assertTrue(318<y<409)

    def test_halo_and_holes(self):
        frame=PetScene().sample(1,{},1)
        ring=next(l for l in frame.layers if l.name=="halo")
        for x,y,region in ((171,72,"halo"),(189,69,None),(264,51,None)):
            self.assertEqual(frame.hit_region(ring.transform.map(QPointF(x,y))),region)

    def test_shadow_and_background_pass_through(self):
        frame=PetScene().sample(1,{},1)
        for point in [QPointF(223,684),QPointF(3,300),QPointF(20,5)]:
            self.assertIsNone(frame.hit_region(point))

    def test_both_boots_and_hands_are_clickable(self):
        frame=PetScene().sample(1,{},1)
        for name in ("boot","hand"):
            parts=[l for l in frame.layers if l.name==name]
            self.assertEqual(len(parts),2)
            for layer in parts:
                self.assertEqual(frame.hit_region(layer.transform.map(layer.rect.center())),"body")


if __name__=="__main__":
    unittest.main()