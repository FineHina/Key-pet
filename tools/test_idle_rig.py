"""V3 idle registration, occlusion, interaction and compatibility."""
import os
from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication, QMenu
from pet import config
from pet.scene import PetScene
from pet.idle_rig import SOLE
from pet.character_renderer import BUBBLE_BAND, image_alpha

app = QApplication.instance() or QApplication([])


def part(frame, name):
    return next(layer for layer in frame.layers if layer.name==name)


class IdleTests(unittest.TestCase):
    def setUp(self):
        self.scene = PetScene()
        self.scene.idle_v3 = True

    def test_registered_limbs_and_hair(self):
        first = self.scene.sample(.6, {}, 1)
        later = self.scene.sample(2.8, {}, 1)
        for key in ("boot-l","boot-r","leg-l","leg-r"):
            self.assertEqual(part(first,key).transform,part(later,key).transform)
        for key in ("head","bow","fall-l","fall-r","hand-l","sleeve-r","upper-l","torso","halo"):
            self.assertNotEqual(part(first,key).transform,part(later,key).transform)
        self.assertNotEqual(part(first,"head").transform,part(first,"forelock").transform)
        self.assertNotEqual(part(first,"fall-l").transform,part(first,"fall-r").transform)
        self.assertAlmostEqual(part(first,"boot-l").transform.map(QPointF(460,1264)).y(),
                               BUBBLE_BAND+SOLE)

    def test_blink_occludes_without_distorting_iris(self):
        for gx in (-1.,0.,1.):
            state={"gaze":(gx,0),"head_track":0}
            opened=self.scene.sample(.8,state,1)
            half=self.scene.sample(.8,dict(state,closure=.43),1)
            closed=self.scene.sample(.8,dict(state,closure=1),1)
            self.assertEqual(part(opened,"iris").transform,part(half,"iris").transform)
            self.assertLess(part(half,"iris").clip.boundingRect().height(),
                            part(opened,"iris").clip.boundingRect().height())
            self.assertEqual(sum(l.name=="closed" for l in closed.layers),2)
            self.assertNotIn("iris",[l.name for l in closed.layers])

    def test_iris_tracks_without_dragging_mask_or_lashes(self):
        a,b=[self.scene.sample(1,{"gaze":(x,0),"head_track":0},.44) for x in (-1.,1.)]
        self.assertEqual(part(a,"liner-l").transform,part(b,"liner-l").transform)
        ia,ib=part(a,"iris"),part(b,"iris")
        self.assertNotEqual(ia.transform,ib.transform)
        self.assertAlmostEqual(ia.transform.map(ia.clip).boundingRect().left(),
                               ib.transform.map(ib.clip).boundingRect().left())

    def test_voice_and_smile(self):
        for state,mouth in [({},"rest"),({"voice_level":.2},"o"),({"voice_level":.6},"laugh"),
                            ({"expression":"smile"},"smile")]:
            self.assertIn("mouth-"+mouth,[l.name for l in self.scene.sample(0,state,1).layers])

    def test_pointer_and_render_at_actual_sizes(self):
        for h in (128,192,256,602):
            s=h/602
            frame=self.scene.sample(.8,{},s)
            for key,pt,region in (("head",(734,856),"head"),("torso",(575,509),"body"),
                                  ("halo",(140,240),"halo"),("halo",(240,316),None)):
                self.assertEqual(frame.hit_region(part(frame,key).transform.map(QPointF(*pt))),region)
            img=QImage(*self.scene.size_for(s),QImage.Format_ARGB32_Premultiplied)
            img.fill(Qt.transparent)
            with QPainter(img) as painter:
                frame.paint(painter)
            a=image_alpha(img)
            self.assertFalse(a[0].any() or a[-1].any() or a[:,0].any() or a[:,-1].any())
            self.assertGreater(a.max(),246)

    def test_missing_layer_falls_back_once(self):
        with patch("pet.idle_rig.load_idle",side_effect=ValueError("head.png")) as loader:
            with self.assertWarns(RuntimeWarning):
                frame=self.scene.sample(1,{},1)
            self.assertIn("bangs",[l.name for l in frame.layers])
            self.scene.sample(2,{},1)
            self.assertEqual(loader.call_count,1)

    def test_legacy_actions_and_return(self):
        # Keep coverage of the V3.5 fallback independently from the new atlas.
        self.scene.release_v4=False
        for key in ("cake","receive","walk","fold","music","read"):
            t=self.scene.animations[key].duration/2
            frame=self.scene.sample(t,{"animation":{"clip":key,"t0":0}},.42)
            self.assertIn("bangs",[l.name for l in frame.layers])
        self.assertIn("forelock",[l.name for l in self.scene.sample(8,{},.42).layers])

    def test_menu_roundtrip_with_temporary_settings(self):
        from pet.window import PetWindow
        with TemporaryDirectory() as tmp, patch.object(config,"PATH",str(Path(tmp)/"prefs.json")), \
                patch("pet.window.QSystemTrayIcon.show"):
            config.save({"scale":.5,"mute":True,"wander":True})
            pet=PetWindow(enable_assistant=False)
            try:
                menu=QMenu()
                pet._display_menu(menu)
                item=next(action for action in menu.actions() if "新版待机与姿势" in action.text())
                self.assertTrue(item.isChecked())
                for expected in (False,True):
                    item.trigger()
                    self.assertEqual(pet.scene.idle_v3,expected)
                    self.assertEqual(config.load()["idle_v3"],expected)
                    self.assertTrue(config.load()["wander"])
                    self.assertEqual(config.load()["scale"],.5)
            finally:
                pet._frame.stop()
                pet._hit.stop()
                pet.tray.hide()
                pet.hide()
                pet.deleteLater()
