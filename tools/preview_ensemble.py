"""V3.3 contact sheets and reel, rendered through the desktop scene."""
import os
from pathlib import Path
import sys
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter, QColor
from pet.art_poses import ROOT, WIDTH, HEIGHT, GROUND
from pet.ensemble import ART, sample
from pet.idle_rig import SOLE, RATIO
from pet.motion.director import Pose
from pet.scene import PetScene, BUBBLE_BAND
from tools.preview_gestures import save, row
from tools.preview_idle import sheet

OUT = ART/"proofs"
POSES = ART/"poses"
ORDER = ("idle","wave","delight","inspect","think","blush",
         "angry","yawn","relax","work","sleep","lift")
NEW = ("blush","angry","yawn","relax","sleep","lift")


def still(scene,key):
    if key=="idle":
        return QImage(str(ROOT/"poses/idle.png"))
    p = Pose(scene.animations[key].duration/2, {"animation":{"clip":key,"t0":0}},
             scene.animations)
    image = QImage(WIDTH,HEIGHT,QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        painter.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        painter.translate(WIDTH/2-223/RATIO,GROUND-SOLE/RATIO-BUBBLE_BAND)
        sample(key,1,p,1/RATIO,still=True).paint(painter)
    return image


def stack(rows, bg=None, gap=0):
    board = QImage(max(r.width() for r in rows),sum(r.height() for r in rows)+gap*(len(rows)-1),
                   QImage.Format_ARGB32_Premultiplied)
    board.fill(QColor(bg) if bg else Qt.transparent)
    with QPainter(board) as painter:
        y=0
        for r in rows:
            painter.drawImage((board.width()-r.width())//2,y,r)
            y+=r.height()+gap
    return board


def grid(frames,height,bg=None,cols=3):
    return stack([row(frames[i:i+cols],height,bg) for i in range(0,len(frames),cols)],bg)


def live(scene,key,phase,blink=0):
    if key=="idle":
        return phase*3,{"closure":blink}
    return scene.animations[key].duration*phase,{"animation":{"clip":key,"t0":0},
                                                 "closure":blink}


def proofs(scene):
    frames = {}
    for key in ORDER:
        frames[key]=still(scene,key)
        if key not in ("idle","delight","inspect","think"):
            save(frames[key],POSES/(key+".png"))
    new = [frames[key] for key in NEW]
    all_frames = list(frames.values())
    for bg,name in (("#ffffff","white"),("#252338","dark"),(None,"transparent")):
        save(grid(new,480,bg),OUT/(name+".png"))
    save(grid(all_frames,368,"#f7f5fb",4),OUT/"twelve.png")
    save(grid(new,HEIGHT),OUT/"hd.png")
    for h in (128,192,256):
        save(grid(all_frames,h,cols=4),OUT/f"size-{h}.png")
    reference = QImage(str(ROOT/"references/target.png")).scaledToHeight(456,Qt.SmoothTransformation)
    save(stack([reference,grid(new,456,"white")],"white"),OUT/"reference.png")
    rows=[]
    for keys in (NEW[:3],NEW[3:]):
        for enabled in (False,True):
            scene.idle_v3 = enabled
            rows.append(sheet(scene,[live(scene,k,.5) for k in keys],412))
    save(stack(rows,"#ffffff",5),OUT/"comparison.png")
    rows=[]
    for key,a,b in (("wave",.25,.4),("work",.44,.48),("yawn",.29,.36)):
        rows.append(sheet(scene,[live(scene,key,a),live(scene,key,b),live(scene,key,a,1)],442))
    save(stack(rows),OUT/"contacts.png")
    rows=[]
    for names in (("wave","blush","angry"),("lift","relax","work")):
        rows.append(sheet(scene,[live(scene,k,.48,1) for k in names],340))
    save(stack(rows),OUT/"blinks.png")
    rows = [sheet(scene,[live(scene,key,t) for t in (.16,.36,.59)],461)
            for key in ("relax","lift")]
    save(stack(rows),OUT/"legs.png")
    rows = [sheet(scene,[live(scene,key,t/scene.animations[key].duration)
                        for t in (.0,.082,.26,1.2)],362) for key in ("work","sleep")]
    save(stack(rows),OUT/"passing.png")


def video(scene):
    import imageio.v2 as io
    import numpy as np
    # Four groups. Keep the actual speed and allow the longest action to
    # complete. Short clips pause at idle between repetitions.
    with io.get_writer(OUT/"ensemble.mp4",fps=30,codec="libx264",quality=8,
                       macro_block_size=16) as stream:
        for group in (ORDER[:3],ORDER[3:6],("angry","yawn","lift"),("relax","work","sleep")):
            longest = max(3.,*(scene.animations[k].duration for k in group if k!="idle"))
            for i in range(round((longest+.6)*30)):
                now=i/30
                entries=[]
                for key in group:
                    elapsed=now-.25
                    duration=scene.animations[key].duration if key!="idle" else longest
                    if duration*2+.6 <= longest:
                        elapsed=(elapsed+.6)%(duration+.6)-.6
                    closure=float(any(abs(now-t)<.058 for t in (1.06,3.84,6.23,8.45)))
                    if 0<=elapsed<duration:
                        entries.append(live(scene,key,elapsed/duration,closure))
                    else:
                        entries.append((now,{}))
                frame=sheet(scene,entries,576).convertToFormat(QImage.Format_RGB888)
                data=np.frombuffer(frame.constBits(),np.uint8).reshape(576,frame.bytesPerLine())
                rgb=data[:,:frame.width()*3].reshape(576,frame.width(),3)
                stream.append_data(np.pad(rgb,((0,0),(1,1),(0,0)),mode="edge"))


if __name__=="__main__":
    app=QGuiApplication.instance() or QGuiApplication([])
    scene=PetScene()
    scene.idle_v3=True
    OUT.mkdir(exist_ok=True)
    POSES.mkdir(exist_ok=True)
    proofs(scene)
    if "--video" in sys.argv:
        video(scene)
    if scene.gesture_errors or scene.idle_error:
        raise ValueError((scene.gesture_errors,scene.idle_error))
