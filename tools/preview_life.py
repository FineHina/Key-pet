"""Render the same timed inputs in V3.4 and V3.5 at desktop scale."""
from math import sin, cos
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from tools.preview_idle import QGuiApplication,QImage,QPainter,Qt,QColor,PetScene,BUBBLE_BAND,sheet
from tools.preview_ensemble import stack
from PySide6.QtGui import QFont,QFontDatabase
from pet.life import ART, Inertia
from pet.character_renderer import image_alpha

OUT=ART/"proofs"
# scene, caption, seconds, replay start and speed
CLIPS=[
    ("idle","呼吸与视线跟随",5.,0.,1.),
    ("comb","整理头发",2.6,0.,1.),
    ("comb","指尖与鬓发",2.4,.42,.5),
    ("drag","横向拖拽与松手",3.6,0.,1.),
    ("drag","落地回弹",3.2,2.,.25),
    ("work","坐姿点按",3.,.52,1.),
    ("sleep","睡眠呼吸",5.8,.75,1.),
]


def samples(name,n=960):
    # Fixed-rate input samples. Replays can seek without advancing any physics.
    x,y,turn = Inertia(),Inertia(),Inertia()
    prev=0.
    for i in range(n):
        t=i/120
        state={}
        if name=="idle":
            gaze=.95*sin(1.53*t)
            state.update(gaze=(gaze,.25*cos(t*1.7)),head_track=gaze,
                         turn_lag=turn.step(1/120,12*(gaze-prev)))
            prev=gaze
        elif name=="drag":
            speed=sin(5.8*t) if t<2.25 else 0.
            state.update(drag_start=0.,drag_lag=x.step(1/120,speed*.98),
                         vertical_lag=y.step(1/120,.46*cos(4*t) if t<2.25 else 0.),
                         sway=6*speed,expression="embarrassed")
            if t<2.25:
                state["dragging"]=True
            else:
                state["released_at"]=2.25
                if t<2.5:
                    state["reaction"]={"kind":"land","t0":2.25,"dur":.25}
        else:
            state["animation"]={"clip":name,"t0":0.}
        state["closure"]=max(max(0.,min(1.,(t-b)*20,(b+.16-t)*16.25))
                             for b in (1.8,2.09,4.62))
        yield t,state


def compare(scene,index,t,state,u):
    name,title,_,_,rate=CLIPS[index]
    image=QImage(1280,720,QImage.Format_RGB888)
    image.fill(QColor("#202035"))
    with QPainter(image) as p:
        p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        def label(x,y,px,caption,color):
            font=QFont("Microsoft YaHei")
            font.setBold(True)
            font.setPixelSize(px)
            p.setFont(font)
            p.setPen(QColor(color))
            p.drawText(x,y,caption)
        label(37,53,28,title,"#fffaff")
        label(980,51,21,"原速   × 1" if rate==1 else f"慢放   × {rate}","#fffaff")
        label(1173,51,20,f"{index+1:02} / {len(CLIPS):02}","#c8bed6")
        for j in range(2):
            scene.life_v35=bool(j)
            x=32+616*j
            p.fillRect(x,82,600,594,QColor("#f6f3fc"))
            label(x+24,125,21,"V3.5" if j else "V3.4","#bd185d" if j else "#605b74")
            p.save()
            p.translate(x+300-223*.973,78-BUBBLE_BAND)
            scene.paint(p,t,state,.973)
            p.restore()
        p.fillRect(32,694,1216,4,QColor("#484460"))
        p.fillRect(32,694,round(1216*u),4,QColor("#ff629d"))
    return image


def proofs(scene,tracks):
    scene.life_v35=True
    examples=[tracks[name][round(t*120)] for name,t in
              [("idle",.5),("comb",.8),("comb",1.1),("drag",.88),("work",1.),("sleep",3.)]]
    for h in (128,192,256,336):
        assert sheet(scene,examples,h,clear=h!=336).save(str(OUT/f"size-{h}.png"))
    assert compare(scene,1,*tracks["comb"][132],1.1/2.6).save(str(OUT/"comparison.png"))
    steps=[sheet(scene,[tracks[key][round(t*120)] for t in times],320) for key,times in
           [("comb",(.04,.4,.8,1.11,2.16)),("drag",(.32,.83,2.29,2.44,2.87))]]
    assert stack(steps).save(str(OUT/"steps.png"))
    rows=["height,frames,sole_min,sole_max,edge_contacts"]
    for h in (128,192,256):
        soles=[]
        contacts=0
        for t,state in tracks["idle"][:600:4]:
            a=image_alpha(sheet(scene,[(t,state)],h,clear=True))
            soles.append(np.flatnonzero((a>32).any(axis=1))[-1])
            contacts+=int(any(edge.any() for edge in (a[:,0],a[:,-1],a[0],a[-1])))
        rows.append(f"{h},{len(soles)},{min(soles)},{max(soles)},{contacts}")
        assert min(soles)==max(soles) and not contacts
    (OUT/"audit.csv").write_text("\n".join(rows)+"\n",encoding="utf8")


def movie(scene,tracks):
    import imageio.v2 as io
    with io.get_writer(OUT/"comparison.mp4",fps=30,codec="libx264",quality=8,macro_block_size=16) as out:
        for k,(name,title,duration,start,speed) in enumerate(CLIPS):
            n=round(duration*30)
            for i in range(n):
                t,state=tracks[name][round(start*120+i*4*speed)]
                img=compare(scene,k,t,state,i/(n-1))
                out.append_data(np.frombuffer(img.constBits(),np.uint8).reshape(720,1280,3).copy())


if __name__=="__main__":
    app=QGuiApplication.instance() or QGuiApplication([])
    for family in ("msyh","msyhbd"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{family}.ttc")
    scene=PetScene()
    scene.idle_v3=True
    OUT.mkdir(exist_ok=True)
    tracks={name:list(samples(name)) for name in {c[0] for c in CLIPS}}
    proofs(scene,tracks)
    if "--video" in sys.argv:
        movie(scene,tracks)
    assert not (scene.idle_error or scene.gesture_errors or scene.joint_errors)
