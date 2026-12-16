"""Agendador local do backup automático diário."""

from __future__ import annotations

import logging
import threading

from app.core.config import Settings
from app.services import backup_service

logger = logging.getLogger(__name__)

_scheduler_lock = threading.Lock()
_scheduler: BackupScheduler | None = None


class BackupScheduler:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._stop = threading.Event()
        self._check_lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="backup-scheduler", daemon=True
        )
        self._thread.start()

    def _run(self) -> None:
        # Recupera imediatamente uma execução perdida na inicialização.
        self.check_now()
        interval = max(10, int(self.settings.backup_check_interval_seconds))
        while not self._stop.wait(interval):
            self.check_now()

    def check_now(self) -> None:
        if not self._check_lock.acquire(blocking=False):
            return
        try:
            backup_service.run_automatic_if_due(self.settings)
        except Exception:  # pragma: no cover - o agendador não deve morrer
            logger.exception("Falha ao executar o backup automático agendado")
        finally:
            self._check_lock.release()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=10)
        self._thread = None


def start_scheduler(settings: Settings) -> None:
    """Inicia no máximo um agendador por processo."""
    global _scheduler
    if not settings.backup_scheduler_enabled:
        return
    with _scheduler_lock:
        if _scheduler is not None:
            return
        _scheduler = BackupScheduler(settings)
        _scheduler.start()


def stop_scheduler() -> None:
    global _scheduler
    with _scheduler_lock:
        if _scheduler is not None:
            _scheduler.stop()
            _scheduler = None
