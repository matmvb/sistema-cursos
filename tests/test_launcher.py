"""Testes de inicialização, prontidão, lock, encerramento e erros do launcher."""

from __future__ import annotations

import logging
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

import launcher
from app.core.config import Settings, get_settings

ROOT = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _settings(tmp_path, port: int) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        port=port,
        log_to_file=False,
        backup_scheduler_enabled=False,
    )


def _ready_payload() -> dict:
    return {
        "status": "ok",
        "app": "Sistema de Gestão de Cursos",
        "version": "0.1.0",
        "database": {"ok": True, "schema_revision": "0005_attendance"},
    }


def _no_logging(_settings) -> None:
    return None


class _FakeUvicorn:
    def __init__(self, exc=None):
        self.calls: list[tuple[object, dict]] = []
        self.exc = exc

    def run(self, app, **kwargs):
        self.calls.append((app, kwargs))
        if self.exc is not None:
            raise self.exc


def test_probe_health_classifies_own_foreign_unhealthy_and_stopped(monkeypatch, tmp_path):
    settings = _settings(tmp_path, 8123)

    monkeypatch.setattr(launcher, "port_is_open", lambda _port: False)
    assert launcher.probe_health(settings) == ("stopped", None)

    monkeypatch.setattr(launcher, "port_is_open", lambda _port: True)
    monkeypatch.setattr(launcher, "fetch_health", lambda _port: (200, {"status": "ok"}))
    assert launcher.probe_health(settings) == ("foreign", None)

    own = _ready_payload()
    monkeypatch.setattr(launcher, "fetch_health", lambda _port: (200, own))
    assert launcher.probe_health(settings) == ("ready", own)

    unhealthy = {**own, "status": "degraded"}
    monkeypatch.setattr(launcher, "fetch_health", lambda _port: (503, unhealthy))
    assert launcher.probe_health(settings) == ("unhealthy", unhealthy)


def test_open_when_ready_waits_and_opens_browser_once(monkeypatch, tmp_path):
    settings = _settings(tmp_path, 8123)
    entries = iter(
        [
            ("stopped", None),
            ("unhealthy", {"status": "degraded"}),
            ("ready", _ready_payload()),
            ("ready", _ready_payload()),
        ]
    )
    opened: list[str] = []
    monkeypatch.setattr(launcher, "probe_health", lambda _settings: next(entries))
    monkeypatch.setattr(launcher, "open_system", lambda s: opened.append(launcher.local_url(s.port)) or 0)
    monkeypatch.setattr(launcher.time, "sleep", lambda _seconds: None)

    assert launcher.open_when_ready(settings, timeout=1.0, poll_interval=0.01)
    assert opened == ["http://127.0.0.1:8123"]


def test_open_when_ready_respects_timeout(monkeypatch, tmp_path):
    settings = _settings(tmp_path, 8123)
    monkeypatch.setattr(launcher, "probe_health", lambda _settings: ("stopped", None))
    opened: list[str] = []
    monkeypatch.setattr(launcher, "open_system", lambda _s: opened.append("x"))

    started = time.monotonic()
    assert not launcher.open_when_ready(
        settings, timeout=0.03, poll_interval=0.005
    )
    assert time.monotonic() - started < 1.0
    assert opened == []


def test_open_when_ready_can_be_stopped(monkeypatch, tmp_path):
    import threading

    settings = _settings(tmp_path, 8123)
    stop = threading.Event()
    stop.set()
    called: list[bool] = []
    monkeypatch.setattr(
        launcher, "probe_health", lambda _settings: called.append(True) or ("ready", _ready_payload())
    )
    opened: list[str] = []
    monkeypatch.setattr(launcher, "open_system", lambda _s: opened.append("x"))

    assert not launcher.open_when_ready(
        settings, timeout=1.0, poll_interval=0.001, stop_event=stop
    )
    assert called == []
    assert opened == []


