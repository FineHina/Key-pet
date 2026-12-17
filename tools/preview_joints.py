"""Side-by-side playback of the same deterministic desktop input."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

import numpy as np
from tools.preview_ensemble import (QGuiApplication, QImage, QPainter, QColor, PetScene,
                                    Qt, sheet, save, stack, BUBBLE_BAND)
from PySide6.QtGui import QFont, QFontDatabase
from pet.joint_rig import ART, AXES
from pet.character_renderer import image_alpha

OUT = ART/"proofs"
# Slow replay begins at these times, in seconds.
REPLAY = {"wave":.32,"work":.40,"yawn":.85,"relax":.63,"lift":.41}


def state(key,t,blink=False):
    return {"animation":{"clip":key,"t0":0.},
            "closure":float(blink and abs((t%3.1)-1.06)<.058)}


def compare(scene,key,t,slow=False):
    image = QImage(1280,720,QImage.Format_RGB888)
    image.fill(QColor("#201e34"))
    with QPainter(image) as p:
        p.setRenderHints(QPainter.SmoothPixmapTransform|QPainter.Antialiasing)
        def label(x,y,size,value,color="#fffaff"):
            font=QFont("Microsoft YaHei")
            font.setPixelSize(size)
            font.setBold(True)
            p.setFont(font)
            p.setPen(QColor(color))
            p.drawText(x,y,value)
        label(47,52,29,scene.animations[key].label)
        label(1005,50,22,"慢放   × 0.33" if slow else "原速   × 1")
        label(1181,50,21,f"{list(AXES).index(key)+1} / 5","#c0b8d5")
        for j,version in enumerate(("V3.3","V3.4")):
            scene.joints_v34=bool(j)
            x=32+616*j
            p.fillRect(x,82,600,594,QColor("#f7f4fc"))
            label(x+25,127,21,version,"#b91960" if j else "#59546c")
            p.save()
            p.translate(x+300-223*.973,78-BUBBLE_BAND)
            scene.paint(p,t,state(key,t,True),.973)
            p.restore()
        u=(t-REPLAY[key])/.7 if slow else t/scene.animations[key].duration
        p.fillRect(32,694,1216,4,QColor("#484460"))
        p.fillRect(32,694,round(1216*u),4,QColor("#ff629d"))
    return image


def audit(scene):
    # Difference between consecutive rendered RGB frames; exclude entrance,
    # exit and blink so both samples contain the same full gesture.
    lines=["动作,V3.3 峰值,V3.4 峰值,帧数"]
    for key in AXES:
        duration=scene.animations[key].duration
        peaks=[]
        for enabled in (False, True):
            scene.joints_v34=enabled
            prev=None
            delta=[]
            for i in range(12,round((duration-.4)*30)+1):
                t=i/30
                frame=sheet(scene,[(t,state(key,t))],256,clear=True)
                a=image_alpha(frame)
                if a[0].any() or a[-1].any() or a[:,0].any() or a[:,-1].any():
                    raise AssertionError((key,i,"clipped"))
                if a[116:163,85:105].min()<235:
                    raise AssertionError((key,i,"hole"))
                # Premultiplied colour includes the effect of clear boundaries.
                pixels=np.frombuffer(frame.constBits(),np.uint8).astype(np.int16)
                if prev is not None:
                    delta.append(np.abs(pixels-prev).mean())
                prev=pixels
            peaks.append(max(delta))
        lines.append(f"{key},{peaks[0]:.4f},{peaks[1]:.4f},{len(delta)+1}")
        print(lines[-1])
    (OUT/"audit.csv").write_text("\n".join(lines)+"\n",encoding="utf-8-sig")


def proofs(scene):
    scene.joints_v34=True
    for h in (128,192,256):
        entries=[(.8,state(k,.8)) for k in AXES]
        save(sheet(scene,entries,h,clear=True),OUT/f"size-{h}.png")
    rows=[]
    for key in AXES:
        start=REPLAY[key]
        entries=[(t,state(key,t,True)) for t in (start,start+.15,start+.30,start+.45)]
        rows.append(sheet(scene,entries,324))
    save(stack(rows),OUT/"steps.png")
    save(compare(scene,"wave",.476),OUT/"comparison.png")
    entries=[(.48,state(k,.48,True)) for k in AXES]
    save(sheet(scene,entries,336),OUT/"five.png")


def video(scene):
    import imageio.v2 as io
    with io.get_writer(OUT/"comparison.mp4",fps=30,codec="libx264",quality=8,
                       macro_block_size=16) as stream:
        for key,start in REPLAY.items():
            for slow,n in ((False,round(scene.animations[key].duration*30)),(True,63)):
                for i in range(n):
                    t=start+i/90 if slow else i/30
                    frame=compare(scene,key,t,slow)
                    data=np.frombuffer(frame.constBits(),np.uint8).reshape(720,1280,3)
                    stream.append_data(data.copy())


if __name__=="__main__":
    app=QGuiApplication.instance() or QGuiApplication([])
    for family in ("msyh","msyhbd"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{family}.ttc")
    OUT.mkdir(exist_ok=True)
    scene=PetScene()
    scene.idle_v3=True
    proofs(scene)
    audit(scene)
    if "--video" in sys.argv:
        video(scene)
    if scene.joint_errors or scene.gesture_errors or scene.idle_error:
        raise ValueError((scene.joint_errors,scene.gesture_errors,scene.idle_error))
