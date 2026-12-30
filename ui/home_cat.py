"""Gaze, blinking and sleep for the dark Home mascot."""
from math import cos, exp, hypot, pi
from random import uniform
from time import monotonic

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPixmap, QRegion
from PyQt6.QtWidgets import QLabel

from .version_cat import blink_amount, paint_catchlight


def paint_search_catchlight(painter: QPainter, frame: int) -> None:
    # The 160-frame GIF retraces its first 80 frames. Follow the star under
    # the lens, which moves independently of the reflection on the glass.
    points = ((469, 283), (470, 285), (473, 288), (478, 291), (486, 292),
              (495, 291), (503, 287), (509, 284), (511, 283))
    t = (80 - abs(frame % 160 - 80)) / 10
    index = min(int(t), len(points) - 2)
    x, y = points[index]
    nx, ny = points[index + 1]
    paint_catchlight(painter, x + (nx - x) * (t - index), y + (ny - y) * (t - index), 5.5)


class HomeCat(QLabel):
    fell_asleep = pyqtSignal()

    # Native coordinates after cropping the two dark artboards in tab_home.
    _CENTERS = (QPointF(261, 290), QPointF(516, 290))
    # Keep the slight inward gaze of the original artwork. The lids still
    # close around the eye centres, while both stars move by the same amount.
    _PUPILS = (_CENTERS[0] + QPointF(15, 5), _CENTERS[1] + QPointF(-15, 5))

    def __init__(self):
        super().__init__()
        self._awake = False
        self._sleeping = False
        self._drop = 0.0
        self._ear = 0.0
        self._left_ear = False
        self._next_twitch = 0
        self._breath = QVariantAnimation(self)
        self._breath.setDuration(4100)
        self._breath.setLoopCount(-1)
        self._breath.setStartValue(0.0)
        self._breath.setEndValue(1.0)
        self._breath.valueChanged.connect(self._breathe)
        self._face = QPixmap()
        self._closed = QPixmap()
        self._offset = QPointF()
        self._blink = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(20)
        self._timer.timeout.connect(self._tick)
        self._lids = QVariantAnimation(self)
        self._lids.valueChanged.connect(self._set_lids)
        self._lids.finished.connect(self._finish_lids)

    def prepare_sleep(self, closed: QPixmap) -> None:
        if self._closed.isNull():
            self._closed = closed.scaled(
                self.size() * self.devicePixelRatioF(), Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation)

    def track_cursor(self, opened: QPixmap, closed: QPixmap) -> None:
        if self._awake or opened.isNull() or closed.isNull():
            return
        self.prepare_sleep(closed)
        if self._face.isNull():
            # Keep the artist's star and its gradient. Work on a private copy
            # so the regular frame cache remains usable for static previews.
            white = QColor("#dddddd")
            self._star = opened.copy(239, 253, 84, 85)
            self._star.setMask(self._star.createMaskFromColor(white, Qt.MaskMode.MaskInColor))
            painter = QPainter(self._star)
            paint_catchlight(painter, 50, 33, 5.5)
            painter.end()
            self._star = self._star.scaledToWidth(48, Qt.TransformationMode.SmoothTransformation)
            face = opened.copy()
            painter = QPainter(face)
            painter.fillRect(239, 253, 84, 85, white)
            painter.fillRect(453, 254, 84, 85, white)
            painter.end()
            self._canvas = opened.rect()
            # Downsample the static artwork once, preserving the soft edges
            # of the ears and paws even at the small button size.
            size = self.size() * self.devicePixelRatioF()
            self._face = face.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
        waking = self._sleeping and not self.closing
        reopening = self.closing
        self._breath.stop()
        self._sleeping = False
        self._awake = True
        if self.isVisible():
            if waking:
                self._offset = QPointF()
                self._blink = 1.0
                self._animate_lids(0.0, 1150, wake=True)
            elif reopening:
                self._animate_lids(0.0, 230)
            else:
                self._start()

    @property
    def closing(self) -> bool:
        return not self._awake and self._lids.state() == QVariantAnimation.State.Running

    def stop_tracking(self, *, sleep: bool = False) -> None:
        if sleep and self._sleeping:
            return  # Repeated status refreshes must not interrupt a transition.
        was_awake = self._awake
        self._awake = False
        self._sleeping = sleep
        self._timer.stop()
        self._breath.stop()
        if sleep and was_awake and self.isVisible() and self._blink < 1:
            self._animate_lids(1.0, 480)
        else:
            self._lids.stop()
            self._drop = 0.0
            self._ear = 0.0
            if sleep and self.isVisible():
                self._start_sleep()

    def _start_sleep(self) -> None:
        self._next_twitch = uniform(3000, 6200)
        self._left_ear = uniform(0, 1) < .5
        self._ear = 0.0
        self._breath.start()

    def _breathe(self, phase: float) -> None:
        self._drop = 1.35 * (1 - cos(2 * pi * phase))
        # Use the breathing clock so a hidden cat needs no extra timer.
        now = self._breath.currentTime()
        elapsed = now - self._next_twitch
        if elapsed >= 0:
            # A quick flick outwards and a slower, soft return.
            if elapsed >= 330:
                self._ear = 0.0
                self._next_twitch = now + uniform(5500, 12500)
                self._left_ear = uniform(0, 1) < .5
            else:
                t = elapsed / 90 if elapsed < 90 else (330 - elapsed) / 240
                self._ear = .5 - .5 * cos(pi * t)
        self.update()

    def _animate_lids(self, target: float, duration: int, *, wake: bool = False) -> None:
        self._lids.stop()
        self._initial_drop = self._drop
        self._initial_ear = self._ear
        # Hold both blinks fully closed for a couple of display frames.
        self._poses = [(0.0, self._blink), (1.0, target)]
        if wake:
            self._poses[1:1] = [(.34, .32), (.44, 1.0), (.48, 1.0),
                                (.67, .06), (.76, 1.0), (.80, 1.0)]
        self._lids.setDuration(duration)
        self._lids.setStartValue(0.0)
        self._lids.setEndValue(1.0)
        self._lids.start()

    def _set_lids(self, phase: float) -> None:
        for (t0, a), (t1, b) in zip(self._poses, self._poses[1:]):
            if phase <= t1:
                blend = .5 - .5 * cos(pi * (phase - t0) / (t1 - t0))
                self._blink = a + (b - a) * blend
                break
        self._drop = self._initial_drop * (.5 + .5 * cos(pi * phase))
        self._ear = self._initial_ear * (.5 + .5 * cos(pi * min(1, phase * 7)))
        self.update()

    def _finish_lids(self) -> None:
        if self._awake:
            self._start(reset_gaze=False)
        else:
            if self.isVisible():
                self._start_sleep()
            self.fell_asleep.emit()
        self.update()

    def _start(self, *, reset_gaze: bool = True) -> None:
        if reset_gaze:
            self._offset = QPointF()
        self._blink = 0.0
        self._drop = 0.0
        self._last = monotonic()
        self._next_blink = self._last + uniform(2.5, 4.5)
        self._timer.start()
        self.update()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if self._awake:
            self._start()
        elif self._sleeping:
            self._start_sleep()

    def hideEvent(self, event):  # noqa: N802
        self._timer.stop()
        if self.closing:
            self._lids.setCurrentTime(self._lids.duration())
        else:
            self._lids.stop()
        self._breath.stop()
        self._drop = 0.0
        self._ear = 0.0
        super().hideEvent(event)

    def _cursor_offset(self) -> QPointF:
        pos = self.mapFromGlobal(QCursor.pos())
        dx = pos.x() - self.width() / 2
        dy = pos.y() - self.height() * self._PUPILS[0].y() / self._canvas.height()
        # A soft centre avoids sudden flips as the cursor crosses the face.
        distance = hypot(dx, dy, 85)
        return QPointF(15 * dx / distance, 14 * dy / distance)

    def _tick(self) -> None:
        now = monotonic()
        delta = self._cursor_offset() - self._offset
        blend = 1 - exp(-(now - self._last) / .075)
        self._last = now
        blink = blink_amount((now - self._next_blink) * 1000)
        if now > self._next_blink + .16:
            self._next_blink = now + uniform(3.2, 6.2)
        if delta.manhattanLength() < .1 and blink == self._blink:
            return
        self._offset += delta * blend
        self._blink = blink
        self.update()

    def _paint_closed(self, painter: QPainter) -> None:
        if not self._ear:
            painter.drawPixmap(self.rect(), self._closed)
            return
        # Only the ear tips extend above this line. The transform is
        # exactly zero at the base, keeping the forehead and eyes still.
        base = 26
        half = self.width() // 2
        tip = QRegion(0 if self._left_ear else half, -2, half, base + 2)
        painter.save()
        # Leave room for subpixel antialiasing at the opposite ear's edge.
        bounds = QRegion(self.rect().adjusted(-2, -2, 2, 2))
        painter.setClipRegion(bounds - tip, Qt.ClipOperation.IntersectClip)
        painter.drawPixmap(self.rect(), self._closed)
        painter.restore()
        painter.save()
        painter.setClipRegion(tip, Qt.ClipOperation.IntersectClip)
        painter.translate(0, base)
        painter.shear((1 if self._left_ear else -1) * .14 * self._ear, 0)
        painter.scale(1, 1 - .06 * self._ear)
        painter.translate(0, -base)
        painter.drawPixmap(self.rect(), self._closed)
        painter.restore()

    def paintEvent(self, event):  # noqa: N802
        if not self._awake and not self._sleeping:
            super().paintEvent(event)
            return
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.SmoothPixmapTransform |
                               QPainter.RenderHint.Antialiasing)
        # The paws start at y=389 on the 500px artboard. Keep the lower
        # band pixel-stable, tapering the head motion to zero just above it.
        asleep = self._sleeping and not self.closing
        if self._drop:
            anchor = round(self.height() * .76)
            painter.setClipRect(0, anchor, self.width(), self.height() - anchor)
            painter.drawPixmap(self.rect(), self._closed)
            painter.setClipRect(0, 0, self.width(), anchor)
            painter.translate(0, self._drop)
            painter.scale(1, 1 - self._drop / anchor)
        if asleep or self._blink:
            self._paint_closed(painter)
        if asleep or self._blink == 1:
            painter.end()
            return
        painter.scale(self.width() / self._canvas.width(), self.height() / self._canvas.height())
        if self._blink:
            # Narrow the opening over the original lashes. Both sprites are
            # registered to the same canvas, so the paws never shift.
            opening = QPainterPath()
            gap = 1 - self._blink
            for center in self._CENTERS:
                x = center.x()
                top, bottom = 309 - 123 * gap, 309 + 72 * gap
                opening.moveTo(x - 114, top)
                opening.quadTo(x, top + 44, x + 114, top)
                opening.lineTo(x + 114, bottom)
                opening.quadTo(x, bottom + 44, x - 114, bottom)
                opening.closeSubpath()
            painter.setClipPath(opening, Qt.ClipOperation.IntersectClip)
        painter.drawPixmap(self._canvas, self._face)
        for center in self._PUPILS:
            star = QRectF(0, 0, 91, 92)
            star.moveCenter(center + self._offset)
            painter.drawPixmap(star, self._star, QRectF(self._star.rect()))
        painter.end()
