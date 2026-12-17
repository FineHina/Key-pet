"""Desktop renderer review sheets and a silent 30 fps release reel."""
import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from tools.preview_idle import QGuiApplication,QImage,QPainter,Qt,QColor,PetScene,BUBBLE_BAND,sheet
from PySide6.QtGui import QFont,QFontDatabase
from PySide6.QtCore import QRect
from pet.faces import ART,TITLES
from pet.cels import travel

OUT=ART/"proofs"
DARK="#25233b"
PAPER="#fbf9ff"
PINK="#d61e66"
INK="#352641"


def text(p,x,y,w,h,value,size,color,center=False):
    f=QFont("Microsoft YaHei")
    f.setPixelSize(size)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(QRect(x,y,w,h),Qt.AlignVCenter|(Qt.AlignHCenter if center else Qt.AlignLeft),value)


def shot(s,key,u=.5):
    return (s.animations[key].duration*u,{"animation":{"clip":key,"t0":0}})


def gallery(s,portrait=False):
    keys=list(TITLES) if portrait else list(s.animations)
    cols=6 if portrait else 7
    w,h=(224,232) if portrait else (208,294)
    board=QImage(w*cols,h*math.ceil(len(keys)/cols)+88,QImage.Format_RGB32)
    board.fill(QColor(DARK))
    with QPainter(board) as p:
        text(p,25,0,800,88,"凯伊   /   角色表情" if portrait else "凯伊   /   动作工作台",30,PAPER)
        text(p,board.width()-210,0,200,88,f"KEI   4.0    ·    {len(keys)}",22,"#ffa6c9")
        for i,k in enumerate(keys):
            x,y=i%cols*w,88+i//cols*h
            shade=(i%cols+i//cols)%2
            p.fillRect(x,y,w,h,QColor("#322f4d" if shade else "#f5f1fb"))
            entry=(1.,{"face_override":k}) if portrait else shot(s,k,{"doze":.25,"cake":.4,
                "cheer":.33,"walk":.32,"clap":.34,"stretch_side":.36,"hug_knees":.32}.get(k,.5))
            img=sheet(s,[entry],180 if portrait else 246,portrait=portrait,clear=True)
            p.drawImage(x+(w-img.width())//2,y+6,img)
            name=TITLES[k] if portrait else s.animations[k].label
            text(p,x,y+h-44,w,40,f"{i+1:02}   {name}",16,PAPER if shade else INK,True)
        if not portrait:
            text(p,4*w,88+7*h,w*3,h,"KEI    /    4.0",28,"#ffc4db",True)
    assert board.save(str(OUT/("faces.png" if portrait else "actions.png")))


def proof(s):
    gallery(s,True)
    gallery(s)
    keys=("wave","cake","read","walk","desk_nap","clap")
    entries=[shot(s,k,.4 if k=="cake" else .32 if k=="walk" else .5) for k in keys]
    for h in (96,128,192,256,384,512):
        assert sheet(s,entries,h,clear=True).save(str(OUT/f"size-{h}.png"))
    assert sheet(s,entries,302).save(str(OUT/"lineup.png"))
    for dark in (False,True):
        img=sheet(s,entries,320,clear=True)
        bg=QImage(img.size(),QImage.Format_RGB32)
        bg.fill(QColor(DARK if dark else "#ffffff"))
        with QPainter(bg) as p:
            p.drawImage(0,0,img)
        assert bg.save(str(OUT/("dark.png" if dark else "white.png")))
    board=QImage(1200,700,QImage.Format_RGB32)
    board.fill(QColor(PAPER))
    with QPainter(board) as p:
        for j,title in enumerate(("3.5","4.0")):
            s.release_v4=bool(j)
            y=350*j
            text(p,24,y,140,350,"V"+title,28,PINK if j else INK)
            row=sheet(s,entries[1:4]+[shot(s,"salute")],344,clear=True)
            p.drawImage(146,y,row)
    assert board.save(str(OUT/"compare.png"))


SECTIONS=[
    ("眉眼与口型","表情切换  /  口型由模拟音量驱动",5.4,("smile","hopeful","puzzled","angry","cry","joyful")),
    ("举手与回应","挥手问候   ·   收到指令   ·   拍手庆祝",2.7,("wave","salute","clap")),
    ("坐下与起身","屈膝   /   落座   /   取出平板   /   点按",6.,("work",)),
    ("走路与转身","画面位置与脚步使用同一条时间曲线",5.2,("walk",)),
    ("小跑与回望","小跑   ·   转身回望",3.4,("jog","turnaround")),
    ("下午茶","吃蛋糕   ·   喝奶茶   ·   收下礼物",3.8,("cake","milk_tea_cold","receive")),
    ("休息时光","抱膝小憩   ·   趴桌午睡   ·   坐读故事",6.8,("hug_knees","desk_nap","story_time")),
    ("动作慢放","整理头发   ·   拿起平板   ·   落地缓冲      × 0.5",4.,("comb","work","lift")),
]


def video(s):
    import imageio.v2 as io
    with io.get_writer(OUT/"KEI-4.0.mp4",fps=30,codec="libx264",quality=8,macro_block_size=16) as out:
        for i,(title,subtitle,seconds,keys) in enumerate(SECTIONS):
            n=round(seconds*30)
            for j in range(n):
                t=j/30
                img=QImage(1280,720,QImage.Format_RGB888)
                img.fill(QColor(DARK))
                with QPainter(img) as p:
                    p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
                    text(p,37,0,420,78,title,28,PAPER)
                    text(p,324,0,715,78,subtitle,19,"#d7cfe8")
                    text(p,1082,0,190,78,f"KEI  4.0    {i+1:02} / 08",18,"#ffa1c5")
                    p.fillRect(26,78,1228,598,QColor(PAPER if i%2==0 else "#34304e"))
                    columns=len(keys)
                    if i==0:
                        columns=1
                        keys_now=(keys[min(5,int(t/.9))],)
                    else:
                        keys_now=keys
                    for m,k in enumerate(keys_now):
                        x=640+(m-(columns-1)/2)*1210/columns
                        scale=.97 if columns<=2 else .85
                        if i==0:
                            st={"face_override":k,"voice_level":max(0.,.66*math.sin(14*t)) if t<1.8 else 0.}
                            frame=t
                        else:
                            duration=s.animations[k].duration
                            frame=min(duration,max(0.,t-(seconds-duration)/2))
                            if i==7:
                                frame=t*.5+(.5 if k=="lift" else 0.)
                            st={"animation":{"clip":k,"t0":0.},"closure":float(abs((frame%3.1)-1.18)<.066)}
                            if k=="walk":
                                x+=812*scale*(travel(frame/duration)-.5)
                        p.save()
                        p.translate(x-223*scale,377-301*scale-BUBBLE_BAND)
                        s.paint(p,frame,st,scale)
                        p.restore()
                        if i==0:
                            text(p,94,281,242,120,TITLES[k],36,PINK,True)
                    p.fillRect(26,694,1228,4,QColor("#484460"))
                    p.fillRect(26,694,round(1228*j/(n-1)),4,QColor("#ff639e"))
                out.append_data(np.frombuffer(img.constBits(),np.uint8).reshape(720,1280,3).copy())


if __name__=="__main__":
    app=QGuiApplication.instance() or QGuiApplication([])
    for face in ("msyh","msyhbd"):
        QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{face}.ttc")
    scene=PetScene()
    scene.idle_v3=True
    OUT.mkdir(exist_ok=True)
    proof(scene)
    if "--video" in sys.argv:
        video(scene)
    assert not (scene.idle_error or scene.gesture_errors or scene.joint_errors or scene.release_errors)
