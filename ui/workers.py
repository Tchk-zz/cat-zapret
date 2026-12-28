"""Qt worker objects that run blocking tasks off the UI thread."""
from __future__ import annotations

import threading
from typing import List, Optional

from PyQt6.QtCore import QObject, pyqtSignal

from app.auto_selector import AutoSelectResult, AutoSelector
from app.strategy_manager import Strategy
from app.updater import UpdateResult


class AutoSelectWorker(QObject):
    """Runs AutoSelector.run() in a QThread and emits progress/results."""

    progress = pyqtSignal(int, int, str, str)  # index, total, name, phase
    log = pyqtSignal(str)
    finished = pyqtSignal(object)  # AutoSelectResult

    def __init__(
        self,
        selector: AutoSelector,
        strategies: List[Strategy],
        mode: str = "working",
        last_working: Optional[str] = None,
        preferred_order: Optional[List[str]] = None,
    ):
        super().__init__()
        self._selector = selector
        self._strategies = strategies
        self._mode = mode
        # Hints that let the selector try the most likely winner first.
        self._last_working = last_working
        self._preferred_order = preferred_order

    def run(self) -> None:
        def on_progress(idx: int, total: int, strat: Strategy, phase: str) -> None:
            self.progress.emit(idx, total, strat.name, phase)

        result: AutoSelectResult = self._selector.run(
            self._strategies,
            on_progress,
            self._mode,
            last_working=self._last_working,
            preferred_order=self._preferred_order,
        )
        self.finished.emit(result)

    def cancel(self) -> None:
        self._selector.cancel()


class UpdateCheckWorker(QObject):
    """Checks GitHub for a newer strategy release."""

    finished = pyqtSignal(object)  # (status, ReleaseInfo or None)

    def __init__(self, zapret_dir):
        super().__init__()
        self._zapret_dir = zapret_dir

    def run(self) -> None:
        from app import updater

        self.finished.emit(updater.check_update(self._zapret_dir))


class CheckWorker(QObject):
    """Runs a one-off connectivity check off the UI thread."""

    finished = pyqtSignal(object)  # CheckResult

    def __init__(self, timeout: float):
        super().__init__()
        self._timeout = timeout

    def run(self) -> None:
        from app.connectivity import check

        self.finished.emit(check(self._timeout))


class BootstrapWorker(QObject):
    """Downloads the Flowseal zapret bundle on first run, off the UI thread."""

    progress = pyqtSignal(str)
    finished = pyqtSignal(str)  # "ok" or an error message

    def __init__(self, zapret_dir):
        super().__init__()
        self._zapret_dir = zapret_dir

    def run(self) -> None:
        from app import bootstrap

        msg = bootstrap.ensure_zapret(
            self._zapret_dir, progress_cb=lambda m: self.progress.emit(m)
        )
        self.finished.emit(msg)


class UpdateApplyWorker(QObject):
    """Fetch and apply a Zapret release while retaining the active engine state."""

    progress = pyqtSignal(str)
    finished = pyqtSignal(object)

    def __init__(self, zapret_dir, runner, service, release=None):
        super().__init__()
        self._zapret_dir = zapret_dir
        self._release = release
        self._runner = runner
        self._service = service
        self.restart_strategy = None
        self.restart_service = False
        self._cancelled = threading.Event()

    def cancel(self) -> None:
        self._cancelled.set()

    def _pause_engine(self) -> bool:
        if self._cancelled.is_set():
            return False
        if self._runner.is_running():
            self.restart_strategy = self._runner.current_strategy
            self._runner.stop()
            if self._runner.is_running():
                return False
        if self._service.is_running():
            self.restart_service = True
            self._service.stop()
            if not self._service.wait_until_stopped():
                return False
        return True

    def run(self) -> None:
        from app import updater

        try:
            status, release = (
                updater.check_update(self._zapret_dir) if self._release is None
                else ("update", self._release)
            )
            if release is None:
                result = UpdateResult("failed", "Не удалось получить проверенный ZIP из релизов Flowseal на GitHub.")
            elif status == "uptodate":
                result = UpdateResult("unchanged", f"Уже установлен актуальный Zapret от Flowseal ({release.tag}).")
            else:
                result = updater.apply_release(
                    release, self._zapret_dir, on_status=self.progress.emit,
                    before_write=self._pause_engine,
                )
        except Exception as exc:
            result = UpdateResult("repair_required", f"Ошибка обновления: {exc}")
        self.finished.emit(result)


class ListUpdateWorker(QObject):
    """Refresh upstream zapret list/ipset/hosts-template files off the UI thread."""

    progress = pyqtSignal(str)
    finished = pyqtSignal(object)  # app.list_manager.ListUpdateResult

    def __init__(self, zapret_dir):
        super().__init__()
        self._zapret_dir = zapret_dir

    def run(self) -> None:
        try:
            from app import list_manager

            res = list_manager.update_zapret_lists(
                self._zapret_dir, progress_cb=lambda m: self.progress.emit(m)
            )
        except Exception as exc:  # noqa: BLE001
            from app.list_manager import ListUpdateResult
            res = ListUpdateResult(False, message="Ошибка обновления списков: " + str(exc))
        self.finished.emit(res)


class AppSelfUpdateWorker(QObject):
    """Checks our own GitHub releases for a newer Zapret GUI installer.

    Emits a ``(status, release)`` pair so the window can tell "you are up to
    date" apart from "the check failed". Previously both cases arrived as
    ``None`` and a failed check looked like the button did nothing.
    """

    finished = pyqtSignal(object)  # (status, AppRelease|None)

    def run(self) -> None:
        from app import self_updater
        try:
            self.finished.emit(self_updater.check_update())
        except Exception:  # noqa: BLE001
            self.finished.emit(("error", None))


class AppSelfUpdateDownloadWorker(QObject):
    """Downloads the Zapret GUI installer and launches it.

    Emits ``percent`` so the UI can show a real progress bar instead of an
    indeterminate one, and supports cancellation via :meth:`cancel` (used
    when the main window closes mid-download).
    """

    progress = pyqtSignal(str)
    percent = pyqtSignal(int)    # 0-100 download completion
    finished = pyqtSignal(str)   # "ok", "cancelled" or error message

    def __init__(self, release):
        super().__init__()
        self._release = release
        # threading.Event is safe to set from the UI thread while the worker
        # thread reads it inside the download loop.
        self._cancel = threading.Event()

    def cancel(self) -> None:
        """Ask the running download to stop as soon as possible."""
        self._cancel.set()

    def run(self) -> None:
        try:
            from app import self_updater
            msg = self_updater.download_and_launch(
                self._release,
                on_status=lambda m: self.progress.emit(m),
                on_progress=lambda p: self.percent.emit(p),
                should_cancel=self._cancel.is_set,
            )
            self.finished.emit(msg)
        except Exception as exc:  # noqa: BLE001
            self.finished.emit("Ошибка: " + str(exc))
