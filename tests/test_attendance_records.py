"""Testes de elegibilidade, lançamentos, correções e situações históricas."""

from __future__ import annotations

from datetime import date

from app.core.finance import today_sao_paulo
from app.database.session import get_session_factory
from app.models import AttendanceHistory, AttendanceRecord, AttendanceSession
from app.services import attendance_service
from tests.attendance_helpers import (
    attendance_context,
    create_lesson,
    save_attendance,
)
from tests.registry_helpers import (
    change_enrollment_status,
    create_class,
    created_id,
    csrf,
    transfer_enrollment,
)


def lesson_id(response) -> int:
    assert response.status_code == 303, response.text[:500]
    return int(response.headers["location"].rsplit("/", 1)[1])


def test_eligible_students_and_batch_attendance(admin_client):
    ctx = attendance_context(admin_client, student_count=2)
    lesson = lesson_id(create_lesson(admin_client, ctx["class_id"], "2026-06-01"))
    page = admin_client.get(f"/frequencia/aulas/{lesson}")
    assert "Aluno 1" in page.text
    assert "Aluno 2" in page.text

    entries = [
        {"student_id": ctx["student_ids"][0], "status": "present", "notes": "Participou"},
        {"student_id": ctx["student_ids"][1], "status": "absent", "notes": ""},
    ]
    response = save_attendance(admin_client, lesson, entries)
    assert response.status_code == 303
    with get_session_factory()() as session:
        assert session.query(AttendanceRecord).count() == 2
        assert session.get(AttendanceSession, lesson).status == "held"
    with get_session_factory()() as session:
        stats = attendance_service.lesson_stats(session, lesson)
    assert stats["present"] == 1
    assert stats["absent"] == 1
    assert stats["percent_text"] == "50,0%"

    # Reenviar sem mudanças não cria duplicidade.
    repeat = save_attendance(admin_client, lesson, entries)
    assert repeat.status_code == 400
    with get_session_factory()() as session:
        assert session.query(AttendanceRecord).count() == 2


def test_justified_absence_and_correction_history(admin_client):
    ctx = attendance_context(admin_client)
    lesson = lesson_id(create_lesson(admin_client, ctx["class_id"], "2026-06-02"))
    assert save_attendance(
        admin_client,
        lesson,
        [{"student_id": ctx["student_id"], "status": "absent", "notes": ""}],
    ).status_code == 303

    without_reason = save_attendance(
        admin_client,
        lesson,
        [{"student_id": ctx["student_id"], "status": "justified", "notes": "Atestado"}],
        justification="",
    )
    assert without_reason.status_code == 400
    assert "justificativa" in without_reason.text.lower()

    response = save_attendance(
        admin_client,
        lesson,
        [{"student_id": ctx["student_id"], "status": "justified", "notes": "Atestado"}],
        justification="Atestado médico apresentado",
    )
    assert response.status_code == 303
    with get_session_factory()() as session:
        record = session.query(AttendanceRecord).one()
        assert record.status == "justified"
        assert record.notes == "Atestado"
        history = session.query(AttendanceHistory).order_by(AttendanceHistory.id).all()
        assert [entry.source for entry in history] == ["create", "correction"]
        assert history[-1].previous_status == "absent"
        assert history[-1].new_status == "justified"
        assert history[-1].justification == "Atestado médico apresentado"


def test_attendance_requires_compatible_enrollment(admin_client):
    ctx = attendance_context(admin_client)
    lesson = lesson_id(create_lesson(admin_client, ctx["class_id"], "2026-01-01"))
    page = admin_client.get(f"/frequencia/aulas/{lesson}")
    assert "Nenhum aluno elegível" in page.text

    response = save_attendance(
        admin_client,
        lesson,
        [{"student_id": ctx["student_id"], "status": "present", "notes": ""}],
    )
    assert response.status_code == 400
    assert "matrícula ativa compatível" in response.text


