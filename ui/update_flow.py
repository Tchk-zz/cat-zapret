"""Qt workflows for component, list and application updates."""

from __future__ import annotations

import time

from PyQt6.QtCore import QThread, QTimer
from PyQt6.QtWidgets import QMessageBox

from app import list_manager

from .widgets_popups import StyledPopup
from .workers import (
    AppSelfUpdateDownloadWorker,
    AppSelfUpdateWorker,
    ListUpdateWorker,
    UpdateApplyWorker,
    UpdateCheckWorker,
)


class UpdateFlowMixin:
    """Check for, download and apply zapret and application updates."""

    # ------------------------------------------------------------- updates
    def check_updates_async(self) -> None:
        if self._shutdown_requested or self._update_thread is not None:
            return
        self._zapret_manual_requested = False
        worker = UpdateCheckWorker(self.zapret_dir)
        self._update_thread = QThread(self)
        self._update_worker = worker
        worker.moveToThread(self._update_thread)
        self._update_thread.started.connect(worker.run)
        worker.finished.connect(self._on_update_checked)
        self._update_thread.start()

    def _on_update_checked(self, result) -> None:
        self._update_thread.quit()
        self._update_thread.wait()
        self._update_thread = None
        self._update_worker = None
        if self._shutdown_requested:
            return
        status, release = result
        manual = self._zapret_manual_requested
        self._zapret_manual_requested = False
        if status == "error":
            message = "Не удалось получить проверенный ZIP из релизов Flowseal на GitHub."
            self._log("[Flowseal] " + message)
            if manual:
                QMessageBox.warning(self, self._msg_title("Обновление Zapret"), self._msg_text(message))
            return
        if status == "uptodate":
            message = f"Уже установлен актуальный Zapret от Flowseal ({release.tag})."
            self._log("[Flowseal] " + message)
            if manual:
                QMessageBox.information(self, self._msg_title("Обновление Zapret"), self._msg_text(message))
            return
        if manual:
            self._apply_update_async(release)
            return
        ans = QMessageBox.question(
            self, self._msg_title("Обновление Zapret"),
            self._msg_text(f"У Flowseal доступен Zapret {release.tag}. Скачать и обновить компоненты?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            # Download + apply on a worker thread (the same path as the manual
            # "Обновить zapret" button). Doing it synchronously here froze the
            # whole UI for the duration of the download.
            self._apply_update_async(release)

    def force_update_zapret(self) -> None:
        """Download the latest zapret release and rebuild the catalog from it."""
        if isinstance(getattr(self, "_update_worker", None), UpdateCheckWorker):
            self._zapret_manual_requested = True
            return
        self._apply_update_async()

    def _apply_update_async(self, release=None) -> None:
        if self._shutdown_requested or self._update_thread is not None:
            return
        if self._auto_thread or self._list_update_thread or self._bootstrap_thread:
            QMessageBox.information(self, self._msg_title("Обновление"), self._t("Дождитесь окончания текущей операции."))
            return
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)  # indeterminate
        self.progress_label.setText(self._t("Обновление zapret..."))
        self._set_busy(True)
        worker = UpdateApplyWorker(self.zapret_dir, self.runner, self.service, release)
        self._update_thread = QThread(self)
        self._update_worker = worker
        worker.moveToThread(self._update_thread)
        self._update_thread.started.connect(worker.run)
        worker.progress.connect(self._set_progress_label)
        worker.progress.connect(self._append_log)
        worker.finished.connect(self._on_force_update_finished)
        self._update_thread.start()

    def _on_force_update_finished(self, result) -> None:
        worker = self._update_worker
        self._update_thread.quit()
        self._update_thread.wait()
        self._update_thread = None
        self._update_worker = None
        self.progress.setRange(0, 100)
        self.progress.setVisible(False)
        self._set_busy(False)
        self._log("[Flowseal] " + result.message)
        if self._shutdown_requested:
            return
        old_engine = worker._runner.winws_path.name
        self.reload_strategies()
        restart_error = ""
        if result.status in ("updated", "failed", "unchanged"):
            try:
                if worker.restart_strategy is not None and not self.runner.is_running():
                    previous = worker.restart_strategy
                    strategy = self.manager.get(previous.key) if result.status == "updated" else previous
                    if strategy is None:
                        raise RuntimeError(self._t("Прежняя стратегия отсутствует в новом каталоге."))
                    self.runner.start(strategy)
                if worker.restart_service and not self.service.is_running():
                    if old_engine != self.manager.winws_path().name:
                        raise RuntimeError("После смены ядра службу Zapret нужно заново настроить под winws2.exe.")
                    self._log("[служба] " + self.service.start().strip())
                    if not self.service.is_running():
                        raise RuntimeError(self._t("Служба не запустилась."))
            except Exception as exc:
                restart_error = "\n\n" + self._t("Не удалось восстановить работу Zapret: ") + str(exc)
                self._log(restart_error.strip())
        self._refresh_status()
        show = QMessageBox.information if result.status in ("updated", "unchanged") and not restart_error else QMessageBox.warning
        show(self, self._msg_title("Обновление Zapret"), self._msg_text(result.message) + restart_error)

    # --------------------------------------------------- app self-update
    def _check_app_update_silent(self) -> None:
        """Called automatically on launch -- does not pop up if already up to date."""
        self.check_app_update_async(silent=True)

    def check_app_update_async(self, silent: bool = False) -> None:
        """Check the Cat Zapret repository for a newer installer."""
        if self._shutdown_requested:
            return
        if getattr(self, "_app_update_thread", None) is not None:
            if not silent and isinstance(self._app_update_worker, AppSelfUpdateWorker):
                self._app_update_silent = False
            return
        worker = AppSelfUpdateWorker()
        thread = QThread(self)
        self._app_update_thread = thread
        self._app_update_worker = worker
        self._app_update_silent = silent
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_app_update_checked)
        thread.start()

    def _on_app_update_checked(self, result) -> None:
        if self._shutdown_requested:
            return
        if self._app_update_thread is not None:
            self._app_update_thread.quit()
            self._app_update_thread.wait()
            self._app_update_thread = None

        self._app_update_worker = None
        silent = getattr(self, "_app_update_silent", False)

        # The worker sends (status, release). Older call sites may still pass a
        # bare release object or None, so accept both shapes.
        if isinstance(result, tuple):
            status, release = result
        else:
            status, release = ("uptodate" if result is None else "update"), result

        if status == "error":
            # Do not stay silent on a failed check -- that looked like the
            # "Обновить приложение" button was broken.
            self._log("[обновление] не удалось проверить обновления Zapret GUI")
            if not silent:
                QMessageBox.warning(
                    self,
                    self._msg_title("Обновление приложения"),
                    self._msg_text(
                        "Не удалось получить проверенный установщик из релизов Tchk-zz/cat-zapret на GitHub."
                    ),
                )
            return

        if release is None:
            # No newer version found
            if not silent:
                from app.self_updater import local_version
                cur = local_version() or "?"
                QMessageBox.information(
                    self,
                    self._msg_title("Обновление приложения"),
                    self._msg_text(
                        f"\u0423 \u0432\u0430\u0441 \u0443\u0441\u0442\u0430\u043d\u043e\u0432\u043b\u0435\u043d\u0430 \u043f\u043e\u0441\u043b\u0435\u0434\u043d\u044f\u044f \u0432\u0435\u0440\u0441\u0438\u044f Zapret GUI \u2014 {cur}.\n\n"
                        "\u041e\u0431\u043d\u043e\u0432\u043b\u0435\u043d\u0438\u0435 \u043d\u0435 \u0442\u0440\u0435\u0431\u0443\u0435\u0442\u0441\u044f."
                    ),
                )
            return

        # Newer version available
        from app.self_updater import local_version
        cur = local_version() or "?"
        ans = QMessageBox.question(
            self,
            self._msg_title("\u041e\u0431\u043d\u043e\u0432\u043b\u0435\u043d\u0438\u0435 \u043f\u0440\u0438\u043b\u043e\u0436\u0435\u043d\u0438\u044f"),
            self._msg_text(
                f"\u0414\u043e\u0441\u0442\u0443\u043f\u043d\u0430 \u043d\u043e\u0432\u0430\u044f \u0432\u0435\u0440\u0441\u0438\u044f Zapret GUI: {release.tag}\n"
                f"\u0423\u0441\u0442\u0430\u043d\u043e\u0432\u043b\u0435\u043d\u043d\u0430\u044f: {cur}\n\n"
                "\u0421\u043a\u0430\u0447\u0430\u0442\u044c \u0438 \u0437\u0430\u043f\u0443\u0441\u0442\u0438\u0442\u044c \u0443\u0441\u0442\u0430\u043d\u043e\u0432\u0449\u0438\u043a?"
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._app_download_and_launch(release)

    def _app_download_and_launch(self, release) -> None:
        """Download the installer in a worker thread and launch it."""
        if getattr(self, "_app_update_thread", None) is not None:
            return
        worker = AppSelfUpdateDownloadWorker(release)
        thread = QThread(self)
        self._app_update_thread = thread
        self._app_update_worker = worker
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._append_log)
        worker.percent.connect(self._on_app_download_percent)
        worker.finished.connect(self._on_app_download_finished)
        self.progress.setVisible(True)
        # Real 0-100 progress: the worker reports actual bytes downloaded
        # instead of an indeterminate bar that told the user nothing.
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress_label.setText("\u0417\u0430\u0433\u0440\u0443\u0437\u043a\u0430 \u043e\u0431\u043d\u043e\u0432\u043b\u0435\u043d\u0438\u044f...")
        thread.start()

    def _on_app_download_percent(self, pct: int) -> None:
        """Update the progress bar and caption as the installer downloads."""
        self.progress.setValue(pct)
        self.progress_label.setText(
            "\u0417\u0430\u0433\u0440\u0443\u0437\u043a\u0430 \u043e\u0431\u043d\u043e\u0432\u043b\u0435\u043d\u0438\u044f... {}%".format(pct)
        )

    def _on_app_download_finished(self, msg: str) -> None:
        if self._shutdown_requested:
            return
        if self._app_update_thread is not None:
            self._app_update_thread.quit()
            self._app_update_thread.wait()
            self._app_update_thread = None
        self.progress.setRange(0, 100)
        self.progress.setVisible(False)
        if msg == "cancelled":
            # The user closed the app mid-download; no dialog to show.
            return
        if msg == "ok":
            QMessageBox.information(
                self,
                self._msg_title("Обновление приложения"),
                self._msg_text(
                    "Установка запущена в фоновом режиме, без окон и лишних кликов.\n\n"
                    "Приложение автоматически перезапустится через несколько секунд, "
                    "и появится окно со списком изменений."
                ),
            )
        else:
            QMessageBox.warning(
                self,
                self._msg_title("\u041e\u0431\u043d\u043e\u0432\u043b\u0435\u043d\u0438\u0435 \u043f\u0440\u0438\u043b\u043e\u0436\u0435\u043d\u0438\u044f"),
                self._msg_text(msg),
            )

    def _check_pending_update_changelog(self) -> None:
        """Show a "что нового" popup right after a silent self-update.

        Runs once, very early in ``MainWindow.__init__``. If
        ``app.self_updater.download_and_launch`` just ran a silent installer,
        installer.iss relaunches ZapretGUI.exe on its own -- this is that
        fresh process's only chance to explain what changed, since the
        installer itself never showed a single window.
        """
        from app.self_updater import take_pending_changelog
        info = take_pending_changelog()
        if not info:
            return
        version = str(info.get("version") or info.get("tag") or "?")
        notes = str(info.get("notes") or "").strip()
        if not notes:
            notes = "Список изменений для этой версии не опубликован."
        popup = StyledPopup(
            f"Обновлено до версии {version}", notes, self, ok_text="Отлично!"
        )
        popup.exec()

    # --------------------------------------------------- domain list updates

    def _toggle_auto_update_lists(self, on: bool) -> None:
        self.config.auto_update_lists = bool(on)
        self.config.save()

    def _maybe_auto_update_lists(self) -> None:
        try:
            if not getattr(self.config, "auto_update_lists", True):
                return
            interval = int(getattr(self.config, "list_update_interval_hours", 24) or 24)
            last = int(getattr(self.config, "last_lists_update", 0) or 0)
            if list_manager.should_auto_update_lists(last, interval):
                # Delay a little so first-run UI/auto-start is not blocked by GitHub.
                QTimer.singleShot(6500, lambda: self._start_list_update(manual=False))
        except Exception:
            pass

    def force_update_lists(self) -> None:
        self._start_list_update(manual=True)

    def _start_list_update(self, manual: bool = False) -> None:
        if self._shutdown_requested or self._list_update_thread or self._update_thread or self._auto_thread:
            return
        if not self._require_installed():
            return
        if manual:
            self.progress.setVisible(True)
            self.progress.setRange(0, 0)
            self.progress_label.setText(self._t("Обновление zapret..."))
            self._set_busy(True)
        worker = ListUpdateWorker(self.zapret_dir)
        thread = QThread(self)
        self._list_update_thread = thread
        self._list_update_worker = worker
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._append_log)
        worker.finished.connect(lambda res, m=manual: self._on_lists_update_finished(res, m))
        thread.start()

    def _on_lists_update_finished(self, res, manual: bool) -> None:
        if self._shutdown_requested:
            return
        if self._list_update_thread is not None:
            self._list_update_thread.quit()
            self._list_update_thread.wait()
            self._list_update_thread = None
            self._list_update_worker = None
        if manual:
            self.progress.setRange(0, 100)
            self.progress.setVisible(False)
            self._set_busy(False)
        msg = getattr(res, "message", str(res))
        ok = bool(getattr(res, "ok", False))
        self._log("[lists] " + msg)
        changed = int(getattr(res, "updated", 0) or 0)
        if ok:
            self.config.last_lists_update = int(time.time())
            self.config.save()
            if changed > 0:
                self._reload_domain_files()
                self._restart_engine_fresh()
        if manual:
            if ok:
                QMessageBox.information(self, self._msg_title("Обновление"), self._msg_text(msg))
            else:
                QMessageBox.warning(self, self._msg_title("Обновление"), self._msg_text(msg))
