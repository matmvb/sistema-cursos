"""Testes do launcher e dos recursos de distribuição Windows."""

from __future__ import annotations

import socket
from pathlib import Path

import launcher
from app.core.config import get_settings


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _settings_with_port(monkeypatch, port: int, tmp_path):
    monkeypatch.setenv("SC_PORT", str(port))
    monkeypatch.setenv("SC_DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()
    return get_settings()


def test_launcher_urls_and_version(monkeypatch, capsys, tmp_path):
    port = _free_port()
    try:
        _settings_with_port(monkeypatch, port, tmp_path)
        assert launcher.main(["--urls"]) == 0
        output = capsys.readouterr().out
        assert f"http://127.0.0.1:{port}" in output
        assert "rede local" not in output.lower()
        assert "192.168" not in output
        assert launcher.main(["--version"]) == 0
        assert "Sistema de Gestão de Cursos" in capsys.readouterr().out
    finally:
        get_settings.cache_clear()


def test_launcher_check_when_server_is_stopped(monkeypatch, capsys, tmp_path):
    port = _free_port()
    try:
        _settings_with_port(monkeypatch, port, tmp_path)
        assert launcher.main(["--check"]) == 1
        assert "parado" in capsys.readouterr().out.lower()
    finally:
        get_settings.cache_clear()


def test_launcher_open_uses_browser(monkeypatch, tmp_path):
    port = _free_port()
    opened: list[str] = []

    def fake_open(url):
        opened.append(url)
        return True

    monkeypatch.setattr(
        launcher,
        "probe_health",
        lambda _settings: (
            "ready",
            {
                "app": "Sistema de Gestão de Cursos",
                "database": {"ok": True, "schema_revision": "0005_attendance"},
            },
        ),
    )
    monkeypatch.setattr(launcher.webbrowser, "open", fake_open)
    try:
        _settings_with_port(monkeypatch, port, tmp_path)
        assert launcher.main(["--open"]) == 0
        assert opened == [f"http://127.0.0.1:{port}"]
    finally:
        get_settings.cache_clear()


def test_launcher_open_when_ready_uses_browser(monkeypatch, tmp_path):
    port = _free_port()
    opened: list[str] = []
    monkeypatch.setattr(
        launcher, "probe_health", lambda _settings: ("ready", {"status": "ok"})
    )
    monkeypatch.setattr(
        launcher.webbrowser, "open", lambda url: opened.append(url) or True
    )
    try:
        _settings_with_port(monkeypatch, port, tmp_path)
        assert launcher.open_when_ready(
            launcher._settings(), timeout=1.0, poll_interval=0.01
        )
        assert opened == [f"http://127.0.0.1:{port}"]
    finally:
        get_settings.cache_clear()


def test_launcher_no_browser_flag(monkeypatch, tmp_path):
    captured: list[bool] = []

    def fake_run_server(settings, open_browser=True):
        captured.append(open_browser)
        return 0

    monkeypatch.setattr(launcher, "run_server", fake_run_server)
    try:
        _settings_with_port(monkeypatch, _free_port(), tmp_path)
        assert launcher.main(["--no-browser"]) == 0
        assert captured == [False]
    finally:
        get_settings.cache_clear()


def test_launcher_probe_detects_foreign_port(monkeypatch, tmp_path):
    port = _free_port()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", port))
        server.listen(1)
        try:
            settings = _settings_with_port(monkeypatch, port, tmp_path)
            assert settings.port == port
            assert launcher.main([]) == 2
        finally:
            get_settings.cache_clear()


def test_windows_build_assets_exist():
    root = Path(__file__).resolve().parents[1]
    for relative in (
        "SistemaCursos.spec",
        "assets/SistemaCursos.ico",
        "launcher.py",
        "requirements-build.txt",
        "build/windows/build.ps1",
        "build/windows/build.bat",
        "build/windows/build_checks.py",
        "build/windows/README.md",
        "build/windows/versions.txt",
        "installer/sistema-cursos.nsi",
        "installer/scripts/diagnostico-instalado.bat",
        "installer/scripts/remover-dados.bat",
        "docs/INSTALACAO-WINDOWS.md",
        "docs/MANUAL-OPERACAO.md",
        "docs/CHECKLIST-IMPLANTACAO.md",
        "docs/HOMOLOGACAO-COMPUTADOR-B.md",
        "docs/RECUPERACAO.md",
        "docs/BACKUP.md",
    ):
        assert (root / relative).is_file(), relative


def test_spec_includes_runtime_resources_and_excludes_dev_data():
    root = Path(__file__).resolve().parents[1]
    spec = (root / "SistemaCursos.spec").read_text(encoding="utf-8")
    for required in (
        "app/templates",
        "app/static",
        "app/database/migrations",
        "tzdata",
        "reportlab",
        "openpyxl",
        "uvicorn",
        "alembic",
        "SistemaCursos.ico",
        "COLLECT",
    ):
        assert required in spec
    for forbidden in ("data/sistema.db", "backups/autom", "secret.key"):
        assert forbidden not in spec
    compile(spec, "SistemaCursos.spec", "exec")


def test_installer_preserves_programdata_without_network_rules():
    root = Path(__file__).resolve().parents[1]
    script = (root / "installer" / "sistema-cursos.nsi").read_text(
        encoding="utf-8-sig"
    )
    uninstall = script.split('Section "Uninstall"', 1)[1]
    uninstall_code = "\n".join(
        line for line in uninstall.splitlines() if not line.strip().startswith(";")
    )

    assert "Unicode True" in script
    assert "RequestExecutionLevel admin" in script
    assert 'InstallDir "$PROGRAMFILES64\\SistemaCursos"' in script
    assert "SetCompressor zlib" in script
    assert "lzma" not in script.lower()
    assert "ReadEnvStr $DataDir \"PROGRAMDATA\"" in script
    assert 'StrCpy $DataDir "$APPDATA"' in script
    assert 'StrCpy $DataDir "$DataDir\\${DATA_FOLDER_NAME}"' in script
    assert 'CreateDirectory "$DataDir\\backups\\automaticos"' in script
    assert "localsubnet" not in script.lower()
    assert "firewall" not in script.lower()
    assert "*S-1-5-32-545:(OI)(CI)M" in script
    assert "DataDir\\data" not in script
    assert "SistemaCursos.ico" in script
    assert "RECUPERACAO.md" in script
    assert "BACKUP.md" in script
    assert "Abrir SistemaCursos" in script
    assert "Abrir no navegador" not in script
    assert "taskkill" not in script.lower()
    assert "Stop-Process" not in script
    assert 'RMDir /r "$INSTDIR"' in uninstall_code
    assert "DataDir" not in uninstall_code
    assert "PROGRAMDATA" not in uninstall_code
    removal = (root / "installer" / "scripts" / "remover-dados.bat").read_text(
        encoding="utf-8"
    )
    assert 'if /I not "%CONFIRM%"=="APAGAR"' in removal
    assert 'rmdir /s /q "%DATA_DIR%"' in removal


def test_frozen_default_data_dir_uses_programdata(monkeypatch, tmp_path):
    import sys

    from app.core.config import Settings, get_settings

    monkeypatch.delenv("SC_DATA_DIR", raising=False)
    monkeypatch.setenv("PROGRAMDATA", str(tmp_path))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    get_settings.cache_clear()
    try:
        assert Settings().data_dir == tmp_path / "SistemaCursos"
    finally:
        get_settings.cache_clear()


def test_frozen_database_is_directly_in_programdata(monkeypatch, tmp_path):
    import sys

    from app.core.config import Settings, get_settings

    monkeypatch.delenv("SC_DATA_DIR", raising=False)
    monkeypatch.setenv("PROGRAMDATA", str(tmp_path))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    get_settings.cache_clear()
    try:
        settings = Settings()
        assert settings.database_path == tmp_path / "SistemaCursos" / "sistema.db"
    finally:
        get_settings.cache_clear()


def test_launcher_instance_lock_is_held_by_os(tmp_path):
    lock_path = tmp_path / "server.lock"
    first = launcher.acquire_instance_lock(lock_path)
    assert first is not None
    try:
        second = launcher.acquire_instance_lock(lock_path)
        assert second is None
    finally:
        first.close()
    third = launcher.acquire_instance_lock(lock_path)
    assert third is not None
    third.close()


def test_no_auth_or_firewall_artifacts_remain():
    root = Path(__file__).resolve().parents[1]
    forbidden = (
        root / "app" / "routers" / "auth.py",
        root / "app" / "core" / "dependencies.py",
        root / "app" / "services" / "auth_service.py",
        root / "app" / "services" / "settings_service.py",
        root / "app" / "templates" / "auth",
        root / "scripts" / "firewall.bat",
        root / "installer" / "scripts" / "configurar-firewall.bat",
    )
    for path in forbidden:
        assert not path.exists(), str(path)
