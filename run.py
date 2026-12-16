"""Ponto de entrada do servidor local.

Uso:
    python run.py
    SC_PORT=8080 python run.py
"""

from __future__ import annotations

import os

import uvicorn

from app.core.config import get_settings


def main() -> None:
    settings = get_settings()
    reload_enabled = os.environ.get("SC_RELOAD", "0").strip() == "1"
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
        reload=reload_enabled,
        reload_dirs=["app"] if reload_enabled else None,
    )


if __name__ == "__main__":
    main()
