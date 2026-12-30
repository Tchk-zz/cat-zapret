"""Dark settings footer. Layout coordinates refer to the 1240px window."""
from __future__ import annotations

from math import atan, ceil, degrees

from PyQt6.QtCore import QPointF, QRectF, Qt, QVariantAnimation
from PyQt6.QtGui import (
    QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter,
    QPainterPath, QPen, QPixmap,
)
from PyQt6.QtWidgets import QFrame

from .fonts import UNBOUNDED_FAMILY
from .paths import asset_path
from .version_cat import CatFace


_WIDTH, _HEIGHT = 1240, 290
_CAT_SCALE = 0.466
_COLUMNS = (500, 735, 966)
_CREST, _TROUGH = 189, 281


def _font(size: int, bold: bool = False) -> QFont:
    font = QFont(UNBOUNDED_FAMILY)
    font.setPixelSize(size)
    font.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


def _yarn_mask(cat: QImage) -> QImage:
    """Isolate the grey windings and loose yarn, excluding both paws."""
    strip = cat.copy(0, 300, 548, 270)
    mask = strip.createMaskFromColor(QColor("#6b6b6b").rgb(), Qt.MaskMode.MaskInColor)
    result = QImage(strip.size(), QImage.Format.Format_ARGB32_Premultiplied)
    result.fill(Qt.GlobalColor.transparent)
    area = QPainterPath()
    area.addEllipse(QRectF(85, 11, 254, 254))
    paw = QPainterPath()
    paw.moveTo(80, 0)
    paw.lineTo(211, 0)
    paw.cubicTo(216, 39, 170, 23, 158, 62)
    paw.lineTo(80, 69)
    paw.closeSubpath()
    bridge = QPainterPath()
    bridge.moveTo(329, 110)
    bridge.cubicTo(380, 222, 464, 220, 540, 216)
    bridge.lineTo(553, 246)
    bridge.lineTo(329, 246)
    bridge.closeSubpath()
    painter = QPainter(result)
    painter.fillPath(area.subtracted(paw).united(bridge), Qt.GlobalColor.white)
    painter.end()
    result.setAlphaChannel(mask.convertToFormat(QImage.Format.Format_Grayscale8))
    return result


