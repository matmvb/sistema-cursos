"""Fluxos financeiros reutilizados pelos testes da Etapa 5."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.database.session import get_session_factory
from app.models import Invoice
from tests.registry_helpers import (
    create_enrollment,
    created_id,
    csrf,
    enrollment_context,
)


def make_enrollment(
    client,
    *,
    start_date: str = "2026-01-10",
    due_day: str = "10",
    contracted: str = "350,00",
    discount_type: str = "fixed",
    discount_value: str = "0,00",
    name: str | None = None,
) -> dict[str, Any]:
    context = enrollment_context(client)
    overrides = {
        "start_date": start_date,
        "due_day": due_day,
        "contracted_value_cents": contracted,
        "discount_type": discount_type,
        "discount_value": discount_value,
    }
    if name:
        overrides["name"] = name
    enrollment_id = created_id(
        create_enrollment(
            client,
            context["student_id"],
            context["course_id"],
            context["class_id"],
            **overrides,
        )
    )
    return {**context, "enrollment_id": enrollment_id}


def invoice_id_for(enrollment_id: int, competence: str) -> int:
    with get_session_factory()() as session:
        return int(
            session.scalar(
                select(Invoice.id).where(
                    Invoice.enrollment_id == enrollment_id,
                    Invoice.competence == competence,
                )
            )
        )


def generate_invoice(
    client, enrollment_id: int, competence: str
) -> int:
    token = csrf(client)
    response = client.post(
        "/financeiro/gerar",
        data={
            "csrf_token": token,
            "competence": competence,
            "enrollment_ids": [str(enrollment_id)],
        },
        follow_redirects=False,
    )
    assert response.status_code == 200, response.text[:500]
    return invoice_id_for(enrollment_id, competence)


def preview_generation(client, enrollment_ids: list[int], competence: str):
    return client.post(
        "/financeiro/gerar/previa",
        data={
            "csrf_token": csrf(client),
            "competence": competence,
            "enrollment_ids": [str(value) for value in enrollment_ids],
        },
        follow_redirects=False,
    )


def pay(
    client,
    invoice_id: int,
    amount: str,
    payment_date: str,
    method: str = "pix",
    notes: str = "",
):
    return client.post(
        f"/financeiro/cobrancas/{invoice_id}/pagamentos",
        data={
            "csrf_token": csrf(client),
            "amount_cents": amount,
            "payment_date": payment_date,
            "method": method,
            "notes": notes,
        },
        follow_redirects=False,
    )


def reverse(client, payment_id: int, reason: str = "Estorno solicitado"):
    return client.post(
        f"/financeiro/pagamentos/{payment_id}/estornar",
        data={"csrf_token": csrf(client), "reason": reason},
        follow_redirects=False,
    )


def invoice_view(invoice_id: int):
    from app.services import invoice_service

    with get_session_factory()() as session:
        invoice = invoice_service.get_invoice(session, invoice_id)
        return invoice_service.view_for_invoice(session, invoice)
