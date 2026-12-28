"""Tests for built-in themes and persistence."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class ThemeTests(unittest.TestCase):
    def test_only_builtin_presets_are_available(self):
        from ui.themes_catalog import get_theme, theme_ids
        self.assertEqual(set(theme_ids()), {"purple", "light", "dark"})
        self.assertEqual(get_theme("mist").id, "purple")

    def test_get_theme_qss_preset_uses_prebuilt_strings(self):
        """get_theme_qss() for preset themes must return the pre-built QSS
        strings from theme.py (DARK / WIN11_DARK / WIN11_LIGHT)."""
        from ui.themes_catalog import get_theme_qss
        base_qss = {
            "DARK": "DARK_QSS_BODY",
            "WIN11_DARK": "WIN11_DARK_BODY",
            "WIN11_LIGHT": "WIN11_LIGHT_BODY",
        }
        self.assertEqual(get_theme_qss("purple", base_qss), "DARK_QSS_BODY")
        self.assertEqual(get_theme_qss("dark", base_qss), "WIN11_DARK_BODY")
        self.assertEqual(get_theme_qss("light", base_qss), "WIN11_LIGHT_BODY")

    # --- Auto-start bypass on launch ---

    def test_config_has_autostart_strategy_field(self):
        """AppConfig must have an 'autostart_strategy' field defaulting to
        False. This controls whether the bypass engine auto-starts on launch."""
        from app.config import AppConfig
        cfg = AppConfig()
        self.assertFalse(cfg.autostart_strategy,
                         "autostart_strategy must default to False")
        # Must be settable and saveable.
        cfg.autostart_strategy = True
        self.assertTrue(cfg.autostart_strategy)

    def test_config_autostart_strategy_persists(self):
        """autostart_strategy must survive a save/load cycle."""
        with tempfile.TemporaryDirectory() as td, patch(
            "app.config.config_path", return_value=Path(td) / "config.json"
        ):
            from app.config import AppConfig
            cfg = AppConfig()
            cfg.autostart_strategy = True
            cfg.last_working_strategy = "General — ALT"
            cfg.save()
            # Load a fresh instance.
            cfg2 = AppConfig.load()
            self.assertTrue(cfg2.autostart_strategy)
            self.assertEqual(cfg2.last_working_strategy, "General — ALT")


    def test_invalid_settings_are_recovered_per_field(self):
        from app.config import AppConfig
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "config.json"
            with patch("app.config.config_path", return_value=path):
                path.write_text("[]", encoding="utf-8")
                self.assertEqual(AppConfig.load(), AppConfig())
                path.write_text('{"warmup_seconds":"bad","theme":"mist","start_minimized":true}', encoding="utf-8")
                config = AppConfig.load()
                self.assertEqual(config.warmup_seconds, AppConfig().warmup_seconds)
                self.assertEqual(config.theme, "purple")
                self.assertTrue(config.start_minimized)
