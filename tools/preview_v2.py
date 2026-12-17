"""Headless contact sheets and a deterministic 20-second interaction reel."""
import os
from pathlib import Path
import sys
import math
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from PySide6.QtGui import QGuiApplication,QImage,QPainter,QColor,QFont,QFontDatabase
from PySide6.QtCore import QRectF,Qt
from pet.scene import PetScene,BUBBLE_BAND
from pet.expressions import LABELS
from pet.motion.director import Pose, ease

OUT=ROOT/"assets/previews"
OUT.mkdir(exist_ok=True)
app=QGuiApplication.instance() or QGuiApplication([])
font_id=QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
font_family=next(iter(QFontDatabase.applicationFontFamilies(font_id)), "Microsoft YaHei UI")
scene=PetScene()


def sheet(entries, name, cols, scale):
    w,h=round(446*scale),round(602*scale)+30
    image=QImage(w*cols,h*math.ceil(len(entries)/cols),QImage.Format_RGB32)
    image.fill(QColor("#f4f0f7"))
    with QPainter(image) as painter:
        painter.setFont(QFont(font_family,10))
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        for i,(label,t,state) in enumerate(entries):
            painter.save()
            painter.translate(i%cols*w,i//cols*h)
            dark = (i%cols+i//cols)%2
            painter.fillRect(QRectF(0,0,w,h),QColor("#303049" if dark else "#f4f0f7"))
            painter.translate(0,14-BUBBLE_BAND)
            scene.paint(painter,t,state,scale)
            painter.translate(0,BUBBLE_BAND-14)
            painter.setPen(QColor("#fff" if dark else "#582643"))
            painter.drawText(QRectF(0,h-34,w,27),Qt.AlignCenter,label)
            painter.restore()
    if not image.save(str(OUT/name)):
        raise OSError(name)


def face_sheet(entries, name, cols=4, scale=1.35):
    """Sample the live rig at portrait scale, including fringe and gaze clipping."""
    w, h = round(243*scale), round(210*scale)
    image = QImage(w*cols, h*math.ceil(len(entries)/cols), QImage.Format_RGB32)
    image.fill(QColor("#ebe7f1"))
    with QPainter(image) as painter:
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        for i, state in enumerate(entries):
            painter.save()
            painter.translate(i%cols*w, i//cols*h)
            painter.setClipRect(QRectF(0,0,w,h))
            painter.translate(w/2-223*scale, -123*scale-BUBBLE_BAND)
            scene.paint(painter, .1, state, scale)
            painter.restore()
    if not image.save(str(OUT/name)):
        raise OSError(name)


def trio(phases):
    """Render the three reference gestures with the same layers as the desktop."""
    frame = QImage(1344, 608, QImage.Format_RGB888)
    frame.fill(QColor("#fdfcfd"))
    with QPainter(frame) as painter:
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        for i, (key, phase) in enumerate(zip(("wave","work","yawn"), phases)):
            painter.save()
            painter.translate(448*i+1, 3-BUBBLE_BAND)
            state = {"animation":{"clip":key, "t0":0}}
            scene.paint(painter, scene.animations[key].duration*phase, state, 1.)
            painter.restore()
    return frame


def gesture_reel():
    import imageio.v2 as io
    import numpy as np
    with io.get_writer(OUT/"gestures-v24.mp4", fps=30, codec="libx264", quality=8) as stream:
        for i in range(180):
            t = i/30
            frame = trio(((t%3)/3, t/6, t/6))
            stream.append_data(np.frombuffer(frame.constBits(),np.uint8).reshape(608,1344,3).copy())


def demo(t):
    if t<4:
        phase = (t-(1.83 if t<3 else 3.66))/.16
        return {"closure":min(1., max(0.,min(phase*3.2, (1-phase)*2.6)))}
    if t<7:
        return {"gaze":(math.sin(t*2),-.7),"head_track":math.sin(t*2-.3)}
    if t<11:
        return {"expression":"blush","petting":7.1<t<10.7,"reaction":{"kind":"pat","dur":4,"t0":7}}
    if t<15:
        return {"dragging":True,"sway":7*math.sin((t-11)*4)}
    if t<15.45:
        return {"reaction":{"kind":"land","dur":.45,"t0":15}}
    if t<17.5:
        return {"animation":{"clip":"tie","t0":15.45}}
    return {"expression":"smile","animation":{"clip":"wave","t0":17.5}}


def reel():
    import imageio.v2 as io
    import numpy as np
    previous=transition=None
    with io.get_writer(OUT/"kei-v2.mp4",fps=30,codec="libx264",quality=8,macro_block_size=16) as stream:
        for i in range(600):
            t=i/30
            frame=QImage(640,640,QImage.Format_RGB888)
            frame.fill(QColor("#eeeafa"))
            with QPainter(frame) as painter:
                painter.setRenderHint(QPainter.SmoothPixmapTransform)
                u=max(0,min(1,(t-11)/4))
                painter.setPen(QColor("#622a50"))
                painter.setFont(QFont(font_family,12))
                label=next(text for end,text in ((4,"自然待机"),(7,"视线跟随"),(11,"摸头"),
                           (15,"提起"),(15.45,"落地"),(17.5,"整理领带"),(20,"挥手")) if t<end)
                painter.drawText(QRectF(0,593,640,36), Qt.AlignCenter,label)
                painter.translate(97+80*math.sin(u*2*math.pi),-93-41*math.sin(u*math.pi))
                state=demo(t)
                pose=Pose(t,state,scene.animations)
                if previous and previous.name!=pose.name:
                    transition = previous,t
                if transition and t-transition[1]<.16:
                    pose.ease_from(transition[0],(t-transition[1])/.16)
                previous=pose
                scene.sample(t,state,1,pose=pose).paint(painter)
                if 4<=t<15:
                    k=ease((t-6.6)/.4)
                    x=223+math.sin(t*2)*170*(1-k)
                    y=282-12*k
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(QColor("#d685ac" if t<7 else "#cf326f"))
                    painter.drawEllipse(QRectF(x-10,y-10,20,20))
                    painter.setBrush(QColor("white"))
                    painter.drawEllipse(QRectF(x-5,y-5,10,10))
            stream.append_data(np.frombuffer(frame.constBits(),np.uint8).reshape(640,640,3).copy())


if __name__=="__main__":
    if not trio((.46,.5,.54)).save(str(OUT/"trio-v24.png")):
        raise OSError("trio-v24.png")
    face_sheet([{"expression":kind} for kind in LABELS], "faces-v24.png")
    face_sheet([{}], "portrait-v24.png", 1, 2)
    face_sheet([{"closure":v, "gaze":(-.9,.6)} for v in (0,.35,.6,1)], "blink-v24.png")
    sheet([(label,1,{"expression":kind}) for kind,label in LABELS.items()],"expressions-v2.png",4,.65)
    sheet([(clip.label,clip.duration*(.37 if key in ("peek","doze","walk","halo") else .5),{"animation":{"clip":key,"t0":0}})
           for key,clip in scene.animations.clips.items()],"actions-v2.png",5,.52)
    sheet([("常态",.1,{}),("挥手",.8,{"animation":{"clip":"wave","t0":0}})],"pose-v2.png",2,.92)
    sheet([(clip.label,clip.duration*.5,{"animation":{"clip":key,"t0":0}})
           for key,clip in list(scene.animations.clips.items())[20:]],"beats-v2.png",5,.42)
    sheet([(scene.animations[k].label,scene.animations[k].duration*u,{"animation":{"clip":k,"t0":0}})
           for k,u in [("think",.4),("work",.5),("sleep",.6),("lift",.5),("wave",.56),("cake",.47),("pat",.39),("receive",.5)]],
          "qa-v24.png",4,.74)
    sheet([("常态",.1,{}),("挥手",.8,{"animation":{"clip":"wave","t0":0}}),
           ("热奶茶",1.6,{"animation":{"clip":"milk_tea_hot","t0":0}})],"look-v24.png",3,.90)
    sheet([("常态",.1,{}),("微笑",1,{"expression":"smile"}),("眨眼",1,{"blink":True}),
           ("观察",1,{"animation":{"clip":"inspect","t0":0}})],"size-v24.png",4,.44)
    sheet([(clip.label,clip.duration*(.37 if key in ("peek","doze","walk","halo") else .5),
           {"animation":{"clip":key,"t0":0}}) for key,clip in scene.animations.clips.items()],
          "small-actions-v24.png",8,.36)
    if "--video" in sys.argv:
        gesture_reel()
        reel()
