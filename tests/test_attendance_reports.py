"""Testes de relatórios, histórico do aluno e visão geral."""

from __future__ import annotations

from app.database.session import get_session_factory
from app.services import attendance_service
from tests.attendance_helpers import attendance_context, create_lesson, save_attendance
from tests.registry_helpers import csrf


def lesson_id(response) -> int:
    assert response.status_code == 303
    return int(response.headers["location"].rsplit("/", 1)[1])


def test_student_history_and_class_report(admin_client):
    ctx = attendance_context(admin_client, student_count=2)
    first_lesson = lesson_id(create_lesson(admin_client, ctx["class_id"], "2026-06-01"))
    second_lesson = lesson_id(create_lesson(admin_client, ctx["class_id"], "2026-06-02"))

    assert save_attendance(
        admin_client,
        first_lesson,
        [
            {"student_id": ctx["student_ids"][0], "status": "present", "notes": ""},
            {"student_id": ctx["student_ids"][1], "status": "absent", "notes": ""},
        ],
    ).status_code == 303
    assert save_attendance(
        admin_client,
        second_lesson,
        [
            {"student_id": ctx["student_ids"][0], "status": "justified", "notes": "Atestado"},
        ],
    ).status_code == 303

    student_page = admin_client.get(f"/frequencia/alunos/{ctx['student_ids'][0]}")
    assert student_page.status_code == 200
    assert "50,0%" in student_page.text
    assert "Falta justificada" in student_page.text
    assert "Atestado" in student_page.text

    filtered = admin_client.get(
        f"/frequencia/alunos/{ctx['student_ids'][0]}?class_id={ctx['class_id']}"
    )
    assert filtered.status_code == 200

    report = admin_client.get(f"/frequencia/turmas/{ctx['class_id']}/relatorio")
    assert report.status_code == 200
    assert "Aluno 1" in report.text
    assert "Aluno 2" in report.text
    # Aluno 2 tem uma falta e nenhuma presença.
    assert "0,0%" in report.text

    overview = admin_client.get("/frequencia")
    assert overview.status_code == 200
    assert "Aulas realizadas" in overview.text
    assert "33,3%" in overview.text  # 1 presença em 3 registros totais


def test_class_report_period_filter(admin_client):
    ctx = attendance_context(admin_client)
    lesson = lesson_id(create_lesson(admin_client, ctx["class_id"], "2026-06-10"))
    assert save_attendance(
        admin_client,
        lesson,
        [{"student_id": ctx["student_id"], "status": "present", "notes": ""}],
    ).status_code == 303

    inside = admin_client.get(
        f"/frequencia/turmas/{ctx['class_id']}/relatorio"
        "?start=2026-06-01&end=2026-06-30"
    )
    assert inside.status_code == 200
    assert "100,0%" in inside.text

    outside = admin_client.get(
        f"/frequencia/turmas/{ctx['class_id']}/relatorio"
        "?start=2026-07-01&end=2026-07-31"
    )
    assert outside.status_code == 200
    assert "—" in outside.text


def test_cancelled_lesson_excluded_from_reports(admin_client):
    ctx = attendance_context(admin_client)
    lesson = lesson_id(create_lesson(admin_client, ctx["class_id"], "2026-06-01"))
    assert save_attendance(
        admin_client,
        lesson,
        [{"student_id": ctx["student_id"], "status": "present", "notes": ""}],
    ).status_code == 303
    with get_session_factory()() as session:
        assert attendance_service.attendance_summary(
            session, class_id=ctx["class_id"]
        )["total"] == 1

    assert admin_client.post(
        f"/frequencia/aulas/{lesson}/cancelar",
        data={"csrf_token": csrf(admin_client)},
        follow_redirects=False,
    ).status_code == 303
    with get_session_factory()() as session:
        summary = attendance_service.attendance_summary(
            session, class_id=ctx["class_id"]
        )
        assert summary["total"] == 0
        assert summary["percent_text"] == "—"

    report = admin_client.get(f"/frequencia/turmas/{ctx['class_id']}/relatorio")
    assert report.status_code == 200
    assert report.text.count("Aluno 1") >= 1
