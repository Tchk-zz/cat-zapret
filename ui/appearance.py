"""Vector appearance selectors, painted in device-independent units."""
from PyQt6.QtCore import QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QAbstractButton, QButtonGroup, QHBoxLayout, QWidget

COLORS = {"purple": "#dc80fa", "light": "#ffffff", "dark": "#38383d"}
NAMES = {"purple": ("Фиолетовая", "Purple"), "light": ("Светлая", "Light"),
         "dark": ("Тёмная", "Dark"), "ru": ("Русский", "Russian"),
         "en": ("Английский", "English")}


class Option(QAbstractButton):
    def __init__(self, key):
        super().__init__()
        self.key = key
        self.ink = QColor("white")
        self.keyboard_focus = False
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedSize(self.sizeHint())

    def sizeHint(self):
        return QSize(36 if self.key in COLORS else 54, 40)

    def focusInEvent(self, event):
        self.keyboard_focus = event.reason() != Qt.FocusReason.MouseFocusReason
        super().focusInEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(self.width() / 2, self.height() / 2)
        circle = self.key in COLORS
        rim = QRectF(-14, -14, 28, 28) if circle else QRectF(-23, -16, 46, 32)
        radius = 14 if circle else 6
        if self.isChecked() or self.underMouse():
            ink = QColor(self.ink)
            ink.setAlpha(255 if self.isChecked() else 110)
            p.setPen(QPen(ink, 2 if self.isChecked() else 1))
            p.drawRoundedRect(rim, radius, radius)
        if self.hasFocus() and self.keyboard_focus:
            p.setPen(QPen(self.ink, 1, Qt.PenStyle.DotLine))
            p.drawRoundedRect(QRectF(self.rect()).translated(-self.width()/2, -20).adjusted(1, 1, -1, -1), 6, 6)
        if self.isDown():
            p.scale(.93, .93)
        edge = QColor(self.ink)
        edge.setAlpha(100)
        p.setPen(QPen(edge, 1))
        if circle:
            p.setBrush(QColor(COLORS[self.key]))
            p.drawEllipse(QRectF(-10, -10, 20, 20))
            return
        flag = QRectF(-19, -12, 38, 24)
        clip = QPainterPath()
        clip.addRoundedRect(flag, 3, 3)
        p.save()
        p.setClipPath(clip)
        p.fillRect(flag, QColor("white"))
        if self.key == "ru":
            p.fillRect(QRectF(-19, -4, 38, 8), QColor("#1654d9"))
            p.fillRect(QRectF(-19, 4, 38, 8), QColor("#e92935"))
        else:
            for i in range(0, 13, 2):
                p.fillRect(QRectF(-19, -12 + i*24/13, 38, 24/13), QColor("#c51e38"))
            p.fillRect(QRectF(-19, -12, 16, 7*24/13), QColor("#213970"))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("white"))
            for row in range(9):
                for col in range(6 - row % 2):
                    p.drawEllipse(QRectF(-18.2 + 2.65*col + 1.325*(row % 2), -11.65 + 1.42*row, 1, 1))
        p.restore()
        p.drawPath(clip)


class Choices(QWidget):
    def __init__(self, keys, select):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.group = QButtonGroup(self)
        self.buttons = {}
        for key in keys:
            button = Option(key)
            self.group.addButton(button)
            self.buttons[key] = button
            layout.addWidget(button)
        self.group.buttonClicked.connect(lambda button: select(button.key))
        self.setFixedSize(layout.sizeHint())

    def sync(self, active, lang, theme):
        for key, button in self.buttons.items():
            name = NAMES[key][lang == "en"]
            button.setAccessibleName(name)
            button.setToolTip(name)
            button.ink = QColor("#252632" if theme == "light" else "#ffffff")
            button.setChecked(key == active)
            button.update()
        self.setFocusProxy(self.buttons[active])
