"""Dark detail pages reached from the Home cards."""
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QBoxLayout, QFrame, QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout, QLabel,
    QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from .effects import apply_effect
from PyQt6.QtWidgets import QLayout
from .widgets_settings import _SettingsPanel


def detail_header(layout, tabs, title):
    row = QHBoxLayout()
    row.setSpacing(18)
    back = QPushButton("Назад")
    back.setObjectName("detailBack")
    back.setCursor(Qt.CursorShape.PointingHandCursor)
    back.clicked.connect(lambda: tabs.setCurrentIndex(0))
    icon = QPixmap(32, 32)
    icon.fill(Qt.GlobalColor.transparent)
    painter = QPainter(icon)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#efefef"), 3, cap=Qt.PenCapStyle.RoundCap))
    painter.drawPolyline([QPointF(19, 6), QPointF(9, 16), QPointF(19, 26)])
    painter.end()
    back.setIcon(QIcon(icon))
    row.addWidget(back)
    heading = QLabel(title)
    heading.setObjectName("detailTitle")
    row.addWidget(heading, 1)
    layout.addLayout(row)
    return back, heading


def _panel(title):
    panel = _SettingsPanel()
    shadow = QGraphicsDropShadowEffect(panel)
    shadow.setBlurRadius(24)
    shadow.setOffset(0, 6)
    shadow.setColor(QColor(0, 0, 0, 145))
    apply_effect(panel, shadow)
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(23, 19, 23, 21)
    layout.setSpacing(12)
    heading = QLabel(title)
    heading.setObjectName("detailSection")
    layout.addWidget(heading)
    return panel, layout


def scroll_page(content):
    """Preserve control heights when the available viewport shrinks."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setStyleSheet("QScrollArea { background: transparent; border: none; }")
    area.viewport().setAutoFillBackground(False)
    content.layout().setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
    area.setWidget(content)
    content.setAutoFillBackground(False)
    return area


class TelegramDetails(QScrollArea):
    def __init__(self, tabs):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setObjectName("tgScroll")
        body = QWidget()
        body.setObjectName("tgDetails")
        self.setWidget(body)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(42, 16, 42, 24)
        layout.setSpacing(18)
        self.back, self.title = detail_header(layout, tabs, "Telegram-прокси")
        cards = QHBoxLayout()
        self.cards = cards
        cards.setSpacing(18)
        layout.addLayout(cards)
        run, self.controls = _panel("Запуск")
        cards.addWidget(run, 32)
        self.status = QHBoxLayout()
        self.status.setSpacing(9)
        self.controls.addLayout(self.status)
        self.controls.addStretch()
        connection, info = _panel("Подключение")
        cards.addWidget(connection, 68)
        self.address = QHBoxLayout()
        self.address.setSpacing(12)
        for caption in ("Сервер", "Порт"):
            label = QLabel(caption)
            label.setObjectName("detailNote")
            self.address.addWidget(label)
        info.addLayout(self.address)
        self.key = QHBoxLayout()
        self.key.setSpacing(12)
        key_caption = QLabel("Ключ")
        key_caption.setObjectName("detailNote")
        self.key.addWidget(key_caption)
        info.addLayout(self.key)
        info.addStretch()
        info.addWidget(QLabel("Ссылка для подключения"))
        self.link = QVBoxLayout()
        info.addLayout(self.link)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(10)
        info.addLayout(self.actions)

        advanced, options = _panel("Дополнительно")
        layout.addWidget(advanced)
        note = QLabel("Адреса DC и Cloudflare Proxy подбираются автоматически. Несколько адресов разделяйте запятыми.")
        note.setWordWrap(True)
        note.setObjectName("detailNote")
        options.addWidget(note)
        self.fields = QGridLayout()
        self.fields.setHorizontalSpacing(24)
        self.fields.setVerticalSpacing(10)
        self.fields.setColumnStretch(1, 1)
        options.addLayout(self.fields)
        for i, caption in enumerate(("IP-адреса DC", "Cloudflare Proxy", "Cloudflare Worker")):
            self.fields.addWidget(QLabel(caption), i, 0)
        layout.addStretch()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self.update_columns()

    def update_columns(self):
        # Stack the cards before the buttons can force a horizontal scrollbar.
        width = self.viewport().width()
        actions_width = sum(self.actions.itemAt(i).minimumSize().width()
                            for i in range(self.actions.count())) + 2 * self.actions.spacing()
        self.actions.setDirection(QBoxLayout.Direction.TopToBottom if width < actions_width + 130
                                  else QBoxLayout.Direction.LeftToRight)
        cards_width = sum(self.cards.itemAt(i).minimumSize().width() for i in range(2))
        narrow = width < max(1110, cards_width + self.cards.spacing() + 84)
        self.cards.setDirection(QBoxLayout.Direction.TopToBottom if narrow
                                else QBoxLayout.Direction.LeftToRight)

    def place_controls(self, win):
        self.status.addWidget(win.tg_status_dot)
        self.status.addWidget(win.tg_status_label, 1)
        self.controls.insertWidget(2, win.btn_tg_toggle)
        self.controls.insertWidget(3, win.cb_tg_autostart)
        self.controls.addWidget(win.btn_tg_update)
        self.address.insertWidget(1, win.tg_srv_value, 1)
        self.address.addWidget(win.tg_port_value)
        self.key.addWidget(win.tg_secret_value, 1)
        self.link.addWidget(win.tg_link_field)
        for button in (win.btn_tg_open, win.btn_tg_copy, win.btn_tg_rotate):
            self.actions.addWidget(button, 1)
        for i, edit in enumerate((win.tg_dc_edit, win.tg_cfproxy_edit, win.tg_cfworker_edit)):
            self.fields.addWidget(edit, i, 1)
