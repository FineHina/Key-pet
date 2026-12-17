"""Phase-one KEI key art. Independent of the live v2 motion rig and user state."""
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parents[1] / "assets" / "pet_v3"
WIDTH, HEIGHT = 1152, 1600
GROUND = 1570
# Original body origin X, bottom of shoe or cube (exclusive), uniform scale, halo axis.
PLACEMENT = {
    "idle": (-10, 1342, 1., 572),
    "wave": (-10, 1341, 1., 572),
    "work": (28, 1370, 1328 / 1357, 583),
}


def render_master(pose):
    x, sole, scale, axis = PLACEMENT[pose]
    art = QImage(str(ROOT / "parts" / (pose + ".png")))
    halo = QSvgRenderer(str(ROOT / "parts" / "halo.svg"))
    if not halo.isValid() or not art.hasAlphaChannel() or art.size().toTuple() != (1122, 1402):
        raise ValueError(pose)
    frame = QImage(WIDTH, HEIGHT, QImage.Format_ARGB32_Premultiplied)
    frame.fill(Qt.transparent)
    with QPainter(frame) as painter:
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        halo.render(painter, QRectF(axis - 209, 0, 418, 330.6))
        painter.translate(x, GROUND - scale * sole)
        painter.scale(scale, scale)
        painter.drawImage(0, 0, art)
    return frame


@lru_cache(maxsize=24)
def sprite(pose, height):
    """Read a registered pose at desktop resolution, using premultiplied alpha."""
    if pose not in PLACEMENT or not 1 <= height <= HEIGHT:
        raise ValueError((pose, height))
    art = QImage(str(ROOT / "poses" / (pose + ".png")))
    if art.size().toTuple() != (WIDTH, HEIGHT) or not art.hasAlphaChannel():
        raise ValueError(pose)
    return art.convertToFormat(QImage.Format_ARGB32_Premultiplied).scaledToHeight(
        height, Qt.SmoothTransformation)