def test_schedule_browser_open_timeout_calls_once(monkeypatch, tmp_path):
    settings = _settings(tmp_path, 8123)
    monkeypatch.setattr(launcher, "probe_health", lambda _settings: ("stopped", None))
    opened: list[str] = []
    timed_out: list[bool] = []
    monkeypatch.setattr(launcher, "open_system", lambda _s: opened.append("x"))

    thread = launcher.schedule_browser_open(
        settings,
        timeout=0.02,
        poll_interval=0.005,
        on_timeout=lambda: timed_out.append(True),
    )
    thread.join(timeout=2.0)
    assert not thread.is_alive()
    assert timed_out == [True]
    assert opened == []


def test_schedule_browser_open_opens_once(monkeypatch, tmp_path):
    settings = _settings(tmp_path, 8123)
    monkeypatch.setattr(
        launcher,
        "probe_health",
        lambda _settings: ("ready", _ready_payload()),
    )
    opened: list[str] = []
    monkeypatch.setattr(launcher, "open_system", lambda _s: opened.append("x"))

    thread = launcher.schedule_browser_open(
        settings, timeout=0.5, poll_interval=0.005
    )
    thread.join(timeout=2.0)
    assert opened == ["x"]


def test_run_server_successful_start_and_lock_release(monkeypatch, tmp_path, capsys):
    port = _free_port()
    settings = _settings(tmp_path, port)
    fake = _FakeUvicorn()
    scheduled: list[tuple[object, object]] = []
    monkeypatch.setattr(launcher, "configure_launcher_logging", _no_logging)
    monkeypatch.setattr(launcher, "probe_health", lambda _s: ("stopped", None))
    monkeypatch.setattr(launcher, "load_server", lambda: (fake, object()))
    monkeypatch.setattr(
        launcher,
        "schedule_browser_open",
        lambda s, **kwargs: scheduled.append((s, kwargs.get("stop_event"))),
    )

    assert launcher.run_server(settings, open_browser=True) == 0
    assert len(fake.calls) == 1
    _app, kwargs = fake.calls[0]
    assert kwargs["host"] == "127.0.0.1"
    assert kwargs["port"] == port
    assert kwargs["workers"] == 1
    assert len(scheduled) == 1
    assert scheduled[0][1].is_set()
    lock = launcher.acquire_instance_lock(settings.data_dir / "server.lock")
    assert lock is not None
    lock.close()
    assert "Sistema encerrado." in capsys.readouterr().out


def test_run_server_no_browser_does_not_schedule(monkeypatch, tmp_path):
    settings = _settings(tmp_path, _free_port())
    fake = _FakeUvicorn()
    scheduled: list[bool] = []
    monkeypatch.setattr(launcher, "configure_launcher_logging", _no_logging)
    monkeypatch.setattr(launcher, "probe_health", lambda _s: ("stopped", None))
    monkeypatch.setattr(launcher, "load_server", lambda: (fake, object()))
    monkeypatch.setattr(
        launcher,
        "schedule_browser_open",
        lambda _s, **_kwargs: scheduled.append(True),
    )

    assert launcher.run_server(settings, open_browser=False) == 0
    assert scheduled == []


def test_run_server_keyboard_interrupt_releases_lock(monkeypatch, tmp_path, capsys):
    settings = _settings(tmp_path, _free_port())
    fake = _FakeUvicorn(KeyboardInterrupt())
    stop_events: list[object] = []
    monkeypatch.setattr(launcher, "configure_launcher_logging", _no_logging)
    monkeypatch.setattr(launcher, "probe_health", lambda _s: ("stopped", None))
    monkeypatch.setattr(launcher, "load_server", lambda: (fake, object()))
    monkeypatch.setattr(
        launcher,
        "schedule_browser_open",
        lambda _s, **kwargs: stop_events.append(kwargs.get("stop_event")),
    )

    assert launcher.run_server(settings, open_browser=True) == 0
    assert stop_events and stop_events[0].is_set()
    lock = launcher.acquire_instance_lock(settings.data_dir / "server.lock")
    assert lock is not None
    lock.close()
    assert "Encerrando" in capsys.readouterr().out


