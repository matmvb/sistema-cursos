"""Informações locais do sistema para diagnóstico."""

from __future__ import annotations

import platform
import socket
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import Settings


def _format_uptime(started_at: datetime) -> str:
    delta = datetime.now(UTC) - started_at
    seconds = max(0, int(delta.total_seconds()))
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}h {minutes}min"
    if minutes:
        return f"{minutes}min {secs}s"
    return f"{secs}s"


def server_information(settings: Settings, started_at: datetime) -> dict[str, object]:
    db_path: Path = settings.database_path
    db_size = db_path.stat().st_size if db_path.exists() else 0

    return {
        "hostname": socket.gethostname(),
        "urls": [f"http://127.0.0.1:{settings.port}"],
        "port": settings.port,
        "version": settings.version,
        "python_version": platform.python_version(),
        "sqlite_version": sqlite3.sqlite_version,
        "platform": f"{platform.system()} {platform.release()}",
        "architecture": platform.machine(),
        "data_dir": str(settings.data_dir),
        "backup_dir": str(settings.effective_backup_dir),
        "database_path": str(db_path),
        "database_size": db_size,
        "uptime": _format_uptime(started_at),
        "started_at": started_at,
        "executable": sys.executable,
        "frozen": bool(getattr(sys, "frozen", False)),
    }
