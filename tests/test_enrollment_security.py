"""Segurança, integração com cadastros, persistência e migração da Etapa 4."""

from __future__ import annotations

import sqlite3

from app.database.session import get_session_factory
from app.models import Enrollment, Student
from tests.registry_helpers import (
    change_enrollment_status,
    create_course,
    create_enrollment,
    created_id,
    csrf,
    enrollment_context,
)


def test_enrollment_create_requires_csrf(admin_client):
    ctx = enrollment_context(admin_client)
    response = admin_client.post(
        "/matriculas/nova",
        data={
            "student_id": ctx["student_id"],
            "course_id": ctx["course_id"],
            "class_id": ctx["class_id"],
            "enrollment_date": "2026-12-08",
            "start_date": "2027-01-10",
            "contracted_value_cents": "350,00",
            "discount_type": "fixed",
            "discount_value": "0,00",
            "due_day": "10",
        },
        follow_redirects=False,
    )
    assert response.status_code == 400
    with get_session_factory()() as session:
        assert session.query(Enrollment).count() == 0


def test_status_change_requires_csrf(admin_client):
    ctx = enrollment_context(admin_client)
    enrollment_id = created_id(
        create_enrollment(
            admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
        )
    )
    response = admin_client.post(
        f"/matriculas/{enrollment_id}/situacao",
        data={"status": "suspended", "justification": "Teste"},
        follow_redirects=False,
    )
    assert response.status_code == 400
    with get_session_factory()() as session:
        assert session.get(Enrollment, enrollment_id).status == "active"


def test_student_with_active_enrollment_cannot_be_deactivated(admin_client):
    ctx = enrollment_context(admin_client)
    enrollment_id = created_id(
        create_enrollment(
            admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
        )
    )
    response = admin_client.post(
        f"/alunos/{ctx['student_id']}/inativar",
        data={"csrf_token": csrf(admin_client)},
        follow_redirects=True,
    )
    assert "matrícula" in response.text.lower()
    with get_session_factory()() as session:
        assert session.get(Student, ctx["student_id"]).active is True

    assert change_enrollment_status(
        admin_client, enrollment_id, "cancelled", "Cancelamento para inativação"
    ).status_code == 303
    response = admin_client.post(
        f"/alunos/{ctx['student_id']}/inativar",
        data={"csrf_token": csrf(admin_client)},
        follow_redirects=False,
    )
    assert response.status_code == 303


def test_class_with_active_enrollment_cannot_be_deactivated(admin_client):
    ctx = enrollment_context(admin_client)
    enrollment_id = created_id(
        create_enrollment(
            admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
        )
    )
    response = admin_client.post(
        f"/turmas/{ctx['class_id']}/inativar",
        data={"csrf_token": csrf(admin_client)},
        follow_redirects=True,
    )
    assert "matrícula" in response.text.lower()

    assert change_enrollment_status(
        admin_client, enrollment_id, "cancelled", "Cancelamento"
    ).status_code == 303
    response = admin_client.post(
        f"/turmas/{ctx['class_id']}/inativar",
        data={"csrf_token": csrf(admin_client)},
        follow_redirects=False,
    )
    assert response.status_code == 303


def test_class_capacity_cannot_be_reduced_below_active_enrollments(admin_client):
    ctx = enrollment_context(admin_client, capacity="2", student_count=2)
    created_id(
        create_enrollment(
            admin_client, ctx["student_ids"][0], ctx["course_id"], ctx["class_id"]
        )
    )
    created_id(
        create_enrollment(
            admin_client, ctx["student_ids"][1], ctx["course_id"], ctx["class_id"]
        )
    )
    response = admin_client.post(
        f"/turmas/{ctx['class_id']}/editar",
        data={
            "csrf_token": csrf(admin_client),
            "name": "Turma A — Manhã",
            "course_id": str(ctx["course_id"]),
            "teacher_id": "",
            "weekdays": ["1", "3", "5"],
            "start_time": "18:00",
            "end_time": "20:00",
            "capacity": "1",
        },
        follow_redirects=False,
    )
    assert response.status_code == 400
    assert "menor que as 2 matrícula" in response.text


