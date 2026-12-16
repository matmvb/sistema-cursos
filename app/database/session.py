"""Engine SQLite, sessões e execução de migrações Alembic."""

from __future__ import annotations

import logging
from collections.abc import Generator
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import app_root, get_settings

logger = logging.getLogger(__name__)

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def _apply_pragmas(dbapi_connection, _connection_record) -> None:
    """Configura o SQLite para leitura concorrente e escrita segura local."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA busy_timeout=10000")
    finally:
        cursor.close()


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        settings = get_settings()
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        _engine = create_engine(
            settings.database_url,
            connect_args={"check_same_thread": False, "timeout": 10},
            pool_pre_ping=True,
        )
        event.listen(_engine, "connect", _apply_pragmas)
        logger.debug("Engine SQLite criada para %s", settings.database_path)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            expire_on_commit=False,
        )
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """Dependência FastAPI: uma sessão por requisição."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def reset_engine() -> None:
    """Descarta engine e fábrica (usado em testes e restauração)."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None


def alembic_config() -> Config:
    settings = get_settings()
    config = Config()
    config.set_main_option(
        "script_location",
        str(app_root() / "app" / "database" / "migrations"),
    )
    config.set_main_option("sqlalchemy.url", settings.database_url)
    return config


def run_migrations() -> None:
    """Aplica todas as migrações pendentes (idempotente)."""
    settings = get_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    logger.info("Aplicando migrações em %s", settings.database_path)
    command.upgrade(alembic_config(), "head")
    logger.info("Migrações aplicadas com sucesso")


def current_revision() -> str | None:
    """Revisão atual do schema, ou None se o banco ainda não foi migrado."""
    engine = get_engine()
    try:
        with engine.connect() as connection:
            row = connection.execute(text("SELECT version_num FROM alembic_version")).first()
            return row[0] if row else None
    except Exception:
        return None


def head_revision() -> str | None:
    """Revisão esperada pelo código, sem abrir o banco."""
    from alembic.script import ScriptDirectory

    return ScriptDirectory.from_config(alembic_config()).get_current_head()


def database_status() -> dict[str, object]:
    """Verifica conectividade com o banco para o endpoint de saúde."""
    try:
        engine = get_engine()
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        revision = current_revision()
        path: Path = get_settings().database_path
        return {
            "ok": True,
            "revision": revision,
            "path": str(path),
            "size_bytes": path.stat().st_size if path.exists() else 0,
        }
    except Exception as exc:  # pragma: no cover - caminho de falha
        logger.exception("Falha ao verificar o banco de dados")
        return {"ok": False, "error": str(exc)}
