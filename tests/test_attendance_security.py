"""Segurança, auditoria, persistência e migração da frequência."""

from __future__ import annotations

import sqlite3

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.database.session import get_engine, get_session_factory
from app.models import AttendanceHistory, AttendanceRecord, AuditLog
from tests.attendance_helpers import (
    attendance_context,
    create_lesson,
    save_attendance,
)
from tests.registry_helpers import csrf


def lesson_id(response) -> int:
    assert response.status_code == 303
    return int(response.headers["location"].rsplit("/", 1)[1])


def test_attendance_posts_require_csrf(admin_client):
    ctx = attendance_context(admin_client)
    create = admin_client.post(
        "/frequencia/aulas/nova",
        data={
            "class_id": ctx["class_id"],
            "date": "2026-06-01",
            "start_time": "18:00",
            "end_time": "20:00",
        },
        follow_redirects=False,
    )
    assert create.status_code == 400

    lesson = lesson_id(create_lesson(admin_client, ctx["class_id"], "2026-06-01"))
    save = admin_client.post(
        f"/frequencia/aulas/{lesson}",
        data={"student_ids": [str(ctx["student_id"])], "statuses": ["present"]},
        follow_redirects=False,
    )
    assert save.status_code == 400
    with get_session_factory()() as session:
        assert session.query(AttendanceRecord).count() == 0


def test_attendance_audit_trail(admin_client):
    ctx = attendance_context(admin_client)
    lesson = lesson_id(create_lesson(admin_client, ctx["class_id"], "2026-06-01"))
    assert save_attendance(
        admin_client,
        lesson,
        [{"student_id": ctx["student_id"], "status": "absent", "notes": ""}],
    ).status_code == 303
    assert save_attendance(
        admin_client,
        lesson,
        [{"student_id": ctx["student_id"], "status": "justified", "notes": "Atestado"}],
        justification="Justificativa da correção",
    ).status_code == 303
    admin_client.post(
        f"/frequencia/aulas/{lesson}/cancelar",
        data={"csrf_token": csrf(admin_client)},
        follow_redirects=False,
    )
    with get_session_factory()() as session:
        actions = {row.action for row in session.query(AuditLog).all()}
        history = session.query(AttendanceHistory).all()
        records = session.query(AttendanceRecord).all()
    assert {"session.create", "attendance.save", "session.cancel"} <= actions
    assert len(history) == 2
    assert history[-1].source == "correction"
    assert records and all(record.recorded_by == "local" for record in records)
    assert all(entry.actor == "local" for entry in history)


def test_database_blocks_duplicate_attendance(admin_client):
    ctx = attendance_context(admin_client)
    lesson = lesson_id(create_lesson(admin_client, ctx["class_id"], "2026-06-01"))
    assert save_attendance(
        admin_client,
        lesson,
        [{"student_id": ctx["student_id"], "status": "present", "notes": ""}],
    ).status_code == 303
    with get_session_factory()() as session:
        record = session.query(AttendanceRecord).one()
        session_id = record.session_id
        enrollment_id = record.enrollment_id
        student_id = record.student_id
    with pytest.raises(IntegrityError):
        with get_engine().begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO attendance_records (session_id, enrollment_id, "
                    "student_id, status) VALUES (:session_id, :enrollment_id, "
                    ":student_id, 'absent')"
                ),
                {
                    "session_id": session_id,
                    "enrollment_id": enrollment_id,
                    "student_id": student_id,
                },
            )


def test_no_physical_delete_routes(admin_client):
    ctx = attendance_context(admin_client)
    lesson = lesson_id(create_lesson(admin_client, ctx["class_id"], "2026-06-01"))
    assert admin_client.request("DELETE", f"/frequencia/aulas/{lesson}").status_code == 405


def test_attendance_persists_after_restart(tmp_path, monkeypatch):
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
            ctx = attendance_context(first_client)
            lesson = lesson_id(
                create_lesson(first_client, ctx["class_id"], "2026-06-01")
            )
            assert save_attendance(
                first_client,
                lesson,
                [{"student_id": ctx["student_id"], "status": "present", "notes": ""}],
            ).status_code == 303
    finally:
        reset_engine()
        get_settings.cache_clear()

    second_app = create_app()
    try:
        with TestClient(second_app) as second_client:
            page = second_client.get(f"/frequencia/aulas/{lesson}")
            assert page.status_code == 200
            assert "Registro existente" in page.text
            student_page = second_client.get(
                f"/frequencia/alunos/{ctx['student_id']}"
            )
            assert "Presente" in student_page.text
    finally:
        reset_engine()
        get_settings.cache_clear()


def test_migration_0005_preserves_data_and_backfills_periods(tmp_path, monkeypatch):
    from alembic import command

    from app.core.config import get_settings
    from app.database.session import alembic_config, reset_engine, run_migrations

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    monkeypatch.setenv("SC_DATA_DIR", str(data_dir))
    get_settings.cache_clear()
    reset_engine()

    try:
        command.upgrade(alembic_config(), "0004_finance")
        db_path = data_dir / "sistema.db"
        connection = sqlite3.connect(db_path)
        connection.execute(
            "INSERT INTO guardians (name, phone_primary) VALUES ('Responsável Legado', '11999998888')"
        )
        connection.execute(
            "INSERT INTO students (name, birth_date) VALUES ('Aluno Legado', '2010-01-01')"
        )
        connection.execute("INSERT INTO courses (name) VALUES ('Curso Legado')")
        connection.execute(
            "INSERT INTO classes (name, course_id, weekdays, start_time, end_time, capacity) "
            "VALUES ('Turma Legada', 1, 1, '18:00:00', '20:00:00', 20)"
        )
        connection.execute(
            "INSERT INTO enrollments (student_id, course_id, class_id, enrollment_date, "
            "start_date, contracted_value_cents, discount_type, discount_cents, "
            "final_value_cents, due_day, status) "
            "VALUES (1, 1, 1, '2025-01-10', '2025-01-10', 35000, 'fixed', 0, 35000, 10, 'active')"
        )
        connection.commit()
        connection.close()

        run_migrations()

        connection = sqlite3.connect(db_path)
        try:
            counts = {
                table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in ("guardians", "students", "courses", "classes", "enrollments")
            }
            class_periods = connection.execute(
                "SELECT COUNT(*) FROM enrollment_class_periods"
            ).fetchone()[0]
            status_periods = connection.execute(
                "SELECT COUNT(*) FROM enrollment_status_periods"
            ).fetchone()[0]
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

        assert counts == {
            "guardians": 1,
            "students": 1,
            "courses": 1,
            "classes": 1,
            "enrollments": 1,
        }
        assert class_periods == 1
        assert status_periods == 1
        assert revision == ("0005_attendance",)
        assert {"attendance_sessions", "attendance_records", "attendance_history"} <= tables
        assert integrity == ("ok",)
    finally:
        reset_engine()
        get_settings.cache_clear()