class _VersionsArt(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("darkSettingsVersions")
        self._title = ""
        self._captions = ()
        self._versions = ("—",) * 3
        self._heading = _font(26, bold=True)
        self._label = _font(17)
        self._number = _font(21, bold=True)

        # The supplied sheet has the wave above the cat. Keep the original
        # yarn up to the right paw, then continue with a smooth editable path.
        sheet = QImage(asset_path("dark_versions.png"))
        self._wave = QPixmap.fromImage(sheet.copy(3, 116, 2301, 399))
        cat = sheet.copy(0, 620, 711, 570)
        cut = QPainter(cat)
        cut.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        cut.fillRect(648, 460, 63, 110, Qt.GlobalColor.transparent)
        cut.end()
        self._mask = _yarn_mask(cat)
        self._face = CatFace(cat)
        self._cat = QPixmap.fromImage(cat)
        app, zapret, telegram = _COLUMNS
        self._thread = QPainterPath(QPointF(300, 244))
        self._thread.cubicTo(387, 251, 397, _TROUGH, app, _TROUGH)
        self._thread.cubicTo(604, _TROUGH, 631, _CREST, zapret, _CREST)
        self._thread.cubicTo(839, _CREST, 862, _TROUGH, telegram, _TROUGH)
        self._thread.cubicTo(1070, _TROUGH, 1084, 192, 1150, 192)
        self._thread.cubicTo(1190, 192, 1213, 210, 1242, 228)

        self._light = QVariantAnimation(self)
        # A single highlight travels from the ball to the edge of the wave.
        self._light.setStartValue(-55.0)
        self._light.setEndValue(_WIDTH + 55.0)
        self._light.setDuration(7200)
        self._light.setLoopCount(-1)
        self._light.valueChanged.connect(lambda _: self.update())

    def fit_width(self, width: int) -> None:
        self.setMinimumHeight(ceil(width * _HEIGHT / _WIDTH))

    def set_captions(self, title, captions) -> None:
        self._title, self._captions = title, captions
        self._refresh_text()

    def set_versions(self, versions) -> None:
        self._versions = tuple(value or "—" for value in versions)
        self._refresh_text()

    def _refresh_text(self) -> None:
        self.setAccessibleName(self._title)
        self.setAccessibleDescription(", ".join(
            f"{name} {value}" for name, value in zip(self._captions, self._versions)
        ))
        self.update()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self._light.start()
        self._light.setCurrentTime(800)  # Start with open eyes on the ball.

    def hideEvent(self, event):  # noqa: N802
        self._light.stop()
        super().hideEvent(event)

    def _gaze_target(self, x: float) -> QPointF:
        # The short strand under the paw belongs to the sprite. From there,
        # find the point on the curved strand at the highlight's actual x.
        x = max(50, min(x, _WIDTH))
        if x < 300:
            t = min(1.0, max(0.0, (x - 130) / 85))
            y = 201 + 43 * t * t * (3 - 2 * t)
        else:
            low, high = 0.0, 1.0
            for _ in range(12):
                mid = (low + high) / 2
                point = self._thread.pointAtPercent(mid)
                if point.x() < x:
                    low = mid
                else:
                    high = mid
            y = point.y()
        return QPointF(x / _CAT_SCALE, (y - 2) / _CAT_SCALE)

    def _draw_yarn(self, painter: QPainter) -> None:
        x = self._light.currentValue()
        light = QLinearGradient(x - 180, 0, x + 180, 0)
        for stop, color in ((0, "#66686c"), (.28, "#414752"), (.5, "#bac6d3"),
                            (.72, "#737983"), (1, "#66686c")):
            light.setColorAt(stop, QColor(color))
        painter.setPen(QPen(light, 4.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPath(self._thread)

        # Share the gradient's coordinate system so the glint passes from
        # the ball to the free end without restarting at the join.
        strands = self._mask.copy()
        tint = QPainter(strands)
        tint.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        tint.scale(1 / _CAT_SCALE, 1 / _CAT_SCALE)
        tint.fillRect(QRectF(0, 0, 548 * _CAT_SCALE, 270 * _CAT_SCALE), light)
        tint.end()
        painter.save()
        painter.translate(0, 2)
        painter.scale(_CAT_SCALE, _CAT_SCALE)
        painter.drawPixmap(0, 0, self._cat)
        painter.drawImage(0, 300, strands)
        self._face.draw(painter, self._gaze_target(x), self._light.currentLoopTime(),
                        self._light.duration())
        painter.restore()

    def _draw_title(self, painter: QPainter) -> None:
        painter.setFont(self._heading)
        metrics = QFontMetricsF(self._heading)
        # The light background crests at x=944, independently of the yarn.
        # Follow its curvature with a constant inset for both languages.
        widths = [metrics.horizontalAdvance(letter) for letter in self._title]
        x = -sum(widths) / 2
        for letter, width in zip(self._title, widths):
            dx = x + width / 2
            painter.save()
            painter.translate(944 + dx, 163 + .00105 * dx * dx)
            painter.rotate(degrees(atan(.0021 * dx)))
            painter.drawText(QPointF(-width / 2, 0), letter)
            painter.restore()
            x += width

    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing |
                               QPainter.RenderHint.SmoothPixmapTransform)
        scale = self.width() / _WIDTH
        painter.translate(0, self.height() - _HEIGHT * scale)
        painter.scale(scale, scale)
        painter.drawPixmap(QRectF(-1, 74, 1242, 217), self._wave, QRectF(self._wave.rect()))
        self._draw_yarn(painter)
        painter.setPen(QColor("#19191b"))
        self._draw_title(painter)
        midline = (_CREST + _TROUGH) / 2
        for x, name, value in zip(_COLUMNS, self._captions, self._versions):
            for font, text, y in ((self._label, name, midline - 14),
                                  (self._number, value, midline + 14)):
                painter.setFont(font)
                ink = QFontMetricsF(font).tightBoundingRect(text)
                painter.drawText(QPointF(x, y) - ink.center(), text)
        painter.end()
