"""Testes de estornos, recálculo e preservação do pagamento original."""

from __future__ import annotations

from app.core.finance import today_sao_paulo
from app.database.session import get_session_factory
from app.models import AuditLog, Payment, PaymentReversal, Receipt
from tests.finance_helpers import generate_invoice, invoice_view, make_enrollment, pay, reverse


def make_invoice(admin_client) -> int:
    ctx = make_enrollment(admin_client, start_date="2026-01-10")
    return generate_invoice(admin_client, ctx["enrollment_id"], "2027-01")


def test_reversal_cancels_receipt_and_recalculates_balance(admin_client):
    invoice_id = make_invoice(admin_client)
    assert pay(admin_client, invoice_id, "200,00", today_sao_paulo().isoformat()).status_code == 303
    assert invoice_view(invoice_id).status == "partial"

    with get_session_factory()() as session:
        payment = session.query(Payment).one()
        payment_id = payment.id
        receipt = session.query(Receipt).one()
        receipt_id = receipt.id

    response = reverse(admin_client, payment_id, "Pagamento informado por engano")
    assert response.status_code == 303

    view = invoice_view(invoice_id)
    assert view.paid_cents == 0
    assert view.balance_cents == 35000
    assert view.status == "pending"

    with get_session_factory()() as session:
        assert session.query(Payment).count() == 1
        reversal = session.query(PaymentReversal).one()
        assert reversal.payment_id == payment_id
        assert reversal.amount_cents == 20000
        assert reversal.reason == "Pagamento informado por engano"
        receipt = session.get(Receipt, receipt_id)
        assert receipt is not None
        assert receipt.is_cancelled is True
        actions = [row.action for row in session.query(AuditLog).all()]
    assert "payment.reverse" in actions
    assert "receipt.cancel" in actions


def test_reversal_with_multiple_payments(admin_client):
    invoice_id = make_invoice(admin_client)
    assert pay(admin_client, invoice_id, "100,00", today_sao_paulo().isoformat()).status_code == 303
    assert pay(admin_client, invoice_id, "250,00", today_sao_paulo().isoformat()).status_code == 303
    with get_session_factory()() as session:
        first_payment = (
            session.query(Payment).order_by(Payment.id).first()
        )
        first_id = first_payment.id
    assert reverse(admin_client, first_id).status_code == 303

    view = invoice_view(invoice_id)
    assert view.paid_cents == 25000
    assert view.balance_cents == 10000
    assert view.status == "partial"
    with get_session_factory()() as session:
        assert session.query(Payment).count() == 2
        assert session.query(Receipt).count() == 2
        cancelled = session.query(Receipt).filter(Receipt.cancelled_at.is_not(None)).count()
        assert cancelled == 1


def test_duplicate_reversal_is_blocked(admin_client):
    invoice_id = make_invoice(admin_client)
    assert pay(admin_client, invoice_id, "100,00", today_sao_paulo().isoformat()).status_code == 303
    with get_session_factory()() as session:
        payment_id = session.query(Payment).one().id

    assert reverse(admin_client, payment_id).status_code == 303
    second = reverse(admin_client, payment_id)
    assert second.status_code == 303
    with get_session_factory()() as session:
        assert session.query(PaymentReversal).count() == 1


def test_reversal_requires_reason(admin_client):
    invoice_id = make_invoice(admin_client)
    assert pay(admin_client, invoice_id, "100,00", today_sao_paulo().isoformat()).status_code == 303
    with get_session_factory()() as session:
        payment_id = session.query(Payment).one().id

    response = admin_client.post(
        f"/financeiro/pagamentos/{payment_id}/estornar",
        data={"csrf_token": "", "reason": ""},
        follow_redirects=False,
    )
    assert response.status_code == 400
    with get_session_factory()() as session:
        assert session.query(PaymentReversal).count() == 0
