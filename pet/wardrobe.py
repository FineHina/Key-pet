"""Texture atlas layout for the illustrated rig. Coordinates are in 446 × 602 units."""
from math import ceil
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath
from .character_renderer import image_alpha


# Source crops overlap at the elbow and knee so the pieces can articulate.
# The hand types share a wrist anchor at (170, 430).
ATLAS = {
    "torso": ((108,32,426,536), (149,286,148,178)),
    "relaxed": ((847,66,180,495), (146,304,48,133)),
    "upper": ((847,66,180,321), (146,304,48,90)),
    "sleeve": ((847,287,180,274), (145,359,50,78)),
    "thigh": ((245,653,134,215), (171,432,40,57)),
    "boot": ((244,810,135,414), (171,474,40,96)),
    "hand": ((754,828,119,203), (157,432,25,36)),
    "grip": ((982,829,132,161), (154,428,32,30)),
}


# Ink is baked into the cached surfaces so small desktop sizes retain the
# silhouette, including around the gaps between locks of hair. Units are 2x.
INK = {
    "back": (3, "#50183e"), "bangs": (2, "#60254f"),
    "torso": (2, "#2f1832"), "relaxed": (2, "#391633"),
    "sleeve": (2, "#391633"), "upper": (2, "#391633"),
    "boot": (2, "#2a142a"), "thigh": (2, "#2a142a"),
    "grip": (2, "#732338"), "hand": (2, "#732338"),
}


def _ink_surface(sprite, box, radius, color):
    surface = QImage(sprite.width()+2*radius, sprite.height()+2*radius, sprite.format())
    surface.fill(Qt.transparent)
    with QPainter(surface) as pen:
        diagonal = round(radius*.707)
        for dx, dy in ((radius,0),(-radius,0),(0,radius),(0,-radius),
                       (diagonal,diagonal),(-diagonal,diagonal),
                       (diagonal,-diagonal),(-diagonal,-diagonal)):
            pen.drawImage(radius+dx, radius+dy, sprite)
        pen.setCompositionMode(QPainter.CompositionMode_SourceIn)
        pen.fillRect(surface.rect(), QColor(color))
        pen.setCompositionMode(QPainter.CompositionMode_SourceOver)
        pen.drawImage(radius, radius, sprite)
    pad = radius/2
    return surface, box.adjusted(-pad,-pad,pad,pad)


def load_illustrations(root):
    result = {}

    def png(name, size):
        image = QImage(str(root / name))
        if image.isNull() or not image.hasAlphaChannel() or image.size().toTuple()!=size:
            raise ValueError(f"请检查角色图集 {root / name}，需要带透明通道的 {size} PNG")
        return image.convertToFormat(QImage.Format_ARGB32_Premultiplied)

    def register(name, sprite, placement):
        box = QRectF(*placement)
        sprite = sprite.scaled(ceil(box.width()*2), ceil(box.height()*2),
                               Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        # Round the meeting surfaces at the pivot. The hit map is sampled
        # from the same joint surface used for painting.
        if name in ("upper","sleeve","thigh","boot"):
            radius = {"upper":19,"sleeve":19,"thigh":14,"boot":13}[name]
            top = name in ("sleeve","boot")
            cap = QPainterPath()
            cap.addRoundedRect(QRectF(0,0,box.width(),box.height()),radius,radius)
            cap.addRect(QRectF(0,radius if top else 0,box.width(),box.height()-radius))
            cap.setFillRule(Qt.WindingFill)
            cut = QImage(sprite.size(),sprite.format())
            cut.fill(Qt.transparent)
            with QPainter(cut) as painter:
                painter.setRenderHint(QPainter.Antialiasing)
                painter.scale(2,2)
                painter.setClipPath(cap)
                painter.drawImage(QRectF(0,0,box.width(),box.height()),sprite)
            sprite = cut
        if name in INK:
            sprite, box = _ink_surface(sprite, box, *INK[name])
        result[name] = sprite, image_alpha(sprite), box

    uniform = png("uniform.png",(1254,1254))
    for part,(source,placement) in ATLAS.items():
        register(part,uniform.copy(*source),placement)
    props = png("props.png",(1254,1254))
    register("tea",props.copy(158,30,314,575),(191,279,64,119))
    register("cake",props.copy(657,110,540,474),(175,322,96,84))
    register("gift",props.copy(88,716,465,467),(180,319,86,86))
    register("tablet",props.copy(650,750,566,380),(155,318,136,91))
    register("bangs",png("fringe.png",(1254,1254)).copy(50,65,1120,1115),(95,101,246,239))
    register("back",png("back.png",(1024,1536)).copy(0,80,1024,1414),(75,134,296,395))
    return result