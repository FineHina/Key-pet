"""Export three static art proofs offscreen. No PetWindow or user profile is opened."""
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QGuiApplication, QImage, QColor, QPainter, QFont, QFontDatabase
from pet.art_poses import ROOT, PLACEMENT, render_master, sprite
from pet.scene import PetScene, BUBBLE_BAND

OUT = ROOT / "proofs"


def board(w, h, background=None):
    frame = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    frame.fill(QColor(background) if background else Qt.transparent)
    return frame


def save(frame, path):
    if not frame.save(str(path)):
        raise OSError(path)


def row(height, background=None):
    width = round(height*.78)
    frame = board(width*3, height, background)
    with QPainter(frame) as painter:
        for index, pose in enumerate(PLACEMENT):
            img = sprite(pose,height)
            painter.drawImage(index*width+(width-img.width())//2,0,img)
    return frame


def comparison(target=False):
    # No idle in the source sheet. Compare the two gestures with exact counterparts.
    width, height = 390, 490
    keys = ("wave","work") if target else tuple(PLACEMENT)
    frame = board(2*width, height*len(keys), "#ffffff")
    sheet = QImage(str(ROOT/"references"/"target.png"))
    scene = PetScene()
    phases = {"wave":.46,"work":.5}
    with QPainter(frame) as p:
        p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        font_id = QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
        families = QFontDatabase.applicationFontFamilies(font_id)
        p.setFont(QFont(families[0] if families else "Microsoft YaHei",11))
        for i,key in enumerate(keys):
            p.save()
            p.translate(0,i*height)
            p.setClipRect(QRectF(0,0,2*width,height))
            if target:
                area = QRectF(17 if key=="wave" else 626,0,638,819)
                p.drawImage(QRectF((width-350)/2,8,350,350*819/638),sheet,area)
            else:
                # Fit the visible 2.4 silhouette, including its halo and boot soles.
                state = {} if key=="idle" else {"animation":{"clip":key,"t0":0}}
                t = .1 if not state else scene.animations[key].duration*phases[key]
                scale = .827
                p.save()
                p.translate(width/2-223*scale,454-BUBBLE_BAND-570*scale)
                scene.paint(p,t,state,scale)
                p.restore()
            img = sprite(key,460)
            p.drawImage(width+(width-img.width())//2,2,img)
            p.setPen(QColor("#50364f"))
            for j,title in enumerate(("图 2 参考" if target else "2.4", "新版原画")):
                label = {"idle":"自然站立","wave":"挥手问候","work":"坐姿操作平板"}[key]
                p.drawText(QRectF(j*width,456,width,30),Qt.AlignCenter,title+"  /  "+label)
            p.restore()
    return frame


def expression_parts():
    # Proof the individual exports against a neutral matte, not the atlas source.
    frame = board(1536,1024,"#fff4f1")
    cells = (("eyes",0,0),("irises",768,0),("sclera-lashes",0,300),
             ("closed",768,300),("brows",0,580),("brows-focus",768,580),
             ("mouth-rest",60,800),("mouth-smile",204,800),("mouth-laugh",396,800),
             ("mouth-o",576,800),("blush",768,772))
    with QPainter(frame) as painter:
        for name, x, y in cells:
            part = QImage(str(ROOT/"parts"/(name+".png")))
            if not part.hasAlphaChannel():
                raise ValueError(name)
            painter.drawImage(x,y,part)
    return frame.scaledToWidth(900,Qt.SmoothTransformation)


def main():
    app = QGuiApplication.instance() or QGuiApplication([])
    OUT.mkdir(exist_ok=True)
    (ROOT/"poses").mkdir(exist_ok=True)
    sprite.cache_clear()
    for key in PLACEMENT:
        save(render_master(key),ROOT/"poses"/(key+".png"))
    for h in (128,192,256):
        save(row(h),OUT/f"size-{h}.png")
        directory = ROOT/"poses"/str(h)
        directory.mkdir(exist_ok=True)
        for key in PLACEMENT:
            save(sprite(key,h),directory/(key+".png"))
    for name,bg in (("white","#ffffff"),("dark","#1b1b2f"),("transparent",None)):
        save(row(576,bg),OUT/(name+".png"))
    save(row(1600),OUT/"hd.png")
    save(expression_parts(),OUT/"features.png")
    save(comparison(),OUT/"old-new.png")
    save(comparison(True),OUT/"target-new.png")


if __name__ == "__main__":
    main()
