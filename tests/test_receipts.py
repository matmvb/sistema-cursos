"""Testes de recibos, PDF, sequência, cancelamento e configuração."""

from __future__ import annotations

import io

from pypdf import PdfReader

from app.core.finance import today_sao_paulo
from app.database.session import get_session_factory
from app.models import AuditLog, Receipt
from tests.finance_helpers import (
    generate_invoice,
    make_enrollment,
    pay,
)
from tests.registry_helpers import csrf


def make_invoice(admin_client) -> tuple[int, int]:
    ctx = make_enrollment(admin_client, start_date="2026-01-10")
    invoice_id = generate_invoice(admin_client, ctx["enrollment_id"], "2027-01")
    return invoice_id, ctx["enrollment_id"]


def pdf_text(content: bytes) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(content)).pages)


def test_payment_creates_sequential_receipt_and_pdf(admin_client):
    invoice_id, enrollment_id = make_invoice(admin_client)
    assert pay(admin_client, invoice_id, "100,00", today_sao_paulo().isoformat(), "pix").status_code == 303
    assert pay(admin_client, invoice_id, "250,00", today_sao_paulo().isoformat(), "cash").status_code == 303

    with get_session_factory()() as session:
        receipts = session.query(Receipt).order_by(Receipt.number).all()
        assert [receipt.number for receipt in receipts] == [1, 2]
        assert receipts[0].student_name == "Aluno 1"
        assert receipts[0].guardian_name == "Maria da Silva"
        first_id = receipts[0].id
        first_number = receipts[0].number

    response = admin_client.get(f"/financeiro/recibos/{first_id}")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
    text = pdf_text(response.content)
    assert "RECIBO DE PAGAMENTO" in text
    assert f"Recibo nº {first_number:06d}" in text
    assert "R$ 100,00" in text
    assert "Pix" in text
    assert "Aluno 1" in text
    assert "Maria da Silva" in text

    download = admin_client.get(f"/financeiro/recibos/{first_id}?download=1")
    assert download.headers["content-disposition"].startswith("attachment;")
    assert download.content.startswith(b"%PDF")


def test_receipt_cancel_is_audited_and_number_not_reused(admin_client):
    invoice_id, enrollment_id = make_invoice(admin_client)
    assert pay(admin_client, invoice_id, "100,00", today_sao_paulo().isoformat()).status_code == 303
    with get_session_factory()() as session:
        receipt = session.query(Receipt).one()
        receipt_id = receipt.id
        number = receipt.number

    response = admin_client.post(
        f"/financeiro/recibos/{receipt_id}/cancelar",
        data={"csrf_token": csrf(admin_client), "reason": "Recibo emitido com erro"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    with get_session_factory()() as session:
        receipt = session.get(Receipt, receipt_id)
        assert receipt.is_cancelled is True
        assert receipt.cancellation_reason == "Recibo emitido com erro"
        actions = [row.action for row in session.query(AuditLog).all()]
    assert "receipt.cancel" in actions

    pdf = admin_client.get(f"/financeiro/recibos/{receipt_id}")
    assert "RECIBO CANCELADO" in pdf_text(pdf.content)

    # Nova cobrança/pagamento não reutiliza o número cancelado.
    second_invoice = generate_invoice(admin_client, enrollment_id, "2027-02")
    assert pay(admin_client, second_invoice, "100,00", today_sao_paulo().isoformat()).status_code == 303
    with get_session_factory()() as session:
        numbers = [item.number for item in session.query(Receipt).order_by(Receipt.number)]
    assert numbers == [number, number + 1]


def test_cancelled_receipt_cannot_be_cancelled_again(admin_client):
    invoice_id, _ = make_invoice(admin_client)
    assert pay(admin_client, invoice_id, "100,00", today_sao_paulo().isoformat()).status_code == 303
    with get_session_factory()() as session:
        receipt_id = session.query(Receipt).one().id
    assert admin_client.post(
        f"/financeiro/recibos/{receipt_id}/cancelar",
        data={"csrf_token": csrf(admin_client), "reason": "Motivo"},
        follow_redirects=False,
    ).status_code == 303
    second = admin_client.post(
        f"/financeiro/recibos/{receipt_id}/cancelar",
        data={"csrf_token": csrf(admin_client), "reason": "Motivo 2"},
        follow_redirects=True,
    )
    assert "já foi cancelado" in second.text
    with get_session_factory()() as session:
        receipt = session.get(Receipt, receipt_id)
        assert receipt.cancellation_reason == "Motivo"


def test_institution_settings_change_applies_to_new_snapshots(admin_client):
    response = admin_client.post(
        "/financeiro/recibos/configuracao",
        data={
            "csrf_token": csrf(admin_client),
            "name": "Instituto Exemplo",
            "document": "12.345.678/0001-90",
            "address": "Rua Central, 100",
            "phone": "(11) 3000-0000",
            "email": "contato@example.com",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303

    invoice_id, _ = make_invoice(admin_client)
    assert pay(admin_client, invoice_id, "100,00", today_sao_paulo().isoformat()).status_code == 303
    with get_session_factory()() as session:
        receipt = session.query(Receipt).one()
        assert receipt.institution_name == "Instituto Exemplo"
        assert receipt.institution_document == "12.345.678/0001-90"
        receipt_id = receipt.id

    pdf = admin_client.get(f"/financeiro/recibos/{receipt_id}")
    text = pdf_text(pdf.content)
    assert "Instituto Exemplo" in text
    assert "Rua Central, 100" in text


def test_receipt_cancel_requires_reason(admin_client):
    invoice_id, _ = make_invoice(admin_client)
    assert pay(admin_client, invoice_id, "100,00", today_sao_paulo().isoformat()).status_code == 303
    with get_session_factory()() as session:
        receipt_id = session.query(Receipt).one().id
    response = admin_client.post(
        f"/financeiro/recibos/{receipt_id}/cancelar",
        data={"csrf_token": csrf(admin_client), "reason": ""},
        follow_redirects=True,
    )
    assert "Informe o motivo" in response.text
    with get_session_factory()() as session:
        assert session.get(Receipt, receipt_id).is_cancelled is False
