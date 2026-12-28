"""Build the Settings tab and place its controls for the selected theme."""
from __future__ import annotations


from PyQt6.QtCore import (
    Qt,
)
from PyQt6.QtGui import (
    QColor, QPixmap,
)
from PyQt6.QtWidgets import (
    QCheckBox, QFrame, QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from app import autostart, tg_proxy, updater
from app.self_updater import local_version as app_version
from .effects import apply_effect
from .paths import asset_path
from .widgets_settings import _DarkSettingsPage, _SettingsPanel, _SettingsRow


class SettingsTabMixin:
    """Mixin: see module docstring."""

    def _build_settings_tab(self) -> QWidget:
        w = QWidget()
        w.setObjectName("settingsRoot")
        lay = QVBoxLayout(w)
        # Reduced top margin (was 78) so the settings card + all checkboxes
        # + theme selector + buttons fit within the 800px window height
        # without triggering a scrollbar.
        lay.setContentsMargins(42, 24, 42, 16)
        lay.setSpacing(0)

        card = QFrame()
        self.settings_card = card
        card.setObjectName("settingsCard")
        card_shadow = QGraphicsDropShadowEffect(card)
        card_shadow.setBlurRadius(34)
        card_shadow.setOffset(0, 8)
        card_shadow.setColor(QColor(0, 0, 0, 95))
        apply_effect(card, card_shadow)
        card_lay = QVBoxLayout(card)
        # Reduced card margins (was 54/28/54/30) to save vertical space.
        card_lay.setContentsMargins(48, 18, 48, 18)
        card_lay.setSpacing(8)
        self.settings_rows = []

        # Keep the path field available for the existing browse logic, but the
        # redesigned Settings screen follows the mockup and no longer shows the
        # technical zapret-folder row.
        self.dir_edit = QLineEdit(str(self.zapret_dir))
        self.dir_edit.setReadOnly(True)
        self.dir_edit.hide()

        lang_row = QHBoxLayout()
        lang_row.setContentsMargins(0, 0, 0, 0)
        lang_row.addStretch(1)
        self.btn_lang = QPushButton()
        self.btn_lang.setObjectName("settingsLangBtn")
        self.btn_lang.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_lang.clicked.connect(self._toggle_language)
        lang_row.addWidget(self.btn_lang)
        self._settings_legacy_language = lang_row
        card_lay.addLayout(lang_row)

        settings_rows_layout = QVBoxLayout()
        settings_rows_layout.setContentsMargins(0, 0, 0, 0)
        settings_rows_layout.setSpacing(8)
        self.settings_rows_layout = settings_rows_layout
        card_lay.addLayout(settings_rows_layout)

        cat = QLabel()
        self.settings_cat = cat
        cat.setObjectName("settingsCat")
        cat_pm = QPixmap(asset_path("settings_cat.png"))
        if not cat_pm.isNull():
            cat.setPixmap(cat_pm.scaled(
                180, 90,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))
        cat.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom)
        # Reduced from 138 to 92 to save vertical space.
        cat.setFixedHeight(92)
        lay.addWidget(cat, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addSpacing(-16)

        def add_setting_row(cb: QCheckBox) -> None:
            row = _SettingsRow(cb)
            row.setObjectName("settingsRow")
            cb.setCursor(Qt.CursorShape.PointingHandCursor)
            row_lay = QHBoxLayout(row)
            # Reduced vertical margins (was 7/7) to save space.
            row_lay.setContentsMargins(18, 5, 18, 5)
            row_lay.setSpacing(8)
            row_lay.addWidget(cb)
            settings_rows_layout.addWidget(row)
            self.settings_rows.append((row, row_lay, cb))

        self.cb_autostart = QCheckBox("\u0417\u0430\u043f\u0443\u0441\u043a\u0430\u0442\u044c \u0432\u043c\u0435\u0441\u0442\u0435 \u0441 Windows")
        self.cb_autostart.setObjectName("settingsCheck")
        self.cb_autostart.setChecked(autostart.is_enabled())
        self.cb_autostart.toggled.connect(self._toggle_autostart)
        add_setting_row(self.cb_autostart)

        self.cb_minimized = QCheckBox("\u0417\u0430\u043f\u0443\u0441\u043a\u0430\u0442\u044c \u0441\u0432\u0451\u0440\u043d\u0443\u0442\u044b\u043c \u0432 \u0442\u0440\u0435\u0439")
        self.cb_minimized.setObjectName("settingsCheck")
        self.cb_minimized.setChecked(self.config.start_minimized)
        self.cb_minimized.toggled.connect(self._toggle_minimized)
        add_setting_row(self.cb_minimized)

        self.cb_autostart_strategy = QCheckBox("\u0412\u043a\u043b\u044e\u0447\u0430\u0442\u044c \u043e\u0431\u0445\u043e\u0434 \u043f\u0440\u0438 \u0437\u0430\u043f\u0443\u0441\u043a\u0435 \u043f\u0440\u0438\u043b\u043e\u0436\u0435\u043d\u0438\u044f")
        self.cb_autostart_strategy.setObjectName("settingsCheck")
        self.cb_autostart_strategy.setChecked(bool(getattr(self.config, "autostart_strategy", False)))
        self.cb_autostart_strategy.setToolTip(
            "При запуске ZapretGUI автоматически включит последнюю рабочую стратегию.\n"
            "Если стоит галочка «Запускать вместе с zapret» на вкладке Telegram —\n"
            "Telegram-прокси тоже включится автоматически."
        )
        self.cb_autostart_strategy.toggled.connect(self._toggle_autostart_strategy)
        add_setting_row(self.cb_autostart_strategy)

        self.cb_tray = QCheckBox("\u0421\u0432\u043e\u0440\u0430\u0447\u0438\u0432\u0430\u0442\u044c \u0432 \u0442\u0440\u0435\u0439 \u043f\u0440\u0438 \u0437\u0430\u043a\u0440\u044b\u0442\u0438\u0438")
        self.cb_tray.setObjectName("settingsCheck")
        self.cb_tray.setChecked(self.config.minimize_to_tray)
        self.cb_tray.toggled.connect(self._toggle_tray)
        add_setting_row(self.cb_tray)

        self.cb_updates = QCheckBox("\u041f\u0440\u043e\u0432\u0435\u0440\u044f\u0442\u044c \u043e\u0431\u043d\u043e\u0432\u043b\u0435\u043d\u0438\u044f \u043f\u0440\u0438 \u0437\u0430\u043f\u0443\u0441\u043a\u0435")
        self.cb_updates.setObjectName("settingsCheck")
        self.cb_updates.setChecked(self.config.check_updates_on_launch)
        self.cb_updates.toggled.connect(self._toggle_updates)
        add_setting_row(self.cb_updates)

        self.cb_auto_lists = QCheckBox("Автоматически обновлять списки/IPset")
        self.cb_auto_lists.setObjectName("settingsCheck")
        self.cb_auto_lists.setChecked(bool(getattr(self.config, "auto_update_lists", True)))
        self.cb_auto_lists.setToolTip(
            "Раз в 24 часа обновляет upstream list/ipset/hosts-template файлы zapret. "
            "Пользовательские *-user.txt не трогаются."
        )
        self.cb_auto_lists.toggled.connect(self._toggle_auto_update_lists)
        add_setting_row(self.cb_auto_lists)

        theme_title = QLabel("\u0422\u0415\u041c\u042b:")
        theme_title.setObjectName("settingsThemeTitle")
        theme_title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        card_lay.addWidget(theme_title)

        # Theme selector: a single button that opens a dropdown menu listing
        # the three built-in themes. Replaces the old
        # 3-checkbox row.
        theme_row = QHBoxLayout()
        theme_row.setContentsMargins(0, 0, 0, 0)
        theme_row.setSpacing(8)
        theme_row.addStretch(1)
        self.btn_theme_select = QPushButton(self._current_theme_display_name())
        self.btn_theme_select.setObjectName("secondaryBtn")
        self.btn_theme_select.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_theme_select.setToolTip(
            "Нажмите, чтобы выбрать тему оформления.\n"
            "Фиолетовая, светлая и тёмная темы."
        )
        self.btn_theme_select.clicked.connect(self._show_theme_menu)
        theme_row.addWidget(self.btn_theme_select)
        theme_row.addStretch(1)
        self._settings_legacy_theme = theme_row
        card_lay.addLayout(theme_row)

        card_lay.addSpacing(8)
        settings_updates_layout = QVBoxLayout()
        settings_updates_layout.setContentsMargins(0, 0, 0, 0)
        settings_updates_layout.setSpacing(8)
        self.settings_updates_layout = settings_updates_layout
        card_lay.addLayout(settings_updates_layout)

        # --- version label ---
        _ver = app_version() or "?"
        self.lbl_app_version = QLabel(f"Zapret GUI v{_ver}")
        self.lbl_app_version.setObjectName("settingsVersionLabel")
        self.lbl_app_version.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        settings_updates_layout.addWidget(self.lbl_app_version)

        btn_update = self.btn_update_app = QPushButton("\u041e\u0431\u043d\u043e\u0432\u0438\u0442\u044c \u043f\u0440\u0438\u043b\u043e\u0436\u0435\u043d\u0438\u0435")
        btn_update.setObjectName("settingsPrimaryBtn")
        btn_update.setToolTip("GitHub Releases · Tchk-zz/cat-zapret")
        btn_update.clicked.connect(self.check_app_update_async)
        settings_updates_layout.addWidget(btn_update)
        btn_force_update = self.btn_force_update = QPushButton("\u041e\u0431\u043d\u043e\u0432\u0438\u0442\u044c zapret")
        btn_force_update.setObjectName("settingsPrimaryBtn")
        btn_force_update.setToolTip("GitHub Releases · Flowseal/zapret-discord-youtube")
        btn_force_update.clicked.connect(self.force_update_zapret)
        settings_updates_layout.addWidget(btn_force_update)

        self.btn_update_lists = QPushButton("\u041e\u0431\u043d\u043e\u0432\u0438\u0442\u044c \u0441\u043f\u0438\u0441\u043a\u0438/IPset")
        self.btn_update_lists.setObjectName("settingsPrimaryBtn")
        self.btn_update_lists.setToolTip(
            "Обновить только upstream list/ipset/hosts-template файлы zapret. "
            "Пользовательские списки и настройки не перезаписываются."
        )
        self.btn_update_lists.clicked.connect(self.force_update_lists)
        settings_updates_layout.addWidget(self.btn_update_lists)

        self.btn_hosts_dialog = QPushButton("HOSTS для Windows")
        self.btn_hosts_dialog.setObjectName("settingsSoftBtn")
        self.btn_hosts_dialog.setToolTip(
            "Показать строки для системного Windows HOSTS как в оригинальном Flowseal zapret. "
            "Автоматически HOSTS не меняется без подтверждения."
        )
        self.btn_hosts_dialog.clicked.connect(self.show_hosts_dialog)
        settings_updates_layout.addWidget(self.btn_hosts_dialog)

        lay.addWidget(card)
        lay.addStretch(1)
        self._settings_legacy_page = w
        self._settings_pages = QStackedWidget()
        self._settings_pages.addWidget(w)
        self._settings_dark_page = self._build_dark_settings_page()
        self._settings_pages.addWidget(self._settings_dark_page)
        return self._settings_pages

    def _build_dark_settings_page(self) -> _DarkSettingsPage:
        page = _DarkSettingsPage()
        title = QLabel("Настройки")
        title.setObjectName("darkSettingsTitle")
        page.content_layout.addWidget(title)

        def add_panel(name: str) -> QVBoxLayout:
            panel = _SettingsPanel()
            shadow = QGraphicsDropShadowEffect(panel)
            shadow.setBlurRadius(24)
            shadow.setOffset(0, 6)
            shadow.setColor(QColor(0, 0, 0, 145))
            apply_effect(panel, shadow)
            layout = QVBoxLayout(panel)
            layout.setContentsMargins(22, 18, 22, 20)
            layout.setSpacing(9)
            layout.setAlignment(Qt.AlignmentFlag.AlignTop)
            label = QLabel(name)
            label.setObjectName("darkSettingsSection")
            layout.addWidget(label)
            layout.addSpacing(3)
            page.panels.append(panel)
            return layout

        self._settings_dark_launch = add_panel("Запуск и трей")
        self._settings_dark_updates = add_panel("Обновления")
        self._settings_dark_actions = QGridLayout()
        self._settings_dark_actions.setSpacing(8)
        self._settings_dark_actions.setColumnStretch(0, 1)
        self._settings_dark_actions.setColumnStretch(1, 1)
        self._settings_dark_updates.addSpacing(2)
        self._settings_dark_updates.addLayout(self._settings_dark_actions)

        appearance = add_panel("Оформление")
        self._settings_dark_theme = self._add_dark_option(appearance, "Тема")
        self._settings_dark_language = self._add_dark_option(appearance, "Язык интерфейса")

        self._settings_dark_tools = add_panel("Сетевые инструменты")
        description = QLabel("Управление записями доменов в системном файле HOSTS.")
        description.setObjectName("darkSettingsNote")
        description.setWordWrap(True)
        self._settings_dark_tools.addWidget(description)
        page.content_layout.addLayout(page.grid)
        page.content_layout.addWidget(self._build_dark_versions())
        page.content_layout.addStretch()
        page.update_columns()
        return page

    def _build_dark_versions(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("darkSettingsVersions")
        columns = QHBoxLayout(bar)
        columns.setContentsMargins(22, 12, 22, 12)
        columns.setSpacing(18)
        self._settings_version_values = []
        for caption in ("Приложение", "Zapret · Flowseal", "Telegram-прокси"):
            column = QVBoxLayout()
            column.setSpacing(4)
            title = QLabel(caption)
            title.setObjectName("darkSettingsVersionCaption")
            value = QLabel("—")
            value.setObjectName("darkSettingsVersionValue")
            column.addWidget(title)
            column.addWidget(value)
            columns.addLayout(column, 1)
            self._settings_version_values.append(value)
        return bar

    def _refresh_settings_versions(self) -> None:
        versions = (
            app_version(),
            updater.local_version(self.zapret_dir),
            tg_proxy.local_version(self._tg_data_dir),
        )
        for label, version in zip(self._settings_version_values, versions):
            label.setText(version or "—")

    @staticmethod
    def _add_dark_option(parent: QVBoxLayout, label: str) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        title = QLabel(label)
        title.setObjectName("darkSettingsOption")
        row.addWidget(title)
        row.addStretch()
        parent.addLayout(row)
        return row

    def _place_settings_controls(self, dark: bool) -> None:
        page = self._settings_dark_page if dark else self._settings_legacy_page
        if self._settings_pages.currentWidget() is page:
            return

        update_buttons = (self.btn_update_app, self.btn_force_update, self.btn_update_lists)
        for index, (row, layout, _) in enumerate(self.settings_rows):
            if dark:
                group = self._settings_dark_launch if index < 4 else self._settings_dark_updates
                group.insertWidget(2 + (index if index < 4 else index - 4), row)
                layout.setContentsMargins(12, 2, 12, 2)
            else:
                self.settings_rows_layout.addWidget(row)
                layout.setContentsMargins(18, 5, 18, 5)

        checks = tuple(cb for _, _, cb in self.settings_rows)
        if dark:
            self._settings_dark_theme.addWidget(self.btn_theme_select)
            self._settings_dark_language.addWidget(self.btn_lang)
            for button, row, column, span in (
                (self.btn_update_app, 0, 0, 1),
                (self.btn_force_update, 0, 1, 1),
                (self.btn_update_lists, 1, 0, 2),
            ):
                self._settings_dark_actions.addWidget(button, row, column, 1, span)
            self._settings_dark_tools.addWidget(self.btn_hosts_dialog)
            self._refresh_settings_versions()
            order = (*checks, *update_buttons, self.btn_theme_select,
                     self.btn_lang, self.btn_hosts_dialog)
        else:
            self._settings_legacy_language.addWidget(self.btn_lang)
            self._settings_legacy_theme.insertWidget(1, self.btn_theme_select)
            for widget in (*update_buttons, self.btn_hosts_dialog):
                self.settings_updates_layout.addWidget(widget)
            order = (self.btn_lang, *checks, self.btn_theme_select, *update_buttons, self.btn_hosts_dialog)
        self._settings_pages.setCurrentWidget(page)
        if dark:
            page.update_columns()
        for before, after in zip(order, order[1:]):
            QWidget.setTabOrder(before, after)
