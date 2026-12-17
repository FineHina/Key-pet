"""Release contract across the studio, presets, travel and timed interruptions."""
import os
from pathlib import Path
import sys
import random
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QRect,QPointF
from PySide6.QtWidgets import QApplication
from pet import faces,config
from pet.cels import corridor,travel
from pet.behaviors import Behaviors
from pet.bubbles import BubbleManager
from pet.scene import PetScene
from pet.character_renderer import image_alpha
from tools.preview_idle import sheet

app=QApplication.instance() or QApplication([])


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.scene=PetScene()
        self.scene.idle_v3=True

    def frame(self,k,u=.5,**state):
        t=u*self.scene.animations[k].duration
        return self.scene.sample(t,dict(animation={"clip":k,"t0":0.},**state),.45)

    def names(self,k,u=.5,**state):
        return [l.name for l in self.frame(k,u,**state).layers]

    def test_complete_roster(self):
        self.assertEqual(len(self.scene.animations),53)
        for key in self.scene.animations:
            for phase in (0,.075,.22,.48,.72,.91,1.):
                names=self.names(key,phase)
                self.assertNotIn("bangs",names,(key,phase))
                self.assertEqual(names.count("halo"),1)
        self.assertFalse(self.scene.release_errors or self.scene.joint_errors or self.scene.gesture_errors)

    def test_distinct_expressions(self):
        self.assertEqual(set(faces.TITLES),set(faces.MOODS))
        images=set()
        for key in faces.TITLES:
            image=sheet(self.scene,[(.6,{"face_override":key})],192,portrait=True)
            images.add(bytes(image.constBits()))
        self.assertEqual(len(images),24)

    def test_lips_keep_the_action(self):
        for key in faces.CONTACTS:
            a=self.names(key,voice_level=.63)
            self.assertIn(key,a)
            self.assertIn("face-skin",a)
            self.assertNotIn("face-skin",self.names(key,voice_level=0))
            self.assertIn(key,self.names(key,face_override="surprise",expression="surprise"))
        self.assertIn("face-tear",self.names("wave",face_override="cry"))
        self.assertIn("closed",self.names("wave",face_override="cry"))

    def test_seat_sequence_and_return(self):
        for t,key in ((0.,"forelock"),(.08,"bend"),(.19,"sit"),(.31,"tablet"),(.48,"work")):
            for u in (t/6.,1-t/6.):
                self.assertIn(key,self.names("work",u))

    def test_prop_contacts(self):
        for k,part in (("milk_tea_cold","tea"),("cake","cake"),("receive","gift"),
                       ("read","book"),("notice","notice"),("music","note")):
            self.assertIn(part,self.names(k))
            self.assertNotIn(part,self.names(k,0.))
        for k in ("milk_tea_hot","milk_tea_cold"):
            parts={l.name:l for l in self.frame(k).layers}
            point=parts["tea"].transform.map(QPointF(200.,8.))
            lip=parts["mouth-o"].transform.map(parts["mouth-o"].rect.center())
            self.assertLess((point-lip).manhattanLength(),1.)

    def test_travel_curve_and_work_areas(self):
        values=[travel(i/100) for i in range(101)]
        self.assertEqual(values[:8],[0.]*8)
        self.assertEqual(values[-8:],[1.]*8)
        self.assertTrue(all(a<=b for a,b in zip(values,values[1:])))
        a,b,c=QRect(-1200,0,1200,900),QRect(0,0,1500,900),QRect(1600,0,900,900)
        self.assertEqual(corridor((a,b,c),25,120,180,300),(-1200,1320))
        self.assertEqual(corridor((b,c),25,120,180,300),(0,1320))
        self.assertIsNone(corridor((a,b),25,820,180,300))
        self.assertIn("back",self.names("turnaround"))

    def test_walk_mirror_and_turn_on_same_baseline(self):
        for k in ("walk","jog"):
            for direction in (-1,1):
                for i in range(1,30):
                    frame=self.frame(k,i/30,direction=direction)
                    layer=frame.layers[-1]
                    self.assertEqual(layer.transform.m11()>0,direction==1)
                    self.assertGreaterEqual(layer.transform.mapRect(layer.rect).left(),0.)
                    self.assertLessEqual(layer.transform.mapRect(layer.rect).right(),frame.target.right())

    def test_drag_interrupt(self):
        st={"natural_idle":True}
        actor=Behaviors(st,BubbleManager(),clock=lambda:0.,rng=random.Random(43),
                        animation_clips=self.scene.animations.metadata)
        for key in ("work","stretch","story_time","cake","jog"):
            actor.preview_animation(key,0.)
            actor.on_drag_start(.32)
            self.assertIn("lift",[l.name for l in self.scene.sample(.33,st,.42).layers])
            actor.on_drag_end(.39)
            actor.tick(1.2)
            self.assertIsNone(st["animation"])
            self.assertIn("forelock",[l.name for l in self.scene.sample(1.2,st,.42).layers])

    def test_saver_is_optional(self):
        with TemporaryDirectory() as tmp,patch.object(config,"PATH",str(Path(tmp)/"p.json")):
            config.save({"x":172,"unused":"legacy","idle_v3":True})
            self.assertFalse(config.load()["battery_saver"])
            config.save({"battery_saver":True})
            self.assertEqual(config.load()["unused"],"legacy")
            self.assertEqual(config.load()["x"],172)

    def test_missing_one_asset_does_not_poison_others(self):
        from pet import cels
        with patch.object(cels,"asset",side_effect=ValueError("walk")):
            with self.assertWarns(RuntimeWarning):
                self.names("walk")
        self.assertTrue(self.scene.release_errors)
        self.assertIn("gift",self.names("receive"))


if __name__=="__main__":
    unittest.main()
