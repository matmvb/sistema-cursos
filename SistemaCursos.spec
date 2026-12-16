# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir spec — Sistema de Gestão de Cursos."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

PROJECT_ROOT = Path(SPECPATH).resolve() if "SPECPATH" in globals() else Path.cwd()

datas = [
    (str(PROJECT_ROOT / "app" / "templates"), "app/templates"),
    (str(PROJECT_ROOT / "app" / "static"), "app/static"),
    (str(PROJECT_ROOT / "app" / "database" / "migrations"), "app/database/migrations"),
]
# Windows não possui base de fusos do sistema; tzdata é obrigatório.
datas += collect_data_files("tzdata")
# Fontes e recursos internos do ReportLab.
datas += collect_data_files("reportlab")

hiddenimports = []
for package in ("uvicorn", "alembic", "openpyxl"):
    hiddenimports += collect_submodules(package)
hiddenimports += [
    "sqlalchemy.dialects.sqlite",
    "app.models",
    "app.routers",
]

a = Analysis(
    [str(PROJECT_ROOT / "launcher.py")],
    pathex=[str(PROJECT_ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SistemaCursos",
    icon=str(PROJECT_ROOT / "assets" / "SistemaCursos.ico"),
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="SistemaCursos",
)
