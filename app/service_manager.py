"""Manage Windows service state through the Service Control Manager."""
from __future__ import annotations

import subprocess
import time
import sys
from pathlib import Path
from .engine import engine_path
from typing import Optional

IS_WINDOWS = sys.platform.startswith("win")
SERVICE_NAME = "zapret"
_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0
# sc.exe / schtasks.exe write to the console using the OEM code page (cp866 on
# ru-RU Windows), not UTF-8. Their output is shown to the user verbatim by
# install() / start() / stop() / remove(), so decoding it wrong turned every
# Russian error message into mojibake. app/process_runner.py does the same for
# winws.exe.
_OEM_ENCODING = "cp866" if IS_WINDOWS else None


class ServiceManager:
    # Status queries are cached for this long so the 2-second status timer
    # doesn't spawn `sc.exe` every tick (which causes noticeable UI lag on
    # domain-joined / slow machines).
    _STATUS_TTL = 15.0  # seconds

    def __init__(self, zapret_dir: Path):
        self.zapret_dir = Path(zapret_dir)
        self._status_cache: Optional[str] = None  # "installed" / "running" / "stopped" / "absent"
        self._status_cached_at: float = 0.0

    # --- helpers -----------------------------------------------------------
    def _run(self, args, **kw) -> subprocess.CompletedProcess:
        kw.setdefault("timeout", 8)
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding=_OEM_ENCODING,
            errors="replace",
            creationflags=_NO_WINDOW,
            **kw,
        )

    def _refresh_status(self) -> str:
        """Query `sc` once and cache the result for `_STATUS_TTL` seconds."""
        import time as _time

        now = _time.monotonic()
        if self._status_cache is not None and (now - self._status_cached_at) < self._STATUS_TTL:
            return self._status_cache
        if not IS_WINDOWS:
            self._status_cache = "absent"
        else:
            try:
                res = self._run(["sc", "query", SERVICE_NAME])
            except (OSError, subprocess.TimeoutExpired):
                return self._status_cache or "unknown"
            out = (res.stdout or "")
            if res.returncode != 0:
                self._status_cache = "absent" if res.returncode == 1060 or "1060" in out else "unknown"
            elif "STOP_PENDING" in out or "START_PENDING" in out:
                self._status_cache = "pending"
            elif "RUNNING" in out:
                self._status_cache = "running"
            else:
                self._status_cache = "stopped"
        self._status_cached_at = now
        return self._status_cache

    def invalidate_status(self) -> None:
        """Force the next status query to actually hit `sc` (after install/remove)."""
        self._status_cache = None
        self._status_cached_at = 0.0

    # --- status ------------------------------------------------------------
    def is_installed(self) -> bool:
        return self._refresh_status() in ("running", "stopped")

    def is_running(self) -> bool:
        return self._refresh_status() == "running"

    def wait_until_stopped(self, timeout: float = 5.0) -> bool:
        deadline = time.monotonic() + timeout
        while True:
            self.invalidate_status()
            if self._refresh_status() in ("stopped", "absent"):
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.2)

    def status_text(self) -> str:
        state = self._refresh_status()
        if state in ("unknown", "pending"):
            return "статус недоступен"
        if state == "absent":
            return "\u043d\u0435 \u0443\u0441\u0442\u0430\u043d\u043e\u0432\u043b\u0435\u043d\u0430" if IS_WINDOWS else "\u0434\u043e\u0441\u0442\u0443\u043f\u043d\u043e \u0442\u043e\u043b\u044c\u043a\u043e \u0432 Windows"
        return "\u0440\u0430\u0431\u043e\u0442\u0430\u0435\u0442" if state == "running" else "\u043e\u0441\u0442\u0430\u043d\u043e\u0432\u043b\u0435\u043d\u0430"

    # --- install / remove --------------------------------------------------
    def install(self, strategy=None, on_pre_start=None) -> str:
        """Register the selected engine command directly with the SCM."""
        if not IS_WINDOWS:
            return "Служба доступна только в Windows."
        winws = engine_path(self.zapret_dir)
        if not winws.exists():
            return "\u041d\u0435 \u043d\u0430\u0439\u0434\u0435\u043d winws.exe \u0434\u043b\u044f \u0443\u0441\u0442\u0430\u043d\u043e\u0432\u043a\u0438 \u0441\u043b\u0443\u0436\u0431\u044b."
        if getattr(strategy, "engine", winws.name) != winws.name:
            return f"Стратегия несовместима с {winws.name}."
        args = list(getattr(strategy, "args", None) or [])
        if not args:
            return "\u041d\u0435 \u0432\u044b\u0431\u0440\u0430\u043d\u0430 \u0441\u0442\u0440\u0430\u0442\u0435\u0433\u0438\u044f \u0434\u043b\u044f \u0441\u043b\u0443\u0436\u0431\u044b."
        if on_pre_start is not None:
            try:
                on_pre_start()
            except Exception as exc:
                return f"Не удалось остановить движок: {exc}"

        bin_path = '"' + str(winws) + '" ' + subprocess.list2cmdline(args)
        # Replace any previous registration so a new strategy takes effect.
        self._run(["sc", "stop", SERVICE_NAME])
        self._run(["sc", "delete", SERVICE_NAME])
        res = self._run([
            "sc", "create", SERVICE_NAME,
            "binPath=", bin_path,
            "start=", "auto",
            "DisplayName=", "Zapret DPI bypass",
        ])
        out = (res.stdout or "") + (res.stderr or "")
        if res.returncode != 0:
            self.invalidate_status()
            return out or f"Код ошибки: {res.returncode}"
        start = self._run(["sc", "start", SERVICE_NAME])
        out += (start.stdout or "") + (start.stderr or "")
        self.invalidate_status()
        return out or "\u0421\u043b\u0443\u0436\u0431\u0430 \u0443\u0441\u0442\u0430\u043d\u043e\u0432\u043b\u0435\u043d\u0430."

    def start(self) -> str:
        """Start the already installed zapret service."""
        if not IS_WINDOWS:
            return "Служба доступна только в Windows."
        res = self._run(["sc", "start", SERVICE_NAME])
        self.invalidate_status()
        return (res.stdout or "") + (res.stderr or "") or ("Служба запущена." if res.returncode == 0 else f"Код ошибки: {res.returncode}")

    def stop(self) -> str:
        """Stop the running service (without removing it)."""
        if not IS_WINDOWS:
            return "\u0421\u043b\u0443\u0436\u0431\u0430 \u0434\u043e\u0441\u0442\u0443\u043f\u043d\u0430 \u0442\u043e\u043b\u044c\u043a\u043e \u0432 Windows."
        res = self._run(["sc", "stop", SERVICE_NAME])
        self.invalidate_status()
        return (res.stdout or "") + (res.stderr or "") or "\u0421\u043b\u0443\u0436\u0431\u0430 \u043e\u0441\u0442\u0430\u043d\u043e\u0432\u043b\u0435\u043d\u0430."

    def remove(self) -> str:
        if not IS_WINDOWS:
            return "\u0421\u043b\u0443\u0436\u0431\u0430 \u0434\u043e\u0441\u0442\u0443\u043f\u043d\u0430 \u0442\u043e\u043b\u044c\u043a\u043e \u0432 Windows."
        self._run(["sc", "stop", SERVICE_NAME])
        res = self._run(["sc", "delete", SERVICE_NAME])
        self.invalidate_status()
        return (res.stdout or "") + (res.stderr or "")
