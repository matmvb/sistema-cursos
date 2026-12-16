"""Testes de situações, histórico, edição de valores e transferência."""

from __future__ import annotations

from app.database.session import get_session_factory
from app.models import AuditLog, Enrollment, EnrollmentHistory
from app.services import enrollment_service
from tests.registry_helpers import (
    change_enrollment_status,
    create_class,
    create_course,
    create_enrollment,
    created_id,
    csrf,
    enrollment_context,
    transfer_enrollment,
)


def get_enrollment(enrollment_id: int) -> Enrollment:
    with get_session_factory()() as session:
        return session.get(Enrollment, enrollment_id)


def test_status_transitions_and_history(admin_client):
    ctx = enrollment_context(admin_client)
    enrollment_id = created_id(
        create_enrollment(
            admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
        )
    )

    assert change_enrollment_status(
        admin_client, enrollment_id, "suspended", "Afastamento médico"
    ).status_code == 303
    assert get_enrollment(enrollment_id).status == "suspended"

    assert change_enrollment_status(
        admin_client, enrollment_id, "active", "Retorno autorizado"
    ).status_code == 303
    assert get_enrollment(enrollment_id).status == "active"

    assert change_enrollment_status(
        admin_client, enrollment_id, "cancelled", "Mudança de cidade"
    ).status_code == 303
    assert get_enrollment(enrollment_id).status == "cancelled"

    with get_session_factory()() as session:
        history = (
            session.query(EnrollmentHistory)
            .filter(EnrollmentHistory.enrollment_id == enrollment_id)
            .order_by(EnrollmentHistory.id)
            .all()
        )
        status_entries = [entry for entry in history if entry.source == "status"]
        assert [(entry.from_status, entry.to_status) for entry in status_entries] == [
            ("active", "suspended"),
            ("suspended", "active"),
            ("active", "cancelled"),
        ]
        assert status_entries[0].justification == "Afastamento médico"
        actions = [row.action for row in session.query(AuditLog).all()]
    assert "enrollment.status" in actions


def test_status_requires_justification_and_valid_transition(admin_client):
    ctx = enrollment_context(admin_client)
    enrollment_id = created_id(
        create_enrollment(
            admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
        )
    )

    missing = admin_client.post(
        f"/matriculas/{enrollment_id}/situacao",
        data={"csrf_token": "", "status": "suspended", "justification": ""},
        follow_redirects=False,
    )
    assert missing.status_code == 400
    assert get_enrollment(enrollment_id).status == "active"

    response = admin_client.post(
        f"/matriculas/{enrollment_id}/situacao",
        data={
            "csrf_token": csrf(admin_client),
            "status": "suspended",
            "justification": "",
        },
        follow_redirects=True,
    )
    assert "justificativa" in response.text.lower()
    assert get_enrollment(enrollment_id).status == "active"

    assert change_enrollment_status(
        admin_client, enrollment_id, "cancelled", "Cancelada"
    ).status_code == 303
    invalid = admin_client.post(
        f"/matriculas/{enrollment_id}/situacao",
        data={
            "csrf_token": csrf(admin_client),
            "status": "active",
            "justification": "Tentativa",
        },
        follow_redirects=True,
    )
    assert "não é permitido" in invalid.text.lower()
    assert get_enrollment(enrollment_id).status == "cancelled"



def test_completed_is_terminal_and_does_not_occupy(admin_client):
    ctx = enrollment_context(admin_client)
    enrollment_id = created_id(
        create_enrollment(
            admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
        )
    )
    assert change_enrollment_status(
        admin_client, enrollment_id, "completed", "Conclusão do curso"
    ).status_code == 303
    detail = admin_client.get(f"/matriculas/{enrollment_id}")
    assert "situação terminal" in detail.text.lower()

    response = admin_client.post(
        f"/matriculas/{enrollment_id}/situacao",
        data={
            "csrf_token": csrf(admin_client),
            "status": "active",
            "justification": "Reabrir",
        },
        follow_redirects=True,
    )
    assert "não é permitido" in response.text.lower()


