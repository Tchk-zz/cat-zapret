import sys
from unittest.mock import MagicMock

import pytest

from app import telegram_client

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows desktop handler")


@pytest.mark.parametrize("name", ["AyuGram.exe", "Telegram.exe", "Custom Fork.exe"])
def test_desktop_handler(tmp_path, monkeypatch, name):
    import winreg
    path = tmp_path / name
    path.touch()
    monkeypatch.setattr(winreg, "OpenKey", MagicMock())
    query = MagicMock(side_effect=[FileNotFoundError(), (f'"{path}"  -- "%1"', 1)])
    monkeypatch.setattr(winreg, "QueryValueEx", query)
    assert telegram_client._registered_client() == path


def test_reject_other_command_templates(monkeypatch):
    import winreg
    monkeypatch.setattr(winreg, "OpenKey", MagicMock())
    query = MagicMock(side_effect=[("Custom.tg", 1), ('"C:\\Windows\\explorer.exe" /other "%1"', 1)])
    monkeypatch.setattr(winreg, "QueryValueEx", query)
    assert telegram_client._registered_client() is None


def test_missing_client_uses_system_handler(monkeypatch):
    opened = []
    monkeypatch.setattr(telegram_client, "_registered_client", lambda: None)
    monkeypatch.setattr(telegram_client.os, "startfile", opened.append)
    telegram_client.open_proxy_link("tg://proxy?server=127.0.0.1")
    assert opened == ["tg://proxy?server=127.0.0.1"]
