"""Configuração de logs: console + arquivo rotativo na pasta de dados."""

from __future__ import annotations

import logging
import logging.handlers
import sys

from app.core.config import Settings

_configured = False
LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"


def configure_logging(settings: Settings) -> None:
    global _configured
    if _configured:
        return

    settings.ensure_directories()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    root = logging.getLogger()
    root.setLevel(level)
    formatter = logging.Formatter(LOG_FORMAT)

    console = logging.StreamHandler()
    console.setFormatter(formatter)
    # No executável empacotado, a janela do usuário recebe mensagens amigáveis
    # do launcher; detalhes técnicos ficam no arquivo de log.
    if getattr(sys, "frozen", False):
        console.setLevel(logging.CRITICAL)
    else:
        console.setLevel(logging.INFO)
    root.addHandler(console)

    if settings.log_to_file:
        file_handler = logging.handlers.RotatingFileHandler(
            settings.logs_dir / "app.log",
            maxBytes=2 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)

    # Evita duplicidade de logs HTTP (o uvicorn já registra acessos).
    logging.getLogger("uvicorn.access").propagate = False
    _configured = True


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
