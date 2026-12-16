"""Testes das validações e do contrato do build Windows."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BUILD_SUPPORT = ROOT / "build" / "windows" / "build_checks.py"


def _load_support():
    spec = importlib.util.spec_from_file_location("build_checks", BUILD_SUPPORT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_checks = _load_support()


def _file(path: Path, size: int = 10) -> Path:
    path.write_bytes(b"x" * size)
    return path


def test_validate_requires_executable(tmp_path):
    with pytest.raises(build_checks.BuildValidationError):
        build_checks.validate_artifacts(
            tmp_path / "missing.exe", installer_required=False
        )


def test_validate_requires_installer_when_full_build(tmp_path):
    exe = _file(tmp_path / "SistemaCursos.exe", 20)
    with pytest.raises(build_checks.BuildValidationError):
        build_checks.validate_artifacts(
            exe,
            tmp_path / "missing-setup.exe",
            installer_required=True,
            min_exe_bytes=1,
        )


def test_validate_accepts_executable_only_with_skip(tmp_path):
    exe = _file(tmp_path / "SistemaCursos.exe", 20)
    result = build_checks.validate_artifacts(
        exe,
        installer_required=False,
        min_exe_bytes=1,
    )
    assert result["installer_generated"] is False
    assert result["installer"] is None


def test_validate_accepts_full_build(tmp_path):
    exe = _file(tmp_path / "SistemaCursos.exe", 20)
    installer = _file(tmp_path / "SistemaCursos-Setup.exe", 30)
    result = build_checks.validate_artifacts(
        exe,
        installer,
        installer_required=True,
        min_exe_bytes=1,
        min_installer_bytes=1,
    )
    assert result["installer_generated"] is True
    assert result["installer_bytes"] == 30


def test_validate_rejects_small_installer(tmp_path):
    exe = _file(tmp_path / "SistemaCursos.exe", 20)
    installer = _file(tmp_path / "SistemaCursos-Setup.exe", 2)
    with pytest.raises(build_checks.BuildValidationError):
        build_checks.validate_artifacts(
            exe,
            installer,
            installer_required=True,
            min_exe_bytes=1,
            min_installer_bytes=10,
        )


def test_build_checks_cli_with_temporary_artifacts(tmp_path):
    exe = _file(tmp_path / "SistemaCursos.exe", 20)
    installer = _file(tmp_path / "SistemaCursos-Setup.exe", 30)

    full = subprocess.run(
        [
            sys.executable,
            str(BUILD_SUPPORT),
            "--exe",
            str(exe),
            "--installer",
            str(installer),
            "--min-exe-bytes",
            "1",
            "--min-installer-bytes",
            "1",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert full.returncode == 0
    assert "Instalador validado" in full.stdout

    skip = subprocess.run(
        [
            sys.executable,
            str(BUILD_SUPPORT),
            "--exe",
            str(exe),
            "--skip-installer",
            "--min-exe-bytes",
            "1",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert skip.returncode == 0
    assert "Instalador não exigido" in skip.stdout

    missing = subprocess.run(
        [
            sys.executable,
            str(BUILD_SUPPORT),
            "--exe",
            str(exe),
            "--installer",
            str(tmp_path / "missing-setup.exe"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert missing.returncode != 0


def test_build_script_fails_without_makensis_and_supports_partial_build():
    script = (ROOT / "build" / "windows" / "build.ps1").read_text(encoding="utf-8-sig")
    batch = (ROOT / "build" / "windows" / "build.bat").read_text(encoding="utf-8")

    assert "param(" in script
    assert "[switch]$SkipInstaller" in script
    assert "[string]$NsisHome" in script
    assert "if (-not $SkipInstaller -and -not $nsis)" in script
    assert 'throw "NSIS' in script
    assert "makensis.exe" in script
    assert "sistema-cursos.nsi" in script
    assert "Inno Setup" not in script
    assert "exit 1" in script
    assert "build_checks.py" in script
    assert "LastWriteTime" in script
    assert "function Move-OldInstaller" in script
    assert "Move-OldInstaller $installer" in script
    assert "Build parcial" in script
    assert "-SkipInstaller" in script
    assert "%*" in batch
