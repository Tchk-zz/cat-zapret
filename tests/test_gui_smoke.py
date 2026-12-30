"""Smoke tests for the PyQt6 GUI layer (MainWindow).

These tests don't try to validate behaviour — they exist to catch REGRESSIONS
in code that the existing logic-only test modules (``test_tg_proxy_logic.py``
and friends) cannot
reach:

  * every theme in the catalog can be applied via ``_apply_theme`` without
    raising (covers QSS substitution, image loading, palette propagation);
  * tab switching works for every tab index (covers ``_fade_current_tab``,
    ``_update_bg_mode``, lazy widget creation);
  * the language toggle (ru ↔ en) doesn't crash on a fully-built window;
  * the TG proxy tab's DC IP override field round-trips through the runner.

All tests run OFFLINE on the Linux sandbox by stubbing out:

  * ``bootstrap._ensure_ready`` — never downloads zapret;
  * ``MainWindow.check_updates_async`` — no
    network calls;
  * ``QSystemTrayIcon.show`` — there is no system tray on the CI host.

We require PyQt6 + pytest-qt. The tests are skipped automatically if either
is missing, so they don't break a plain ``python -m unittest`` run on a dev
machine that hasn't installed pytest-qt yet.
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    import pytest
except ModuleNotFoundError:  # ``python -m unittest discover`` without dev deps.
    import unittest
    raise unittest.SkipTest("pytest is not installed; GUI smoke tests skipped")

# Skip the whole module if PyQt6 isn't importable. The runtime dependency
# is declared in requirements.txt; on a dev box without it, the GUI tests
# can't run at all.
pytest.importorskip("PyQt6")
pytest.importorskip("pytestqt")

from PyQt6.QtWidgets import QApplication  # noqa: E402

# Make sure the project root is on sys.path so `from app...` / `from ui...`
# work even when pytest is invoked from a different cwd.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from app.config import AppConfig  # noqa: E402
from ui.themes_catalog import theme_ids  # noqa: E402


# --- shared fixtures --------------------------------------------------------

@pytest.fixture(scope="session")
def qapp():
    """A single QApplication shared across all tests in the session.

    pytest-qt provides its own ``qapp`` fixture, but only if no QApplication
    exists yet. We create one here so the tests work even when pytest-qt's
    fixture isn't picked up (e.g. when the tests are run via ``python -m
    pytest`` without the plugin loaded).
    """
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False)
    yield app


@pytest.fixture
def isolated_env(tmp_path, monkeypatch):
    """Isolate per-user data + config so tests can't trample a real install.

    Sets ``LOCALAPPDATA`` (used by AppConfig.default_data_dir) to a temp
    dir and ensures the bundled-zapret auto-detection doesn't pick up a
    real install next to the project.
    """
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    return tmp_path


@pytest.fixture
def main_window(qapp, isolated_env, monkeypatch):
    """Build a MainWindow WITHOUT triggering the first-run bootstrap
    download or any background update checks.

    The window is constructed with ``start_minimized=False`` (so it doesn't
    hide itself), and every network/background path that fires on a real
    launch is stubbed out. The fixture yields the window and properly
    tears it down (cancels timers, stops the TG runner, etc.) at the end
    so we don't leak QTimers between tests.
    """
    # Stub out the bootstrap + update paths so no network I/O happens.
    from app import bootstrap
    from ui import main_window as mw_mod

    monkeypatch.setattr(bootstrap, "is_installed", lambda *_: False)
    # _ensure_ready would normally call _start_bootstrap which spawns a
    # QThread; replace it with a no-op so the window stays in a clean
    # "no zapret installed yet" state.
    monkeypatch.setattr(mw_mod.MainWindow, "_ensure_ready", lambda self: None)
    monkeypatch.setattr(mw_mod.MainWindow, "check_updates_async", lambda self: None)
    monkeypatch.setattr(mw_mod.MainWindow, "_tg_restore_state", lambda self: None)
    # Tray icon — show() requires a system tray; on headless CI it would
    # warn. Stubbed at the Tray class level so the MainWindow still gets a
    # Tray instance, just without the visible icon.
    from ui.tray import Tray
    monkeypatch.setattr(Tray, "show", lambda self: None)

    config = AppConfig.load()
    win = mw_mod.MainWindow(config, start_minimized=False)
    try:
        yield win
    finally:
        # Clean shutdown so QTimers don't leak into the next test.
        # Order matters: stop timers → stop engines → drop refs → process
        # pending events so Qt can safely tear down widget tree.
        try:
            if hasattr(win, "_status_timer"):
                win._status_timer.stop()
        except Exception:
            pass
        try:
            win._force_quit = True
            win._user_stop = True
            win.runner.stop()
            win.tg_runner.stop()
            win.tg_runner.wait_for_stop(timeout=2.0)
        except Exception:
            pass
        try:
            win.hide()
            win.deleteLater()
        except Exception:
            pass
        # Process pending deleteLater() calls so the widget tree is gone
        # before the next test creates a fresh MainWindow. Without this
        # PyQt6 sometimes holds stale references that lead to a segfault
        # on interpreter shutdown when ddtrace is present.
        try:
            qapp.processEvents()
        except Exception:
            pass


# --- tests ------------------------------------------------------------------

def test_dark_cat_animation_and_theme_restore(main_window):
    win = main_window
    win.current_theme = "dark"
    win._apply_theme()
    win._set_power_state(False)
    sleeping = win.home_cat.pixmap().cacheKey()
    bounds = win.home_cat.geometry()
    win._set_power_state(True)
    assert win.home_cat.geometry() == bounds
    assert win.home_cat.pixmap().cacheKey() != sleeping
    win._set_dark_auto_panel_active(True)
    movie = win._search_movie
    assert movie.state() == movie.MovieState.Running
    assert movie.jumpToNextFrame()
    image = win.home_cat.pixmap().toImage()
    assert image.pixelColor(0, 0).alpha() == 0
    assert image.pixelColor(image.width() // 2, image.height() // 2).alpha() == 255
    win._set_dark_auto_panel_active(False)
    assert movie.state() == movie.MovieState.NotRunning
    assert win.home_cat.pixmap().cacheKey() == sleeping
    for theme in ("light", "purple"):
        win.current_theme = theme
        win._apply_theme()
        assert win.home_cat.geometry() == win._classic_cat_geometry
        assert win.home_cat.pixmap().cacheKey() == win._home_cat_scaled("open", 256, 185).cacheKey()


def test_home_cat_follows_cursor_only_when_awake_and_visible(main_window, monkeypatch):
    from PyQt6.QtCore import QPoint
    from ui import home_cat

    win = main_window
    win.show()
    win.tabs.setCurrentIndex(0)
    win._toggle_theme("dark")
    cat = win.home_cat
    now = 10.0
    cursor = QPoint(-300, -100)

    class Cursor:
        @staticmethod
        def pos():
            return cat.mapToGlobal(cursor)

    monkeypatch.setattr(home_cat, "QCursor", Cursor)
    monkeypatch.setattr(home_cat, "monotonic", lambda: now)
    win._set_power_state(False)
    assert not cat._timer.isActive()
    win._set_power_state(True)
    cat._lids.setCurrentTime(cat._lids.duration())
    assert cat._timer.isActive()
    now += .3
    cat._tick()
    assert cat._offset.x() < 0 and cat._offset.y() < 0
    left = cat.grab().toImage()
    deadline = cat._next_blink
    win._set_power_state(True)  # periodic status refresh
    assert cat._next_blink == deadline
    cursor = QPoint(600, 400)
    now += .3
    cat._tick()
    assert cat._offset.x() > 0 and cat._offset.y() > 0
    right = cat.grab().toImage()
    assert left != right
    now = deadline
    cat._tick()
    assert cat._blink == 1 and cat.grab().toImage() != right
    now += .3
    cat._tick()
    assert cat._blink == 0 and cat._next_blink > now

    win.tabs.setCurrentIndex(1)
    assert not cat._timer.isActive()
    win.tabs.setCurrentIndex(0)
    assert cat._timer.isActive()
    win._set_dark_auto_panel_active(True)
    assert not cat._timer.isActive()
    win._set_dark_auto_panel_active(False)
    win._set_power_state(True)
    win._set_power_state(False)
    assert not cat._timer.isActive()
    for theme in ("light", "purple"):
        win._toggle_theme(theme)
        win._set_power_state(True)
        assert not cat._timer.isActive()


def test_dark_home_cat_closes_eyes_before_sleep_and_can_reverse(main_window):
    win = main_window
    win.show()
    win.tabs.setCurrentIndex(0)
    win._toggle_theme("dark")
    cat = win.home_cat
    win._set_power_state(True)
    cat._lids.setCurrentTime(cat._lids.duration())
    awake = cat.grab().toImage()
    win._set_power_state(False)
    assert cat.closing and not cat._timer.isActive()
    cat._lids.setCurrentTime(cat._lids.duration() // 2)
    halfway = cat.grab().toImage()
    assert halfway != awake and not win.sleep_z._sleeping
    win._set_power_state(False)
    assert cat._blink == pytest.approx(.5)
    win._set_power_state(True)
    assert cat._blink == pytest.approx(.5)
    cat._lids.setCurrentTime(cat._lids.duration())
    assert cat._blink == 0 and cat._timer.isActive()
    assert not win.sleep_z._sleeping
    win._set_power_state(False)
    cat._lids.setCurrentTime(cat._lids.duration())
    assert not cat.closing and win.sleep_z._sleeping
    assert cat.grab().toImage() != halfway


def test_sleeping_head_moves_without_paws_and_wakes_in_stages(main_window):
    win = main_window
    win.show()
    win.tabs.setCurrentIndex(0)
    win._toggle_theme("dark")
    cat = win.home_cat
    win._set_power_state(False)
    breath = cat._breath
    breath.setCurrentTime(0)
    high = cat.grab().toImage()
    breath.setCurrentTime(breath.duration() // 2)
    win._set_power_state(False)
    low = cat.grab().toImage()
    y = round(high.height() * .77)
    assert high != low
    assert high.copy(0, y, high.width(), high.height()-y) == low.copy(0, y, low.width(), low.height()-y)
    win._set_power_state(True)
    assert not win.sleep_z._sleeping and not cat._timer.isActive()
    assert cat.grab().toImage() == low
    for phase, expected in ((.34, .32), (.44, 1), (.46, 1), (.67, .06), (.76, 1), (.79, 1), (1, 0)):
        cat._lids.setCurrentTime(round(cat._lids.duration() * phase))
        win._set_power_state(True)
        assert cat._blink == pytest.approx(expected, abs=.001)
    assert cat._timer.isActive() and cat._drop == 0
    win._set_power_state(False)
    cat._lids.setCurrentTime(cat._lids.duration())
    win.tabs.setCurrentIndex(1)
    assert breath.state() == breath.State.Stopped
    win.tabs.setCurrentIndex(0)
    assert breath.state() == breath.State.Running
    win._set_dark_auto_panel_active(True)
    assert breath.state() == breath.State.Stopped


@pytest.mark.parametrize("left", [True, False])
def test_sleeping_ear_flick_is_local_and_settles_on_wake(main_window, left):
    win = main_window
    win.show()
    win.tabs.setCurrentIndex(0)
    win._toggle_theme("dark")
    win._set_power_state(False)
    cat = win.home_cat
    breath = cat._breath
    breath.setCurrentTime(1000)
    still = cat.grab().toImage()
    cat._left_ear = left
    cat._next_twitch = breath.duration() + 910
    breath.setCurrentTime(breath.duration() + 910)
    breath.setCurrentTime(breath.duration() + 1000)
    moved = cat.grab().toImage()
    w, h = still.width(), still.height()
    x = w // 2 if left else 0
    assert still != moved and cat._ear == 1
    assert still.copy(x, 0, w // 2, h) == moved.copy(x, 0, w // 2, h)
    assert still.copy(0, h // 4, w, h // 2) == moved.copy(0, h // 4, w, h // 2)
    win._set_power_state(True)
    assert cat.grab().toImage() == moved
    cat._lids.setCurrentTime(200)
    assert cat._ear == 0 and breath.state() == breath.State.Stopped


def test_dark_detail_pages_and_shared_proxy_fields(main_window, qapp):
    win = main_window
    win.setFixedSize(1240, 900)
    win.show()
    win._toggle_theme("dark")
    for link, back, index in ((win.btn_home_tg_more, win.btn_tg_back, 4),
                              (win.btn_home_strategy, win.btn_strategy_back, 2)):
        link.click()
        qapp.processEvents()
        assert win.tabs.currentIndex() == index and back.isVisible()
        back.click()
        assert win.tabs.currentIndex() == 0
    win.btn_home_tg_more.click()
    page = win._tg_details
    win.tg_cfworker_edit.setText("worker.example")
    for theme in ("light", "dark", "purple", "dark"):
        win._toggle_theme(theme)
        win.tabs.setCurrentIndex(4)
        qapp.processEvents()
        assert win.btn_tg_back.isVisible() == (theme == "dark")
        for field in (win.btn_tg_toggle, win.cb_tg_autostart, win.btn_tg_open, win.btn_tg_copy,
                      win.btn_tg_rotate, win.btn_tg_update, win.tg_link_field, win.tg_secret_value,
                      win.tg_dc_edit, win.tg_cfproxy_edit, win.tg_cfworker_edit):
            assert field.isVisible()
            assert page.isAncestorOf(field) == (theme == "dark")
        assert win.tg_cfworker_edit.text() == "worker.example"
    for lang in ("en", "ru"):
        win.lang = lang
        win._apply_language()
        assert win.btn_tg_back.text() == ("Back" if lang == "en" else "Назад")
        for size in ((1240, 900), (960, 690)):
            win.setFixedSize(*size)
            qapp.processEvents()
            qapp.processEvents()  # Scroll area relayout after the column count changes.
            assert page.horizontalScrollBar().maximum() == 0
            assert not win.btn_tg_open.geometry().intersects(win.btn_tg_copy.geometry())


def test_dark_home_links_and_navigation(main_window):
    win = main_window
    win.current_theme = "dark"
    win._apply_theme()
    buttons = win._top_nav._buttons
    visible = [button for button in buttons if not button.isHidden()]
    assert visible == [buttons[0], buttons[1], buttons[3]]
    assert all(button.icon().isNull() for button in visible)
    assert len({button.width() for button in visible}) == 1
    for link, index in ((win.btn_home_strategy, 2), (win.btn_home_tg_more, 4)):
        link.click()
        assert win.tabs.currentWidget() is win.tabs.widget(index)
        assert buttons[0].isChecked()
        buttons[0].click()
        assert win.tabs.currentIndex() == 0
    buttons[3].click()
    assert win.tabs.currentIndex() == 3
    for theme in ("light", "purple"):
        win.current_theme = theme
        win._apply_theme()
        assert win.btn_home_strategy.isHidden()
        assert all(not button.isHidden() for button in buttons)
        assert all(win.tabs.isTabVisible(i) for i in range(win.tabs.count()))


def test_main_window_constructs(main_window):
    """MainWindow must construct without raising. This catches import
    errors, typos in objectNames referenced from QSS, and broken
    signal/slot connections — none of which the logic tests exercise."""
    assert main_window.windowTitle() == "Zapret GUI"
    # All 5 tabs must have been added.
    assert main_window.tabs.count() == 5


def test_all_themes_apply_without_error(main_window):
    """Every built-in theme must apply cleanly.

    Catches:
      * QSS substitution bugs (an unknown colour token in DARK_QSS would
        leak through and break the palette);
      * missing background image files (would silently fall back to the
        purple gradient — a regression we already fixed);
      * crash in set_theme_colors() for image themes;
      * crash in the nav glow / shadow reconfiguration.
    """
    for theme_id in theme_ids():
        main_window._toggle_theme(theme_id, checked=True)
        assert main_window.current_theme == theme_id, (
            f"Theme {theme_id!r} did not stick — saved theme is "
            f"{main_window.current_theme!r}"
        )
        # The QSS must be non-empty for every theme.
        qss = main_window.styleSheet()
        assert qss and qss.strip(), f"Theme {theme_id!r} produced empty QSS"


def test_light_theme_action_cards_keep_readable_text_and_icons(main_window):
    """Light cards keep readable labels and both functional action icons."""
    main_window._toggle_theme("light", checked=True)
    for attr in ("btn_auto", "btn_check"):
        title = getattr(main_window, attr + "_deco_title")
        subtitle = getattr(main_window, attr + "_deco_sub")
        icon = getattr(main_window, attr + "_deco_icon")
        assert "#1a1a1a" in title.styleSheet()
        assert "rgba(26, 26, 26" in subtitle.styleSheet()
        assert not icon.isHidden(), "action icon disappeared in the Light theme"
        pixmap = icon.pixmap()
        assert pixmap is not None and not pixmap.isNull()


def test_tab_switching_does_not_crash(main_window):
    """Switching to every tab index must not raise. Catches regressions
    in _fade_current_tab (QGraphicsOpacityEffect) and _update_bg_mode."""
    for idx in range(main_window.tabs.count()):
        main_window.tabs.setCurrentIndex(idx)
        assert main_window.tabs.currentIndex() == idx


def test_language_toggle_round_trip(main_window):
    """Toggling the language ru → en → ru must not crash and must update
    the stored config. The English UI strings come from _TRANSLATIONS; a
    KeyError in the translation table would raise here."""
    assert main_window.lang == "ru"
    main_window._toggle_language()
    assert main_window.lang == "en"
    main_window._toggle_language()
    assert main_window.lang == "ru"


def test_theme_persists_after_window_rebuild(main_window, isolated_env):
    main_window._toggle_theme("dark")
    assert AppConfig.load().theme == "dark"
    main_window._toggle_theme("mist")
    assert AppConfig.load().theme == "purple"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows tg:// handler")
def test_tg_open_waits_for_bound_port(main_window, monkeypatch):
    from app import tg_proxy
    win = main_window
    started, opened = [], []
    monkeypatch.setattr(win, "_tg_start_safe", lambda: started.append(True))
    monkeypatch.setattr("ui.tab_telegram.open_proxy_link", opened.append)
    win.tg_open_in_telegram()
    assert started and not opened
    cfg = tg_proxy.read_config(win._tg_data_dir)
    cfg.port = 42424
    tg_proxy._save_config(win._tg_data_dir, cfg)
    monkeypatch.setattr(win.tg_runner, "is_ready", lambda: True)
    win._tg_verify_started()
    assert opened == [tg_proxy.proxy_link(cfg)]
    assert win.home_tg_port.text() == win.tg_port_value.text() == "42424"
    assert win.tg_secret_value.text() == "dd" + cfg.secret


def test_tg_dc_ip_field_round_trips_to_runner(main_window):
    """Editing the DC IP field on the TG tab must update both the config
    and the runner, so the next proxy start uses the new IPs.

    Note on the default: the field is intentionally left EMPTY on a fresh
    profile. Since tg-ws-proxy v1.8+ an empty value means "auto" — the engine
    maps all known DCs itself, which is the recommended mode. Pre-filling the
    field would silently pin the user to a single hard-coded DC IP.
    """
    assert hasattr(main_window, "tg_dc_edit"), "TG DC IP edit field missing"
    # Default on a clean profile: empty field, no overrides anywhere.
    assert main_window.tg_dc_edit.text() == ""
    assert main_window.config.tg_proxy_dc_ips == []
    # Simulate the user typing a custom value.
    main_window.tg_dc_edit.setText("3:149.154.175.100, 5:91.105.192.100")
    main_window._on_tg_dc_ips_edited()
    # The config must now hold the overrides.
    assert main_window.config.tg_proxy_dc_ips == [
        "3:149.154.175.100", "5:91.105.192.100"
    ]
    # The runner must have picked them up too.
    assert main_window.tg_runner.get_dc_ips() == [
        "3:149.154.175.100", "5:91.105.192.100"
    ]
    # Clearing the field must drop the overrides again (back to "auto").
    main_window.tg_dc_edit.setText("")
    main_window._on_tg_dc_ips_edited()
    assert main_window.config.tg_proxy_dc_ips == []
    assert main_window.tg_runner.get_dc_ips() == []


def test_engine_args_filter_without_roblox_is_passthrough(main_window):
    """_engine_args_filter must return args unchanged when Roblox combine
    is off. Catches a regression where the filter would always inject
    Roblox args (would break every non-Roblox strategy)."""
    main_window.config.roblox_combine = False
    args = ["--wf-tcp=443", "--dpi-desync=fake"]
    out = main_window._engine_args_filter(list(args))
    assert out == args


def test_engine_args_filter_with_roblox_injects_profile(main_window):
    """With roblox_combine on, the filter must merge the Roblox profile
    into the args. We don't check exact arg layout (covered by the logic
    tests for combine_with_roblox) — we only verify the UDP filter and
    ipset appear, proving the merge actually ran."""
    main_window.config.roblox_combine = True
    args = ["--wf-tcp=443", "--dpi-desync=fake"]
    out = main_window._engine_args_filter(list(args))
    joined = " ".join(out)
    assert "--filter-udp=49152-65535" in joined, "Roblox UDP filter missing"
    assert "--ipset-ip=" in joined, "Roblox ipset missing"
    # The original TCP filter must still be there.
    assert "--wf-tcp=443" in joined


def test_tray_menu_has_tg_submenu(main_window):
    """The tray context menu must include a Telegram submenu (added so the
    user can control the proxy from the tray without opening the window).
    Catches a regression where _build_tg_menu fails silently."""
    tray = main_window.tray
    assert hasattr(tray, "tg_menu"), "Tray has no TG submenu"
    assert tray.tg_menu is not None
    # The submenu must have at least the 5 actions we wired up.
    actions = tray.tg_menu.actions()
    assert len(actions) >= 5, (
        f"Tray TG submenu has only {len(actions)} actions, expected >= 5"
    )

def test_dark_settings_controls_fit_and_survive_theme_changes(main_window, qtbot):
    from PyQt6.QtCore import QPoint
    from PyQt6.QtGui import QFont
    from PyQt6.QtWidgets import QFrame
    from ui.theme import load_app_fonts

    win = main_window
    win.setFont(QFont(load_app_fonts()))
    win.show()
    win.tabs.setCurrentIndex(1)
    win._toggle_theme("dark")
    controls = (win.btn_update_app, win.btn_force_update, win.btn_update_lists,
                win.btn_hosts_dialog, win.btn_lang, win.btn_theme_select)
    page = win._settings_dark_page
    for width, height, language, two_columns in (
        (1240, 900, "ru", True),
        (1240, 900, "en", True),
        (940, 700, "ru", False),
    ):
        win.setFixedSize(width, height)
        win.lang = language
        win._apply_language()
        qtbot.wait(60)
        assert page._two_columns is two_columns
        assert win.btn_lang.y() == win.btn_theme_select.y()
        footer = page.findChild(QFrame, "darkSettingsVersions")
        assert footer.width() == page.viewport().width()
        assert footer.geometry().bottom() == page.widget().rect().bottom()
        assert footer.accessibleName() == ("Версии" if language == "ru" else "Versions")
        upper_left, upper_right, lower_left, lower_right = (
            panel.geometry() for panel in page.panels
        )
        if two_columns:
            assert upper_left.top() == upper_right.top()
            assert upper_left.bottom() == upper_right.bottom()
            assert lower_left.top() == lower_right.top()
            assert lower_left.bottom() == lower_right.bottom()
            assert upper_left.left() == lower_left.left()
            assert abs(upper_left.width() - upper_right.width()) <= 1
            assert upper_right.right() == lower_right.right()
            for row, panels in ((upper_left, page.panels[:2]), (lower_left, page.panels[2:])):
                assert row.height() <= max(panel.sizeHint().height() for panel in panels) + 1
            assert lower_left.height() < upper_left.height()
            assert page.verticalScrollBar().maximum() == 0
            assert footer.y() - lower_left.bottom() - 1 == page.content_layout.spacing()
        else:
            assert upper_left.bottom() < upper_right.top() < lower_left.top() < lower_right.top()
        rects = []
        for button in controls:
            rect = button.rect().translated(button.mapTo(page.widget(), QPoint()))
            assert button.isVisible() and button.width() >= button.sizeHint().width()
            assert rect.right() < page.viewport().width()
            assert all(not rect.intersects(existing) for existing in rects)
            rects.append(rect)
    for theme, target in (
        ("light", win._settings_legacy_page),
        ("purple", win._settings_legacy_page),
        ("dark", page),
    ):
        win._toggle_theme(theme)
        assert win._settings_pages.currentWidget() is target
        qtbot.waitUntil(lambda: all(button.isVisible() for button in controls))
        assert (footer._light.state() == footer._light.State.Running) == (target is page)


def test_dark_versions_cat_blinks_and_tracks_the_yarn(main_window, qtbot):
    win = main_window
    win.setFixedSize(1240, 900)
    win.show()
    win.tabs.setCurrentIndex(1)
    win._toggle_theme("dark")
    art = win._settings_dark_page.versions
    qtbot.waitUntil(art.isVisible)
    art.set_versions(("1.9.8", None, "1.7.3"))
    assert "1.9.8" in art.accessibleDescription()
    assert "Zapret —" in art.accessibleDescription()
    assert art._heading.bold()
    art._light.pause()

    def frame(ms):
        art._light.setCurrentTime(ms)
        return art.grab().toImage()

    ball, closed, crest, trough = map(frame, (800, 3200, 4200, 5450))
    scale = ball.width() / 1240

    def region(image, x, y, w, h):
        return image.copy(round(x * scale), round(image.height() - (290 - y) * scale),
                          round(w * scale), round(h * scale))

    for box in ((60, 195, 70, 50), (570, 185, 270, 84)):
        assert region(ball, *box) != region(crest, *box)
    # The nose and ears stay still. Only the eyes should track the glint.
    for box in ((165, 155, 25, 28), (114, 40, 35, 40)):
        assert region(ball, *box) == region(crest, *box) == region(closed, *box)

    def pupil(image):
        # The dark tips of the stars are the only near-black pixels in the eyes.
        points = [(x, y) for y in range(image.height()) for x in range(image.width())
                  if image.pixelColor(x, y).red() < 60]
        if points:
            return tuple(sum(axis) / len(points) for axis in zip(*points))

    offsets = []
    near_paw = frame(1250)
    for box in ((109, 99, 60, 54), (202, 134, 61, 53)):
        assert pupil(region(closed, *box)) is None
        start_x, start_y = pupil(region(ball, *box))
        paw_x, paw_y = pupil(region(near_paw, *box))
        offsets.append((paw_x - start_x, paw_y - start_y))
        end_x, high_y = pupil(region(crest, *box))
        _, low_y = pupil(region(trough, *box))
        assert start_x < end_x
        assert high_y < low_y
    for left, right in zip(*offsets):
        assert abs(left - right) < 1.5

@pytest.mark.parametrize("theme", ["dark", "purple", "light"])
def test_compact_layout(main_window, qapp, theme):
    from PyQt6.QtWidgets import QLabel, QLineEdit

    win = main_window
    win.setFixedSize(960, 690)
    win._toggle_theme(theme)
    win.show()
    for lang in ("ru", "en"):
        win.lang = lang
        win._apply_language()
        for index in range(5):
            win.tabs.setCurrentIndex(index)
            qapp.processEvents()
            page = win.tabs.currentWidget()
            if theme == "dark":
                for label in page.findChildren(QLabel):
                    effect = label.graphicsEffect()
                    assert not (label.isVisible() and effect and effect.isEnabled())
            if index == 3:
                edits = page.findChildren(QLineEdit, "gamesInput")
                assert len(edits) == 2
                for field in edits:
                    assert field.height() >= field.fontMetrics().height()
                    assert field.mapTo(page, field.rect().bottomLeft()).y() < (
                        win.games_note.mapTo(page, win.games_note.rect().topLeft()).y()
                    )
            if index == 4:
                for button in (win.btn_tg_open, win.btn_tg_rotate, win.btn_tg_copy):
                    assert button.fontMetrics().horizontalAdvance(button.text()) <= button.width()


def test_appearance_selection(main_window, qtbot):
    from PyQt6.QtCore import Qt

    win = main_window
    win.show()
    win.tabs.setCurrentIndex(1)
    for theme in ("light", "purple", "dark"):
        for lang in ("ru", "en"):
            for group, key in ((win.btn_theme_select, theme), (win.btn_lang, lang)):
                button = group.buttons[key]
                qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
                qtbot.keyClick(button, Qt.Key.Key_Space)
                assert button.accessibleName() and button.toolTip()
                assert [k for k, b in group.buttons.items() if b.isChecked()] == [key]
            assert (win.current_theme, win.lang) == (theme, lang)
            assert (win.config.theme, win.config.language) == (theme, lang)


def test_filter_conflict_retries_only_on_autostart(main_window, monkeypatch):
    from unittest.mock import Mock
    from ui import window_engine

    win = main_window
    win.config.autostart_strategy = True
    key = win.strategy_combo.currentData()
    pending = []
    popup = Mock()
    monkeypatch.setattr(window_engine, "StyledPopup", popup)
    monkeypatch.setattr(window_engine, "QTimer", Mock(singleShot=lambda ms, cb: pending.append(cb)))
    monkeypatch.setattr(win, "_refresh_status", lambda: None)
    monkeypatch.setattr(win, "_require_installed", lambda: True)
    monkeypatch.setattr(win, "_warn_service_conflict", lambda: True)
    monkeypatch.setattr(win.runner, "start", Mock())
    win.config.tg_proxy_autostart_with_zapret = False
    conflict = "A copy of winws2 is already running with the same filter"
    win._start_with_filter_retry(key)
    for _ in range(2):
        win._on_engine_exited(1, conflict)
        pending.pop()()
    win._on_engine_exited(1, conflict)
    assert not pending and win.runner.start.call_count == 3
    popup.assert_called_once()
    win._start_with_filter_retry(key)
    win._on_engine_exited(1, conflict)
    win.stop_engine()
    pending.pop()()
    assert win.runner.start.call_count == 4
