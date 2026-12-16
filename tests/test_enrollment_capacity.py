"""Testes de capacidade, vagas, duplicidade e concorrência."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.database.session import get_engine, get_session_factory
from app.models import AuditLog, Enrollment, EnrollmentHistory
from app.schemas.enrollment import EnrollmentForm
from app.services import enrollment_service
from app.services.errors import DomainError
from tests.registry_helpers import (
    change_enrollment_status,
    create_enrollment,
    created_id,
    enrollment_context,
)


def occupancy_of(class_id: int):
    with get_session_factory()() as session:
        return enrollment_service.occupancy(session, class_id)


def test_last_seat_and_capacity_block(admin_client):
    ctx = enrollment_context(admin_client, capacity="1", student_count=2)
    first = created_id(
        create_enrollment(
            admin_client, ctx["student_ids"][0], ctx["course_id"], ctx["class_id"]
        )
    )
    assert occupancy_of(ctx["class_id"]).active == 1
    assert occupancy_of(ctx["class_id"]).available == 0

    blocked = create_enrollment(
        admin_client, ctx["student_ids"][1], ctx["course_id"], ctx["class_id"]
    )
    assert blocked.status_code == 400
    assert "sem vagas" in blocked.text.lower()
    with get_session_factory()() as session:
        assert session.query(Enrollment).count() == 1
    assert admin_client.get(f"/matriculas/{first}").status_code == 200


def test_capacity_override_requires_justification(admin_client):
    ctx = enrollment_context(admin_client, capacity="1", student_count=2)
    created_id(
        create_enrollment(
            admin_client, ctx["student_ids"][0], ctx["course_id"], ctx["class_id"]
        )
    )
    blocked = create_enrollment(
        admin_client, ctx["student_ids"][1], ctx["course_id"], ctx["class_id"]
    )
    assert blocked.status_code == 400

    allowed = create_enrollment(
        admin_client,
        ctx["student_ids"][1],
        ctx["course_id"],
        ctx["class_id"],
        override_justification="Autorizado pela coordenação para não perder a turma",
    )
    enrollment_id = created_id(allowed)
    occupancy = occupancy_of(ctx["class_id"])
    assert occupancy.active == 2
    assert occupancy.overbooked == 1
    assert occupancy.available == 0

    with get_session_factory()() as session:
        entry = (
            session.query(EnrollmentHistory)
            .filter(EnrollmentHistory.enrollment_id == enrollment_id)
            .one()
        )
        assert "Exceção de capacidade" in (entry.changes or "")
        audit = (
            session.query(AuditLog)
            .filter(
                AuditLog.action == "enrollment.create",
                AuditLog.entity_id == str(enrollment_id),
            )
            .one()
        )
        assert json.loads(audit.details)["capacity_override"] is True


def test_duplicate_active_enrollment_in_same_class_is_blocked(admin_client):
    ctx = enrollment_context(admin_client)
    first = created_id(
        create_enrollment(
            admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
        )
    )
    duplicate = create_enrollment(
        admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
    )
    assert duplicate.status_code == 400
    assert "já possui matrícula" in duplicate.text.lower()
    with get_session_factory()() as session:
        assert session.query(Enrollment).count() == 1

    # Depois de cancelar, o aluno pode se matricular novamente na mesma turma.
    assert change_enrollment_status(
        admin_client, first, "cancelled", "Matrícula cancelada a pedido"
    ).status_code == 303
    second = create_enrollment(
        admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
    )
    assert second.status_code == 303


def test_database_blocks_two_active_enrollments_for_same_student_and_class(
    admin_client,
):
    ctx = enrollment_context(admin_client)
    enrollment_id = created_id(
        create_enrollment(
            admin_client, ctx["student_id"], ctx["course_id"], ctx["class_id"]
        )
    )
    with pytest.raises(IntegrityError):
        with get_engine().begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO enrollments (student_id, course_id, class_id, "
                    "enrollment_date, start_date, contracted_value_cents, "
                    "discount_type, discount_percent_bp, discount_cents, "
                    "final_value_cents, due_day, status, notes) "
                    "SELECT student_id, course_id, class_id, enrollment_date, "
                    "start_date, contracted_value_cents, discount_type, "
                    "discount_percent_bp, discount_cents, final_value_cents, "
                    "due_day, 'active', notes FROM enrollments WHERE id = :id"
                ),
                {"id": enrollment_id},
            )


def test_suspension_frees_seat_and_reactivation_respects_capacity(admin_client):
    ctx = enrollment_context(admin_client, capacity="1", student_count=2)
    first = created_id(
        create_enrollment(
            admin_client, ctx["student_ids"][0], ctx["course_id"], ctx["class_id"]
        )
    )
    assert change_enrollment_status(
        admin_client, first, "suspended", "Afastamento temporário"
    ).status_code == 303
    assert occupancy_of(ctx["class_id"]).active == 0

    second = created_id(
        create_enrollment(
            admin_client, ctx["student_ids"][1], ctx["course_id"], ctx["class_id"]
        )
    )
    assert occupancy_of(ctx["class_id"]).active == 1

    reactivation = change_enrollment_status(
        admin_client, first, "active", "Retorno do afastamento"
    )
    assert reactivation.status_code == 303
    with get_session_factory()() as session:
        assert session.get(Enrollment, first).status == "suspended"

    # Cancela a segunda e então a primeira recupera a vaga.
    assert change_enrollment_status(
        admin_client, second, "cancelled", "Cancelamento para teste"
    ).status_code == 303
    assert change_enrollment_status(
        admin_client, first, "active", "Retorno do afastamento"
    ).status_code == 303
    with get_session_factory()() as session:
        assert session.get(Enrollment, first).status == "active"


def test_completed_and_cancelled_do_not_occupy(admin_client):
    ctx = enrollment_context(admin_client, capacity="1", student_count=2)
    first = created_id(
        create_enrollment(
            admin_client, ctx["student_ids"][0], ctx["course_id"], ctx["class_id"]
        )
    )
    assert change_enrollment_status(
        admin_client, first, "completed", "Curso concluído"
    ).status_code == 303
    assert occupancy_of(ctx["class_id"]).active == 0
    second = create_enrollment(
        admin_client, ctx["student_ids"][1], ctx["course_id"], ctx["class_id"]
    )
    assert second.status_code == 303


def test_simultaneous_last_seat_only_one_succeeds(admin_client):
    ctx = enrollment_context(admin_client, capacity="1", student_count=2)
    payloads = [
        {
            "student_id": str(student_id),
            "course_id": str(ctx["course_id"]),
            "class_id": str(ctx["class_id"]),
            "enrollment_date": "2026-12-08",
            "start_date": "2027-01-10",
            "contracted_value_cents": "350,00",
            "discount_type": "fixed",
            "discount_value": "0,00",
            "due_day": "10",
            "notes": "",
            "override_justification": "",
        }
        for student_id in ctx["student_ids"]
    ]

    def attempt(payload):
        form = EnrollmentForm.model_validate(payload)
        with get_session_factory()() as session:
            try:
                enrollment_service.create_enrollment(session, form, "127.0.0.1")
                return "ok"
            except DomainError as exc:
                return exc.message

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(attempt, payloads))

    assert results.count("ok") == 1
    assert any("sem vagas" in result.lower() for result in results if result != "ok")
    with get_session_factory()() as session:
        assert (
            session.query(Enrollment)
            .filter(Enrollment.status == "active")
            .count()
            == 1
        )
