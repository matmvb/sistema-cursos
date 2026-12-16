"""Testes de cadastro, edição, cancelamento e duplicidade de aulas."""

from __future__ import annotations

from app.database.session import get_session_factory
from app.models import AttendanceSession
from tests.attendance_helpers import attendance_context, create_lesson, session_record
from tests.registry_helpers import change_enrollment_status, csrf, post_action


def test_create_lesson_and_view(admin_client):
    ctx = attendance_context(admin_client)
    response = create_lesson(
        admin_client,
        ctx["class_id"],
        "2026-12-09",
        description="Introdução ao curso",
    )
    assert response.status_code == 303
    session_id = int(response.headers["location"].rsplit("/", 1)[1])
    session = session_record(session_id)
    assert session.class_id == ctx["class_id"]
    assert session.status == "scheduled"
    assert session.description == "Introdução ao curso"

    page = admin_client.get(f"/frequencia/aulas/{session_id}")
    assert page.status_code == 200
    assert "Aluno 1" in page.text
    assert "Não registrado" in page.text

    class_page = admin_client.get(f"/frequencia/turmas/{ctx['class_id']}")
    assert class_page.status_code == 200
    assert "Introdução ao curso" in class_page.text


def test_lesson_without_times(admin_client):
    ctx = attendance_context(admin_client)
    response = create_lesson(
        admin_client,
        ctx["class_id"],
        "2026-12-10",
        start_time="",
        end_time="",
    )
    assert response.status_code == 303
    session = session_record(int(response.headers["location"].rsplit("/", 1)[1]))
    assert session.start_time is None
    assert session.end_time is None


def test_lesson_duplicate_same_class_date_time(admin_client):
    ctx = attendance_context(admin_client)
    first = create_lesson(admin_client, ctx["class_id"], "2026-12-09")
    assert first.status_code == 303
    duplicate = create_lesson(admin_client, ctx["class_id"], "2026-12-09")
    assert duplicate.status_code == 400
    assert "Já existe uma aula" in duplicate.text
    with get_session_factory()() as session:
        assert session.query(AttendanceSession).count() == 1


def test_lesson_duplicate_without_times(admin_client):
    ctx = attendance_context(admin_client)
    assert create_lesson(
        admin_client, ctx["class_id"], "2026-12-09", start_time="", end_time=""
    ).status_code == 303
    duplicate = create_lesson(
        admin_client, ctx["class_id"], "2026-12-09", start_time="", end_time=""
    )
    assert duplicate.status_code == 400
    assert "Já existe uma aula" in duplicate.text


def test_lesson_rejects_invalid_times(admin_client):
    ctx = attendance_context(admin_client)
    equal = create_lesson(
        admin_client, ctx["class_id"], "2026-12-09", start_time="18:00", end_time="18:00"
    )
    assert equal.status_code == 400
    assert "posterior ao início" in equal.text

    one_only = create_lesson(
        admin_client, ctx["class_id"], "2026-12-09", start_time="18:00", end_time=""
    )
    assert one_only.status_code == 400
    assert "dois horários" in one_only.text


def test_lesson_edit_and_cancel_preserve_record(admin_client):
    ctx = attendance_context(admin_client)
    lesson_id = int(
        create_lesson(admin_client, ctx["class_id"], "2026-12-09")
        .headers["location"]
        .rsplit("/", 1)[1]
    )
    response = admin_client.post(
        f"/frequencia/aulas/{lesson_id}/editar",
        data={
            "csrf_token": csrf(admin_client),
            "class_id": str(ctx["class_id"]),
            "date": "2026-12-09",
            "start_time": "19:00",
            "end_time": "21:00",
            "description": "Conteúdo atualizado",
            "notes": "Observação",
            "status": "scheduled",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    session = session_record(lesson_id)
    assert session.start_time.strftime("%H:%M") == "19:00"
    assert session.description == "Conteúdo atualizado"

    cancelled = post_action(admin_client, f"/frequencia/aulas/{lesson_id}/cancelar")
    assert cancelled.status_code == 303
    with get_session_factory()() as session:
        assert session.get(AttendanceSession, lesson_id).status == "cancelled"

    page = admin_client.get(f"/frequencia/aulas/{lesson_id}")
    assert "Aula cancelada" in page.text
    assert "Salvar frequência" not in page.text


def test_lesson_requires_active_class(admin_client):
    ctx = attendance_context(admin_client)
    assert change_enrollment_status(
        admin_client, ctx["enrollment_id"], "cancelled", "Cancelamento para teste"
    ).status_code == 303
    assert post_action(admin_client, f"/turmas/{ctx['class_id']}/inativar").status_code == 303
    response = create_lesson(admin_client, ctx["class_id"], "2026-12-09")
    assert response.status_code == 400
    assert "turma selecionada está inativa" in response.text.lower()


def test_lesson_invalid_date(admin_client):
    ctx = attendance_context(admin_client)
    response = create_lesson(admin_client, ctx["class_id"], "2026-02-30")
    assert response.status_code == 400
    assert "Data da aula inválida" in response.text