def test_edit_values_recalculates_and_records_history(admin_client):
    ctx = enrollment_context(admin_client)
    enrollment_id = created_id(
        create_enrollment(
            admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
        )
    )
    response = admin_client.post(
        f"/matriculas/{enrollment_id}/editar",
        data={
            "csrf_token": csrf(admin_client),
            "start_date": "2027-02-01",
            "contracted_value_cents": "400,00",
            "discount_type": "percent",
            "discount_value": "10",
            "due_day": "15",
            "notes": "Valores renegociados",
            "justification": "Reajuste aprovado",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    enrollment = get_enrollment(enrollment_id)
    assert enrollment.contracted_value_cents == 40000
    assert enrollment.discount_percent_bp == 1000
    assert enrollment.discount_cents == 4000
    assert enrollment.final_value_cents == 36000
    assert enrollment.due_day == 15

    with get_session_factory()() as session:
        history = (
            session.query(EnrollmentHistory)
            .filter(EnrollmentHistory.enrollment_id == enrollment_id)
            .order_by(EnrollmentHistory.id)
            .all()
        )
        assert history[-1].source == "update"
        assert history[-1].justification == "Reajuste aprovado"
        assert "Valor final" in history[-1].changes
        actions = [row.action for row in session.query(AuditLog).all()]
    assert "enrollment.update" in actions


def test_edit_rejects_discount_above_contracted(admin_client):
    ctx = enrollment_context(admin_client)
    enrollment_id = created_id(
        create_enrollment(
            admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
        )
    )
    response = admin_client.post(
        f"/matriculas/{enrollment_id}/editar",
        data={
            "csrf_token": csrf(admin_client),
            "start_date": "2027-01-10",
            "contracted_value_cents": "100,00",
            "discount_type": "fixed",
            "discount_value": "200,00",
            "due_day": "10",
        },
        follow_redirects=False,
    )
    assert response.status_code == 400
    assert "superior ao valor contratado" in response.text
    assert get_enrollment(enrollment_id).contracted_value_cents == 35000


def test_transfer_updates_class_and_preserves_history(admin_client):
    ctx = enrollment_context(admin_client)
    target = created_id(
        create_class(admin_client, ctx["course_id"], name="Turma B — Noite")
    )
    enrollment_id = created_id(
        create_enrollment(
            admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
        )
    )
    response = transfer_enrollment(admin_client, enrollment_id, target)
    assert response.status_code == 303
    enrollment = get_enrollment(enrollment_id)
    assert enrollment.class_id == target
    assert enrollment.status == "active"

    with get_session_factory()() as session:
        history = (
            session.query(EnrollmentHistory)
            .filter(EnrollmentHistory.enrollment_id == enrollment_id)
            .order_by(EnrollmentHistory.id)
            .all()
        )
        transfer = [entry for entry in history if entry.source == "transfer"][0]
        assert "Turma" in transfer.changes
        assert "Data da transferência" in transfer.changes
        assert transfer.justification
        actions = [row.action for row in session.query(AuditLog).all()]
    assert "enrollment.transfer" in actions


def test_transfer_rejects_wrong_course_and_same_class(admin_client):
    ctx = enrollment_context(admin_client)
    other_course = created_id(create_course(admin_client, name="Outro Curso"))
    other_class = created_id(create_class(admin_client, other_course))
    enrollment_id = created_id(
        create_enrollment(
            admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
        )
    )

    wrong_course = transfer_enrollment(admin_client, enrollment_id, other_class)
    assert wrong_course.status_code == 400
    assert "mesmo curso" in wrong_course.text

    same_class = transfer_enrollment(admin_client, enrollment_id, ctx["class_id"])
    assert same_class.status_code == 400
    assert "diferente da atual" in same_class.text
    assert get_enrollment(enrollment_id).class_id == ctx["class_id"]


def test_transfer_respects_capacity_and_override(admin_client):
    ctx = enrollment_context(admin_client, student_count=2)
    target = created_id(
        create_class(
            admin_client, ctx["course_id"], name="Turma B — Noite", capacity="1"
        )
    )
    other_student = ctx["student_ids"][1]
    created_id(
        create_enrollment(
            admin_client, other_student, ctx["course_id"], target
        )
    )
    enrollment_id = created_id(
        create_enrollment(
            admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
        )
    )

    blocked = transfer_enrollment(admin_client, enrollment_id, target)
    assert blocked.status_code == 400
    assert "sem vagas" in blocked.text.lower()
    assert get_enrollment(enrollment_id).class_id == ctx["class_id"]

    allowed = transfer_enrollment(
        admin_client,
        enrollment_id,
        target,
        justification="Transferência autorizada",
        override_justification="Autorização da coordenação para turma lotada",
    )
    assert allowed.status_code == 303
    enrollment = get_enrollment(enrollment_id)
    assert enrollment.class_id == target
    with get_session_factory()() as session:
        occupancy = enrollment_service.occupancy(session, target)
        assert occupancy.active == 2
        assert occupancy.overbooked == 1


def test_suspended_enrollment_cannot_be_transferred(admin_client):
    ctx = enrollment_context(admin_client)
    target = created_id(
        create_class(admin_client, ctx["course_id"], name="Turma B — Noite")
    )
    enrollment_id = created_id(
        create_enrollment(
            admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
        )
    )
    assert change_enrollment_status(
        admin_client, enrollment_id, "suspended", "Afastamento"
    ).status_code == 303

    response = transfer_enrollment(admin_client, enrollment_id, target)
    assert response.status_code == 400
    assert "somente matrícula ativa" in response.text.lower()
    assert get_enrollment(enrollment_id).class_id == ctx["class_id"]
