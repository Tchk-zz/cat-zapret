"""Theme selection and application for the main window.

Split out of ``ui/main_window.py``: everything here answers one question —
"the user picked theme X, what has to change?". The window itself only keeps
``self.current_theme`` and calls :meth:`ThemeApplyMixin._apply_theme`.

The mixin deliberately touches widgets through ``hasattr``/``getattr`` guards:
``_apply_theme`` runs during ``__init__`` (before every tab exists) and again on
every later theme switch.
"""
from __future__ import annotations

from PyQt6.QtCore import QPoint, QSize
from PyQt6.QtGui import QColor, QIcon
from PyQt6.QtWidgets import QGraphicsDropShadowEffect

from .effects import apply_effect
from .paths import asset_path
from .theme import DARK_QSS, WIN11_DARK_QSS, WIN11_LIGHT_QSS
from .themes_catalog import THEMES, get_theme, get_theme_qss


class ThemeApplyMixin:
    """Theme menu + full theme application. Mixed into ``MainWindow``."""

    def _toggle_theme(self, theme_id: str, checked: bool = True) -> None:
        """Apply a theme by id. ``checked`` is kept for backwards-compat
        with the old checkbox wiring — the dropdown menu always passes True."""
        if not checked:
            return
        theme_id = get_theme(theme_id).id
        self.current_theme = theme_id
        self.config.theme = theme_id
        self.config.save()
        self._apply_theme()
        # Update the theme-selector button label so it shows the new theme.
        if hasattr(self, "btn_theme_select"):
            self.btn_theme_select.setText(self._current_theme_display_name())

    def _current_theme_display_name(self) -> str:
        """Display name of the current theme, localized."""
        t = get_theme(self.current_theme)
        return self._t(t.name_ru) if self.lang == "en" else t.name_ru

    def _show_theme_menu(self) -> None:
        """Open a dropdown menu listing all available themes. Selecting one
        applies it immediately."""
        from PyQt6.QtWidgets import QMenu
        menu = QMenu(self)
        # Use the system font for the menu (the app-wide font is the bundled
        # display font which is too "branded" for a context menu).
        try:
            from PyQt6.QtGui import QFontDatabase
            menu.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont))
        except Exception:
            pass
        for t in THEMES:
            act = menu.addAction(t.name_ru if self.lang != "en" else t.name_en)
            act.setCheckable(True)
            act.setChecked(t.id == self.current_theme)
            act.triggered.connect(lambda _checked=False, tid=t.id: self._toggle_theme(tid))
        # Show below the button.
        btn = self.btn_theme_select
        menu.exec(btn.mapToGlobal(btn.rect().bottomLeft() + QPoint(0, 4)))

    def _apply_theme(self) -> None:
        """Apply stylesheet, background, shadows and icons for the preset."""
        from .widgets_home import DEFAULT_SURFACE_FILL
        theme_id = getattr(self, "current_theme", "purple")
        is_dark_preset = theme_id == "dark"
        is_light_preset = theme_id == "light"
        is_neutral = is_dark_preset or is_light_preset  # flat-fill presets
        # --- QSS: use the new get_theme_qss() resolver ---
        base_qss = {
            "DARK": DARK_QSS,
            "WIN11_DARK": WIN11_DARK_QSS,
            "WIN11_LIGHT": WIN11_LIGHT_QSS,
        }
        full_qss = get_theme_qss(theme_id, base_qss)
        self.setStyleSheet(full_qss)
        # Also skip the two detail pages when cycling sections with Ctrl+Tab.
        for index in (2, 4):
            self.tabs.setTabVisible(index, not is_dark_preset)
        self._top_nav.set_compact(is_dark_preset, self.tabs.currentIndex())
        self.btn_home_strategy.setVisible(is_dark_preset)
        self.btn_strategy_back.setVisible(is_dark_preset)
        self.strategy_heading.setVisible(is_dark_preset)
        self._place_tg_controls(is_dark_preset)
        # The arrangement is theme-independent: every theme uses the very same
        # home layout and only colors and the background image change.
        if hasattr(self, "home_body"):
            self._apply_home_layout()
        # --- Raised card surfaces (EVERY theme, not just the dark preset) ---
        # These cards are custom-painted, and the painting used to be enabled
        # for the dark preset only. In every other theme the cards were simply
        # not drawn, so the Telegram/Zapret text floated straight on the
        # background with no panel behind it. The surface is now always painted
        # and only its colour comes from the theme.
        if is_dark_preset:
            # Keep the reference look byte-for-byte identical.
            surface_fill = DEFAULT_SURFACE_FILL
        elif is_light_preset:
            surface_fill = "rgba(255, 255, 255, 235)"
        else:
            surface_fill = "rgba(20, 12, 45, 220)"
        surface_light = is_light_preset
        # A heavy black shadow under a light card looks like dirt, so soften it.
        shadow_color = QColor(0, 0, 0, 70 if surface_light else 165)
        for home_surface in (
            getattr(self, "home_tg_card", None),
            getattr(self, "home_zap_card", None),
            getattr(self, "home_runner_card", None),
            getattr(self, "home_auto_panel", None),
            getattr(self, "btn_auto", None),
            getattr(self, "btn_check", None),
        ):
            if home_surface is None or not hasattr(home_surface, "set_dark_3d"):
                continue
            home_surface.set_dark_3d(True)
            if hasattr(home_surface, "set_surface_style"):
                home_surface.set_surface_style(surface_fill, surface_light)
            effect = home_surface.graphicsEffect()
            if effect is None:
                shadow = QGraphicsDropShadowEffect(home_surface)
                shadow.setBlurRadius(34)
                shadow.setOffset(0, 9)
                shadow.setColor(shadow_color)
                apply_effect(home_surface, shadow)
            elif hasattr(effect, "setColor"):
                # Reuse the existing effect but refresh it for the new theme.
                effect.setColor(shadow_color)
        if hasattr(self, "home_auto_panel"):
            self._set_dark_auto_panel_active(self._auto_thread is not None)
        if not is_dark_preset and hasattr(self, "home_cat"):
            self._set_home_cat_frame("open")
        # --- Home card text colours ---
        # Titles/keys/values inside the Telegram/Zapret home cards (and the
        # embedded autoselect panel) used to be hardcoded to a single
        # light-on-dark palette. That text turns invisible once the light
        # preset's card fill goes white, so the colour must follow the theme.
        if is_light_preset:
            home_text = "#1a1a1a"
            home_text_muted = "rgba(26, 26, 26, 0.68)"
            home_status_muted = "rgba(26, 26, 26, 0.55)"
        else:
            # Dark preset + purple preset keep the original light-on-dark look.
            home_text = "#ffffff"
            home_text_muted = "rgba(255, 255, 255, 0.78)"
            home_status_muted = "#e8e8e8"
        title_style = f"color: {home_text}; font-size: 27px; font-weight: 800; background: transparent;"
        for lbl in (getattr(self, "home_tg_title", None), getattr(self, "home_zap_title", None)):
            if lbl is not None:
                lbl.setStyleSheet(title_style)
        key_style = f"color: {home_text}; font-size: 20px; font-weight: 700; background: transparent;"
        for lbl in getattr(self, "home_tg_key_labels", []):
            lbl.setStyleSheet(key_style)
        value_style = f"color: {home_text_muted}; font-size: 20px; background: transparent;"
        for lbl in (
            getattr(self, "home_tg_srv", None),
            getattr(self, "home_tg_port", None),
            getattr(self, "home_tg_secret", None),
        ):
            if lbl is not None:
                lbl.setStyleSheet(value_style)
        if hasattr(self, "home_zap_strategy"):
            self.home_zap_strategy.setStyleSheet(
                f"color: {home_text_muted}; font-size: 21px; font-weight: 600; background: transparent;"
            )
        status_style = f"color: {home_status_muted}; font-size: 13px; font-weight: 600; background: transparent;"
        for lbl in (getattr(self, "home_tg_status_label", None), getattr(self, "home_zap_status_label", None)):
            if lbl is not None:
                lbl.setStyleSheet(status_style)
        # Action-card captions are child labels painted above a transparent
        # QPushButton. They do not inherit the button's QSS colour, so leaving
        # their original white palette makes both cards unreadable in Light.
        action_title_style = (
            f"color: {home_text}; font-size: 22px; font-weight: 700; "
            "background: transparent;"
        )
        action_sub_style = (
            f"color: {home_text_muted}; font-size: 15px; background: transparent;"
        )
        for attr in ("btn_auto", "btn_check"):
            title = getattr(self, attr + "_deco_title", None)
            subtitle = getattr(self, attr + "_deco_sub", None)
            if title is not None:
                title.setStyleSheet(action_title_style)
            if subtitle is not None:
                subtitle.setStyleSheet(action_sub_style)
        if hasattr(self, "home_auto_panel"):
            panel = self.home_auto_panel
            if hasattr(panel, "title"):
                panel.title.setStyleSheet(
                    f"color: {home_text}; background: transparent; font-size: 20px; font-weight: 800;"
                )
            if hasattr(panel, "percent"):
                panel.percent.setStyleSheet(
                    f"color: {home_text}; background: transparent; font-size: 27px; font-weight: 800;"
                )
            if hasattr(panel, "detail"):
                panel.detail.setStyleSheet(
                    f"color: {home_text_muted}; background: transparent; font-size: 13px; font-weight: 600;"
                )
        # --- Power button theme colours ---
        # The PowerButton is custom-painted (not styled by QSS), so we need
        # to explicitly tell it what colours to use for the glyph and backing.
        if hasattr(self, "btn_toggle"):
            if is_dark_preset:
                self.btn_toggle.set_theme_colors(
                    running_color="#37c871",
                    stopped_color="#ff1010",
                    running_hue=135,
                    stopped_hue=-1,
                )
            else:
                self.btn_toggle.set_theme_colors()  # Reset to defaults
        # --- Background ---
        if hasattr(self, "_bg"):
            self._update_bg_mode(self.tabs.currentIndex() if hasattr(self, "tabs") else 0)
        # --- Nav glow ---
        if hasattr(self, "_top_nav") and hasattr(self._top_nav, "_glow"):
            if is_neutral:
                self._top_nav._glow.setColor(QColor(0, 0, 0, 0))
                self._top_nav._glow.setBlurRadius(0)
            else:
                self._top_nav._glow.setColor(QColor(150, 120, 255, 180))
                self._top_nav._glow.setBlurRadius(getattr(self._top_nav, "_base_blur", 26))
        # --- Nav section icons: dark glyphs on the light preset, light ones
        # everywhere else, so they never disappear into the panel. ---
        if hasattr(self, "_top_nav") and hasattr(self._top_nav, "set_icon_color"):
            self._top_nav.set_icon_color(
                "#1a1a1a" if self.current_theme == "light" else "#ffffff")
        # --- Card shadows: keep for the purple theme; disable for flat presets ---
        if hasattr(self, "settings_card"):
            if is_neutral:
                self.settings_card.setGraphicsEffect(None)
            elif self.settings_card.graphicsEffect() is None:
                card_shadow = QGraphicsDropShadowEffect(self.settings_card)
                card_shadow.setBlurRadius(34)
                card_shadow.setOffset(0, 8)
                card_shadow.setColor(QColor(0, 0, 0, 95))
                apply_effect(self.settings_card, card_shadow)
        if hasattr(self, "status_pill"):
            if is_neutral:
                self.status_pill.setGraphicsEffect(None)
            elif self.status_pill.graphicsEffect() is None:
                pill_shadow = QGraphicsDropShadowEffect(self.status_pill)
                pill_shadow.setBlurRadius(24)
                pill_shadow.setOffset(0, 2)
                pill_shadow.setColor(QColor(0, 0, 0, 95))
                apply_effect(self.status_pill, pill_shadow)
        # Neutral themes keep the flat composition and may hide mascot art, but
        # the two action icons are functional affordances rather than optional
        # decoration. 1.9.5 accidentally tied them to the mascot switch, which
        # made both icons disappear in the default Dark and Light presets.
        show_mascot_decor = not is_neutral
        if hasattr(self, "settings_cat"):
            self.settings_cat.setVisible(show_mascot_decor)
        action_deco_active = bool(getattr(self, "_action_deco_active", False))
        for attr, icon_name in (
            ("btn_auto", "auto_select_icon_256.png"),
            ("btn_check", "check_icon_256.png"),
        ):
            btn = getattr(self, attr, None)
            if btn is not None:
                # The unified Home layout paints a larger QLabel icon inside
                # the card. Keep QPushButton's own icon only for the compact
                # fallback layout so the artwork is never duplicated.
                btn.setIcon(QIcon() if action_deco_active else QIcon(asset_path(icon_name)))
                btn.setIconSize(QSize(0, 0) if action_deco_active else QSize(50, 50))
            deco_icon = getattr(self, attr + "_deco_icon", None)
            if deco_icon is not None:
                deco_icon.setVisible(action_deco_active)
        # Update the theme-selector button label (in case it was created
        # before the theme was applied — e.g. on first launch).
        if hasattr(self, "btn_theme_select"):
            self.btn_theme_select.setText(self._current_theme_display_name())
        if hasattr(self, "_settings_pages"):
            self._place_settings_controls(is_dark_preset)
        self._set_power_state(self.runner.is_running() if hasattr(self, "runner") else False)
