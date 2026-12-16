"""Configuração dos testes: banco e diretório de dados isolados por teste."""

from __future__ import annotations

import os

import pytest

# Evita que os testes escrevam logs no diretório real do projeto.
os.environ["SC_LOG_TO_FILE"] = "false"
os.environ["SC_LOG_LEVEL"] = "WARNING"
# O agendador é testado diretamente; não inicia threads em cada teste.
os.environ["SC_BACKUP_SCHEDULER_ENABLED"] = "false"


@pytest.fixture
def app(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    monkeypatch.setenv("SC_DATA_DIR", str(data_dir))

    from app.core.config import get_settings
    from app.database.session import reset_engine

    get_settings.cache_clear()
    reset_engine()

    from app.main import create_app

    application = create_app()
    try:
        yield application
    finally:
        reset_engine()
        get_settings.cache_clear()


@pytest.fixture
def client(app):
    from fastapi.testclient import TestClient

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def admin_client(client):
    """Compatibilidade: o app local não exige login/setup."""
    return client