def test_class_course_cannot_change_with_enrollments(admin_client):
    ctx = enrollment_context(admin_client)
    created_id(
        create_enrollment(
            admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
        )
    )
    other_course = created_id(create_course(admin_client, name="Outro Curso"))
    response = admin_client.post(
        f"/turmas/{ctx['class_id']}/editar",
        data={
            "csrf_token": csrf(admin_client),
            "name": "Turma A — Manhã",
            "course_id": str(other_course),
            "teacher_id": "",
            "weekdays": ["1", "3", "5"],
            "start_time": "18:00",
            "end_time": "20:00",
            "capacity": "20",
        },
        follow_redirects=False,
    )
    assert response.status_code == 400
    assert "alterar o curso" in response.text


def test_enrollment_list_filters_and_links(admin_client):
    ctx = enrollment_context(admin_client)
    enrollment_id = created_id(
        create_enrollment(
            admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
        )
    )
    by_course = admin_client.get(f"/matriculas?course_id={ctx['course_id']}")
    assert "Aluno 1" in by_course.text
    by_status = admin_client.get("/matriculas?status=active")
    assert "Aluno 1" in by_status.text
    by_search = admin_client.get("/matriculas?q=Aluno")
    assert "Aluno 1" in by_search.text

    student_page = admin_client.get(f"/alunos/{ctx['student_id']}")
    assert "Matrículas" in student_page.text
    assert f"/matriculas/{enrollment_id}" in student_page.text

    class_page = admin_client.get(f"/turmas/{ctx['class_id']}")
    assert "Aluno 1" in class_page.text
    assert "1 vaga(s) ocupada(s)" in class_page.text


def test_no_physical_delete_route(admin_client):
    ctx = enrollment_context(admin_client)
    enrollment_id = created_id(
        create_enrollment(
            admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
        )
    )
    response = admin_client.request("DELETE", f"/matriculas/{enrollment_id}")
    assert response.status_code == 405


def test_enrollment_persists_after_restart(tmp_path, monkeypatch):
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
            ctx = enrollment_context(first_client)
            enrollment_id = created_id(
                create_enrollment(
                    first_client,
                    ctx["student_id"],
                    ctx["course_id"],
                    ctx["class_id"],
                )
            )
    finally:
        reset_engine()
        get_settings.cache_clear()

    second_app = create_app()
    try:
        with TestClient(second_app) as second_client:
            page = second_client.get(f"/matriculas/{enrollment_id}")
            assert page.status_code == 200
            assert "Aluno 1" in page.text
    finally:
        reset_engine()
        get_settings.cache_clear()


def test_migration_0003_preserves_previous_data(tmp_path, monkeypatch):
    from alembic import command

    from app.core.config import get_settings
    from app.database.session import alembic_config, reset_engine, run_migrations

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    monkeypatch.setenv("SC_DATA_DIR", str(data_dir))
    get_settings.cache_clear()
    reset_engine()

    try:
        command.upgrade(alembic_config(), "0002_registry")
        db_path = data_dir / "sistema.db"
        connection = sqlite3.connect(db_path)
        connection.execute(
            "INSERT INTO app_settings (key, value) VALUES ('sentinel', 'etapa3')"
        )
        connection.execute(
            "INSERT INTO guardians (name, phone_primary) VALUES ('Responsável Legado', '11999998888')"
        )
        connection.execute(
            "INSERT INTO students (name, birth_date) VALUES ('Aluno Legado', '2010-01-01')"
        )
        connection.execute(
            "INSERT INTO courses (name) VALUES ('Curso Legado')"
        )
        connection.execute(
            "INSERT INTO classes (name, course_id, weekdays, start_time, end_time, capacity) "
            "VALUES ('Turma Legada', 1, 1, '18:00:00', '20:00:00', 20)"
        )
        connection.commit()
        connection.close()

        run_migrations()

        connection = sqlite3.connect(db_path)
        try:
            setting = connection.execute(
                "SELECT value FROM app_settings WHERE key = 'sentinel'"
            ).fetchone()
            guardian = connection.execute("SELECT COUNT(*) FROM guardians").fetchone()
            student = connection.execute("SELECT COUNT(*) FROM students").fetchone()
            course = connection.execute("SELECT COUNT(*) FROM courses").fetchone()
            class_row = connection.execute("SELECT COUNT(*) FROM classes").fetchone()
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

        assert setting == ("etapa3",)
        assert guardian[0] == 1
        assert student[0] == 1
        assert course[0] == 1
        assert class_row[0] == 1
        assert revision == ("0005_attendance",)
        assert {"enrollments", "enrollment_history"} <= tables
        assert integrity == ("ok",)
    finally:
        reset_engine()
        get_settings.cache_clear()