def test_run_server_unexpected_failure_is_reported(monkeypatch, tmp_path):
    settings = _settings(tmp_path, _free_port())
    fake = _FakeUvicorn(RuntimeError("falha interna"))
    errors: list[str] = []
    monkeypatch.setattr(launcher, "configure_launcher_logging", _no_logging)
    monkeypatch.setattr(launcher, "probe_health", lambda _s: ("stopped", None))
    monkeypatch.setattr(launcher, "load_server", lambda: (fake, object()))
    monkeypatch.setattr(
        launcher,
        "schedule_browser_open",
        lambda _s, **_kwargs: None,
    )
    monkeypatch.setattr(
        launcher,
        "report_error",
        lambda message, exc=None: errors.append(message),
    )

    assert launcher.run_server(settings, open_browser=True) == 1
    assert errors and "erro inesperado" in errors[0].lower()
    lock = launcher.acquire_instance_lock(settings.data_dir / "server.lock")
    assert lock is not None
    lock.close()


def test_run_server_port_occupied_does_not_start(monkeypatch, tmp_path):
    settings = _settings(tmp_path, 8000)
    errors: list[str] = []
    monkeypatch.setattr(launcher, "configure_launcher_logging", _no_logging)
    monkeypatch.setattr(launcher, "probe_health", lambda _s: ("foreign", None))
    monkeypatch.setattr(
        launcher,
        "load_server",
        lambda: (_ for _ in ()).throw(AssertionError("não deveria carregar o servidor")),
    )
    monkeypatch.setattr(
        launcher,
        "report_error",
        lambda message, exc=None: errors.append(message),
    )

    assert launcher.run_server(settings, open_browser=True) == 2
    assert errors and "porta" in errors[0].lower()
    lock = launcher.acquire_instance_lock(settings.data_dir / "server.lock")
    assert lock is not None
    lock.close()


def test_run_server_unhealthy_does_not_open_browser(monkeypatch, tmp_path):
    settings = _settings(tmp_path, 8000)
    errors: list[str] = []
    opened: list[str] = []
    monkeypatch.setattr(launcher, "configure_launcher_logging", _no_logging)
    monkeypatch.setattr(launcher, "probe_health", lambda _s: ("unhealthy", _ready_payload()))
    monkeypatch.setattr(launcher, "open_system", lambda _s: opened.append("x"))
    monkeypatch.setattr(
        launcher,
        "report_error",
        lambda message, exc=None: errors.append(message),
    )

    assert launcher.run_server(settings, open_browser=True) == 1
    assert errors and "banco" in errors[0].lower()
    assert opened == []


def test_run_server_load_failure_releases_lock(monkeypatch, tmp_path):
    settings = _settings(tmp_path, _free_port())
    errors: list[str] = []
    monkeypatch.setattr(launcher, "configure_launcher_logging", _no_logging)
    monkeypatch.setattr(launcher, "probe_health", lambda _s: ("stopped", None))
    monkeypatch.setattr(
        launcher,
        "load_server",
        lambda: (_ for _ in ()).throw(ImportError("módulo quebrado")),
    )
    monkeypatch.setattr(
        launcher,
        "report_error",
        lambda message, exc=None: errors.append(message),
    )

    assert launcher.run_server(settings, open_browser=True) == 1
    assert errors and "carregar" in errors[0].lower()
    lock = launcher.acquire_instance_lock(settings.data_dir / "server.lock")
    assert lock is not None
    lock.close()


def test_run_server_second_instance_opens_existing_without_starting(monkeypatch, tmp_path):
    settings = _settings(tmp_path, 8000)
    first = launcher.acquire_instance_lock(settings.data_dir / "server.lock")
    assert first is not None
    opened: list[str] = []
    try:
        monkeypatch.setattr(launcher, "configure_launcher_logging", _no_logging)
        monkeypatch.setattr(launcher, "probe_health", lambda _s: ("ready", _ready_payload()))
        monkeypatch.setattr(launcher, "open_system", lambda s: opened.append(s.port) or 0)
        monkeypatch.setattr(
            launcher,
            "load_server",
            lambda: (_ for _ in ()).throw(AssertionError("não deveria iniciar")),
        )

        assert launcher.run_server(settings, open_browser=True) == 0
        assert opened == [8000]
        second = launcher.acquire_instance_lock(settings.data_dir / "server.lock")
        assert second is None
    finally:
        first.close()


