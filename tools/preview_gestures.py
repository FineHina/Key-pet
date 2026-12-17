"""V3.2 gesture proofs. All motion samples use the desktop pose dispatcher."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QGuiApplication, QImage, QPainter, QColor
from pet.scene import PetScene, BUBBLE_BAND
from pet.art_poses import WIDTH, HEIGHT, GROUND
from pet.gesture_rig import ART, KEYS, sample
from pet.idle_rig import SOLE, RATIO
from pet.motion.director import Pose

OUT = ART/"proofs"
POSES = ART/"poses"


def save(image, path):
    if not image.save(str(path)):
        raise OSError(path)


def keyframe(scene, key):
    frame = QImage(WIDTH,HEIGHT,QImage.Format_ARGB32_Premultiplied)
    frame.fill(Qt.transparent)
    state = {"animation":{"clip":key,"t0":0}}
    p = Pose(scene.animations[key].duration/2,state,scene.animations)
    with QPainter(frame) as painter:
        painter.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        painter.translate(WIDTH/2-223/RATIO,GROUND-SOLE/RATIO-BUBBLE_BAND)
        sample(key,1,p,1/RATIO,still=True).paint(painter)
    return frame


def row(images, height, bg=None):
    w = round(.756*height)
    frame = QImage(w*len(images),height,QImage.Format_ARGB32_Premultiplied)
    frame.fill(QColor(bg) if bg else Qt.transparent)
    with QPainter(frame) as painter:
        for i,image in enumerate(images):
            thumb = image.scaledToHeight(height,Qt.SmoothTransformation)
            painter.drawImage(i*w+(w-thumb.width())//2,0,thumb)
    return frame


def live(scene, key, t, phase):
    # Enter a clip at its natural speed. The longer clips have time for a blink.
    age = t-1.46
    closure = min(1.,max(0.,min(age*20,(.16-age)*16.25)))
    state = {"animation":{"clip":key,"t0":t-phase*scene.animations[key].duration},
             "closure":closure}
    return scene.sample(t,state,1.)


def compare(scene):
    frame = QImage(1248,1200,QImage.Format_RGB32)
    frame.fill(QColor("#f5f2fa"))
    with QPainter(frame) as painter:
        painter.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        for j in range(2):
            scene.idle_v3=bool(j)
            for i,key in enumerate(KEYS):
                painter.save()
                painter.translate(i*416-15,j*600-BUBBLE_BAND)
                live(scene,key,.8,.5).paint(painter)
                painter.restore()
    return frame


def video(scene):
    import imageio.v2 as io
    import numpy as np
    with io.get_writer(OUT/"gestures.mp4",fps=30,codec="libx264",quality=9,
                       macro_block_size=16) as stream:
        for i in range(225):
            t=i/30
            frame=QImage(1248,608,QImage.Format_RGB888)
            frame.fill(QColor("#f6f2fb"))
            with QPainter(frame) as painter:
                painter.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
                for j,key in enumerate(KEYS):
                    painter.save()
                    painter.translate(416*j,0)
                    painter.setClipRect(QRectF(0,0,416,608))
                    if j==1:
                        painter.fillRect(0,0,416,608,QColor("#252338"))
                    painter.translate(-15,3-BUBBLE_BAND)
                    duration = scene.animations[key].duration
                    age = t % (duration+.62)
                    if age<duration:
                        live(scene,key,age,age/duration).paint(painter)
                    else:
                        scene.paint(painter,age,{},1.)
                    painter.restore()
            stream.append_data(np.frombuffer(frame.constBits(),np.uint8).reshape(608,1248,3).copy())


def main():
    app=QGuiApplication.instance() or QGuiApplication([])
    for folder in (OUT,POSES):
        folder.mkdir(exist_ok=True)
    scene=PetScene()
    scene.idle_v3=True
    frames=[]
    for key in KEYS:
        frame=keyframe(scene,key)
        save(frame,POSES/(key+".png"))
        frames.append(frame)
    for h in (128,192,256):
        save(row(frames,h),OUT/f"size-{h}.png")
    for name,color in (("white","#ffffff"),("dark","#232238"),("transparent",None)):
        save(row(frames,560,color),OUT/(name+".png"))
    save(row(frames,HEIGHT),OUT/"hd.png")
    reference = QImage(str(ART.parent/"references"/"target.png"))
    if reference.isNull():
        raise ValueError("Missing V3 art reference")
    new = row(frames,560,"#ffffff")
    old = reference.scaledToHeight(560,Qt.SmoothTransformation)
    board = QImage(max(new.width(),old.width()),1120,QImage.Format_RGB32)
    board.fill(Qt.white)
    with QPainter(board) as painter:
        painter.drawImage((board.width()-old.width())//2,0,old)
        painter.drawImage((board.width()-new.width())//2,560,new)
    save(board,OUT/"reference.png")
    save(compare(scene),OUT/"comparison.png")
    if "--video" in sys.argv:
        video(scene)
    if scene.gesture_errors or scene.idle_error:
        raise ValueError((scene.gesture_errors,scene.idle_error))


if __name__=="__main__":
    main()
