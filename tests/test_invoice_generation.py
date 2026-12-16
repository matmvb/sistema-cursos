"""Testes de geração, prévia, competência e snapshot de mensalidades."""

from __future__ import annotations

from datetime import date

import pytest

from app.core.finance import due_date_for
from app.database.session import get_session_factory
from app.models import Enrollment, Invoice
from tests.finance_helpers import (
    generate_invoice,
    make_enrollment,
    preview_generation,
)
from tests.registry_helpers import (
    change_enrollment_status,
    create_enrollment,
    created_id,
    csrf,
    enrollment_context,
)


def test_first_invoice_snapshot_and_full_month(admin_client):
    ctx = make_enrollment(
        admin_client,
        start_date="2027-01-10",
        due_day="10",
        contracted="400,00",
        discount_type="fixed",
        discount_value="50,00",
    )
    invoice_id = generate_invoice(admin_client, ctx["enrollment_id"], "2027-01")

    with get_session_factory()() as session:
        invoice = session.get(Invoice, invoice_id)
        assert invoice.competence == "2027-01"
        assert invoice.original_value_cents == 40000
        assert invoice.discount_cents == 5000
        assert invoice.total_cents == 35000
        assert invoice.due_date == date(2027, 1, 10)
        assert invoice.student_id == ctx["student_id"]
        assert invoice.enrollment_id == ctx["enrollment_id"]

    detail = admin_client.get(f"/financeiro/cobrancas/{invoice_id}")
    assert detail.status_code == 200
    assert "R$ 400,00" in detail.text
    assert "R$ 50,00" in detail.text
    assert "R$ 350,00" in detail.text


@pytest.mark.parametrize(
    ("competence", "expected_day"),
    [
        ("2027-01", 31),
        ("2027-02", 28),
        ("2028-02", 29),
        ("2027-04", 30),
    ],
)
def test_due_date_respects_month_length(competence, expected_day):
    assert due_date_for(competence, 31).day == expected_day


def test_preview_does_not_create_and_generation_is_idempotent(admin_client):
    ctx = make_enrollment(admin_client, start_date="2027-01-10")
    preview = preview_generation(admin_client, [ctx["enrollment_id"]], "2027-01")
    assert preview.status_code == 200
    assert "Prévia da geração" in preview.text
    assert "R$ 350,00" in preview.text
    with get_session_factory()() as session:
        assert session.query(Invoice).count() == 0

    invoice_id = generate_invoice(admin_client, ctx["enrollment_id"], "2027-01")
    assert admin_client.get(f"/financeiro/cobrancas/{invoice_id}").status_code == 200

    second = admin_client.post(
        "/financeiro/gerar",
        data={
            "csrf_token": csrf(admin_client),
            "competence": "2027-01",
            "enrollment_ids": [str(ctx["enrollment_id"])],
        },
        follow_redirects=False,
    )
    assert second.status_code == 200
    assert "Nenhuma nova cobrança" in second.text
    with get_session_factory()() as session:
        assert session.query(Invoice).count() == 1


@pytest.mark.parametrize(
    ("target_status", "justification"),
    [
        ("suspended", "Afastamento temporário"),
        ("cancelled", "Cancelamento solicitado"),
        ("completed", "Conclusão"),
    ],
)
def test_inactive_statuses_do_not_generate(admin_client, target_status, justification):
    ctx = make_enrollment(admin_client, start_date="2027-01-10")
    assert change_enrollment_status(
        admin_client, ctx["enrollment_id"], target_status, justification
    ).status_code == 303

    preview = preview_generation(admin_client, [ctx["enrollment_id"]], "2027-01")
    assert preview.status_code == 200
    assert "não gera cobrança" in preview.text
    assert "Nenhuma matrícula elegível" in preview.text
    with get_session_factory()() as session:
        assert session.query(Invoice).count() == 0


def test_generation_ignores_start_after_competence(admin_client):
    ctx = make_enrollment(admin_client, start_date="2027-02-10")
    preview = preview_generation(admin_client, [ctx["enrollment_id"]], "2027-01")
    assert preview.status_code == 200
    assert "posterior à competência" in preview.text
    assert "Nenhuma matrícula elegível" in preview.text


def test_future_competence_generation(admin_client):
    ctx = make_enrollment(admin_client, start_date="2026-01-10", due_day="10")
    invoice_id = generate_invoice(admin_client, ctx["enrollment_id"], "2027-06")
    with get_session_factory()() as session:
        invoice = session.get(Invoice, invoice_id)
        assert invoice.competence == "2027-06"
        assert invoice.due_date == date(2027, 6, 10)


def test_batch_generation_with_two_enrollments(admin_client):
    ctx = enrollment_context(admin_client, student_count=2)
    first = created_id(
        create_enrollment(
            admin_client,
            ctx["student_ids"][0],
            ctx["course_id"],
            ctx["class_id"],
            start_date="2027-01-10",
            due_day="10",
        )
    )
    second = created_id(
        create_enrollment(
            admin_client,
            ctx["student_ids"][1],
            ctx["course_id"],
            ctx["class_id"],
            start_date="2027-01-15",
            due_day="10",
        )
    )
    preview = preview_generation(admin_client, [first, second], "2027-01")
    assert preview.status_code == 200
    assert "2 elegível" in preview.text
    assert "R$ 700,00" in preview.text

    response = admin_client.post(
        "/financeiro/gerar",
        data={
            "csrf_token": csrf(admin_client),
            "competence": "2027-01",
            "enrollment_ids": [str(first), str(second)],
        },
        follow_redirects=False,
    )
    assert response.status_code == 200
    with get_session_factory()() as session:
        assert session.query(Invoice).count() == 2


def test_later_enrollment_edit_does_not_change_generated_invoice(admin_client):
    ctx = make_enrollment(admin_client, start_date="2027-01-10")
    invoice_id = generate_invoice(admin_client, ctx["enrollment_id"], "2027-01")
    with get_session_factory()() as session:
        assert session.get(Invoice, invoice_id).total_cents == 35000

    response = admin_client.post(
        f"/matriculas/{ctx['enrollment_id']}/editar",
        data={
            "csrf_token": csrf(admin_client),
            "start_date": "2027-01-10",
            "contracted_value_cents": "500,00",
            "discount_type": "fixed",
            "discount_value": "0,00",
            "due_day": "20",
            "notes": "",
            "justification": "Reajuste",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    with get_session_factory()() as session:
        enrollment = session.get(Enrollment, ctx["enrollment_id"])
        assert enrollment.final_value_cents == 50000
        invoice = session.get(Invoice, invoice_id)
        assert invoice.original_value_cents == 35000
        assert invoice.total_cents == 35000
        assert invoice.due_date == date(2027, 1, 10)


def test_duplicate_competence_is_impossible_in_database(admin_client):
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    from app.database.session import get_engine

    ctx = make_enrollment(admin_client, start_date="2027-01-10")
    invoice_id = generate_invoice(admin_client, ctx["enrollment_id"], "2027-01")
    with pytest.raises(IntegrityError):
        with get_engine().begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO invoices (enrollment_id, student_id, competence, "
                    "description, original_value_cents, discount_type, discount_cents, "
                    "total_cents, due_date) SELECT enrollment_id, student_id, competence, "
                    "description, original_value_cents, discount_type, discount_cents, "
                    "total_cents, due_date FROM invoices WHERE id = :id"
                ),
                {"id": invoice_id},
            )
