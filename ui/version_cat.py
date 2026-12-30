"""Face details in the native coordinates of the settings cat sprite."""
from math import hypot

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import (
    QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPixmap, QPolygonF, QTransform,
)


def paint_catchlight(painter: QPainter, x: float, y: float, radius: float) -> None:
    """One soft white reflection, in the coordinates of the pupil artwork."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(255, 255, 255, 232))
    painter.drawEllipse(QPointF(x, y), radius, radius)
    painter.restore()


def blink_amount(elapsed: float) -> float:
    """Close quickly, pause briefly, then ease the lids open."""
    if elapsed < -20:
        t = (elapsed + 20) / -85
    elif elapsed > 25:
        t = (elapsed - 25) / 135
    else:
        return 1.0
    t = min(t, 1.0)
    return 1 - t * t * (3 - 2 * t)


def _draw_nose(painter: QPainter) -> None:
    # Match the rounded triangle on the Home sprites at this head's tilt.
    painter.save()
    painter.translate(381, 360)
    painter.fillRect(-13, -13, 26, 26, QColor("#7c7c7c"))
    painter.rotate(19)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    nose = QPainterPath(QPointF(-11, -10))
    nose.lineTo(11, -10)
    nose.cubicTo(16.5, -10, 19, -4, 15, 0)
    nose.lineTo(4, 11)
    nose.quadTo(0, 15, -4, 11)
    nose.lineTo(-15, 0)
    nose.cubicTo(-19, -4, -16.5, -10, -11, -10)
    painter.fillPath(nose, QColor("#dddddd"))
    painter.restore()


class CatFace:
    def __init__(self, cat: QImage):
        # Both stars in the artwork are identical. Keep the rounded tips and
        # the original gradient, and clear their old positions on the sprite.
        star = QPainterPath()
        star.addPolygon(QPolygonF([
            QPointF(286, 278), QPointF(310, 256), QPointF(327, 256),
            QPointF(355, 276), QPointF(346, 319), QPointF(304, 322),
            QPointF(299, 318), QPointF(299, 302), QPointF(286, 291),
        ]))
        star.closeSubpath()
        self._pupil = QPixmap(70, 70)
        self._pupil.fill(Qt.GlobalColor.transparent)
        painter = QPainter(self._pupil)
        painter.translate(-286, -255)
        painter.setClipPath(star)
        painter.drawImage(0, 0, cat)
        paint_catchlight(painter, 327, 284, 4.5)
        painter.end()
        painter = QPainter(cat)
        painter.fillPath(star, QColor("#dddddd"))
        painter.fillPath(star.translated(152.5, 56.5), QColor("#dddddd"))
        _draw_nose(painter)
        painter.end()

        # Follow the asymmetric eye outlines. The surrounding fur shades
        # in opposite directions on the two sides of the face.
        left = QPainterPath(QPointF(227, 260))
        left.cubicTo(227, 222, 264, 197, 294, 198)
        left.cubicTo(340, 198, 375, 248, 374, 288)
        left.cubicTo(372, 347, 291, 342, 260, 317)
        left.cubicTo(240, 303, 227, 282, 227, 260)
        right = QPainterPath(QPointF(426, 335))
        right.cubicTo(426, 300, 474, 274, 509, 275)
        right.cubicTo(550, 275, 576, 311, 576, 344)
        right.cubicTo(576, 384, 550, 404, 510, 404)
        right.cubicTo(458, 404, 426, 369, 426, 335)
        self._eyes = (
            (QPointF(299, 266), left, self._fur(229, 244, 367, 288, "#656565", "#7b7b7b")),
            (QPointF(501, 340), right, self._fur(429, 320, 572, 359, "#7b7b7b", "#616161")),
        )
        self._midpoint = (self._eyes[0][0] + self._eyes[1][0]) / 2

    @staticmethod
    def _fur(x1, y1, x2, y2, start, end):
        gradient = QLinearGradient(x1, y1, x2, y2)
        gradient.setColorAt(0, QColor(start))
        gradient.setColorAt(1, QColor(end))
        return gradient

    def draw(self, painter: QPainter, target: QPointF, ms: int, duration: int) -> None:
        # The glint wraps at the loop boundary while both lids are shut.
        blink = max(blink_amount(ms), blink_amount(ms - duration), blink_amount(ms - 3200))
        # Use a single line of sight. A close glint crosses the two individual
        # eye centres at different times, making independent pupils diverge.
        direction = target - self._midpoint
        dx, dy = direction.x(), direction.y()
        dx /= 1 + abs(dx) / 620
        distance = hypot(dx, dy, 90)
        offset = QPointF(29 * dx / distance, 22 * dy / distance)
        for center, outline, fur in self._eyes:
            painter.save()
            painter.setClipPath(outline)
            painter.drawPixmap(center + offset - QPointF(34, 36), self._pupil)
            if blink:
                # The lids meet along a shallow arc tilted with the head.
                tilt = QTransform().translate(center.x(), center.y()).rotate(19)
                opening = (1 - blink) * 92
                lids = QPainterPath()
                for side in (-1, 1):
                    y = side * opening
                    lids.moveTo(-90, side * 115)
                    lids.lineTo(-90, y - 10)
                    lids.quadTo(0, y + 44, 90, y - 10)
                    lids.lineTo(90, side * 115)
                    lids.closeSubpath()
                painter.fillPath(tilt.map(lids), fur)
                if blink > .8:
                    lash = QPainterPath(QPointF(-72, 0))
                    lash.quadTo(0, 29, 72, 0)
                    lash.quadTo(0, 55, -72, 0)
                    painter.setOpacity((blink - .8) * 5)
                    painter.fillPath(tilt.map(lash), QColor("#dddddd"))
            painter.restore()
