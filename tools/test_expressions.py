"""Original-art grouping, source preservation and articulated Q-head tests."""
import hashlib
from pathlib import Path
import random
import sys
import tempfile
import unittest
import warnings

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication

from pet.expressions import Expressions, GROUPS, SOURCE_ROOT
from pet.scene import PetScene

APP = QApplication.instance() or QApplication([])
ROOT = Path(__file__).resolve().parents[1]


class ExpressionTests(unittest.TestCase):
    def test_exact_original_groups(self):
        self.assertEqual(GROUPS, {
            "default": (1, 2, 3, 4, 5), "smile": (7, 8, 9, 10), "happy": (14, 15),
            "embarrassed": (12,), "dark_angry": (23,), "angry": (24, 25),
            "blush": (26, 27, 28), "cry": (29, 30, 31),
        })
        self.assertEqual(sum(map(len, GROUPS.values())), 21)

    def test_original_selection_never_leaves_group(self):
        source = Expressions(rng=random.Random(7))
        for kind in GROUPS:
            allowed = set(source.paths(kind))
            for _ in range(12):
                path, error = source.choose(kind)
                self.assertIn(path, allowed)
                self.assertIsNone(error)
                self.assertEqual(path.parent, SOURCE_ROOT)
                self.assertFalse(source.image(path).isNull())

    def test_loading_does_not_modify_source_bytes(self):
        source = Expressions(rng=random.Random(1))
        path = source.paths("blush")[0]
        before = hashlib.sha256(path.read_bytes()).digest()
        image = source.image(path)
        self.assertEqual((image.width(), image.height()), (862, 862))
        self.assertTrue(image.hasAlphaChannel())
        self.assertEqual(before, hashlib.sha256(path.read_bytes()).digest())

    def test_missing_files_are_skipped_and_clear_error_is_returned(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Expressions(root=folder, rng=random.Random(1))
            Image.new("RGBA", (20, 30), (200, 100, 160, 255)).save(Path(folder) / "CH0335_spr_08.png")
            with warnings.catch_warnings(record=True):
                warnings.simplefilter("always")
                path, error = source.choose("smile")
                self.assertEqual(path.name, "CH0335_spr_08.png")
                self.assertIsNone(error)
                path, error = source.choose("cry")
                self.assertIsNone(path)
                self.assertIn("哭泣", error)

    def test_unknown_category_has_no_silent_fallback(self):
        with self.assertRaises(ValueError):
            Expressions().choose("invalid")

    def test_source_image_cache_is_bounded(self):
        source = Expressions()
        for kind in GROUPS:
            for path in source.paths(kind):
                source.image(path)
        self.assertLessEqual(len(source._images), 8)

    def test_expressions_and_blink_change_rendered_pixels(self):
        from PySide6.QtGui import QImage,QPainter
        from PySide6.QtCore import Qt
        scene = PetScene()
        def render(mood,blink=False):
            image=QImage(*scene.size_for(.44),QImage.Format_ARGB32_Premultiplied)
            image.fill(Qt.transparent)
            with QPainter(image) as painter:
                scene.paint(painter,1,{"expression":mood,"blink":blink},.44)
            face=image.copy(66,207,64,46)
            return hashlib.sha256(face.constBits()).digest()
        self.assertEqual(len({render(kind) for kind in GROUPS}),8)
        self.assertNotEqual(render("default"),render("default",True))

    def test_eyelid_clips_iris_without_squashing_or_following_gaze(self):
        scene = PetScene()

        def eyes(closure, gx):
            frame = scene.sample(.1, {"closure":closure, "gaze":(gx, .5), "head_track":0}, 1)
            return [layer for layer in frame.layers if layer.name == "iris"]

        opened = eyes(0, -1)
        partial = eyes(.5, -1)
        shifted = eyes(.5, 1)
        self.assertEqual([len(eye) for eye in (opened, partial, shifted)], [2, 2, 2])
        self.assertEqual(eyes(1, 0), [])
        for full, half, moved in zip(opened, partial, shifted):
            self.assertEqual(full.transform, half.transform)
            self.assertLess(half.clip.boundingRect().height(), full.clip.boundingRect().height())
            self.assertNotEqual(half.transform, moved.transform)
            before = half.transform.map(half.clip).boundingRect()
            after = moved.transform.map(moved.clip).boundingRect()
            self.assertAlmostEqual(before.left(), after.left())
            self.assertAlmostEqual(before.right(), after.right())

    def test_hit_testing_preserved_for_moving_head(self):
        scene=PetScene()
        for scale in (.25,.44,1.6):
            frame=scene.sample(.25,{"sway":5,"hop_t0":0,"hop_big":True},scale)
            for name,region in (("head","head"),("boot","body"),("halo","halo")):
                layer=next(l for l in frame.layers if l.name==name)
                point = QPointF(180,48) if name=="halo" else layer.rect.center()
                self.assertEqual(frame.hit_region(layer.transform.map(point)),region)


if __name__ == "__main__":
    unittest.main(verbosity=2)
