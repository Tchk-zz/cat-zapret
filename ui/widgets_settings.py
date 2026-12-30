"""Settings tab row frame."""
from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QCheckBox, QFrame, QGridLayout, QScrollArea, QVBoxLayout, QWidget

from .widgets_home import DEFAULT_SURFACE_FILL, _paint_dark_3d_surface
from .versions_art import _VersionsArt


class _SettingsRow(QFrame):
    """A settings row whose entire outlined area toggles its checkbox."""

    def __init__(self, checkbox: QCheckBox, parent=None):
        super().__init__(parent)
        self._checkbox = checkbox
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def mouseReleaseEvent(self, event):  # noqa: N802 (Qt naming)
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(event.position().toPoint())
            and self._checkbox.isEnabled()
        ):
            self._checkbox.toggle()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class _SettingsPanel(QFrame):
    """Paint the same raised surface as Home, with a fixed rim."""

    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        _paint_dark_3d_surface(self, painter, fill=QColor(DEFAULT_SURFACE_FILL))
        painter.end()


class _DarkSettingsPage(QScrollArea):
    """Two columns when they fit, otherwise one scrollable column."""

    def __init__(self):
        super().__init__()
        self.setObjectName("darkSettingsScroll")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("darkSettingsContent")
        self.setWidget(content)
        self.content_layout = QVBoxLayout(content)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(12)
        self.controls_layout = QVBoxLayout()
        # Leave room for the slightly taller native Windows font metrics.
        self.controls_layout.setContentsMargins(42, 16, 42, 0)
        self.controls_layout.setSpacing(16)
        self.content_layout.addLayout(self.controls_layout)
        self.versions = _VersionsArt()
        self.content_layout.addWidget(self.versions, 1)

        self.grid = QGridLayout()
        self.grid.setSpacing(18)
        self.panels: list[_SettingsPanel] = []
        self._two_columns = None

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        QTimer.singleShot(0, self.update_columns)

    def update_columns(self) -> None:
        if len(self.panels) != 4:
            return
        self.versions.fit_width(self.viewport().width())
        margins = self.controls_layout.contentsMargins()
        row_width = max(
            left.sizeHint().width() + right.sizeHint().width()
            for left, right in zip(self.panels[::2], self.panels[1::2])
        )
        required = row_width + self.grid.spacing() + margins.left() + margins.right()
        two_columns = self.width() >= max(1080, required)
        if two_columns != self._two_columns:
            self._two_columns = two_columns
            for index, panel in enumerate(self.panels):
                self.grid.removeWidget(panel)
                row, column = divmod(index, 2) if two_columns else (index, 0)
                self.grid.addWidget(panel, row, column)
            self.grid.setColumnStretch(0, 1)
            self.grid.setColumnStretch(1, int(two_columns))