def test_suspension_and_reactivation_are_historical(admin_client):
    ctx = attendance_context(admin_client)
    past = date(2026, 6, 1)
    today = today_sao_paulo()

    assert change_enrollment_status(
        admin_client, ctx["enrollment_id"], "suspended", "Afastamento"
    ).status_code == 303
    with get_session_factory()() as session:
        assert ctx["student_id"] in attendance_service.eligible_students(
            session, ctx["class_id"], past
        )
        assert ctx["student_id"] not in attendance_service.eligible_students(
            session, ctx["class_id"], today
        )

    assert change_enrollment_status(
        admin_client, ctx["enrollment_id"], "active", "Retorno"
    ).status_code == 303
    with get_session_factory()() as session:
        assert ctx["student_id"] in attendance_service.eligible_students(
            session, ctx["class_id"], today
        )


def test_cancelled_and_completed_are_historical(admin_client):
    ctx = attendance_context(admin_client, student_count=2)
    past = date(2026, 6, 1)
    today = today_sao_paulo()
    cancelled_student = ctx["student_ids"][0]
    completed_student = ctx["student_ids"][1]
    assert change_enrollment_status(
        admin_client, ctx["enrollment_ids"][0], "cancelled", "Cancelamento"
    ).status_code == 303
    assert change_enrollment_status(
        admin_client, ctx["enrollment_ids"][1], "completed", "Conclusão"
    ).status_code == 303
    with get_session_factory()() as session:
        for student_id in (cancelled_student, completed_student):
            assert student_id in attendance_service.eligible_students(
                session, ctx["class_id"], past
            )
            assert student_id not in attendance_service.eligible_students(
                session, ctx["class_id"], today
            )


def test_transfer_changes_eligible_class_by_date(admin_client):
    ctx = attendance_context(admin_client)
    target = created_id(
        create_class(admin_client, ctx["course_id"], name="Turma B — Noite")
    )
    transfer_date = date(2026, 6, 1)
    response = transfer_enrollment(
        admin_client,
        ctx["enrollment_id"],
        target,
        transfer_date=transfer_date.isoformat(),
    )
    assert response.status_code == 303

    with get_session_factory()() as session:
        assert ctx["student_id"] in attendance_service.eligible_students(
            session, ctx["class_id"], date(2026, 5, 31)
        )
        assert ctx["student_id"] not in attendance_service.eligible_students(
            session, ctx["class_id"], transfer_date
        )
        assert ctx["student_id"] in attendance_service.eligible_students(
            session, target, transfer_date
        )


def test_cancelled_lesson_not_counted_and_records_preserved(admin_client):
    ctx = attendance_context(admin_client)
    lesson = lesson_id(create_lesson(admin_client, ctx["class_id"], "2026-06-03"))
    assert save_attendance(
        admin_client,
        lesson,
        [{"student_id": ctx["student_id"], "status": "present", "notes": ""}],
    ).status_code == 303
    with get_session_factory()() as session:
        assert attendance_service.attendance_summary(
            session, class_id=ctx["class_id"]
        )["present"] == 1

    assert admin_client.post(
        f"/frequencia/aulas/{lesson}/cancelar",
        data={"csrf_token": csrf(admin_client)},
        follow_redirects=False,
    ).status_code == 303
    with get_session_factory()() as session:
        assert session.query(AttendanceRecord).count() == 1
        assert attendance_service.attendance_summary(
            session, class_id=ctx["class_id"]
        )["total"] == 0


def test_attendance_summary_percent_and_justified_separate(admin_client):
    ctx = attendance_context(admin_client)
    dates = ["2026-06-01", "2026-06-02", "2026-06-03"]
    lessons = [lesson_id(create_lesson(admin_client, ctx["class_id"], value)) for value in dates]
    statuses = ["present", "absent", "justified"]
    for lesson, status in zip(lessons, statuses):
        assert save_attendance(
            admin_client,
            lesson,
            [{"student_id": ctx["student_id"], "status": status, "notes": ""}],
        ).status_code == 303

    with get_session_factory()() as session:
        summary = attendance_service.attendance_summary(
            session, class_id=ctx["class_id"]
        )
        assert summary["present"] == 1
        assert summary["absent"] == 1
        assert summary["justified"] == 1
        assert summary["total"] == 3
        assert summary["percent_text"] == "33,3%"

    page = admin_client.get(f"/frequencia/alunos/{ctx['student_id']}")
    assert "33,3%" in page.text
    assert "Falta justificada" in page.text
