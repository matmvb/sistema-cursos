"""Testes de banco, migrações, pragmas e chave de sessão local."""

from __future__ import annotations

import os

from sqlalchemy import inspect

from app.core.security import load_or_create_secret_key
from app.database.session import current_revision, get_engine, run_migrations


def test_required_tables_exist(client):
    tables = set(inspect(get_engine()).get_table_names())
    assert {"app_settings", "audit_log", "alembic_version"} <= tables


def test_schema_revision_is_current(client):
    assert current_revision() == "0005_attendance"


def test_sqlite_pragmas_enabled(app):
    with get_engine().connect() as connection:
        foreign_keys = connection.exec_driver_sql("PRAGMA foreign_keys").scalar()
        journal_mode = connection.exec_driver_sql("PRAGMA journal_mode").scalar()
        busy_timeout = connection.exec_driver_sql("PRAGMA busy_timeout").scalar()
    assert foreign_keys == 1
    assert str(journal_mode).lower() == "wal"
    assert int(busy_timeout) >= 5000


def test_migrations_are_idempotent(app):
    run_migrations()
    run_migrations()
    assert current_revision() == "0005_attendance"


def test_secret_key_is_persisted_and_restricted(app):
    from app.core.config import get_settings

    settings = get_settings()
    first = load_or_create_secret_key(settings.secret_key_path)
    second = load_or_create_secret_key(settings.secret_key_path)
    assert first == second
    assert len(first) >= 32
    if os.name == "posix":
        mode = settings.secret_key_path.stat().st_mode
        assert mode & 0o077 == 0, "chave de sessão deveria ser privada"


def test_audit_log_uses_local_actor(admin_client):
    from app.database.session import get_session_factory
    from app.models import AuditLog
    from tests.registry_helpers import create_guardian, created_id

    created_id(create_guardian(admin_client))
    with get_session_factory()() as session:
        rows = session.query(AuditLog).all()
    actions = {row.action for row in rows}
    assert "guardian.create" in actions
    assert "auth.setup_completed" not in actions
    assert all(row.actor == "local" for row in rows)


def test_legacy_password_settings_are_inert(admin_client):
    from app.core.config import get_settings
    from app.database.session import get_session_factory
    from app.models import AppSetting

    legacy = "scrypt$16384$8$1$c2FsdA==$aGFzaA=="
    with get_session_factory()() as session:
        session.add(AppSetting(key="auth.password_hash", value=legacy))
        session.add(AppSetting(key="auth.password_updated_at", value="2026-01-01"))
        session.commit()

    assert admin_client.get("/").status_code == 200
    assert not (get_settings().data_dir / "setup_token.txt").exists()

    with get_session_factory()() as session:
        assert session.get(AppSetting, "auth.password_hash").value == legacy
