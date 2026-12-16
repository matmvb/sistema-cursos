"""Segurança, auditoria, integridade e persistência dos cadastros."""

from __future__ import annotations

import sqlite3

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.database.session import get_engine, get_session_factory
from app.models import AuditLog, Guardian, StudentGuardian
from tests.registry_helpers import (
    create_class,
    create_course,
    create_guardian,
    create_student,
    created_id,
    csrf,
    post_action,
)


def test_registry_post_without_csrf_is_rejected(admin_client):
    response = admin_client.post(
        "/responsaveis/novo",
        data={"name": "Sem Token", "phone_primary": "(11) 98888-7777"},
        follow_redirects=False,
    )
    assert response.status_code == 400
    assert "Sessão expirada" in response.text
    with get_session_factory()() as session:
        assert session.query(Guardian).count() == 0


def test_deactivation_without_csrf_is_rejected(admin_client):
    guardian_id = created_id(create_guardian(admin_client))
    response = admin_client.post(
        f"/responsaveis/{guardian_id}/inativar", data={}, follow_redirects=False
    )
    assert response.status_code == 400
    with get_session_factory()() as session:
        assert session.get(Guardian, guardian_id).active is True


def test_invalid_csrf_token_is_rejected(admin_client):
    guardian_id = created_id(create_guardian(admin_client))
    response = admin_client.post(
        f"/responsaveis/{guardian_id}/inativar",
        data={"csrf_token": "token-invalido"},
        follow_redirects=False,
    )
    assert response.status_code == 400


def test_registry_audit_trail(admin_client):
    guardian_id = created_id(create_guardian(admin_client))
    admin_client.post(
        f"/responsaveis/{guardian_id}/editar",
        data={
            "csrf_token": csrf(admin_client),
            "name": "Maria Editada",
            "phone_primary": "(11) 98888-7777",
        },
        follow_redirects=False,
    )
    post_action(admin_client, f"/responsaveis/{guardian_id}/inativar")

    with get_session_factory()() as session:
        entries = session.query(AuditLog).filter(AuditLog.entity == "guardian").all()
        actions = {entry.action for entry in entries}
        assert {"guardian.create", "guardian.update", "guardian.deactivate"} <= actions
        assert all(entry.ip_address for entry in entries)


def test_logical_delete_keeps_database_row(admin_client):
    guardian_id = created_id(create_guardian(admin_client))
    post_action(admin_client, f"/responsaveis/{guardian_id}/inativar")
    with get_session_factory()() as session:
        guardian = session.get(Guardian, guardian_id)
        assert guardian is not None
        assert guardian.active is False


def test_foreign_key_prevents_physical_delete(admin_client):
    course_id = created_id(create_course(admin_client))
    created_id(create_class(admin_client, course_id))

    with pytest.raises(IntegrityError):
        with get_engine().begin() as connection:
            connection.execute(text("DELETE FROM courses WHERE id = :id"), {"id": course_id})


def test_only_one_financial_guardian_per_student_in_database(admin_client):
    first = created_id(create_guardian(admin_client))
    second = created_id(
        create_guardian(
            admin_client,
            name="Segundo Responsável",
            cpf="11144477735",
            phone_primary="(21) 97777-0000",
        )
    )
    student_id = created_id(create_student(admin_client, [first, second], financial_id=first))

    with pytest.raises(IntegrityError):
        with get_engine().begin() as connection:
            connection.execute(
                text(
                    "UPDATE student_guardians SET is_financial = 1 "
                    "WHERE student_id = :student_id AND guardian_id = :guardian_id"
                ),
                {"student_id": student_id, "guardian_id": second},
            )
    with get_session_factory()() as session:
        financial = (
            session.query(StudentGuardian)
            .filter(
                StudentGuardian.student_id == student_id,
                StudentGuardian.is_financial.is_(True),
            )
            .count()
        )
        assert financial == 1


def test_registry_data_persists_after_restart(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.database.session import reset_engine
    from app.main import create_app

    monkeypatch.setenv("SC_DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()
    reset_engine()

    first_app = create_app()
    try:
        with TestClient(first_app) as first_client:
            guardian_id = created_id(create_guardian(first_client))
    finally:
        reset_engine()
        get_settings.cache_clear()

    second_app = create_app()
    try:
        with TestClient(second_app) as second_client:
            listing = second_client.get("/responsaveis")
            assert "Maria da Silva" in listing.text
            assert f"/responsaveis/{guardian_id}" in listing.text
    finally:
        reset_engine()
        get_settings.cache_clear()


def test_migration_0002_preserves_stage2_data(tmp_path, monkeypatch):
    from alembic import command

    from app.core.config import get_settings
    from app.database.session import alembic_config, reset_engine, run_migrations

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    monkeypatch.setenv("SC_DATA_DIR", str(data_dir))
    get_settings.cache_clear()
    reset_engine()

    try:
        command.upgrade(alembic_config(), "0001_foundation")
        db_path = data_dir / "sistema.db"
        connection = sqlite3.connect(db_path)
        connection.execute(
            "INSERT INTO app_settings (key, value) VALUES ('sentinel', 'preservado')"
        )
        connection.execute(
            "INSERT INTO audit_log (actor, action, entity) "
            "VALUES ('admin', 'sentinel', 'migration_test')"
        )
        connection.commit()
        connection.close()

        run_migrations()

        connection = sqlite3.connect(db_path)
        try:
            setting = connection.execute(
                "SELECT value FROM app_settings WHERE key = 'sentinel'"
            ).fetchone()
            audit = connection.execute(
                "SELECT COUNT(*) FROM audit_log WHERE action = 'sentinel'"
            ).fetchone()
            revision = connection.execute(
                "SELECT version_num FROM alembic_version"
            ).fetchone()
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            integrity = connection.execute("PRAGMA integrity_check").fetchone()
        finally:
            connection.close()

        assert setting == ("preservado",)
        assert audit[0] == 1
        assert revision == ("0005_attendance",)
        assert {"app_settings", "audit_log", "guardians", "students", "student_guardians",
                "teachers", "courses", "classes"} <= tables
        assert integrity == ("ok",)
    finally:
        reset_engine()
        get_settings.cache_clear()


def test_no_physical_delete_route(admin_client):
    guardian_id = created_id(create_guardian(admin_client))
    response = admin_client.request("DELETE", f"/responsaveis/{guardian_id}")
    assert response.status_code == 405
