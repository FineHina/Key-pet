"""One sampled character frame, shared by painting and pointer hit testing."""
from dataclasses import dataclass

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPainterPath, QTransform


PET_W, PET_H = 446, 602
BUBBLE_BAND = 120
RIGHT_MARGIN = 90
ALPHA_THRESHOLD = 10


def image_alpha(image: QImage) -> np.ndarray:
    alpha = image.convertToFormat(QImage.Format.Format_Alpha8)
    return np.frombuffer(alpha.constBits(), dtype=np.uint8).reshape(
        alpha.height(), alpha.bytesPerLine())[:, :alpha.width()].copy()


@dataclass(frozen=True)
class CharacterLayer:
    """A source image and its masks, all in the same pixel coordinates."""

    image: QImage
    alpha: np.ndarray
    transform: QTransform
    region: str = "body"
    opacity: float = 1.0
    rect: QRectF | None = None
    name: str = ""
    clip: QPainterPath | None = None  # in the same local coordinates as rect
    head_zone: QPainterPath | None = None  # painted head on a combined upper cel


@dataclass(frozen=True)
class CharacterFrame:
    """The renderer's snapshot of one pose in window coordinates.

    Image and mask buffers must stay valid and unchanged while this frame is held.
    """

    # Layers are ordered from back to front.
    layers: tuple[CharacterLayer, ...]
    target: QRectF
    detail_scale: float = 1.

    def paint(self, painter: QPainter):
        # Resolve the entire pose together. Independent bilinear sampling loses
        # thin lashes, hair and seams when a 2x atlas is reduced to tray size.
        dpr = painter.device().devicePixelRatioF()
        scale = self.target.width()/PET_W
        if scale*dpr >= .94*self.detail_scale or not self.layers or self.layers[0].rect is None:
            self._paint_layers(painter)
            return
        band = self.target.adjusted(-16*scale,-80*scale,16*scale,32*scale).toAlignedRect()
        width, height = round(band.width()*dpr),round(band.height()*dpr)
        factor = 3 if scale*dpr < .5 else 2
        buffer = QImage(width*factor,height*factor,QImage.Format_ARGB32_Premultiplied)
        buffer.fill(Qt.transparent)
        with QPainter(buffer) as sub:
            sub.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
            sub.scale(buffer.width()/band.width(),buffer.height()/band.height())
            sub.translate(-band.x(),-band.y())
            self._paint_layers(sub)
        painter.drawImage(QRectF(band),buffer.scaled(width,height,Qt.IgnoreAspectRatio,
                                                     Qt.SmoothTransformation))

    def _paint_layers(self, painter):
        for layer in self.layers:
            painter.save()
            painter.setWorldTransform(layer.transform, True)
            if layer.clip is not None:
                painter.setClipPath(layer.clip, Qt.IntersectClip)
            if layer.opacity < 1:
                painter.setOpacity(painter.opacity() * layer.opacity)
            painter.drawImage(layer.rect or self.target, layer.image)
            painter.restore()

    def hit_region(self, position: QPointF) -> str | None:
        for layer in reversed(self.layers):
            if not layer.region:
                continue
            inverse, ok = layer.transform.inverted()
            if not ok:
                continue
            point = inverse.map(QPointF(position))
            if layer.clip is not None and not layer.clip.contains(point):
                continue
            height, width = layer.alpha.shape
            rect = layer.rect or self.target
            x = (point.x() - rect.x()) * width / rect.width()
            y = (point.y() - rect.y()) * height / rect.height()
            if not (0 <= x < width and 0 <= y < height):
                continue
            row, column = int(y), int(x)
            if layer.alpha[row, column] * layer.opacity <= ALPHA_THRESHOLD:
                continue
            if layer.head_zone is not None and layer.head_zone.contains(point):
                return "head"
            return layer.region
        return None

    def bounds(self) -> QRectF:
        bounds = QRectF()
        for layer in self.layers:
            if layer.rect is not None:
                if layer.opacity > .1 and layer.name != "shadow":
                    bounds = bounds.united(layer.transform.mapRect(layer.rect))
                continue
            opaque = layer.alpha > ALPHA_THRESHOLD
            xs = np.flatnonzero(opaque.any(axis=0))
            if not len(xs):
                continue
            ys = np.flatnonzero(opaque.any(axis=1))
            height, width = layer.alpha.shape
            sx, sy = self.target.width() / width, self.target.height() / height
            rect = QRectF(self.target.x() + int(xs[0]) * sx,
                          self.target.y() + int(ys[0]) * sy,
                          (int(xs[-1]) - int(xs[0]) + 1) * sx,
                          (int(ys[-1]) - int(ys[0]) + 1) * sy)
            mapped = layer.transform.mapRect(rect)
            bounds = mapped if bounds.isNull() else bounds.united(mapped)
        return QRectF(self.target) if bounds.isNull() else bounds
