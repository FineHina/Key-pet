"""Render deterministic idle samples with the same PetScene used by the window."""
import math
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor,QGuiApplication,QImage,QPainter
from pet.scene import BUBBLE_BAND, PetScene
from pet.idle_rig import ROOT, RATIO, SOLE, GROUND

OUT = ROOT/"idle"/"proofs"


def state_at(t):
    closure = max(min(1., max(0., min((t-s)*20,(s+.16-t)*16.25)))
                  for s in (1.8,4.74,4.99,8.5,11.65))
    state = {"closure":closure}
    if 2.2<t<6.2:
        u=(t-2.2)*math.pi/2
        state.update(gaze=(math.sin(u),-.62*math.sin(2*u)),head_track=.83*math.sin(u-.15))
    if 6.25<t<8.45:
        state.update(expression="smile",voice_level=.56*max(0,math.sin(13*t)))
    if 9.<t<11.3:
        state["reaction"]={"kind":"pat","t0":9.,"dur":2.3}
    return state


def sheet(scene, entries, height, *, portrait=False, clear=False):
    w=round(height*(1.15 if portrait else .74))
    scale=height/(222 if portrait else 602)
    image=QImage(w*len(entries),height,QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        painter.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        for i,(t,state) in enumerate(entries):
            painter.save()
            painter.translate(w*i,0)
            painter.setClipRect(QRectF(0,0,w,height))
            if not clear:
                painter.fillRect(0,0,w,height,QColor("#27243c" if i%2 else "#f5f1fa"))
            painter.translate(w/2-223*scale,-BUBBLE_BAND-(110*scale if portrait else 0))
            scene.paint(painter,t,state,scale)
            painter.restore()
    return image


def demo(scene):
    import imageio.v2 as io
    import numpy as np
    with io.get_writer(OUT/"idle.mp4", fps=30, codec="libx264", quality=9,macro_block_size=16) as video:
        for frame in range(360):
            t=frame/30
            img=QImage(768,768,QImage.Format_RGB888)
            img.fill(QColor("#f5f1fa"))
            with QPainter(img) as painter:
                painter.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
                painter.translate(384-223*1.25,10-BUBBLE_BAND)
                scene.paint(painter,t,state_at(t),1.25)
            video.append_data(np.frombuffer(img.constBits(),np.uint8).reshape(768,768,3).copy())


def main():
    app=QGuiApplication.instance() or QGuiApplication([])
    OUT.mkdir(exist_ok=True)
    scene=PetScene()
    scene.idle_v3=True
    examples=[(.6,{}),(3.25,state_at(3.25)),(7.2,{"expression":"smile"}),(10.,state_at(10.))]
    for h in (128,192,256,480):
        assert sheet(scene,examples,h).save(str(OUT/f"poses-{h}.png"))
    master=QImage(1152,1600,QImage.Format_ARGB32_Premultiplied)
    master.fill(Qt.transparent)
    with QPainter(master) as painter:
        painter.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        painter.translate(576-223/RATIO,GROUND-SOLE/RATIO-BUBBLE_BAND)
        scene.paint(painter,.5,{},1/RATIO)
    assert master.save(str(OUT/"idle.png"))
    eyelids=[(1.2,{"closure":v}) for v in (0,.28,.54,1)]
    assert sheet(scene,eyelids,288,portrait=True).save(str(OUT/"blink.png"))
    if "--video" in sys.argv:
        demo(scene)
    if scene.idle_error:
        raise ValueError(scene.idle_error)


if __name__=="__main__":
    main()
