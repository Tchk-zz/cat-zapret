"""Pass a local proxy link to the user's Telegram Desktop client."""
import os
from pathlib import Path
import re
import subprocess
import sys


def _registered_client():
    import winreg

    choice = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\tg\UserChoice"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, choice) as key:
            progid = winreg.QueryValueEx(key, "ProgId")[0]
    except OSError:
        progid = "tg"
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, progid + r"\shell\open\command") as key:
            command = winreg.QueryValueEx(key, None)[0]
    except OSError:
        return None
    # Accept only Telegram Desktop's URL contract. Never execute a registry
    # command line or append the secret to an arbitrary shell command.
    match = re.fullmatch(r'\s*"([^"]+\.exe)"\s+--\s+"%1"\s*', command, re.I)
    if not match:
        return None
    path = Path(match[1])
    if path.drive and len(path.drive) == 2 and path.is_absolute() and path.is_file():
        return path
    return None


def open_proxy_link(link: str) -> None:
    if sys.platform != "win32":
        subprocess.Popen(["xdg-open", link])
        return
    client = _registered_client()
    if client:
        try:
            # Use the desktop shell, not the elevated PyInstaller process:
            # the fork must inherit the user's Qt environment and privileges.
            from win32com.client import Dispatch
            desktop = Dispatch("Shell.Application").Windows().FindWindowSW(0, 0, 8, 0, 1)
            desktop.Document.Application.ShellExecute(
                str(client), subprocess.list2cmdline(["--", link]), str(client.parent), "open", 1)
            return
        except Exception:
            # Shell automation is unavailable on some Windows installations.
            # Do not log COM exceptions, which may contain the proxy key.
            pass
    os.startfile(link)