def test_run_server_second_instance_waits_for_readiness(monkeypatch, tmp_path):
    settings = _settings(tmp_path, 8000)
    first = launcher.acquire_instance_lock(settings.data_dir / "server.lock")
    assert first is not None
    opened: list[bool] = []
    try:
        monkeypatch.setattr(launcher, "configure_launcher_logging", _no_logging)
        monkeypatch.setattr(launcher, "probe_health", lambda _s: ("stopped", None))
        monkeypatch.setattr(
            launcher,
            "open_when_ready",
            lambda s, timeout=10.0: opened.append(True) or True,
        )
        monkeypatch.setattr(
            launcher,
            "load_server",
            lambda: (_ for _ in ()).throw(AssertionError("não deveria iniciar")),
        )

        assert launcher.run_server(settings, open_browser=True) == 0
        assert opened == [True]
    finally:
        first.close()


def test_run_server_second_instance_timeout_reports_error(monkeypatch, tmp_path):
    settings = _settings(tmp_path, 8000)
    first = launcher.acquire_instance_lock(settings.data_dir / "server.lock")
    assert first is not None
    errors: list[str] = []
    try:
        monkeypatch.setattr(launcher, "configure_launcher_logging", _no_logging)
        monkeypatch.setattr(launcher, "probe_health", lambda _s: ("stopped", None))
        monkeypatch.setattr(launcher, "open_when_ready", lambda s, timeout=10.0: False)
        monkeypatch.setattr(
            launcher,
            "report_error",
            lambda message, exc=None: errors.append(message),
        )
        assert launcher.run_server(settings, open_browser=True) == 1
        assert errors and "não respondeu" in errors[0].lower()
    finally:
        first.close()


def test_open_flag_does_not_open_browser_when_stopped(monkeypatch, tmp_path):
    port = _free_port()
    monkeypatch.setenv("SC_PORT", str(port))
    monkeypatch.setenv("SC_DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()
    opened: list[str] = []
    monkeypatch.setattr(launcher, "probe_health", lambda _s: ("stopped", None))
    monkeypatch.setattr(launcher, "open_system", lambda s: opened.append(s.port) or 0)
    try:
        assert launcher.main(["--open"]) == 1
        assert opened == []
    finally:
        get_settings.cache_clear()


def test_report_error_shows_friendly_message_and_logs_exception(caplog, monkeypatch):
    shown: list[str] = []
    monkeypatch.setattr(
        launcher, "show_message", lambda message, **kwargs: shown.append(message) or True
    )
    with caplog.at_level(logging.ERROR, logger="launcher"):
        launcher.report_error("Mensagem amigável", exc=RuntimeError("detalhe técnico"))
    assert shown == ["Mensagem amigável"]
    assert "detalhe técnico" in caplog.text


@pytest.mark.skipif(os.name == "nt", reason="SIGINT de processo temporário no POSIX")
def test_launcher_real_process_start_and_graceful_shutdown(tmp_path):
    port = _free_port()
    settings = _settings(tmp_path, port)
    env = os.environ.copy()
    env.update(
        {
            "SC_DATA_DIR": str(settings.data_dir),
            "SC_PORT": str(port),
            "SC_BACKUP_SCHEDULER_ENABLED": "false",
            "SC_LOG_TO_FILE": "false",
            "SC_LOG_LEVEL": "WARNING",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUNBUFFERED": "1",
        }
    )
    env.pop("SC_HOST", None)
    proc = subprocess.Popen(
        [sys.executable, str(ROOT / "launcher.py"), "--no-browser"],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 20.0
        ready = False
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                break
            status, _payload = launcher.probe_health(settings)
            if status == "ready":
                ready = True
                break
            time.sleep(0.1)
        assert ready, "o servidor temporário não ficou pronto"
        assert launcher.port_is_open(port)

        proc.send_signal(signal.SIGINT)
        assert proc.wait(timeout=20.0) == 0
        for _ in range(50):
            if not launcher.port_is_open(port):
                break
            time.sleep(0.1)
        assert not launcher.port_is_open(port)

        lock = launcher.acquire_instance_lock(settings.data_dir / "server.lock")
        assert lock is not None
        lock.close()
        assert (settings.data_dir / "sistema.db").is_file()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=10.0)
